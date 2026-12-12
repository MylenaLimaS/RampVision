"""
ia/profundidade.py
Profundidade monocular RELATIVA com Depth Anything V2 Small.

A rede estima, para cada pixel, um valor proporcional ao inverso da
distância (maior = mais perto). A escala é arbitrária: NÃO é uma medida em
metros. Aqui ela é usada só para geometria qualitativa:
- num ESPELHO (face vertical voltada para a câmera), a profundidade quase não
  muda de cima para baixo;
- num PISO (superfície horizontal), a profundidade muda bastante ao subir na
  imagem, porque a superfície se afasta da câmera.

Entrada da rede: 1x3x518x518 (múltiplo de 14, exigido pelo DINOv2).
"""

import cv2
import numpy as np

TAMANHO_ENTRADA = 518
MEDIA = np.array([0.485, 0.456, 0.406], dtype=np.float32)
DESVIO = np.array([0.229, 0.224, 0.225], dtype=np.float32)


def preprocessar(rgb, tamanho=TAMANHO_ENTRADA):
    redimensionada = cv2.resize(rgb, (tamanho, tamanho), interpolation=cv2.INTER_CUBIC)
    normalizada = (redimensionada.astype(np.float32) / 255.0 - MEDIA) / DESVIO
    return np.ascontiguousarray(normalizada.transpose(2, 0, 1)[np.newaxis])


def posprocessar(saida, altura, largura):
    """Saída 1xHxW ou 1x1xHxW -> mapa HxW float32 normalizado em [0, 1]."""
    mapa = np.asarray(saida, dtype=np.float32).squeeze()
    if mapa.ndim != 2:
        raise ValueError(f"Saída inesperada do modelo de profundidade: {np.shape(saida)}")
    mapa = cv2.resize(mapa, (largura, altura), interpolation=cv2.INTER_LINEAR)
    minimo, maximo = float(mapa.min()), float(mapa.max())
    if maximo - minimo < 1e-9:
        return np.zeros_like(mapa)
    return (mapa - minimo) / (maximo - minimo)


class EstimadorProfundidade:
    def __init__(self, sessao):
        self.sessao = sessao

    def estimar(self, rgb):
        altura, largura = rgb.shape[:2]
        return posprocessar(self.sessao.executar(preprocessar(rgb)), altura, largura)
