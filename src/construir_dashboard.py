"""Monta o index.html do projeto a partir dos relatórios do pipeline.

Uso: python src/construir_dashboard.py
"""

from __future__ import annotations

import json
from collections import defaultdict
from datetime import datetime
from decimal import Decimal
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
NOMES_LAYOUT = {
    "rede_eevd": "Rede EEVD", "rede_eefi": "Rede EEFI", "cielo": "Cielo 015",
    "cnab240": "CNAB 240", "desconhecido": "desconhecido",
}
DESCRICAO_LAYOUT = {
    "rede_eevd": "vendas no débito, separado por vírgula",
    "rede_eefi": "extrato financeiro, posição fixa",
    "cielo": "captura (03) e liquidação (04), posição fixa",
    "cnab240": "extrato de conta corrente, segmento E",
}


def _ndjson(caminho: Path):
    if not caminho.exists():
        return []
    return [json.loads(l) for l in caminho.read_text(encoding="utf-8").splitlines() if l.strip()]


def _rel(caminho: Path):
    return json.loads(caminho.read_text(encoding="utf-8")) if caminho.exists() else {}


def _dec(valor) -> Decimal:
    return Decimal(str(valor or 0))


def montar_dados(base: Path) -> dict:
    ingestao = _rel(base / "relatorios" / "ingestao.json")
    qualidade = _rel(base / "relatorios" / "qualidade.json")
    defeitos = _rel(base / "relatorios" / "defeitos.json")
    carga = _rel(base / "relatorios" / "carga.json")
    geracao = _rel(base / "raw" / "_geracao.json")

    vendas = _ndjson(base / "canonico" / "vendas.ndjson")
    liquidacoes = _ndjson(base / "canonico" / "liquidacoes.ndjson")
    taxas = _ndjson(base / "canonico" / "taxas.ndjson")
    rejeicoes = _ndjson(base / "canonico" / "rejeicoes.ndjson")

    por_modalidade = defaultdict(lambda: {"vendas": 0, "bruto": Decimal("0"), "liquido": Decimal("0")})
    por_adquirente = defaultdict(lambda: {"vendas": 0, "bruto": Decimal("0"),
                                          "taxa": Decimal("0"), "liquido": Decimal("0")})
    for venda in vendas:
        modalidade = venda["modalidade"] or "outros"
        por_modalidade[modalidade]["vendas"] += 1
        por_modalidade[modalidade]["bruto"] += _dec(venda["valor_bruto"])
        por_modalidade[modalidade]["liquido"] += _dec(venda["valor_liquido"])
        adquirente = venda["adquirente"]
        por_adquirente[adquirente]["vendas"] += 1
        por_adquirente[adquirente]["bruto"] += _dec(venda["valor_bruto"])
        por_adquirente[adquirente]["taxa"] += _dec(venda["valor_taxa"])
        por_adquirente[adquirente]["liquido"] += _dec(venda["valor_liquido"])

    creditos_banco = sum((_dec(l["valor"]) for l in liquidacoes
                          if l["fonte"] == "banco" and l["tipo"] == "credito"), Decimal("0"))
    debitos_banco = sum((_dec(l["valor"]) for l in liquidacoes
                         if l["fonte"] == "banco" and l["tipo"] == "debito"), Decimal("0"))
    creditos_adquirente = sum((_dec(l["valor"]) for l in liquidacoes
                               if l["fonte"] != "banco" and l["tipo"] == "credito"), Decimal("0"))

    por_resumo = defaultdict(lambda: {"adquirente": Decimal("0"), "banco": Decimal("0")})
    for liquidacao in liquidacoes:
        if liquidacao["tipo"] != "credito" or not liquidacao["resumo"]:
            continue
        lado = "banco" if liquidacao["fonte"] == "banco" else "adquirente"
        por_resumo[liquidacao["resumo"]][lado] += _dec(liquidacao["valor"])
    divergencias = [abs(v["adquirente"] - v["banco"]) for v in por_resumo.values()
                    if v["adquirente"] and v["banco"] and abs(v["adquirente"] - v["banco"]) > Decimal("0.005")]
    bruto = sum((_dec(v["valor_bruto"]) for v in vendas), Decimal("0"))
    taxa = sum((_dec(v["valor_taxa"]) for v in vendas), Decimal("0"))
    liquido = sum((_dec(v["valor_liquido"]) for v in vendas), Decimal("0"))

    layouts = []
    for chave, resumo in (ingestao.get("por_layout") or {}).items():
        layouts.append({
            "layout": chave, "nome": NOMES_LAYOUT.get(chave, chave),
            "descricao": DESCRICAO_LAYOUT.get(chave, ""),
            "arquivos": resumo["arquivos"], "linhas": resumo["linhas"],
            "vendas": resumo["vendas"], "liquidacoes": resumo["liquidacoes"],
            "taxas": resumo["taxas"], "rejeicoes": resumo["rejeicoes"],
        })
    layouts.sort(key=lambda l: -l["linhas"])

    kpis = {
        "arquivos": ingestao.get("arquivos_lidos", 0),
        "linhas": ingestao.get("linhas_lidas", 0),
        "vendas": len(vendas),
        "liquidacoes": len(liquidacoes),
        "taxas": len(taxas),
        "rejeicoes": len(rejeicoes),
        "duplicados": ingestao.get("duplicados", 0),
        "registros_canonicos": len(vendas) + len(liquidacoes) + len(taxas),
        "defeitos_total": defeitos.get("total", 0),
        "defeitos_detectados": defeitos.get("detectados", 0),
        "checagens": (qualidade.get("resumo") or {}).get("checks", 0),
        "checagens_falha": (qualidade.get("resumo") or {}).get("falha", 0),
        "volume_bytes": carga.get("total_bytes", 0),
        "tabelas": len(carga.get("tabelas") or {}),
        "periodo": geracao.get("periodo", {}),
    }

    fluxo = [
        {"etapa": "1", "titulo": "Arquivos brutos", "valor": f"{kpis['arquivos']}",
         "detalhe": "4 layouts, um arquivo por dia e por estabelecimento"},
        {"etapa": "2", "titulo": "Parsers por layout", "valor": f"{kpis['linhas']}",
         "detalhe": "linhas lidas, cada uma no layout que o arquivo declara"},
        {"etapa": "3", "titulo": "Esquema canônico", "valor": f"{kpis['registros_canonicos']}",
         "detalhe": "venda, liquidação e taxa com a mesma cara, venha de onde vier"},
        {"etapa": "4", "titulo": "BigQuery", "valor": f"{kpis['tabelas']}",
         "detalhe": "tabelas carregadas e prontas para o Conciliador ler"},
    ]

    return {
        "gerado_em": datetime.now().strftime("%d/%m/%Y %H:%M"),
        "periodo": kpis["periodo"],
        "kpis": kpis,
        "fluxo": fluxo,
        "layouts": layouts,
        "modalidades": [{"modalidade": k, **{kk: (int(vv) if isinstance(vv, int) else float(vv))
                                             for kk, vv in v.items()}}
                        for k, v in sorted(por_modalidade.items(), key=lambda i: -i[1]["vendas"])],
        "adquirentes": [{"adquirente": k, **{kk: (int(vv) if isinstance(vv, int) else float(vv))
                                             for kk, vv in v.items()}}
                        for k, v in sorted(por_adquirente.items(), key=lambda i: -i[1]["vendas"])],
        "checks": qualidade.get("checks", []),
        "defeitos": defeitos.get("itens", []),
        "rejeicoes": [{"arquivo": r["arquivo"], "linha": r["linha"], "motivo": r["motivo"],
                       "tipo_registro": r["tipo_registro"]} for r in rejeicoes],
        "carga": [{"tabela": nome, **info} for nome, info in (carga.get("tabelas") or {}).items()],
        "modo_carga": carga.get("modo", "local"),
        "projeto": carga.get("projeto", ""),
        "dataset": carga.get("dataset", ""),
        "carga_real": carga.get("carga_real") or {},
        "valores": {
            "bruto": float(bruto), "taxa": float(taxa), "liquido": float(liquido),
            "creditos_banco": float(creditos_banco), "debitos_banco": float(debitos_banco),
            "creditos_adquirente": float(creditos_adquirente),
            "diferenca": float(creditos_adquirente - creditos_banco),
            "divergencia": float(sum(divergencias, Decimal("0"))),
            "lotes_divergentes": len(divergencias),
        },
    }


def construir(base: Path):
    dados = montar_dados(base)
    template = (RAIZ / "src" / "dashboard_template.html").read_text(encoding="utf-8")
    html = template.replace("/*__DADOS__*/", json.dumps(dados, ensure_ascii=False))
    (RAIZ / "index.html").write_text(html, encoding="utf-8")
    return dados


def main():
    dados = construir(RAIZ / "out")
    print(json.dumps({"kpis": dados["kpis"], "layouts": len(dados["layouts"])},
                     ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
