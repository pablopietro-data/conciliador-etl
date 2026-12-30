"""Renderiza os arquivos da Rede: EEVD (vendas débito) e EEFI (financeiro)."""

from __future__ import annotations

from decimal import Decimal

from layouts import (
    BANDEIRA_REDE_INV,
    escreve_alfa,
    escreve_data,
    escreve_num,
    escreve_valor,
)

BANCO_REDE = {"341": "341", "237": "237"}


def _campo(valor, tamanho: int, tipo: str) -> str:
    if tipo == "num":
        return escreve_num(int(valor or 0), tamanho)
    if tipo == "valor":
        return escreve_valor(Decimal(str(valor or 0)), tamanho)
    if tipo == "data":
        return escreve_data(valor)
    return escreve_alfa(str(valor or ""), tamanho)


def _linha(campos, valores: dict) -> str:
    return ",".join(_campo(valores.get(nome), tamanho, tipo) for nome, tamanho, tipo in campos)


def _linha_fixa(campos, valores: dict, tamanho_total: int) -> str:
    pedacos = []
    for nome, ini, fim, tipo in campos:
        pedacos.append((ini, fim, _campo(valores.get(nome), fim - ini + 1, tipo)))
    linha = [" "] * tamanho_total
    for ini, fim, texto in pedacos:
        linha[ini - 1:fim] = list(texto)
    return "".join(linha)


def render_eevd(dia, loja, vendas_dia, conta) -> list[str]:
    """Um arquivo EEVD por dia e por ponto de venda (só cartão de débito)."""
    from layouts import EEVD_REGISTROS

    vendas_dia = [v for v in vendas_dia if v["adquirente"] == "Rede" and v["loja"] == loja["nome"]]
    linhas = []

    linhas.append(_linha(EEVD_REGISTROS["00"], {
        "tipo": "00", "pv_matriz": loja["rede_pv"], "data_emissao": dia, "data_movimento": dia,
        "descricao": "Movimentacao diaria - Cartoes de debito", "adquirente": "Rede",
        "nome_comercial": loja["nome"], "sequencia": 1, "tipo_processamento": "DIARIO",
        "versao": "V1.04 - 07/10 - EEVD",
    }))

    lotes = {}
    for venda in vendas_dia:
        lotes.setdefault(venda["lote"], []).append(venda)

    for lote_id, vendas_lote in lotes.items():
        bruto = sum(v["bruto"] for v in vendas_lote)
        desconto = sum(v["taxa"] for v in vendas_lote)
        liquido = sum(v["liquido"] for v in vendas_lote)
        linhas.append(_linha(EEVD_REGISTROS["01"], {
            "tipo": "01", "pv": loja["rede_pv"], "data_credito": vendas_lote[0]["prevista"],
            "data_resumo": dia, "rv": lote_id, "qtd_comprovantes": len(vendas_lote),
            "valor_bruto": bruto, "valor_desconto": desconto, "valor_liquido": liquido,
            "tipo_resumo": "D", "banco": conta["banco"], "agencia": conta["agencia"],
            "conta": conta["conta"], "bandeira": BANDEIRA_REDE_INV[vendas_lote[0]["bandeira"]],
        }))
        for venda in vendas_lote:
            linhas.append(_linha(EEVD_REGISTROS["05"], {
                "tipo": "05", "pv": loja["rede_pv"], "rv": lote_id, "data_cv": venda["data"],
                "valor_bruto": venda["bruto"], "valor_desconto": venda["taxa"],
                "valor_liquido": venda["liquido"], "cartao": venda["cartao"],
                "tipo_transacao": "V", "nsu": venda["nsu"], "data_credito": venda["prevista"],
                "status": 1, "hora": venda["hora"], "terminal": "TERM0001",
                "tipo_captura": 1, "reservado": 0, "valor_compra": venda["bruto"],
                "valor_saque": 0, "bandeira": BANDEIRA_REDE_INV[venda["bandeira"]],
            }))

    total_bruto = sum(v["bruto"] for v in vendas_dia)
    total_desconto = sum(v["taxa"] for v in vendas_dia)
    total_liquido = sum(v["liquido"] for v in vendas_dia)
    totais = {
        "tipo": "02", "pv": loja["rede_pv"], "qtd_resumos": len(lotes),
        "qtd_comprovantes": len(vendas_dia), "valor_bruto": total_bruto,
        "valor_desconto": total_desconto, "valor_liquido": total_liquido,
        "valor_bruto_predatado": 0, "valor_desconto_predatado": 0,
        "valor_liquido_predatado": 0,
    }
    linhas.append(_linha(EEVD_REGISTROS["02"], totais))
    linhas.append(_linha(EEVD_REGISTROS["03"], dict(totais, tipo="03")))
    linhas.append(_linha(EEVD_REGISTROS["04"], dict(totais, tipo="04",
                                                    qtd_registros=len(linhas) + 1)))
    return linhas


