"""
interface/tela_resultado.py
Resultado da simulação: vista lateral, vista superior e fotografia (abas),
mais o painel com dados, cálculos, comparação de espaço, critérios
avaliados, sugestões e itens não avaliados.
"""

import tkinter as tk
from tkinter import messagebox, ttk

from calculos.acessibilidade import PATAMAR_MIN_CM
from calculos.formatacao import (
    formatar_cm,
    formatar_graus,
    formatar_numero,
    formatar_percentual,
    formatar_proporcao,
)
from grafica.animacao import AnimacaoCadeira
from grafica.desenho_rampa import caminho_cadeira, construir_cena_lateral
from grafica.exportacao import salvar_resultados
from grafica.imagem import VisualizadorImagem
from grafica.renderizacao import CanvasCena
from grafica.vista_superior import construir_cena_superior
from interface.estilos import CORES, CORES_STATUS, FONTE


def nome_tag_status(status):
    """Nome de tag do Text sem espaços.

    No Tkinter, um nome com espaço ("status_NÃO ATENDE") é interpretado como
    DUAS tags, e a formatação não é aplicada.
    """
    return "status_" + status.replace(" ", "_")


class TelaResultado(ttk.Frame):
    def __init__(self, master, app):
        super().__init__(master, padding=(16, 12))
        self.app = app
        self.resultado = None
        self.animacao = None
        self.var_titulo = tk.StringVar(value="Resultado da simulação")
        self.var_coordenadas = tk.StringVar(value="")

        cabecalho = ttk.Frame(self)
        cabecalho.pack(fill="x", pady=(0, 8))
        ttk.Label(cabecalho, textvariable=self.var_titulo, style="Cabecalho.TLabel").pack(side="left")
        ttk.Button(cabecalho, text="Nova análise", command=self.app.nova_analise).pack(side="right")
        ttk.Button(cabecalho, text="Salvar resultados", command=self.salvar).pack(side="right", padx=6)
        self.botao_animar = ttk.Button(cabecalho, text="▶ Animar cadeira de rodas",
                                       command=self.alternar_animacao)
        self.botao_animar.pack(side="right")
        ttk.Button(cabecalho, text="← Alterar medidas",
                   command=self.app.mostrar_tela_analise).pack(side="right", padx=6)

        painel = ttk.PanedWindow(self, orient="horizontal")
        painel.pack(fill="both", expand=True)

        # Lado esquerdo: abas com as representações gráficas
        esquerda = ttk.Frame(painel)
        self.abas = ttk.Notebook(esquerda)
        self.abas.pack(fill="both", expand=True)
        self.canvas_lateral = CanvasCena(self.abas, ao_mover_mouse=self._mostrar_coordenadas)
        self.canvas_superior = CanvasCena(self.abas, ao_mover_mouse=self._mostrar_coordenadas)
        self.visualizador = VisualizadorImagem(
            self.abas, texto_vazio="Nenhuma fotografia carregada.\n"
                                   "Use “← Alterar medidas” para carregar uma.")
        self.abas.add(self.canvas_lateral, text="Vista lateral")
        self.abas.add(self.canvas_superior, text="Vista superior")
        self.abas.add(self.visualizador, text="Fotografia")
        ttk.Label(esquerda, textvariable=self.var_coordenadas, style="Status.TLabel").pack(
            fill="x", pady=(4, 0))
        painel.add(esquerda, weight=3)

        # Lado direito: relatório textual
        direita = ttk.Frame(painel)
        self.texto = tk.Text(direita, wrap="word", width=52, relief="flat", padx=14, pady=12,
                             background=CORES["cartao"], foreground=CORES["texto"],
                             font=(FONTE, 10), cursor="arrow")
        rolagem = ttk.Scrollbar(direita, orient="vertical", command=self.texto.yview)
        self.texto.configure(yscrollcommand=rolagem.set)
        rolagem.pack(side="right", fill="y")
        self.texto.pack(side="left", fill="both", expand=True)
        painel.add(direita, weight=2)
        self._configurar_tags()

    # ---------------------------------------------------------------- texto
    def _configurar_tags(self):
        t = self.texto
        t.tag_configure("secao", font=(FONTE, 11, "bold"), foreground=CORES["primaria"],
                        spacing1=12, spacing3=4)
        t.tag_configure("rotulo", foreground=CORES["texto_suave"])
        t.tag_configure("valor", font=(FONTE, 10, "bold"))
        t.tag_configure("formula", font=("Consolas", 9), foreground="#334e68",
                        lmargin1=12, lmargin2=12)
        t.tag_configure("criterio", font=(FONTE, 10, "bold"), spacing1=6)
        t.tag_configure("detalhe", lmargin1=12, lmargin2=12)
        t.tag_configure("referencia", lmargin1=12, lmargin2=12, foreground="#829ab1",
                        font=(FONTE, 8, "italic"))
        t.tag_configure("item", lmargin1=6, lmargin2=18, spacing1=2)
        t.tag_configure("aviso", foreground="#7c5e10", font=(FONTE, 9, "italic"), spacing1=10)
        t.tag_configure("destaque_ok", foreground=CORES_STATUS["ATENDE"][0],
                        font=(FONTE, 10, "bold"))
        t.tag_configure("destaque_falta", foreground=CORES_STATUS["NÃO ATENDE"][0],
                        font=(FONTE, 10, "bold"))
        for status, (cor, fundo) in CORES_STATUS.items():
            t.tag_configure(nome_tag_status(status), foreground=cor, background=fundo,
                            font=(FONTE, 9, "bold"))

    def _linha(self, rotulo, valor):
        self.texto.insert("end", f"{rotulo}: ", "rotulo")
        self.texto.insert("end", f"{valor}\n", "valor")

    def _preencher_texto(self, r):
        t = self.texto
        d = r.dados
        dim = r.dimensionamento
        t.configure(state="normal")
        t.delete("1.0", "end")

        origens = getattr(self.app, "origens_medidas", None) or {}

        def com_origem(valor, campo):
            origem = origens.get(campo, "informada manualmente")
            return f"{valor}  ({origem})"

        t.insert("end", "Dados inseridos\n", "secao")
        self._linha("Local", d.descricao)
        self._linha("Altura do desnível (h)", com_origem(formatar_cm(d.altura_cm), "altura"))
        self._linha("Comprimento horizontal disponível",
                    com_origem(formatar_cm(d.comprimento_disponivel_cm), "comprimento"))
        self._linha("Largura disponível", com_origem(formatar_cm(d.largura_disponivel_cm), "largura"))
        self._linha("Contexto", "reforma em edificação existente" if d.reforma
                    else "situação usual (Tabela 4)")

        t.insert("end", "Cálculos\n", "secao")
        self._linha("Inclinação com o espaço disponível",
                    f"{formatar_percentual(r.inclinacao_calculada)} "
                    f"({formatar_proporcao(r.inclinacao_calculada)}; "
                    f"{formatar_graus(r.angulo_calculado_graus)})")
        t.insert("end", f"i = h / c × 100 = {formatar_numero(d.altura_cm, 1)} / "
                        f"{formatar_numero(d.comprimento_disponivel_cm, 1)} × 100 = "
                        f"{formatar_percentual(r.inclinacao_calculada)}\n", "formula")
        self._linha("Inclinação de referência", r.rotulo_referencia)
        if dim.numero_segmentos == 1:
            t.insert("end", f"c = h × 100 / i = {formatar_numero(d.altura_cm, 1)} × 100 / "
                            f"{formatar_numero(dim.inclinacao)} = "
                            f"{formatar_cm(dim.comprimento_total_cm)}\n", "formula")
        else:
            t.insert("end", f"{dim.numero_segmentos} segmentos de "
                            f"{formatar_numero(dim.desnivel_segmento_cm, 1)} cm:\n"
                            f"c(segmento) = {formatar_numero(dim.desnivel_segmento_cm, 1)} × 100 / "
                            f"{formatar_numero(dim.inclinacao)} = "
                            f"{formatar_cm(dim.comprimento_segmento_cm)}\n"
                            f"c(total) = {dim.numero_segmentos} × "
                            f"{formatar_numero(dim.comprimento_segmento_cm, 1)} + "
                            f"{dim.numero_patamares_intermediarios} × "
                            f"{formatar_numero(PATAMAR_MIN_CM, 0)} (patamares) = "
                            f"{formatar_cm(dim.comprimento_total_cm)}\n", "formula")
        self._linha("Comprimento horizontal necessário", formatar_cm(dim.comprimento_total_cm))
        self._linha("Comprimento inclinado da rampa", formatar_cm(dim.comprimento_inclinado_total_cm))
        t.insert("end", "L = Σ √(h² + c²) por segmento\n", "formula")

        t.insert("end", "Comparação de espaço\n", "secao")
        self._linha("Disponível", formatar_cm(d.comprimento_disponivel_cm))
        self._linha("Necessário", formatar_cm(dim.comprimento_total_cm))
        t.insert("end", "Diferença: ", "rotulo")
        if r.espaco_suficiente:
            t.insert("end", f"sobram {formatar_cm(r.diferenca_espaco_cm)} – espaço suficiente\n",
                     "destaque_ok")
        else:
            t.insert("end", f"faltam {formatar_cm(-r.diferenca_espaco_cm)} – espaço insuficiente\n",
                     "destaque_falta")

        t.insert("end", "Critérios avaliados\n", "secao")
        for criterio in r.criterios:
            t.insert("end", f" {criterio.status} ", nome_tag_status(criterio.status))
            t.insert("end", f"  {criterio.titulo}\n", "criterio")
            t.insert("end", f"{criterio.detalhe}\n", "detalhe")
            t.insert("end", f"{criterio.referencia}\n", "referencia")

        t.insert("end", "Sugestões\n", "secao")
        for sugestao in r.sugestoes:
            t.insert("end", f"• {sugestao}\n", "item")

        t.insert("end", "Não avaliado pelo sistema\n", "secao")
        for item in r.nao_avaliados:
            t.insert("end", f"• {item}\n", "item")

        t.insert("end", "\nAnálise preliminar baseada apenas nos parâmetros implementados. "
                        "O RampVision não certifica a acessibilidade de uma construção.\n", "aviso")
        t.configure(state="disabled")
        t.yview_moveto(0)

    # ------------------------------------------------------------- exibição
    def exibir(self, resultado):
        self.parar_animacao()
        self.resultado = resultado
        self.var_titulo.set(f"Resultado – {resultado.dados.descricao}")
        self.canvas_lateral.definir_cena(construir_cena_lateral(resultado))
        self.canvas_superior.definir_cena(construir_cena_superior(resultado))
        self.atualizar_foto()
        self._preencher_texto(resultado)
        self.abas.select(self.canvas_lateral)

    def atualizar_foto(self):
        self.visualizador.definir_imagem(self.app.foto)

    def _mostrar_coordenadas(self, ponto):
        if ponto is None:
            self.var_coordenadas.set("")
            return
        x, y = ponto
        self.var_coordenadas.set(
            f"Cursor no mundo real: x = {formatar_numero(x, 1)} cm, y = {formatar_numero(y, 1)} cm "
            f"(origem na base do degrau; obtido pela transformação inversa tela → mundo)")

    # ------------------------------------------------------------- animação
    def alternar_animacao(self):
        if self.animacao is not None and self.animacao.em_execucao:
            self.parar_animacao()
        else:
            self.iniciar_animacao()

    def iniciar_animacao(self):
        if self.resultado is None:
            return
        self.parar_animacao()
        self.abas.select(self.canvas_lateral)
        self.canvas_lateral.definir_cena(construir_cena_lateral(self.resultado, incluir_cadeira=False))
        self.animacao = AnimacaoCadeira(self.canvas_lateral, caminho_cadeira(self.resultado),
                                        ao_terminar=self._animacao_terminou)
        self.botao_animar.configure(text="■ Parar animação")
        self.animacao.iniciar()

    def _animacao_terminou(self):
        self.botao_animar.configure(text="▶ Animar cadeira de rodas")

    def parar_animacao(self):
        if self.animacao is not None:
            self.animacao.parar()
            self.animacao = None
            if self.resultado is not None:
                self.canvas_lateral.definir_cena(construir_cena_lateral(self.resultado))
        self.botao_animar.configure(text="▶ Animar cadeira de rodas")

    # ------------------------------------------------------------- exportação
    def salvar(self):
        if self.resultado is None:
            return
        try:
            caminhos = salvar_resultados(self.resultado, self.app.pasta_resultados)
        except OSError as erro:
            messagebox.showerror("Erro ao salvar", f"Não foi possível salvar os arquivos:\n{erro}",
                                 parent=self)
            return
        messagebox.showinfo("Resultados salvos",
                            "Arquivos gerados na pasta resultados:\n\n" +
                            "\n".join(caminhos.values()), parent=self)
