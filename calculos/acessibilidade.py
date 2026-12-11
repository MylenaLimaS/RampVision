"""
calculos/acessibilidade.py
Critérios da ABNT NBR 9050:2020 implementados para a análise PRELIMINAR.

IMPORTANTE
----------
- O sistema NÃO certifica acessibilidade. Ele confere apenas os parâmetros
  listados abaixo, a partir das medidas digitadas.
- Os valores foram conferidos em fontes secundárias que reproduzem a norma
  (ver docs/criterios_normativos.md). Antes de usar em projeto real,
  confira no texto oficial da ABNT NBR 9050:2020 (versão corrigida 2021).

Parâmetros implementados
------------------------
Tabela 4 (situações usuais):
    desnível máx. por segmento | inclinação admissível     | nº máx. de segmentos
    1,50 m                     | i = 5,00% (1:20)          | sem limite
    1,00 m                     | 5,00% < i <= 6,25% (1:16) | sem limite
    0,80 m                     | 6,25% < i <= 8,33% (1:12) | 15
Tabela 5 (somente reformas, esgotadas as soluções da Tabela 4):
    0,20 m                     | 8,33% < i <= 10,00% (1:10)| 4
    0,075 m                    | 10,00% < i <= 12,50% (1:8)| 1
Outros:
    - superfície com inclinação >= 5% é considerada rampa
    - patamares (início, término e intermediários): mínimo 1,20 m no sentido do percurso
    - largura: mínimo admissível 1,20 m; recomendável 1,50 m
    - edificações existentes, quando a largura for impraticável: mínimo 0,90 m,
      com segmentos de no máximo 4,00 m
    - desníveis até 5 mm dispensam tratamento; de 5 mm a 20 mm podem ser
      tratados com inclinação 1:2 (50%)

Decisão de implementação: os limites 1:20, 1:16, 1:12, 1:10 e 1:8 são
guardados como frações exatas (100/12 = 8,333...%), e não como 8,33,
para que uma rampa exatamente 1:12 não seja reprovada por arredondamento.
"""

from dataclasses import dataclass
from typing import Optional

from calculos.formatacao import (
    formatar_cm,
    formatar_m,
    formatar_percentual,
    formatar_proporcao,
)
from calculos.inclinacao import (
    calcular_comprimento_inclinado,
    calcular_comprimento_necessario,
    calcular_numero_segmentos,
)

NORMA = "ABNT NBR 9050:2020"
TOLERANCIA = 1e-6  # tolerância (em pontos percentuais) para comparações

# Inclinações-limite como frações exatas
I_1_20 = 100.0 / 20.0   # 5,00%
I_1_16 = 100.0 / 16.0   # 6,25%
I_1_12 = 100.0 / 12.0   # 8,333...%
I_1_10 = 100.0 / 10.0   # 10,00%
I_1_8 = 100.0 / 8.0     # 12,50%

INCLINACAO_MINIMA_RAMPA = I_1_20       # a partir de 5% a superfície é rampa
PATAMAR_MIN_CM = 120.0
LARGURA_RECOMENDAVEL_CM = 150.0
LARGURA_MIN_ADMISSIVEL_CM = 120.0
LARGURA_MIN_EXISTENTE_CM = 90.0
SEGMENTO_MAX_LARGURA_REDUZIDA_CM = 400.0
DESNIVEL_SEM_TRATAMENTO_CM = 0.5       # 5 mm
DESNIVEL_CHANFRO_CM = 2.0              # 20 mm

STATUS_ATENDE = "ATENDE"
STATUS_NAO_ATENDE = "NÃO ATENDE"
STATUS_ATENCAO = "ATENÇÃO"
STATUS_INFO = "INFORMATIVO"


@dataclass(frozen=True)
class FaixaInclinacao:
    """Uma linha das Tabelas 4 ou 5 da norma."""
    codigo: str
    rotulo: str
    i_min: float
    i_min_inclusivo: bool
    i_max: float
    desnivel_max_segmento_cm: float
    max_segmentos: Optional[int]
    somente_reforma: bool
    referencia: str

    def contem(self, inclinacao):
        if self.i_min_inclusivo:
            acima = inclinacao >= self.i_min - TOLERANCIA
        else:
            acima = inclinacao > self.i_min + TOLERANCIA
        return acima and inclinacao <= self.i_max + TOLERANCIA

    def descricao_limites(self):
        maximo = "sem limite" if self.max_segmentos is None else str(self.max_segmentos)
        return (
            f"{self.rotulo}; desnível máximo por segmento "
            f"{formatar_m(self.desnivel_max_segmento_cm, 3 if self.desnivel_max_segmento_cm < 10 else 2)}; "
            f"nº máximo de segmentos: {maximo}"
        )


