"""Base dos parsers: leitura do arquivo, detecção de layout e linha canônica."""

from __future__ import annotations

import hashlib
from datetime import date
from decimal import Decimal
from pathlib import Path


class ErroDeLayout(Exception):
    """Linha que não dá para ler no layout declarado."""


def chave(*partes) -> str:
    texto = "|".join(str(p) for p in partes)
    return hashlib.sha1(texto.encode("utf-8")).hexdigest()[:20]


def ler_arquivo(caminho: Path):
    """Devolve (linhas, bytes). Linha vazia no fim do arquivo não conta."""
    bruto = caminho.read_bytes()
    texto = bruto.decode("ascii", errors="replace")
    linhas = texto.replace("\r\n", "\n").replace("\r", "\n").split("\n")
    if linhas and linhas[-1] == "":
        linhas.pop()
    return linhas, len(bruto)


def detectar_layout(nome: str, primeira: str) -> str:
    """Descobre o layout pelo conteúdo, não pelo nome do arquivo."""
    primeira = primeira.rstrip()
    if primeira.startswith("00,"):
        return "rede_eevd"
    if primeira.startswith("030"):
        return "rede_eefi"
    if len(primeira) >= 50 and primeira[0] == "0" and primeira[42:47].strip() == "Cielo":
        return "cielo"
    if len(primeira) >= 8 and primeira[0:3].isdigit() and primeira[3:7] == "0000" \
            and primeira[7] == "0":
        return "cnab240"
    if nome.startswith("rede_eevd"):
        return "rede_eevd"
    if nome.startswith("rede_eefi"):
        return "rede_eefi"
    if nome.startswith("cielo"):
        return "cielo"
    if nome.startswith("cnab"):
        return "cnab240"
    return "desconhecido"


def montar_venda(**campos) -> dict:
    padrao = {
        "fonte": "adquirente", "layout": "", "arquivo": "", "linha": 0,
        "adquirente": "", "estabelecimento": "", "pv": "", "nsu": "",
        "autorizacao": "", "tid": "", "cartao_final": "", "bin_cartao": "",
        "data_venda": None, "hora_venda": "", "data_prevista": None,
        "data_liquidacao": None, "modalidade": "", "parcelas": 1, "bandeira": "",
        "valor_bruto": Decimal("0.00"), "valor_taxa": Decimal("0.00"),
        "valor_liquido": Decimal("0.00"), "taxa_pct": Decimal("0.00"),
        "status": "aprovada", "resumo": "", "lote": "",
    }
    padrao.update(campos)
    padrao["chave"] = chave("venda", padrao["layout"], padrao["adquirente"], padrao["pv"],
                            padrao["nsu"], padrao["data_venda"], padrao["valor_bruto"])
    return padrao


def montar_liquidacao(**campos) -> dict:
    padrao = {
        "fonte": "adquirente", "layout": "", "arquivo": "", "linha": 0,
        "adquirente": "", "banco": "", "agencia": "", "conta": "",
        "estabelecimento": "", "pv": "", "documento": "", "resumo": "",
        "data_lancamento": None, "data_movimento": None,
        "valor": Decimal("0.00"), "tipo": "credito", "historico": "",
        "nsu_ref": "", "saldo_apos": None,
    }
    padrao.update(campos)
    padrao["chave"] = chave("liquido", padrao["layout"], padrao["banco"], padrao["conta"],
                            padrao["documento"], padrao["data_lancamento"],
                            padrao["valor"], padrao["tipo"])
    return padrao


def montar_taxa(**campos) -> dict:
    padrao = {
        "fonte": "adquirente", "layout": "", "arquivo": "", "linha": 0,
        "adquirente": "", "estabelecimento": "", "pv": "", "modalidade": "",
        "bandeira": "", "tipo": "mdr", "data_referencia": None,
        "valor": Decimal("0.00"), "pct": Decimal("0.00"), "base": Decimal("0.00"),
        "motivo": "", "nsu_ref": "", "resumo": "",
    }
    padrao.update(campos)
    padrao["chave"] = chave("taxa", padrao["layout"], padrao["tipo"], padrao["resumo"],
                            padrao["data_referencia"], padrao["valor"], padrao["motivo"])
    return padrao


def montar_arquivo(**campos) -> dict:
    padrao = {
        "arquivo": "", "layout": "", "adquirente": "", "banco": "", "conta": "",
        "data_referencia": None, "bytes": 0, "linhas": 0,
        "registros_declarados": None, "valor_declarado": None,
        "saldo_inicial": None, "saldo_final": None, "hash_sha256": "",
        "status": "ok",
    }
    padrao.update(campos)
    return padrao


def montar_rejeicao(arquivo, layout, linha, motivo, conteudo="", tipo_registro="") -> dict:
    return {
        "arquivo": arquivo, "layout": layout, "linha": linha,
        "tipo_registro": tipo_registro, "motivo": motivo,
        "conteudo": conteudo[:120], "chave": chave("rejeicao", arquivo, linha, motivo),
    }


def iso(valor):
    if isinstance(valor, date):
        return valor.isoformat()
    return valor
