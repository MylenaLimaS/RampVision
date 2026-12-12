"""
ia/analise_imagem.py
Análise LOCAL da fotografia (sem internet, sem chave de API).

Orquestra as etapas e entrega à interface um resultado estruturado
(AnaliseVisual), o mesmo formato usado pela calibração e pelo desenho:

    1. verificação da imagem (formato, tamanho, resolução, iluminação, nitidez);
    2. segmentação semântica (SegFormer-B0): há escada? onde? e o entorno;
    3. profundidade relativa (Depth Anything V2 Small, opcional);
    4. delimitação dos degraus com OpenCV (ia/deteccao_degraus.py);
    5. montagem do resultado, com avisos e grau de confiança.

Princípio: a análise LOCALIZA elementos (em pixels). Nenhum valor em
centímetros é produzido aqui; isso só acontece na calibração
(ia/calibracao.py), a partir de uma medida real informada pelo usuário.
"""

import os
import time
from dataclasses import dataclass, field
from typing import List, Optional, Tuple

import cv2
import numpy as np

from grafica.imagem import EXTENSOES_SUPORTADAS
from ia import deteccao_degraus as dd
from ia.modelos import (
    PASTA_MODELOS,
    PROFUNDIDADE,
    SEGMENTACAO,
    ErroModelo,
    motor_disponivel,
    obter_sessao,
)
from ia.profundidade import EstimadorProfundidade
from ia.segmentacao import Segmentador, carregar_rotulos

TAMANHO_MAX_ARQUIVO_MB = 30
LADO_MIN_PX = 320
LADO_ANALISE_PX = 1024            # a imagem é reduzida para a análise (economiza CPU e memória)
FRACAO_MINIMA_ESCADA = 0.004      # 0,4% da imagem
FRACAO_MINIMA_ELEMENTO = 0.01

TIPOS_ELEMENTO = ("corrimao", "parede", "guarda_corpo", "obstaculo", "porta", "area_livre", "outro")
NOMES_ELEMENTO = {
    "corrimao": "corrimão", "parede": "parede", "guarda_corpo": "guarda-corpo",
    "obstaculo": "obstáculo", "porta": "porta", "area_livre": "área livre", "outro": "outro",
}

Caixa = Tuple[int, int, int, int]   # (ymin, xmin, ymax, xmax), normalizado 0..1000
Poligono = List[Tuple[float, float]]  # pontos (x, y) normalizados 0..1000


class ErroImagemInvalida(Exception):
    """Problema com o arquivo de imagem."""


# ----------------------------------------------------------------------------
# Estruturas do resultado
# ----------------------------------------------------------------------------

@dataclass
class Degrau:
    numero: int                          # 1 = degrau mais baixo
    caixa_espelho: Optional[Caixa]       # face vertical (altura do degrau)
    caixa_piso: Optional[Caixa]          # superfície horizontal (profundidade)
    confianca: str
    poligono_espelho: Optional[Poligono] = None
    poligono_piso: Optional[Poligono] = None
    espessura_espelho: Optional[float] = None   # altura vertical no centro (0..1000 da imagem)


@dataclass
class ElementoCena:
    tipo: str
    descricao: str
    caixa: Optional[Caixa]


@dataclass
class ReferenciaEscalaIA:
    descricao: str
    caixa: Caixa
    dimensao: str                         # "altura" ou "largura"
    valor_sugerido_cm: Optional[float]
    justificativa: str


@dataclass
class AnaliseVisual:
    possui_escada: bool
    possui_desnivel: bool
    confianca_deteccao: str
    tipo_vista: str
    qualidade_imagem: str
    problemas_imagem: List[str]
    numero_degraus_visiveis: int
    caixa_escada: Optional[Caixa]
    orientacao_escada: str
    degraus: List[Degrau]
    elementos: List[ElementoCena]
    referencias_escala: List[ReferenciaEscalaIA]
    observacoes: List[str]
    recomendacoes: List[str]
    avisos_validacao: List[str] = field(default_factory=list)
    metodo_classificacao: Optional[str] = None


@dataclass
class ResultadoAnaliseIA:
    analise: AnaliseVisual
    modelos: str
    motor: str
    duracao_s: float
    largura_processada: int
    altura_processada: int
    etapas: List[Tuple[str, float]] = field(default_factory=list)
    deteccao: Optional[dd.ResultadoDegraus] = None


# ----------------------------------------------------------------------------
# Utilidades de coordenadas
# ----------------------------------------------------------------------------