FAIXAS_TABELA_4 = (
    FaixaInclinacao("T4-a", "i = 5,00% (1:20)", I_1_20, True, I_1_20,
                    150.0, None, False, f"{NORMA}, 6.6.2.1, Tabela 4"),
    FaixaInclinacao("T4-b", "5,00% < i ≤ 6,25% (1:16)", I_1_20, False, I_1_16,
                    100.0, None, False, f"{NORMA}, 6.6.2.1, Tabela 4"),
    FaixaInclinacao("T4-c", "6,25% < i ≤ 8,33% (1:12)", I_1_16, False, I_1_12,
                    80.0, 15, False, f"{NORMA}, 6.6.2.1, Tabela 4"),
)

FAIXAS_TABELA_5 = (
    FaixaInclinacao("T5-a", "8,33% < i ≤ 10,00% (1:10)", I_1_12, False, I_1_10,
                    20.0, 4, True, f"{NORMA}, Tabela 5 (reformas)"),
    FaixaInclinacao("T5-b", "10,00% < i ≤ 12,50% (1:8)", I_1_10, False, I_1_8,
                    7.5, 1, True, f"{NORMA}, Tabela 5 (reformas)"),
)

# Opções exibidas na interface: (rótulo, inclinação em %, ou None = automática)
OPCOES_INCLINACAO_REFERENCIA = (
    ("Automática (menor comprimento admissível)", None),
    ("5,00% (1:20)", I_1_20),
    ("6,25% (1:16)", I_1_16),
    ("8,33% (1:12)", I_1_12),
    ("10,00% (1:10) – somente reforma", I_1_10),
    ("12,50% (1:8) – somente reforma", I_1_8),
)

ELEMENTOS_NAO_AVALIADOS = (
    "Patamares em mudanças de direção (dimensão igual à largura da rampa).",
    "Corrimãos (alturas, continuidade, prolongamentos e fixação).",
    "Guarda-corpos e guias de balizamento nas laterais sem parede.",
    "Inclinação transversal da rampa (máx. 2% em pisos internos e 3% em externos).",
    "Revestimento do piso (regular, firme, estável e antiderrapante).",
    "Sinalização visual e tátil no início e no término da rampa.",
    "Continuidade da rota acessível, áreas de manobra e interferências (portas, grelhas, drenagem).",
    "Estrutura, materiais e execução da obra.",
)


def opcoes_referencia(reforma):
    """Opções de inclinação de referência disponíveis para o contexto informado."""
    if reforma:
        return OPCOES_INCLINACAO_REFERENCIA
    return tuple(op for op in OPCOES_INCLINACAO_REFERENCIA
                 if op[1] is None or op[1] <= I_1_12 + TOLERANCIA)


def faixas_permitidas(reforma):
    return FAIXAS_TABELA_4 + (FAIXAS_TABELA_5 if reforma else ())


@dataclass(frozen=True)
class Classificacao:
    """Resultado do enquadramento de uma inclinação.

    situacao:
        "piso"              -> abaixo de 5%, não caracteriza rampa
        "faixa"             -> dentro de uma faixa admitida no contexto
        "somente_reforma"   -> dentro da Tabela 5, mas o contexto não é reforma
        "acima_do_limite"   -> acima de todas as faixas
    """
    situacao: str
    faixa: Optional[FaixaInclinacao]


def classificar_inclinacao(inclinacao, reforma):
    if inclinacao < INCLINACAO_MINIMA_RAMPA - TOLERANCIA:
        return Classificacao("piso", None)
    for faixa in FAIXAS_TABELA_4:
        if faixa.contem(inclinacao):
            return Classificacao("faixa", faixa)
    for faixa in FAIXAS_TABELA_5:
        if faixa.contem(inclinacao):
            return Classificacao("faixa" if reforma else "somente_reforma", faixa)
    return Classificacao("acima_do_limite", None)


