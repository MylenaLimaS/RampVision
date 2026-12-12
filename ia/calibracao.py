"""
ia/calibracao.py
Calibração geométrica: converte medidas em PIXELS para CENTÍMETROS a partir
de UMA referência real informada ou confirmada pelo usuário.

Modelo adotado (escala única)
-----------------------------
    escala (cm/px) = medida_real_cm / comprimento_da_referência_px
    medida_cm      = comprimento_px x escala

Esse modelo só é aproximadamente válido quando os elementos medidos estão
num plano paralelo ao sensor da câmera e a uma distância parecida da
referência (foto frontal para espelhos e largura; foto de perfil para pisos).
Em perspectiva, objetos mais distantes aparecem menores e uma única escala
NÃO corrige a distorção (seria preciso uma homografia, com 4 pontos de
coordenadas reais conhecidas). Por isso:
- o sistema detecta sinais de perspectiva e rebaixa a confiança;
- profundidades de piso em vista frontal não são calculadas (escorço);
- nenhum valor em cm é produzido sem calibração.

Este módulo é puro (sem interface e sem rede), o que permite testá-lo.
"""

import math
from dataclasses import dataclass, field
from typing import List, Optional

ORIGEM_IA = "estimada pela IA"
ORIGEM_PIXELS = "estimada pela IA (em pixels)"
ORIGEM_CALIBRADO = "calibrada por referência"
ORIGEM_USUARIO = "informada manualmente"
ORIGEM_INDETERMINADO = "não foi possível estimar"

CONFIANCA_MEDIA = "média"
CONFIANCA_BAIXA = "baixa"

REF_ESPELHO = "espelho"
REF_LARGURA_ESCADA = "largura_escada"
REF_OBJETO = "objeto"

LIMIAR_PERSPECTIVA = 1.15        # razão entre larguras de espelhos (maior / menor)
LIMIAR_VARIACAO_ESPELHOS = 0.25  # coeficiente de variação das alturas em px
REFERENCIA_MIN_PX = 25.0
FAIXA_ESPELHO_TIPICA_CM = (10.0, 25.0)   # só para alertar sobre valores atípicos


def caixa_em_pixels(caixa, largura_img, altura_img):
    """(ymin, xmin, ymax, xmax) normalizado 0..1000 -> (x0, y0, x1, y1) em pixels."""
    y0, x0, y1, x1 = caixa
    return (x0 / 1000.0 * largura_img, y0 / 1000.0 * altura_img,
            x1 / 1000.0 * largura_img, y1 / 1000.0 * altura_img)


def largura_px(caixa, largura_img, altura_img):
    x0, _, x1, _ = caixa_em_pixels(caixa, largura_img, altura_img)
    return x1 - x0


def altura_px(caixa, largura_img, altura_img):
    _, y0, _, y1 = caixa_em_pixels(caixa, largura_img, altura_img)
    return y1 - y0


def altura_espelho_px(degrau, largura_img, altura_img):
    """Altura do espelho em px. Usa a espessura medida no centro da faixa quando existe:
    se o degrau aparece inclinado na foto, a altura da caixa seria maior que a real."""
    espessura = getattr(degrau, "espessura_espelho", None)
    if espessura:
        return espessura / 1000.0 * altura_img
    return altura_px(degrau.caixa_espelho, largura_img, altura_img)


# ----------------------------------------------------------------------------
# Referências
# ----------------------------------------------------------------------------

@dataclass(frozen=True)
class ReferenciaCalibracao:
    tipo: str                   # REF_ESPELHO, REF_LARGURA_ESCADA ou REF_OBJETO
    indice: int                 # nº do degrau (espelho) ou posição do objeto (0, 1, ...)
    valor_cm: float


@dataclass(frozen=True)
class OpcaoReferencia:
    rotulo: str
    tipo: str
    indice: int
    valor_sugerido_cm: Optional[float]


