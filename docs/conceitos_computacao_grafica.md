# Conceitos de Computação Gráfica no RampVision

Este documento indica **onde** cada conceito exigido pela disciplina foi implementado,
para facilitar a explicação ao professor e a escrita do artigo.

## Visão geral: o pipeline de renderização 2D

```
Cena no MUNDO (cm, eixo y para cima)        grafica/desenho_rampa.py, grafica/vista_superior.py
        │  matriz 3x3: T · S(s, -s) · T     grafica/transformacoes.py
        ▼
Primitivas na TELA (pixels, y para baixo)   grafica/renderizacao.py → projetar_cena()
        │
        ├─► Canvas do Tkinter (na janela)   renderizar_canvas()  / classe CanvasCena
        └─► Imagem do Pillow (PNG)          renderizar_pil()     / renderizar_em_imagem()
```

A cena é descrita **uma única vez** em coordenadas reais e depois projetada para qualquer
tamanho de tela. É por isso que o desenho se reajusta quando a janela muda de tamanho e
que a mesma cena pode ser exportada em PNG sem código duplicado.

## Tabela de conceitos

| # | Conceito | Arquivo | Funções / classes | Como aparece na aplicação |
|---|----------|---------|-------------------|---------------------------|
| 1 | **Sistema de coordenadas** | `grafica/desenho_rampa.py` | docstring do módulo, `perfil_rampa()` | Mundo em cm, origem na base do degrau, y para cima. Na tela, o Canvas tem origem no canto superior esquerdo e y para baixo. |
| 1b | Coordenadas de tela → mundo | `grafica/transformacoes.py`, `grafica/renderizacao.py` | `inverter_afim()`, `CanvasCena.tela_para_mundo()` | Ao passar o mouse sobre o desenho, a barra inferior mostra a posição em centímetros reais (transformação inversa). |
| 2 | **Transformação de escala** | `grafica/transformacoes.py` | `escala()`, `criar_transformacao_mundo_tela()` | Converte cm em pixels com **escala uniforme** `s = min(área_w / largura_mundo, área_h / altura_mundo)`. O fator aparece na escala gráfica do desenho ("1 cm = x px"). |
| 2b | Escala de imagens | `grafica/imagem.py` | `calcular_tamanho_ajustado()`, `redimensionar_para_caber()` | A fotografia é reduzida ou ampliada mantendo a proporção. |
| 3 | **Translação** | `grafica/transformacoes.py` | `translacao()` | Usada na matriz mundo→tela (centralizar o desenho) e para posicionar a cadeira de rodas (`primitivas_cadeira`). |
| 3b | Reflexão | `grafica/transformacoes.py` | `escala(s, -s)` dentro de `criar_transformacao_mundo_tela()` | Inverte o eixo y, porque no Canvas y cresce para baixo. |
| 4 | **Rotação / geometria angular** | `grafica/transformacoes.py`, `grafica/desenho_rampa.py`, `grafica/animacao.py` | `rotacao()`, `rotacao_em_torno()`, `primitivas_cadeira()`, `posicao_no_caminho()` | A cadeira de rodas é girada pelo ângulo do trecho em que está (`atan2`). O ângulo θ = arctan(i/100) é calculado em `calculos/inclinacao.py` e desenhado com um arco (`ArcoAngulo`). O rótulo da rampa é girado para acompanhar a inclinação (`TextoAlinhado`). |
| 4b | Composição de transformações | `grafica/transformacoes.py` | `multiplicar()` | `M = T(ox, oy) · S(s, -s) · T(-xmin, -ymax)` e `T(posição) · R(ângulo)` na animação. Os testes mostram que a ordem importa (`test_ordem_da_composicao`). |
| 5 | **Primitivas gráficas** | `grafica/renderizacao.py` | `Poligono`, `Linha`, `Circulo`, `Texto`, `TextoAlinhado`, `Cota`, `ArcoAngulo` | No Canvas: `create_polygon`, `create_line` (com setas e tracejado), `create_oval`, `create_text` (com ângulo) e `create_arc`. |
| 6 | **Renderização 2D** | `grafica/renderizacao.py` | `projetar_cena()`, `renderizar_canvas()`, `CanvasCena.redesenhar()`, `renderizar_pil()` | A cena é redesenhada a cada simulação e a cada redimensionamento da janela (evento `<Configure>`). Ordem de desenho do fundo para a frente (**algoritmo do pintor**) em `construir_cena_lateral()`. |
| 7 | **Proporção geométrica** | `grafica/transformacoes.py` | `criar_transformacao_mundo_tela()` | A escala é a mesma nos dois eixos; o teste `test_desenho_preserva_proporcao_real` confirma que altura/largura da rampa na tela = h/c no mundo real. |
| + | Animação | `grafica/animacao.py` | `AnimacaoCadeira`, `posicao_no_caminho()` | ~30 quadros por segundo com `after()` do Tkinter; a cada quadro, a cadeira é transformada e redesenhada só na camada `animacao`. |
| + | Coordenadas normalizadas → pixels | `ia/calibracao.py`, `grafica/deteccao_visual.py` | `caixa_em_pixels()` | A análise guarda caixas e polígonos normalizados de 0 a 1000; a conversão para pixels é uma transformação de escala (x · largura/1000, y · altura/1000), independente da resolução da foto. |
| + | Interação e transformação inversa | `interface/marcador_medidas.py`, `ia/medicao_manual.py` | `tela_para_imagem()`, `estimar_segmentos()` | O clique do mouse (tela) é convertido para pixels da foto original subtraindo o deslocamento e dividindo pela escala; as linhas desenhadas viram medidas por proporção a partir de uma referência. |
| + | Processamento de imagens | `ia/deteccao_degraus.py`, `ia/analise_imagem.py` | `detectar_bordas()`, `avaliar_qualidade()` | Conversão para tons de cinza, equalização adaptativa (CLAHE), filtro gaussiano, detector de bordas de Canny com limiares automáticos, transformada de Hough probabilística, componentes conectados e variância do Laplaciano (nitidez). |
| + | Geometria de retas | `ia/deteccao_degraus.py` | `Borda.y_em()`, `montar_faixas()` | Cada borda de degrau é uma reta y = y₀ + m(x − x₀); as faixas são quadriláteros entre retas vizinhas e a altura do espelho é medida no centro, sem inflar pela inclinação. |
| + | Visão computacional com redes neurais | `ia/segmentacao.py`, `ia/profundidade.py` | `Segmentador`, `EstimadorProfundidade` | Segmentação semântica (SegFormer) e profundidade monocular (Depth Anything V2), executadas localmente em ONNX. |
| + | Composição alfa | `grafica/deteccao_visual.py` | `desenhar_marcacoes()` | As marcações são desenhadas numa camada RGBA transparente e combinadas com a foto por `Image.alpha_composite` (preenchimentos semitransparentes), sem alterar a original. |
| + | Escala px → cm (calibração) | `ia/calibracao.py` | `calibrar()`, `estimar()` | Fator `s = medida_real / comprimento_px`, aplicado às outras medidas. Também detecta sinais de perspectiva (espelhos de larguras diferentes). |
| + | Escala gráfica e cotas | `grafica/renderizacao.py` | `_primitivas_fixas_tela()`, `_projetar_cota()` | Barra de escala com comprimento "redondo" (1, 2 ou 5 × 10ⁿ cm) e linhas de cota com setas, como em desenho técnico. |

## Por que escala uniforme?

Se a escala fosse diferente em x e y, o desenho caberia melhor na tela, mas a rampa
pareceria mais íngreme ou mais suave do que é, o que seria enganoso para uma ferramenta de
acessibilidade. Por isso a rampa aparece "achatada" quando o desnível é pequeno: essa é a
proporção real. A cadeira de rodas com o usuário (≈ 1,25 m de altura) serve como referência
de escala humana.

## Fotografia: escala simples x homografia

A análise por IA localiza os degraus na foto, e a calibração converte pixels em centímetros
com **um único fator de escala**. Isso funciona razoavelmente bem só quando os elementos estão
num plano paralelo à câmera (foto frontal). Numa foto em perspectiva, a projeção da câmera faz
objetos distantes parecerem menores, e um fator único não corrige isso. A correção completa
exigiria uma **homografia** (matriz 3×3 que mapeia um plano da foto para o plano real),
calculada com pelo menos 4 pontos de coordenadas reais conhecidas. Ela também permitiria
desenhar a rampa *sobre* a foto em perspectiva correta. Esse é um bom tema para a seção de
**trabalhos futuros** do artigo.
