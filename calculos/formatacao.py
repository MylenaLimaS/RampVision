"""
calculos/formatacao.py
Formatação de números no padrão brasileiro (vírgula decimal).

Fica separada dos cálculos para que as funções matemáticas trabalhem
sempre com float e a apresentação seja tratada em um único lugar.
"""


def formatar_numero(valor, casas=2):
    """Formata um número com vírgula decimal. Ex.: 8.3333 -> '8,33'."""
    limite = 0.5 * 10 ** (-casas)
    if abs(valor) < limite:
        valor = 0.0  # evita exibir "-0,00"
    return f"{valor:.{casas}f}".replace(".", ",")


def formatar_cm(valor_cm, casas=1):
    """Ex.: 180 -> '180,0 cm'."""
    return f"{formatar_numero(valor_cm, casas)} cm"


def formatar_m(valor_cm, casas=2):
    """Converte centímetros para metros e formata. Ex.: 120 -> '1,20 m'."""
    return f"{formatar_numero(valor_cm / 100.0, casas)} m"


def formatar_percentual(valor, casas=2):
    """Ex.: 8.3333 -> '8,33%'."""
    return f"{formatar_numero(valor, casas)}%"


def formatar_graus(valor, casas=2):
    """Ex.: 4.76 -> '4,76°'."""
    return f"{formatar_numero(valor, casas)}°"


def formatar_proporcao(inclinacao_percentual):
    """Converte inclinação percentual em proporção 1:n.

    Ex.: 8,333...% -> '1:12'; 7,5% -> '1:13,3'.
    """
    if inclinacao_percentual <= 0:
        raise ValueError("A inclinação deve ser maior que zero para gerar a proporção.")
    n = 100.0 / inclinacao_percentual
    if abs(n - round(n)) < 0.05:
        return f"1:{round(n)}"
    return f"1:{formatar_numero(n, 1)}"
