"""
calculos/simulacao.py
Orquestra os cálculos: recebe os dados validados, executa as fórmulas,
dimensiona a rampa de referência e reúne a análise preliminar num único
objeto (ResultadoSimulacao), consumido pela interface e pela exportação.
"""

from dataclasses import dataclass, field
from typing import List, Optional

from calculos.acessibilidade import (
    ELEMENTOS_NAO_AVALIADOS,
    Criterio,
    Dimensionamento,
    avaliar_desnivel_pequeno,
    avaliar_espaco,
    avaliar_inclinacao_calculada,
    avaliar_inclinacao_referencia,
    avaliar_largura,
    avaliar_patamar_inicio,
    classificar_inclinacao,
    dimensionar_rampa,
    gerar_sugestoes,
    inclinacao_mais_suave_que_cabe,
    solucao_menor_comprimento,
)
from calculos.formatacao import formatar_percentual, formatar_proporcao
from calculos.inclinacao import (
    calcular_angulo_graus,
    calcular_comprimento_inclinado,
    calcular_diferenca_espaco,
    calcular_inclinacao,
)
from calculos.validacao import DadosEntrada


@dataclass
class ResultadoSimulacao:
    dados: DadosEntrada
    inclinacao_calculada: float           # h / c_disponível x 100
    angulo_calculado_graus: float
    comprimento_inclinado_disponivel_cm: float
    rotulo_referencia: str
    dimensionamento: Dimensionamento      # rampa proposta (inclinação de referência)
    angulo_referencia_graus: float
    diferenca_espaco_cm: float            # disponível - necessário
    mais_suave: Optional[Dimensionamento]
    criterios: List[Criterio] = field(default_factory=list)
    sugestoes: List[str] = field(default_factory=list)
    nao_avaliados: List[str] = field(default_factory=list)

    @property
    def espaco_suficiente(self):
        return self.diferenca_espaco_cm >= -1e-6


def executar_simulacao(dados, inclinacao_referencia=None):
    """Executa a simulação completa.

    inclinacao_referencia: inclinação em % escolhida pelo usuário, ou None
    para a escolha automática (menor comprimento admissível).
    """
    h = dados.altura_cm
    c_disp = dados.comprimento_disponivel_cm

    i_calc = calcular_inclinacao(h, c_disp)
    l_disp = calcular_comprimento_inclinado(h, c_disp)

    if inclinacao_referencia is None:
        dimensionamento = solucao_menor_comprimento(h, dados.reforma)
        rotulo = (f"Automática – menor comprimento admissível: "
                  f"{formatar_percentual(dimensionamento.inclinacao)} "
                  f"({formatar_proporcao(dimensionamento.inclinacao)})")
    else:
        # Classifica com reforma=True apenas para obter os limites de segmento
        # da faixa; a admissibilidade no contexto é verificada nos critérios.
        faixa = classificar_inclinacao(inclinacao_referencia, True).faixa
        dimensionamento = dimensionar_rampa(h, inclinacao_referencia, faixa)
        rotulo = (f"Escolhida pelo usuário: {formatar_percentual(inclinacao_referencia)} "
                  f"({formatar_proporcao(inclinacao_referencia)})")

    diferenca = calcular_diferenca_espaco(c_disp, dimensionamento.comprimento_total_cm)
    mais_suave = inclinacao_mais_suave_que_cabe(h, c_disp, dados.reforma)

    criterios = [
        avaliar_inclinacao_referencia(dimensionamento, dados.reforma),
        avaliar_inclinacao_calculada(i_calc, h, dados.reforma),
        avaliar_espaco(c_disp, dimensionamento),
        avaliar_patamar_inicio(c_disp, dimensionamento),
        avaliar_largura(dados.largura_disponivel_cm, dados.reforma, dimensionamento),
    ]
    observacao = avaliar_desnivel_pequeno(h)
    if observacao is not None:
        criterios.append(observacao)

    return ResultadoSimulacao(
        dados=dados,
        inclinacao_calculada=i_calc,
        angulo_calculado_graus=calcular_angulo_graus(i_calc),
        comprimento_inclinado_disponivel_cm=l_disp,
        rotulo_referencia=rotulo,
        dimensionamento=dimensionamento,
        angulo_referencia_graus=calcular_angulo_graus(dimensionamento.inclinacao),
        diferenca_espaco_cm=diferenca,
        mais_suave=mais_suave,
        criterios=criterios,
        sugestoes=gerar_sugestoes(dados, dimensionamento, i_calc, mais_suave),
        nao_avaliados=list(ELEMENTOS_NAO_AVALIADOS),
    )
