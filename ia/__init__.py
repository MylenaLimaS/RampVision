"""Pacote de análise de imagens com IA LOCAL do RampVision.

Tudo roda no computador do usuário: sem internet (após baixar os modelos uma
vez), sem chave de API e sem enviar imagens para serviços externos.

Responsabilidades separadas:
- modelos.py          -> arquivos dos modelos, download único e motor (onnxruntime / OpenCV DNN)
- segmentacao.py      -> rede SegFormer-B0 (ADE20K): o que há em cada pixel
- profundidade.py     -> rede Depth Anything V2 Small: profundidade relativa
- deteccao_degraus.py -> OpenCV: bordas dos degraus, faixas e classificação espelho/piso
- analise_imagem.py   -> orquestra as etapas e entrega um resultado estruturado
- calibracao.py       -> geometria: pixels -> centímetros a partir de uma referência real

O desenho das marcações fica em grafica/deteccao_visual.py e a tela em
interface/tela_ia.py. Os cálculos da rampa continuam em calculos/.

A IA é uma ferramenta de APOIO à análise, não um instrumento de medição.
"""
