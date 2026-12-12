"""
ferramentas/baixar_modelos.py
Baixa os modelos de IA locais (UMA ÚNICA VEZ; requer internet só agora).

Uso, na pasta do projeto e com o ambiente virtual:
    python ferramentas\\baixar_modelos.py            (segmentação + profundidade, ~115 MB)
    python ferramentas\\baixar_modelos.py --minimo   (só segmentação, ~15 MB)

Depois disso, a análise de imagens funciona sem internet.
Normalmente não é preciso: o programa baixa os modelos sozinho na primeira vez que é aberto.
"""

import argparse
import os
import sys

RAIZ = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, RAIZ)

from ia.modelos import MODELOS, ErroModelo, baixar_modelos, motor_disponivel, verificar_modelos  # noqa: E402


def mostrar_progresso(rotulo, recebido, total):
    if total:
        print(f"\r  {rotulo}: {recebido / 1e6:6.1f} de {total / 1e6:.1f} MB "
              f"({100 * recebido / total:5.1f}%)", end="", flush=True)
    else:
        print(f"\r  {rotulo}: {recebido / 1e6:6.1f} MB", end="", flush=True)


def main():
    parser = argparse.ArgumentParser(description="Baixa os modelos de IA locais do RampVision.")
    parser.add_argument("--minimo", action="store_true",
                        help="baixa só o modelo obrigatório (segmentação)")
    args = parser.parse_args()

    print("Modelos do RampVision (executados localmente, na CPU):")
    for esp in MODELOS:
        print(f"  - {esp.nome} [{'obrigatório' if esp.obrigatorio else 'recomendado'}] "
              f"– licença: {esp.licenca}")
    print(f"Motor de execução detectado: {motor_disponivel()}\n")
    try:
        baixados = baixar_modelos(incluir_opcionais=not args.minimo, progresso=mostrar_progresso)
    except ErroModelo as erro:
        print(f"\nERRO: {erro}")
        return 1
    print()
    print("Baixados agora: " + (", ".join(baixados) if baixados else "nenhum (já estavam instalados)"))
    for situacao in verificar_modelos():
        estado = "OK" if situacao.presente else "ausente"
        print(f"  [{estado}] {situacao.especificacao.nome} ({situacao.tamanho_bytes / 1e6:.1f} MB)")
    print("\nPronto. A análise de imagens agora funciona sem internet.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
