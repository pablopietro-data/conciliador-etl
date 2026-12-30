"""Carga do esquema canônico no BigQuery (ou em disco, em modo local).

Modo local (padrão): valida cada registro contra o esquema, grava o NDJSON que o
`bq load` recebe, gera o DDL e o script com os comandos de carga. É o que roda
sem credencial e o que os testes usam.

Modo bigquery: cria o dataset e carrega tabela por tabela com
`load_table_from_file`. Precisa da biblioteca google-cloud-bigquery e de uma
credencial da conta Google (conta de serviço ou application default).

Uso:
    python src/carregar_bigquery.py
    python src/carregar_bigquery.py --destino bigquery --projeto meu-projeto
"""

from __future__ import annotations

import argparse
import json
import sys
from decimal import Decimal
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
ESQUEMA = RAIZ / "sql" / "esquema.json"
TIPOS = {"STRING", "INT64", "NUMERIC", "DATE", "TIMESTAMP"}


def ler_esquema() -> dict:
    return json.loads(ESQUEMA.read_text(encoding="utf-8"))


def ddl(esquema: dict, projeto: str, dataset: str) -> str:
    linhas = [f"-- Gerado a partir de sql/esquema.json", f"CREATE SCHEMA IF NOT EXISTS `{projeto}.{dataset}`",
              "OPTIONS (location = 'US', description = 'Camada canônica do ETL do Conciliador',",
              "         default_table_expiration_days = 60);", ""]
    for nome, tabela in esquema["tabelas"].items():
        linhas.append(f"-- {tabela['descricao']}")
        linhas.append(f"CREATE TABLE IF NOT EXISTS `{projeto}.{dataset}.{nome}` (")
        campos = []
        for campo, tipo in tabela["campos"]:
            assert tipo in TIPOS, f"tipo desconhecido: {tipo}"
            campos.append(f"  {campo} {tipo}")
        linhas.append(",\n".join(campos))
        linhas.append(")")
        opcoes = []
        if tabela.get("particao"):
            opcoes.append(f"PARTITION BY {tabela['particao']}")
        if tabela.get("cluster"):
            opcoes.append("CLUSTER BY " + ", ".join(tabela["cluster"]))
        if opcoes:
            linhas.append("\n".join(opcoes))
        linhas.append(";")
        linhas.append("")
    return "\n".join(linhas)


def projetar(registro: dict, campos) -> dict:
    """Mantém só as colunas do esquema, convertendo Decimal para número."""
    saida = {}
    for campo, tipo in campos:
        valor = registro.get(campo)
        if isinstance(valor, Decimal):
            valor = float(valor)
        if tipo == "NUMERIC" and valor is not None:
            valor = round(float(valor), 2)
        if tipo == "INT64" and valor is not None:
            valor = int(valor)
        if tipo in ("DATE", "TIMESTAMP") and valor is not None:
            valor = str(valor)[:10]
        saida[campo] = valor
    return saida


def validar(registros, campos) -> list[str]:
    problemas = []
    obrigatorios = [c for c, _ in campos if c in ("chave", "layout", "arquivo")]
    for indice, registro in enumerate(registros):
        for campo in obrigatorios:
            if not registro.get(campo):
                problemas.append(f"registro {indice}: campo obrigatório vazio ({campo})")
        for campo, tipo in campos:
            valor = registro.get(campo)
            if valor is None:
                continue
            if tipo == "INT64" and not isinstance(valor, (int, float)):
                problemas.append(f"registro {indice}: {campo} não é inteiro ({valor!r})")
            if tipo == "NUMERIC":
                try:
                    float(valor)
                except (TypeError, ValueError):
                    problemas.append(f"registro {indice}: {campo} não é numérico ({valor!r})")
        if len(problemas) > 20:
            break
    return problemas


