# Layouts dos arquivos

O gerador escreve os arquivos nas posições que o manual de cada adquirente e o
padrão FEBRABAN publicam. O parser lê pela mesma especificação, que fica em
`src/layouts.py`: se uma posição muda lá, muda dos dois lados.

## Fontes

| Layout | Documento |
| --- | --- |
| Rede EEVD (vendas débito) | Extrato Eletrônico – Vendas Débito, especificação técnica: <https://teksystem.com.br/tekwiki/images/6/6d/UseRede_-_Vendas_a_D%C3%A9bito.pdf> |
| Rede EEFI (financeiro) | Extrato Eletrônico – Financeiro: <https://teksystem.com.br/tekwiki/images/3/3e/UseRede_-_Extrato_Financeiro.pdf> |
| Rede (índice dos manuais) | <https://www.userede.com.br/atendimento/documentos> |
| Cielo Extrato Eletrônico 015 | <https://docs.cielo.com.br/extrato-webview/docs/tipos-de-registro-e-estrutura> |
| CNAB 240 | Layout Padrão FEBRABAN 240 posições: <https://cmsarquivos.febraban.org.br/Arquivos/documentos/PDF/Layout%20padrao%20CNAB240%20V%2011_0%20-%202026_09_11.pdf> |
| CNAB 240 – extrato para conciliação | Manual de exportação de extrato em CNAB 240 (segmento E, layout de lote 033): <https://central.ajuda.asaas.com/hc/pt-br/article_attachments/57648098859803> |

## Rede EEVD

Arquivo de movimentação diária de cartões de débito, com os campos separados
por vírgula e cada campo com o tamanho que o manual define.

| Registro | O que traz | Vira no esquema canônico |
| --- | --- | --- |
| 00 | cabeçalho do arquivo | metadados do arquivo |
| 01 | resumo de vendas (RV), com data de crédito e valor líquido | resumo de vendas (não é liquidação: o crédito entra pelo EEFI) |
| 02 | total do ponto de venda | conferência |
| 03 | total da matriz | conferência |
| 04 | total do arquivo, com a quantidade de registros | conferência |
| 05 | comprovante de venda: valor bruto, desconto, líquido, cartão, NSU, data do crédito | venda |
| 08 | desagendamento de venda pré-datada | taxa/ajuste |

Exemplo de comprovante (dados sintéticos):

```
05,012345678,001000234,01102026,0000000000012345,0000000000002086,0000000000010259,401234****1234,V,000000103439,02102026,01,193012,TERM0001,01,00000,0000000000012345,0000000000000000,V
```

## Rede EEFI

Extrato financeiro em posições fixas, cada tipo de registro com o seu
tamanho: 030 com 125 posições, 032 com 34, 034 com 140, 035 com 300 e 052 com
100.

| Registro | O que traz | Vira no esquema canônico |
| --- | --- | --- |
| 030 | cabeçalho do arquivo | metadados |
| 032 | cabeçalho de matriz | metadados |
| 034 | ordem de crédito: PV, documento, data do lançamento, valor, banco/agência/conta, RV, valor bruto do RV, valor da taxa | liquidação + taxa (MDR) |
| 035 | ajuste Net e desagendamento, com motivo, cartão, NSU e valor | taxa (chargeback/ajuste) |
| 052 | trailer com quantidade de registros e valor total dos créditos | conferência |

O `034` é o que fecha a conta da Rede: o valor dele é o que o adquirente diz
que vai depositar. O que cai de fato vem do extrato bancário, e a diferença
entre os dois é uma das checagens.

## Cielo Extrato Eletrônico 015

Registro identificado pela primeira posição da linha.

| Registro | O que traz | Vira no esquema canônico |
| --- | --- | --- |
| 0 | cabeçalho, com estabelecimento matriz, período e a opção de extrato (03 captura, 04 liquidação) | metadados |
| E | detalhe do lançamento: bandeira, tipo de liquidação, parcela, autorização, NSU, cartão, MDR, valores bruto/líquido, datas, lote | venda (no arquivo 03) e detalhe da UR (no arquivo 04) |
| D | UR agenda, com valor bruto, taxa, líquido, banco, agência, conta e a chave UR | liquidação |
| 9 | trailer com quantidade de registros e somas | conferência |

O arquivo 03 é a captura do dia; o 04 é o que foi pago. O ETL lê venda do 03 e
liquidação do 04 para não contar a mesma venda duas vezes.

## CNAB 240 – extrato de conta corrente para conciliação

Arquivo de 240 posições por registro, layout de arquivo 103 e de lote 033.

| Registro | O que traz |
| --- | --- |
| 0 | header de arquivo: banco, empresa, conta, data de geração |
| 1 | header de lote: serviço 04 (extrato), saldo inicial e data do saldo |
| 3E | detalhe: data contábil, data do lançamento, valor, C/D, categoria, histórico, documento |
| 5 | trailer de lote: saldo final, quantidade de registros, soma de débitos e de créditos |
| 9 | trailer de arquivo: quantidade de lotes e de registros |

O documento do crédito carrega o lote do adquirente (`LIQ1000234`), que é o que
liga o extrato bancário ao resumo de vendas. O histórico (`CREDITO REDE`,
`CREDITO CIELO`) é o que permite atribuir o crédito ao adquirente.

## O que é fiel ao manual e o que é simplificação

Fiel:

- posições, tamanhos e tipos de campo dos registros usados;
- a estrutura de cada arquivo (header, detalhe, trailer) e a regra de
  alinhamento (numérico à direita com zero, alfanumérico à esquerda com branco);
- o encadeamento entre os arquivos: venda no extrato de captura, resumo de
  vendas no extrato financeiro, crédito no extrato bancário;
- o arquivo CNAB com 240 posições, CRLF e apenas ASCII.

Simplificação declarada:

- o EEVC (vendas crédito) e o EESA (saldos em aberto) da Rede não são gerados.
  Por isso a Rede entra só com cartão de débito, que é o que o EEVD cobre;
- os códigos de bandeira da Cielo usados no exemplo (001, 002, 005, 006) seguem
  a numeração usual do manual, sem reproduzir a tabela III inteira;
- a chave UR da Cielo é montada como `estabelecimento|modalidade|data|lote`
  para ficar legível; no arquivo real ela é uma chave interna do adquirente;
- o CSV da Rede é escrito com os campos preenchidos até o tamanho máximo que o
  manual declara, que é como os arquivos chegam na prática;
- datas, valores, cartões, NSUs e nomes são inventados por script, com seed
  fixa. Não há dado de cliente real em nenhum arquivo do repositório.