def validar_caixa(valor):
    """Converte para (ymin, xmin, ymax, xmax) inteiro em 0..1000, ou None se inválida."""
    if not isinstance(valor, (list, tuple)) or len(valor) != 4:
        return None
    try:
        numeros = [float(v) for v in valor]
    except (TypeError, ValueError):
        return None
    if any(n != n for n in numeros):
        return None
    y0, x0, y1, x1 = (min(1000.0, max(0.0, n)) for n in numeros)
    y0, y1 = sorted((y0, y1))
    x0, x1 = sorted((x0, x1))
    if y1 - y0 < 2 or x1 - x0 < 2:
        return None
    return (round(y0), round(x0), round(y1), round(x1))


def _caixa_norm(caixa_px, largura, altura):
    x0, y0, x1, y1 = caixa_px
    return validar_caixa([y0 / altura * 1000, x0 / largura * 1000,
                          y1 / altura * 1000, x1 / largura * 1000])


def _poligono_norm(poligono, largura, altura):
    return [(x / largura * 1000, y / altura * 1000) for x, y in poligono]


# ----------------------------------------------------------------------------
# Verificação e qualidade da imagem
# ----------------------------------------------------------------------------

def preparar_imagem(imagem, caminho_arquivo=None):
    """Valida e devolve a imagem RGB (numpy) reduzida para a análise."""
    if imagem is None:
        raise ErroImagemInvalida("Carregue uma fotografia antes de pedir a análise.")
    if caminho_arquivo:
        extensao = os.path.splitext(caminho_arquivo)[1].lower()
        if extensao not in EXTENSOES_SUPORTADAS:
            raise ErroImagemInvalida(f"Formato '{extensao}' não suportado para análise.")
        if os.path.isfile(caminho_arquivo):
            tamanho_mb = os.path.getsize(caminho_arquivo) / (1024 * 1024)
            if tamanho_mb > TAMANHO_MAX_ARQUIVO_MB:
                raise ErroImagemInvalida(
                    f"O arquivo tem {tamanho_mb:.1f} MB; o limite é {TAMANHO_MAX_ARQUIVO_MB} MB.")
    largura, altura = imagem.size
    if min(largura, altura) < LADO_MIN_PX:
        raise ErroImagemInvalida(
            f"Imagem com baixa resolução ({largura} x {altura} px). Use uma foto com pelo "
            f"menos {LADO_MIN_PX} px no menor lado.")
    rgb = np.asarray(imagem.convert("RGB"))
    fator = LADO_ANALISE_PX / max(largura, altura)
    if fator < 1:
        rgb = cv2.resize(rgb, (round(largura * fator), round(altura * fator)),
                         interpolation=cv2.INTER_AREA)
    return np.ascontiguousarray(rgb)


def avaliar_qualidade(rgb):
    """Brilho, contraste e nitidez (variância do Laplaciano). Devolve (classe, problemas)."""
    cinza = cv2.cvtColor(rgb, cv2.COLOR_RGB2GRAY)
    brilho = float(cinza.mean())
    contraste = float(cinza.std())
    nitidez = float(cv2.Laplacian(cinza, cv2.CV_64F).var())
    problemas = []
    if brilho < 60:
        problemas.append("pouca iluminação")
    elif brilho > 215:
        problemas.append("imagem superexposta (clara demais)")
    if contraste < 25:
        problemas.append("baixo contraste")
    if nitidez < 40:
        problemas.append("imagem desfocada ou tremida")
    if len(problemas) >= 2 or brilho < 35 or nitidez < 15:
        return "ruim", problemas
    return ("regular" if problemas else "boa"), problemas


# ----------------------------------------------------------------------------
# Motor de análise local
# ----------------------------------------------------------------------------