def opcoes_referencia(analise):
    """Referências possíveis para a análise recebida (usadas na interface)."""
    opcoes = []
    for degrau in analise.degraus:
        if degrau.caixa_espelho is not None:
            opcoes.append(OpcaoReferencia(f"Altura do espelho do degrau {degrau.numero}",
                                          REF_ESPELHO, degrau.numero, None))
    if analise.caixa_escada is not None and analise.tipo_vista in ("frontal", "perspectiva"):
        opcoes.append(OpcaoReferencia("Largura da escada", REF_LARGURA_ESCADA, 0, None))
    for indice, ref in enumerate(analise.referencias_escala):
        opcoes.append(OpcaoReferencia(f"{ref.dimensao.capitalize()} de: {ref.descricao}",
                                      REF_OBJETO, indice, ref.valor_sugerido_cm))
    return opcoes


@dataclass
class Calibracao:
    referencia: ReferenciaCalibracao
    descricao: str
    cm_por_px: float
    direcao: str                # "vertical" ou "horizontal"
    comprimento_px: float
    confianca: str
    avisos: List[str] = field(default_factory=list)


def indicar_perspectiva(analise, largura_img, altura_img):
    """True quando há sinais de perspectiva (vista oblíqua ou espelhos de larguras diferentes)."""
    if analise.tipo_vista == "perspectiva":
        return True
    larguras = [largura_px(d.caixa_espelho, largura_img, altura_img)
                for d in analise.degraus if d.caixa_espelho is not None]
    larguras = [w for w in larguras if w > 0]
    return len(larguras) >= 2 and max(larguras) / min(larguras) > LIMIAR_PERSPECTIVA


def calibrar(analise, largura_img, altura_img, referencia):
    """Calcula a escala cm/px. Levanta ValueError com mensagem amigável se não for possível."""
    if not isinstance(referencia.valor_cm, (int, float)) or not math.isfinite(referencia.valor_cm):
        raise ValueError("Informe a medida real da referência em centímetros.")
    if referencia.valor_cm <= 0:
        raise ValueError("A medida real da referência deve ser maior que zero.")
    if referencia.valor_cm > 2000:
        raise ValueError("Medida de referência acima de 20 m: confira se está em centímetros.")

    if referencia.tipo == REF_ESPELHO:
        degrau = next((d for d in analise.degraus if d.numero == referencia.indice), None)
        if degrau is None or degrau.caixa_espelho is None:
            raise ValueError(f"O degrau {referencia.indice} não tem espelho delimitado.")
        comprimento = altura_espelho_px(degrau, largura_img, altura_img)
        direcao, descricao = "vertical", f"altura do espelho do degrau {referencia.indice}"
    elif referencia.tipo == REF_LARGURA_ESCADA:
        if analise.caixa_escada is None:
            raise ValueError("A IA não delimitou os limites da escada.")
        comprimento = largura_px(analise.caixa_escada, largura_img, altura_img)
        direcao, descricao = "horizontal", "largura da escada"
    elif referencia.tipo == REF_OBJETO:
        if not 0 <= referencia.indice < len(analise.referencias_escala):
            raise ValueError("Objeto de referência inexistente.")
        objeto = analise.referencias_escala[referencia.indice]
        if objeto.dimensao == "largura":
            comprimento = largura_px(objeto.caixa, largura_img, altura_img)
            direcao = "horizontal"
        else:
            comprimento = altura_px(objeto.caixa, largura_img, altura_img)
            direcao = "vertical"
        descricao = f"{objeto.dimensao} de {objeto.descricao}"
    else:
        raise ValueError(f"Tipo de referência desconhecido: {referencia.tipo}")

    avisos = []
    confianca = CONFIANCA_MEDIA
    if comprimento < REFERENCIA_MIN_PX:
        raise ValueError(f"A referência ocupa só {comprimento:.0f} px na imagem; é pequena "
                         f"demais para calibrar. Use uma foto mais próxima.")
    if comprimento < 60:
        confianca = CONFIANCA_BAIXA
        avisos.append("Referência pequena na imagem: erros de 1 ou 2 px já alteram bastante a escala.")
    if analise.tipo_vista in ("perspectiva", "indefinida", "superior"):
        confianca = CONFIANCA_BAIXA
        avisos.append(f"Vista '{analise.tipo_vista}': uma única referência não corrige a "
                      f"perspectiva. Prefira uma foto frontal (ou de perfil para os pisos).")
    elif indicar_perspectiva(analise, largura_img, altura_img):
        confianca = CONFIANCA_BAIXA
        avisos.append("Os espelhos têm larguras diferentes na imagem, indicando perspectiva: "
                      "degraus mais distantes tendem a ser subestimados.")

    return Calibracao(referencia, descricao, referencia.valor_cm / comprimento, direcao,
                      comprimento, confianca, avisos)


