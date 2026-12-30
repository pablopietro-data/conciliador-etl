"""Parser do Extrato Eletrônico da Cielo (layout 015): arquivos 03 e 04."""

from __future__ import annotations

from decimal import Decimal

from layouts import BANDEIRA_CIELO, FORMA_PAGAMENTO_CIELO, le_alfa, le_data, le_num, le_valor
from parsers.base import montar_arquivo, montar_liquidacao, montar_rejeicao, montar_taxa, montar_venda

LAYOUT = "cielo"
TAMANHOS = {"0": 250, "D": 400, "E": 760, "9": 80}


def _data_aaaammdd(texto: str):
    from datetime import date
    texto = texto.strip()
    if not texto or set(texto) <= {"0"}:
        return None
    if len(texto) != 8 or not texto.isdigit():
        raise ValueError(f"data inválida: {texto!r}")
    return date(int(texto[0:4]), int(texto[4:6]), int(texto[6:8]))


def _percentual(texto: str) -> Decimal:
    texto = texto.strip()
    if not texto:
        return Decimal("0.00")
    if not texto.isdigit():
        raise ValueError(f"percentual inválido: {texto!r}")
    return (Decimal(int(texto)) / 100000).quantize(Decimal("0.00001"))


def parse(arquivo: str, linhas: list[str], tamanho: int) -> dict:
    vendas, liquidacoes, taxas, rejeicoes = [], [], [], []
    meta = montar_arquivo(arquivo=arquivo, layout=LAYOUT, adquirente="Cielo", bytes=tamanho,
                          linhas=len(linhas))
    opcao = "03"
    detalhes = 0

    for numero, linha in enumerate(linhas, start=1):
        if not linha.strip():
            continue
        tipo = linha[0]
        esperado = TAMANHOS.get(tipo)
        if esperado is None:
            rejeicoes.append(montar_rejeicao(arquivo, LAYOUT, numero,
                                             f"tipo de registro desconhecido: {tipo!r}",
                                             linha, tipo))
            continue
        if len(linha) < esperado:
            rejeicoes.append(montar_rejeicao(
                arquivo, LAYOUT, numero,
                f"linha com {len(linha)} posições, registro {tipo} pede {esperado}",
                linha, tipo))
            continue
        try:
            if tipo == "0":
                opcao = f"{le_num(linha, 48, 49):02d}"
                meta["opcao_extrato"] = opcao
                meta["estabelecimento"] = le_alfa(linha, 2, 11)
                meta["data_referencia"] = _data_aaaammdd(le_alfa(linha, 12, 19))
            elif tipo == "E":
                if opcao == "04":
                    continue  # no arquivo 04 o E detalha a UR já liquidada no D
                detalhes += 1
                bandeira = le_alfa(linha, 493, 495)
                modalidade = FORMA_PAGAMENTO_CIELO.get(le_alfa(linha, 156, 158), "")
                if not modalidade:
                    modalidade = {"001": "cartao_debito", "002": "cartao_credito",
                                  "003": "cartao_parcelado"}.get(le_alfa(linha, 554, 556), "")
                bruto = le_valor(linha, 262, 274)
                liquido = le_valor(linha, 276, 288)
                taxa = le_valor(linha, 332, 344)
                pct = _percentual(le_alfa(linha, 242, 246))
                vendas.append(montar_venda(
                    layout=LAYOUT, arquivo=arquivo, linha=numero, adquirente="Cielo",
                    estabelecimento=meta.get("estabelecimento", ""),
                    pv=le_alfa(linha, 2, 11), nsu=le_alfa(linha, 176, 181),
                    autorizacao=le_alfa(linha, 22, 27), tid=le_alfa(linha, 192, 211),
                    cartao_final=le_alfa(linha, 172, 175), bin_cartao=le_alfa(linha, 166, 171),
                    data_venda=le_data(linha, 566, 573),
                    hora=le_alfa(linha, 471, 476),
                    data_prevista=le_data(linha, 630, 637),
                    data_liquidacao=le_data(linha, 582, 589),
                    modalidade=modalidade,
                    parcelas=max(1, le_num(linha, 20, 21)),
                    bandeira=BANDEIRA_CIELO.get(bandeira, ""),
                    valor_bruto=bruto, valor_taxa=taxa, valor_liquido=liquido, taxa_pct=pct,
                    status="rejeitada" if le_alfa(linha, 164, 164) == "S" else "aprovada",
                    resumo=le_alfa(linha, 598, 604), lote=le_alfa(linha, 598, 604),
                ))
                taxas.append(montar_taxa(
                    layout=LAYOUT, arquivo=arquivo, linha=numero, adquirente="Cielo",
                    estabelecimento=meta.get("estabelecimento", ""),
                    pv=le_alfa(linha, 2, 11), modalidade=modalidade,
                    bandeira=BANDEIRA_CIELO.get(bandeira, ""), tipo="mdr",
                    data_referencia=le_data(linha, 566, 573),
                    valor=taxa, pct=pct, base=bruto, motivo="MDR da venda",
                    nsu_ref=le_alfa(linha, 176, 181), resumo=le_alfa(linha, 598, 604),
                ))
            elif tipo == "D":
                detalhes += 1
                chave_ur = le_alfa(linha, 152, 251)
                resumo = chave_ur.split("|")[-1] if "|" in chave_ur else chave_ur
                liquidacoes.append(montar_liquidacao(
                    layout=LAYOUT, arquivo=arquivo, linha=numero, adquirente="Cielo",
                    banco=le_alfa(linha, 114, 117), agencia=le_alfa(linha, 118, 122),
                    conta=le_alfa(linha, 123, 142),
                    estabelecimento=meta.get("estabelecimento", ""),
                    pv=le_alfa(linha, 2, 11), documento=f"UR{chave_ur}",
                    resumo=resumo, data_lancamento=le_data(linha, 268, 275),
                    data_movimento=le_data(linha, 276, 283),
                    valor=le_valor(linha, 101, 113), tipo="credito",
                    historico=f"CREDITO CIELO UR {resumo}",
                ))
            elif tipo == "9":
                meta["registros_declarados"] = le_num(linha, 2, 12)
                meta["valor_declarado"] = le_valor(linha, 14, 30)
        except ValueError as erro:
            rejeicoes.append(montar_rejeicao(arquivo, LAYOUT, numero, str(erro), linha, tipo))

    meta["registros_detalhe"] = detalhes
    meta["status"] = "ok" if (vendas or liquidacoes) else "sem_movimento"
    return {"vendas": vendas, "liquidacoes": liquidacoes, "taxas": taxas,
            "rejeicoes": rejeicoes, "arquivo": meta}
