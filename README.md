# ETL do Conciliador

**Ingestão dos arquivos de adquirente e do extrato bancário: lê cada layout real, normaliza venda, liquidação e taxa num esquema canônico só, confere o que chegou e carrega no BigQuery para o [Conciliador](https://github.com/pablopietro-data/conciliador) conciliar.**

Dashboard: **https://pablopietro-data.github.io/conciliador-etl/**

![Dashboard do ETL](preview.png)

## O problema

O Conciliador sabe conciliar, mas para conciliar ele precisa de dado. Na operação
real esse dado chega em arquivo: o extrato eletrônico que a Rede e a Cielo
mandam todo dia, e o extrato da conta em CNAB 240 que o banco entrega. Cada um
com o seu layout, a sua codificação e a sua forma de identificar a mesma venda.

Sem uma camada de ingestão, o motor de conciliação fica preso a um CSV limpo que
não existe em lugar nenhum.

## O que o pipeline faz

1. **Gerador** (`src/gerar_arquivos.py`): escreve os arquivos nos layouts reais,
   com seed fixa, para o projeto ter dado de teste do tamanho de uma operação
   pequena. Planta defeitos de propósito e registra cada um em
   `data/defeitos_plantados.json`.
2. **Parsers por layout** (`src/parsers/`): um parser para o EEVD da Rede, um
   para o EEFI, um para o extrato da Cielo (arquivos 03 e 04) e um para o CNAB
   240. Cada um lê pela especificação de posições de `src/layouts.py`, a mesma
   que o gerador usa para escrever.
3. **Esquema canônico** (`src/ingerir.py`): venda, liquidação e taxa saem de
   qualquer layout com as mesmas colunas, mais duas tabelas de controle
   (arquivos ingeridos e linhas rejeitadas). Duplicidade de reprocessamento é
   descartada pela chave natural.
4. **Qualidade e carga** (`src/checar_qualidade.py`, `src/carregar_bigquery.py`):
   13 checagens rodam sobre o esquema canônico, e o resultado é validado contra
   `sql/esquema.json` e gravado no formato que o BigQuery carrega.

## Layouts que ele lê

| Arquivo | Layout | O que traz |
| --- | --- | --- |
| `rede_eevd_<pv>_<data>.csv` | Rede EEVD | vendas no débito, campos separados por vírgula, registros 00 a 08 |
| `rede_eefi_<pv>_<data>.txt` | Rede EEFI | extrato financeiro em posição fixa: crédito (034), ajuste (035), trailer (052) |
| `cielo03_<ec>_<data>.txt` | Cielo 015 | captura do dia: header, registro E por venda, trailer |
| `cielo04_<ec>_<data>.txt` | Cielo 015 | liquidação: UR agenda (D), detalhe (E) e trailer |
| `cnab240_<banco>_<data>.ret` | CNAB 240 | extrato de conta: header, lote 033, segmento E por lançamento, trailers |

As posições de cada campo, o que é fiel ao manual e o que é simplificação estão
em [docs/layouts.md](docs/layouts.md), com o link de cada especificação usada.

## Esquema canônico

| Tabela | Grão | De onde vem |
| --- | --- | --- |
| `vendas` | uma venda capturada | EEVD 05, Cielo 03 (E) |
| `liquidacoes` | um crédito ou débito | EEVD 01, EEFI 034, Cielo 04 (D), CNAB 240 (E) |
| `taxas` | um MDR, tarifa, chargeback ou ajuste | EEFI 034 e 035, Cielo E |
| `arquivos` | um arquivo lido | controle de ingestão, com hash e contagem declarada no trailer |
| `rejeicoes` | uma linha que não entrou | motivo e conteúdo cru |

A chave que liga tudo é o lote: o resumo de vendas (RV) da Rede, a UR da Cielo,
e o documento do crédito no extrato bancário (`LIQ<lote>`).

## Como rodar

```bash
python src/gerar_arquivos.py          # escreve out/raw com os arquivos nos layouts
python src/ingerir.py                 # lê os arquivos e grava out/canonico/*.ndjson
python src/checar_qualidade.py        # roda as 13 checagens e o relatório de defeitos
python src/carregar_bigquery.py       # valida contra o esquema e prepara a carga
python src/construir_dashboard.py     # monta o index.html
python -m unittest discover -s tests  # 14 testes
```

Tudo em Python 3.10 e biblioteca padrão, sem dependência para gerar, ingerir e
checar. Só a carga real no BigQuery pede `google-cloud-bigquery`.

## Resultado da execução

Período de 01/10/2026 a 30/11/2026, três lojas, dois adquirentes e duas contas
bancárias.

| Indicador | Valor |
| --- | ---: |
| Arquivos lidos | 1.068 |
| Linhas lidas | 5.730 |
| Vendas capturadas | 804 |
| Liquidações (adquirente e banco) | 1.087 |
| Taxas lançadas | 744 |
| Registros no esquema canônico | 3.708 |
| Linhas rejeitadas | 5 |
| Duplicidades descartadas | 2 |
| Vendas brutas | R$ 977.751,16 |
| Taxas cobradas | R$ 24.847,00 (2,54% do bruto) |
| Créditos no banco | R$ 970.006,20 |
| Débitos no banco | R$ 7.979,40 |
| Divergência por lote | R$ 812,62 em 2 lotes |

As 13 checagens acusam 12 vezes nesta execução, e isso é o esperado: a base foi
gerada com 15 defeitos plantados de propósito. Rodando com `--sem-defeitos`, as
13 passam sem achado, o que é o teste de que as regras não acusam por vício.

## Defeitos plantados

Cada linha é um problema que aparece na operação real. O gerador registra a
chave e o esperado; a coluna da direita mostra o que a ingestão fez com ele.

| Defeito | Como foi plantado | Quem pega |
| --- | --- | --- |
| MDR acima do contrato | taxa 2,19% num lote de débito que o contrato diz 1,69% | `mdr_contrato` |
| Venda sem liquidação | lote capturado no CIELO03 e fora do CIELO04 e do extrato | `venda_sem_liquidacao` |
| Valor líquido divergente | lote creditado R$ 0,02 a menos do que o líquido | `valor_liquidado` |
| Chargeback no repasse | ajuste a débito descontado dentro do crédito do lote | `chargeback_repasse` |
| NSU duplicado | mesmo comprovante reapresentado como reprocessamento | `duplicidade` |
| Data fora do período | venda de 15/12 dentro do arquivo de outubro | `data_fora_periodo` |
| Pix com bandeira | Pix com bandeira Visa no registro E | `pix_com_bandeira` |
| Liquidação sem venda | crédito de R$ 4.875,30 sem lote no adquirente | `liquidacao_orfa` |
| Saldo encadeado quebrado | saldo inicial do dia não fecha com o final do anterior | `saldo_encadeado` |
| Linha truncada | registro de detalhe com 235 posições em vez de 240 | `rejeicoes` |
| Caractere de controle | byte 0x07 no nome da empresa do CNAB | `rejeicoes` |
| Valor não numérico | `1A23400000000` no valor bruto de um registro E | `rejeicoes` |
| Registro desconhecido | linha com tipo `X` no meio de um arquivo da Cielo | `rejeicoes` |
| Contagem do trailer errada | trailer declara um registro a mais do que o arquivo tem | `trailer_contagem` |
| Arquivo sem movimento | extrato de domingo sai só com header e trailer | `status = sem_movimento` |

Resultado: **15 de 15 encontrados**, sem exceção.

## Carga no BigQuery

O destino é o BigQuery Sandbox: dá para usar sem cartão, com 1 TB de consulta
por mês e 10 GB de armazenamento. As limitações que valem para este projeto:

- tabela do Sandbox expira em 60 dias, então o DDL já cria o dataset com
  `default_table_expiration_days = 60`;
- não há DML (sem `INSERT`, `UPDATE` ou `DELETE`): a atualização é sempre carga
  completa com `WRITE_TRUNCATE`, que é o que o pipeline faz;
- carga a partir de arquivo local tem limite de tamanho, e por isso a execução
  do projeto cabe em 1,7 MB de NDJSON.

```bash
# modo local: valida contra sql/esquema.json e grava out/carga/
python src/carregar_bigquery.py

# carga real, com a conta Google autenticada
python src/carregar_bigquery.py --destino bigquery --projeto <projeto> --dataset conciliador_etl
```

O modo local grava o NDJSON exatamente no formato que o `bq load` recebe, mais
`out/carga/ddl.sql` e `out/carga/comandos_bq.sh`. O DDL está versionado em
`sql/ddl_bigquery.sql` e as views que o Conciliador lê estão em
`sql/views_conciliador.sql`.

**Estado da carga real:** a carga rodou no projeto `conciliador-etl`, dataset
`conciliador_etl` (região `US`, expiração de 60 dias), em 30/12/2026, com a
conta Google do projeto autenticada no Cloud Shell. Conferido no console logo
depois: 5 tabelas e 5 views no dataset, com as mesmas contagens do modo local
(vendas 804, liquidações 1.087, taxas 744, arquivos 1.068, rejeições 5). A
`vw_venda_com_liquidacao` apurou 532 lotes conciliados, 2 que não caíram no
banco, 2 com valor divergente e 1 sem liquidação.

Para repetir a carga do zero, na conta do projeto:

```bash
python src/carregar_bigquery.py --destino bigquery --projeto <projeto> --dataset conciliador_etl
bq query --use_legacy_sql=false < sql/views_conciliador.sql
python src/verificar_bigquery.py --projeto <projeto>
```

Sem `--credencial`, os dois scripts usam a autenticação que já está no ambiente
(application default credentials, como no Cloud Shell). Com `--credencial`, usam
a chave JSON de uma conta de serviço.

## O que ainda falta

- Carga incremental: hoje toda execução é carga completa com `WRITE_TRUNCATE`,
  o que serve para o volume sintético e não para histórico grande.
- EEVC e EESA da Rede, para a Rede entrar também no crédito e no saldo em aberto.
- Getnet no extrato eletrônico, para o ETL cobrir os três adquirentes que o
  Conciliador já conhece.
- Open Finance e API de conciliação como fonte alternativa ao arquivo.
- Agendamento diário: hoje o pipeline roda por comando, não por orquestração.

## Dados sintéticos

Nada aqui é dado real. Vendas, taxas, liquidações, saldos, cartões, NSUs e nomes
de estabelecimento são inventados por `src/gerar_arquivos.py`, com seed
`20261230`: rodar de novo produz exatamente os mesmos arquivos. Os formatos são
os reais, os números não.

O projeto é de estudo e portfólio. O que ele demonstra é a camada de ingestão:
ler layout posicional de verdade, normalizar, recusar o que não cabe, conferir o
que chegou e entregar tabela pronta para consulta.