# ----------------------------------------------------------------------------
# Estimativas
# ----------------------------------------------------------------------------

@dataclass
class Estimativa:
    grandeza: str
    valor: object               # número, texto ou None
    unidade: str
    confianca: str
    origem: str
    observacao: str = ""


@dataclass
class ResultadoEstimativas:
    estimativas: List[Estimativa]
    altura_total_cm: Optional[float]
    largura_cm: Optional[float]
    perspectiva_provavel: bool
    calibrado: bool
    avisos: List[str] = field(default_factory=list)


def _confianca_ia(texto):
    return {"alta": "alta", "media": CONFIANCA_MEDIA, "baixa": CONFIANCA_BAIXA}.get(texto, CONFIANCA_BAIXA)


def _rebaixar(confianca_a, confianca_b):
    ordem = {"alta": 2, CONFIANCA_MEDIA: 1, CONFIANCA_BAIXA: 0}
    return confianca_a if ordem.get(confianca_a, 0) <= ordem.get(confianca_b, 0) else confianca_b


def _medida(grandeza, px, calibracao, direcao_medida, confianca_deteccao, eh_referencia=False,
            observacao="", vista="indefinida"):
    """Cria a Estimativa em px (sem calibração) ou em cm (com calibração)."""
    if calibracao is None:
        return Estimativa(grandeza, round(px, 1), "px", confianca_deteccao, ORIGEM_PIXELS,
                          observacao or "Sem calibração: não convertido para centímetros.")
    if eh_referencia:
        return Estimativa(grandeza, round(calibracao.referencia.valor_cm, 1), "cm", "alta",
                          ORIGEM_USUARIO, "Medida usada como referência de escala.")
    confianca = _rebaixar(calibracao.confianca, confianca_deteccao)
    nota = observacao
    if calibracao.direcao != direcao_medida:
        nota = (nota + " " if nota else "") + (
            f"Escala obtida na direção {calibracao.direcao} e aplicada na {direcao_medida}")
        if vista == "frontal":
            # Em foto frontal, espelhos e largura estão no mesmo plano: a escala vale nas duas direções.
            nota += " (válido aproximadamente porque a vista é frontal)."
        else:
            confianca = CONFIANCA_BAIXA
            nota += "; em perspectiva isso não é confiável."
    return Estimativa(grandeza, round(px * calibracao.cm_por_px, 1), "cm", confianca,
                      ORIGEM_CALIBRADO, nota)


