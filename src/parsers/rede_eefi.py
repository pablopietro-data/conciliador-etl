"""Parser do EEFI da Rede: extrato financeiro em posições fixas."""

from __future__ import annotations

from decimal import Decimal

from layouts import (
    REDE_EEFI_030,
    REDE_EEFI_032,
    REDE_EEFI_034,
    REDE_EEFI_035,
    REDE_EEFI_052,
    BANDEIRA_REDE,
    le_alfa,
    le_data,
    le_num,
    le_valor,
)
from parsers.base import montar_arquivo, montar_liquidacao, montar_rejeicao, montar_taxa

LAYOUT = "rede_eefi"
TAMANHOS = {"030": REDE_EEFI_030[0], "032": REDE_EEFI_032[0], "034": REDE_EEFI_034[0],
            "035": REDE_EEFI_035[0], "052": REDE_EEFI_052[0]}


def parse(arquivo: str, linhas: list[str], tamanho: int) -> dict:
    vendas, liquidacoes, taxas, rejeicoes = [], [], [], []
    meta = montar_arquivo(arquivo=arquivo, layout=LAYOUT, adquirente="Rede", bytes=tamanho,
                          linhas=len(linhas))
    pv = ""
    detalhes = 0

    for numero, linha in enumerate(linhas, start=1):
        if not linha.strip():
            continue
        tipo = linha[:3]
        esperado = TAMANHOS.get(tipo)
        if esperado is None:
            rejeicoes.append(montar_rejeicao(arquivo, LAYOUT, numero,
                                             f"tipo de registro desconhecido: {tipo!r}",
                                             linha, tipo))
            continue
        if len(linha) < esperado:
            rejeicoes.append(montar_rejeicao(
                arquivo, LAYOUT, numero,
                f"linha com {len(linha)} posições, layout {tipo} pede {esperado}",
                linha, tipo))
            continue
        try:
            if tipo == "030":
                pv = str(le_num(linha, 82, 90))
                meta["estabelecimento"] = le_alfa(linha, 54, 75)
                meta["data_referencia"] = le_data(linha, 4, 11)
            elif tipo == "032":
                pv = le_alfa(linha, 4, 12)
            elif tipo == "034":
                detalhes += 1
                bruto = le_valor(linha, 95, 109)
                valor_taxa = le_valor(linha, 110, 124)
                valor = le_valor(linha, 32, 46)
                pct = (valor_taxa / bruto).quantize(Decimal("0.0001")) if bruto else Decimal("0.00")
                liquidacoes.append(montar_liquidacao(
                    layout=LAYOUT, arquivo=arquivo, linha=numero, adquirente="Rede",
                    banco=str(le_num(linha, 48, 50)), agencia=str(le_num(linha, 51, 56)),
                    conta=str(le_num(linha, 57, 67)),
                    estabelecimento=meta.get("estabelecimento", ""), pv=str(le_num(linha, 4, 12)),
                    documento=f"OC{le_num(linha, 13, 23)}", resumo=str(le_num(linha, 76, 84)),
                    data_lancamento=le_data(linha, 24, 31), data_movimento=le_data(linha, 68, 75),
                    valor=valor, tipo="credito",
                    historico=f"CREDITO REDE RV {le_num(linha, 76, 84)}",
                ))
                taxas.append(montar_taxa(
                    layout=LAYOUT, arquivo=arquivo, linha=numero, adquirente="Rede",
                    estabelecimento=meta.get("estabelecimento", ""), pv=str(le_num(linha, 4, 12)),
                    modalidade="cartao_debito",
                    bandeira=BANDEIRA_REDE.get(le_alfa(linha, 93, 93), ""),
                    tipo="mdr", data_referencia=le_data(linha, 85, 92),
                    valor=valor_taxa, pct=pct, base=bruto,
                    motivo="taxa de desconto do RV", resumo=str(le_num(linha, 76, 84)),
                ))
            elif tipo == "035":
                detalhes += 1
                motivo = le_alfa(linha, 48, 75)
                valor = le_valor(linha, 30, 44)
                taxas.append(montar_taxa(
                    layout=LAYOUT, arquivo=arquivo, linha=numero, adquirente="Rede",
                    estabelecimento=meta.get("estabelecimento", ""), pv=str(le_num(linha, 4, 12)),
                    tipo="chargeback" if "CHARGEBACK" in motivo.upper() else "ajuste",
                    data_referencia=le_data(linha, 22, 29), valor=valor,
                    base=le_valor(linha, 209, 223), motivo=motivo,
                    resumo=str(le_num(linha, 13, 21)),
                ))
            elif tipo == "052":
                meta["registros_declarados"] = le_num(linha, 8, 13)
                meta["valor_declarado"] = le_valor(linha, 27, 41)
        except ValueError as erro:
            rejeicoes.append(montar_rejeicao(arquivo, LAYOUT, numero, str(erro), linha, tipo))

    meta["registros_detalhe"] = detalhes
    meta["status"] = "ok" if (liquidacoes or taxas) else "sem_movimento"
    return {"vendas": vendas, "liquidacoes": liquidacoes, "taxas": taxas,
            "rejeicoes": rejeicoes, "arquivo": meta}
