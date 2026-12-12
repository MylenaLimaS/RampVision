"""Dados sintéticos para testar a análise local SEM os pesos reais dos modelos.

- `escada_sintetica` desenha uma escada (espelhos escuros, pisos claros) e
  devolve também a máscara exata da escada e um mapa de profundidade coerente
  (constante nos espelhos, variando nos pisos).
- `SegmentadorFalso` e `EstimadorFalso` substituem as redes neurais: devolvem
  a máscara e a profundidade conhecidas. Assim os testes verificam o restante
  do pipeline (OpenCV, calibração, desenho, interface) de forma reproduzível.

Estes NÃO são resultados das redes reais. O teste com os modelos reais fica em
test_ia.TestModelosReais e só roda quando os modelos estão instalados.
"""

import cv2
import numpy as np
from PIL import Image

from ia.analise_imagem import MotorAnaliseLocal
from ia.segmentacao import ROTULOS_PADRAO, MapaSemantico

ALTURA, LARGURA = 768, 1024
ID_ESCADA, ID_CALCADA, ID_PAREDE, ID_PORTA = 53, 11, 0, 14


def escada_sintetica(n=4, espelho=80, piso=45, inclinacao=0.0, perspectiva=0, brilho=1.0,
                     ruido=8.0, plana=False, semente=0):
    """Devolve (rgb uint8, mascara bool, profundidade float32)."""
    rgb = np.full((ALTURA, LARGURA, 3), (120, 130, 120), np.uint8)
    profundidade = np.zeros((ALTURA, LARGURA), np.float32)
    mascara = np.zeros((ALTURA, LARGURA), bool)
    linhas = np.repeat(np.arange(ALTURA, dtype=np.float32)[:, None], LARGURA, axis=1)

    def poligono(x0, x1, ya, yb):
        def y(v, x):
            return v + inclinacao * (x - LARGURA / 2)
        return np.array([(x0, y(ya, x0)), (x1, y(ya, x1)), (x1, y(yb, x1)), (x0, y(yb, x0))], np.int32)

    y, d = 700, 1.0
    for k in range(n):
        x0, x1 = 200 + k * perspectiva, 824 - k * perspectiva
        face = np.zeros((ALTURA, LARGURA), np.uint8)
        cv2.fillPoly(face, [poligono(x0, x1, y - espelho, y)], 1)
        topo = np.zeros((ALTURA, LARGURA), np.uint8)
        cv2.fillPoly(topo, [poligono(x0, x1, y - espelho - piso, y - espelho)], 1)
        rgb[face > 0] = (150, 150, 150) if plana else (95, 95, 100)
        rgb[topo > 0] = (150, 150, 150) if plana else (185, 180, 170)
        profundidade[face > 0] = d
        profundidade[topo > 0] = (d - 0.25 * ((y - espelho) - linhas) / piso)[topo > 0]
        mascara |= (face > 0) | (topo > 0)
        d -= 0.25
        y -= espelho + piso
    if plana:
        rgb[mascara] = (150, 150, 150)
    gerador = np.random.default_rng(semente)
    rgb = np.clip(rgb.astype(np.float32) * brilho + gerador.normal(0, ruido, rgb.shape), 0, 255)
    return rgb.astype(np.uint8), mascara, profundidade


def mapa_semantico(mascara, porta=False):
    """Mapa de classes coerente com a máscara: escada, calçada abaixo e parede acima."""
    classes = np.full(mascara.shape, ID_PAREDE, np.uint8)
    classes[int(ALTURA * 0.8):, :] = ID_CALCADA
    classes[mascara] = ID_ESCADA
    if porta:
        classes[60:300, 860:980] = ID_PORTA
    confianca = np.where(mascara, 0.8, 0.6).astype(np.float32)
    return MapaSemantico(classes, dict(ROTULOS_PADRAO), confianca)


class SegmentadorFalso:
    def __init__(self, mascara, porta=False):
        self.mascara = mascara
        self.porta = porta
        self.chamadas = 0

    def segmentar(self, rgb):
        self.chamadas += 1
        mascara = cv2.resize(self.mascara.astype(np.uint8), (rgb.shape[1], rgb.shape[0]),
                             interpolation=cv2.INTER_NEAREST) > 0
        return mapa_semantico(mascara, self.porta)


class EstimadorFalso:
    def __init__(self, profundidade):
        self.profundidade = profundidade

    def estimar(self, rgb):
        return cv2.resize(self.profundidade, (rgb.shape[1], rgb.shape[0]))


def motor_falso(com_profundidade=True, porta=False, **parametros):
    """(motor, imagem PIL) prontos para o teste."""
    rgb, mascara, profundidade = escada_sintetica(**parametros)
    motor = MotorAnaliseLocal(pasta_modelos="/inexistente",
                              segmentador=SegmentadorFalso(mascara, porta),
                              estimador=EstimadorFalso(profundidade) if com_profundidade else None)
    if not com_profundidade:
        motor._estimador_verificado = True
    return motor, Image.fromarray(rgb)


def motor_sem_escada():
    rgb = np.clip(np.random.default_rng(3).normal(128, 30, (ALTURA, LARGURA, 3)), 0, 255).astype(np.uint8)
    motor = MotorAnaliseLocal(pasta_modelos="/inexistente",
                              segmentador=SegmentadorFalso(np.zeros((ALTURA, LARGURA), bool)),
                              estimador=None)
    motor._estimador_verificado = True
    return motor, Image.fromarray(rgb)
