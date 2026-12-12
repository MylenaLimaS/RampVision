"""
interface/tela_ia.py
Tela de análise da fotografia com IA LOCAL (sem internet e sem chave de API).

Fluxo:
    analisar (thread, com progresso) -> ver original x marcações -> calibrar com
    uma medida real -> "Como deseja continuar?"
        A) aceitar as medidas estimadas    B) alterar medidas (todas ou algumas)
    -> calcular a rampa (mesmo fluxo da tela de análise).

Regra do Tkinter: só a thread principal mexe nos widgets. As threads de
trabalho (análise e download) apenas colocam mensagens numa fila.
"""

import queue
import threading
import tkinter as tk
from tkinter import messagebox, ttk

from calculos.formatacao import formatar_numero
from calculos.validacao import converter_numero
from grafica.deteccao_visual import desenhar_marcacoes
from grafica.exportacao import salvar_analise_ia
from grafica.imagem import VisualizadorImagem
from ia.analise_imagem import ErroImagemInvalida, reclassificar_invertendo
from ia.calibracao import (
    ORIGEM_CALIBRADO,
    ORIGEM_INDETERMINADO,
    ORIGEM_USUARIO,
    ReferenciaCalibracao,
    altura_espelho_px,
    calibrar,
    estimar,
    mensagens_situacao,
    opcoes_referencia,
)
from ia.modelos import ErroModelo, baixar_modelos, motor_disponivel, verificar_modelos
from ia.medicao_manual import ORIGEM_MARCACAO
from interface.estilos import CORES, FONTE
from interface.marcador_medidas import MarcadorMedidas
from interface.tela_analise import QuadroRolavel

CORES_NIVEL = {"sucesso": "#1b7a43", "aviso": "#8a5300", "erro": "#b42318", "info": "#1f5f99"}
COR_ORIGEM = {ORIGEM_CALIBRADO: "#1f5f99", ORIGEM_MARCACAO: "#1f5f99", ORIGEM_USUARIO: "#1b7a43",
              ORIGEM_INDETERMINADO: "#b42318"}
PERGUNTA = "A IA realizou uma estimativa das dimensões da estrutura. Como deseja continuar?"
TEXTO_PREPARANDO = ("Preparando a IA local (só na primeira vez): baixando os modelos "
                    "SegFormer-B0 e Depth Anything V2 Small, cerca de 115 MB…")


