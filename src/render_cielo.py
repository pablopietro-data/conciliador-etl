"""Renderiza os arquivos da Cielo: CIELO03 (captura) e CIELO04 (liquidação)."""

from __future__ import annotations

from decimal import Decimal

from layouts import (
    BANDEIRA_CIELO_INV,
    CIELO_D,
    CIELO_E,
    CIELO_HEADER,
    CIELO_TRAILER,
    escreve_alfa,
    escreve_num,
    escreve_valor,
)

TIPO_LIQUIDACAO = {"cartao_debito": "001", "cartao_credito": "002",
                   "cartao_parcelado": "002", "pix": "000"}
TIPO_TRANSACAO = {"cartao_debito": "001", "cartao_credito": "002", "cartao_parcelado": "003"}
FORMA_PAGAMENTO = {"cartao_debito": "001", "cartao_credito": "002",
                   "cartao_parcelado": "003", "pix": "005"}


def _campo(valor, tamanho: int, tipo: str) -> str:
    if tipo == "num":
        return escreve_num(int(valor or 0), tamanho)
    if tipo == "valor":
        return escreve_valor(Decimal(str(valor or 0)), tamanho)
    if tipo == "data":
        from layouts import escreve_data
        return escreve_data(valor)
    return escreve_alfa(str(valor if valor is not None else ""), tamanho)


def _linha(campos, valores: dict, tamanho_total: int) -> str:
    linha = [" "] * tamanho_total
    for nome, ini, fim, tipo in campos:
        texto = _campo(valores.get(nome), fim - ini + 1, tipo)
        linha[ini - 1:fim] = list(texto)
    return "".join(linha)


def _taxa(texto_pct: Decimal) -> str:
    """Percentual com três decimais em cinco posições (3,490% -> 03490)."""
    return escreve_num(int(round(Decimal(texto_pct) * 100000)), 5)


def _chave_ur(lote) -> str:
    return f"{lote['pv']}|{lote['modalidade']}|{lote['data_venda'].strftime('%Y%m%d')}|{lote['id']}"


def _header(dia, loja, opcao: str) -> str:
    return _linha(CIELO_HEADER[1], {
        "tipo": "0", "estabelecimento": loja["cielo_ec"],
        "data_processamento": dia.strftime("%Y%m%d"),
        "periodo_inicial": dia.strftime("%Y%m%d"),
        "periodo_final": dia.strftime("%Y%m%d"),
        "sequencia": 1, "adquirente": "Cielo", "opcao_extrato": int(opcao),
        "transmissao": "I", "caixa_postal": "", "versao": "015",
        "hierarquia": "01", "cadastro_completo": "S", "uso_cielo": "",
    }, CIELO_HEADER[0])


def _registro_e(venda, lote, dia_lancamento) -> str:
    bandeira = BANDEIRA_CIELO_INV.get(venda["bandeira"], "000") if venda["bandeira"] else "000"
    return _linha(CIELO_E[1], {
        "tipo": "E", "estabelecimento": venda["pv"], "bandeira_liquidacao": bandeira,
        "tipo_liquidacao": TIPO_LIQUIDACAO[venda["modalidade"]],
        "parcela": 1 if venda["modalidade"] == "cartao_parcelado" else 0,
        "total_parcelas": venda["parcelas"] if venda["modalidade"] == "cartao_parcelado" else 0,
        "autorizacao": venda["autorizacao"], "tipo_lancamento": "01",
        "chave_ur": _chave_ur(lote), "codigo_transacao": f"TRX{venda['lote']}{venda['nsu']}",
        "codigo_ajuste": "", "forma_pagamento": FORMA_PAGAMENTO[venda["modalidade"]],
        "ind_promo": "N", "ind_dcc": "N", "ind_comissao_minima": "N",
        "ind_recebimento_auto": "3", "ind_taxa_zero": "N", "ind_rejeitada": "N",
        "ind_venda_tardia": "N", "bin": venda["cartao"][:6] if venda["cartao"] else "",
        "cartao": venda["cartao"][-4:] if venda["cartao"] else "", "nsu": venda["nsu"],
        "nota_fiscal": "0", "tid": venda["tid"], "pedido": venda["tid"],
        "taxa_mdr": _taxa(venda["taxa_pct"]), "taxa_recebimento_auto": "00000",
        "taxa_venda": _taxa(venda["taxa_pct"]),
        "sinal_total": "+", "valor_total": venda["bruto"],
        "sinal_bruto": "+", "valor_bruto": venda["bruto"],
        "sinal_liquido": "+", "valor_liquido": venda["liquido"],
        "sinal_comissao": "-", "valor_comissao": venda["taxa"],
        "sinal_comissao_minima": "+", "valor_comissao_minima": 0,
        "sinal_entrada": "+", "valor_entrada": 0,
        "sinal_tarifa_mdr": "-", "valor_tarifa_mdr": venda["taxa"],
        "sinal_receba_rapido": "+", "valor_recebimento_auto": 0,
        "sinal_saque": "+", "valor_saque": 0,
        "sinal_tarifa_embarque": "+", "valor_tarifa_embarque": 0,
        "sinal_pendente": "+", "valor_pendente": 0,
        "sinal_divida": "+", "valor_divida": 0,
        "sinal_cobrado": "+", "valor_cobrado": 0,
        "sinal_tarifa_admin": "-", "valor_tarifa_admin": venda["taxa"],
        "sinal_promo": "+", "valor_promo": 0, "sinal_dcc": "+", "valor_dcc": 0,
        "hora": venda["hora"], "grupo_cartoes": "01", "cnpj_recebedor": venda["cnpj"],
        "bandeira_autorizacao": bandeira, "codigo_unico_venda": f"V{venda['lote']}{venda['nsu']}",
        "codigo_original_venda": "", "efeito_negociacao": "0", "canal": "01",
        "terminal": "TERM0001", "tipo_lancamento_original": "00",
        "tipo_transacao": TIPO_TRANSACAO.get(venda["modalidade"], ""),
        "uso_cielo1": "0000", "modelo_precificacao": "",
        "data_autorizacao": venda["data"].strftime("%d%m%Y"),
        "data_captura": venda["data"].strftime("%d%m%Y"),
        "data_lancamento": dia_lancamento.strftime("%d%m%Y"),
        "data_original": dia_lancamento.strftime("%d%m%Y"),
        "lote": venda["lote"], "transacao_processada": f"TRX{venda['lote']}{venda['nsu']}",
        "motivo_rejeicao": "", "data_vencimento_original": venda["prevista"].strftime("%d%m%Y"),
        "matriz_pagamento": venda["pv"], "tipo_cartao": "01", "origem_cartao": "N",
        "ind_mdr_tipo_cartao": "N", "ind_parcelado_cliente": "N",
        "banco": "", "agencia": "", "conta": "", "conta_dv": "", "arn": "",
        "ind_negociacao": "N", "tipo_captura": "01", "cnpj_negociador": "", "uso_cielo2": "",
    }, CIELO_E[0])


