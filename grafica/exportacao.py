"""
grafica/exportacao.py
Salva os resultados de uma simulação na pasta resultados/:

- relatorio_<data>_<local>.txt     -> dados, cálculos e análise preliminar
- lateral_<data>_<local>.png       -> vista lateral renderizada com Pillow
- superior_<data>_<local>.png      -> vista superior renderizada com Pillow

As imagens usam a mesma cena desenhada na tela (ver grafica/renderizacao.py).
"""

import os
import re
import unicodedata
from datetime import datetime

from calculos.formatacao import (
    formatar_cm,
    formatar_graus,
    formatar_percentual,
    formatar_proporcao,
)
from grafica.desenho_rampa import construir_cena_lateral
from grafica.renderizacao import renderizar_em_imagem
from grafica.vista_superior import construir_cena_superior


def nome_seguro(texto, limite=40):
    """Converte a descrição em trecho de nome de arquivo (sem acentos e símbolos)."""
    sem_acento = unicodedata.normalize("NFKD", texto).encode("ascii", "ignore").decode("ascii")
    limpo = re.sub(r"[^A-Za-z0-9]+", "_", sem_acento).strip("_").lower()
    return (limpo or "local")[:limite]


def gerar_relatorio_texto(resultado, data_hora=None):
    data_hora = data_hora or datetime.now()
    d = resultado.dados
    dim = resultado.dimensionamento
    linhas = [
        "RAMPVISION – RELATÓRIO DE ANÁLISE PRELIMINAR",
        "=" * 60,
        f"Data/hora: {data_hora.strftime('%d/%m/%Y %H:%M')}",
        f"Local: {d.descricao}",
        f"Contexto: {'reforma em edificação existente' if d.reforma else 'obra nova / situação usual'}",
        "",
        "DADOS INSERIDOS",
        f"  Altura do desnível (h) ............ {formatar_cm(d.altura_cm)}",
        f"  Comprimento horizontal disponível . {formatar_cm(d.comprimento_disponivel_cm)}",
        f"  Largura disponível ................ {formatar_cm(d.largura_disponivel_cm)}",
        "",
        "CÁLCULOS",
        f"  Inclinação com o espaço disponível  i = h/c x 100 = "
        f"{formatar_percentual(resultado.inclinacao_calculada)} "
        f"({formatar_proporcao(resultado.inclinacao_calculada)}; "
        f"{formatar_graus(resultado.angulo_calculado_graus)})",
        f"  Comprimento inclinado nesse caso    L = {formatar_cm(resultado.comprimento_inclinado_disponivel_cm)}",
        f"  Inclinação de referência .......... {resultado.rotulo_referencia}",
        f"  Segmentos de rampa ................ {dim.numero_segmentos} x "
        f"{formatar_cm(dim.desnivel_segmento_cm)} de desnível / "
        f"{formatar_cm(dim.comprimento_segmento_cm)} de projeção",
        f"  Patamares intermediários .......... {dim.numero_patamares_intermediarios} "
        f"({formatar_cm(dim.comprimento_patamares_cm)})",
        f"  Comprimento horizontal necessário . {formatar_cm(dim.comprimento_total_cm)}",
        f"  Comprimento inclinado da rampa .... {formatar_cm(dim.comprimento_inclinado_total_cm)}",
        f"  Diferença (disponível - necessário) {formatar_cm(resultado.diferenca_espaco_cm)}"
        f" -> {'suficiente' if resultado.espaco_suficiente else 'insuficiente'}",
        "",
        "CRITÉRIOS AVALIADOS",
    ]
    for criterio in resultado.criterios:
        linhas.append(f"  [{criterio.status}] {criterio.titulo}")
        linhas.append(f"      {criterio.detalhe}")
        linhas.append(f"      Referência: {criterio.referencia}")
    linhas += ["", "SUGESTÕES"]
    linhas += [f"  - {s}" for s in resultado.sugestoes]
    linhas += ["", "NÃO AVALIADO PELO SISTEMA (verificar em projeto)"]
    linhas += [f"  - {item}" for item in resultado.nao_avaliados]
    linhas += [
        "",
        "AVISO: análise preliminar baseada apenas nos parâmetros implementados.",
        "O RampVision não certifica a acessibilidade de uma construção.",
    ]
    return "\n".join(linhas) + "\n"