class MotorAnaliseLocal:
    """Carrega os modelos (uma vez) e executa a análise. Pode ser usado fora da thread do Tk."""

    def __init__(self, pasta_modelos=PASTA_MODELOS, segmentador=None, estimador=None):
        self.pasta_modelos = pasta_modelos
        self._segmentador = segmentador
        self._estimador = estimador
        self._estimador_verificado = estimador is not None

    def pronto(self):
        """True se o modelo obrigatório (segmentação) estiver disponível."""
        if self._segmentador is not None:
            return True
        return obter_sessao(SEGMENTACAO, self.pasta_modelos) is not None

    def _obter_segmentador(self):
        if self._segmentador is None:
            sessao = obter_sessao(SEGMENTACAO, self.pasta_modelos)
            if sessao is None:
                raise ErroModelo("O modelo de segmentação não está instalado. Use “Baixar "
                                 "modelos” (uma única vez, requer internet).")
            config = os.path.join(self.pasta_modelos, SEGMENTACAO.extras[0][0])
            self._segmentador = Segmentador(sessao, carregar_rotulos(config))
        return self._segmentador

    def _obter_estimador(self):
        if not self._estimador_verificado:
            self._estimador_verificado = True
            sessao = obter_sessao(PROFUNDIDADE, self.pasta_modelos)
            self._estimador = EstimadorProfundidade(sessao) if sessao else None
        return self._estimador

    def analisar(self, imagem, caminho_arquivo=None, progresso=None):
        def avisar(texto, fracao):
            if progresso:
                progresso(texto, fracao)

        inicio = time.monotonic()
        etapas = []

        def marcar(nome, t0):
            etapas.append((nome, time.monotonic() - t0))

        t0 = time.monotonic()
        avisar("Verificando a imagem…", 0.05)
        rgb = preparar_imagem(imagem, caminho_arquivo)
        altura, largura = rgb.shape[:2]
        qualidade, problemas = avaliar_qualidade(rgb)
        marcar("verificação", t0)

        t0 = time.monotonic()
        avisar("Segmentação semântica (SegFormer)…", 0.15)
        mapa = self._obter_segmentador().segmentar(rgb)
        marcar("segmentação", t0)

        mascara = dd.maior_componente(mapa.mascara_grupo("escada"),
                                      area_minima=FRACAO_MINIMA_ESCADA * largura * altura)
        fracao_escada = float(mascara.mean())
        modelos_usados = ["SegFormer-B0 ADE20K"]

        profundidade = None
        if fracao_escada > 0:
            estimador = self._obter_estimador()
            if estimador is not None:
                t0 = time.monotonic()
                avisar("Estimando profundidade (Depth Anything V2)…", 0.45)
                profundidade = estimador.estimar(rgb)
                modelos_usados.append("Depth Anything V2 Small")
                marcar("profundidade", t0)

        t0 = time.monotonic()
        avisar("Delimitando os degraus (OpenCV)…", 0.8)
        deteccao = dd.detectar_degraus(rgb, mascara, profundidade) if fracao_escada > 0 else None
        marcar("degraus", t0)

        avisar("Montando o resultado…", 0.95)
        analise = montar_analise(mapa, mascara, deteccao, qualidade, problemas, largura, altura,
                                 profundidade is not None)
        return ResultadoAnaliseIA(analise, " + ".join(modelos_usados), motor_disponivel(),
                                  time.monotonic() - inicio, largura, altura, etapas, deteccao)


# ----------------------------------------------------------------------------
# Montagem do resultado estruturado
# ----------------------------------------------------------------------------

def construir_degraus(deteccao, largura, altura, confianca):
    """Converte as faixas (de cima para baixo) em degraus numerados de baixo para cima."""
    degraus = []
    atual = None
    for faixa in reversed(deteccao.faixas):
        if faixa.tipo == dd.ESPELHO:
            atual = Degrau(len(degraus) + 1, _caixa_norm(faixa.caixa, largura, altura), None,
                           confianca, _poligono_norm(faixa.poligono, largura, altura), None,
                           faixa.espessura / altura * 1000)
            degraus.append(atual)
        elif faixa.tipo == dd.PISO and atual is not None and atual.caixa_piso is None:
            atual.caixa_piso = _caixa_norm(faixa.caixa, largura, altura)
            atual.poligono_piso = _poligono_norm(faixa.poligono, largura, altura)
    return [d for d in degraus if d.caixa_espelho is not None]


def _elementos(mapa, mascara_escada, largura, altura):
    elementos = []
    area_minima = FRACAO_MINIMA_ELEMENTO * largura * altura
    caixa_escada = dd.caixa_da_mascara(mascara_escada)
    for grupo in ("corrimao", "porta", "parede", "obstaculo"):
        regiao = mapa.mascara_grupo(grupo)
        n, _rot, stats, _c = cv2.connectedComponentsWithStats(regiao.astype(np.uint8), 8)
        componentes = sorted(range(1, n), key=lambda i: -stats[i, cv2.CC_STAT_AREA])[:3]
        for i in componentes:
            if stats[i, cv2.CC_STAT_AREA] < area_minima:
                continue
            x, y, w, h = stats[i, :4]
            elementos.append(ElementoCena(grupo, f"{NOMES_ELEMENTO[grupo]} (segmentação)",
                                          _caixa_norm((x, y, x + w, y + h), largura, altura)))
    # Área livre: maior região de piso/calçada/rua encostada na base da escada
    livre = mapa.mascara_grupo("area_livre")
    if caixa_escada is not None and livre.any():
        x0, y0, x1, y1 = caixa_escada
        faixa_base = np.zeros_like(livre)
        margem = int(0.1 * (y1 - y0)) + 5
        faixa_base[int(max(0, y1 - margem)):int(min(altura, y1 + margem)), :] = True
        n, rot, stats, _c = cv2.connectedComponentsWithStats(livre.astype(np.uint8), 8)
        candidatos = [i for i in range(1, n) if (faixa_base & (rot == i)).any()
                      and stats[i, cv2.CC_STAT_AREA] >= area_minima]
        if candidatos:
            i = max(candidatos, key=lambda k: stats[k, cv2.CC_STAT_AREA])
            x, y, w, h = stats[i, :4]
            elementos.append(ElementoCena("area_livre", "piso / calçada junto à escada",
                                          _caixa_norm((x, y, x + w, y + h), largura, altura)))
    return elementos