def _registro_d(lote, conta) -> str:
    bandeira = BANDEIRA_CIELO_INV.get(lote["bandeira"], "000") if lote["bandeira"] else "000"
    return _linha(CIELO_D[1], {
        "tipo": "D", "estabelecimento": lote["pv"], "cnpj_titular": lote["cnpj"],
        "cnpj_movimento": lote["cnpj"], "cnpj_recebedor": lote["cnpj"],
        "bandeira": bandeira, "tipo_liquidacao": TIPO_LIQUIDACAO[lote["modalidade"]],
        "matriz_pagamento": lote["pv"], "status_pagamento": "01",
        "sinal_bruto": "+", "valor_bruto": lote["bruto"],
        "sinal_taxa": "-", "valor_taxa": lote["taxa"],
        "sinal_liquido": "+", "valor_liquido": lote["liquido"],
        "banco": conta["banco"], "agencia": conta["agencia"], "conta": conta["conta"],
        "conta_dv": conta["digito"], "qtd_lancamentos": len(lote["vendas"]),
        "tipo_lancamento": "01", "chave_ur": _chave_ur(lote),
        "tipo_lancamento_original": "00", "tipo_antecipacao": "0",
        "numero_antecipacao": "0", "taxa_antecipacao": "0000",
        "data_pagamento": lote["data_credito"].strftime("%d%m%Y"),
        "data_envio_banco": lote["data_credito"].strftime("%d%m%Y"),
        "data_vencimento_original": lote["data_credito"].strftime("%d%m%Y"),
        "estabelecimento_pagamento": lote["pv"], "indicador_pendente": "N",
        "indicador_reenvio": "N", "indicador_gravame": "N", "cnpj_negociador": "",
        "indicador_saldo_aberto": "", "uso_cielo": "",
    }, CIELO_D[0])


def _trailer(registros: int, valor_liquido, valor_bruto, registros_e: int) -> str:
    return _linha(CIELO_TRAILER[1], {
        "tipo": "9", "total_registros": registros, "sinal_liquido": "+",
        "valor_liquido": valor_liquido, "total_registros_e": registros_e,
        "sinal_bruto": "+", "valor_bruto": valor_bruto, "uso_cielo": "",
    }, CIELO_TRAILER[0])


def render_cielo03(dia, loja, vendas_dia) -> list[str]:
    vendas = [v for v in vendas_dia if v["adquirente"] == "Cielo" and v["loja"] == loja["nome"]]
    linhas = [_header(dia, loja, "03")]
    lotes = {}
    for venda in vendas:
        lotes.setdefault(venda["lote"], []).append(venda)
    for lote_id, vendas_lote in lotes.items():
        primeira = vendas_lote[0]
        lote = {"id": lote_id, "pv": primeira["pv"], "modalidade": primeira["modalidade"],
                "data_venda": primeira["data"], "cnpj": primeira["cnpj"]}
        for venda in vendas_lote:
            linhas.append(_registro_e(venda, lote, venda["data"]))
            if venda.get("duplicar"):
                # reprocessamento: o mesmo comprovante aparece duas vezes
                linhas.append(_registro_e(venda, lote, venda["data"]))
    total_liquido = sum(v["liquido"] for v in vendas)
    total_bruto = sum(v["bruto"] for v in vendas)
    registros_e = sum(1 for linha in linhas if linha.startswith("E"))
    linhas.append(_trailer(registros_e, total_liquido, total_bruto, registros_e))
    return linhas


def render_cielo04(dia, loja, lotes_dia, conta) -> list[str]:
    lotes = [l for l in lotes_dia if l["adquirente"] == "Cielo" and l["loja"] == loja["nome"]
             and l["pago"]]
    linhas = [_header(dia, loja, "04")]
    for lote in lotes:
        linhas.append(_registro_d(lote, conta))
        for venda in lote["vendas"]:
            linhas.append(_registro_e(venda, lote, lote["data_credito"]))
    total_liquido = sum(l["liquido"] for l in lotes)
    total_bruto = sum(l["bruto"] for l in lotes)
    linhas.append(_trailer(len(lotes), total_liquido, total_bruto, len(lotes)))
    return linhas
