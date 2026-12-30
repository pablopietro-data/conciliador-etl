"""Despacho de parsers por layout."""

from __future__ import annotations

from parsers import cnab240, cielo, rede_eefi, rede_eevd

PARSERS = {
    "rede_eevd": rede_eevd.parse,
    "rede_eefi": rede_eefi.parse,
    "cielo": cielo.parse,
    "cnab240": cnab240.parse,
}

NOMES = {
    "rede_eevd": "Rede EEVD (vendas débito)",
    "rede_eefi": "Rede EEFI (financeiro)",
    "cielo": "Cielo Extrato Eletrônico 015",
    "cnab240": "CNAB 240 (extrato bancário)",
    "desconhecido": "layout não identificado",
}