def render_eefi(dia, loja, lotes_dia, conta) -> list[str]:
    """Um arquivo EEFI por dia e por ponto de venda, com os créditos do dia."""
    from layouts import REDE_EEFI_030, REDE_EEFI_032, REDE_EEFI_034, REDE_EEFI_035, REDE_EEFI_052

    lotes_dia = [l for l in lotes_dia if l["adquirente"] == "Rede" and l["loja"] == loja["nome"]
                 and l["pago"]]
    linhas = []

    linhas.append(_linha_fixa(REDE_EEFI_030[1], {
        "tipo": "030", "data_emissao": dia, "adquirente": "Rede",
        "descricao": "Extrato de movimentacao financeira", "nome_comercial": loja["nome"],
        "sequencia": 1, "pv": loja["rede_pv"], "tipo_processamento": "DIARIO",
        "versao": "3.01 - 09/06 - EEFI",
    }, REDE_EEFI_030[0]))
    linhas.append(_linha_fixa(REDE_EEFI_032[1], {
        "tipo": "032", "pv": loja["rede_pv"], "nome_comercial": loja["nome"],
    }, REDE_EEFI_032[0]))

    documento = 500000
    qtd_resumos = 0
    valor_creditos = Decimal("0.00")
    qtd_ajustes_debito = 0
    valor_ajustes_debito = Decimal("0.00")

    for lote in lotes_dia:
        documento += 1
        qtd_resumos += 1
        valor_creditos += lote["liquido"]
        linhas.append(_linha_fixa(REDE_EEFI_034[1], {
            "tipo": "034", "pv": loja["rede_pv"], "documento": documento,
            "data_lancamento": lote["data_credito"], "valor": lote["liquido"],
            "indicador": "C", "banco": conta["banco"], "agencia": conta["agencia"],
            "conta": conta["conta"], "data_movimento": dia, "rv": lote["id"],
            "data_rv": lote["data_venda"], "bandeira": BANDEIRA_REDE_INV[lote["bandeira"]],
            "tipo_transacao": 1, "valor_bruto_rv": lote["bruto"], "valor_taxa": lote["taxa"],
            "parcela": "01/01", "status_credito": "01", "pv_original": loja["rede_pv"],
        }, REDE_EEFI_034[0]))

        for ajuste in lote["ajustes"]:
            qtd_ajustes_debito += 1
            valor_ajustes_debito += ajuste["valor"]
            venda = lote["vendas"][0]
            linhas.append(_linha_fixa(REDE_EEFI_035[1], {
                "tipo": "035", "pv_ajustado": loja["rede_pv"], "rv_ajustado": lote["id"],
                "data_ajuste": ajuste["data"], "valor_ajuste": ajuste["valor"],
                "indicador": "D", "motivo_codigo": ajuste["motivo_codigo"],
                "motivo": ajuste["motivo"], "cartao": int(venda["cartao"][-4:]) if venda["cartao"] else 0,
                "data_transacao": venda["data"], "rv_original": lote["id"],
                "referencia": "", "data_carta": ajuste["data"], "mes_referencia": 102026,
                "pv_original": loja["rede_pv"], "data_rv_original": venda["data"].strftime("%d%m%Y"),
                "valor_transacao": venda["bruto"], "tipo_ajuste": "N",
                "data_credito": lote["data_credito"], "novo_valor_parcela": lote["liquido"] - ajuste["valor"],
                "valor_original_parcela": lote["liquido"], "valor_bruto_rv_original": lote["bruto"],
                "valor_cancelamento": ajuste["valor"], "nsu": int(venda["nsu"]),
                "autorizacao": venda["autorizacao"], "tipo_debito": "T",
                "ordem_debito": documento, "valor_debito_total": ajuste["valor"],
                "valor_pendente": 0, "bandeira_origem": BANDEIRA_REDE_INV[lote["bandeira"]],
                "bandeira_ajustada": BANDEIRA_REDE_INV[lote["bandeira"]],
            }, REDE_EEFI_035[0]))

    linhas.append(_linha_fixa(REDE_EEFI_052[1], {
        "tipo": "052", "qtd_matrizes": 1, "qtd_registros": len(linhas) + 1,
        "pv_grupo": loja["rede_pv"], "qtd_resumos": qtd_resumos,
        "valor_creditos": valor_creditos, "qtd_antecipados": 0, "valor_antecipado": 0,
        "qtd_ajustes_credito": 0, "valor_ajustes_credito": 0,
        "qtd_ajustes_debito": qtd_ajustes_debito, "valor_ajustes_debito": valor_ajustes_debito,
    }, REDE_EEFI_052[0]))
    return linhas
