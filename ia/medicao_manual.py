"""
ia/medicao_manual.py
Medição por linhas marcadas pelo usuário sobre a fotografia.

O usuário desenha segmentos (altura total, altura de degrau, largura,
comprimento ou um objeto de referência) e informa a medida REAL de pelo menos
um deles. Os demais são estimados por proporção:

    escala (cm/px) = medida_real_da_referência / comprimento_da_referência_em_px
    medida_estimada = comprimento_da_linha_em_px x escala

Por que isso é aproximado: numa foto em perspectiva, a escala muda conforme a
distância e a direção. Por isso, para cada linha, o sistema escolhe a
referência MAIS PARECIDA (mesma direção e mais próxima na imagem) e rebaixa a
confiança quando a direção ou a posição forem muito diferentes. Quanto mais
referências o usuário informar (ex.: uma vertical e uma no chão), melhor.

Módulo puro (sem interface), coordenadas em pixels da foto original.
"""

import math
from dataclasses import dataclass, field
from typing import List, Optional, Tuple

TIPOS = {
    "altura_total": "Altura total",
    "degrau": "Altura de degrau",
    "largura": "Largura",
    "comprimento": "Comprimento",
    "referencia": "Referência (outro objeto)",
}
CORES_TIPOS = {
    "altura_total": "#e63946", "degrau": "#ff9f1c", "largura": "#2ec4b6",
    "comprimento": "#3a86ff", "referencia": "#ff00ff",
}

ORIGEM_MARCACAO = "calibrada por referência (marcação na foto)"
ORIGEM_INFORMADA = "informada manualmente"

ANGULO_PARECIDO_GRAUS = 20.0
DISTANCIA_PROXIMA = 0.35          # fração da diagonal da imagem
COMPRIMENTO_MINIMO_PX = 8.0

Ponto = Tuple[float, float]


@dataclass
class Segmento:
    ident: int
    tipo: str
    p1: Ponto
    p2: Ponto
    valor_real_cm: Optional[float] = None    # preenchido = linha de referência

    @property
    def comprimento_px(self):
        return math.hypot(self.p2[0] - self.p1[0], self.p2[1] - self.p1[1])

    @property
    def angulo_graus(self):
        """Direção da linha em [0, 180): 0 = horizontal, 90 = vertical."""
        return math.degrees(math.atan2(-(self.p2[1] - self.p1[1]), self.p2[0] - self.p1[0])) % 180.0

    @property
    def ponto_medio(self):
        return ((self.p1[0] + self.p2[0]) / 2.0, (self.p1[1] + self.p2[1]) / 2.0)

    @property
    def eh_referencia(self):
        return self.valor_real_cm is not None

    @property
    def nome(self):
        return f"#{self.ident} {TIPOS.get(self.tipo, self.tipo)}"


def diferenca_angular(a, b):
    """Menor diferença entre duas direções (0 a 90 graus)."""
    d = abs(a - b) % 180.0
    return min(d, 180.0 - d)


@dataclass
class ResultadoSegmento:
    segmento: Segmento
    valor_cm: Optional[float]
    origem: str
    confianca: str
    referencia: Optional[Segmento]
    observacao: str = ""


def escolher_referencia(segmento, referencias, diagonal):
    """Referência mais parecida: direção semelhante pesa mais que proximidade."""
    melhor, melhor_pontuacao = None, None
    for ref in referencias:
        angulo = diferenca_angular(segmento.angulo_graus, ref.angulo_graus) / 90.0
        mx, my = segmento.ponto_medio
        rx, ry = ref.ponto_medio
        distancia = math.hypot(mx - rx, my - ry) / diagonal
        pontuacao = 2.0 * angulo + distancia
        if melhor_pontuacao is None or pontuacao < melhor_pontuacao:
            melhor, melhor_pontuacao = ref, pontuacao
    return melhor


