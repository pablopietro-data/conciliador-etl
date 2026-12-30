"""Renderiza o extrato bancário em CNAB 240 (extrato para conciliação)."""

from __future__ import annotations

from decimal import Decimal

from layouts import (
    CNAB_DETALHE_E,
    CNAB_HEADER_ARQUIVO,
    CNAB_HEADER_LOTE,
    CNAB_TRAILER_ARQUIVO,
    CNAB_TRAILER_LOTE,
    escreve_alfa,
    escreve_num,
    escreve_valor,
    escreve_data,
)

EMPRESA = "LOJAS EXEMPLO LTDA"
CNPJ = "12345678000110"
CONVENIO = "CONVENIO0001"


def _campo(valor, tamanho: int, tipo: str) -> str:
    if tipo == "num":
        return escreve_num(int(valor or 0), tamanho)
    if tipo == "valor":
        return escreve_valor(Decimal(str(valor or 0)), tamanho)
    if tipo == "data":
        return escreve_data(valor)
    return escreve_alfa(str(valor if valor is not None else ""), tamanho)


def _linha(campos, valores: dict, tamanho_total: int = 240) -> str:
    linha = [" "] * tamanho_total
    for nome, ini, fim, tipo in campos:
        texto = _campo(valores.get(nome), fim - ini + 1, tipo)
        linha[ini - 1:fim] = list(texto)
    return "".join(linha)


def render_cnab(dia, conta, lancamentos_dia, saldo_inicial, saldo_final, sequencia=1) -> list[str]:
    linhas = []

    linhas.append(_linha(CNAB_HEADER_ARQUIVO[1], {
        "banco": conta["banco"], "lote": 0, "registro": "0", "cnab": "",
        "tipo_inscricao": 2, "inscricao": CNPJ, "convenio": CONVENIO,
        "agencia": conta["agencia"], "agencia_dv": "", "conta": conta["conta"],
        "conta_dv": conta["digito"], "dv": "", "nome_empresa": EMPRESA,
        "nome_banco": conta["nome"].upper(), "cnab2": "", "codigo_remessa_retorno": 1,
        "data_geracao": dia, "hora_geracao": 63000, "nsa": sequencia,
        "versao_layout": 103, "densidade": 0, "reservado_banco": "",
        "reservado_empresa": "", "cnab3": "",
    }, CNAB_HEADER_ARQUIVO[0]))

    linhas.append(_linha(CNAB_HEADER_LOTE[1], {
        "banco": conta["banco"], "lote": 1, "registro": "1", "operacao": "E",
        "servico": 4, "forma_lancamento": 40, "versao_lote": 33, "cnab": "",
        "tipo_inscricao": 2, "inscricao": CNPJ, "convenio": CONVENIO,
        "agencia": conta["agencia"], "agencia_dv": "", "conta": conta["conta"],
        "conta_dv": conta["digito"], "dv": "", "nome_empresa": EMPRESA, "cnab2": "",
        "data_saldo_inicial": dia, "valor_saldo_inicial": saldo_inicial,
        "situacao_saldo_inicial": "C" if saldo_inicial >= 0 else "D",
        "posicao_saldo_inicial": "F", "moeda": "BRL", "sequencia_extrato": sequencia,
        "cnab3": "",
    }, CNAB_HEADER_LOTE[0]))

    soma_debitos = Decimal("0.00")
    soma_creditos = Decimal("0.00")
    for indice, lancamento in enumerate(lancamentos_dia, start=1):
        if lancamento["tipo"] == "credito":
            soma_creditos += lancamento["valor"]
        else:
            soma_debitos += lancamento["valor"]
        linhas.append(_linha(CNAB_DETALHE_E[1], {
            "banco": conta["banco"], "lote": 1, "registro": "3", "num_registro": indice,
            "segmento": "E", "cnab": "", "tipo_inscricao": 2, "inscricao": CNPJ,
            "convenio": CONVENIO, "agencia": conta["agencia"], "agencia_dv": "",
            "conta": conta["conta"], "conta_dv": conta["digito"], "dv": "",
            "nome_empresa": EMPRESA, "cnab2": "", "natureza": lancamento.get("natureza", "DPV"),
            "tipo_complemento": 0, "complemento": "", "cpmf": "N",
            "data_contabil": lancamento["data"], "data_lancamento": lancamento["data"],
            "valor": lancamento["valor"],
            "tipo_lancamento": "C" if lancamento["tipo"] == "credito" else "D",
            "categoria": int(lancamento.get("categoria", "201")),
            "codigo_historico": lancamento.get("categoria", "201"),
            "historico": lancamento["historico"], "documento": lancamento["documento"],
        }, CNAB_DETALHE_E[0]))

    linhas.append(_linha(CNAB_TRAILER_LOTE[1], {
        "banco": conta["banco"], "lote": 1, "registro": "5", "cnab": "", "brancos1": "",
        "data_saldo_final": dia, "valor_saldo_final": saldo_final,
        "situacao_saldo_final": "C" if saldo_final >= 0 else "D",
        "posicao_saldo_final": "F", "qtd_registros": len(lancamentos_dia) + 2,
        "soma_debitos": soma_debitos, "soma_creditos": soma_creditos, "brancos2": "",
    }, CNAB_TRAILER_LOTE[0]))

    linhas.append(_linha(CNAB_TRAILER_ARQUIVO[1], {
        "banco": conta["banco"], "lote": 9999, "registro": "9", "cnab": "",
        "qtd_lotes": 1, "qtd_registros": len(linhas) + 1, "qtd_contas": 1, "cnab2": "",
    }, CNAB_TRAILER_ARQUIVO[0]))
    return linhas
