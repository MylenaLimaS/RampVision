"""
grafica/renderizacao.py
Primitivas gráficas, projeção mundo->tela e os dois "backends" de desenho.

Por que existe este módulo (ajuste em relação à estrutura inicial)
-----------------------------------------------------------------
A mesma cena precisa ser desenhada em dois lugares: no Canvas do Tkinter
(tela) e numa imagem do Pillow (exportação PNG para a pasta resultados/).
Para não duplicar o desenho, a cena é descrita uma única vez em
coordenadas do MUNDO (centímetros, eixo y para cima) e este módulo:

1. projeta as primitivas para coordenadas de TELA (pixels) usando a matriz
   de transformação de grafica/transformacoes.py;
2. entrega as primitivas projetadas ao backend escolhido (Canvas ou Pillow).

Esse é o mesmo princípio dos pipelines gráficos reais: modelo -> transformação
de visualização -> rasterização.
"""

import math
import tkinter as tk
from dataclasses import dataclass, field
from functools import lru_cache
from typing import List, Optional, Sequence, Tuple

from PIL import Image, ImageDraw, ImageFont

from grafica.transformacoes import (
    aplicar,
    aplicar_em_pontos,
    criar_transformacao_mundo_tela,
    inverter_afim,
)

FONTE_PADRAO = "Segoe UI"     # fonte do Windows; o Tk usa uma substituta se não existir
PADRAO_TRACEJADO = (6, 4)

Ponto = Tuple[float, float]


# --------------------------------------------------------------------------
# Primitivas em coordenadas do MUNDO (cm)
# --------------------------------------------------------------------------

@dataclass
class Poligono:
    pontos: Sequence[Ponto]
    preenchimento: str = ""
    contorno: str = "#000000"
    espessura: float = 1.0
    tracejado: bool = False


@dataclass
class Linha:
    pontos: Sequence[Ponto]
    cor: str = "#000000"
    espessura: float = 1.0
    tracejado: bool = False
    seta: Optional[str] = None  # None, "inicio", "fim" ou "ambas"


@dataclass
class Circulo:
    centro: Ponto
    raio: float                  # em cm (é escalado junto com o desenho)
    preenchimento: str = ""
    contorno: str = "#000000"
    espessura: float = 1.0


@dataclass
class Texto:
    posicao: Ponto
    texto: str
    cor: str = "#1f2933"
    tamanho: int = 9
    negrito: bool = False
    ancora: str = "center"       # convenção do Tk: n, s, e, w, ne, nw, se, sw, center
    deslocamento_px: Tuple[float, float] = (0.0, 0.0)


@dataclass
class TextoAlinhado:
    """Texto girado para acompanhar o segmento p1-p2 (ex.: rótulo da inclinação)."""
    p1: Ponto
    p2: Ponto
    texto: str
    cor: str = "#1f2933"
    tamanho: int = 9
    negrito: bool = False
    afastamento_px: float = 12.0  # positivo = acima do segmento


@dataclass
class Cota:
    """Linha de cota com setas nas duas pontas e texto da medida."""
    p1: Ponto
    p2: Ponto
    texto: str
    deslocamento_px: Tuple[float, float] = (0.0, 30.0)
    cor: str = "#334e68"
    tamanho: int = 9


@dataclass
class ArcoAngulo:
    """Arco indicando o ângulo entre a horizontal e o segmento vertice->p_lado."""
    vertice: Ponto
    p_lado: Ponto
    raio_px: float = 40.0
    cor: str = "#c2410c"
    texto: str = ""


@dataclass
class ItemLegenda:
    cor: str
    texto: str
    estilo: str = "area"   # "area", "linha" ou "tracejado"


@dataclass
class Cena:
    primitivas: List[object]
    limites: Tuple[float, float, float, float]          # xmin, ymin, xmax, ymax (cm)
    titulo: str = ""
    margens: Tuple[float, float, float, float] = (40, 90, 60, 110)
    legenda: List[ItemLegenda] = field(default_factory=list)
    mostrar_escala: bool = True
    fundo: str = "#ffffff"