def gerar_relatorio_ia(resultado_ia, estimativas, calibracao, data_hora=None):
    """Texto com as estimativas da análise por IA, deixando clara a origem de cada valor."""
    data_hora = data_hora or datetime.now()
    a = resultado_ia.analise
    linhas = [
        "RAMPVISION – ANÁLISE DA FOTOGRAFIA COM IA LOCAL (apoio, não é medição certificada)",
        "=" * 72,
        f"Data/hora: {data_hora.strftime('%d/%m/%Y %H:%M')}",
        f"Modelos: {resultado_ia.modelos} · motor: {resultado_ia.motor} · tempo: "
        f"{resultado_ia.duracao_s:.1f} s · imagem analisada: "
        f"{resultado_ia.largura_processada}x{resultado_ia.altura_processada} px",
        f"Classificação espelho/piso: {a.metodo_classificacao or '—'}",
        f"Escada identificada: {'sim' if a.possui_escada else 'não'} · vista: {a.tipo_vista} · "
        f"qualidade: {a.qualidade_imagem} · confiança: {a.confianca_deteccao}",
        "Calibração: " + (f"{calibracao.descricao} = {calibracao.referencia.valor_cm:g} cm "
                          f"({calibracao.cm_por_px:.4f} cm/px, confiança {calibracao.confianca})"
                          if calibracao else "nenhuma (valores em pixels)"),
        "",
        f"{'Grandeza':34} {'Valor':>10} {'Unid.':7} {'Confiança':10} Origem",
    ]
    for e in estimativas.estimativas:
        valor = "não estimado" if e.valor is None else (f"{e.valor:.1f}" if isinstance(e.valor, float) else str(e.valor))
        linhas.append(f"{e.grandeza[:34]:34} {valor[:10]:>10} {e.unidade:7} {e.confianca:10} {e.origem}")
        if e.observacao:
            linhas.append(f"{'':34}   obs.: {e.observacao}")
    if estimativas.avisos or a.avisos_validacao:
        linhas += ["", "AVISOS"] + [f"  - {x}" for x in estimativas.avisos + a.avisos_validacao]
    if a.problemas_imagem:
        linhas += ["", "PROBLEMAS NA IMAGEM"] + [f"  - {x}" for x in a.problemas_imagem]
    if a.recomendacoes:
        linhas += ["", "RECOMENDAÇÕES"] + [f"  - {x}" for x in a.recomendacoes]
    linhas += ["", "Valores 'calibrada por referência' são estimativas: confirme com trena no local."]
    return "\n".join(linhas) + "\n"


def salvar_analise_ia(pasta, imagem_marcada, resultado_ia, estimativas, calibracao):
    """Grava a imagem com marcações e o relatório das estimativas (só quando o usuário pede)."""
    os.makedirs(pasta, exist_ok=True)
    agora = datetime.now()
    base = agora.strftime("%Y%m%d_%H%M%S")
    caminhos = {
        "imagem": os.path.join(pasta, f"ia_marcacoes_{base}.png"),
        "relatorio": os.path.join(pasta, f"ia_estimativas_{base}.txt"),
    }
    imagem_marcada.save(caminhos["imagem"])
    with open(caminhos["relatorio"], "w", encoding="utf-8") as arquivo:
        arquivo.write(gerar_relatorio_ia(resultado_ia, estimativas, calibracao, agora))
    return caminhos


def salvar_resultados(resultado, pasta):
    """Grava relatório e imagens. Devolve dicionário com os caminhos gerados."""
    os.makedirs(pasta, exist_ok=True)
    agora = datetime.now()
    base = f"{agora.strftime('%Y%m%d_%H%M%S')}_{nome_seguro(resultado.dados.descricao)}"

    caminhos = {
        "relatorio": os.path.join(pasta, f"relatorio_{base}.txt"),
        "lateral": os.path.join(pasta, f"lateral_{base}.png"),
        "superior": os.path.join(pasta, f"superior_{base}.png"),
    }
    with open(caminhos["relatorio"], "w", encoding="utf-8") as arquivo:
        arquivo.write(gerar_relatorio_texto(resultado, agora))
    renderizar_em_imagem(construir_cena_lateral(resultado), 1600, 800).save(caminhos["lateral"])
    renderizar_em_imagem(construir_cena_superior(resultado), 1600, 800).save(caminhos["superior"])
    return caminhos
