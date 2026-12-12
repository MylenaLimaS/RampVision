"""
ferramentas/testar_ia_fotos.py
Teste da análise LOCAL com fotografias reais (sem internet, sem API).

Analisa todas as fotos de uma pasta e grava, para cada uma, a imagem com
marcações e o relatório de estimativas, além de um resumo.csv com o que a IA
realmente encontrou (nada é inventado; erros também são registrados).

Uso (na pasta do projeto, com o ambiente virtual e os modelos instalados):
    python ferramentas\\testar_ia_fotos.py C:\\fotos_teste
    python ferramentas\\testar_ia_fotos.py C:\\fotos_teste --referencia 1=17.5

--referencia N=CM calibra cada foto pela altura do espelho do degrau N.
"""

import argparse
import csv
import os
import sys
from datetime import datetime

RAIZ = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, RAIZ)

from grafica.deteccao_visual import desenhar_marcacoes  # noqa: E402
from grafica.exportacao import gerar_relatorio_ia, nome_seguro  # noqa: E402
from grafica.imagem import EXTENSOES_SUPORTADAS, ErroImagem, carregar_imagem  # noqa: E402
from ia.analise_imagem import ErroImagemInvalida, MotorAnaliseLocal  # noqa: E402
from ia.calibracao import REF_ESPELHO, ReferenciaCalibracao, calibrar, estimar  # noqa: E402
from ia.modelos import ErroModelo  # noqa: E402


def main():
    parser = argparse.ArgumentParser(description="Testa a análise local com fotos reais.")
    parser.add_argument("pasta", help="pasta com as fotografias")
    parser.add_argument("--referencia", default=None,
                        help="calibração: NUMERO_DO_DEGRAU=ALTURA_CM (ex.: 1=17.5)")
    args = parser.parse_args()

    motor = MotorAnaliseLocal()
    if not motor.pronto():
        print("Modelos não instalados. Rode antes: python ferramentas\\baixar_modelos.py")
        return 2
    referencia = None
    if args.referencia:
        numero, valor = args.referencia.split("=")
        referencia = ReferenciaCalibracao(REF_ESPELHO, int(numero), float(valor.replace(",", ".")))

    fotos = sorted(f for f in os.listdir(args.pasta)
                   if os.path.splitext(f)[1].lower() in EXTENSOES_SUPORTADAS)
    if not fotos:
        print("Nenhuma imagem encontrada na pasta.")
        return 1
    saida = os.path.join(RAIZ, "resultados", "testes_ia", datetime.now().strftime("%Y%m%d_%H%M%S"))
    os.makedirs(saida, exist_ok=True)
    linhas = []
    for indice, nome in enumerate(fotos, start=1):
        print(f"[{indice}/{len(fotos)}] {nome} ... ", end="", flush=True)
        linha = {"arquivo": nome}
        try:
            caminho = os.path.join(args.pasta, nome)
            imagem = carregar_imagem(caminho)
            resultado = motor.analisar(imagem, caminho)
            a = resultado.analise
            calibracao = None
            if referencia and any(d.numero == referencia.indice for d in a.degraus):
                calibracao = calibrar(a, imagem.width, imagem.height, referencia)
            estimativas = estimar(a, imagem.width, imagem.height, calibracao)
            base = os.path.join(saida, nome_seguro(os.path.splitext(nome)[0]))
            desenhar_marcacoes(imagem, a, calibracao)[0].save(base + "_marcacoes.png")
            with open(base + "_estimativas.txt", "w", encoding="utf-8") as f:
                f.write(gerar_relatorio_ia(resultado, estimativas, calibracao))
            linha.update(escada=a.possui_escada, degraus=a.numero_degraus_visiveis,
                         vista=a.tipo_vista, qualidade=a.qualidade_imagem,
                         problemas="; ".join(a.problemas_imagem), confianca=a.confianca_deteccao,
                         classificacao=a.metodo_classificacao or "",
                         altura_total_cm=estimativas.altura_total_cm,
                         largura_cm=estimativas.largura_cm,
                         tempo_s=round(resultado.duracao_s, 2), motor=resultado.motor, erro="")
            print(f"escada={a.possui_escada}, degraus={a.numero_degraus_visiveis}, "
                  f"vista={a.tipo_vista}, {resultado.duracao_s:.1f} s")
        except (ErroImagemInvalida, ErroImagem, ErroModelo, ValueError) as erro:
            linha["erro"] = f"{type(erro).__name__}: {erro}"
            print(linha["erro"])
        linhas.append(linha)

    campos = ["arquivo", "escada", "degraus", "vista", "qualidade", "problemas", "confianca",
              "classificacao", "altura_total_cm", "largura_cm", "tempo_s", "motor", "erro"]
    with open(os.path.join(saida, "resumo.csv"), "w", newline="", encoding="utf-8-sig") as f:
        escritor = csv.DictWriter(f, fieldnames=campos, delimiter=";")
        escritor.writeheader()
        for linha in linhas:
            escritor.writerow({c: linha.get(c, "") for c in campos})
    print(f"\nResultados em: {saida}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