# --------------------------------------------------------------------------
# Projeção: mundo -> tela
# --------------------------------------------------------------------------

def angulo_visual_graus(q1, q2):
    """Ângulo do segmento na tela, medido no sentido anti-horário visual."""
    return math.degrees(math.atan2(-(q2[1] - q1[1]), q2[0] - q1[0]))


def _ancora_por_direcao(dx, dy):
    if abs(dx) >= abs(dy):
        return "w" if dx > 0 else "e"
    return "n" if dy > 0 else "s"


def _comprimento_escala_grafica(s):
    """Escolhe um comprimento 'redondo' (1, 2, 5 x 10^k cm) que ocupe até ~160 px."""
    if s <= 0:
        return None
    bruto = 160.0 / s
    potencia = 10 ** math.floor(math.log10(bruto))
    for fator in (5, 2, 1):
        if fator * potencia * s <= 160.0:
            return fator * potencia
    return potencia


def _formatar_cm_curto(valor):
    texto = f"{valor:g}".replace(".", ",")
    return f"{texto} cm"


def projetar_primitivas(primitivas, matriz, s):
    """Converte primitivas do mundo em dicionários com coordenadas de tela."""
    saida = []
    for p in primitivas:
        if isinstance(p, Poligono):
            saida.append({"tipo": "poligono", "pontos": aplicar_em_pontos(matriz, p.pontos),
                          "fill": p.preenchimento, "outline": p.contorno,
                          "width": p.espessura, "dash": p.tracejado})
        elif isinstance(p, Linha):
            saida.append({"tipo": "linha", "pontos": aplicar_em_pontos(matriz, p.pontos),
                          "cor": p.cor, "width": p.espessura, "dash": p.tracejado,
                          "seta": p.seta})
        elif isinstance(p, Circulo):
            cx, cy = aplicar(matriz, p.centro)
            r = p.raio * s
            saida.append({"tipo": "oval", "bbox": (cx - r, cy - r, cx + r, cy + r),
                          "fill": p.preenchimento, "outline": p.contorno,
                          "width": p.espessura})
        elif isinstance(p, Texto):
            x, y = aplicar(matriz, p.posicao)
            dx, dy = p.deslocamento_px
            saida.append({"tipo": "texto", "pos": (x + dx, y + dy), "texto": p.texto,
                          "cor": p.cor, "tamanho": p.tamanho, "negrito": p.negrito,
                          "ancora": p.ancora, "angulo": 0.0})
        elif isinstance(p, TextoAlinhado):
            q1, q2 = aplicar(matriz, p.p1), aplicar(matriz, p.p2)
            ang = angulo_visual_graus(q1, q2)
            if ang > 90 or ang < -90:      # mantém o texto legível (não de cabeça para baixo)
                ang = ang - 180 if ang > 0 else ang + 180
            rad = math.radians(ang)
            nx, ny = -math.sin(rad), -math.cos(rad)   # normal "para cima" na tela
            mx, my = (q1[0] + q2[0]) / 2.0, (q1[1] + q2[1]) / 2.0
            saida.append({"tipo": "texto",
                          "pos": (mx + nx * p.afastamento_px, my + ny * p.afastamento_px),
                          "texto": p.texto, "cor": p.cor, "tamanho": p.tamanho,
                          "negrito": p.negrito, "ancora": "center", "angulo": ang})
        elif isinstance(p, Cota):
            saida.extend(_projetar_cota(p, matriz))
        elif isinstance(p, ArcoAngulo):
            saida.extend(_projetar_arco(p, matriz))
        else:
            raise TypeError(f"Primitiva desconhecida: {type(p).__name__}")
    return saida