@dataclass(frozen=True)
class Dimensionamento:
    """Rampa dimensionada para uma inclinação, já dividida em segmentos."""
    inclinacao: float
    faixa: Optional[FaixaInclinacao]
    numero_segmentos: int
    desnivel_segmento_cm: float
    comprimento_segmento_cm: float
    comprimento_rampas_cm: float
    numero_patamares_intermediarios: int
    comprimento_patamares_cm: float
    comprimento_total_cm: float
    comprimento_inclinado_total_cm: float
    numero_segmentos_admissivel: bool


def dimensionar_rampa(altura_cm, inclinacao, faixa=None):
    """Divide o desnível em segmentos iguais e soma os patamares intermediários.

    Sem faixa (inclinação abaixo de 5% ou fora das tabelas), considera um
    único plano inclinado.
    """
    if faixa is None:
        numero = 1
    else:
        numero = calcular_numero_segmentos(altura_cm, faixa.desnivel_max_segmento_cm)
    desnivel_seg = altura_cm / numero
    comp_seg = calcular_comprimento_necessario(desnivel_seg, inclinacao)
    comp_rampas = comp_seg * numero
    n_patamares = numero - 1
    comp_patamares = n_patamares * PATAMAR_MIN_CM
    admissivel = (faixa is None or faixa.max_segmentos is None
                  or numero <= faixa.max_segmentos)
    return Dimensionamento(
        inclinacao=inclinacao,
        faixa=faixa,
        numero_segmentos=numero,
        desnivel_segmento_cm=desnivel_seg,
        comprimento_segmento_cm=comp_seg,
        comprimento_rampas_cm=comp_rampas,
        numero_patamares_intermediarios=n_patamares,
        comprimento_patamares_cm=comp_patamares,
        comprimento_total_cm=comp_rampas + comp_patamares,
        comprimento_inclinado_total_cm=numero * calcular_comprimento_inclinado(desnivel_seg, comp_seg),
        numero_segmentos_admissivel=admissivel,
    )


def solucao_menor_comprimento(altura_cm, reforma):
    """Entre as faixas admitidas, escolhe a que ocupa o menor comprimento total.

    Para cada faixa usa a inclinação máxima dela. Em caso de empate, prefere
    a inclinação mais suave.
    """
    candidatos = [dimensionar_rampa(altura_cm, f.i_max, f) for f in faixas_permitidas(reforma)]
    validos = [d for d in candidatos if d.numero_segmentos_admissivel]
    return min(validos, key=lambda d: (round(d.comprimento_total_cm, 6), d.inclinacao))


def inclinacao_mais_suave_que_cabe(altura_cm, disponivel_cm, reforma):
    """Rampa mais suave (menor inclinação) que cabe no comprimento disponível.

    Devolve um Dimensionamento ou None se nenhuma configuração admitida cabe.
    """
    i_direta = altura_cm * 100.0 / disponivel_cm
    if i_direta < INCLINACAO_MINIMA_RAMPA - TOLERANCIA:
        return dimensionar_rampa(altura_cm, i_direta, None)

    for faixa in faixas_permitidas(reforma):
        numero = calcular_numero_segmentos(altura_cm, faixa.desnivel_max_segmento_cm)
        if faixa.max_segmentos is not None and numero > faixa.max_segmentos:
            continue
        espaco_rampas = disponivel_cm - (numero - 1) * PATAMAR_MIN_CM
        if espaco_rampas <= 0:
            continue
        i_necessaria = altura_cm * 100.0 / espaco_rampas
        inclinacao = max(i_necessaria, faixa.i_min)
        if faixa.contem(inclinacao):
            return dimensionar_rampa(altura_cm, inclinacao, faixa)
    return None


@dataclass(frozen=True)
class Criterio:
    titulo: str
    status: str
    detalhe: str
    referencia: str


# --------------------------------------------------------------------------
# Avaliação dos critérios
# --------------------------------------------------------------------------

