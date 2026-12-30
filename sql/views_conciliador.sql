-- Views que o Conciliador lê no BigQuery.
-- Rodar depois do DDL e da carga:
--   bq query --use_legacy_sql=false < sql/views_conciliador.sql
--
-- A ideia é a mesma do motor local: a venda sai do extrato de captura, o
-- crédito do extrato financeiro do adquirente e o caixa do extrato bancário.
-- Aqui a junção é por lote (o resumo de vendas que o adquirente usa nos dois
-- arquivos), que o ETL normalizou na coluna `resumo`.

CREATE OR REPLACE VIEW `conciliador_etl.vw_venda_com_liquidacao` AS
WITH creditos AS (
  SELECT resumo,
         SUM(IF(fonte = 'banco', valor, 0))    AS creditado_no_banco,
         SUM(IF(fonte <> 'banco', valor, 0))   AS creditado_pelo_adquirente
  FROM `conciliador_etl.liquidacoes`
  WHERE tipo = 'credito' AND resumo <> ''
  GROUP BY resumo
)
SELECT v.adquirente,
       v.estabelecimento,
       v.modalidade,
       v.data_venda,
       v.lote,
       COUNT(*)                     AS vendas,
       SUM(v.valor_bruto)           AS valor_bruto,
       SUM(v.valor_taxa)            AS valor_taxa,
       SUM(v.valor_liquido)         AS valor_liquido,
       ANY_VALUE(c.creditado_pelo_adquirente) AS creditado_pelo_adquirente,
       ANY_VALUE(c.creditado_no_banco)        AS creditado_no_banco,
       CASE
         WHEN c.resumo IS NULL THEN 'sem_liquidacao'
         WHEN c.creditado_no_banco = 0 THEN 'nao_caiu_no_banco'
         WHEN ABS(c.creditado_no_banco - c.creditado_pelo_adquirente) > 0.005 THEN 'valor_divergente'
         ELSE 'conciliado'
       END                          AS situacao
FROM `conciliador_etl.vendas` v
LEFT JOIN creditos c ON c.resumo = v.lote
GROUP BY v.adquirente, v.estabelecimento, v.modalidade, v.data_venda, v.lote,
         c.resumo, c.creditado_no_banco, c.creditado_pelo_adquirente;

CREATE OR REPLACE VIEW `conciliador_etl.vw_mdr_por_modalidade` AS
SELECT adquirente,
       modalidade,
       COUNT(*)                       AS resumos,
       SUM(base)                      AS base,
       SUM(valor)                     AS mdr,
       SAFE_DIVIDE(SUM(valor), SUM(base)) AS mdr_efetivo
FROM `conciliador_etl.taxas`
WHERE tipo = 'mdr'
GROUP BY adquirente, modalidade;

CREATE OR REPLACE VIEW `conciliador_etl.vw_caixa_por_dia` AS
SELECT data_lancamento,
       banco,
       SUM(IF(tipo = 'credito', valor, 0))  AS creditos,
       SUM(IF(tipo = 'debito', valor, 0))   AS debitos,
       SUM(IF(tipo = 'credito', valor, -valor)) AS liquido
FROM `conciliador_etl.liquidacoes`
WHERE fonte = 'banco'
GROUP BY data_lancamento, banco;

CREATE OR REPLACE VIEW `conciliador_etl.vw_excecoes` AS
SELECT 'venda_sem_liquidacao' AS tipo, adquirente, estabelecimento, lote AS referencia,
       valor_liquido AS valor, data_venda AS data
FROM `conciliador_etl.vw_venda_com_liquidacao`
WHERE situacao = 'sem_liquidacao'
UNION ALL
SELECT 'lancamento_orfa', l.adquirente, l.estabelecimento, l.resumo, l.valor, l.data_lancamento
FROM `conciliador_etl.liquidacoes` l
WHERE l.tipo = 'credito' AND l.resumo <> ''
  AND NOT EXISTS (SELECT 1 FROM `conciliador_etl.vendas` v WHERE v.lote = l.resumo)
UNION ALL
SELECT 'valor_divergente', adquirente, estabelecimento, lote,
       creditado_no_banco - creditado_pelo_adquirente, data_venda
FROM `conciliador_etl.vw_venda_com_liquidacao`
WHERE situacao = 'valor_divergente'
UNION ALL
SELECT 'chargeback_no_repasse', adquirente, estabelecimento, resumo, valor, data_referencia
FROM `conciliador_etl.taxas`
WHERE tipo = 'chargeback'
UNION ALL
SELECT 'pix_com_bandeira', adquirente, estabelecimento, nsu, valor_liquido, data_venda
FROM `conciliador_etl.vendas`
WHERE modalidade = 'pix' AND bandeira <> '';

CREATE OR REPLACE VIEW `conciliador_etl.vw_cobertura_ingestao` AS
SELECT layout,
       COUNT(*)                                     AS arquivos,
       SUM(linhas)                                  AS linhas,
       SUM(registros_declarados)                    AS registros_declarados,
       COUNTIF(status = 'sem_movimento')            AS arquivos_sem_movimento,
       MAX(data_referencia)                         AS ultima_data
FROM `conciliador_etl.arquivos`
GROUP BY layout;
