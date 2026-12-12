"""
ia/segmentacao.py
Segmentação semântica com SegFormer-B0 (ADE20K): para cada pixel, a rede
indica uma de 150 classes. É a parte "semântica" da análise: responde se
há escada e onde estão corrimãos, portas, obstáculos e áreas livres.

Entrada da rede: tensor 1x3x512x512, RGB normalizado (média/desvio do ImageNet).
Saída: logits 1x150x128x128 (1/4 da resolução de entrada).
"""

import json
import os
from dataclasses import dataclass

import cv2
import numpy as np

TAMANHO_ENTRADA = 512
MEDIA = np.array([0.485, 0.456, 0.406], dtype=np.float32)
DESVIO = np.array([0.229, 0.224, 0.225], dtype=np.float32)

# Rótulos usados pelo RampVision (índices oficiais do ADE20K/SceneParse150).
# Se o config.json do modelo estiver disponível, ele tem prioridade.
ROTULOS_PADRAO = {
    0: "wall", 1: "building", 3: "floor", 6: "road", 9: "grass", 11: "sidewalk", 12: "person",
    13: "earth", 14: "door", 17: "plant", 20: "car", 25: "house", 32: "fence", 38: "railing",
    40: "base", 41: "box", 42: "column", 43: "signboard", 52: "path", 53: "stairs",
    58: "screen door", 59: "stairway", 66: "flower", 69: "bench", 80: "bus", 83: "truck",
    87: "streetlight", 93: "pole", 94: "land", 95: "bannister", 96: "escalator", 102: "van",
    116: "minibike", 121: "step", 125: "pot", 127: "bicycle", 136: "traffic light", 138: "ashcan",
}

GRUPOS = {
    "escada": {"stairs", "stairway", "step"},
    "corrimao": {"railing", "bannister"},
    "parede": {"wall", "building", "house", "fence"},
    "porta": {"door", "screen door"},
    "obstaculo": {"person", "car", "plant", "pot", "pole", "ashcan", "bicycle", "column",
                  "signboard", "bench", "streetlight", "traffic light", "truck", "van", "bus",
                  "minibike", "flower", "box", "base"},
    "area_livre": {"floor", "sidewalk", "road", "path", "earth", "grass", "land"},
}


def carregar_rotulos(caminho_config):
    """Lê id2label do config.json do modelo; usa a tabela padrão se não houver arquivo."""
    if caminho_config and os.path.isfile(caminho_config):
        try:
            with open(caminho_config, encoding="utf-8") as arquivo:
                id2label = json.load(arquivo).get("id2label", {})
            rotulos = {int(k): str(v).split(",")[0].strip().lower() for k, v in id2label.items()}
            if rotulos:
                return rotulos
        except (OSError, ValueError, json.JSONDecodeError):
            pass
    return dict(ROTULOS_PADRAO)


@dataclass
class MapaSemantico:
    classes: np.ndarray          # HxW (uint8) com o índice da classe em cada pixel
    rotulos: dict                # índice -> nome
    confianca: np.ndarray        # HxW (float32): probabilidade da classe vencedora

    def mascara_grupo(self, grupo):
        indices = [i for i, nome in self.rotulos.items() if nome in GRUPOS[grupo]]
        if not indices:
            return np.zeros(self.classes.shape, dtype=bool)
        return np.isin(self.classes, indices)

    def mascara_rotulo(self, nome):
        indices = [i for i, n in self.rotulos.items() if n == nome]
        return np.isin(self.classes, indices)


def preprocessar(rgb, tamanho=TAMANHO_ENTRADA):
    """RGB uint8 HxWx3 -> tensor float32 1x3xTxT normalizado."""
    redimensionada = cv2.resize(rgb, (tamanho, tamanho), interpolation=cv2.INTER_LINEAR)
    normalizada = (redimensionada.astype(np.float32) / 255.0 - MEDIA) / DESVIO
    return np.ascontiguousarray(normalizada.transpose(2, 0, 1)[np.newaxis])


def _softmax(logits, eixo):
    maximo = logits.max(axis=eixo, keepdims=True)
    exp = np.exp(logits - maximo)
    return exp / exp.sum(axis=eixo, keepdims=True)


def posprocessar(logits, altura, largura, rotulos):
    """Logits 1xCxhxw -> MapaSemantico do tamanho da imagem analisada."""
    logits = np.asarray(logits, dtype=np.float32)
    if logits.ndim != 4 or logits.shape[0] != 1:
        raise ValueError(f"Saída inesperada do modelo de segmentação: {logits.shape}")
    mapa = logits[0].transpose(1, 2, 0)                       # h x w x C
    h, w = mapa.shape[:2]
    # Amplia os logits 2x antes do argmax (bordas mais suaves sem gastar muita memória)
    canais = mapa.shape[2]
    blocos = [cv2.resize(np.ascontiguousarray(mapa[:, :, i:i + 64]), (w * 2, h * 2),
                         interpolation=cv2.INTER_LINEAR).reshape(h * 2, w * 2, -1)
              for i in range(0, canais, 64)]
    ampliado = np.concatenate(blocos, axis=2)
    probabilidades = _softmax(ampliado, eixo=2)
    classes = probabilidades.argmax(axis=2).astype(np.uint8)
    confianca = probabilidades.max(axis=2).astype(np.float32)
    classes = cv2.resize(classes, (largura, altura), interpolation=cv2.INTER_NEAREST)
    confianca = cv2.resize(confianca, (largura, altura), interpolation=cv2.INTER_LINEAR)
    return MapaSemantico(classes, rotulos, confianca)


class Segmentador:
    def __init__(self, sessao, rotulos):
        self.sessao = sessao
        self.rotulos = rotulos

    def segmentar(self, rgb):
        altura, largura = rgb.shape[:2]
        logits = self.sessao.executar(preprocessar(rgb))
        return posprocessar(logits, altura, largura, self.rotulos)
