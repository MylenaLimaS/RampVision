"""
grafica/desenho_rampa.py
Constrói a cena da VISTA LATERAL (corte) da rampa em coordenadas do mundo.

Sistema de coordenadas do mundo (centímetros):
    - origem (0, 0) na base do degrau (encontro do piso inferior com o desnível);
    - eixo x positivo para a direita (sentido de subida da rampa);
    - eixo y positivo para CIMA (como na engenharia, diferente do Canvas).

Assim, a rampa começa em x = -c (comprimento necessário) e termina no topo
do degrau, em (0, h). A conversão para pixels é feita depois, pela matriz
de grafica/transformacoes.py, sempre com escala uniforme (proporção real).

Os elementos são desenhados do fundo para a frente (algoritmo do pintor):
pisos -> faixa do espaço disponível -> rampa -> marcações -> textos e cotas.
"""

from calculos.acessibilidade import PATAMAR_MIN_CM
from calculos.formatacao import (
    formatar_cm,
    formatar_graus,
    formatar_percentual,
    formatar_proporcao,
)
from grafica.renderizacao import (
    ArcoAngulo,
    Cena,
    Circulo,
    Cota,
    ItemLegenda,
    Linha,
    Poligono,
    Texto,
    TextoAlinhado,
)
from grafica.transformacoes import aplicar_em_pontos, multiplicar, rotacao, translacao

COR_PISO = "#d9e2ec"
COR_CONTORNO_PISO = "#829ab1"
COR_PISO_SUPERIOR = "#bcccdc"
COR_RAMPA = "#7cb3e0"
COR_CONTORNO_RAMPA = "#1f5f99"
COR_PATAMAR = "#f0b429"
COR_ESPACO_OK = "#b7e4c7"
COR_ESPACO_FALTA = "#f8b4b4"
COR_TEXTO_OK = "#1b7a43"
COR_TEXTO_FALTA = "#b42318"
COR_ALTERNATIVA = "#7b1fa2"
COR_LIMITE = "#486581"
COR_CADEIRA = "#243b53"
COR_PESSOA = "#c2410c"

ALTURA_CADEIRA_CM = 125.0   # cadeira + usuário sentado (referência visual de escala humana)


def perfil_rampa(dimensionamento):
    """Pontos da superfície da rampa, do início (-c_total, 0) ao topo (0, h).

    Para cada segmento: sobe desnivel_segmento ao longo de comprimento_segmento;
    entre segmentos, um patamar horizontal de 1,20 m.
    """
    x = -dimensionamento.comprimento_total_cm
    y = 0.0
    pontos = [(x, y)]
    for indice in range(dimensionamento.numero_segmentos):
        x += dimensionamento.comprimento_segmento_cm
        y += dimensionamento.desnivel_segmento_cm
        pontos.append((x, y))
        if indice < dimensionamento.numero_segmentos - 1:
            x += PATAMAR_MIN_CM
            pontos.append((x, y))
    # Elimina o erro de arredondamento acumulado: o fim é exatamente o topo do degrau.
    altura_total = dimensionamento.desnivel_segmento_cm * dimensionamento.numero_segmentos
    pontos[-1] = (0.0, altura_total)
    return pontos


def primitivas_cadeira(posicao, angulo_rad):
    """Cadeira de rodas com usuário, desenhada em coordenadas locais e transformada.

    Coordenadas locais (cm): x para a frente, y para cima, origem no chão.
    A matriz T(posição) · R(ângulo) posiciona e inclina a figura conforme a rampa.
    """
    m = multiplicar(translacao(*posicao), rotacao(angulo_rad))

    def tp(*pontos):
        return aplicar_em_pontos(m, pontos)

    roda_traseira = tp((-15.0, 30.0))[0]
    roda_dianteira = tp((32.0, 7.0))[0]
    cabeca = tp((-8.0, 113.0))[0]
    return [
        Circulo(roda_traseira, 30.0, "", COR_CADEIRA, 2),
        Circulo(roda_traseira, 3.0, COR_CADEIRA, COR_CADEIRA, 1),
        Circulo(roda_dianteira, 7.0, "", COR_CADEIRA, 2),
        Poligono(tp((-22, 46), (30, 46), (30, 52), (-22, 52)), COR_CADEIRA, COR_CADEIRA, 1),
        Linha(tp((-22, 50), (-30, 92), (-38, 92)), COR_CADEIRA, 3),
        Linha(tp((28, 46), (34, 12), (44, 12)), COR_CADEIRA, 2),
        Linha(tp((-16, 54), (-10, 100)), COR_PESSOA, 5),
        Linha(tp((-14, 58), (26, 60), (34, 18)), COR_PESSOA, 4),
        Linha(tp((-10, 92), (4, 72), (-8, 58)), COR_PESSOA, 3),
        Circulo(cabeca, 11.0, COR_PESSOA, COR_PESSOA, 1),
    ]


def _limites_lateral(resultado):
    dim = resultado.dimensionamento
    h = resultado.dados.altura_cm
    extensao = max(dim.comprimento_total_cm, resultado.dados.comprimento_disponivel_cm)
    margem_esq = max(PATAMAR_MIN_CM + 50.0, 0.12 * extensao)
    piso_superior = max(110.0, 0.18 * extensao)
    espessura = max(6.0, 0.035 * extensao)
    return {
        "x_esq": -extensao - margem_esq,
        "x_dir": piso_superior,
        "espessura": espessura,
        "y_max": h + ALTURA_CADEIRA_CM + 10.0,
    }


def caminho_cadeira(resultado):
    """Trajeto da animação: piso inferior -> rampa (com patamares) -> piso superior."""
    lim = _limites_lateral(resultado)
    h = resultado.dados.altura_cm
    perfil = perfil_rampa(resultado.dimensionamento)
    return [(lim["x_esq"] + 60.0, 0.0)] + perfil + [(lim["x_dir"] - 50.0, h)]


