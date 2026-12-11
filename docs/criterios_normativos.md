# Critérios normativos implementados

## Situação da norma

- Norma de referência: **ABNT NBR 9050:2020** (4ª edição, publicada em 03/08/2020, com
  versão corrigida que incorpora a Errata 1 de janeiro de 2021).
- O histórico da norma registra uma "confirmação" publicada em 12/2025, ou seja, a edição
  de 2020 continuava válida, sem nova edição, na data da pesquisa (dezembro de 2026).
- O texto oficial é vendido pela ABNT. Os valores abaixo foram conferidos em **fontes
  secundárias** que reproduzem a norma (lista no final). **Antes de usar em projeto real ou
  citar no artigo como transcrição, confira no texto oficial** (bibliotecas universitárias
  costumam ter acesso pelo portal da ABNT/Target).

## O que o sistema verifica

| Critério | Valor implementado | Item citado | Onde no código |
|---|---|---|---|
| Fórmula da inclinação | i = h × 100 / c | 6.6.2.1 | `calculos/inclinacao.py` |
| Superfície considerada rampa | i ≥ 5% | 6.3.3 | `classificar_inclinacao()` |
| Tabela 4, linha 1 | i = 5,00% (1:20); desnível máx. 1,50 m por segmento; sem limite de segmentos | 6.6.2.1 | `FAIXAS_TABELA_4` |
| Tabela 4, linha 2 | 5,00% < i ≤ 6,25% (1:16); 1,00 m; sem limite | 6.6.2.1 | `FAIXAS_TABELA_4` |
| Tabela 4, linha 3 | 6,25% < i ≤ 8,33% (1:12); 0,80 m; máx. 15 segmentos | 6.6.2.1 | `FAIXAS_TABELA_4` |
| Tabela 5 (só reformas, esgotadas as soluções da Tabela 4) | 8,33% < i ≤ 10,00% (1:10); 0,20 m; máx. 4 segmentos | Tabela 5 | `FAIXAS_TABELA_5` |
| Tabela 5 (só reformas) | 10,00% < i ≤ 12,50% (1:8); 0,075 m; máx. 1 segmento | Tabela 5 | `FAIXAS_TABELA_5` |
| Patamares | mínimo 1,20 m no sentido do percurso (início, término e intermediários) | 6.6.4 | `PATAMAR_MIN_CM` |
| Largura | mínimo admissível 1,20 m; recomendável 1,50 m (dimensionar conforme o fluxo) | 6.6.2.5 | `avaliar_largura()` |
| Largura em edificação existente | 0,90 m quando a largura usual for impraticável, com segmentos de até 4,00 m | 6.6.2.7 | `avaliar_largura()` |
| Desníveis pequenos | até 5 mm: sem tratamento; de 5 mm a 20 mm: inclinação máx. 1:2 (50%) | 6.3.4.1 | `avaliar_desnivel_pequeno()` |

## Decisões de implementação (não vêm da norma)

1. **Frações exatas.** Os limites são guardados como 100/20, 100/16, 100/12, 100/10 e 100/8.
   Assim, uma rampa exatamente 1:12 (8,333…%) não é reprovada por ser "maior que 8,33".
2. **Segmentos iguais.** Quando o desnível excede o máximo por segmento, ele é dividido em
   *n* segmentos iguais (`n = ⌈h / h_max⌉`), com um patamar de 1,20 m entre eles. O
   comprimento necessário é `n × c_segmento + (n − 1) × 120 cm`.
3. **Escolha automática.** A opção "Automática" testa cada faixa admitida no contexto com a
   inclinação máxima da faixa e escolhe a de **menor comprimento total** (patamares
   incluídos). Em caso de empate, prefere a mais suave. O usuário pode fixar outra
   inclinação de referência.
4. **Patamar de início.** O espaço disponível é comparado com o comprimento da rampa mais os
   patamares intermediários. O patamar de início (1,20 m) é verificado à parte, como
   "ATENÇÃO", porque pode estar fora do trecho medido pelo usuário (desde que não invada a
   circulação adjacente). O patamar de término normalmente é o próprio piso superior e não é
   medido pelo sistema.
5. **Segmentos de até 4,00 m (largura reduzida).** Verificado pela projeção horizontal do
   segmento. Se o professor ou a norma indicarem outra interpretação (comprimento
   inclinado), basta trocar a comparação em `avaliar_largura()`.
6. **Rampa reta.** O sistema considera um único lance reto. Rampas em L ou U aparecem apenas
   como sugestão.
7. **Limites de digitação** (10 m de altura, 200 m de comprimento, 20 m de largura) servem só
   para barrar erros de digitação; não são critérios normativos.

## O que NÃO é verificado

Corrimãos, guarda-corpos e guias de balizamento, inclinação transversal (máx. 2% interna e
3% externa), revestimento do piso, sinalização visual e tátil, patamares em mudança de
direção, áreas de manobra, continuidade da rota acessível, drenagem e estrutura. Esses itens
aparecem na tela como "Não avaliado pelo sistema". **O RampVision não certifica
acessibilidade.**

## Fontes consultadas (dezembro de 2026)

- Sienge – *Como projetar e calcular uma rampa* (fórmula, Tabelas 4 e 5, larguras, patamares,
  0,90 m com segmentos de 4 m): https://sienge.com.br/blog/como-projetar-e-calcular-uma-rampa/
- Sienge – *Acessibilidade na construção* (versão vigente 2020 com errata de 2021):
  https://sienge.com.br/blog/acessibilidade-na-construcao-regras-para-edificios/
- Normas.com.br – histórico da ABNT NBR 9050 (edições, errata e confirmação 12/2025):
  https://normas.com.br/visualizar/abnt-nbr-nm/5807/abnt-nbr9050-acessibilidade-a-edificacoes-mobiliario-espacos-e-equipamentos-urbanos
- Transferegov – Anexo I da IN 02 (lista de verificação com 6.6.2.1 e 6.6.4):
  https://www.gov.br/transferegov/pt-br/legislacao/arquivos/anexo_i_in02_acessibilidade_atualizado-pela-in-18-de-2023p.pdf
- SUDECO – modelo de declaração de conformidade (largura mínima 1,20 m, item 6.6.2.5):
  https://www.gov.br/sudeco/pt-br/acesso-a-informacao/convenios-e-transferencias/sou-convenente-quero-executar-um-convenio-ou-outro-instrumento/modelos-de-declaracoes/DeclaraodeAcessibilidaderevJunho23.docx
- AGU – laudos de acessibilidade conforme NBR 9050:2020 (6.3.3 e 6.3.4.1):
  https://www.gov.br/agu/pt-br/acesso-a-informacao/acoeseprogramas/acessbilidade-nas-edificacoes-da-agu/pr-laudo-cascavel-psf_psu-pdf.pdf
- Prefeitura de Belo Horizonte – cartilha de acessibilidade (item 6.6.2.7, edificações existentes):
  https://prefeitura.pbh.gov.br/sites/default/files/estrutura-de-governo/politica-urbana/Cartilha-Acessibilidade%20(2).pdf

Observação: a numeração exata de alguns itens (principalmente o item da Tabela 5 e o 6.6.2.7)
veio de fontes secundárias e deve ser confirmada no texto oficial antes da versão final do
artigo.
