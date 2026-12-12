"""
ia/deteccao_degraus.py
Delimitação geométrica dos degraus com OpenCV, DENTRO da região que a rede
de segmentação marcou como escada.

Divisão de papéis (importante para a apresentação):
- a rede neural de segmentação decide SE há escada e ONDE ela está;
- este módulo (visão computacional clássica) encontra as BORDAS dos degraus
  (linhas quase horizontais e paralelas) e forma as faixas entre elas;
- a rede de profundidade (quando instalada) decide se cada faixa é um
  ESPELHO (face vertical) ou um PISO (superfície horizontal).

Pipeline: CLAHE -> Canny (limiares automáticos) -> HoughLinesP -> filtro de
ângulo -> agrupamento das linhas por altura -> faixas entre bordas vizinhas ->
classificação das faixas.
"""

import math
from dataclasses import dataclass, field
from typing import List, Optional, Tuple

import cv2
import numpy as np

ANGULO_MAXIMO_GRAUS = 25.0
COBERTURA_MINIMA = 0.35          # fração da largura da escada que a borda precisa cobrir
FRACAO_MINIMA_NA_MASCARA = 0.5
RAZAO_MINIMA_PROFUNDIDADE = 1.6  # separação mínima entre gradientes de pisos e espelhos
CONTRASTE_RELATIVO_MINIMO = 0.35 # borda precisa ter ao menos 35% do contraste da borda mais forte

ESPELHO = "espelho"
PISO = "piso"
INDEFINIDA = "indefinida"

METODO_PROFUNDIDADE = "profundidade (rede neural)"
METODO_POSICAO = "posição (heurística: faixa mais baixa = espelho)"


@dataclass
class Borda:
    inclinacao: float      # dy/dx na imagem
    y_referencia: float    # y em x_referencia
    x_referencia: float
    x_min: float
    x_max: float
    comprimento: float     # soma dos segmentos agrupados
    contraste: float = 0.0  # diferença de brilho entre os dois lados da borda

    def y_em(self, x):
        return self.y_referencia + self.inclinacao * (x - self.x_referencia)

    @property
    def angulo_graus(self):
        return math.degrees(math.atan(self.inclinacao))


@dataclass
class Faixa:
    poligono: List[Tuple[float, float]]
    caixa: Tuple[float, float, float, float]    # x0, y0, x1, y1
    espessura: float                            # altura vertical no centro (px)
    gradiente: Optional[float] = None
    tipo: str = INDEFINIDA


@dataclass
class ResultadoDegraus:
    bordas: List[Borda]
    faixas: List[Faixa]                         # de cima para baixo
    tipo_vista: str
    metodo_classificacao: Optional[str]
    regularidade: Optional[float]               # coeficiente de variação das espessuras
    caixa_escada: Optional[Tuple[float, float, float, float]]
    avisos: List[str] = field(default_factory=list)


def caixa_da_mascara(mascara):
    pontos = cv2.findNonZero(mascara.astype(np.uint8))
    if pontos is None:
        return None
    x, y, w, h = cv2.boundingRect(pontos)
    return (float(x), float(y), float(x + w), float(y + h))


def maior_componente(mascara, area_minima=0):
    """Mantém só a maior região conectada da máscara (remove ruído da segmentação)."""
    mascara8 = mascara.astype(np.uint8)
    n, rotulos, stats, _ = cv2.connectedComponentsWithStats(mascara8, connectivity=8)
    if n <= 1:
        return np.zeros_like(mascara, dtype=bool)
    indice = 1 + int(np.argmax(stats[1:, cv2.CC_STAT_AREA]))
    if stats[indice, cv2.CC_STAT_AREA] < area_minima:
        return np.zeros_like(mascara, dtype=bool)
    return rotulos == indice


def _limiares_canny(cinza):
    mediana = float(np.median(cinza))
    return int(max(10, 0.66 * mediana)), int(min(255, max(40, 1.33 * mediana)))