def _projetar_cota(cota, matriz):
    q1, q2 = aplicar(matriz, cota.p1), aplicar(matriz, cota.p2)
    dx, dy = cota.deslocamento_px
    norma = math.hypot(dx, dy) or 1.0
    ux, uy = dx / norma, dy / norma
    a1 = (q1[0] + dx, q1[1] + dy)
    a2 = (q2[0] + dx, q2[1] + dy)
    folga = 4.0
    itens = [
        # linhas de chamada (extensão)
        {"tipo": "linha", "pontos": [(q1[0] + ux * folga, q1[1] + uy * folga),
                                     (a1[0] + ux * 5, a1[1] + uy * 5)],
         "cor": cota.cor, "width": 1, "dash": False, "seta": None},
        {"tipo": "linha", "pontos": [(q2[0] + ux * folga, q2[1] + uy * folga),
                                     (a2[0] + ux * 5, a2[1] + uy * 5)],
         "cor": cota.cor, "width": 1, "dash": False, "seta": None},
    ]
    if math.hypot(a2[0] - a1[0], a2[1] - a1[1]) > 1.0:
        itens.append({"tipo": "linha", "pontos": [a1, a2], "cor": cota.cor, "width": 1.2,
                      "dash": False, "seta": "ambas"})
    meio = ((a1[0] + a2[0]) / 2.0 + ux * 5, (a1[1] + a2[1]) / 2.0 + uy * 5)
    itens.append({"tipo": "texto", "pos": meio, "texto": cota.texto, "cor": cota.cor,
                  "tamanho": cota.tamanho, "negrito": True,
                  "ancora": _ancora_por_direcao(dx, dy), "angulo": 0.0})
    return itens


def _projetar_arco(arco, matriz):
    v = aplicar(matriz, arco.vertice)
    q = aplicar(matriz, arco.p_lado)
    extensao = angulo_visual_graus(v, q)
    r = arco.raio_px
    itens = [{"tipo": "arco", "centro": v, "raio": r, "inicio": 0.0, "extensao": extensao,
              "cor": arco.cor, "width": 1.5}]
    if arco.texto:
        meio = math.radians(extensao / 2.0)
        pos = (v[0] + (r + 6) * math.cos(meio), v[1] - (r + 6) * math.sin(meio))
        itens.append({"tipo": "texto", "pos": pos, "texto": arco.texto, "cor": arco.cor,
                      "tamanho": 9, "negrito": True, "ancora": "w", "angulo": 0.0})
    return itens


def _primitivas_fixas_tela(cena, largura, altura, s):
    """Elementos posicionados diretamente em pixels: título, legenda e escala gráfica."""
    itens = []
    if cena.titulo:
        itens.append({"tipo": "texto", "pos": (largura / 2.0, 10), "texto": cena.titulo,
                      "cor": "#102a43", "tamanho": 11, "negrito": True, "ancora": "n",
                      "angulo": 0.0})
    # Legenda em linha (quebra para a linha seguinte quando não couber)
    x, y = 14.0, 38.0
    for item in cena.legenda:
        largura_item = 24 + len(item.texto) * 6.2 + 18
        if x + largura_item > largura - 10 and x > 14.0:
            x, y = 14.0, y + 18.0
        if item.estilo == "area":
            itens.append({"tipo": "poligono",
                          "pontos": [(x, y - 5), (x + 18, y - 5), (x + 18, y + 5), (x, y + 5)],
                          "fill": item.cor, "outline": "#52606d", "width": 1, "dash": False})
        else:
            itens.append({"tipo": "linha", "pontos": [(x, y), (x + 18, y)], "cor": item.cor,
                          "width": 2, "dash": item.estilo == "tracejado", "seta": None})
        itens.append({"tipo": "texto", "pos": (x + 24, y), "texto": item.texto,
                      "cor": "#243b53", "tamanho": 8, "negrito": False, "ancora": "w",
                      "angulo": 0.0})
        x += largura_item

    if cena.mostrar_escala:
        comprimento = _comprimento_escala_grafica(s)
        if comprimento:
            x0, y0 = 16.0, altura - 18.0
            x1 = x0 + comprimento * s
            itens.append({"tipo": "linha", "pontos": [(x0, y0), (x1, y0)], "cor": "#102a43",
                          "width": 2, "dash": False, "seta": None})
            for xt in (x0, (x0 + x1) / 2.0, x1):
                itens.append({"tipo": "linha", "pontos": [(xt, y0 - 4), (xt, y0 + 4)],
                              "cor": "#102a43", "width": 1, "dash": False, "seta": None})
            itens.append({"tipo": "texto", "pos": (x1 + 6, y0),
                          "texto": f"{_formatar_cm_curto(comprimento)}   (escala: 1 cm = "
                                   f"{s:.2f} px)".replace(".", ","),
                          "cor": "#102a43", "tamanho": 8, "negrito": False, "ancora": "w",
                          "angulo": 0.0})
    return itens


