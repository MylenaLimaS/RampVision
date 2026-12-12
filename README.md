# RampVision

**Sistema Gráfico de Simulação e Análise de Rampas de Acessibilidade**
Projeto da disciplina de Fundamentos de Computação Gráfica – Engenharia da Computação.

Aplicação desktop em Python (Tkinter + Pillow) que recebe as medidas de um desnível,
desenha em escala a rampa proposta (vista lateral e vista superior), calcula inclinação,
comprimento necessário e comprimento inclinado, compara o espaço disponível com o
necessário e apresenta uma **análise preliminar** com base em critérios da
ABNT NBR 9050:2020.

Opcionalmente, uma **fotografia** do local pode ser analisada por **IA local** (redes neurais
executadas no próprio computador, sem internet e sem chave de API): a IA identifica e numera
os degraus; com uma medida real de referência, o sistema estima as dimensões em centímetros,
que você aceita ou corrige antes de calcular a rampa.

> O RampVision **não certifica** a acessibilidade de uma construção. Ele confere apenas os
> parâmetros implementados (ver `docs/criterios_normativos.md`).

---

## 1. Requisitos

- Windows 11
- Python **3.10 ou superior** (testado com Python 3.12; **recomendado 3.13** para a IA local, ver seção 6.3), instalado pelo site python.org com:
  - a opção **"Add python.exe to PATH"** marcada;
  - o componente **"tcl/tk and IDLE"** (é ele que instala o Tkinter).
- VS Code com a extensão **Python** (Microsoft): opcional, mas recomendado.

## 2. Instalação (CMD)

Extraia o `RampVision.zip`, de preferência **fora do OneDrive** (ex.: `C:\Users\SeuNome\Projetos`).
Abra o **Prompt de Comando (CMD)** e execute:

```cmd
cd %USERPROFILE%\Projetos\RampVision
py -m venv .venv
.venv\Scripts\activate
python -m pip install --upgrade pip
python -m pip install -r requirements.txt
```

Os modelos de IA são baixados **automaticamente** na primeira vez que o programa é aberto com
internet (seção 6.2). Depois de ativar o ambiente, o início da linha do CMD mostra `(.venv)`.
Sempre que abrir um novo CMD, entre na pasta e rode `.venv\Scripts\activate` de novo.

Para testar o ambiente:

```cmd
python -m tkinter
python -c "import PIL; print(PIL.__version__)"
```

## 3. Executar

```cmd
python main.py
```

**No VS Code:** `Arquivo > Abrir Pasta…` → selecione `RampVision`. O arquivo
`.vscode/settings.json` já aponta para o interpretador `.venv`. Depois use
`Executar > Iniciar Depuração` (F5) e escolha **"RampVision: executar main.py"**.
Se o VS Code perguntar qual interpretador usar, escolha o que tem `.venv` no caminho.

## 4. Testes

```cmd
python -m unittest discover -s testes -v
```

Resultado esperado: `Ran 107 tests ... OK`. Os testes de interface abrem a janela rapidamente
e são ignorados ("skipped") se não houver ambiente gráfico. Os testes da IA usam escadas
sintéticas e redes **substituídas por versões falsas** com saída conhecida; o teste
`TestModelosReais` só roda depois que os modelos reais forem baixados. No VS Code, os
testes também aparecem na aba **Testes** (ícone de frasco).

| Arquivo | O que verifica |
|---|---|
| `testes/test_calculos.py` | Fórmulas (i, c, L, θ), segmentos, formatação e validação (vazio, negativo, zero, texto, NaN etc.) |
| `testes/test_acessibilidade.py` | Limites das Tabelas 4 e 5, larguras, patamares e os casos do enunciado (15/200, 20/100, 10/300, 30/150) |
| `testes/test_grafica.py` | Transformações, proporção real do desenho, cenas, animação, fotos (inclusive EXIF) e exportação |
| `testes/test_medicao_manual.py` | Estimativa por linhas marcadas: escolha da referência, perspectiva, soma dos degraus |
| `testes/test_ia.py` | Download/verificação dos modelos, pré e pós-processamento das redes, detecção de degraus (frontal, inclinada, perspectiva, escura, sem bordas, sem escada), rejeição de profundidade incoerente, calibração e marcações |
| `testes/test_interface.py` | Fluxo completo na janela real: simulação manual, foto, animação e tela de IA (progresso, opções A e B, origens, erros, troca de foto) |

