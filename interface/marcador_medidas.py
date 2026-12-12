"""
interface/marcador_medidas.py
Ferramenta interativa para marcar medidas sobre a fotografia.

Uso: escolha o tipo da linha, clique e arraste sobre a foto (Shift = reta
vertical ou horizontal). Selecione uma linha na lista e informe a medida real
dela: as demais são estimadas por proporção (ia/medicao_manual.py).

Conceitos de Computação Gráfica: a foto é exibida reduzida; os cliques são
convertidos de coordenadas da TELA para coordenadas da IMAGEM ORIGINAL pela
transformação inversa (subtrai o deslocamento e divide pela escala).
"""

import tkinter as tk
from tkinter import ttk

from PIL import ImageTk

from calculos.formatacao import formatar_numero
from calculos.validacao import converter_numero
from grafica.imagem import redimensionar_para_caber
from ia.medicao_manual import (
    CORES_TIPOS,
    TIPOS,
    Segmento,
    estimar_segmentos,
    medidas_para_rampa,
)
from interface.estilos import FONTE

INSTRUCOES = ("1) Escolha o tipo  2) Clique e arraste sobre a foto (Shift = reta vertical/horizontal)"
              "  3) Selecione uma linha na lista e informe sua medida real. Dica: para a altura, "
              "marque a face vertical de CADA degrau (a soma é usada); para largura e comprimento, "
              "dê uma referência na mesma direção (ex.: a largura de um degrau ou uma lajota do chão).")