class TelaIA(ttk.Frame):
    INTERVALO_FILA_MS = 100
    CAMPOS = (("altura", "Altura total do desnível"), ("largura", "Largura disponível"),
              ("comprimento", "Comprimento horizontal disponível"))

    def __init__(self, master, app):
        super().__init__(master, padding=(16, 12))
        self.app = app
        self.resultado_ia = None
        self.calibracao = None
        self.estimativas = None
        self.imagem_marcada = None
        self.opcoes = []
        self.modo_edicao = False
        self._fila = queue.Queue()
        self._geracao = 0
        self._id_fila = None
        self._em_andamento = False
        self._baixando = False
        self._analisar_apos_download = False
        self._estimados = {"altura": None, "largura": None, "comprimento": None}
        self._origem_estimada = {}       # campo -> origem do valor estimado (calibração ou marcação)
        self._origens = {}
        self._vars_degraus = []

        self.var_status = tk.StringVar(value="Carregue uma fotografia e clique em “Analisar imagem com IA”.")
        self.var_modelos = tk.StringVar()
        self.var_referencia = tk.StringVar()
        self.var_valor_ref = tk.StringVar()
        self.var_calibracao = tk.StringVar(value="Sem calibração: medidas em pixels.")
        self.var_descricao = tk.StringVar(value="Local analisado com IA")
        self.vars_medidas = {campo: tk.StringVar() for campo, _ in self.CAMPOS}
        self.vars_origem = {campo: tk.StringVar() for campo, _ in self.CAMPOS}
        self.var_erros = tk.StringVar()
        self.var_observacao = tk.StringVar()
        for campo, var in self.vars_medidas.items():
            var.trace_add("write", lambda *_a, c=campo: self._medida_editada(c))

        self._montar_cabecalho()
        painel = ttk.PanedWindow(self, orient="horizontal")
        painel.pack(fill="both", expand=True)
        painel.add(self._montar_imagens(painel), weight=3)
        painel.add(self._montar_painel_lateral(painel), weight=2)
        self._aplicar_modo()

    # ================================================================ layout
    def _montar_cabecalho(self):
        cab = ttk.Frame(self)
        cab.pack(fill="x", pady=(0, 6))
        ttk.Label(cab, text="Análise da fotografia com IA local", style="Cabecalho.TLabel").pack(side="left")
        ttk.Button(cab, text="← Voltar às medidas", command=self.app.mostrar_tela_analise).pack(side="right")

        barra = ttk.Frame(self)
        barra.pack(fill="x", pady=(0, 8))
        self.botao_analisar = ttk.Button(barra, text="Analisar imagem com IA",
                                         style="Primario.TButton", command=self.analisar)
        self.botao_analisar.pack(side="left")
        self.botao_baixar = ttk.Button(barra, text="Tentar baixar de novo", command=self.baixar)
        self.botao_baixar.pack(side="left", padx=6)
        self.progresso = ttk.Progressbar(barra, mode="determinate", length=170, maximum=100)
        self.progresso.pack(side="left", padx=(4, 0))
        ttk.Label(barra, textvariable=self.var_status, style="Status.TLabel", wraplength=480,
                  justify="left").pack(side="left", padx=10)
        ttk.Label(barra, textvariable=self.var_modelos, style="Status.TLabel",
                  justify="right").pack(side="right")

    def _montar_imagens(self, pai):
        """Duas abas: comparar original x marcações da IA, e marcar medidas manualmente."""
        self.abas_imagem = ttk.Notebook(pai)
        self.abas_imagem.add(self._montar_comparacao(self.abas_imagem), text="Comparar original × IA")
        self.marcador = MarcadorMedidas(self.abas_imagem, ao_usar_medidas=self.usar_medidas_marcadas)
        self.abas_imagem.add(self.marcador, text="Marcar medidas na foto")
        return self.abas_imagem

    def mostrar_marcacao(self):
        self.abas_imagem.select(self.marcador)

    def _montar_comparacao(self, pai):
        quadro = ttk.Frame(pai)
        quadro.columnconfigure(0, weight=1)
        quadro.columnconfigure(1, weight=1)
        quadro.rowconfigure(1, weight=1)
        ttk.Label(quadro, text="Fotografia original", font=(FONTE, 10, "bold")).grid(row=0, column=0, sticky="w")
        ttk.Label(quadro, text="Degraus identificados e numerados (cópia)",
                  font=(FONTE, 10, "bold")).grid(row=0, column=1, sticky="w", padx=(8, 0))
        self.visualizador_original = VisualizadorImagem(quadro, width=360, height=360)
        self.visualizador_original.grid(row=1, column=0, sticky="nsew")
        self.visualizador_marcado = VisualizadorImagem(
            quadro, texto_vazio="As marcações aparecem aqui após a análise.", width=360, height=360)
        self.visualizador_marcado.grid(row=1, column=1, sticky="nsew", padx=(8, 0))
        self.visualizador_marcado.bind("<Double-Button-1>", lambda _e: self.ampliar())
        botoes = ttk.Frame(quadro)
        botoes.grid(row=2, column=0, columnspan=2, sticky="e", pady=(6, 0))
        self.botao_inverter = ttk.Button(botoes, text="Inverter espelhos/pisos",
                                         command=self.inverter_classificacao, state="disabled")
        self.botao_inverter.pack(side="left", padx=(0, 6))
        ttk.Button(botoes, text="Ampliar marcações", command=self.ampliar).pack(side="left", padx=(0, 6))
        ttk.Button(botoes, text="Salvar imagem e estimativas", command=self.salvar).pack(side="left")
        return quadro

    def _montar_painel_lateral(self, pai):
        externo = ttk.Frame(pai, style="Cartao.TFrame", padding=(14, 10))
        externo.rowconfigure(0, weight=1)
        externo.columnconfigure(0, weight=1)
        rolavel = QuadroRolavel(externo)
        rolavel.grid(row=0, column=0, sticky="nsew")
        c = rolavel.interno
        c.columnconfigure(0, weight=1)
        linha = 0

        def secao(texto):
            nonlocal linha
            ttk.Label(c, text=texto, style="Secao.TLabel").grid(row=linha, column=0, sticky="w",
                                                               pady=(8, 2))
            linha += 1

        def ajuda(texto, var=None, estilo="Ajuda.TLabel"):
            nonlocal linha
            opcoes = {"textvariable": var} if var is not None else {"text": texto}
            ttk.Label(c, style=estilo, wraplength=520, justify="left", **opcoes).grid(
                row=linha, column=0, sticky="w")
            linha += 1

        secao("Situação da análise")
        self.texto_mensagens = tk.Text(c, height=8, width=56, wrap="word", relief="flat",
                                       background="#f8fafc", font=(FONTE, 9), padx=8, pady=6)
        self.texto_mensagens.grid(row=linha, column=0, sticky="ew")
        linha += 1
        for nivel, cor in CORES_NIVEL.items():
            self.texto_mensagens.tag_configure(nivel, foreground=cor, font=(FONTE, 9, "bold"))
        self.texto_mensagens.tag_configure("normal", foreground=CORES["texto"])
        self.texto_mensagens.tag_configure("discreto", foreground="#829ab1", font=(FONTE, 8))
        self.texto_mensagens.configure(state="disabled")

        secao("Resultado da análise")
        colunas = ("grandeza", "valor", "unidade", "confianca", "origem")
        self.tabela = ttk.Treeview(c, columns=colunas, show="headings", height=8, selectmode="browse")
        for coluna, titulo, largura in (("grandeza", "Grandeza", 175), ("valor", "Valor", 175),
                                        ("unidade", "Unid.", 54), ("confianca", "Confiança", 74),
                                        ("origem", "Origem", 170)):
            self.tabela.heading(coluna, text=titulo)
            self.tabela.column(coluna, width=largura, anchor="w", stretch=coluna == "origem")
        self.tabela.grid(row=linha, column=0, sticky="ew")
        linha += 1
        self.tabela.bind("<<TreeviewSelect>>", self._mostrar_observacao)
        ajuda("", self.var_observacao)

        secao("Calibração por medida de referência")
        ajuda("Selecione o degrau identificado, informe sua altura real medida com trena e "
              "aplique. As demais medidas são recalculadas a partir dessa referência.")
        linha_cal = ttk.Frame(c, style="CartaoInterno.TFrame")
        linha_cal.grid(row=linha, column=0, sticky="ew", pady=4)
        linha += 1
        self.combo_referencia = ttk.Combobox(linha_cal, textvariable=self.var_referencia,
                                             state="disabled", width=34)
        self.combo_referencia.pack(side="left")
        ttk.Entry(linha_cal, textvariable=self.var_valor_ref, width=8).pack(side="left", padx=4)
        ttk.Label(linha_cal, text="cm", style="Cartao.TLabel").pack(side="left")
        self.botao_calibrar = ttk.Button(linha_cal, text="Aplicar", command=self.aplicar_calibracao,
                                         state="disabled")
        self.botao_calibrar.pack(side="left", padx=(8, 4))
        ttk.Button(linha_cal, text="Remover", command=self.remover_calibracao).pack(side="left")
        ajuda("", self.var_calibracao)

        secao("Medidas para o cálculo da rampa")
        form = ttk.Frame(c, style="CartaoInterno.TFrame")
        form.grid(row=linha, column=0, sticky="ew")
        linha += 1
        form.columnconfigure(3, weight=1)
        ttk.Label(form, text="Descrição do local", style="Cartao.TLabel").grid(row=0, column=0, sticky="w")
        ttk.Entry(form, textvariable=self.var_descricao, width=30).grid(row=0, column=1, columnspan=3,
                                                                       sticky="w", padx=4)
        self.entradas = {}
        self.rotulos_origem = {}
        for i, (campo, rotulo) in enumerate(self.CAMPOS, start=1):
            ttk.Label(form, text=rotulo, style="Cartao.TLabel").grid(row=2 * i - 1, column=0, sticky="w", pady=(4, 0))
            entrada = ttk.Entry(form, textvariable=self.vars_medidas[campo], width=12)
            entrada.grid(row=2 * i - 1, column=1, sticky="w", padx=4, pady=(4, 0))
            self.entradas[campo] = entrada
            ttk.Label(form, text="cm", style="Cartao.TLabel").grid(row=2 * i - 1, column=2, sticky="w")
            origem = tk.Label(form, textvariable=self.vars_origem[campo], background=CORES["cartao"],
                              font=(FONTE, 8, "italic"), anchor="w")
            origem.grid(row=2 * i, column=0, columnspan=3, sticky="w")
            self.rotulos_origem[campo] = origem

        self.quadro_degraus = ttk.Frame(c, style="CartaoInterno.TFrame")
        self.quadro_degraus.grid(row=linha, column=0, sticky="ew", pady=(6, 0))
        linha += 1

        ttk.Label(c, text=PERGUNTA, style="Cartao.TLabel", font=(FONTE, 10, "bold"),
                  wraplength=520, justify="left").grid(row=linha, column=0, sticky="w", pady=(12, 4))
        linha += 1
        self.quadro_opcoes = ttk.Frame(c, style="CartaoInterno.TFrame")
        self.quadro_opcoes.grid(row=linha, column=0, sticky="w")
        linha += 1
        self.botao_aceitar = ttk.Button(self.quadro_opcoes, text="A – Aceitar medidas estimadas",
                                        style="Primario.TButton", command=self.aceitar)
        self.botao_alterar = ttk.Button(self.quadro_opcoes, text="B – Alterar medidas",
                                        command=self.alterar)
        self.botao_calcular = ttk.Button(self.quadro_opcoes, text="Calcular rampa com estas medidas",
                                         style="Primario.TButton", command=self.calcular_rampa)
        self.botao_voltar = ttk.Button(self.quadro_opcoes, text="Voltar às estimativas da IA",
                                       command=self.voltar_estimativas)
        ttk.Label(c, textvariable=self.var_erros, style="Erro.TLabel", wraplength=520,
                  justify="left").grid(row=linha, column=0, sticky="w", pady=(6, 0))
        return externo

    # ================================================================ estado
    def ao_exibir(self):
        self.visualizador_original.definir_imagem(self.app.foto)
        if self.marcador.imagem is not self.app.foto:
            self.marcador.definir_imagem(self.app.foto)
        self._atualizar_situacao_modelos()
        self._atualizar_botao_baixar()
        if self.app.foto is None:
            self.var_status.set("Nenhuma fotografia carregada. Volte e carregue uma foto do local.")

    def _atualizar_situacao_modelos(self):
        partes = []
        for s in verificar_modelos(self.app.pasta_modelos):
            nome = "segmentação" if s.especificacao.chave == "segmentacao" else "profundidade"
            partes.append(f"{nome} {'✓' if s.presente else '✗'}")
        self.var_modelos.set(f"IA local · {', '.join(partes)} · motor: {motor_disponivel()}")

    def redefinir(self):
        """Foto trocada ou removida: descarta a análise anterior (e ignora respostas pendentes)."""
        self._geracao += 1
        self.resultado_ia = None
        self.calibracao = None
        self.estimativas = None
        self.imagem_marcada = None
        self.opcoes = []
        self.visualizador_original.definir_imagem(self.app.foto)
        self.visualizador_marcado.definir_imagem(None)
        self.marcador.definir_imagem(self.app.foto)
        self._origem_estimada = {}
        self.tabela.delete(*self.tabela.get_children())
        self.combo_referencia.configure(values=(), state="disabled")
        self.var_referencia.set("")
        self.var_valor_ref.set("")
        self.botao_calibrar.configure(state="disabled")
        self.botao_inverter.configure(state="disabled")
        self.var_calibracao.set("Sem calibração: medidas em pixels.")
        self.var_observacao.set("")
        self.var_erros.set("")
        self._estimados = {"altura": None, "largura": None, "comprimento": None}
        self.modo_edicao = False
        self._preencher_medidas()
        self._montar_editor_degraus()
        self._escrever_mensagens([])
        self.progresso["value"] = 0
        self.var_status.set("Clique em “Analisar imagem com IA” para analisar a fotografia.")
        self._aplicar_modo()

    def cancelar(self):
        self._geracao += 1
        if self._id_fila is not None:
            try:
                self.after_cancel(self._id_fila)
            except tk.TclError:
                pass
            self._id_fila = None

    # ================================================================ fila de mensagens
    def _iniciar_fila(self):
        if self._id_fila is None:
            self._id_fila = self.after(self.INTERVALO_FILA_MS, self._verificar_fila)

    def _verificar_fila(self):
        self._id_fila = None
        try:
            while True:
                mensagem = self._fila.get_nowait()
                self._tratar_mensagem(*mensagem)
        except queue.Empty:
            pass
        if self._em_andamento or self._baixando:
            self._id_fila = self.after(self.INTERVALO_FILA_MS, self._verificar_fila)

    def _tratar_mensagem(self, tipo, geracao, *dados):
        if tipo == "progresso":
            if geracao == self._geracao:
                texto, fracao = dados
                self.var_status.set(texto)
                self.progresso["value"] = round(100 * fracao)
            return
        if tipo == "download_progresso":
            rotulo, recebido, total = dados
            texto = (f"Preparando a IA (só na primeira vez) – baixando {rotulo}: "
                     f"{recebido / 1e6:.1f}" + (f" de {total / 1e6:.1f} MB" if total else " MB"))
            self.var_status.set(texto)
            self.app.var_estado_ia.set(texto)
            if total:
                self.progresso["value"] = round(100 * recebido / total)
            return
        if tipo == "download_fim":
            self._baixando = False
            self.botao_analisar.configure(state="normal")
            self.app.descartar_motor_ia()        # recarrega os modelos recém-baixados
            self._atualizar_situacao_modelos()
            erro, = dados
            analisar = self._analisar_apos_download
            self._analisar_apos_download = False
            if erro is None:
                self.progresso["value"] = 100
                self.var_status.set("IA local pronta. A análise agora funciona sem internet.")
                self.app.var_estado_ia.set("IA local pronta (funciona sem internet).")
                if analisar and self.app.foto is not None:
                    self.after(50, self.analisar)
            else:
                self.progresso["value"] = 0
                self.app.var_estado_ia.set("Não foi possível preparar a IA local agora: "
                                           "verifique a internet.")
                self._mostrar_erro_simples(
                    "Não foi possível baixar os modelos de IA",
                    f"{erro}\n\nO download acontece automaticamente uma única vez e precisa de "
                    f"internet só nesse momento. Ele será tentado de novo quando você clicar em "
                    f"“Analisar imagem com IA”.")
            self._atualizar_botao_baixar()
            return
        # fim da análise
        self._em_andamento = False
        self.botao_analisar.configure(state="normal")
        self._atualizar_botao_baixar()
        if geracao != self._geracao:
            return            # resultado de uma foto que já foi trocada
        if tipo == "ok":
            self.progresso["value"] = 100
            self._exibir_resultado(dados[0])
        else:
            self.progresso["value"] = 0
            self._exibir_erro(dados[0])

    # ================================================================ download
    def baixar(self, analisar_depois=False):
        """Baixa os modelos automaticamente, sem perguntas, numa thread (a tela não congela)."""
        if analisar_depois:
            self._analisar_apos_download = True
        if self._baixando or self._em_andamento:
            return
        self._baixando = True
        self.botao_baixar.configure(state="disabled")
        self.botao_analisar.configure(state="disabled")
        self.var_status.set(TEXTO_PREPARANDO)
        self.app.var_estado_ia.set(TEXTO_PREPARANDO)
        pasta = self.app.pasta_modelos
        baixar = baixar_modelos

        def trabalhar():
            try:
                baixar(pasta, progresso=lambda r, rec, tot: self._fila.put(
                    ("download_progresso", 0, r, rec, tot)))
                self._fila.put(("download_fim", 0, None))
            except Exception as erro:  # sem internet, disco cheio etc.: vira mensagem
                self._fila.put(("download_fim", 0, erro))

        threading.Thread(target=trabalhar, daemon=True).start()
        self._iniciar_fila()

    def _atualizar_botao_baixar(self):
        """O botão só aparece habilitado se faltar algum modelo (para tentar de novo)."""
        faltando = not all(s.presente for s in verificar_modelos(self.app.pasta_modelos))
        self.botao_baixar.configure(state="normal" if faltando and not self._baixando else "disabled")

    # ================================================================ análise
    def analisar(self):
        if self._baixando:
            # O download automático ainda está em andamento: a análise começa assim que terminar.
            self._analisar_apos_download = True
            self.var_status.set("Aguardando o fim da preparação da IA; a análise começará "
                                "automaticamente.")
            return
        if self._em_andamento:
            return
        if self.app.foto is None:
            messagebox.showinfo("Análise com IA", "Carregue uma fotografia antes de analisar.", parent=self)
            return
        motor = self.app.obter_motor_ia()
        if not motor_pronto(motor):
            # Primeira vez: baixa os modelos sozinho e analisa em seguida, sem perguntar nada.
            self.baixar(analisar_depois=True)
            return

        self._geracao += 1
        geracao = self._geracao
        imagem = self.app.foto.copy()
        caminho = self.app.caminho_foto
        self._em_andamento = True
        self.botao_analisar.configure(state="disabled")
        self.botao_baixar.configure(state="disabled")
        self.progresso["value"] = 0
        self.var_status.set("Iniciando a análise local…")

        def progresso(texto, fracao):
            self._fila.put(("progresso", geracao, texto, fracao))

        def trabalhar():
            try:
                self._fila.put(("ok", geracao, motor.analisar(imagem, caminho, progresso)))
            except Exception as erro:  # qualquer falha vira mensagem; a tela nunca trava
                self._fila.put(("erro", geracao, erro))

        threading.Thread(target=trabalhar, daemon=True).start()
        self._iniciar_fila()

    def _exibir_resultado(self, resultado):
        self.resultado_ia = resultado
        self.calibracao = None
        self.modo_edicao = False
        self._atualizar_opcoes_calibracao()
        self.var_calibracao.set("Sem calibração: medidas em pixels.")
        etapas = ", ".join(f"{nome} {formatar_numero(t, 1)} s" for nome, t in resultado.etapas)
        self.var_status.set(f"Análise concluída em {formatar_numero(resultado.duracao_s, 1)} s ({etapas}).")
        metodo = resultado.analise.metodo_classificacao or ""
        self.botao_inverter.configure(
            state="normal" if resultado.analise.degraus and "posição" in metodo else "disabled")
        self._atualizar()
        if not resultado.analise.degraus:
            # Sem degraus delimitados, a calibração automática não tem o que usar:
            # o caminho é marcar as medidas na foto.
            self.var_calibracao.set("Nenhum degrau foi delimitado automaticamente. Use a aba "
                                    "“Marcar medidas na foto”: desenhe as linhas e informe a "
                                    "medida real de uma delas.")
            self.mostrar_marcacao()

    def _atualizar_opcoes_calibracao(self):
        self.opcoes = opcoes_referencia(self.resultado_ia.analise)
        rotulos = [o.rotulo for o in self.opcoes]
        self.combo_referencia.configure(values=rotulos, state="readonly" if rotulos else "disabled")
        self.botao_calibrar.configure(state="normal" if rotulos else "disabled")
        if self.var_referencia.get() not in rotulos:
            self.var_referencia.set(rotulos[0] if rotulos else "")

    def _exibir_erro(self, erro):
        if isinstance(erro, ErroImagemInvalida):
            titulo = "Imagem inválida"
        elif isinstance(erro, ErroModelo):
            titulo = "Erro nos modelos de IA"
        else:
            titulo = "Não foi possível analisar a imagem"
        self._mostrar_erro_simples(titulo, str(erro))

    def _mostrar_erro_simples(self, titulo, mensagem):
        self.var_status.set(f"{titulo}. Veja os detalhes ao lado.")
        self._escrever_mensagens([("erro", f"{titulo}\n"), ("normal", f"{mensagem}\n"),
                                  ("normal", "\nVocê também pode informar as medidas "
                                             "manualmente (opção B).\n")])

    def inverter_classificacao(self):
        """A heurística de posição pode trocar espelhos e pisos: o usuário corrige com um clique."""
        if self.resultado_ia is None:
            return
        reclassificar_invertendo(self.resultado_ia)
        self.calibracao = None
        self.var_calibracao.set("Classificação invertida: aplique a calibração novamente.")
        self._atualizar_opcoes_calibracao()
        self._atualizar()

    # ================================================================ calibração
    def _opcao_selecionada(self):
        return next((o for o in self.opcoes if o.rotulo == self.var_referencia.get()), None)

    def aplicar_calibracao(self):
        if self.resultado_ia is None:
            return
        opcao = self._opcao_selecionada()
        if opcao is None:
            self.var_calibracao.set("Escolha qual elemento foi medido.")
            return
        try:
            valor = converter_numero(self.var_valor_ref.get(), "Medida de referência", 2000)
            largura, altura = self.app.foto.size
            self.calibracao = calibrar(self.resultado_ia.analise, largura, altura,
                                       ReferenciaCalibracao(opcao.tipo, opcao.indice, valor))
        except ValueError as erro:
            self.var_calibracao.set(f"Calibração não aplicada: {erro}")
            return
        self.var_calibracao.set(
            f"Calibrado: {self.calibracao.descricao} = {formatar_numero(valor, 1)} cm "
            f"({formatar_numero(self.calibracao.comprimento_px, 0)} px → "
            f"{formatar_numero(self.calibracao.cm_por_px, 3)} cm/px). "
            f"Confiança: {self.calibracao.confianca}.")
        self.modo_edicao = False
        self._atualizar()

    def remover_calibracao(self):
        if self.resultado_ia is None:
            return
        self.calibracao = None
        self.var_calibracao.set("Sem calibração: medidas em pixels.")
        self._atualizar()

    # ================================================================ exibição
    def _atualizar(self):
        analise = self.resultado_ia.analise
        largura, altura = self.app.foto.size
        self.estimativas = estimar(analise, largura, altura, self.calibracao)
        self.imagem_marcada, _ = desenhar_marcacoes(self.app.foto, analise, self.calibracao)
        self.visualizador_marcado.definir_imagem(self.imagem_marcada)

        self.tabela.delete(*self.tabela.get_children())
        for indice, e in enumerate(self.estimativas.estimativas):
            if e.valor is None:
                valor = "Não foi possível estimar"
            elif isinstance(e.valor, float):
                valor = formatar_numero(e.valor, 1)
            else:
                valor = str(e.valor)
            self.tabela.insert("", "end", iid=str(indice),
                               values=(e.grandeza, valor, e.unidade, e.confianca, e.origem))

        self._estimados["altura"] = self.estimativas.altura_total_cm
        self._estimados["largura"] = self.estimativas.largura_cm
        for campo in ("altura", "largura"):
            self._origem_estimada[campo] = ORIGEM_CALIBRADO
        self._preencher_medidas()
        self._montar_editor_degraus()
        self._aplicar_modo()

        linhas = []
        for m in mensagens_situacao(analise, self.estimativas):
            linhas += [(m.nivel, f"{m.titulo}: "), ("normal", f"{m.texto}\n")]
        for aviso in self.estimativas.avisos + analise.avisos_validacao:
            linhas += [("aviso", "Atenção: "), ("normal", f"{aviso}\n")]
        for texto in analise.observacoes:
            linhas.append(("discreto", f"• {texto}\n"))
        for texto in analise.recomendacoes:
            linhas.append(("discreto", f"Recomendação: {texto}\n"))
        r = self.resultado_ia
        linhas.append(("discreto", f"Modelos: {r.modelos} · motor: {r.motor} · imagem analisada "
                                   f"{r.largura_processada}x{r.altura_processada} px\n"))
        self._escrever_mensagens(linhas)

    def _escrever_mensagens(self, linhas):
        t = self.texto_mensagens
        t.configure(state="normal")
        t.delete("1.0", "end")
        for tag, texto in linhas:
            t.insert("end", texto, tag)
        t.configure(state="disabled")

    def _mostrar_observacao(self, _evento=None):
        selecao = self.tabela.selection()
        if selecao and self.estimativas is not None:
            self.var_observacao.set(self.estimativas.estimativas[int(selecao[0])].observacao or "")

    # ================================================================ medidas e origens
    def _preencher_medidas(self):
        self._preenchendo = True
        for campo, _ in self.CAMPOS:
            valor = self._estimados.get(campo)
            if campo == "comprimento" and valor is None:
                continue   # digitado pelo usuário: não é apagado ao recalibrar
            self.vars_medidas[campo].set("" if valor is None else formatar_numero(valor, 1))
        self._preenchendo = False
        for campo, _ in self.CAMPOS:
            self._atualizar_origem(campo)

    def _medida_editada(self, campo):
        if not getattr(self, "_preenchendo", False):
            self._atualizar_origem(campo)

    def _atualizar_origem(self, campo):
        texto = self.vars_medidas[campo].get().strip()
        estimado = self._estimados.get(campo)
        if estimado is not None and texto == formatar_numero(estimado, 1):
            origem = self._origem_estimada.get(campo, ORIGEM_CALIBRADO)
        elif campo == "comprimento" and not texto:
            origem = "meça no local e informe, ou marque-o na foto com uma referência no chão"
        elif texto:
            origem = ORIGEM_USUARIO
        else:
            origem = ORIGEM_INDETERMINADO
        self._origens[campo] = origem
        self.vars_origem[campo].set(f"Origem: {origem}")
        cor = COR_ORIGEM.get(origem, "#8a5300")
        self.rotulos_origem[campo].configure(foreground=cor)

    def origens_atuais(self):
        return dict(self._origens)

    def _montar_editor_degraus(self):
        for filho in self.quadro_degraus.winfo_children():
            filho.destroy()
        self._vars_degraus = []
        if not self.modo_edicao or self.resultado_ia is None or not self.resultado_ia.analise.degraus:
            return
        ttk.Label(self.quadro_degraus, text="Altura individual dos degraus (opcional)",
                  style="Cartao.TLabel", font=(FONTE, 9, "bold")).grid(row=0, column=0, columnspan=4, sticky="w")
        largura, altura = self.app.foto.size
        for i, degrau in enumerate(self.resultado_ia.analise.degraus, start=1):
            valor = ""
            if self.calibracao is not None and degrau.caixa_espelho is not None:
                cm = altura_espelho_px(degrau, largura, altura) * self.calibracao.cm_por_px
                valor = formatar_numero(cm, 1)
            var = tk.StringVar(value=valor)
            self._vars_degraus.append(var)
            ttk.Label(self.quadro_degraus, text=f"Degrau {degrau.numero}", style="Cartao.TLabel").grid(
                row=i, column=0, sticky="w")
            ttk.Entry(self.quadro_degraus, textvariable=var, width=8).grid(row=i, column=1, padx=4)
            ttk.Label(self.quadro_degraus, text="cm", style="Cartao.TLabel").grid(row=i, column=2, sticky="w")
        ttk.Button(self.quadro_degraus, text="Somar degraus → altura total",
                   command=self.somar_degraus).grid(row=len(self.resultado_ia.analise.degraus) + 1,
                                                     column=0, columnspan=3, sticky="w", pady=(4, 0))

    def somar_degraus(self):
        try:
            valores = [converter_numero(v.get(), f"Degrau {i}", 200)
                       for i, v in enumerate(self._vars_degraus, start=1)]
        except ValueError as erro:
            self.var_erros.set(str(erro))
            return None
        total = sum(valores)
        self.var_erros.set("")
        self.vars_medidas["altura"].set(formatar_numero(total, 1))
        return total

    # ================================================================ opções A / B
    def _aplicar_modo(self):
        for filho in self.quadro_opcoes.winfo_children():
            filho.pack_forget()
        estado = "normal" if self.modo_edicao else "readonly"
        for campo in ("altura", "largura"):
            self.entradas[campo].configure(state=estado)
        self.entradas["comprimento"].configure(state="normal")
        if self.modo_edicao:
            self.botao_calcular.pack(side="left")
            self.botao_voltar.pack(side="left", padx=6)
        else:
            self.botao_aceitar.pack(side="left")
            self.botao_alterar.pack(side="left", padx=6)

    def aceitar(self):
        """Opção A: usa as medidas estimadas (altura e largura) e o comprimento informado."""
        self.var_erros.set("")
        faltando = [rotulo for campo, rotulo in self.CAMPOS[:2] if self._estimados.get(campo) is None]
        if faltando:
            self.var_erros.set("Ainda não há estimativa de: " + ", ".join(faltando).lower() +
                               ". Marque-as na aba “Marcar medidas na foto” (com uma medida de "
                               "referência), aplique uma calibração ou use a opção B.")
            return None
        if not self.vars_medidas["comprimento"].get().strip():
            self.var_erros.set("Informe o comprimento horizontal disponível, medido no local "
                               "(ou marque-o na foto usando uma referência no chão).")
            self.entradas["comprimento"].focus_set()
            return None
        self._preencher_medidas()   # garante os valores estimados, sem edições
        return self.calcular_rampa()

    def usar_medidas_marcadas(self, medidas):
        """Recebe as medidas da aba de marcação e as coloca no formulário, com a origem."""
        recebidas = []
        for campo, medida in medidas.como_dicionario().items():
            if medida is not None and medida.valor_cm is not None:
                self._estimados[campo] = medida.valor_cm
                self._origem_estimada[campo] = medida.origem
                recebidas.append(campo)
        self.modo_edicao = False
        self.var_erros.set("")
        self._preencher_medidas()
        self._montar_editor_degraus()
        self._aplicar_modo()
        nomes = {"altura": "altura", "largura": "largura", "comprimento": "comprimento"}
        self.var_status.set("Medidas da marcação na foto recebidas: "
                            + ", ".join(nomes[c] for c in recebidas) + ". Confira e escolha A ou B.")
        return recebidas

    def alterar(self):
        """Opção B: libera a edição de todas as medidas (inclusive degraus individuais)."""
        self.modo_edicao = True
        self.var_erros.set("")
        self._montar_editor_degraus()
        self._aplicar_modo()
        self.entradas["altura"].focus_set()

    def voltar_estimativas(self):
        self.modo_edicao = False
        self.var_erros.set("")
        self._preencher_medidas()
        self._montar_editor_degraus()
        self._aplicar_modo()

    def calcular_rampa(self):
        """Usa as medidas confirmadas no mesmo fluxo de validação e cálculo da tela de análise."""
        self.var_erros.set("")
        tela = self.app.tela_analise
        tela.preencher(self.var_descricao.get(), self.vars_medidas["altura"].get(),
                       self.vars_medidas["comprimento"].get(), self.vars_medidas["largura"].get(),
                       tela.var_reforma.get())
        self.app.origens_medidas = self.origens_atuais()
        resultado = tela.simular()
        if resultado is None:
            self.app.origens_medidas = None
            self.var_erros.set(tela.var_erros.get())
        return resultado

    # ================================================================ outros
    def ampliar(self):
        if self.imagem_marcada is None:
            return None
        janela = tk.Toplevel(self)
        janela.title("Degraus identificados pela IA local")
        janela.geometry(f"{int(self.winfo_screenwidth() * 0.85)}x{int(self.winfo_screenheight() * 0.85)}+20+20")
        visualizador = VisualizadorImagem(janela)
        visualizador.pack(fill="both", expand=True)
        visualizador.definir_imagem(self.imagem_marcada)
        janela.bind("<Escape>", lambda _e: janela.destroy())
        return janela

    def salvar(self):
        if self.resultado_ia is None or self.imagem_marcada is None:
            messagebox.showinfo("Salvar", "Faça uma análise antes de salvar.", parent=self)
            return
        try:
            caminhos = salvar_analise_ia(self.app.pasta_resultados, self.imagem_marcada,
                                         self.resultado_ia, self.estimativas, self.calibracao)
        except OSError as erro:
            messagebox.showerror("Salvar", f"Não foi possível salvar:\n{erro}", parent=self)
            return
        messagebox.showinfo("Salvar", "Arquivos gerados:\n\n" + "\n".join(caminhos.values()), parent=self)


def motor_pronto(motor):
    """Verdadeiro se o motor tiver o modelo obrigatório (ou for um motor de teste)."""
    verificar = getattr(motor, "pronto", None)
    return verificar() if callable(verificar) else True