## 5. Como usar

1. **Iniciar nova análise** (ou **Carregar fotografia do local**).
2. Preencha descrição, altura do desnível, comprimento horizontal disponível e largura
   disponível, em **centímetros**. O menu **Exemplos** preenche os casos de teste do enunciado.
3. Marque **Reforma em edificação existente** somente se for o caso (habilita a Tabela 5 e a
   largura excepcional de 0,90 m).
4. Escolha a **inclinação de referência** ("Automática" escolhe a de menor comprimento admissível).
5. Clique em **Simular rampa**. Na tela de resultado:
   - abas **Vista lateral**, **Vista superior** e **Fotografia**;
   - passe o mouse sobre o desenho para ver as coordenadas reais em cm;
   - **▶ Animar cadeira de rodas** (recurso ilustrativo);
   - **Salvar resultados** grava relatório `.txt` e imagens `.png` em `resultados/`;
   - **← Alterar medidas** volta com os valores preenchidos para uma nova simulação.

## 6. Análise da fotografia com IA local

A análise roda **inteiramente no seu computador**: sem internet (depois da instalação), sem
chave de API, sem serviço pago e sem enviar imagens para lugar nenhum.

### 6.1 Como a IA local funciona

| Etapa | Técnica | Arquivo | O que faz |
|---|---|---|---|
| 1. Verificação | OpenCV | `ia/analise_imagem.py` | Formato, tamanho, resolução, brilho, contraste e nitidez (variância do Laplaciano) |
| 2. Segmentação semântica | **Rede neural SegFormer-B0** (ADE20K, 150 classes) | `ia/segmentacao.py` | Classifica cada pixel: *stairs/stairway/step* (escada), corrimão, parede, porta, obstáculos (carro, poste, vaso…) e áreas livres (calçada, piso, rua) |
| 3. Profundidade | **Rede neural Depth Anything V2 Small** | `ia/profundidade.py` | Profundidade **relativa** (não métrica) de cada pixel |
| 4. Degraus | OpenCV: CLAHE, Canny, Hough | `ia/deteccao_degraus.py` | Dentro da região de escada, encontra as bordas dos degraus e forma faixas entre elas |
| 5. Espelho x piso | Gradiente da profundidade | `ia/deteccao_degraus.py` | Espelho (face vertical): profundidade quase constante. Piso (horizontal): profundidade varia. Há verificações físicas; se falharem, usa uma heurística e avisa |
| 6. Calibração | Geometria (escala) | `ia/calibracao.py` | Converte pixels em cm a partir de **uma medida real informada por você** |

Ou seja, as **redes neurais** dizem *o que* há na foto e *como* é a geometria; o **OpenCV**
dá a precisão das bordas. O OpenCV sozinho não "entende" a imagem, por isso ele só trabalha
dentro da região que a rede marcou como escada.

### 6.2 Modelos: download automático (só na primeira vez)

O usuário **não precisa baixar nada manualmente**:

