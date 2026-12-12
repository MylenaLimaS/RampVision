"""
interface/tela_analise.py
Tela de entrada de dados: medidas do desnível, contexto (obra usual ou
reforma), inclinação de referência e fotografia do local.
"""

import os
import tkinter as tk
from tkinter import ttk

from calculos.acessibilidade import opcoes_referencia
from calculos.simulacao import executar_simulacao
from calculos.validacao import (
    CAMPO_ALTURA,
    CAMPO_COMPRIMENTO,
    CAMPO_DESCRICAO,
    CAMPO_LARGURA,
    ErrosValidacao,
    validar_entrada,
)
from grafica.imagem import VisualizadorImagem

# Casos de teste do enunciado, para demonstração rápida
EXEMPLOS = (
    ("h = 15 cm, espaço 200 cm", ("Entrada principal (exemplo 1)", "15", "200", "150")),
    ("h = 20 cm, espaço 100 cm", ("Porta lateral (exemplo 2)", "20", "100", "120")),
    ("h = 10 cm, espaço 300 cm", ("Calçada (exemplo 3)", "10", "300", "150")),
    ("h = 30 cm, espaço 150 cm", ("Acesso dos fundos (exemplo 4)", "30", "150", "100")),
    ("h = 100 cm, espaço 1500 cm", ("Desnível alto (exemplo 5)", "100", "1500", "150")),
)


class QuadroRolavel(ttk.Frame):
    """Frame com barra de rolagem vertical (Canvas + Frame interno).

    Garante que o formulário continue acessível em telas de pouca altura,
    como notebooks de 1366 x 768.
    """

    def __init__(self, master, fundo="#ffffff"):
        super().__init__(master, style="CartaoInterno.TFrame")
        self.canvas = tk.Canvas(self, background=fundo, highlightthickness=0, borderwidth=0)
        self.barra = ttk.Scrollbar(self, orient="vertical", command=self.canvas.yview)
        self.interno = ttk.Frame(self.canvas, style="CartaoInterno.TFrame")
        self._janela = self.canvas.create_window(0, 0, window=self.interno, anchor="nw")
        self.canvas.configure(yscrollcommand=self.barra.set)
        self.canvas.pack(side="left", fill="both", expand=True)
        self.barra.pack(side="right", fill="y")
        self.interno.bind("<Configure>", self._ajustar_regiao)
        self.canvas.bind("<Configure>",
                         lambda e: self.canvas.itemconfigure(self._janela, width=e.width))
        self.bind("<Enter>", lambda _e: self.bind_all("<MouseWheel>", self._rolar))
        self.bind("<Leave>", lambda _e: self.unbind_all("<MouseWheel>"))

    def _ajustar_regiao(self, _evento=None):
        self.canvas.configure(scrollregion=self.canvas.bbox("all"),
                              width=self.interno.winfo_reqwidth())

    def _rolar(self, evento):
        if self.interno.winfo_reqheight() > self.canvas.winfo_height():
            self.canvas.yview_scroll(int(-evento.delta / 120), "units")


