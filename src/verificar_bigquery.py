"""Confere a carga no BigQuery: contagem por tabela e o resultado das views.

Uso:
    python src/verificar_bigquery.py --projeto <projeto> --credencial /caminho/chave.json
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent

CONSULTAS = {
    "tabelas": """
        SELECT 'vendas' AS tabela, COUNT(*) AS registros FROM `{p}.{d}.vendas`
        UNION ALL SELECT 'liquidacoes', COUNT(*) FROM `{p}.{d}.liquidacoes`
        UNION ALL SELECT 'taxas', COUNT(*) FROM `{p}.{d}.taxas`
        UNION ALL SELECT 'arquivos', COUNT(*) FROM `{p}.{d}.arquivos`
        UNION ALL SELECT 'rejeicoes', COUNT(*) FROM `{p}.{d}.rejeicoes`
    """,
    "valores": """
        SELECT ROUND(SUM(valor_bruto), 2) AS bruto,
               ROUND(SUM(valor_taxa), 2) AS taxa,
               ROUND(SUM(valor_liquido), 2) AS liquido,
               COUNT(DISTINCT adquirente) AS adquirentes,
               COUNT(DISTINCT modalidade) AS modalidades
        FROM `{p}.{d}.vendas`
    """,
    "conciliacao": """
        SELECT situacao, COUNT(*) AS lotes, ROUND(SUM(valor_liquido), 2) AS valor
        FROM `{p}.{d}.vw_venda_com_liquidacao`
        GROUP BY situacao ORDER BY lotes DESC
    """,
    "excecoes": """
        SELECT tipo, COUNT(*) AS itens, ROUND(SUM(valor), 2) AS valor
        FROM `{p}.{d}.vw_excecoes`
        GROUP BY tipo ORDER BY itens DESC
    """,
    "mdr": """
        SELECT adquirente, modalidade, resumos, base, mdr,
               ROUND(mdr_efetivo * 100, 3) AS mdr_pct
        FROM `{p}.{d}.vw_mdr_por_modalidade`
        ORDER BY adquirente, modalidade
    """,
    "cobertura": """
        SELECT layout, arquivos, linhas, registros_declarados, arquivos_sem_movimento, ultima_data
        FROM `{p}.{d}.vw_cobertura_ingestao`
        ORDER BY linhas DESC
    """,
}


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--projeto", required=True)
    parser.add_argument("--dataset", default="conciliador_etl")
    parser.add_argument("--credencial")
    parser.add_argument("--saida", default=str(RAIZ / "out" / "relatorios" / "bigquery.json"))
    args = parser.parse_args()

    from google.cloud import bigquery
    cliente = bigquery.Client.from_service_account_json(args.credencial, project=args.projeto) \
        if args.credencial else bigquery.Client(project=args.projeto)

    relatorio = {"projeto": args.projeto, "dataset": args.dataset, "resultados": {}}
    for nome, consulta in CONSULTAS.items():
        sql = consulta.format(p=args.projeto, d=args.dataset)
        linhas = [dict(linha) for linha in cliente.query(sql).result()]
        relatorio["resultados"][nome] = linhas
        print(f"\n== {nome}")
        for linha in linhas:
            print("  " + ", ".join(f"{k}={v}" for k, v in linha.items()))

    Path(args.saida).parent.mkdir(parents=True, exist_ok=True)
    Path(args.saida).write_text(json.dumps(relatorio, ensure_ascii=False, indent=2, default=str),
                                encoding="utf-8")
    print(f"\nrelatório em {args.saida}")


if __name__ == "__main__":
    main()
