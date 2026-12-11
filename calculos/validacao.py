"""
calculos/validacao.py
Validação e conversão dos dados digitados pelo usuário.

Este módulo não conhece a interface gráfica: recebe textos e devolve um
objeto DadosEntrada já convertido para float, ou levanta ErrosValidacao
com a lista de problemas encontrados (todos de uma vez, para que o
usuário possa corrigir tudo numa única tentativa).
"""

import math
from dataclasses import dataclass

# Limites de plausibilidade (decisão de implementação, NÃO são limites normativos).
# Servem apenas para barrar erros de digitação, como 15000 no lugar de 150.
LIMITE_ALTURA_CM = 1000.0          # 10 m
LIMITE_COMPRIMENTO_CM = 20000.0    # 200 m
LIMITE_LARGURA_CM = 2000.0         # 20 m
LIMITE_DESCRICAO = 80              # caracteres

CAMPO_DESCRICAO = "descricao"
CAMPO_ALTURA = "altura"
CAMPO_COMPRIMENTO = "comprimento"
CAMPO_LARGURA = "largura"


@dataclass(frozen=True)
class DadosEntrada:
    """Dados já validados, todos em centímetros."""
    descricao: str
    altura_cm: float
    comprimento_disponivel_cm: float
    largura_disponivel_cm: float
    reforma: bool = False


class ErrosValidacao(ValueError):
    """Agrupa os erros de validação. `erros` é uma lista de (campo, mensagem)."""

    def __init__(self, erros):
        self.erros = list(erros)
        super().__init__("; ".join(msg for _, msg in self.erros))

    def campos(self):
        return [campo for campo, _ in self.erros]


def converter_numero(texto, nome_exibicao, maximo):
    """Converte o texto digitado em float positivo.

    Aceita vírgula ou ponto como separador decimal ("15,5" ou "15.5").
    Levanta ValueError com mensagem amigável quando o valor é inválido.
    """
    if texto is None or str(texto).strip() == "":
        raise ValueError(f"{nome_exibicao}: campo obrigatório.")

    bruto = str(texto).strip().replace(" ", "")
    if bruto.count(",") + bruto.count(".") > 1:
        raise ValueError(
            f"{nome_exibicao}: use apenas um separador decimal (ex.: 15,5)."
        )
    normalizado = bruto.replace(",", ".")

    try:
        valor = float(normalizado)
    except ValueError:
        raise ValueError(f"{nome_exibicao}: digite um número (ex.: 15 ou 15,5).") from None

    if math.isnan(valor) or math.isinf(valor):
        raise ValueError(f"{nome_exibicao}: valor numérico inválido.")
    if valor < 0:
        raise ValueError(f"{nome_exibicao}: não pode ser negativo.")
    if valor == 0:
        raise ValueError(f"{nome_exibicao}: deve ser maior que zero.")
    if valor > maximo:
        raise ValueError(
            f"{nome_exibicao}: valor acima do limite aceito pelo sistema "
            f"({maximo:g} cm). Confira se a medida está em centímetros."
        )
    return valor


def validar_descricao(texto):
    """Remove espaços extras e verifica tamanho da descrição do local."""
    descricao = " ".join(str(texto or "").split())
    if not descricao:
        raise ValueError("Descrição do local: campo obrigatório.")
    if len(descricao) > LIMITE_DESCRICAO:
        raise ValueError(
            f"Descrição do local: use no máximo {LIMITE_DESCRICAO} caracteres."
        )
    return descricao


def validar_entrada(descricao, altura, comprimento, largura, reforma=False):
    """Valida todos os campos e devolve DadosEntrada.

    Levanta ErrosValidacao contendo todos os problemas encontrados.
    """
    erros = []
    valores = {}

    verificacoes = (
        (CAMPO_DESCRICAO, lambda: validar_descricao(descricao)),
        (CAMPO_ALTURA, lambda: converter_numero(
            altura, "Altura do desnível", LIMITE_ALTURA_CM)),
        (CAMPO_COMPRIMENTO, lambda: converter_numero(
            comprimento, "Comprimento horizontal disponível", LIMITE_COMPRIMENTO_CM)),
        (CAMPO_LARGURA, lambda: converter_numero(
            largura, "Largura disponível", LIMITE_LARGURA_CM)),
    )

    for campo, funcao in verificacoes:
        try:
            valores[campo] = funcao()
        except ValueError as erro:
            erros.append((campo, str(erro)))

    if erros:
        raise ErrosValidacao(erros)

    return DadosEntrada(
        descricao=valores[CAMPO_DESCRICAO],
        altura_cm=valores[CAMPO_ALTURA],
        comprimento_disponivel_cm=valores[CAMPO_COMPRIMENTO],
        largura_disponivel_cm=valores[CAMPO_LARGURA],
        reforma=bool(reforma),
    )