- ao **abrir o programa**, se os modelos não estiverem na pasta `modelos\`, o download começa
  sozinho em segundo plano (a tela de análise mostra o andamento e o programa continua utilizável);
- se você clicar em **Analisar imagem com IA** antes de o download terminar (ou se ele ainda não
  tiver começado), a análise espera e **começa automaticamente** quando os modelos ficarem prontos;
- sem internet nesse momento, aparece um aviso e o download é tentado de novo no próximo clique
  em "Analisar" (ou no botão **Tentar baixar de novo**).

Os modelos vêm do Hugging Face e ficam salvos na pasta `modelos\` do projeto:

| Modelo | Tamanho | Obrigatório? | Licença dos pesos |
|---|---|---|---|
| SegFormer-B0 ADE20K | ~15 MB | sim | NVIDIA Source Code License (uso **não comercial**/pesquisa: adequado ao trabalho acadêmico) |
| Depth Anything V2 Small | ~99 MB | recomendado | Apache-2.0 |

Depois do primeiro download, **tudo funciona sem internet** (teste no modo avião). Nenhuma
imagem é enviada para fora do computador: a internet é usada só para buscar os modelos.

Para levar o projeto já pronto para um computador **sem internet** (ex.: o da apresentação),
copie a pasta `modelos\` junto com o projeto. Também é possível baixar pelo terminal:
`python ferramentas\baixar_modelos.py`.

### 6.3 Versão do Python e motor de execução

| Python | Motor usado automaticamente | Situação |
|---|---|---|
| 3.12, 3.13 ou 3.14 | **onnxruntime** (recomendado) | instalado pelo `requirements.txt` |
| 3.15 | **OpenCV DNN** (`cv2.dnn`) | o onnxruntime ainda não tem versão para 3.15; o `requirements.txt` o pula sozinho |

Recomendação: use **Python 3.13**. Com o `uv`:
```cmd
uv python install 3.13
uv venv --python 3.13 .venv
.venv\Scripts\python.exe -m pip install -r requirements.txt
```
Para forçar o OpenCV DNN em qualquer versão: `set RAMPVISION_MOTOR=opencv`.

### 6.4 Hardware

- Não precisa de placa de vídeo: tudo roda na **CPU**.
- **Mínimo:** processador x64 de 4 núcleos, **4 GB de RAM**, ~500 MB livres em disco
  (bibliotecas ~250 MB + modelos ~115 MB).
- **Recomendado:** 8 GB de RAM. A análise de uma foto leva poucos segundos (a imagem é reduzida
  para 1024 px antes de entrar nas redes).

### 6.5 Fluxo na tela

1. Tela de análise → **Carregar fotografia** → **Analisar imagem com IA**. Uma barra de
   progresso mostra cada etapa; a janela não congela (a análise roda numa *thread*).
2. Compare a **foto original** com a **cópia com os degraus numerados** (de baixo para cima),
   espelhos e pisos destacados, corrimãos, obstáculos e área livre.
3. A tabela mostra cada medida com **valor, unidade, confiança e origem**. O que não pôde ser
   medido aparece como **"Não foi possível estimar"**.
4. **Calibração:** escolha um degrau, informe sua altura real (trena) e clique em *Aplicar*.
   Altura total, altura de cada degrau e largura são recalculadas.
5. *"A IA realizou uma estimativa das dimensões da estrutura. Como deseja continuar?"*
   - **A – Aceitar medidas estimadas:** usa altura e largura estimadas + o comprimento que você
     informar;
   - **B – Alterar medidas:** libera a edição de tudo (inclusive a altura de cada degrau, com o
     botão *Somar degraus*). Corrigir só uma medida mantém as outras.
6. Cada medida mostra a origem: **calibrada por referência**, **informada manualmente** ou
   **estimada pela IA**. A tela de resultado repete essa origem.

### 6.5.1 Marcar medidas na foto (quando a IA não delimita os degraus)

Na aba **"Marcar medidas na foto"** você mesmo desenha as linhas (clique e arraste; segure
**Shift** para uma reta vertical ou horizontal):

1. Escolha o tipo: **Altura de degrau**, Altura total, **Largura**, **Comprimento** ou
   **Referência** (outro objeto de tamanho conhecido, ex.: uma lajota do chão).
2. Desenhe as linhas. Para a altura, marque a **face vertical de cada degrau**: a soma é usada
   como altura total. (Uma linha única da base ao topo atravessa os pisos vistos em escorço e
   superestima a altura; por isso ela só tem prioridade se você informar o valor medido.)
3. Selecione na lista a linha que você mediu com trena, digite a medida real e clique em
   **Definir como referência**. As outras linhas são estimadas por proporção.
4. Clique em **Usar estas medidas no cálculo**. Os valores vão para "Medidas para o cálculo da
   rampa" com a origem *calibrada por referência (marcação na foto)*; então escolha **A** ou **B**.

Cada linha usa a referência mais parecida (mesma direção e mais próxima). Se a direção for
diferente ou a linha estiver longe, a confiança fica **baixa** e o motivo aparece na tela. Para
melhorar, informe mais de uma referência: por exemplo, a altura de um degrau (vertical) e o
tamanho de uma lajota no sentido do comprimento (chão).

### 6.6 Limitações (honestas, para o artigo)

- **Nenhuma medida em centímetros sem calibração.** Uma foto não tem escala física; a rede de
  profundidade dá só profundidade **relativa**.
- **Comprimento horizontal disponível** não é estimado: o chão em frente à escada aparece
  encurtado na foto. Meça no local.
- **Profundidade do piso** não é estimada em fotos frontais (escorço).
- **Perspectiva:** uma única referência não corrige a perspectiva. O sistema detecta bordas não
  paralelas e rebaixa a confiança; o ideal é foto frontal, na altura dos degraus.
- **Vista lateral (perfil)** não é suportada pela detecção automática de degraus: informe as
  medidas manualmente (opção B).
- A rede SegFormer-B0 é pequena (escolhida para rodar em computadores simples); pode não
  reconhecer degraus muito pequenos ou escadas pouco comuns. A rampa não é desenhada **sobre** a
  foto, pois isso exigiria calibração por homografia.
- A qualidade real depende das fotos e precisa ser medida: veja `docs/protocolo_testes_ia.md`.

### 6.7 Testar com fotos reais

```cmd
python ferramentas\testar_ia_fotos.py C:\fotos_teste --referencia 1=17.5
```
Gera imagens marcadas, relatórios e um `resumo.csv` em `resultados\testes_ia\`.

## 7. Estrutura do projeto

```
RampVision/
├── main.py                      # janela principal e navegação entre telas
├── interface/
│   ├── estilos.py               # (novo) cores, fontes, estilos ttk e ícone
│   ├── tela_inicial.py
│   ├── tela_analise.py          # formulário + fotografia
│   ├── tela_resultado.py        # desenhos, cálculos, critérios, sugestões
│   ├── marcador_medidas.py      # (IA) ferramenta para desenhar linhas de medida sobre a foto
│   └── tela_ia.py               # (IA) análise, calibração, opções A/B e origens das medidas
├── ia/                          # (IA local) sem internet e sem chave de API
│   ├── modelos.py               # download único, verificação e motor (onnxruntime / OpenCV DNN)
│   ├── segmentacao.py           # rede SegFormer-B0: o que há em cada pixel
│   ├── profundidade.py          # rede Depth Anything V2 Small: profundidade relativa
│   ├── deteccao_degraus.py      # OpenCV: bordas dos degraus, faixas, espelho x piso
│   ├── analise_imagem.py        # orquestra as etapas e entrega o resultado estruturado
│   ├── medicao_manual.py        # linhas marcadas pelo usuário: escala por referência e confiança
│   └── calibracao.py            # pixels -> cm a partir de uma referência; confiança e origem
├── calculos/
│   ├── validacao.py             # (novo) validação dos campos, sem depender da interface
│   ├── formatacao.py            # (novo) números no padrão brasileiro
│   ├── inclinacao.py            # fórmulas geométricas
│   ├── acessibilidade.py        # critérios da NBR 9050 implementados
│   └── simulacao.py             # (novo) junta cálculos e análise num resultado
├── grafica/
│   ├── transformacoes.py        # matrizes homogêneas 3x3
│   ├── renderizacao.py          # (novo) primitivas, projeção, Canvas e Pillow
│   ├── desenho_rampa.py         # cena da vista lateral + cadeira de rodas
│   ├── vista_superior.py        # (novo) cena da vista superior
│   ├── animacao.py              # (novo) animação da cadeira de rodas
│   ├── imagem.py                # fotografias (Pillow)
│   ├── deteccao_visual.py       # (IA) marcações desenhadas sobre uma cópia da foto
│   └── exportacao.py            # (novo) relatório .txt e imagens .png
├── recursos/imagens/            # exemplo_ilustracao_degrau.png (ilustração, não é foto real)
├── resultados/                  # saída do botão "Salvar resultados"
├── testes/                      # testes automatizados (unittest) + dados_ia.py (escadas sintéticas e redes simuladas)
├── ferramentas/
│   ├── baixar_modelos.py        # (IA) download pelo terminal (opcional; o programa baixa sozinho)
│   └── testar_ia_fotos.py       # (IA) analisa uma pasta de fotos reais e gera resumo.csv
├── modelos/                     # (IA) modelos .onnx baixados (não vêm no zip)
├── docs/
│   ├── conceitos_computacao_grafica.md   # onde cada conceito foi implementado
│   ├── criterios_normativos.md           # critérios, decisões e fontes
│   └── protocolo_testes_ia.md            # como testar a IA com fotos reais
├── .vscode/                     # configuração de execução e testes no VS Code
├── requirements.txt
└── README.md
```

**Por que existem arquivos novos em relação à estrutura inicial?**
- `validacao.py`, `formatacao.py` e `simulacao.py` separam regras de cálculo da interface,
  o que permite testar tudo sem abrir janelas.
- `renderizacao.py` evita desenhar a mesma cena duas vezes: ela é descrita uma vez em
  centímetros e projetada tanto para o Canvas quanto para PNG (Pillow).
- `vista_superior.py`, `animacao.py` e `exportacao.py` mantêm cada funcionalidade extra
  isolada, sem inflar `desenho_rampa.py`.
- `estilos.py` centraliza cores e fontes, sem repetição nas telas.
- Na IA, cada responsabilidade fica num arquivo: modelos (`modelos.py`), redes
  (`segmentacao.py`, `profundidade.py`), visão clássica (`deteccao_degraus.py`), orquestração
  (`analise_imagem.py`), calibração (`calibracao.py`), desenho (`deteccao_visual.py`) e interface
  (`tela_ia.py`). Os cálculos da rampa não foram alterados.

## 8. Limitações conhecidas

- A rampa não é desenhada **sobre** a foto: isso exigiria uma calibração por homografia
  (vários pontos com coordenadas reais). As medidas da foto dependem de calibração simples
  (seção 6.6).
- Considera rampa em **lance reto**; rampas em L/U aparecem só como sugestão.
- Não avalia corrimãos, guarda-corpos, inclinação transversal, piso, sinalização e outros
  itens listados na tela como "Não avaliado pelo sistema".
- Os critérios foram conferidos em fontes secundárias. Confirme no texto oficial da
  ABNT NBR 9050:2020 antes de qualquer uso profissional (ver `docs/criterios_normativos.md`).
- Fotos HEIC (padrão de alguns iPhones) não são abertas pelo Pillow. Converta para JPG.

## 9. Problemas comuns no Windows

| Mensagem / sintoma | Causa provável | Solução |
|---|---|---|
| `python` abre a Microsoft Store ou "Python não foi encontrado" | Alias do Windows | Configurações → Aplicativos → Configurações avançadas → Aliases de execução: desligue `python.exe` e `python3.exe`. Ou use `py` no lugar de `python`. |
| `ModuleNotFoundError: No module named 'PIL'` | Programa executado com um Python fora do `.venv` (ex.: botão ▶ do VS Code com outro interpretador) | `.venv\Scripts\python.exe -m pip install -r requirements.txt` e, no VS Code, `Ctrl+Shift+P` → **Python: Select Interpreter** → o que tem `.venv` |
| `ModuleNotFoundError: No module named 'tkinter'` | Python instalado sem Tcl/Tk | Rode o instalador do Python → **Modify** → marque "tcl/tk and IDLE" |
| `ModuleNotFoundError: No module named 'calculos'` | Executado fora da pasta do projeto | `cd` para a pasta `RampVision` antes de rodar |
| Erro ao ativar no PowerShell (`execução de scripts foi desabilitada`) | Política do PowerShell | Use o **CMD**, ou no PowerShell chame direto `.\.venv\Scripts\python.exe main.py` |
| Pasta `RampVision\RampVision` | O zip foi extraído para uma pasta com o mesmo nome | Abra no VS Code a pasta **de dentro** (a que contém `main.py`) |
| "Não foi possível baixar os modelos de IA" | Sem internet (ou rede que bloqueia o Hugging Face) na primeira execução | Conecte-se e clique em **Analisar** de novo, ou copie a pasta `modelos\` de outro computador |
| `No module named 'cv2'` ou `'numpy'` | Dependências novas não instaladas | `python -m pip install -r requirements.txt` |
| "Não foi possível carregar o modelo … com opencv-dnn" | OpenCV DNN não suportou alguma operação do modelo (Python 3.15) | Use Python 3.13 com onnxruntime (seção 6.3) |
| Análise lenta | Computador com pouca CPU/RAM | Feche outros programas; a primeira análise também carrega os modelos |
| Janela pequena ou cortada em notebook | Tela com pouca altura | A janela abre maximizada em telas baixas e o formulário tem barra de rolagem |
| Erros de permissão na pasta `.venv` | Pasta dentro do OneDrive | Mova o projeto para fora do OneDrive e recrie o `.venv` |