def detectar_bordas(rgb, mascara):
    """Linhas de borda dos degraus, ordenadas de cima para baixo."""
    caixa = caixa_da_mascara(mascara)
    if caixa is None:
        return [], None
    x0, y0, x1, y1 = caixa
    largura_roi, altura_roi = x1 - x0, y1 - y0
    if largura_roi < 20 or altura_roi < 10:
        return [], caixa

    cinza_original = cv2.cvtColor(rgb, cv2.COLOR_RGB2GRAY)
    suavizada = cv2.GaussianBlur(cinza_original, (7, 7), 0)
    cinza = cv2.createCLAHE(clipLimit=2.0, tileGridSize=(8, 8)).apply(cinza_original)
    cinza = cv2.GaussianBlur(cinza, (5, 5), 0)
    regiao = mascara.astype(np.uint8)
    nucleo = max(3, int(0.03 * max(largura_roi, altura_roi)) | 1)
    regiao_dilatada = cv2.dilate(regiao, np.ones((nucleo, nucleo), np.uint8))
    baixo, alto = _limiares_canny(cinza[regiao > 0])
    bordas = cv2.Canny(cinza, baixo, alto)
    bordas[regiao_dilatada == 0] = 0

    linhas = cv2.HoughLinesP(bordas, 1, np.pi / 180, threshold=max(20, int(0.12 * largura_roi)),
                             minLineLength=max(15, 0.2 * largura_roi),
                             maxLineGap=max(5, 0.05 * largura_roi))
    if linhas is None:
        return [], caixa

    x_ref = (x0 + x1) / 2.0
    candidatas = []
    # OpenCV 4 devolve (N, 1, 4) e OpenCV 5 devolve (N, 4): reshape aceita os dois
    for xa, ya, xb, yb in np.asarray(linhas).reshape(-1, 4).astype(float):
        if xb < xa:
            xa, ya, xb, yb = xb, yb, xa, ya
        dx = xb - xa
        if dx < 1:
            continue
        m = (yb - ya) / dx
        if abs(math.degrees(math.atan(m))) > ANGULO_MAXIMO_GRAUS:
            continue
        candidatas.append((ya + m * (x_ref - xa), m, xa, xb, math.hypot(dx, yb - ya)))
    candidatas.sort(key=lambda c: c[0])

    tolerancia = max(4.0, 0.025 * altura_roi)
    grupos = []
    for c in candidatas:
        if grupos:
            g = grupos[-1]
            y_medio = sum(i[0] * i[4] for i in g) / sum(i[4] for i in g)
            m_medio = sum(i[1] * i[4] for i in g) / sum(i[4] for i in g)
            if abs(c[0] - y_medio) <= tolerancia and abs(c[1] - m_medio) <= 0.12:
                g.append(c)
                continue
        grupos.append([c])

    resultado = []
    for g in grupos:
        peso = sum(i[4] for i in g)
        borda = Borda(inclinacao=sum(i[1] * i[4] for i in g) / peso,
                      y_referencia=sum(i[0] * i[4] for i in g) / peso, x_referencia=x_ref,
                      x_min=min(i[2] for i in g), x_max=max(i[3] for i in g), comprimento=peso)
        if (borda.x_max - borda.x_min) / largura_roi < COBERTURA_MINIMA:
            continue
        amostras = np.linspace(borda.x_min, borda.x_max, 15)
        dentro = 0
        for x in amostras:
            xi = int(np.clip(round(x), 0, mascara.shape[1] - 1))
            yi = int(np.clip(round(borda.y_em(x)), 0, mascara.shape[0] - 1))
            dentro += regiao_dilatada[yi, xi] > 0
        if dentro / len(amostras) >= FRACAO_MINIMA_NA_MASCARA:
            borda.contraste = _contraste_da_borda(suavizada, borda)
            resultado.append(borda)
    # Remove bordas fracas (ruído, textura do piso, rachaduras)
    if resultado:
        mais_forte = max(b.contraste for b in resultado)
        resultado = [b for b in resultado
                     if b.contraste >= max(4.0, CONTRASTE_RELATIVO_MINIMO * mais_forte)]
    return resultado, caixa


def _contraste_da_borda(cinza, borda, deslocamento=5):
    """Mediana da diferença de brilho entre logo acima e logo abaixo da borda."""
    altura, largura = cinza.shape
    diferencas = []
    for x in np.linspace(borda.x_min, borda.x_max, 25):
        xi = int(np.clip(round(x), 0, largura - 1))
        y = borda.y_em(x)
        ya = int(np.clip(round(y - deslocamento), 0, altura - 1))
        yb = int(np.clip(round(y + deslocamento), 0, altura - 1))
        diferencas.append(abs(float(cinza[ya, xi]) - float(cinza[yb, xi])))
    return float(np.median(diferencas))


