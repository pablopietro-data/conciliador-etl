"""Checagens de qualidade do pipeline, rodadas sobre o esquema canônico.

Cada checagem devolve o que encontrou e a lista de chaves envolvidas, para que o
relatório de defeitos plantados consiga dizer se o defeito foi pego e por qual
regra.

Uso: python src/checar_qualidade.py
"""

from __future__ import annotations

import argparse
import json
import sys
from collections import defaultdict
from datetime import date, timedelta
from decimal import Decimal
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
TOLERANCIA = Decimal("0.005")


def _carrega(caminho: Path):
    if not caminho.exists():
        return []
    return [json.loads(linha) for linha in caminho.read_text(encoding="utf-8").splitlines() if linha.strip()]


def _dec(valor) -> Decimal:
    return Decimal(str(valor or 0)).quantize(Decimal("0.01"))


def _data(valor):
    if not valor:
        return None
    return date.fromisoformat(str(valor)[:10])


def _check(id_, titulo, descricao, achados):
    return {
        "id": id_, "titulo": titulo, "descricao": descricao,
        "status": "falha" if achados else "ok",
        "total": len(achados),
        "exemplos": achados[:8],
        "chaves": sorted({a.get("chave", "") for a in achados if a.get("chave")})[:200],
    }


def checar(base: Path, contrato: dict) -> dict:
    vendas = _carrega(base / "canonico" / "vendas.ndjson")
    liquidacoes = _carrega(base / "canonico" / "liquidacoes.ndjson")
    taxas = _carrega(base / "canonico" / "taxas.ndjson")
    arquivos = _carrega(base / "canonico" / "arquivos.ndjson")
    rejeicoes = _carrega(base / "canonico" / "rejeicoes.ndjson")
    ingestao = json.loads((base / "relatorios" / "ingestao.json").read_text(encoding="utf-8"))

    checks = []
    por_arquivo = defaultdict(lambda: {"vendas": [], "liquidacoes": []})
    for venda in vendas:
        por_arquivo[venda["arquivo"]]["vendas"].append(venda)
    for liquidacao in liquidacoes:
        por_arquivo[liquidacao["arquivo"]]["liquidacoes"].append(liquidacao)

    # 1. contagem declarada no trailer x registros lidos
    achados = []
    for meta in arquivos:
        declarado = meta.get("registros_declarados")
        if declarado is None:
            continue
        if meta["layout"] == "cnab240":
            esperado = (meta.get("registros_detalhe") or 0) + 2
        elif meta["layout"] in ("rede_eefi", "rede_eevd"):
            esperado = meta.get("linhas")
        else:
            esperado = meta.get("registros_detalhe")
        if esperado is None:
            continue
        if int(declarado) != int(esperado):
            achados.append({"arquivo": meta["arquivo"], "layout": meta["layout"],
                            "declarado": declarado, "lido": esperado,
                            "chave": meta["arquivo"]})
    checks.append(_check("trailer_contagem", "Contagem do trailer",
                         "O total de registros que o trailer declara bate com o que o parser leu.",
                         achados))

    # 2. valor declarado no trailer x soma dos detalhes
    achados = []
    for meta in arquivos:
        declarado = meta.get("valor_declarado")
        if declarado is None:
            continue
        itens = por_arquivo[meta["arquivo"]]
        if meta["layout"] == "cielo" and meta.get("opcao_extrato") == "04":
            soma = sum((_dec(l["valor"]) for l in itens["liquidacoes"]), Decimal("0.00"))
        elif meta["layout"] in ("cielo", "rede_eevd"):
            soma = sum((_dec(v["valor_liquido"]) for v in itens["vendas"]), Decimal("0.00"))
        elif meta["layout"] == "cnab240":
            soma = sum((_dec(l["valor"]) for l in itens["liquidacoes"] if l["tipo"] == "credito"),
                       Decimal("0.00"))
        else:
            soma = sum((_dec(l["valor"]) for l in itens["liquidacoes"]), Decimal("0.00"))
        if abs(_dec(declarado) - soma) > TOLERANCIA:
            achados.append({"arquivo": meta["arquivo"], "layout": meta["layout"],
                            "declarado": str(declarado), "calculado": str(soma),
                            "chave": meta["arquivo"]})
    checks.append(_check("trailer_valor", "Valor do trailer",
                         "A soma dos valores do trailer bate com a soma dos registros de detalhe.",
                         achados))

    # 3. saldo encadeado entre um dia e o anterior
    achados = []
    por_conta = defaultdict(list)
    for meta in arquivos:
        if meta["layout"] == "cnab240" and meta.get("saldo_final") is not None:
            por_conta[meta["conta"]].append(meta)
    for conta, metas in por_conta.items():
        metas.sort(key=lambda m: str(m.get("data_referencia")))
        anterior = None
        for meta in metas:
            if anterior is not None and meta.get("saldo_inicial") is not None:
                if abs(_dec(meta["saldo_inicial"]) - _dec(anterior["saldo_final"])) > TOLERANCIA:
                    achados.append({
                        "conta": conta, "data": meta.get("data_referencia"),
                        "saldo_inicial": str(meta["saldo_inicial"]),
                        "saldo_final_anterior": str(anterior["saldo_final"]),
                        "chave": str(meta.get("data_referencia"))})
            anterior = meta
    checks.append(_check("saldo_encadeado", "Saldo encadeado do extrato",
                         "O saldo inicial de cada dia é o saldo final do dia anterior.", achados))

    # 4. MDR aplicado x contrato
    achados = []
    for taxa in taxas:
        if taxa["tipo"] != "mdr":
            continue
        cfg = contrato["adquirentes"].get(taxa["adquirente"], {})
        contratado = cfg.get("mdr", {}).get(taxa["modalidade"])
        if contratado is None or not taxa["pct"]:
            continue
        if abs(Decimal(str(taxa["pct"])) - Decimal(str(contratado))) > Decimal("0.0001"):
            achados.append({"arquivo": taxa["arquivo"], "adquirente": taxa["adquirente"],
                            "modalidade": taxa["modalidade"],
                            "aplicado": f"{Decimal(str(taxa['pct'])) * 100:.3f}%",
                            "contrato": f"{Decimal(str(contratado)) * 100:.3f}%",
                            "chave": taxa["resumo"]})
    checks.append(_check("mdr_contrato", "MDR aplicado x contrato",
                         "A taxa descontada em cada resumo é a taxa contratada por modalidade.",
                         achados))

    # 5. líquido = bruto - taxa
    achados = []
    for venda in vendas:
        diferenca = _dec(venda["valor_bruto"]) - _dec(venda["valor_taxa"]) - _dec(venda["valor_liquido"])
        if abs(diferenca) > TOLERANCIA:
            achados.append({"arquivo": venda["arquivo"], "nsu": venda["nsu"],
                            "bruto": venda["valor_bruto"], "taxa": venda["valor_taxa"],
                            "liquido": venda["valor_liquido"], "chave": venda["nsu"]})
    checks.append(_check("liquido_bruto", "Líquido = bruto - taxa",
                         "Em toda venda, o líquido é o bruto menos a taxa, centavo a centavo.",
                         achados))

    # 6. venda sem liquidação
    resumos_liquidados = {l["resumo"] for l in liquidacoes if l["resumo"]}
    achados = []
    for venda in vendas:
        if venda["resumo"] and venda["resumo"] not in resumos_liquidados:
            achados.append({"arquivo": venda["arquivo"], "nsu": venda["nsu"],
                            "lote": venda["resumo"], "adquirente": venda["adquirente"],
                            "valor": venda["valor_liquido"], "chave": venda["resumo"]})
    checks.append(_check("venda_sem_liquidacao", "Venda sem liquidação",
                         "Todo lote capturado no extrato do adquirente tem um crédito correspondente.",
                         achados))

    # 7. liquidação órfã
    resumos_vendidos = {v["resumo"] for v in vendas if v["resumo"]}
    achados = []
    for liquidacao in liquidacoes:
        if liquidacao["tipo"] != "credito" or not liquidacao["resumo"]:
            continue
        if liquidacao["resumo"] not in resumos_vendidos:
            achados.append({"arquivo": liquidacao["arquivo"], "documento": liquidacao["documento"],
                            "valor": liquidacao["valor"], "historico": liquidacao["historico"],
                            "chave": liquidacao["resumo"]})
    checks.append(_check("liquidacao_orfa", "Liquidação sem venda",
                         "Todo crédito de adquirente no extrato tem um lote capturado por trás.",
                         achados))

    # 8. valor liquidado x valor do lote
    por_resumo = defaultdict(lambda: {"adquirente": [], "banco": []})
    for liquidacao in liquidacoes:
        if liquidacao["tipo"] != "credito" or not liquidacao["resumo"]:
            continue
        origem = "banco" if liquidacao["fonte"] == "banco" else "adquirente"
        por_resumo[liquidacao["resumo"]][origem].append(_dec(liquidacao["valor"]))
    achados = []
    for resumo, valores in por_resumo.items():
        if valores["adquirente"] and valores["banco"]:
            do_adquirente = sum(valores["adquirente"], Decimal("0.00"))
            do_banco = sum(valores["banco"], Decimal("0.00"))
            if abs(do_adquirente - do_banco) > TOLERANCIA:
                achados.append({"lote": resumo, "adquirente": str(do_adquirente),
                                "banco": str(do_banco), "chave": resumo})
    checks.append(_check("valor_liquidado", "Valor do lote x valor creditado",
                         "O que o adquirente diz que pagou é o que caiu na conta.", achados))

    # 9. venda fora do período do arquivo
    achados = []
    for venda in vendas:
        data_venda = _data(venda["data_venda"])
        meta = next((m for m in arquivos if m["arquivo"] == venda["arquivo"]), None)
        data_arquivo = _data(meta.get("data_referencia")) if meta else None
        if data_venda and data_arquivo and abs((data_venda - data_arquivo).days) > 3:
            achados.append({"arquivo": venda["arquivo"], "nsu": venda["nsu"],
                            "data_venda": venda["data_venda"],
                            "data_arquivo": str(data_arquivo), "chave": venda["nsu"]})
    checks.append(_check("data_fora_periodo", "Data fora do período do arquivo",
                         "Nenhuma venda tem data muito distante do movimento do arquivo.", achados))

    # 10. Pix com bandeira
    achados = []
    for venda in vendas:
        if venda["modalidade"] == "pix" and venda["bandeira"]:
            achados.append({"arquivo": venda["arquivo"], "nsu": venda["nsu"],
                            "bandeira": venda["bandeira"], "chave": venda["nsu"]})
    checks.append(_check("pix_com_bandeira", "Pix com bandeira",
                         "Pix não tem bandeira; campo preenchido é erro de origem.", achados))

    # 11. chargeback descontado dentro do repasse
    achados = []
    for taxa in taxas:
        if taxa["tipo"] != "chargeback":
            continue
        creditos = por_resumo.get(taxa["resumo"], {}).get("adquirente", [])
        achados.append({"arquivo": taxa["arquivo"], "lote": taxa["resumo"],
                        "motivo": taxa["motivo"], "valor": taxa["valor"],
                        "credito_do_lote": str(sum(creditos, Decimal("0.00"))),
                        "chave": taxa["resumo"]})
    checks.append(_check("chargeback_repasse", "Chargeback descontado do repasse",
                         "Ajuste a débito que o adquirente abateu dentro do crédito do lote, "
                         "em vez de cobrar à parte.", achados))

    # 12. duplicidade descartada na ingestão
    achados = [{"arquivo": d["arquivo"], "linha": d["linha"], "tabela": d["tabela"],
                "chave": d.get("referencia") or d["chave"]}
               for d in ingestao.get("duplicados_detalhe", [])]
    checks.append(_check("duplicidade", "Duplicidade descartada",
                         "Registro repetido no reprocessamento entra uma vez só.", achados))

    # 13. rejeições por arquivo
    achados = [{"arquivo": r["arquivo"], "linha": r["linha"], "motivo": r["motivo"],
                "chave": r["arquivo"]} for r in rejeicoes]
    checks.append(_check("rejeicoes", "Linhas rejeitadas",
                         "Linha que não cabe no layout vai para a fila de rejeição, com motivo.",
                         achados))

    resumo = {
        "checks": len(checks),
        "ok": sum(1 for c in checks if c["status"] == "ok"),
        "falha": sum(1 for c in checks if c["status"] == "falha"),
    }
    return {"resumo": resumo, "checks": checks}


