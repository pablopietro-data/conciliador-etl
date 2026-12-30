"""Parser do EEVD da Rede: extrato de vendas débito, campos separados por vírgula."""

from __future__ import annotations

from decimal import Decimal

from layouts import BANDEIRA_REDE, TRANSACAO_REDE
from parsers.base import ErroDeLayout, montar_arquivo, montar_liquidacao, montar_rejeicao, montar_taxa, montar_venda

LAYOUT = "rede_eevd"


def _campos(linha: str, spec):
    partes = linha.split(",")
    if len(partes) != len(spec):
        raise ErroDeLayout(f"{len(partes)} campos, esperado {len(spec)}")
    valores = {}
    for (nome, tamanho, tipo), bruto in zip(spec, partes):
        texto = bruto.strip()
        if tipo == "num":
            if texto and not texto.isdigit():
                raise ErroDeLayout(f"campo {nome} não numérico: {texto!r}")
            valores[nome] = int(texto) if texto else 0
        elif tipo == "valor":
            if texto and not texto.isdigit():
                raise ErroDeLayout(f"valor {nome} não numérico: {texto!r}")
            valores[nome] = (Decimal(int(texto)) / 100).quantize(Decimal("0.01")) if texto else Decimal("0.00")
        elif tipo == "data":
            if not texto or set(texto) <= {"0"}:
                valores[nome] = None
            else:
                from datetime import date
                if len(texto) != 8 or not texto.isdigit():
                    raise ErroDeLayout(f"data {nome} inválida: {texto!r}")
                valores[nome] = date(int(texto[4:8]), int(texto[2:4]), int(texto[0:2]))
        else:
            valores[nome] = texto
    return valores


def parse(arquivo: str, linhas: list[str], tamanho: int) -> dict:
    from layouts import EEVD_REGISTROS

    vendas, liquidacoes, taxas, rejeicoes = [], [], [], []
    meta = montar_arquivo(arquivo=arquivo, layout=LAYOUT, adquirente="Rede", bytes=tamanho,
                          linhas=len(linhas))
    pv = ""
    data_arquivo = None
    detalhes = 0

    for numero, linha in enumerate(linhas, start=1):
        if not linha.strip():
            continue
        tipo = linha[:2]
        spec = EEVD_REGISTROS.get(tipo)
        if spec is None:
            rejeicoes.append(montar_rejeicao(arquivo, LAYOUT, numero,
                                             f"tipo de registro desconhecido: {tipo!r}",
                                             linha, tipo))
            continue
        try:
            campos = _campos(linha, spec)
        except ErroDeLayout as erro:
            rejeicoes.append(montar_rejeicao(arquivo, LAYOUT, numero, str(erro), linha, tipo))
            continue

        if tipo == "00":
            pv = str(campos["pv_matriz"])
            data_arquivo = campos["data_movimento"]
            meta["estabelecimento"] = campos["nome_comercial"]
            meta["data_referencia"] = campos["data_movimento"]
        elif tipo == "01":
            # resumo de vendas: é a promessa de crédito do RV, não o crédito em si.
            # A liquidação da Rede entra pelo EEFI 034 e pelo extrato bancário.
            meta.setdefault("resumos", []).append({
                "rv": str(campos["rv"]), "data_credito": str(campos["data_credito"]),
                "valor": str(campos["valor_liquido"])})
        elif tipo == "05":
            detalhes += 1
            bruto = campos["valor_bruto"]
            desconto = campos["valor_desconto"]
            liquidacoes_ok = campos["valor_liquido"]
            pct = (desconto / bruto).quantize(Decimal("0.0001")) if bruto else Decimal("0.00")
            vendas.append(montar_venda(
                layout=LAYOUT, arquivo=arquivo, linha=numero, adquirente="Rede",
                estabelecimento=meta.get("estabelecimento", ""), pv=pv,
                nsu=str(campos["nsu"]), cartao_final=campos["cartao"][-4:],
                bin_cartao=campos["cartao"][:6], data_venda=campos["data_cv"],
                hora=str(campos["hora"]).zfill(6), data_prevista=campos["data_credito"],
                data_liquidacao=campos["data_credito"],
                modalidade=TRANSACAO_REDE.get(campos["tipo_transacao"], "cartao_debito"),
                parcelas=1, bandeira=BANDEIRA_REDE.get(campos["bandeira"], ""),
                valor_bruto=bruto, valor_taxa=desconto, valor_liquido=liquidacoes_ok,
                taxa_pct=pct, status="aprovada" if campos["status"] == 1 else "cancelada",
                resumo=str(campos["rv"]), lote=str(campos["rv"]),
            ))
        elif tipo == "08":
            taxas.append(montar_taxa(
                layout=LAYOUT, arquivo=arquivo, linha=numero, adquirente="Rede",
                estabelecimento=meta.get("estabelecimento", ""), pv=pv,
                tipo="cancelamento", data_referencia=campos["data_cv"],
                valor=campos["valor_cancelamento"], base=campos["valor_bruto"],
                motivo=f"motivo {campos['motivo']}", resumo=str(campos["rv"]),
            ))
        elif tipo == "04":
            meta["registros_declarados"] = campos["qtd_registros"]
            meta["valor_declarado"] = campos["valor_liquido"]

    if not meta.get("data_referencia"):
        meta["data_referencia"] = data_arquivo
    meta["registros_detalhe"] = detalhes
    meta["status"] = "ok" if (vendas or liquidacoes) else "sem_movimento"
    return {"vendas": vendas, "liquidacoes": liquidacoes, "taxas": taxas,
            "rejeicoes": rejeicoes, "arquivo": meta}
