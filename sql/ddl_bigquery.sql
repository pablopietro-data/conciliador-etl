-- Gerado a partir de sql/esquema.json
CREATE SCHEMA IF NOT EXISTS `conciliador-etl.conciliador_etl`
OPTIONS (location = 'US', description = 'Camada canônica do ETL do Conciliador',
         default_table_expiration_days = 60);

-- Uma linha por venda capturada no extrato do adquirente.
CREATE TABLE IF NOT EXISTS `conciliador-etl.conciliador_etl.vendas` (
  fonte STRING,
  layout STRING,
  arquivo STRING,
  linha INT64,
  adquirente STRING,
  estabelecimento STRING,
  pv STRING,
  nsu STRING,
  autorizacao STRING,
  tid STRING,
  cartao_final STRING,
  bin_cartao STRING,
  data_venda DATE,
  hora_venda STRING,
  data_prevista DATE,
  data_liquidacao DATE,
  modalidade STRING,
  parcelas INT64,
  bandeira STRING,
  valor_bruto NUMERIC,
  valor_taxa NUMERIC,
  valor_liquido NUMERIC,
  taxa_pct NUMERIC,
  status STRING,
  resumo STRING,
  lote STRING,
  chave STRING
)
PARTITION BY data_venda
CLUSTER BY adquirente, modalidade
;

-- Crédito e débito de adquirente e de banco, no mesmo formato.
CREATE TABLE IF NOT EXISTS `conciliador-etl.conciliador_etl.liquidacoes` (
  fonte STRING,
  layout STRING,
  arquivo STRING,
  linha INT64,
  adquirente STRING,
  banco STRING,
  agencia STRING,
  conta STRING,
  estabelecimento STRING,
  pv STRING,
  documento STRING,
  resumo STRING,
  data_lancamento DATE,
  data_movimento DATE,
  valor NUMERIC,
  tipo STRING,
  historico STRING,
  nsu_ref STRING,
  saldo_apos NUMERIC,
  chave STRING
)
PARTITION BY data_lancamento
CLUSTER BY fonte, banco
;

-- MDR, tarifa, chargeback e ajuste lançados pelo adquirente.
CREATE TABLE IF NOT EXISTS `conciliador-etl.conciliador_etl.taxas` (
  fonte STRING,
  layout STRING,
  arquivo STRING,
  linha INT64,
  adquirente STRING,
  estabelecimento STRING,
  pv STRING,
  modalidade STRING,
  bandeira STRING,
  tipo STRING,
  data_referencia DATE,
  valor NUMERIC,
  pct NUMERIC,
  base NUMERIC,
  motivo STRING,
  nsu_ref STRING,
  resumo STRING,
  chave STRING
)
PARTITION BY data_referencia
CLUSTER BY adquirente, tipo
;

-- Controle de ingestão: um registro por arquivo lido.
CREATE TABLE IF NOT EXISTS `conciliador-etl.conciliador_etl.arquivos` (
  arquivo STRING,
  layout STRING,
  adquirente STRING,
  banco STRING,
  conta STRING,
  data_referencia DATE,
  bytes INT64,
  linhas INT64,
  registros_declarados INT64,
  registros_detalhe INT64,
  valor_declarado NUMERIC,
  saldo_inicial NUMERIC,
  saldo_final NUMERIC,
  hash_sha256 STRING,
  status STRING
)
PARTITION BY data_referencia
CLUSTER BY layout
;

-- Linha que não entrou: arquivo, linha, motivo e o conteúdo cru.
CREATE TABLE IF NOT EXISTS `conciliador-etl.conciliador_etl.rejeicoes` (
  arquivo STRING,
  layout STRING,
  linha INT64,
  tipo_registro STRING,
  motivo STRING,
  conteudo STRING,
  chave STRING
)
CLUSTER BY layout
;