def construir_cena_lateral(resultado, incluir_cadeira=True):
    """Cena completa da vista lateral para um ResultadoSimulacao."""
    dados = resultado.dados
    dim = resultado.dimensionamento
    h = dados.altura_cm
    c_disp = dados.comprimento_disponivel_cm
    c_tot = dim.comprimento_total_cm
    lim = _limites_lateral(resultado)
    x_esq, x_dir, esp = lim["x_esq"], lim["x_dir"], lim["espessura"]
    suficiente = resultado.espaco_suficiente
    cor_espaco = COR_ESPACO_OK if suficiente else COR_ESPACO_FALTA
    cor_texto_espaco = COR_TEXTO_OK if suficiente else COR_TEXTO_FALTA

    prims = []

    # 1) Piso inferior e bloco do piso superior (desnível existente)
    prims.append(Poligono([(x_esq, -esp), (0, -esp), (0, 0), (x_esq, 0)],
                          COR_PISO, COR_CONTORNO_PISO, 1))
    prims.append(Poligono([(-c_disp, -esp), (0, -esp), (0, 0), (-c_disp, 0)],
                          cor_espaco, COR_CONTORNO_PISO, 1))
    prims.append(Poligono([(0, -esp), (x_dir, -esp), (x_dir, h), (0, h)],
                          COR_PISO_SUPERIOR, COR_CONTORNO_PISO, 1))

    # 2) Patamar de início (indicação no piso)
    prims.append(Linha([(-c_tot - PATAMAR_MIN_CM, 0), (-c_tot, 0)], COR_PATAMAR, 4))

    # 3) Rampa proposta (polígono fechado até o piso)
    perfil = perfil_rampa(dim)
    prims.append(Poligono(perfil + [(0.0, 0.0)], COR_RAMPA, COR_CONTORNO_RAMPA, 2))

    # 4) Patamares intermediários
    for indice in range(1, len(perfil) - 1):
        a, b = perfil[indice], perfil[indice + 1]
        if abs(a[1] - b[1]) < 1e-9:   # trecho horizontal = patamar
            prims.append(Linha([a, b], COR_PATAMAR, 4))
            prims.append(Texto(((a[0] + b[0]) / 2, a[1]), "patamar 1,20 m", "#7c5e10",
                               8, False, "n", (0, 6)))

    # 5) Rampa que ocuparia exatamente o espaço disponível (comparação)
    # (o valor da inclinação aparece na legenda, para não sobrepor o rótulo da rampa)
    if abs(c_disp - c_tot) > 0.5:
        prims.append(Linha([(-c_disp, 0), (0, h)], COR_ALTERNATIVA, 1.5, True))

    # 6) Limite do espaço disponível
    prims.append(Linha([(-c_disp, -esp), (-c_disp, h + 0.55 * ALTURA_CADEIRA_CM)],
                       COR_LIMITE, 1, True))
    prims.append(Texto((-c_disp, h + 0.55 * ALTURA_CADEIRA_CM), "limite do espaço disponível",
                       COR_LIMITE, 8, False, "sw", (3, -2)))

    # 7) Rótulos (abaixo das lajes, para não disputar espaço com a rampa)
    prims.append(Texto((x_esq, -esp), "Piso inferior", "#334e68", 9, True, "nw", (4, 4)))
    prims.append(Texto((x_dir, -esp), "Piso superior", "#334e68", 9, True, "ne", (-2, 4)))
    primeiro_fim = perfil[1]
    prims.append(TextoAlinhado(perfil[0], primeiro_fim,
                               f"Rampa proposta: i = {formatar_percentual(dim.inclinacao)} "
                               f"({formatar_proporcao(dim.inclinacao)})  ·  "
                               f"θ = {formatar_graus(resultado.angulo_referencia_graus)}",
                               COR_CONTORNO_RAMPA, 9, True, 14))
    prims.append(ArcoAngulo(perfil[0], primeiro_fim, 42.0, "#c2410c"))

    # 8) Cotas
    prims.append(Cota((x_dir, 0), (x_dir, h), f"h = {formatar_cm(h)}", (26, 0)))
    prims.append(Cota((-c_tot, 0), (0, 0), f"necessário: {formatar_cm(c_tot)}", (0, 36),
                      COR_CONTORNO_RAMPA))
    prims.append(Cota((-c_disp, 0), (0, 0), f"disponível: {formatar_cm(c_disp)}", (0, 74),
                      cor_texto_espaco))

    # 9) Cadeira de rodas parada antes da rampa (referência de escala humana)
    if incluir_cadeira:
        prims.extend(primitivas_cadeira((-max(c_tot, c_disp) - 60.0, 0.0), 0.0))

    legenda = [
        ItemLegenda(COR_RAMPA, "Rampa proposta"),
        ItemLegenda(cor_espaco, "Espaço disponível" + ("" if suficiente else " (insuficiente)")),
        ItemLegenda(COR_PATAMAR, "Patamar (mín. 1,20 m)", "linha"),
        ItemLegenda(COR_ALTERNATIVA, "Rampa ocupando todo o espaço (i = "
                    f"{formatar_percentual(resultado.inclinacao_calculada)})", "tracejado"),
        ItemLegenda(COR_PISO_SUPERIOR, "Desnível existente"),
    ]
    return Cena(
        primitivas=prims,
        limites=(x_esq, -esp, x_dir, lim["y_max"]),
        titulo=f"Vista lateral (corte) – {dados.descricao}",
        margens=(24, 120, 70, 130),
        legenda=legenda,
    )