class MarcadorMedidas(ttk.Frame):
    def __init__(self, master, ao_usar_medidas=None):
        super().__init__(master)
        self.ao_usar_medidas = ao_usar_medidas
        self.imagem = None
        self._foto_tk = None
        self._escala = 1.0
        self._deslocamento = (0.0, 0.0)
        self.segmentos = []
        self.resultados = []
        self._proximo_id = 1
        self._inicio = None
        self._selecionado = None
        self.var_tipo = tk.StringVar(value="degrau")
        self.var_valor = tk.StringVar()
        self.var_mensagem = tk.StringVar(value=INSTRUCOES)

        barra = ttk.Frame(self)
        barra.pack(fill="x")
        ttk.Label(barra, text="Tipo da linha:", font=(FONTE, 9, "bold")).pack(side="left")
        for chave, nome in TIPOS.items():
            tk.Radiobutton(barra, text=nome, value=chave, variable=self.var_tipo, indicatoron=False,
                           selectcolor=CORES_TIPOS[chave], padx=6, pady=2,
                           font=(FONTE, 9)).pack(side="left", padx=1)

        self.canvas = tk.Canvas(self, background="#1f2933", highlightthickness=0, cursor="crosshair",
                                width=480, height=300)
        self.canvas.pack(fill="both", expand=True, pady=(4, 4))
        self.canvas.bind("<Configure>", lambda _e: self.redesenhar())
        self.canvas.bind("<ButtonPress-1>", self._pressionar)
        self.canvas.bind("<B1-Motion>", self._arrastar)
        self.canvas.bind("<ButtonRelease-1>", self._soltar)

        ttk.Label(self, textvariable=self.var_mensagem, style="Status.TLabel", wraplength=760,
                  justify="left").pack(fill="x")

        inferior = ttk.Frame(self)
        inferior.pack(fill="x", pady=(4, 0))
        colunas = ("linha", "px", "real", "estimada", "confianca")
        self.tabela = ttk.Treeview(inferior, columns=colunas, show="headings", height=4,
                                   selectmode="browse")
        for coluna, titulo, largura in (("linha", "Linha", 170), ("px", "Pixels", 60),
                                        ("real", "Medida real", 90), ("estimada", "Estimada", 90),
                                        ("confianca", "Confiança", 70)):
            self.tabela.heading(coluna, text=titulo)
            self.tabela.column(coluna, width=largura, anchor="w")
        self.tabela.pack(side="left", fill="x", expand=True)
        self.tabela.bind("<<TreeviewSelect>>", self._linha_selecionada)

        controles = ttk.Frame(inferior)
        controles.pack(side="left", fill="y", padx=(8, 0))
        linha_valor = ttk.Frame(controles)
        linha_valor.pack(anchor="w")
        ttk.Label(linha_valor, text="Medida real da linha selecionada:").pack(side="left")
        self.entrada_valor = ttk.Entry(linha_valor, textvariable=self.var_valor, width=8)
        self.entrada_valor.pack(side="left", padx=4)
        self.entrada_valor.bind("<Return>", lambda _e: self.definir_referencia())
        ttk.Label(linha_valor, text="cm").pack(side="left")
        botoes = ttk.Frame(controles)
        botoes.pack(anchor="w", pady=(4, 0))
        ttk.Button(botoes, text="Definir como referência", command=self.definir_referencia).pack(side="left")
        ttk.Button(botoes, text="Remover linha", command=self.remover_selecionado).pack(side="left", padx=4)
        botoes2 = ttk.Frame(controles)
        botoes2.pack(anchor="w", pady=(4, 0))
        ttk.Button(botoes2, text="Desfazer", command=self.desfazer).pack(side="left")
        ttk.Button(botoes2, text="Limpar tudo", command=self.limpar).pack(side="left", padx=4)
        ttk.Button(controles, text="Usar estas medidas no cálculo", style="Primario.TButton",
                   command=self.usar_medidas).pack(anchor="w", pady=(6, 0))

    # ------------------------------------------------------------ imagem
    def definir_imagem(self, imagem):
        self.imagem = imagem
        self.limpar()

    def tela_para_imagem(self, x, y):
        """Transformação inversa: pixel do canvas -> pixel da foto original (limitado à foto)."""
        ox, oy = self._deslocamento
        xi = (x - ox) / self._escala
        yi = (y - oy) / self._escala
        largura, altura = self.imagem.size
        return (min(max(xi, 0.0), largura - 1.0), min(max(yi, 0.0), altura - 1.0))

    def imagem_para_tela(self, ponto):
        ox, oy = self._deslocamento
        return (ox + ponto[0] * self._escala, oy + ponto[1] * self._escala)

    def redesenhar(self):
        c = self.canvas
        c.delete("all")
        largura, altura = c.winfo_width(), c.winfo_height()
        if self.imagem is None or largura < 20 or altura < 20:
            c.create_text(largura / 2, altura / 2, fill="#9fb3c8", font=(FONTE, 10),
                          text="Carregue uma fotografia para marcar as medidas.")
            return
        ajustada = redimensionar_para_caber(self.imagem, largura - 8, altura - 8)
        self._escala = ajustada.width / self.imagem.width
        self._deslocamento = ((largura - ajustada.width) / 2.0, (altura - ajustada.height) / 2.0)
        self._foto_tk = ImageTk.PhotoImage(ajustada)
        c.create_image(*self._deslocamento, image=self._foto_tk, anchor="nw")
        resultados = {r.segmento.ident: r for r in self.resultados}
        for seg in self.segmentos:
            self._desenhar_segmento(seg, resultados.get(seg.ident))

    def _desenhar_segmento(self, seg, resultado):
        cor = CORES_TIPOS.get(seg.tipo, "#ffffff")
        (x1, y1), (x2, y2) = self.imagem_para_tela(seg.p1), self.imagem_para_tela(seg.p2)
        largura = 4 if seg.ident == self._selecionado else 2
        self.canvas.create_line(x1, y1, x2, y2, fill="#000000", width=largura + 2)
        self.canvas.create_line(x1, y1, x2, y2, fill=cor, width=largura, arrow=tk.BOTH,
                                arrowshape=(8, 10, 3))
        if seg.eh_referencia:
            texto = f"{seg.nome}: REF {formatar_numero(seg.valor_real_cm, 1)} cm"
        elif resultado is not None and resultado.valor_cm is not None:
            texto = f"{seg.nome}: ≈ {formatar_numero(resultado.valor_cm, 1)} cm"
        else:
            texto = f"{seg.nome}: {formatar_numero(seg.comprimento_px, 0)} px"
        mx, my = (x1 + x2) / 2 + 6, (y1 + y2) / 2 - 6
        item = self.canvas.create_text(mx, my, text=texto, fill="#ffffff", anchor="sw",
                                       font=(FONTE, 9, "bold"))
        caixa = self.canvas.bbox(item)
        if caixa:
            fundo = self.canvas.create_rectangle(caixa[0] - 2, caixa[1] - 1, caixa[2] + 2,
                                                 caixa[3] + 1, fill=cor, outline="")
            self.canvas.tag_lower(fundo, item)

    # ------------------------------------------------------------ desenho com o mouse
    def _ponto_evento(self, evento, restringir):
        ponto = self.tela_para_imagem(evento.x, evento.y)
        if restringir and self._inicio is not None:
            dx, dy = ponto[0] - self._inicio[0], ponto[1] - self._inicio[1]
            ponto = (ponto[0], self._inicio[1]) if abs(dx) >= abs(dy) else (self._inicio[0], ponto[1])
        return ponto

    def _pressionar(self, evento):
        if self.imagem is None:
            return
        self._inicio = self.tela_para_imagem(evento.x, evento.y)

    def _arrastar(self, evento):
        if self._inicio is None:
            return
        fim = self._ponto_evento(evento, bool(evento.state & 0x0001))
        self.canvas.delete("provisoria")
        (x1, y1), (x2, y2) = self.imagem_para_tela(self._inicio), self.imagem_para_tela(fim)
        self.canvas.create_line(x1, y1, x2, y2, fill=CORES_TIPOS[self.var_tipo.get()], width=2,
                                dash=(6, 3), tags="provisoria")

    def _soltar(self, evento):
        if self._inicio is None:
            return
        fim = self._ponto_evento(evento, bool(evento.state & 0x0001))
        inicio, self._inicio = self._inicio, None
        self.canvas.delete("provisoria")
        if abs(fim[0] - inicio[0]) * self._escala + abs(fim[1] - inicio[1]) * self._escala < 8:
            return    # clique sem arrastar
        self.adicionar_segmento(self.var_tipo.get(), inicio, fim)

    # ------------------------------------------------------------ operações
    def adicionar_segmento(self, tipo, p1, p2, valor_real_cm=None):
        seg = Segmento(self._proximo_id, tipo, tuple(p1), tuple(p2), valor_real_cm)
        self._proximo_id += 1
        self.segmentos.append(seg)
        self._selecionado = seg.ident
        self._recalcular()
        if not any(s.eh_referencia for s in self.segmentos):
            self.var_mensagem.set(f"{seg.nome} marcada. Agora informe a medida real de uma das "
                                  f"linhas (a que você mediu com trena) e clique em “Definir como "
                                  f"referência”.")
            self.entrada_valor.focus_set()
        return seg

    def _segmento_selecionado(self):
        return next((s for s in self.segmentos if s.ident == self._selecionado), None)

    def definir_referencia(self):
        seg = self._segmento_selecionado()
        if seg is None:
            self.var_mensagem.set("Selecione na lista a linha cuja medida real você conhece.")
            return False
        try:
            seg.valor_real_cm = converter_numero(self.var_valor.get(), "Medida real", 5000)
        except ValueError as erro:
            self.var_mensagem.set(str(erro))
            return False
        self.var_mensagem.set(f"{seg.nome} definida como referência. As outras linhas foram "
                              f"estimadas por proporção; confira a coluna Confiança.")
        self._recalcular()
        return True

    def remover_selecionado(self):
        seg = self._segmento_selecionado()
        if seg is not None:
            self.segmentos.remove(seg)
            self._selecionado = None
            self._recalcular()

    def desfazer(self):
        if self.segmentos:
            self.segmentos.pop()
            self._selecionado = None
            self._recalcular()

    def limpar(self):
        self.segmentos = []
        self.resultados = []
        self._selecionado = None
        self._proximo_id = 1
        self.var_valor.set("")
        self.var_mensagem.set(INSTRUCOES)
        self._recalcular()

    def _recalcular(self):
        if self.imagem is not None:
            self.resultados = estimar_segmentos(self.segmentos, *self.imagem.size)
        else:
            self.resultados = []
        self.tabela.delete(*self.tabela.get_children())
        for r in self.resultados:
            s = r.segmento
            self.tabela.insert("", "end", iid=str(s.ident), values=(
                s.nome, formatar_numero(s.comprimento_px, 0),
                f"{formatar_numero(s.valor_real_cm, 1)} cm" if s.eh_referencia else "—",
                "—" if r.valor_cm is None else f"{formatar_numero(r.valor_cm, 1)} cm",
                r.confianca))
        if self._selecionado is not None and self.tabela.exists(str(self._selecionado)):
            self.tabela.selection_set(str(self._selecionado))
        self.redesenhar()

    def _linha_selecionada(self, _evento=None):
        selecao = self.tabela.selection()
        if not selecao:
            return
        self._selecionado = int(selecao[0])
        seg = self._segmento_selecionado()
        resultado = next((r for r in self.resultados if r.segmento.ident == self._selecionado), None)
        if seg is not None and seg.eh_referencia:
            self.var_valor.set(formatar_numero(seg.valor_real_cm, 1))
        elif resultado is not None and resultado.observacao:
            self.var_mensagem.set(f"{seg.nome}: {resultado.observacao}")
        self.redesenhar()

    def usar_medidas(self):
        medidas = medidas_para_rampa(self.resultados)
        if all(m is None for m in medidas.como_dicionario().values()):
            self.var_mensagem.set("Nenhuma medida estimada ainda: marque as linhas e informe a "
                                  "medida real de pelo menos uma delas.")
            return None
        if self.ao_usar_medidas:
            self.ao_usar_medidas(medidas)
        self.var_mensagem.set("Medidas enviadas para “Medidas para o cálculo da rampa”. "
                              + " ".join(medidas.avisos))
        return medidas
