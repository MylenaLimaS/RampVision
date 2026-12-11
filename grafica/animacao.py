"""
grafica/animacao.py
Animação ilustrativa de uma cadeira de rodas percorrendo a rampa.

A cada quadro (frame):
    1. calcula a posição ao longo do trajeto pela distância percorrida;
    2. calcula o ângulo do trecho atual (atan2);
    3. aplica T(posição) · R(ângulo) à figura da cadeira (translação + rotação);
    4. aplica a matriz mundo->tela do Canvas e redesenha só os itens da animação.

O agendamento usa `after` do Tkinter, que não trava a interface.
A animação é apenas ilustrativa: não simula esforço, velocidade real ou física.
"""

import math

from grafica.desenho_rampa import primitivas_cadeira
from grafica.renderizacao import projetar_primitivas, renderizar_canvas

TAG_ANIMACAO = "animacao"


def comprimentos_acumulados(caminho):
    """Distância acumulada desde o primeiro ponto até cada vértice do trajeto."""
    acumulados = [0.0]
    for a, b in zip(caminho[:-1], caminho[1:]):
        acumulados.append(acumulados[-1] + math.hypot(b[0] - a[0], b[1] - a[1]))
    return acumulados


def posicao_no_caminho(caminho, acumulados, distancia):
    """Devolve ((x, y), ângulo_rad) do ponto a `distancia` do início do trajeto."""
    if distancia <= 0:
        a, b = caminho[0], caminho[1]
        return a, math.atan2(b[1] - a[1], b[0] - a[0])
    for i in range(1, len(caminho)):
        if distancia <= acumulados[i] or i == len(caminho) - 1:
            a, b = caminho[i - 1], caminho[i]
            trecho = acumulados[i] - acumulados[i - 1]
            t = 1.0 if trecho == 0 else min(1.0, (distancia - acumulados[i - 1]) / trecho)
            ponto = (a[0] + t * (b[0] - a[0]), a[1] + t * (b[1] - a[1]))
            return ponto, math.atan2(b[1] - a[1], b[0] - a[0])
    return caminho[-1], 0.0


class AnimacaoCadeira:
    QUADROS_POR_SEGUNDO = 30
    DURACAO_SEGUNDOS = 7.0

    def __init__(self, canvas_cena, caminho, ao_terminar=None):
        if len(caminho) < 2:
            raise ValueError("O trajeto da animação precisa de pelo menos dois pontos.")
        self.canvas = canvas_cena
        self.caminho = list(caminho)
        self.acumulados = comprimentos_acumulados(self.caminho)
        self.ao_terminar = ao_terminar
        self._id_agendamento = None
        self._distancia = 0.0
        total = self.acumulados[-1]
        self._passo = total / (self.DURACAO_SEGUNDOS * self.QUADROS_POR_SEGUNDO)

    @property
    def em_execucao(self):
        return self._id_agendamento is not None

    def iniciar(self):
        self.parar()
        self._distancia = 0.0
        self._quadro()

    def parar(self):
        if self._id_agendamento is not None:
            try:
                self.canvas.after_cancel(self._id_agendamento)
            except Exception:
                pass
            self._id_agendamento = None
        try:
            self.canvas.delete(TAG_ANIMACAO)
        except Exception:
            pass

    def _quadro(self):
        self._id_agendamento = None
        if not self.canvas.winfo_exists():
            return
        ponto, angulo = posicao_no_caminho(self.caminho, self.acumulados, self._distancia)
        self.desenhar(ponto, angulo)
        if self._distancia >= self.acumulados[-1]:
            if self.ao_terminar:
                self.ao_terminar()
            return
        self._distancia = min(self._distancia + self._passo, self.acumulados[-1])
        self._id_agendamento = self.canvas.after(int(1000 / self.QUADROS_POR_SEGUNDO),
                                                 self._quadro)

    def desenhar(self, ponto, angulo):
        self.canvas.delete(TAG_ANIMACAO)
        if self.canvas.matriz is None:
            return
        primitivas = primitivas_cadeira(ponto, angulo)
        tela = projetar_primitivas(primitivas, self.canvas.matriz, self.canvas.escala_px_cm)
        renderizar_canvas(self.canvas, tela, tag=TAG_ANIMACAO)