def borda_interna(borda, mascara, distancia):
    """True se houver região de escada logo acima E logo abaixo da borda.

    Bordas só no contorno da região separam escada e fundo; sozinhas, não provam
    que existam degraus (ex.: rampa lisa ou muro segmentados como escada)."""
    altura, largura = mascara.shape
    dentro = 0
    amostras = np.linspace(borda.x_min, borda.x_max, 15)
    for x in amostras:
        xi = int(np.clip(round(x), 0, largura - 1))
        y = borda.y_em(x)
        acima = mascara[int(np.clip(round(y - distancia), 0, altura - 1)), xi]
        abaixo = mascara[int(np.clip(round(y + distancia), 0, altura - 1)), xi]
        dentro += bool(acima and abaixo)
    return dentro / len(amostras) >= 0.5


def montar_faixas(bordas, mascara, largura_roi):
    """Cria uma faixa entre cada par de bordas vizinhas."""
    faixas = []
    regiao = mascara.astype(np.uint8)
    for cima, baixo in zip(bordas[:-1], bordas[1:]):
        xa, xb = max(cima.x_min, baixo.x_min), min(cima.x_max, baixo.x_max)
        if xb - xa < 0.25 * largura_roi:
            continue
        xc = (xa + xb) / 2.0
        espessura = baixo.y_em(xc) - cima.y_em(xc)
        if espessura < 3:
            continue
        poligono = [(xa, cima.y_em(xa)), (xb, cima.y_em(xb)), (xb, baixo.y_em(xb)), (xa, baixo.y_em(xa))]
        contorno = np.array(poligono, dtype=np.int32)
        area = np.zeros_like(regiao)
        cv2.fillPoly(area, [contorno], 1)
        total = int(area.sum())
        if total == 0 or (area & regiao).sum() / total < FRACAO_MINIMA_NA_MASCARA:
            continue
        ys = [p[1] for p in poligono]
        faixas.append(Faixa(poligono, (xa, min(ys), xb, max(ys)), espessura))
    return faixas


