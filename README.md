# RampVision

### Sistema Gráfico de Simulação e Análise de Rampas de Acessibilidade

O **RampVision** é uma aplicação desktop desenvolvida em Python que utiliza recursos de visão computacional, inteligência artificial e computação gráfica para auxiliar na análise de escadas e na simulação de propostas de rampas de acessibilidade.

A aplicação permite analisar imagens de escadas, identificar degraus, trabalhar com estimativas de dimensões e visualizar uma proposta geométrica de rampa, oferecendo apoio visual ao estudo de soluções de acessibilidade. Os parâmetros da rampa são comparados com critérios da **ABNT NBR 9050:2020**, em caráter de **análise preliminar**.

> O RampVision **não certifica** a acessibilidade de uma construção. Ele verifica apenas os parâmetros implementados (ver `docs/criterios_normativos.md`).

## Objetivo do projeto

Desenvolver uma ferramenta gráfica capaz de auxiliar na compreensão e análise geométrica de escadas e rampas de acessibilidade, integrando programação, processamento de imagens, inteligência artificial e conceitos matemáticos.

Projeto acadêmico da disciplina de **Fundamentos de Computação Gráfica** — Engenharia da Computação, IFMA *Campus* Santa Inês.

## Funcionalidades

- Importação de imagens de escadas.
- Análise de imagens com inteligência artificial executada **localmente** (sem chave de API e sem enviar fotos para a internet).
- Identificação de escadas e degraus.
- Estimativa de dimensões quando existem informações suficientes.
- Calibração utilizando medidas de referência.
- Marcação de medidas diretamente na fotografia (largura, comprimento e altura).
- Possibilidade de revisar e editar dimensões identificadas ou estimadas.
- Cálculo de parâmetros geométricos de rampas (inclinação, comprimentos, segmentos e patamares).
- Visualização gráfica da proposta de rampa em escala (vista lateral e vista superior), com animação de cadeira de rodas.
- Salvamento dos resultados da análise (relatório `.txt` e imagens `.png`).

## Tecnologias utilizadas

- **Python:** linguagem principal do projeto.
- **Tkinter:** desenvolvimento da interface gráfica.
- **Tkinter Canvas:** representação gráfica em duas dimensões.
- **Pillow (PIL):** manipulação de imagens e exportação dos desenhos.
- **NumPy e OpenCV:** processamento de imagens (detecção de bordas dos degraus).
- **ONNX Runtime:** execução local dos modelos de inteligência artificial.
- **Matemática e geometria computacional:** cálculos e transformações geométricas (matrizes 3×3 em coordenadas homogêneas).

### Modelos de inteligência artificial

| Modelo | Função | Tamanho | Licença dos pesos |
|---|---|---|---|
| SegFormer-B0 ADE20K | Segmentação (onde está a escada) | ~15 MB | NVIDIA Source Code License (uso não comercial/acadêmico) |
| Depth Anything V2 Small | Profundidade relativa (espelho × piso) | ~99 MB | Apache-2.0 |

Os modelos **não ficam no repositório**. Eles são baixados **automaticamente** na primeira vez que o programa é aberto com internet e ficam salvos na pasta `modelos/`. Depois disso, tudo funciona sem internet.

## Conceitos matemáticos

O sistema utiliza relações geométricas para calcular parâmetros da rampa.

**Inclinação percentual:**

$$i = \frac{h}{c} \times 100$$

**Comprimento horizontal necessário:**

$$c = \frac{h \times 100}{i}$$

**Comprimento inclinado da rampa:**

$$L = \sqrt{h^2 + c^2}$$

Onde:

- $i$: inclinação percentual;
- $h$: altura a vencer;
- $c$: comprimento horizontal;
- $L$: comprimento inclinado da rampa.

As medidas são informadas em centímetros. Os conceitos de Computação Gráfica utilizados estão em `docs/conceitos_computacao_grafica.md`.

## Como executar o projeto

### 1. Pré-requisitos

- Windows 10 ou 11.
- **Python 3.12, 3.13 ou 3.14** (o projeto foi testado com 3.14), instalado pelo site python.org com as opções **"Add python.exe to PATH"** e **"tcl/tk and IDLE"** marcadas.
- Git instalado.
- Conexão com a internet na primeira execução, para o download automático dos modelos.

> No Python 3.15 o ONNX Runtime ainda não está disponível; o programa usa automaticamente o OpenCV DNN, mas recomenda-se o Python 3.14.

### 2. Clonar o repositório

```cmd
git clone https://github.com/MylenaLimaS/RampVision.git
```