def estimar_segmentos(segmentos, largura_img, altura_img):
    """Estima em cm todas as linhas a partir das linhas de referência."""
    diagonal = math.hypot(largura_img, altura_img) or 1.0
    referencias = [s for s in segmentos if s.eh_referencia and s.comprimento_px >= COMPRIMENTO_MINIMO_PX]
    resultados = []
    for seg in segmentos:
        if seg.eh_referencia:
            resultados.append(ResultadoSegmento(seg, seg.valor_real_cm, ORIGEM_INFORMADA, "alta", None,
                                                "Medida real informada (referência)."))
            continue
        if not referencias:
            resultados.append(ResultadoSegmento(
                seg, None, "não foi possível estimar", "—", None,
                "Informe a medida real de pelo menos uma linha para servir de referência."))
            continue
        ref = escolher_referencia(seg, referencias, diagonal)
        escala = ref.valor_real_cm / ref.comprimento_px
        valor = seg.comprimento_px * escala
        angulo = diferenca_angular(seg.angulo_graus, ref.angulo_graus)
        mx, my = seg.ponto_medio
        rx, ry = ref.ponto_medio
        distancia = math.hypot(mx - rx, my - ry) / diagonal
        notas = [f"Escala de {ref.nome} ({escala:.3f} cm/px).".replace(".", ",", 1)]
        confianca = "média"
        if angulo > ANGULO_PARECIDO_GRAUS:
            confianca = "baixa"
            notas.append(f"Direção diferente da referência ({angulo:.0f}°): em perspectiva, a "
                         f"escala muda com a direção. Marque uma referência na mesma direção.")
        if distancia > DISTANCIA_PROXIMA:
            confianca = "baixa"
            notas.append("Linha longe da referência na imagem: a distância até a câmera pode ser "
                         "diferente.")
        if seg.tipo == "altura_total":
            confianca = "baixa"
            notas.append("Numa escada vista de frente, a linha da base ao topo também atravessa os "
                          "pisos (vistos em escorço) e superestima a altura. Prefira marcar cada "
                          "degrau: a soma é usada automaticamente.")
        if seg.tipo == "comprimento" and ref.tipo != "comprimento" and angulo > ANGULO_PARECIDO_GRAUS:
            notas.append("Comprimentos no chão aparecem encurtados na foto: prefira medir com trena "
                         "ou usar uma referência no próprio chão (ex.: uma lajota).")
        resultados.append(ResultadoSegmento(seg, round(valor, 1), ORIGEM_MARCACAO, confianca, ref,
                                            " ".join(notas)))
    return resultados


@dataclass
class MedidaDerivada:
    valor_cm: Optional[float]
    origem: str
    confianca: str
    observacao: str = ""


@dataclass
class MedidasMarcadas:
    altura: Optional[MedidaDerivada] = None
    largura: Optional[MedidaDerivada] = None
    comprimento: Optional[MedidaDerivada] = None
    avisos: List[str] = field(default_factory=list)

    def como_dicionario(self):
        return {"altura": self.altura, "largura": self.largura, "comprimento": self.comprimento}


def _pior(confiancas):
    ordem = {"alta": 2, "média": 1, "baixa": 0}
    return min(confiancas, key=lambda c: ordem.get(c, 0)) if confiancas else "—"


def _de_resultado(resultado):
    return MedidaDerivada(resultado.valor_cm, resultado.origem, resultado.confianca, resultado.observacao)


def medidas_para_rampa(resultados):
    """Converte as linhas estimadas nas três medidas usadas no cálculo da rampa."""
    medidas = MedidasMarcadas()
    por_tipo = {}
    for r in resultados:
        if r.valor_cm is not None:
            por_tipo.setdefault(r.segmento.tipo, []).append(r)

    # Prioridade da altura: altura total MEDIDA (informada) > soma dos degraus > altura total estimada
    altura_informada = [r for r in por_tipo.get("altura_total", []) if r.origem == ORIGEM_INFORMADA]
    if altura_informada:
        medidas.altura = _de_resultado(altura_informada[-1])
    elif "degrau" in por_tipo:
        degraus = por_tipo["degrau"]
        todos_informados = all(r.origem == ORIGEM_INFORMADA for r in degraus)
        medidas.altura = MedidaDerivada(
            round(sum(r.valor_cm for r in degraus), 1),
            ORIGEM_INFORMADA if todos_informados else ORIGEM_MARCACAO,
            _pior([r.confianca for r in degraus]),
            f"Soma das alturas de {len(degraus)} degrau(s) marcado(s). Marque todos os degraus "
            f"ou a altura total.")
    elif "altura_total" in por_tipo:
        medidas.altura = _de_resultado(por_tipo["altura_total"][-1])
    if "largura" in por_tipo:
        medidas.largura = _de_resultado(max(por_tipo["largura"], key=lambda r: r.valor_cm))
    if "comprimento" in por_tipo:
        medidas.comprimento = _de_resultado(max(por_tipo["comprimento"], key=lambda r: r.valor_cm))

    for nome, medida in (("altura", medidas.altura), ("largura", medidas.largura),
                         ("comprimento", medidas.comprimento)):
        if medida is None:
            medidas.avisos.append(f"Nenhuma linha de {nome} com valor: marque-a na foto ou digite.")
        elif medida.confianca == "baixa":
            medidas.avisos.append(f"A {nome} estimada tem confiança baixa: confira com trena.")
    return medidas