def profundidade_plausivel(profundidade, mascara, correlacao_minima=0.3):
    """Coerência física global: numa cena com chão, quanto mais baixo na imagem, mais perto
    da câmera. Dentro da escada, a profundidade inversa deve crescer com y."""
    ys, xs = np.nonzero(mascara)
    if ys.size < 50:
        return False
    passo = max(1, ys.size // 20000)
    valores = profundidade[ys[::passo], xs[::passo]]
    if float(np.std(valores)) < 1e-6:
        return False
    return float(np.corrcoef(ys[::passo], valores)[0, 1]) >= correlacao_minima


def classificar_por_profundidade(faixas, profundidade):
    """Gradiente vertical da profundidade dentro de cada faixa: alto = piso; baixo = espelho.

    Devolve True se a separação entre os dois grupos for clara.
    """
    if profundidade is None or len(faixas) < 2:
        return False
    gradiente_com_sinal = cv2.Sobel(profundidade.astype(np.float32), cv2.CV_32F, 0, 1, ksize=3)
    gradiente = np.abs(gradiente_com_sinal)
    valores, sinais = [], []
    for faixa in faixas:
        # usa só o miolo da faixa (longe das bordas, onde o gradiente é sempre alto)
        (xa, ya), (xb, yb), (xb2, yb2), (xa2, ya2) = faixa.poligono
        margem = 0.25
        miolo = [(xa, ya + margem * (ya2 - ya)), (xb, yb + margem * (yb2 - yb)),
                 (xb2, yb2 - margem * (yb2 - yb)), (xa2, ya2 - margem * (ya2 - ya))]
        area = np.zeros(profundidade.shape, np.uint8)
        cv2.fillPoly(area, [np.array(miolo, dtype=np.int32)], 1)
        amostra = gradiente[area > 0]
        valor = float(np.median(amostra)) if amostra.size else 0.0
        faixa.gradiente = valor
        valores.append(valor)
        sinais.append(float(np.median(gradiente_com_sinal[area > 0])) if amostra.size else 0.0)

    ordenados = sorted(valores)
    lacunas = [(ordenados[i + 1] - ordenados[i], i) for i in range(len(ordenados) - 1)]
    _, corte = max(lacunas)
    limiar = (ordenados[corte] + ordenados[corte + 1]) / 2.0
    baixos = [v for v in valores if v <= limiar]
    altos = [v for v in valores if v > limiar]
    media_baixos = max(sum(baixos) / len(baixos), 1e-6)
    media_altos = sum(altos) / len(altos)
    if media_altos / media_baixos < RAZAO_MINIMA_PROFUNDIDADE:
        return False
    tipos = [PISO if v > limiar else ESPELHO for v in valores]
    # Coerência física 1: num piso, a superfície se aproxima da câmera ao descer na imagem,
    # então a profundidade inversa CRESCE com y (gradiente positivo).
    sinais_pisos = [g for g, t in zip(sinais, tipos) if t == PISO]
    if not sinais_pisos or sum(g > 0 for g in sinais_pisos) / len(sinais_pisos) < 0.75:
        return False
    # Coerência física 2: espelhos e pisos se alternam.
    if len(tipos) >= 3:
        alternancias = sum(a != b for a, b in zip(tipos, tipos[1:])) / (len(tipos) - 1)
        if alternancias < 0.75:
            return False
    for faixa, tipo in zip(faixas, tipos):
        faixa.tipo = tipo
    return True


def classificar_por_posicao(faixas, inverter=False):
    """Heurística: da faixa mais baixa para cima, alterna espelho/piso."""
    for indice, faixa in enumerate(reversed(faixas)):
        eh_espelho = (indice % 2 == 0) != inverter
        faixa.tipo = ESPELHO if eh_espelho else PISO


def avaliar_vista(bordas):
    """'frontal' quando as bordas são horizontais, paralelas e de comprimento parecido."""
    if len(bordas) < 2:
        return "indefinida"
    angulos = [b.angulo_graus for b in bordas]
    media_abs = sum(abs(a) for a in angulos) / len(angulos)
    dispersao = float(np.std(angulos))
    extensoes = [b.x_max - b.x_min for b in bordas]
    razao = max(extensoes) / max(min(extensoes), 1e-6)
    if media_abs < 6 and dispersao < 3 and razao < 1.25:
        return "frontal"
    return "perspectiva"


def regularidade(faixas):
    espessuras = [f.espessura for f in faixas if f.tipo == ESPELHO]
    if len(espessuras) < 2:
        return None
    media = sum(espessuras) / len(espessuras)
    return float(np.std(espessuras) / media) if media > 0 else None


def detectar_degraus(rgb, mascara_escada, profundidade=None):
    """Executa o pipeline geométrico. `mascara_escada` vem da segmentação."""
    bordas, caixa = detectar_bordas(rgb, mascara_escada)
    avisos = []
    if caixa is None:
        return ResultadoDegraus([], [], "indefinida", None, None, None,
                                ["A segmentação não marcou nenhuma região de escada."])
    largura_roi = caixa[2] - caixa[0]
    distancia = max(3.0, 0.02 * (caixa[3] - caixa[1]))
    if not any(borda_interna(b, mascara_escada, distancia) for b in bordas):
        avisos.append("Só o contorno da região de escada foi encontrado, sem bordas internas de "
                      "degraus: não é possível afirmar quantos degraus existem.")
        return ResultadoDegraus(bordas, [], avaliar_vista(bordas), None, None, caixa, avisos)
    faixas = montar_faixas(bordas, mascara_escada, largura_roi) if len(bordas) >= 2 else []
    if not faixas:
        avisos.append("Não foi possível encontrar bordas de degraus suficientes dentro da região "
                      "da escada (foto escura, desfocada, distante ou degraus pouco contrastados).")
        return ResultadoDegraus(bordas, [], avaliar_vista(bordas), None, None, caixa, avisos)

    if (profundidade is not None and profundidade_plausivel(profundidade, mascara_escada)
            and classificar_por_profundidade(faixas, profundidade)):
        metodo = METODO_PROFUNDIDADE
    else:
        classificar_por_posicao(faixas)
        metodo = METODO_POSICAO
        if profundidade is not None:
            avisos.append("A profundidade estimada não separou claramente espelhos e pisos; foi "
                          "usada a heurística de posição. Confira as marcações.")
        else:
            avisos.append("Modelo de profundidade não instalado: espelhos e pisos foram "
                          "classificados pela posição (heurística). Confira as marcações.")
    cv = regularidade(faixas)
    if cv is not None and cv > 0.35:
        avisos.append("As alturas dos espelhos variam muito na imagem: pode haver bordas não "
                      "detectadas ou forte perspectiva.")
    return ResultadoDegraus(bordas, faixas, avaliar_vista(bordas), metodo, cv, caixa, avisos)