def conferir_defeitos(relatorio: dict, base: Path, caminho_defeitos: Path | None = None) -> dict:
    """Cruza o relatório de qualidade com os defeitos plantados pelo gerador."""
    caminho_defeitos = caminho_defeitos or RAIZ / "data" / "defeitos_plantados.json"
    contrato_defeitos = json.loads(Path(caminho_defeitos).read_text(encoding="utf-8"))
    chaves_por_check = {c["id"]: set(c["chaves"]) for c in relatorio["checks"]}
    todas = set().union(*chaves_por_check.values()) if chaves_por_check else set()
    arquivos = _carrega(base / "canonico" / "arquivos.ndjson")
    sem_movimento = {str(a.get("data_referencia")) for a in arquivos if a.get("status") == "sem_movimento"}

    itens = []
    for defeito in contrato_defeitos["defeitos"]:
        chave = str(defeito["chave"])
        if defeito["esperado"] == "rejeicao":
            onde = [cid for cid in ("rejeicoes",) if chave in chaves_por_check.get(cid, set())]
        elif defeito["esperado"] == "dedupe":
            onde = [cid for cid in ("duplicidade",) if chave in chaves_por_check.get(cid, set())]
        elif defeito["esperado"] == "tratado":
            onde = ["arquivo_sem_movimento"] if chave in sem_movimento else []
        else:
            onde = [cid for cid, chaves in chaves_por_check.items()
                    if chave in chaves and cid not in ("rejeicoes", "duplicidade")]
        itens.append(dict(defeito, detectado=bool(onde), checagens=onde))

    detectados = sum(1 for i in itens if i["detectado"])
    return {"total": len(itens), "detectados": detectados,
            "nao_detectados": [i for i in itens if not i["detectado"]], "itens": itens}


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--base", default=str(RAIZ / "out"))
    args = parser.parse_args()
    base = Path(args.base)
    contrato = json.loads((RAIZ / "data" / "contrato.json").read_text(encoding="utf-8"))
    relatorio = checar(base, contrato)
    defeitos = conferir_defeitos(relatorio, base)
    (base / "relatorios").mkdir(parents=True, exist_ok=True)
    (base / "relatorios" / "qualidade.json").write_text(
        json.dumps(relatorio, ensure_ascii=False, indent=2), encoding="utf-8")
    (base / "relatorios" / "defeitos.json").write_text(
        json.dumps(defeitos, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps({"qualidade": relatorio["resumo"],
                      "defeitos": {"total": defeitos["total"],
                                   "detectados": defeitos["detectados"]}},
                     ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
