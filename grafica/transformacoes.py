"""
grafica/transformacoes.py
Transformações geométricas 2D com coordenadas homogêneas.

Um ponto (x, y) é representado como o vetor coluna [x, y, 1]. Assim,
translação, escala e rotação viram multiplicações por matrizes 3x3 e
podem ser COMPOSTAS em uma única matriz:

    M = T(tx, ty) · S(sx, sy) · T(-x0, -y0)

Lê-se da direita para a esquerda: primeiro aplica T(-x0, -y0), depois S,
depois T(tx, ty).

Implementação em Python puro (sem NumPy): as matrizes são pequenas e o
código fica mais didático.
"""

import math


def identidade():
    return [[1.0, 0.0, 0.0],
            [0.0, 1.0, 0.0],
            [0.0, 0.0, 1.0]]


def translacao(tx, ty):
    """Desloca pontos por (tx, ty)."""
    return [[1.0, 0.0, float(tx)],
            [0.0, 1.0, float(ty)],
            [0.0, 0.0, 1.0]]


def escala(sx, sy=None):
    """Escala em relação à origem. sy negativo reflete o eixo y."""
    if sy is None:
        sy = sx
    return [[float(sx), 0.0, 0.0],
            [0.0, float(sy), 0.0],
            [0.0, 0.0, 1.0]]


def rotacao(angulo_rad):
    """Rotação anti-horária em torno da origem (com eixo y para cima)."""
    c = math.cos(angulo_rad)
    s = math.sin(angulo_rad)
    return [[c, -s, 0.0],
            [s, c, 0.0],
            [0.0, 0.0, 1.0]]


def multiplicar(*matrizes):
    """Produto A · B · C ... (a última matriz é aplicada primeiro ao ponto)."""
    if not matrizes:
        return identidade()
    resultado = matrizes[0]
    for m in matrizes[1:]:
        resultado = [[sum(resultado[i][k] * m[k][j] for k in range(3)) for j in range(3)]
                     for i in range(3)]
    return resultado


def rotacao_em_torno(angulo_rad, cx, cy):
    """Rotação em torno do ponto (cx, cy): T(c) · R · T(-c)."""
    return multiplicar(translacao(cx, cy), rotacao(angulo_rad), translacao(-cx, -cy))


def aplicar(matriz, ponto):
    """Aplica a matriz a um ponto (x, y) e devolve (x', y')."""
    x, y = ponto
    xn = matriz[0][0] * x + matriz[0][1] * y + matriz[0][2]
    yn = matriz[1][0] * x + matriz[1][1] * y + matriz[1][2]
    w = matriz[2][0] * x + matriz[2][1] * y + matriz[2][2]
    if abs(w - 1.0) > 1e-12:
        xn, yn = xn / w, yn / w
    return (xn, yn)


def aplicar_em_pontos(matriz, pontos):
    return [aplicar(matriz, p) for p in pontos]


def inverter_afim(matriz):
    """Inversa de uma transformação afim 2D (última linha = 0 0 1).

    Usada para converter a posição do mouse (pixels) de volta para
    centímetros no mundo real.
    """
    a, b, tx = matriz[0]
    c, d, ty = matriz[1]
    det = a * d - b * c
    if abs(det) < 1e-15:
        raise ValueError("Matriz não inversível.")
    ia, ib = d / det, -b / det
    ic, id_ = -c / det, a / det
    return [[ia, ib, -(ia * tx + ib * ty)],
            [ic, id_, -(ic * tx + id_ * ty)],
            [0.0, 0.0, 1.0]]


def criar_transformacao_mundo_tela(xmin, ymin, xmax, ymax, largura_px, altura_px,
                                   margens=(40, 40, 40, 40)):
    """Matriz que leva o retângulo do mundo (cm, y para cima) à área útil da tela.

    margens = (esquerda, direita, topo, base) em pixels.

    Usa ESCALA UNIFORME (mesmo fator em x e y) para preservar a proporção
    geométrica: 1 cm na horizontal ocupa o mesmo número de pixels que 1 cm
    na vertical. O eixo y é refletido porque, no Canvas, y cresce para baixo.

        M = T(ox, oy) · S(s, -s) · T(-xmin, -ymax)

    Devolve (matriz, s), onde s = pixels por centímetro.
    """
    esq, dir_, topo, base = margens
    largura_mundo = max(xmax - xmin, 1e-9)
    altura_mundo = max(ymax - ymin, 1e-9)
    area_w = max(largura_px - esq - dir_, 10)
    area_h = max(altura_px - topo - base, 10)

    s = min(area_w / largura_mundo, area_h / altura_mundo)

    # Centraliza o desenho na área útil
    ox = esq + (area_w - s * largura_mundo) / 2.0
    oy = topo + (area_h - s * altura_mundo) / 2.0

    matriz = multiplicar(translacao(ox, oy), escala(s, -s), translacao(-xmin, -ymax))
    return matriz, s