def carga_local(base: Path, esquema: dict, projeto: str, dataset: str) -> dict:
    destino = base / "carga"
    destino.mkdir(parents=True, exist_ok=True)
    relatorio = {"modo": "local", "projeto": projeto, "dataset": dataset, "tabelas": {}}
    comandos = ["#!/usr/bin/env bash",
                "# Carga no BigQuery Sandbox, tabela por tabela.",
                f"PROJETO={projeto}", f"DATASET={dataset}", "",
                'bq mk --location=US --default_table_expiration=5184000 "${PROJETO}:${DATASET}" || true',
                'bq query --use_legacy_sql=false < "$(dirname "$0")/ddl.sql"', ""]

    for nome, tabela in esquema["tabelas"].items():
        origem = base / "canonico" / f"{nome}.ndjson"
        registros = [json.loads(l) for l in origem.read_text(encoding="utf-8").splitlines() if l.strip()]
        problemas = validar(registros, tabela["campos"])
        proj = [projetar(r, tabela["campos"]) for r in registros]
        saida = destino / f"{nome}.ndjson"
        with open(saida, "w", encoding="utf-8") as arquivo:
            for registro in proj:
                arquivo.write(json.dumps(registro, ensure_ascii=False) + "\n")
        relatorio["tabelas"][nome] = {
            "registros": len(proj), "bytes": saida.stat().st_size,
            "colunas": len(tabela["campos"]), "problemas": problemas[:20],
            "particao": tabela.get("particao"), "cluster": tabela.get("cluster", []),
        }
        comandos.append(
            f'bq load --source_format=NEWLINE_DELIMITED_JSON --replace '
            f'"${{PROJETO}}:${{DATASET}}.{nome}" "$(dirname "$0")/{nome}.ndjson"')

    (destino / "ddl.sql").write_text(ddl(esquema, projeto, dataset), encoding="utf-8")
    (destino / "comandos_bq.sh").write_text("\n".join(comandos) + "\n", encoding="utf-8")
    relatorio["total_registros"] = sum(t["registros"] for t in relatorio["tabelas"].values())
    relatorio["total_bytes"] = sum(t["bytes"] for t in relatorio["tabelas"].values())
    return relatorio


def carga_bigquery(base: Path, esquema: dict, projeto: str, dataset: str,
                   credencial: str | None = None) -> dict:
    try:
        from google.cloud import bigquery
    except ImportError:
        raise SystemExit(
            "google-cloud-bigquery não está instalado. Rode `pip install google-cloud-bigquery` "
            "e autentique com `gcloud auth application-default login`, ou use --destino local.")

    cliente = (bigquery.Client.from_service_account_json(credencial, project=projeto)
               if credencial else bigquery.Client(project=projeto))
    destino = f"{projeto}.{dataset}"
    try:
        cliente.get_dataset(destino)
    except Exception:
        ds = bigquery.Dataset(destino)
        ds.location = "US"
        ds.default_table_expiration_ms = 60 * 24 * 3600 * 1000
        cliente.create_dataset(ds, exists_ok=True)

    relatorio = {"modo": "bigquery", "projeto": projeto, "dataset": dataset, "tabelas": {}}
    for nome, tabela in esquema["tabelas"].items():
        arquivo = base / "carga" / f"{nome}.ndjson"
        schema = [bigquery.SchemaField(campo, tipo) for campo, tipo in tabela["campos"]]
        config = bigquery.LoadJobConfig(
            source_format=bigquery.SourceFormat.NEWLINE_DELIMITED_JSON,
            schema=schema, write_disposition=bigquery.WriteDisposition.WRITE_TRUNCATE)
        with open(arquivo, "rb") as origem:
            job = cliente.load_table_from_file(origem, f"{destino}.{nome}", job_config=config)
        job.result()
        tabela_bq = cliente.get_table(f"{destino}.{nome}")
        relatorio["tabelas"][nome] = {"registros": tabela_bq.num_rows,
                                      "bytes": tabela_bq.num_bytes,
                                      "job": job.job_id}
    return relatorio


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--destino", choices=["local", "bigquery"], default="local")
    parser.add_argument("--base", default=str(RAIZ / "out"))
    parser.add_argument("--projeto", default="conciliador-etl")
    parser.add_argument("--dataset", default=None)
    parser.add_argument("--credencial", help="caminho da chave JSON da conta de serviço")
    args = parser.parse_args()

    esquema = ler_esquema()
    dataset = args.dataset or esquema["dataset"]
    base = Path(args.base)
    if args.destino == "local":
        relatorio = carga_local(base, esquema, args.projeto, dataset)
    else:
        relatorio = carga_bigquery(base, esquema, args.projeto, dataset, args.credencial)

    (base / "relatorios").mkdir(parents=True, exist_ok=True)
    (base / "relatorios" / "carga.json").write_text(
        json.dumps(relatorio, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps({k: v for k, v in relatorio.items() if k != "tabelas"}, ensure_ascii=False, indent=2))
    for nome, info in relatorio["tabelas"].items():
        print(f"  {nome}: {info['registros']} registros, {info['bytes']} bytes")


if __name__ == "__main__":
    main()