def avaliar_inclinacao_referencia(dimensionamento, reforma):
    i = dimensionamento.inclinacao
    texto_i = f"{formatar_percentual(i)} ({formatar_proporcao(i)})"
    classificacao = classificar_inclinacao(i, reforma)
    titulo = "Inclinação de referência adotada"

    if classificacao.situacao == "piso":
        return Criterio(titulo, STATUS_INFO,
                        f"{texto_i} é inferior a 5%: a superfície não é caracterizada como rampa.",
                        f"{NORMA}, 6.3.3")
    if classificacao.situacao == "somente_reforma":
        return Criterio(titulo, STATUS_NAO_ATENDE,
                        f"{texto_i} só é admitida em reformas (Tabela 5). Marque a opção "
                        f"de reforma ou escolha inclinação de até 8,33%.",
                        classificacao.faixa.referencia)
    if classificacao.situacao == "acima_do_limite":
        limite = "12,50%" if reforma else "8,33%"
        return Criterio(titulo, STATUS_NAO_ATENDE,
                        f"{texto_i} está acima do limite de {limite}.",
                        f"{NORMA}, Tabelas 4 e 5")

    faixa = classificacao.faixa
    if not dimensionamento.numero_segmentos_admissivel:
        return Criterio(titulo, STATUS_NAO_ATENDE,
                        f"{texto_i}: o desnível exige {dimensionamento.numero_segmentos} segmentos, "
                        f"acima do máximo de {faixa.max_segmentos} para a faixa {faixa.rotulo}.",
                        faixa.referencia)
    detalhe = (f"{texto_i} enquadrada na faixa {faixa.rotulo}. "
               f"{dimensionamento.numero_segmentos} segmento(s) de "
               f"{formatar_cm(dimensionamento.desnivel_segmento_cm)} de desnível "
               f"(máximo {formatar_cm(faixa.desnivel_max_segmento_cm)} por segmento).")
    if faixa.somente_reforma:
        detalhe += " Admitida apenas em reformas, quando esgotadas as soluções da Tabela 4."
        return Criterio(titulo, STATUS_ATENCAO, detalhe, faixa.referencia)
    return Criterio(titulo, STATUS_ATENDE, detalhe, faixa.referencia)


def avaliar_inclinacao_calculada(inclinacao_calculada, altura_cm, reforma):
    i = inclinacao_calculada
    texto_i = f"{formatar_percentual(i)} ({formatar_proporcao(i)})"
    titulo = "Inclinação se a rampa ocupar todo o espaço disponível"
    classificacao = classificar_inclinacao(i, reforma)

    if classificacao.situacao == "piso":
        return Criterio(titulo, STATUS_ATENDE,
                        f"{texto_i} é inferior a 5%: a superfície não é caracterizada como rampa "
                        f"e a inclinação longitudinal está abaixo do limite de rampa.",
                        f"{NORMA}, 6.3.3")
    if classificacao.situacao == "somente_reforma":
        return Criterio(titulo, STATUS_NAO_ATENDE,
                        f"{texto_i} excede 8,33% (1:12). Inclinações entre 8,33% e 12,50% só "
                        f"são admitidas em reformas (Tabela 5), esgotadas as soluções da Tabela 4.",
                        f"{NORMA}, Tabelas 4 e 5")
    if classificacao.situacao == "acima_do_limite":
        limite = "12,50% (1:8)" if reforma else "8,33% (1:12)"
        return Criterio(titulo, STATUS_NAO_ATENDE,
                        f"{texto_i} excede o limite máximo de {limite}.",
                        f"{NORMA}, Tabelas 4 e 5")

    faixa = classificacao.faixa
    numero = calcular_numero_segmentos(altura_cm, faixa.desnivel_max_segmento_cm)
    if faixa.max_segmentos is not None and numero > faixa.max_segmentos:
        return Criterio(titulo, STATUS_NAO_ATENDE,
                        f"{texto_i} está na faixa {faixa.rotulo}, mas o desnível exigiria "
                        f"{numero} segmentos (máximo {faixa.max_segmentos}).",
                        faixa.referencia)
    if numero == 1:
        detalhe = (f"{texto_i} está na faixa {faixa.rotulo} e o desnível não excede "
                   f"{formatar_cm(faixa.desnivel_max_segmento_cm)} por segmento.")
        if faixa.somente_reforma:
            return Criterio(titulo, STATUS_ATENCAO,
                            detalhe + " Faixa admitida apenas em reformas.", faixa.referencia)
        return Criterio(titulo, STATUS_ATENDE, detalhe, faixa.referencia)
    return Criterio(titulo, STATUS_ATENCAO,
                    f"{texto_i} está na faixa {faixa.rotulo}, mas o desnível exige {numero} "
                    f"segmentos com patamares intermediários. Um único plano inclinado "
                    f"ocupando todo o espaço não atende; veja a comparação de espaço.",
                    faixa.referencia)