def estimar(analise, largura_img, altura_img, calibracao=None):
    """Monta a tabela de estimativas com valor, unidade, confiança e origem."""
    est = []
    avisos = []
    lateral = analise.tipo_vista == "lateral"
    perspectiva = indicar_perspectiva(analise, largura_img, altura_img)
    conf_det = _confianca_ia(analise.confianca_deteccao)
    ref = calibracao.referencia if calibracao else None

    est.append(Estimativa("Quantidade de degraus", analise.numero_degraus_visiveis, "degraus",
                          conf_det, ORIGEM_IA, "Contagem dos degraus delimitados."))

    alturas_px, alturas_cm = [], []
    pisos_px = []
    for degrau in analise.degraus:
        conf_degrau = _rebaixar(conf_det, _confianca_ia(degrau.confianca))
        if degrau.caixa_espelho is not None:
            px = altura_espelho_px(degrau, largura_img, altura_img)
            alturas_px.append(px)
            e = _medida(f"Altura do espelho {degrau.numero}", px, calibracao, "vertical",
                        conf_degrau, vista=analise.tipo_vista,
                        eh_referencia=bool(ref and ref.tipo == REF_ESPELHO
                                           and ref.indice == degrau.numero))
            est.append(e)
            if e.unidade == "cm":
                alturas_cm.append(e.valor)
        else:
            est.append(Estimativa(f"Altura do espelho {degrau.numero}", None, "—", "—",
                                  ORIGEM_INDETERMINADO, "Espelho não delimitado pela IA."))

        if lateral and degrau.caixa_piso is not None:
            px = largura_px(degrau.caixa_piso, largura_img, altura_img)
            pisos_px.append(px)
            est.append(_medida(f"Profundidade do piso {degrau.numero}", px, calibracao,
                               "horizontal", conf_degrau))
        else:
            motivo = ("Piso não delimitado pela IA." if lateral else
                      "Em vista frontal ou em perspectiva o piso aparece encurtado (escorço). "
                      "Meça no local ou fotografe a escada de perfil.")
            est.append(Estimativa(f"Profundidade do piso {degrau.numero}", None, "—", "—",
                                  ORIGEM_INDETERMINADO, motivo))

    # Largura da escada
    largura_cm = None
    if analise.caixa_escada is not None and not lateral:
        px = largura_px(analise.caixa_escada, largura_img, altura_img)
        e = _medida("Largura aparente da escada", px, calibracao, "horizontal", conf_det,
                    eh_referencia=bool(ref and ref.tipo == REF_LARGURA_ESCADA),
                    observacao="Distorcida se a foto estiver em perspectiva." if perspectiva else "",
                    vista=analise.tipo_vista)
        est.append(e)
        if e.unidade == "cm":
            largura_cm = e.valor
    else:
        est.append(Estimativa("Largura aparente da escada", None, "—", "—", ORIGEM_INDETERMINADO,
                              "Não visível em vista lateral." if lateral else
                              "Limites da escada não delimitados."))

    # Altura total = soma dos espelhos
    altura_total_cm = None
    todos_espelhos = bool(analise.degraus) and all(d.caixa_espelho for d in analise.degraus)
    if todos_espelhos:
        soma_px = sum(alturas_px)
        if calibracao is None:
            est.append(Estimativa("Altura total do desnível", round(soma_px, 1), "px", conf_det,
                                  ORIGEM_PIXELS, "Soma das alturas dos espelhos, sem calibração."))
        else:
            altura_total_cm = round(sum(alturas_cm), 1)
            conf = min((e.confianca for e in est if e.grandeza.startswith("Altura do espelho")
                        and e.origem == ORIGEM_CALIBRADO), key=lambda c: {"alta": 2, CONFIANCA_MEDIA: 1}.get(c, 0),
                       default="alta")
            est.append(Estimativa("Altura total do desnível", altura_total_cm, "cm", conf,
                                  ORIGEM_CALIBRADO, "Soma das alturas dos espelhos. Confirme com trena."))
    else:
        est.append(Estimativa("Altura total do desnível", None, "—", "—", ORIGEM_INDETERMINADO,
                              "Nem todos os espelhos foram delimitados." if analise.degraus
                              else "Nenhum degrau delimitado."))

    # Comprimento ocupado e inclinação (só em vista lateral)
    if lateral and pisos_px and len(pisos_px) == len(analise.degraus):
        est.append(_medida("Comprimento total da escada", sum(pisos_px), calibracao, "horizontal",
                           conf_det, observacao="Soma das profundidades dos pisos."))
        if alturas_px:
            angulo = math.degrees(math.atan2(sum(alturas_px), sum(pisos_px)))
            est.append(Estimativa("Inclinação da escada", round(angulo, 1), "graus",
                                  CONFIANCA_BAIXA if perspectiva else CONFIANCA_MEDIA, ORIGEM_PIXELS,
                                  "Razão entre pixels: não depende da calibração."))
    else:
        est.append(Estimativa("Comprimento total da escada", None, "—", "—", ORIGEM_INDETERMINADO,
                              "Só é estimável em foto de perfil (vista lateral)."))
    if analise.orientacao_escada:
        est.append(Estimativa("Orientação visual", analise.orientacao_escada, "—", conf_det,
                              ORIGEM_IA))

    # Elementos do entorno
    for tipo, nome in (("corrimao", "Corrimão"), ("parede", "Paredes"),
                       ("guarda_corpo", "Guarda-corpo"), ("obstaculo", "Obstáculos"),
                       ("area_livre", "Áreas livres")):
        itens = [e for e in analise.elementos if e.tipo == tipo]
        valor = f"sim ({len(itens)})" if itens else "não identificado"
        nota = "; ".join(e.descricao for e in itens)[:160]
        est.append(Estimativa(nome, valor, "—", conf_det, ORIGEM_IA, nota))

    # Alertas de consistência
    if len(alturas_px) >= 2:
        media = sum(alturas_px) / len(alturas_px)
        desvio = math.sqrt(sum((a - media) ** 2 for a in alturas_px) / len(alturas_px))
        if media > 0 and desvio / media > LIMIAR_VARIACAO_ESPELHOS:
            avisos.append("As alturas dos espelhos variam muito na imagem: degraus irregulares "
                          "ou efeito de perspectiva. Confira as medidas no local.")
    if calibracao is not None:
        avisos.extend(calibracao.avisos)
        for e in est:
            if (e.grandeza.startswith("Altura do espelho") and e.origem == ORIGEM_CALIBRADO
                    and not FAIXA_ESPELHO_TIPICA_CM[0] <= e.valor <= FAIXA_ESPELHO_TIPICA_CM[1]):
                avisos.append(f"{e.grandeza} ≈ {e.valor:.1f} cm é um valor atípico para degraus; "
                              f"revise a referência de calibração.")
    return ResultadoEstimativas(est, altura_total_cm, largura_cm, perspectiva,
                                calibracao is not None, avisos)