def projetar_cena(cena, largura_px, altura_px):
    """Calcula a matriz mundo->tela e devolve (primitivas_tela, matriz, s)."""
    xmin, ymin, xmax, ymax = cena.limites
    matriz, s = criar_transformacao_mundo_tela(xmin, ymin, xmax, ymax,
                                               largura_px, altura_px, cena.margens)
    primitivas = projetar_primitivas(cena.primitivas, matriz, s)
    primitivas.extend(_primitivas_fixas_tela(cena, largura_px, altura_px, s))
    return primitivas, matriz, s


# --------------------------------------------------------------------------
# Backend 1: Canvas do Tkinter
# --------------------------------------------------------------------------

_SETAS_TK = {None: tk.NONE, "inicio": tk.FIRST, "fim": tk.LAST, "ambas": tk.BOTH}


def _achatar(pontos):
    return [coord for ponto in pontos for coord in ponto]


def renderizar_canvas(canvas, primitivas, tag="cena"):
    """Desenha primitivas (já em pixels) no Canvas do Tkinter."""
    for p in primitivas:
        tipo = p["tipo"]
        if tipo == "poligono":
            opcoes = {"fill": p["fill"] or "", "outline": p["outline"] or "",
                      "width": p["width"], "tags": tag}
            if p["dash"]:
                opcoes["dash"] = PADRAO_TRACEJADO
            canvas.create_polygon(*_achatar(p["pontos"]), **opcoes)
        elif tipo == "linha":
            opcoes = {"fill": p["cor"], "width": p["width"], "tags": tag,
                      "arrow": _SETAS_TK[p["seta"]], "capstyle": tk.ROUND}
            if p["seta"]:
                opcoes["arrowshape"] = (8, 10, 3)
            if p["dash"]:
                opcoes["dash"] = PADRAO_TRACEJADO
            canvas.create_line(*_achatar(p["pontos"]), **opcoes)
        elif tipo == "oval":
            canvas.create_oval(*p["bbox"], fill=p["fill"] or "", outline=p["outline"] or "",
                               width=p["width"], tags=tag)
        elif tipo == "texto":
            fonte = (FONTE_PADRAO, p["tamanho"], "bold" if p["negrito"] else "normal")
            canvas.create_text(*p["pos"], text=p["texto"], fill=p["cor"], font=fonte,
                               anchor=p["ancora"], angle=p["angulo"], tags=tag)
        elif tipo == "arco":
            cx, cy = p["centro"]
            r = p["raio"]
            canvas.create_arc(cx - r, cy - r, cx + r, cy + r, start=p["inicio"],
                              extent=p["extensao"], style=tk.ARC, outline=p["cor"],
                              width=p["width"], tags=tag)