def montar_analise(mapa, mascara, deteccao, qualidade, problemas, largura, altura,
                   usou_profundidade):
    observacoes, recomendacoes, avisos = [], [], []
    elementos = _elementos(mapa, mascara, largura, altura)
    referencias = [ReferenciaEscalaIA("porta", e.caixa, "altura", None,
                                      "Meça a altura da porta com trena para usá-la como referência.")
                   for e in elementos if e.tipo == "porta" and e.caixa is not None][:1]

    if "pouca iluminação" in problemas:
        recomendacoes.append("Fotografe com mais luz (de dia ou com iluminação artificial).")
    if any("desfocada" in p for p in problemas):
        recomendacoes.append("Segure o celular firme e toque na tela para focar nos degraus.")

    if mascara is None or not mascara.any():
        observacoes.append("O modelo de segmentação não identificou escada, degrau ou desnível "
                           "nesta imagem.")
        recomendacoes.append("Fotografe o desnível de frente, enquadrando todos os degraus.")
        return AnaliseVisual(False, False, "baixa", "indefinida", qualidade, problemas, 0, None, "",
                             [], elementos, referencias, observacoes, recomendacoes, avisos)

    caixa_escada = _caixa_norm(dd.caixa_da_mascara(mascara), largura, altura)
    probabilidade = float(mapa.confianca[mascara].mean())
    avisos.extend(deteccao.avisos)

    if deteccao.metodo_classificacao == dd.METODO_PROFUNDIDADE:
        confianca = "media" if probabilidade >= 0.5 else "baixa"
        if (probabilidade >= 0.7 and deteccao.tipo_vista == "frontal"
                and deteccao.regularidade is not None and deteccao.regularidade < 0.2):
            confianca = "alta"
    else:
        confianca = "baixa"
    if qualidade == "ruim":
        confianca = "baixa"

    degraus = construir_degraus(deteccao, largura, altura, confianca) if deteccao.faixas else []
    if deteccao.bordas:
        angulo = sum(b.angulo_graus for b in deteccao.bordas) / len(deteccao.bordas)
        orientacao = (f"Bordas dos degraus com inclinação média de {abs(angulo):.0f}° na imagem "
                      f"(vista {deteccao.tipo_vista}).")
    else:
        orientacao = ""
    observacoes.append(f"Região de escada segmentada: {100 * mascara.mean():.1f}% da imagem, "
                       f"probabilidade média {probabilidade:.2f}.")
    if deteccao.metodo_classificacao:
        observacoes.append(f"Espelhos e pisos classificados por {deteccao.metodo_classificacao}.")
    if not usou_profundidade:
        recomendacoes.append("Instale também o modelo de profundidade para diferenciar espelhos "
                             "e pisos com mais segurança.")
    if deteccao.tipo_vista == "perspectiva":
        recomendacoes.append("Para medir, fotografe de frente para a escada, com a câmera na "
                             "altura dos degraus.")
    return AnaliseVisual(
        possui_escada=True, possui_desnivel=True, confianca_deteccao=confianca,
        tipo_vista=deteccao.tipo_vista, qualidade_imagem=qualidade, problemas_imagem=problemas,
        numero_degraus_visiveis=len(degraus), caixa_escada=caixa_escada,
        orientacao_escada=orientacao, degraus=degraus, elementos=elementos,
        referencias_escala=referencias, observacoes=observacoes, recomendacoes=recomendacoes,
        avisos_validacao=avisos, metodo_classificacao=deteccao.metodo_classificacao)


def reclassificar_invertendo(resultado):
    """Inverte espelho/piso (quando a heurística de posição errou) e reconstrói os degraus."""
    deteccao = resultado.deteccao
    if deteccao is None or not deteccao.faixas:
        return resultado
    tipos_atuais = [f.tipo for f in reversed(deteccao.faixas)]
    inverter = bool(tipos_atuais) and tipos_atuais[0] == dd.ESPELHO
    dd.classificar_por_posicao(deteccao.faixas, inverter=inverter)
    deteccao.metodo_classificacao = dd.METODO_POSICAO + " (invertida pelo usuário)"
    a = resultado.analise
    largura, altura = resultado.largura_processada, resultado.altura_processada
    a.degraus = construir_degraus(deteccao, largura, altura, "baixa")
    a.numero_degraus_visiveis = len(a.degraus)
    a.metodo_classificacao = deteccao.metodo_classificacao
    a.confianca_deteccao = "baixa"
    return resultado