def avaliar_espaco(disponivel_cm, dimensionamento):
    necessario = dimensionamento.comprimento_total_cm
    diferenca = disponivel_cm - necessario
    titulo = "Espaço longitudinal disponível"
    composicao = f"rampa {formatar_cm(dimensionamento.comprimento_rampas_cm)}"
    if dimensionamento.numero_patamares_intermediarios:
        composicao += (f" + {dimensionamento.numero_patamares_intermediarios} patamar(es) "
                       f"intermediário(s) de {formatar_cm(PATAMAR_MIN_CM)}")
    if diferenca >= -TOLERANCIA:
        return Criterio(titulo, STATUS_ATENDE,
                        f"Necessário {formatar_cm(necessario)} ({composicao}); disponível "
                        f"{formatar_cm(disponivel_cm)}. Sobram {formatar_cm(max(diferenca, 0.0))}.",
                        "Cálculo do sistema (c = h x 100 / i) + patamares")
    return Criterio(titulo, STATUS_NAO_ATENDE,
                    f"Necessário {formatar_cm(necessario)} ({composicao}); disponível "
                    f"{formatar_cm(disponivel_cm)}. Faltam {formatar_cm(-diferenca)}.",
                    "Cálculo do sistema (c = h x 100 / i) + patamares")


def avaliar_patamar_inicio(disponivel_cm, dimensionamento):
    titulo = "Patamar de início (mín. 1,20 m)"
    sobra = disponivel_cm - dimensionamento.comprimento_total_cm
    referencia = f"{NORMA}, 6.6.4"
    if sobra < -TOLERANCIA:
        return Criterio(titulo, STATUS_ATENCAO,
                        "Não verificável: o espaço disponível já é insuficiente para a rampa.",
                        referencia)
    if sobra >= PATAMAR_MIN_CM - TOLERANCIA:
        return Criterio(titulo, STATUS_ATENDE,
                        f"A sobra de {formatar_cm(sobra)} comporta um patamar de início de "
                        f"{formatar_cm(PATAMAR_MIN_CM)} dentro do espaço informado.",
                        referencia)
    return Criterio(titulo, STATUS_ATENCAO,
                    f"A sobra de {formatar_cm(max(sobra, 0.0))} é menor que "
                    f"{formatar_cm(PATAMAR_MIN_CM)}. Verifique se existe área plana adicional "
                    f"antes do início da rampa que não invada a circulação adjacente. "
                    f"O patamar de término (piso superior) também deve ser verificado no local.",
                    referencia)


def avaliar_largura(largura_cm, reforma, dimensionamento):
    titulo = "Largura disponível"
    texto = formatar_m(largura_cm)
    if largura_cm >= LARGURA_RECOMENDAVEL_CM - TOLERANCIA:
        return Criterio(titulo, STATUS_ATENDE,
                        f"{texto} atende à largura recomendável de 1,50 m.",
                        f"{NORMA}, 6.6.2.5")
    if largura_cm >= LARGURA_MIN_ADMISSIVEL_CM - TOLERANCIA:
        return Criterio(titulo, STATUS_ATENDE,
                        f"{texto} atende ao mínimo admissível de 1,20 m "
                        f"(recomendável: 1,50 m; a largura deve considerar o fluxo de pessoas).",
                        f"{NORMA}, 6.6.2.5")
    if largura_cm >= LARGURA_MIN_EXISTENTE_CM - TOLERANCIA and reforma:
        if dimensionamento.comprimento_segmento_cm > SEGMENTO_MAX_LARGURA_REDUZIDA_CM + TOLERANCIA:
            return Criterio(titulo, STATUS_NAO_ATENDE,
                            f"{texto} só é admitida em edificação existente com segmentos de no "
                            f"máximo 4,00 m; o segmento calculado tem "
                            f"{formatar_m(dimensionamento.comprimento_segmento_cm)} "
                            f"(verificado pela projeção horizontal).",
                            f"{NORMA}, 6.6.2.7")
        return Criterio(titulo, STATUS_ATENCAO,
                        f"{texto} é inferior a 1,20 m. Em edificação existente, só é admitida "
                        f"quando a largura maior for impraticável, com segmentos de até 4,00 m "
                        f"(segmento calculado: {formatar_m(dimensionamento.comprimento_segmento_cm)}).",
                        f"{NORMA}, 6.6.2.7")
    minimo = "0,90 m (somente edificações existentes)" if reforma else "1,20 m"
    return Criterio(titulo, STATUS_NAO_ATENDE,
                    f"{texto} é inferior ao mínimo de {minimo}.",
                    f"{NORMA}, 6.6.2.5 e 6.6.2.7")


