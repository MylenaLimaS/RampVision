"""
main.py
Ponto de entrada do RampVision.

Execute a partir da pasta do projeto, com o ambiente virtual ativado:
    python main.py
"""

import os
import sys
import tkinter as tk
from tkinter import filedialog, messagebox, ttk

DIRETORIO_PROJETO = os.path.dirname(os.path.abspath(__file__))
if DIRETORIO_PROJETO not in sys.path:
    sys.path.insert(0, DIRETORIO_PROJETO)

from grafica.imagem import TIPOS_ARQUIVO, ErroImagem, carregar_imagem  # noqa: E402
from ia.analise_imagem import MotorAnaliseLocal  # noqa: E402
from ia.modelos import PASTA_MODELOS, modelos_obrigatorios_presentes, verificar_modelos  # noqa: E402
from interface.estilos import aplicar_icone, configurar_estilos  # noqa: E402
from interface.tela_analise import TelaAnalise  # noqa: E402
from interface.tela_ia import TelaIA  # noqa: E402
from interface.tela_inicial import TelaInicial  # noqa: E402
from interface.tela_resultado import TelaResultado  # noqa: E402

PASTA_RESULTADOS = os.path.join(DIRETORIO_PROJETO, "resultados")
PASTA_IMAGENS = os.path.join(DIRETORIO_PROJETO, "recursos", "imagens")

def ativar_dpi_windows():
    """Evita interface borrada em telas com escala de 125%/150% no Windows."""
    if not sys.platform.startswith("win"):
        return
    try:
        import ctypes
        ctypes.windll.shcore.SetProcessDpiAwareness(1)
    except Exception:
        try:
            import ctypes
            ctypes.windll.user32.SetProcessDPIAware()
        except Exception:
            pass


