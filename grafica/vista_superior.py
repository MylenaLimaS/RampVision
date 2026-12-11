"""
grafica/vista_superior.py
Constrói a cena da VISTA SUPERIOR (planta simplificada) da rampa.

Coordenadas do mundo (cm): x no sentido do comprimento (degrau em x = 0,
a rampa sobe da esquerda para a direita) e y no sentido da largura.

Mostra a área disponível, os segmentos de rampa, os patamares, os limites
laterais e as cotas de largura e comprimento.
"""

from calculos.acessibilidade import LARGURA_MIN_ADMISSIVEL_CM, PATAMAR_MIN_CM
from calculos.formatacao import formatar_cm
from grafica.desenho_rampa import (
    COR_CONTORNO_PISO,
    COR_CONTORNO_RAMPA,
    COR_ESPACO_FALTA,
    COR_ESPACO_OK,
    COR_LIMITE,
    COR_PATAMAR,
    COR_PISO_SUPERIOR,
    COR_RAMPA,
    COR_TEXTO_FALTA,
    COR_TEXTO_OK,
)
from grafica.renderizacao import Cena, Cota, ItemLegenda, Linha, Poligono, Texto

COR_PATAMAR_AREA = "#fde8a7"


def _retangulo(x0, y0, x1, y1):
    return [(x0, y0), (x1, y0), (x1, y1), (x0, y1)]


def construir_cena_superior(resultado):
    dados = resultado.dados
    dim = resultado.dimensionamento
    largura = dados.largura_disponivel_cm
    c_disp = dados.comprimento_disponivel_cm
    c_tot = dim.comprimento_total_cm
    suficiente = resultado.espaco_suficiente
    cor_espaco = COR_ESPACO_OK if suficiente else COR_ESPACO_FALTA
    cor_texto_espaco = COR_TEXTO_OK if suficiente else COR_TEXTO_FALTA

    extensao = max(c_tot + PATAMAR_MIN_CM, c_disp)
    folga_y = max(30.0, 0.08 * extensao)
    piso_superior = max(110.0, 0.15 * extensao)
    x_min = -extensao - max(40.0, 0.05 * extensao)
    x_max = piso_superior

    prims = []

    # Piso superior (além do degrau)
    prims.append(Poligono(_retangulo(0, -folga_y, x_max, largura + folga_y),
                          COR_PISO_SUPERIOR, COR_CONTORNO_PISO, 1))
    prims.append(Texto((x_max, largura + folga_y), "Piso superior", "#334e68", 9, True,
                       "ne", (-6, 6)))

    # Área disponível informada
    prims.append(Poligono(_retangulo(-c_disp, 0, 0, largura), cor_espaco, cor_texto_espaco,
                          1.5, True))

    # Patamar de início (a verificar no local)
    prims.append(Poligono(_retangulo(-c_tot - PATAMAR_MIN_CM, 0, -c_tot, largura), "",
                          "#b7791f", 1.5, True))
    prims.append(Texto((-c_tot - PATAMAR_MIN_CM / 2, largura / 2), "patamar inicial",
                       "#7c5e10", 8, False, "center"))

    # Segmentos e patamares intermediários
    x = -c_tot
    for indice in range(dim.numero_segmentos):
        x_fim = x + dim.comprimento_segmento_cm
        prims.append(Poligono(_retangulo(x, 0, x_fim, largura), COR_RAMPA,
                              COR_CONTORNO_RAMPA, 1.5))
        y_meio = largura / 2
        prims.append(Linha([(x + 0.15 * (x_fim - x), y_meio), (x_fim - 0.15 * (x_fim - x), y_meio)],
                           COR_CONTORNO_RAMPA, 2, False, "fim"))
        prims.append(Texto(((x + x_fim) / 2, y_meio), f"sobe – segmento {indice + 1}",
                           COR_CONTORNO_RAMPA, 8, True, "s", (0, -6)))
        x = x_fim
        if indice < dim.numero_segmentos - 1:
            prims.append(Poligono(_retangulo(x, 0, x + PATAMAR_MIN_CM, largura),
                                  COR_PATAMAR_AREA, COR_PATAMAR, 1.5))
            prims.append(Texto((x + PATAMAR_MIN_CM / 2, largura / 2), "patamar", "#7c5e10",
                               8, False, "center"))
            x += PATAMAR_MIN_CM

    # Limites laterais (guias / bordas da rampa)
    prims.append(Linha([(-c_tot, 0), (0, 0)], COR_LIMITE, 3))
    prims.append(Linha([(-c_tot, largura), (0, largura)], COR_LIMITE, 3))
    prims.append(Texto((-c_tot, largura), "limite lateral", COR_LIMITE, 8, False, "sw", (2, -3)))

    # Linha do degrau
    prims.append(Linha([(0, -folga_y), (0, largura + folga_y)], "#102a43", 2))
    prims.append(Texto((0, largura + folga_y), "degrau", "#102a43", 8, True, "s", (0, -4)))

    # Cotas
    cor_largura = COR_TEXTO_OK if largura >= LARGURA_MIN_ADMISSIVEL_CM else COR_TEXTO_FALTA
    prims.append(Cota((x_min, 0), (x_min, largura), f"largura: {formatar_cm(largura)}",
                      (-16, 0), cor_largura))
    prims.append(Cota((-c_tot, 0), (0, 0), f"necessário: {formatar_cm(c_tot)}", (0, 34),
                      COR_CONTORNO_RAMPA))
    prims.append(Cota((-c_disp, 0), (0, 0), f"disponível: {formatar_cm(c_disp)}", (0, 70),
                      cor_texto_espaco))

    legenda = [
        ItemLegenda(COR_RAMPA, "Segmento de rampa"),
        ItemLegenda(COR_PATAMAR_AREA, "Patamar intermediário"),
        ItemLegenda(cor_espaco, "Área disponível" + ("" if suficiente else " (insuficiente)")),
        ItemLegenda("#b7791f", "Patamar de início (verificar)", "tracejado"),
        ItemLegenda(COR_LIMITE, "Limites laterais", "linha"),
    ]
    return Cena(
        primitivas=prims,
        limites=(x_min, -folga_y, x_max, largura + folga_y),
        titulo=f"Vista superior (planta) – {dados.descricao}",
        margens=(180, 30, 70, 130),
        legenda=legenda,
    )
