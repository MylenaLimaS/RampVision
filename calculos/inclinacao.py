"""
calculos/inclinacao.py
Fórmulas geométricas da rampa. Todas as medidas em centímetros.

    Inclinação percentual ............ i = (h / c) x 100
    Comprimento horizontal necessário  c = (h x 100) / i
    Comprimento inclinado ............ L = raiz(h² + c²)
    Ângulo com a horizontal .......... theta = arctan(i / 100)

A fórmula i = h x 100 / c é a mesma apresentada pela ABNT NBR 9050:2020
para o cálculo de inclinação de rampas (h = desnível, c = projeção horizontal).
"""

import math


def _exigir_positivo(valor, nome):
    if valor is None or not math.isfinite(valor) or valor <= 0:
        raise ValueError(f"{nome} deve ser um número maior que zero.")


def calcular_inclinacao(altura_cm, comprimento_cm):
    """Inclinação percentual i = (h / c) x 100."""
    _exigir_positivo(altura_cm, "A altura do desnível")
    _exigir_positivo(comprimento_cm, "O comprimento horizontal")
    return altura_cm / comprimento_cm * 100.0


def calcular_comprimento_necessario(altura_cm, inclinacao_percentual):
    """Comprimento horizontal c = (h x 100) / i."""
    _exigir_positivo(altura_cm, "A altura do desnível")
    _exigir_positivo(inclinacao_percentual, "A inclinação")
    return altura_cm * 100.0 / inclinacao_percentual


def calcular_comprimento_inclinado(altura_cm, comprimento_cm):
    """Comprimento inclinado L = raiz(h² + c²) (teorema de Pitágoras)."""
    _exigir_positivo(altura_cm, "A altura do desnível")
    _exigir_positivo(comprimento_cm, "O comprimento horizontal")
    return math.hypot(altura_cm, comprimento_cm)


def calcular_angulo_graus(inclinacao_percentual):
    """Ângulo da rampa com a horizontal, em graus: arctan(i / 100)."""
    if inclinacao_percentual < 0 or not math.isfinite(inclinacao_percentual):
        raise ValueError("A inclinação deve ser um número não negativo.")
    return math.degrees(math.atan(inclinacao_percentual / 100.0))


def calcular_numero_segmentos(altura_cm, desnivel_max_segmento_cm):
    """Menor número de segmentos para que nenhum vença mais que o desnível máximo.

    Ex.: h = 100 cm e máximo de 80 cm por segmento -> 2 segmentos de 50 cm.
    """
    _exigir_positivo(altura_cm, "A altura do desnível")
    _exigir_positivo(desnivel_max_segmento_cm, "O desnível máximo por segmento")
    # A pequena tolerância evita que 160/80 = 2.0000000001 vire 3 segmentos.
    return max(1, math.ceil(altura_cm / desnivel_max_segmento_cm - 1e-9))


def calcular_diferenca_espaco(disponivel_cm, necessario_cm):
    """Diferença disponível - necessário (positiva = sobra; negativa = falta)."""
    return disponivel_cm - necessario_cm
