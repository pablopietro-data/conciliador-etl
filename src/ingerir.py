"""Ingestão: lê os arquivos brutos, aplica o parser de cada layout e grava o
esquema canônico em NDJSON.

O que o pipeline faz, em ordem:
  1. varre out/raw e identifica o layout pelo conteúdo do arquivo;
  2. chama o parser do layout, que devolve venda, liquidação e taxa;
  3. descarta duplicidade pela chave natural (reprocessamento do adquirente);
  4. grava out/canonico/*.ndjson, uma linha JSON por registro;
  5. registra arquivos ingeridos, rejeições e o resumo em out/relatorios.

Uso: python src/ingerir.py
"""

from __future__ import annotations

import argparse
import hashlib
import json
import sys
from datetime import date
from decimal import Decimal
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from parsers import PARSERS
from parsers.base import detectar_layout, ler_arquivo, montar_arquivo, montar_rejeicao

RAIZ = Path(__file__).resolve().parent.parent


def _serializavel(valor):
    if isinstance(valor, Decimal):
        return float(valor)
    if isinstance(valor, date):
        return valor.isoformat()
    return valor


def _grava_ndjson(caminho: Path, registros: list[dict]):
    caminho.parent.mkdir(parents=True, exist_ok=True)
    with open(caminho, "w", encoding="utf-8") as arquivo:
        for registro in registros:
            linha = {k: _serializavel(v) for k, v in registro.items()}
            arquivo.write(json.dumps(linha, ensure_ascii=False) + "\n")


def ingerir(origem: Path, destino: Path):
    arquivos = sorted(p for p in origem.rglob("*") if p.is_file() and not p.name.startswith("_"))

    vendas, liquidacoes, taxas = [], [], []
    arquivos_meta, rejeicoes, duplicados = [], [], []
    vistos = {"venda": set(), "liquidacao": set(), "taxa": set()}
    por_layout = {}

    for caminho in arquivos:
        linhas, tamanho = ler_arquivo(caminho)
        nome = caminho.name
        layout = detectar_layout(nome, linhas[0] if linhas else "")
        if layout == "desconhecido":
            arquivos_meta.append(montar_arquivo(
                arquivo=nome, layout=layout, bytes=tamanho, linhas=len(linhas),
                status="layout_desconhecido"))
            rejeicoes.append(montar_rejeicao(nome, layout, 1,
                                             "nenhum layout conhecido reconheceu o arquivo",
                                             linhas[0] if linhas else ""))
            continue

        resultado = PARSERS[layout](nome, linhas, tamanho)
        resultado["arquivo"]["hash_sha256"] = hashlib.sha256(caminho.read_bytes()).hexdigest()
        arquivos_meta.append(resultado["arquivo"])
        rejeicoes.extend(resultado["rejeicoes"])

        resumo = por_layout.setdefault(layout, {"arquivos": 0, "linhas": 0, "vendas": 0,
                                                "liquidacoes": 0, "taxas": 0, "rejeicoes": 0})
        resumo["arquivos"] += 1
        resumo["linhas"] += len(linhas)
        resumo["rejeicoes"] += len(resultado["rejeicoes"])

        for tipo, chave_tabela, destino_lista in (
                ("vendas", "venda", vendas),
                ("liquidacoes", "liquidacao", liquidacoes),
                ("taxas", "taxa", taxas)):
            for registro in resultado[tipo]:
                resumo[tipo] += 1
                if registro["chave"] in vistos[chave_tabela]:
                    duplicados.append({"tabela": tipo, "chave": registro["chave"],
                                       "referencia": registro.get("nsu") or registro.get("documento")
                                       or registro.get("resumo") or "",
                                       "arquivo": nome, "linha": registro["linha"],
                                       "layout": layout})
                    continue
                vistos[chave_tabela].add(registro["chave"])
                destino_lista.append(registro)

    destino.mkdir(parents=True, exist_ok=True)
    _grava_ndjson(destino / "vendas.ndjson", vendas)
    _grava_ndjson(destino / "liquidacoes.ndjson", liquidacoes)
    _grava_ndjson(destino / "taxas.ndjson", taxas)
    _grava_ndjson(destino / "arquivos.ndjson", arquivos_meta)
    _grava_ndjson(destino / "rejeicoes.ndjson", rejeicoes)

    relatorio = {
        "arquivos_lidos": len(arquivos),
        "arquivos_ingeridos": len(arquivos_meta),
        "linhas_lidas": sum(a["linhas"] for a in arquivos_meta),
        "vendas": len(vendas),
        "liquidacoes": len(liquidacoes),
        "taxas": len(taxas),
        "rejeicoes": len(rejeicoes),
        "duplicados": len(duplicados),
        "por_layout": por_layout,
        "duplicados_detalhe": duplicados[:50],
    }
    (destino.parent / "relatorios").mkdir(parents=True, exist_ok=True)
    (destino.parent / "relatorios" / "ingestao.json").write_text(
        json.dumps(relatorio, ensure_ascii=False, indent=2), encoding="utf-8")
    return relatorio


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--origem", default=str(RAIZ / "out" / "raw"))
    parser.add_argument("--destino", default=str(RAIZ / "out" / "canonico"))
    args = parser.parse_args()
    relatorio = ingerir(Path(args.origem), Path(args.destino))
    print(json.dumps(relatorio, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
