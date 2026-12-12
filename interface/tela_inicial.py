"""
interface/tela_inicial.py
Tela de abertura: identidade visual, descrição e acesso às funções principais.
"""

import tkinter as tk
from tkinter import ttk

from interface.estilos import CORES, FONTE


class TelaInicial(ttk.Frame):
    def __init__(self, master, app):
        super().__init__(master, padding=30)
        self.app = app

        cartao = ttk.Frame(self, style="Cartao.TFrame", padding=(48, 36))
        cartao.place(relx=0.5, rely=0.47, anchor="center")

        logo = tk.Canvas(cartao, width=260, height=120, background=CORES["cartao"],
                         highlightthickness=0)
        logo.pack(pady=(0, 10))
        self._desenhar_logo(logo)

        ttk.Label(cartao, text="RampVision", style="Titulo.TLabel").pack()
        ttk.Label(cartao, text="Sistema Gráfico de Simulação e Análise de Rampas de Acessibilidade",
                  style="Subtitulo.TLabel").pack(pady=(2, 18))

        descricao = (
            "Informe as medidas de um degrau ou desnível e visualize uma proposta de rampa em "
            "escala, com vista lateral e vista superior. O sistema calcula inclinação, "
            "comprimento necessário e comprimento inclinado, compara o espaço disponível com o "
            "necessário e apresenta uma análise preliminar com base em critérios da "
            "ABNT NBR 9050:2020. Uma fotografia do local pode ser carregada como referência visual."
        )
        ttk.Label(cartao, text=descricao, style="Cartao.TLabel", wraplength=600,
                  justify="center", font=(FONTE, 10)).pack(pady=(0, 24))

        botoes = ttk.Frame(cartao, style="CartaoInterno.TFrame")
        botoes.pack()
        ttk.Button(botoes, text="Iniciar nova análise", style="Primario.TButton",
                   command=self.app.nova_analise).grid(row=0, column=0, padx=8)
        ttk.Button(botoes, text="Carregar fotografia do local",
                   command=self.app.carregar_fotografia_e_iniciar).grid(row=0, column=1, padx=8)

        ttk.Label(
            self,
            text="Análise preliminar dos parâmetros implementados. "
                 "Não substitui projeto, laudo ou responsabilidade técnica de profissional habilitado.",
            style="Rodape.TLabel",
        ).place(relx=0.5, rely=0.97, anchor="s")

    @staticmethod
    def _desenhar_logo(c):
        """Logotipo feito apenas com primitivas do Canvas (polígonos, linhas e oval)."""
        c.create_polygon(20, 100, 240, 100, 240, 108, 20, 108, fill="#d9e2ec", outline="")
        c.create_rectangle(170, 50, 240, 100, fill="#bcccdc", outline="#829ab1")
        c.create_polygon(40, 100, 170, 50, 170, 100, fill="#7cb3e0", outline="#1f5f99", width=2)
        c.create_arc(-10, 70, 90, 130, start=0, extent=21, style=tk.ARC, outline="#c2410c", width=2)
        # cadeira de rodas estilizada, parada no piso inferior
        c.create_oval(6, 70, 36, 100, outline=CORES["texto"], width=3)
        c.create_line(14, 68, 32, 68, 40, 92, fill=CORES["texto"], width=3)
        c.create_oval(17, 44, 29, 56, fill=CORES["destaque"], outline="")