### 3. Entrar na pasta do projeto

```cmd
cd RampVision
```

### 4. Criar um ambiente virtual

```cmd
python -m venv .venv
```

### 5. Ativar o ambiente virtual

No Windows (CMD):

```cmd
.venv\Scripts\activate
```

O início da linha passa a mostrar `(.venv)`.

### 6. Instalar as dependências

```cmd
python -m pip install -r requirements.txt
```

### 7. Executar a aplicação

```cmd
python main.py
```

Na primeira abertura, o download dos modelos começa sozinho em segundo plano; o programa pode ser usado normalmente enquanto isso.

## Como usar

1. Clique em **Iniciar nova análise**.
2. Informe a altura do desnível, o comprimento horizontal disponível e a largura disponível, em centímetros.
3. Clique em **Simular rampa** para ver os cálculos, os critérios avaliados e as vistas em escala.
4. Opcionalmente, carregue uma **fotografia** e use **Analisar imagem com IA**. Para obter medidas em centímetros, informe uma medida de referência ou use a aba **Marcar medidas na foto**.
5. Use **Salvar resultados** para gravar o relatório e as imagens na pasta `resultados/`.

## Testes automatizados

```cmd
python -m unittest discover -s testes -v
```

Resultado esperado: **107 testes, OK**. O teste `TestModelosReais` só é executado depois que os modelos forem baixados; antes disso ele aparece como *skipped*. Os testes de IA usam imagens sintéticas e modelos simulados, sem acesso à internet.

## Estrutura do projeto

| Pasta / arquivo | Conteúdo | Responsável |
|---|---|---|
| `calculos/` | Validação, fórmulas e critérios da NBR 9050 | Ingrid dos Santos Cutrim |
| `grafica/` | Transformações 2D, vistas da rampa, animação e exportação | Marjorie Pereira de Castro |
| `ia/`, `ferramentas/` | Modelos locais, detecção de degraus, calibração e medição manual | Erroflim Alves Cutrim Junior |
| `interface/`, `main.py` | Telas Tkinter e integração dos módulos | Mylena Lima Soares |
| `testes/` | Testes automatizados de cada módulo | Responsável por cada módulo |
| `docs/` | Critérios normativos, conceitos de CG e protocolo de testes da IA | Responsável por cada módulo |

## Limitações

O RampVision é uma ferramenta de apoio visual e educacional. As estimativas obtidas a partir de imagens dependem da qualidade da imagem, das referências disponíveis e das condições de análise.

Uma fotografia isolada não permite determinar com precisão todas as dimensões reais de uma escada. Sem uma medida de referência, o sistema mostra as medidas em pixels; com a referência, as estimativas em centímetros podem conter erros, principalmente em fotos tiradas de lado (perspectiva).

O sistema não avalia corrimãos, guarda-corpos, piso tátil, sinalização nem rampas curvas, e considera rampas em lance reto.

As propostas apresentadas não substituem projetos técnicos, avaliações profissionais ou verificações de conformidade com as normas de acessibilidade vigentes.

## Problemas comuns no Windows

| Sintoma | Solução |
|---|---|
| `python` não é reconhecido ou abre a Microsoft Store | Reinstale o Python marcando "Add python.exe to PATH", ou use `py` no lugar de `python`. |
| `No module named 'PIL'`, `'cv2'` ou `'numpy'` | Ative o `.venv` e rode `python -m pip install -r requirements.txt`. |
| `No module named 'tkinter'` | Reinstale o Python marcando "tcl/tk and IDLE". |
| Erro ao ativar o `.venv` no PowerShell | Use o CMD, ou rode direto `.\.venv\Scripts\python.exe main.py`. |
| "Não foi possível baixar os modelos de IA" | Conecte-se à internet e clique em **Analisar** de novo. |

## Equipe de desenvolvimento

Projeto acadêmico desenvolvido em equipe como atividade da disciplina de Fundamentos de Computação Gráfica.

| Integrante | GitHub | Responsabilidade |
|---|---|---|
| Erroflim Alves Cutrim Junior | Erroflim | Inteligência artificial e ferramentas |
| Ingrid dos Santos Cutrim | IngridCutrim | Cálculos e critérios normativos |
| Marjorie Pereira de Castro | marjoriecstro | Computação gráfica |
| Mylena Lima Soares | MylenaLimaS | Interface, integração e documentação |

## Repositório

[GitHub — RampVision](https://github.com/MylenaLimaS/RampVision)

---

**RampVision — Tecnologia e computação gráfica como ferramentas de apoio à acessibilidade.**
