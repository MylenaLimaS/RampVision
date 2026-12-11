"""Pacote gráfico do RampVision.

Pipeline de renderização 2D adotado no projeto:

    modelo (cena em centímetros, eixo y para cima)
        -> transformação mundo->tela (matriz 3x3 homogênea: escala, reflexão, translação)
        -> primitivas em pixels
        -> backend (Canvas do Tkinter na tela, ou Pillow para exportar PNG)

Módulos:
- transformacoes.py -> matrizes homogêneas 2D (translação, escala, rotação)
- renderizacao.py   -> primitivas, projeção, CanvasCena e exportação com Pillow
- desenho_rampa.py  -> cena da vista lateral (corte) e cadeira de rodas
- vista_superior.py -> cena da vista superior (planta)
- animacao.py       -> animação da cadeira de rodas sobre a rampa
- imagem.py         -> carregamento e exibição de fotografias
- exportacao.py     -> relatório .txt e imagens .png na pasta resultados/
"""