class CanvasCena(tk.Canvas):
    """Canvas que guarda uma Cena e a redesenha sempre que muda de tamanho.

    Também converte a posição do mouse de pixels para centímetros usando a
    transformação inversa (demonstração do sistema de coordenadas).
    """

    def __init__(self, master, ao_mover_mouse=None, **kwargs):
        kwargs.setdefault("background", "#ffffff")
        kwargs.setdefault("highlightthickness", 0)
        super().__init__(master, **kwargs)
        self.cena = None
        self.matriz = None
        self.escala_px_cm = None
        self._ao_mover_mouse = ao_mover_mouse
        self.bind("<Configure>", self.redesenhar)
        self.bind("<Motion>", self._mouse_movido)
        self.bind("<Leave>", lambda _e: self._notificar_mouse(None))

    def definir_cena(self, cena):
        self.cena = cena
        self.redesenhar()

    def redesenhar(self, _evento=None):
        self.delete("cena")
        largura, altura = self.winfo_width(), self.winfo_height()
        if largura < 50 or altura < 50:
            return
        if self.cena is None:
            self.matriz = None
            self.create_text(largura / 2, altura / 2, text="Nenhuma simulação para exibir.",
                             fill="#829ab1", font=(FONTE_PADRAO, 11), tags="cena")
            return
        self.configure(background=self.cena.fundo)
        primitivas, self.matriz, self.escala_px_cm = projetar_cena(self.cena, largura, altura)
        renderizar_canvas(self, primitivas, tag="cena")
        self.tag_raise("animacao")

    def tela_para_mundo(self, x, y):
        if self.matriz is None:
            return None
        return aplicar(inverter_afim(self.matriz), (x, y))

    def _mouse_movido(self, evento):
        self._notificar_mouse(self.tela_para_mundo(evento.x, evento.y))

    def _notificar_mouse(self, ponto):
        if self._ao_mover_mouse is not None:
            self._ao_mover_mouse(ponto)


# --------------------------------------------------------------------------
# Backend 2: Pillow (exportação para PNG)
# --------------------------------------------------------------------------

_CANDIDATAS_FONTE = {
    False: ("segoeui.ttf", "arial.ttf", "DejaVuSans.ttf"),
    True: ("segoeuib.ttf", "arialbd.ttf", "DejaVuSans-Bold.ttf"),
}

_ANCORAS_PIL = {"center": "mm", "n": "mt", "s": "mb", "e": "rm", "w": "lm",
                "ne": "rt", "nw": "lt", "se": "rb", "sw": "lb"}


@lru_cache(maxsize=64)
def carregar_fonte_pil(tamanho_px, negrito=False):
    for nome in _CANDIDATAS_FONTE[negrito]:
        try:
            return ImageFont.truetype(nome, tamanho_px)
        except OSError:
            continue
    try:
        return ImageFont.load_default(size=tamanho_px)   # Pillow >= 10.1
    except TypeError:
        return ImageFont.load_default()


def _linha_tracejada(desenho, p1, p2, cor, largura):
    comprimento = math.hypot(p2[0] - p1[0], p2[1] - p1[1])
    if comprimento == 0:
        return
    traco, espaco = PADRAO_TRACEJADO
    ux, uy = (p2[0] - p1[0]) / comprimento, (p2[1] - p1[1]) / comprimento
    pos = 0.0
    while pos < comprimento:
        fim = min(pos + traco, comprimento)
        desenho.line([(p1[0] + ux * pos, p1[1] + uy * pos),
                      (p1[0] + ux * fim, p1[1] + uy * fim)], fill=cor, width=largura)
        pos += traco + espaco


def _polilinha(desenho, pontos, cor, largura, tracejado):
    largura = max(1, int(round(largura)))
    for a, b in zip(pontos[:-1], pontos[1:]):
        if tracejado:
            _linha_tracejada(desenho, a, b, cor, largura)
        else:
            desenho.line([a, b], fill=cor, width=largura)


