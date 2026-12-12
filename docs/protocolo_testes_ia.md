# Protocolo de testes da análise de imagens com IA local

## 1. O que já foi testado (e como)

| Verificação | Como foi feita | Onde |
|---|---|---|
| Os dois motores (onnxruntime e OpenCV DNN) executam as arquiteturas SegFormer-B0 e Depth Anything V2 Small | Arquiteturas idênticas exportadas para ONNX com **pesos aleatórios** (sem significado visual) e executadas pelo código do projeto; saídas dos dois motores iguais até ~10⁻⁵ | feito durante o desenvolvimento (não faz parte da suíte, porque exige PyTorch) |
| Detecção de degraus (OpenCV) | Escadas **sintéticas** desenhadas por código: frontal, inclinada, em perspectiva, escura, superfície lisa e sem escada | `testes/test_ia.py` |
| Rejeição de profundidade incoerente | Mapas aleatórios e invertidos devem cair na heurística com aviso | `testes/test_ia.py` |
| Download automático (ao abrir e ao analisar), análise iniciada em seguida, falha sem internet | Download **simulado** (sem rede) | `testes/test_interface.py` |
| Calibração, origens, marcações e relatório | Valores conhecidos (ex.: 4 espelhos de 80 px; 1 degrau = 18 cm → 72 cm) | `testes/test_ia.py` |
| Interface sem travar, opções A e B, erros | Janela real com redes **simuladas** | `testes/test_interface.py` |

**O que NÃO pôde ser testado no desenvolvimento:** os **pesos reais** dos modelos (o ambiente
de desenvolvimento não tinha acesso ao Hugging Face). A qualidade real da IA em fotos reais
precisa ser medida no seu computador, seguindo a seção 2.

## 2. Teste com fotografias reais (no seu computador)

1. Abra o programa com internet uma vez: os modelos são baixados automaticamente (ou rode `python ferramentas\baixar_modelos.py`).
2. Rode a suíte: `python -m unittest discover -s testes -v`. Agora o teste
   `TestModelosReais` também deve rodar (antes ele aparecia como *skipped*).
3. **Desligue a internet** (modo avião) para comprovar o funcionamento offline.
4. Reúna as 7 situações abaixo numa pasta (ex.: `C:\fotos_teste`). Prefira fotos sem pessoas.
5. Meça com trena a altura de um degrau, a altura total e a largura de cada escada.
6. Execute:
   ```cmd
   python ferramentas\testar_ia_fotos.py C:\fotos_teste --referencia 1=17.5
   ```
7. Abra `resultados\testes_ia\<data>\resumo.csv` e as imagens `_marcacoes.png`.
8. Preencha a tabela **com o que realmente aconteceu**.

| # | Situação | Comportamento esperado | Degraus reais | Degraus IA | Altura real (cm) | Altura estimada (cm) | Erro (%) | Observações |
|---|---|---|---|---|---|---|---|---|
| 1 | Foto frontal | Degraus numerados; altura próxima da real após calibrar | | | | | | |
| 2 | Foto lateral (perfil) | Aviso / degraus não delimitados → medidas manuais | | | | | | |
| 3 | Perspectiva acentuada | Vista "perspectiva", aviso de distorção, confiança baixa | | | | | | |
| 4 | Pouca iluminação | Qualidade "ruim", problema "pouca iluminação" | | | | | | |
| 5 | Sem referência de escala | Medidas só em pixels; pede calibração; nenhum cm | | | | | | |
| 6 | Degraus não identificáveis | "Degraus não delimitados" | | | | | | |
| 7 | Imagem sem escada | "Nenhuma escada identificada" | | | | | | |

Erro (%) = |estimada − real| / real × 100. Registre também o motor (onnxruntime ou OpenCV
DNN), a versão do Python e o tempo de cada análise (colunas do `resumo.csv`).

## 3. Como apresentar no artigo

- Diga claramente que as redes são **modelos pré-treinados de terceiros** (SegFormer-B0 no
  ADE20K e Depth Anything V2 Small), usados **sem novo treinamento**, e cite os artigos originais.
- Separe o que é rede neural (segmentação e profundidade) do que é visão computacional clássica
  (Canny e Hough) e do que é geometria (calibração por escala).
- Apresente os números da tabela como **resultados experimentais deste protótipo**, com o
  tamanho da amostra, e não como precisão garantida.