# ----------------------------------------------------------------------------
# Mensagens de situação para a interface
# ----------------------------------------------------------------------------

@dataclass(frozen=True)
class Mensagem:
    nivel: str        # "sucesso", "aviso", "erro" ou "info"
    titulo: str
    texto: str


def mensagens_situacao(analise, estimativas):
    msgs = []
    if not analise.possui_escada:
        msgs.append(Mensagem(
            "aviso", "Nenhuma escada identificada",
            "A IA local não identificou escada, degrau ou desnível nesta fotografia. Confira se "
            "a foto mostra o local correto. Você ainda pode informar as medidas manualmente."))
    elif not analise.degraus:
        msgs.append(Mensagem(
            "aviso", "Degraus não delimitados",
            "A IA identificou uma região de escada, mas não conseguiu separar os degraus "
            "(bordas pouco visíveis, foto distante, escura ou muito inclinada). Use a aba "
            "“Marcar medidas na foto”: desenhe as linhas de altura, largura e comprimento e "
            "informe a medida real de uma delas."))
    else:
        msgs.append(Mensagem(
            "sucesso", "Imagem analisada com sucesso",
            f"{analise.numero_degraus_visiveis} degrau(s) delimitado(s); vista "
            f"{analise.tipo_vista}; confiança da detecção: {analise.confianca_deteccao}."))

    if analise.qualidade_imagem == "ruim" or analise.problemas_imagem:
        problemas = ", ".join(analise.problemas_imagem) or "qualidade insuficiente"
        msgs.append(Mensagem("aviso" if analise.qualidade_imagem == "ruim" else "info",
                             "Imagem com baixa qualidade" if analise.qualidade_imagem == "ruim"
                             else "Observações sobre a imagem",
                             f"Problemas apontados: {problemas}."))

    if analise.degraus and not estimativas.calibrado:
        msgs.append(Mensagem(
            "info", "Calibração necessária",
            "Não foi possível determinar a altura real dos degraus apenas pela fotografia: ela "
            "não tem escala conhecida. Para estimar centímetros, informe a altura de um dos "
            "degraus medida com trena (ou a largura da escada) em “Calibração”."))
    if estimativas.perspectiva_provavel and analise.degraus:
        msgs.append(Mensagem(
            "aviso", "Distorção de perspectiva",
            "A foto parece oblíqua. Mesmo calibradas, as medidas podem ter erro grande. "
            "Para melhor resultado, fotografe de frente, na altura dos degraus."))
    if estimativas.calibrado and estimativas.altura_total_cm is None:
        msgs.append(Mensagem(
            "aviso", "Dimensões insuficientes para cálculo",
            "Não foi possível somar a altura de todos os degraus. Meça a altura total do "
            "desnível no local e digite-a no campo correspondente."))
    msgs.append(Mensagem(
        "info", "Comprimento disponível",
        "O espaço livre em frente ao degrau não pode ser obtido da fotografia. Meça-o no "
        "local e informe-o antes de calcular a rampa."))
    return msgs
