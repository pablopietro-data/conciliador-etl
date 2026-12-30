"""Parser do extrato bancário em CNAB 240 (extrato para conciliação)."""

from __future__ import annotations

from layouts import (
    CNAB_DETALHE_E,
    CNAB_HEADER_ARQUIVO,
    CNAB_HEADER_LOTE,
    CNAB_TRAILER_ARQUIVO,
    CNAB_TRAILER_LOTE,
    le_alfa,
    le_data,
    le_num,
    le_valor,
)
from parsers.base import montar_arquivo, montar_liquidacao, montar_rejeicao

LAYOUT = "cnab240"
ADQUIRENTE_POR_HISTORICO = {"REDE": "Rede", "CIELO": "Cielo"}


def parse(arquivo: str, linhas: list[str], tamanho: int) -> dict:
    liquidacoes, rejeicoes = [], []
    meta = montar_arquivo(arquivo=arquivo, layout=LAYOUT, bytes=tamanho, linhas=len(linhas))
    detalhes = 0

    for numero, linha in enumerate(linhas, start=1):
        if not linha.strip():
            continue
        if len(linha) < 240:
            rejeicoes.append(montar_rejeicao(
                arquivo, LAYOUT, numero,
                f"registro com {len(linha)} posições, o padrão pede 240",
                linha, linha[7:8]))
            continue
        if any(ord(c) < 32 or c == "\ufffd" for c in linha):
            rejeicoes.append(montar_rejeicao(
                arquivo, LAYOUT, numero,
                "caractere de controle ou fora do ASCII no registro",
                linha.replace("\x00", " "), linha[7:8]))
            continue
        try:
            tipo = linha[7]
            if tipo == "0":
                meta["banco"] = le_alfa(linha, 1, 3)
                meta["conta"] = le_alfa(linha, 59, 70)
                meta["agencia"] = le_alfa(linha, 53, 57)
                meta["estabelecimento"] = le_alfa(linha, 73, 102)
                meta["data_referencia"] = le_data(linha, 144, 151)
            elif tipo == "1":
                meta["saldo_inicial"] = le_valor(linha, 151, 168)
                if not meta.get("conta"):
                    meta["banco"] = le_alfa(linha, 1, 3)
                    meta["conta"] = le_alfa(linha, 59, 70)
                    meta["agencia"] = le_alfa(linha, 53, 57)
                if not meta.get("estabelecimento"):
                    meta["estabelecimento"] = le_alfa(linha, 73, 102)
                if not meta.get("data_referencia"):
                    meta["data_referencia"] = le_data(linha, 143, 150)
            elif tipo == "3":
                detalhes += 1
                if le_alfa(linha, 14, 14) != "E":
                    continue
                historico = le_alfa(linha, 177, 201)
                documento = le_alfa(linha, 202, 240)
                resumo = ""
                if documento.upper().startswith("LIQ"):
                    resumo = documento[3:].strip()
                adquirente = ""
                for marca, nome in ADQUIRENTE_POR_HISTORICO.items():
                    if marca in historico.upper():
                        adquirente = nome
                liquidacoes.append(montar_liquidacao(
                    fonte="banco", layout=LAYOUT, arquivo=arquivo, linha=numero,
                    adquirente=adquirente, banco=meta.get("banco", ""),
                    agencia=meta.get("agencia", ""), conta=meta.get("conta", ""),
                    estabelecimento=meta.get("estabelecimento", ""), pv="",
                    documento=documento, resumo=resumo,
                    data_lancamento=le_data(linha, 143, 150),
                    data_movimento=le_data(linha, 135, 142),
                    valor=le_valor(linha, 151, 168),
                    tipo="credito" if le_alfa(linha, 169, 169) == "C" else "debito",
                    historico=historico,
                ))
            elif tipo == "5":
                meta["saldo_final"] = le_valor(linha, 151, 168)
                meta["registros_declarados"] = le_num(linha, 171, 176)
                meta["valor_declarado"] = le_valor(linha, 195, 212)
            elif tipo == "9":
                meta["registros_arquivo"] = le_num(linha, 24, 29)
        except ValueError as erro:
            rejeicoes.append(montar_rejeicao(arquivo, LAYOUT, numero, str(erro), linha, linha[7:8]))

    meta["registros_detalhe"] = detalhes
    meta["status"] = "ok" if liquidacoes else "sem_movimento"
    return {"vendas": [], "liquidacoes": liquidacoes, "taxas": [], "rejeicoes": rejeicoes,
            "arquivo": meta}