class AplicacaoRampVision(tk.Tk):
    def __init__(self):
        super().__init__()
        self.title("RampVision – Simulação e Análise de Rampas de Acessibilidade")
        configurar_estilos(self)
        self._icone = aplicar_icone(self)   # referência mantida de propósito

        largura = max(1100, int(self.winfo_screenwidth() * 0.85))
        altura = max(700, int(self.winfo_screenheight() * 0.85))
        largura = min(largura, self.winfo_screenwidth())
        altura = min(altura, self.winfo_screenheight())
        x = (self.winfo_screenwidth() - largura) // 2
        y = max(0, (self.winfo_screenheight() - altura) // 2 - 20)
        self.geometry(f"{largura}x{altura}+{x}+{y}")
        self.minsize(1000, 620)
        if sys.platform.startswith("win") and self.winfo_screenheight() < 900:
            self.state("zoomed")   # telas baixas (notebooks): abre maximizado

        self.foto = None
        self.caminho_foto = None
        self.pasta_resultados = PASTA_RESULTADOS
        self.pasta_modelos = PASTA_MODELOS
        self.origens_medidas = None      # origem de cada medida quando vierem da tela de IA
        self._motor_ia = None            # carregado só quando a análise é usada
        self.var_estado_ia = tk.StringVar(value="")
        # RAMPVISION_SEM_DOWNLOAD=1 desliga o download automático (usado nos testes)
        self.download_automatico = os.environ.get("RAMPVISION_SEM_DOWNLOAD") != "1"

        container = ttk.Frame(self)
        container.pack(fill="both", expand=True)
        container.rowconfigure(0, weight=1)
        container.columnconfigure(0, weight=1)

        self.tela_inicial = TelaInicial(container, self)
        self.tela_analise = TelaAnalise(container, self)
        self.tela_resultado = TelaResultado(container, self)
        self.tela_ia = TelaIA(container, self)
        for tela in (self.tela_inicial, self.tela_analise, self.tela_resultado, self.tela_ia):
            tela.grid(row=0, column=0, sticky="nsew")

        self.tela_atual = None
        self._preparacao_ia_executada = False
        self.mostrar_tela_inicial()
        self._id_preparacao_ia = self.after(800, self.preparar_ia)
        self.protocol("WM_DELETE_WINDOW", self.encerrar)
    # ------------------------------------------------------------ navegação
    def _mostrar(self, tela):
        if self.tela_atual is self.tela_resultado and tela is not self.tela_resultado:
            self.tela_resultado.parar_animacao()
        tela.tkraise()
        self.tela_atual = tela

    def mostrar_tela_inicial(self):
        self._mostrar(self.tela_inicial)

    def mostrar_tela_analise(self):
        self._mostrar(self.tela_analise)

    def mostrar_tela_resultado(self, resultado):
        self.tela_resultado.exibir(resultado)
        self._mostrar(self.tela_resultado)

    def mostrar_tela_ia(self, iniciar_analise=False):
        """Abre a tela de IA. Se pedido, já inicia a análise (só se ainda não houver resultado)."""
        self.tela_ia.ao_exibir()
        self._mostrar(self.tela_ia)
        if iniciar_analise and self.tela_ia.resultado_ia is None:
            self.tela_ia.analisar()

    def nova_analise(self):
        """Começa do zero: limpa o formulário e remove a fotografia anterior."""
        self.remover_fotografia()
        self.tela_analise.limpar()
        self.mostrar_tela_analise()

    # ----------------------------------------------------------- fotografia
    def carregar_fotografia(self):
        pasta_inicial = PASTA_IMAGENS if os.path.isdir(PASTA_IMAGENS) else DIRETORIO_PROJETO
        caminho = filedialog.askopenfilename(parent=self, title="Selecione a fotografia do local",
                                             filetypes=TIPOS_ARQUIVO, initialdir=pasta_inicial)
        if not caminho:
            return False
        return self.definir_fotografia(caminho)

    def definir_fotografia(self, caminho):
        try:
            imagem = carregar_imagem(caminho)
        except ErroImagem as erro:
            messagebox.showerror("Fotografia", str(erro), parent=self)
            return False
        self.foto = imagem
        self.caminho_foto = caminho
        self._notificar_foto()
        return True

    def carregar_fotografia_e_iniciar(self):
        if self.carregar_fotografia():
            self.mostrar_tela_analise()

    def remover_fotografia(self):
        self.foto = None
        self.caminho_foto = None
        self._notificar_foto()

    def _notificar_foto(self):
        self.tela_analise.atualizar_foto()
        self.tela_resultado.atualizar_foto()
        self.tela_ia.redefinir()

   
    # ------------------------------------------------------------ IA local
    def preparar_ia(self):
        """Ao abrir o programa: se faltar algum modelo, baixa sozinho em segundo plano."""
        self._id_preparacao_ia = None
        if self._preparacao_ia_executada:
            return

        self._preparacao_ia_executada = True

        if all(s.presente for s in verificar_modelos(self.pasta_modelos)):
            self.var_estado_ia.set("IA local pronta (funciona sem internet).")

        elif self.download_automatico:
            self.tela_ia.baixar()

        elif not modelos_obrigatorios_presentes(self.pasta_modelos):
            self.var_estado_ia.set("IA local ainda não preparada.")
    
    def descartar_motor_ia(self):
        self._motor_ia = None
    
    def obter_motor_ia(self):
        """Motor de análise local (criado uma vez; os modelos são carregados sob demanda)."""
        if self._motor_ia is None:
            self._motor_ia = MotorAnaliseLocal(self.pasta_modelos)
        return self._motor_ia

    def encerrar(self):
        if self._id_preparacao_ia is not None:
            try:
                self.after_cancel(self._id_preparacao_ia)
            except tk.TclError:
                pass
            self._id_preparacao_ia = None

        self.tela_ia.cancelar()
        self.tela_resultado.parar_animacao()
        self.destroy()


def main():
    ativar_dpi_windows()
    app = AplicacaoRampVision()
    app.mainloop()


if __name__ == "__main__":
    main()