def _ponta_seta(desenho, origem, ponta, cor):
    ang = math.atan2(ponta[1] - origem[1], ponta[0] - origem[0])
    comp, meia = 10.0, 3.5
    base = (ponta[0] - comp * math.cos(ang), ponta[1] - comp * math.sin(ang))
    esq = (base[0] + meia * math.sin(ang), base[1] - meia * math.cos(ang))
    dir_ = (base[0] - meia * math.sin(ang), base[1] + meia * math.cos(ang))
    desenho.polygon([ponta, esq, dir_], fill=cor)


def _texto_pil(imagem, desenho, p):
    fonte = carregar_fonte_pil(int(round(p["tamanho"] * 96 / 72)), p["negrito"])
    if abs(p["angulo"]) < 0.01:
        desenho.text(p["pos"], p["texto"], fill=p["cor"], font=fonte,
                     anchor=_ANCORAS_PIL.get(p["ancora"], "mm"))
        return
    # Texto girado: desenha numa imagem transparente, gira e cola centralizado.
    caixa = desenho.textbbox((0, 0), p["texto"], font=fonte)
    largura, altura = caixa[2] - caixa[0] + 4, caixa[3] - caixa[1] + 4
    temporaria = Image.new("RGBA", (largura, altura), (0, 0, 0, 0))
    ImageDraw.Draw(temporaria).text((2 - caixa[0], 2 - caixa[1]), p["texto"],
                                    fill=p["cor"], font=fonte)
    girada = temporaria.rotate(p["angulo"], expand=True, resample=Image.BICUBIC)
    x = int(round(p["pos"][0] - girada.width / 2))
    y = int(round(p["pos"][1] - girada.height / 2))
    imagem.paste(girada, (x, y), girada)


def renderizar_pil(imagem, primitivas):
    """Desenha primitivas (já em pixels) numa imagem do Pillow."""
    desenho = ImageDraw.Draw(imagem)
    for p in primitivas:
        tipo = p["tipo"]
        if tipo == "poligono":
            pontos = [tuple(pt) for pt in p["pontos"]]
            if p["fill"]:
                desenho.polygon(pontos, fill=p["fill"])
            if p["outline"] and p["width"] > 0:
                _polilinha(desenho, pontos + [pontos[0]], p["outline"], p["width"], p["dash"])
        elif tipo == "linha":
            pontos = [tuple(pt) for pt in p["pontos"]]
            _polilinha(desenho, pontos, p["cor"], p["width"], p["dash"])
            if p["seta"] in ("fim", "ambas"):
                _ponta_seta(desenho, pontos[-2], pontos[-1], p["cor"])
            if p["seta"] in ("inicio", "ambas"):
                _ponta_seta(desenho, pontos[1], pontos[0], p["cor"])
        elif tipo == "oval":
            desenho.ellipse(p["bbox"], fill=p["fill"] or None, outline=p["outline"] or None,
                            width=max(1, int(round(p["width"]))))
        elif tipo == "texto":
            _texto_pil(imagem, desenho, p)
            desenho = ImageDraw.Draw(imagem)
        elif tipo == "arco":
            cx, cy = p["centro"]
            r = p["raio"]
            inicio, extensao = p["inicio"], p["extensao"]
            # Tk mede ângulos no sentido anti-horário; o Pillow, no horário.
            a0, a1 = sorted((-(inicio + extensao), -inicio))
            desenho.arc((cx - r, cy - r, cx + r, cy + r), start=a0, end=a1,
                        fill=p["cor"], width=max(1, int(round(p["width"]))))


def renderizar_em_imagem(cena, largura_px=1600, altura_px=800):
    """Renderiza a cena inteira numa imagem RGB do Pillow."""
    imagem = Image.new("RGB", (largura_px, altura_px), cena.fundo)
    primitivas, _matriz, _s = projetar_cena(cena, largura_px, altura_px)
    renderizar_pil(imagem, primitivas)
    return imagem
