"""
grafica/imagem.py
Carregamento, redimensionamento e exibição de fotografias com Pillow.

LIMITAÇÃO: uma foto comum não tem escala conhecida e sofre distorção de
perspectiva. A análise por IA (pacote ia/) apenas LOCALIZA os degraus; medidas
em centímetros só são estimadas após uma calibração com medida real informada
pelo usuário (ia/calibracao.py) e devem ser conferidas no local.
"""

import os
import tkinter as tk

from PIL import Image, ImageOps, ImageTk, UnidentifiedImageError

EXTENSOES_SUPORTADAS = (".png", ".jpg", ".jpeg", ".bmp", ".gif", ".webp", ".tif", ".tiff")
TIPOS_ARQUIVO = [
    ("Imagens", "*.png *.jpg *.jpeg *.bmp *.gif *.webp *.tif *.tiff"),
    ("Todos os arquivos", "*.*"),
]
AVISO_REFERENCIA = ("Referência visual – medidas reais dependem de calibração e "
                    "conferência no local.")


class ErroImagem(Exception):
    """Erro amigável ao carregar uma imagem."""


def carregar_imagem(caminho):
    """Abre a imagem, corrige a orientação EXIF e devolve uma cópia RGB em memória."""
    if not caminho:
        raise ErroImagem("Nenhum arquivo foi selecionado.")
    if not os.path.isfile(caminho):
        raise ErroImagem(f"Arquivo não encontrado:\n{caminho}")
    extensao = os.path.splitext(caminho)[1].lower()
    if extensao not in EXTENSOES_SUPORTADAS:
        raise ErroImagem(
            f"Formato '{extensao or 'sem extensão'}' não suportado. Use: "
            + ", ".join(EXTENSOES_SUPORTADAS)
        )
    try:
        with Image.open(caminho) as original:
            # Fotos de celular guardam a rotação nos metadados EXIF.
            corrigida = ImageOps.exif_transpose(original)
            imagem = corrigida.convert("RGB")
            imagem.load()
    except UnidentifiedImageError:
        raise ErroImagem("O arquivo não é uma imagem válida ou está corrompido.") from None
    except OSError as erro:
        raise ErroImagem(f"Não foi possível abrir a imagem: {erro}") from None
    return imagem


def calcular_tamanho_ajustado(largura, altura, largura_max, altura_max):
    """Tamanho que cabe na área mantendo a proporção (escala uniforme).

    escala = min(largura_max / largura, altura_max / altura)
    Devolve (nova_largura, nova_altura, escala).
    """
    if largura <= 0 or altura <= 0:
        raise ValueError("Dimensões da imagem inválidas.")
    if largura_max <= 0 or altura_max <= 0:
        raise ValueError("Área de exibição inválida.")
    escala = min(largura_max / largura, altura_max / altura)
    return (max(1, int(round(largura * escala))), max(1, int(round(altura * escala))), escala)


def redimensionar_para_caber(imagem, largura_max, altura_max):
    nova_l, nova_a, _ = calcular_tamanho_ajustado(imagem.width, imagem.height,
                                                  largura_max, altura_max)
    return imagem.resize((nova_l, nova_a), Image.LANCZOS)


class VisualizadorImagem(tk.Canvas):
    """Canvas que exibe uma imagem do Pillow ajustada ao espaço disponível."""

    def __init__(self, master, texto_vazio="Nenhuma fotografia carregada.", **kwargs):
        kwargs.setdefault("background", "#f0f4f8")
        kwargs.setdefault("highlightthickness", 0)
        super().__init__(master, **kwargs)
        self._imagem = None
        self._foto_tk = None      # referência obrigatória: sem ela a imagem some da tela
        self._texto_vazio = texto_vazio
        self.bind("<Configure>", self._redesenhar)

    @property
    def possui_imagem(self):
        return self._imagem is not None

    def definir_imagem(self, imagem):
        self._imagem = imagem
        self._redesenhar()

    def _redesenhar(self, _evento=None):
        self.delete("all")
        largura, altura = self.winfo_width(), self.winfo_height()
        if largura < 20 or altura < 20:
            return
        if self._imagem is None:
            self._foto_tk = None
            self.create_text(largura / 2, altura / 2, text=self._texto_vazio,
                             fill="#829ab1", font=("Segoe UI", 10), justify="center",
                             width=largura - 20)
            return
        area_texto = 22
        ajustada = redimensionar_para_caber(self._imagem, largura - 10, altura - 10 - area_texto)
        self._foto_tk = ImageTk.PhotoImage(ajustada)
        self.create_image(largura / 2, (altura - area_texto) / 2, image=self._foto_tk)
        self.create_text(largura / 2, altura - area_texto / 2, text=AVISO_REFERENCIA,
                         fill="#7c5e10", font=("Segoe UI", 8, "italic"), width=largura - 10)