def avaliar_desnivel_pequeno(altura_cm):
    """Observação para desníveis muito pequenos (não exigem rampa completa)."""
    if altura_cm <= DESNIVEL_SEM_TRATAMENTO_CM + TOLERANCIA:
        return Criterio("Desnível muito pequeno", STATUS_INFO,
                        "Desníveis de até 5 mm não demandam tratamento especial.",
                        f"{NORMA}, 6.3.4.1")
    if altura_cm <= DESNIVEL_CHANFRO_CM + TOLERANCIA:
        return Criterio("Desnível pequeno", STATUS_INFO,
                        "Desníveis entre 5 mm e 20 mm podem ser tratados com inclinação "
                        "máxima de 1:2 (50%), sem necessidade de rampa.",
                        f"{NORMA}, 6.3.4.1")
    return None


def gerar_sugestoes(dados, dimensionamento, inclinacao_calculada, mais_suave):
    """Sugestões de ajuste a partir dos resultados (texto em linguagem simples)."""
    sugestoes = []
    diferenca = dados.comprimento_disponivel_cm - dimensionamento.comprimento_total_cm
    suficiente = diferenca >= -TOLERANCIA

    if not suficiente:
        sugestoes.append(
            f"Faltam {formatar_cm(-diferenca)} de comprimento. Alternativas: ampliar o espaço "
            f"longitudinal; dividir a rampa em lances com mudança de direção (rampa em L ou U), "
            f"com patamares de dimensão igual à largura da rampa; ou avaliar um equipamento "
            f"eletromecânico (ex.: plataforma elevatória), que segue normas próprias."
        )
        if not dados.reforma and dados.altura_cm <= FAIXAS_TABELA_5[0].desnivel_max_segmento_cm:
            sugestoes.append(
                "Se a intervenção for uma reforma em edificação existente e as soluções da "
                "Tabela 4 estiverem esgotadas, a Tabela 5 admite inclinações maiores para "
                "desníveis pequenos. Marque a opção de reforma para avaliar esse cenário."
            )
        classificacao = classificar_inclinacao(inclinacao_calculada, dados.reforma)
        if classificacao.situacao in ("acima_do_limite", "somente_reforma"):
            sugestoes.append(
                f"Não execute a rampa apenas no espaço disponível: a inclinação resultante "
                f"seria {formatar_percentual(inclinacao_calculada)}, acima do admitido."
            )
    elif mais_suave is not None and mais_suave.inclinacao < dimensionamento.inclinacao - 0.01:
        sugestoes.append(
            f"O espaço disponível permite uma inclinação mais suave: "
            f"{formatar_percentual(mais_suave.inclinacao)} ({formatar_proporcao(mais_suave.inclinacao)}), "
            f"ocupando {formatar_cm(mais_suave.comprimento_total_cm)}. Rampas mais suaves exigem "
            f"menos esforço do usuário."
        )

    if dimensionamento.numero_segmentos > 1:
        sugestoes.append(
            f"Prever {dimensionamento.numero_patamares_intermediarios} patamar(es) intermediário(s) "
            f"com no mínimo 1,20 m entre os {dimensionamento.numero_segmentos} segmentos."
        )

    if suficiente and diferenca < PATAMAR_MIN_CM - TOLERANCIA:
        sugestoes.append(
            "Garantir área plana de no mínimo 1,20 m no início e no término da rampa, "
            "sem invadir a área de circulação adjacente."
        )

    if dados.largura_disponivel_cm < LARGURA_MIN_ADMISSIVEL_CM - TOLERANCIA:
        sugestoes.append("Ampliar a largura para pelo menos 1,20 m (recomendável 1,50 m).")
    elif dados.largura_disponivel_cm < LARGURA_RECOMENDAVEL_CM - TOLERANCIA:
        sugestoes.append("Se possível, adotar a largura recomendável de 1,50 m.")

    sugestoes.append(
        "Esta é uma análise preliminar. O projeto final deve ser elaborado e verificado por "
        "profissional habilitado, com base no texto integral da ABNT NBR 9050:2020."
    )
    return sugestoes
