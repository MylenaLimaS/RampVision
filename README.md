# RampVision

### Sistema Gráfico de Simulação e Análise de Rampas de Acessibilidade

O **RampVision** é uma aplicação desktop desenvolvida em Python que utiliza recursos de visão computacional, inteligência artificial e computação gráfica para auxiliar na análise de escadas e na simulação de propostas de rampas de acessibilidade.

A aplicação permite analisar imagens de escadas, identificar degraus, trabalhar com estimativas de dimensões e visualizar uma proposta geométrica de rampa, oferecendo apoio visual ao estudo de soluções de acessibilidade.

## Objetivo do projeto

Desenvolver uma ferramenta gráfica capaz de auxiliar na compreensão e análise geométrica de escadas e rampas de acessibilidade, integrando programação, processamento de imagens, inteligência artificial e conceitos matemáticos.

## Funcionalidades

- Importação de imagens de escadas.
- Análise de imagens com recursos de inteligência artificial e visão computacional.
- Identificação de escadas e degraus.
- Estimativa de dimensões quando existem informações suficientes.
- Calibração utilizando medidas de referência.
- Possibilidade de revisar e editar dimensões identificadas ou estimadas.
- Cálculo de parâmetros geométricos de rampas.
- Visualização gráfica da proposta de rampa.
- Salvamento dos resultados da análise.

## Tecnologias utilizadas

- **Python:** linguagem principal do projeto.
- **Tkinter:** desenvolvimento da interface gráfica.
- **Tkinter Canvas:** representação gráfica em duas dimensões.
- **Pillow (PIL):** manipulação e processamento de imagens.
- **Modelos de inteligência artificial:** análise de imagens e estimativa de informações visuais.
- **Matemática e geometria computacional:** cálculos e representação das rampas.

### Modelos de inteligência artificial

O projeto utiliza modelos locais de visão computacional, incluindo:

- Depth Anything V2 Small.
- SegFormer B0 ADE20K.

Os modelos são obtidos pelo mecanismo de preparação da inteligência artificial da aplicação, conforme sua configuração.

## Conceitos matemáticos

O sistema utiliza relações geométricas para calcular parâmetros da rampa.

**Inclinação percentual:**

\[
i = \frac{h}{c}\times 100
\]

**Comprimento horizontal necessário:**

\[
c = \frac{h \times 100}{i}
\]

**Comprimento inclinado da rampa:**

\[
L = \sqrt{h^2+c^2}
\]

Onde:

- \(i\): inclinação percentual;
- \(h\): altura a vencer;
- \(c\): comprimento horizontal;
- \(L\): comprimento inclinado da rampa.

As medidas devem utilizar unidades compatíveis.

## Como executar o projeto

### 1. Pré-requisitos

- Python instalado.
- Git instalado.
- Conexão com a internet para a obtenção inicial dos modelos, caso ainda não estejam disponíveis localmente.

### 2. Clonar o repositório

```bash
git clone https://github.com/MylenaLimaS/RampVision.git
```

### 3. Entrar na pasta do projeto

```bash
cd RampVision
```

### 4. Criar um ambiente virtual

```bash
python -m venv .venv
```

### 5. Ativar o ambiente virtual

No Windows (CMD):

```cmd
.venv\Scripts\activate
```

### 6. Instalar as dependências

```bash
python -m pip install -r requirements.txt
```

### 7. Executar a aplicação

```bash
python main.py
```

## Testes automatizados

Para executar os testes disponíveis no projeto:

```bash
python -m unittest discover -s testes -v
```

Os testes automatizados auxiliam na verificação do funcionamento dos componentes e das funcionalidades implementadas.

## Limitações

O RampVision é uma ferramenta de apoio visual e educacional. As estimativas obtidas a partir de imagens dependem da qualidade da imagem, das referências disponíveis e das condições de análise.

Uma fotografia isolada não permite determinar com precisão todas as dimensões reais de uma escada. Para estimativas métricas mais confiáveis, podem ser necessárias medidas de referência e calibração.

As propostas apresentadas não substituem projetos técnicos, avaliações profissionais ou verificações de conformidade com as normas de acessibilidade vigentes.

## Equipe de desenvolvimento

Projeto acadêmico desenvolvido em equipe como atividade da disciplina de Computação Gráfica.

- **[Erroflim Alves Cutrim Junior]** — [Erroflim]
- **[Ingrid Dos Santos Cutrim]** — [IngridCutrim]
- **[Marjorie Pereira De Castro]** — [marjoriecstro]
- **[Mylena Lima Soares]** — [MylenaLimaS]

## Repositório

[GitHub — RampVision](https://github.com/MylenaLimaS/RampVision)

---

**RampVision — Tecnologia e computação gráfica como ferramentas de apoio à acessibilidade.**