class TelaAnalise(ttk.Frame):
    def __init__(self, master, app):
        super().__init__(master, padding=(20, 14))
        self.app = app

        self.var_descricao = tk.StringVar()
        self.var_altura = tk.StringVar()
        self.var_comprimento = tk.StringVar()
        self.var_largura = tk.StringVar()
        self.var_reforma = tk.BooleanVar(value=False)
        self.var_referencia = tk.StringVar()
        self.var_erros = tk.StringVar()
        self.var_nome_foto = tk.StringVar(value="Nenhuma fotografia selecionada.")
        self.entradas = {}

        cabecalho = ttk.Frame(self)
        cabecalho.pack(fill="x", pady=(0, 10))
        ttk.Label(cabecalho, text="Nova análise – dados do local", style="Cabecalho.TLabel").pack(side="left")
        ttk.Button(cabecalho, text="← Tela inicial", command=self.app.mostrar_tela_inicial).pack(side="right")

        corpo = ttk.Frame(self)
        corpo.pack(fill="both", expand=True)
        corpo.columnconfigure(0, weight=0, minsize=430)
        corpo.columnconfigure(1, weight=1)
        corpo.rowconfigure(0, weight=1)

        self._criar_formulario(corpo).grid(row=0, column=0, sticky="nsew", padx=(0, 14))
        self._criar_painel_foto(corpo).grid(row=0, column=1, sticky="nsew")

        self._atualizar_opcoes_referencia()

    # ------------------------------------------------------------------ layout
    def _criar_formulario(self, pai):
        externo = ttk.Frame(pai, style="Cartao.TFrame", padding=(20, 16))
        externo.columnconfigure(0, weight=1)
        externo.rowconfigure(0, weight=1)
        quadro = QuadroRolavel(externo)
        quadro.grid(row=0, column=0, sticky="nsew")
        cartao = quadro.interno
        cartao.columnconfigure(1, weight=1)
        linha = 0

        ttk.Label(cartao, text="Medidas informadas pelo usuário", style="Secao.TLabel").grid(
            row=linha, column=0, columnspan=3, sticky="w")
        linha += 1
        ttk.Label(cartao, text="Meça no local com trena. Use centímetros; vírgula ou ponto "
                               "para decimais.", style="Ajuda.TLabel", wraplength=380).grid(
            row=linha, column=0, columnspan=3, sticky="w", pady=(0, 12))
        linha += 1

        campos = (
            (CAMPO_DESCRICAO, "Descrição do local", self.var_descricao, "",
             "Ex.: Entrada principal do bloco B"),
            (CAMPO_ALTURA, "Altura do desnível", self.var_altura, "cm",
             "Diferença de nível entre o piso inferior e o superior."),
            (CAMPO_COMPRIMENTO, "Comprimento horizontal disponível", self.var_comprimento, "cm",
             "Espaço livre em frente ao degrau, no sentido da subida."),
            (CAMPO_LARGURA, "Largura disponível", self.var_largura, "cm",
             "Largura livre que a rampa poderá ocupar."),
        )
        for campo, rotulo, variavel, unidade, ajuda in campos:
            ttk.Label(cartao, text=rotulo, style="Cartao.TLabel").grid(
                row=linha, column=0, columnspan=3, sticky="w")
            linha += 1
            entrada = ttk.Entry(cartao, textvariable=variavel, width=30)
            entrada.grid(row=linha, column=0, columnspan=2, sticky="ew")
            entrada.bind("<Return>", self.simular_manual)
            self.entradas[campo] = entrada
            if unidade:
                ttk.Label(cartao, text=unidade, style="Cartao.TLabel").grid(
                    row=linha, column=2, sticky="w", padx=(6, 0))
            linha += 1
            ttk.Label(cartao, text=ajuda, style="Ajuda.TLabel").grid(
                row=linha, column=0, columnspan=3, sticky="w", pady=(0, 8))
            linha += 1

        ttk.Separator(cartao).grid(row=linha, column=0, columnspan=3, sticky="ew", pady=8)
        linha += 1
        ttk.Checkbutton(cartao, text="Reforma em edificação existente",
                        variable=self.var_reforma,
                        command=self._atualizar_opcoes_referencia).grid(
            row=linha, column=0, columnspan=3, sticky="w")
        linha += 1
        ttk.Label(cartao, text="Habilita a Tabela 5 da NBR 9050 (inclinações até 12,5% para "
                               "desníveis pequenos) e a largura mínima excepcional de 0,90 m, "
                               "admitidas só quando as soluções usuais forem impraticáveis.",
                  style="Ajuda.TLabel", wraplength=380).grid(
            row=linha, column=0, columnspan=3, sticky="w", pady=(0, 8))
        linha += 1

        ttk.Label(cartao, text="Inclinação de referência", style="Cartao.TLabel").grid(
            row=linha, column=0, columnspan=3, sticky="w")
        linha += 1
        self.combo_referencia = ttk.Combobox(cartao, textvariable=self.var_referencia,
                                             state="readonly", width=40)
        self.combo_referencia.grid(row=linha, column=0, columnspan=3, sticky="ew")
        linha += 1
        ttk.Label(cartao, text="Usada para calcular o comprimento necessário da rampa proposta.",
                  style="Ajuda.TLabel").grid(row=linha, column=0, columnspan=3, sticky="w",
                                             pady=(0, 6))
        linha += 1

        # Erros e botões ficam FORA da área rolável: sempre visíveis.
        ttk.Label(externo, textvariable=self.var_erros, style="Erro.TLabel",
                  wraplength=390, justify="left").grid(row=1, column=0, sticky="w", pady=(6, 6))

        botoes = ttk.Frame(externo, style="CartaoInterno.TFrame")
        botoes.grid(row=2, column=0, sticky="ew")
        ttk.Button(botoes, text="Simular rampa", style="Primario.TButton",
                   command=self.simular_manual).pack(side="left")
        ttk.Button(botoes, text="Limpar", command=self.limpar).pack(side="left", padx=6)

        botao_exemplos = ttk.Menubutton(botoes, text="Exemplos")
        menu = tk.Menu(botao_exemplos, tearoff=False)
        for rotulo, valores in EXEMPLOS:
            menu.add_command(label=rotulo, command=lambda v=valores: self.preencher(*v))
        botao_exemplos["menu"] = menu
        botao_exemplos.pack(side="left")
        return externo

    def _criar_painel_foto(self, pai):
        cartao = ttk.Frame(pai, style="Cartao.TFrame", padding=20)
        cartao.columnconfigure(0, weight=1)
        cartao.rowconfigure(2, weight=1)

        ttk.Label(cartao, text="Fotografia do local (opcional)", style="Secao.TLabel").grid(
            row=0, column=0, sticky="w")
        ttk.Label(cartao, text="A foto pode ser analisada por IA local (no seu computador, sem "
                               "internet) para identificar e numerar os degraus. Uma foto não tem "
                               "escala conhecida: medidas em centímetros só são estimadas depois "
                               "de você informar uma medida real de referência.",
                  style="Ajuda.TLabel", wraplength=520, justify="left").grid(
            row=1, column=0, sticky="w", pady=(0, 10))

        self.visualizador = VisualizadorImagem(cartao, width=480, height=320)
        self.visualizador.grid(row=2, column=0, sticky="nsew")

        rodape = ttk.Frame(cartao, style="CartaoInterno.TFrame")
        rodape.grid(row=3, column=0, sticky="ew", pady=(10, 0))
        ttk.Label(cartao, textvariable=self.app.var_estado_ia, style="Ajuda.TLabel",
                  wraplength=520).grid(row=4, column=0, sticky="w", pady=(6, 0))
        self.botao_foto = ttk.Button(rodape, text="Carregar fotografia",
                                     command=self.app.carregar_fotografia)
        self.botao_foto.pack(side="left")
        self.botao_remover = ttk.Button(rodape, text="Remover", command=self.app.remover_fotografia,
                                        state="disabled")
        self.botao_remover.pack(side="left", padx=6)
        self.botao_ia = ttk.Button(rodape, text="Analisar imagem com IA",
                                   style="Primario.TButton", command=lambda: self.app.mostrar_tela_ia(iniciar_analise=True),
                                   state="disabled")
        self.botao_ia.pack(side="right")
        ttk.Label(rodape, textvariable=self.var_nome_foto, style="Ajuda.TLabel").pack(
            side="left", padx=6)
        return cartao

    # --------------------------------------------------------------- ações
    def _atualizar_opcoes_referencia(self):
        opcoes = opcoes_referencia(self.var_reforma.get())
        rotulos = [rotulo for rotulo, _ in opcoes]
        self.combo_referencia["values"] = rotulos
        if self.var_referencia.get() not in rotulos:
            self.var_referencia.set(rotulos[0])

    def inclinacao_referencia_escolhida(self):
        for rotulo, valor in opcoes_referencia(self.var_reforma.get()):
            if rotulo == self.var_referencia.get():
                return valor
        return None

    def atualizar_foto(self):
        self.visualizador.definir_imagem(self.app.foto)
        if self.app.foto is None:
            self.var_nome_foto.set("Nenhuma fotografia selecionada.")
            self.botao_foto.configure(text="Carregar fotografia")
            self.botao_remover.configure(state="disabled")
            self.botao_ia.configure(state="disabled")
        else:
            nome = os.path.basename(self.app.caminho_foto or "")
            self.var_nome_foto.set(f"{nome}  ({self.app.foto.width} x {self.app.foto.height} px)")
            self.botao_foto.configure(text="Substituir fotografia")
            self.botao_remover.configure(state="normal")
            self.botao_ia.configure(state="normal")

    def _limpar_destaques(self):
        self.var_erros.set("")
        for entrada in self.entradas.values():
            entrada.configure(style="TEntry")

    def simular_manual(self, _evento=None):
        """Simulação a partir desta tela: todas as medidas são informadas manualmente."""
        self.app.origens_medidas = None
        return self.simular()

    def simular(self, _evento=None):
        self._limpar_destaques()
        try:
            dados = validar_entrada(
                self.var_descricao.get(), self.var_altura.get(),
                self.var_comprimento.get(), self.var_largura.get(),
                self.var_reforma.get(),
            )
        except ErrosValidacao as erros:
            self.var_erros.set("Corrija os campos destacados:\n• " +
                               "\n• ".join(msg for _, msg in erros.erros))
            for campo in erros.campos():
                self.entradas[campo].configure(style="Erro.TEntry")
            self.entradas[erros.campos()[0]].focus_set()
            return None

        try:
            resultado = executar_simulacao(dados, self.inclinacao_referencia_escolhida())
        except ValueError as erro:
            self.var_erros.set(f"Não foi possível simular: {erro}")
            return None

        self.app.mostrar_tela_resultado(resultado)
        return resultado

    def preencher(self, descricao, altura, comprimento, largura, reforma=False):
        self._limpar_destaques()
        self.var_descricao.set(descricao)
        self.var_altura.set(altura)
        self.var_comprimento.set(comprimento)
        self.var_largura.set(largura)
        self.var_reforma.set(reforma)
        self._atualizar_opcoes_referencia()

    def limpar(self):
        self.preencher("", "", "", "")
        self.var_referencia.set(opcoes_referencia(False)[0][0])
        self.entradas[CAMPO_DESCRICAO].focus_set()
