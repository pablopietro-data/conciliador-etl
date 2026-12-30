"""Especificação dos layouts usados nos arquivos de extrato.

Cada layout é descrito campo a campo com posição inicial e final (base 1,
inclusive), do jeito que o manual do adquirente ou o padrão FEBRABAN publica.
A mesma especificação é usada pelo gerador (para escrever) e pelo parser (para
ler): se uma posição muda aqui, muda dos dois lados e os testes acusam.

Fontes e o que é fiel ao manual e o que é ilustrativo: docs/layouts.md.
"""

from __future__ import annotations

from datetime import date
from decimal import Decimal

# --------------------------------------------------------------------------
# utilitários de campo
# --------------------------------------------------------------------------

CENTAVO = Decimal("0.01")


def recorta(linha: str, ini: int, fim: int) -> str:
    """Campo de posição ini..fim (base 1, inclusive)."""
    return linha[ini - 1:fim]


def le_alfa(linha: str, ini: int, fim: int) -> str:
    return recorta(linha, ini, fim).strip()


def le_num(linha: str, ini: int, fim: int) -> int:
    texto = recorta(linha, ini, fim).strip()
    if not texto:
        return 0
    if not texto.isdigit():
        raise ValueError(f"campo numérico inválido em {ini}-{fim}: {texto!r}")
    return int(texto)


def le_valor(linha: str, ini: int, fim: int) -> Decimal:
    """Valor com dois decimais implícitos, sem separador (9(13)V99)."""
    texto = recorta(linha, ini, fim).strip()
    if not texto:
        return Decimal("0.00")
    if not texto.isdigit():
        raise ValueError(f"valor inválido em {ini}-{fim}: {texto!r}")
    return (Decimal(int(texto)) / 100).quantize(CENTAVO)


def le_data(linha: str, ini: int, fim: int):
    """Data DDMMAAAA. Campo zerado ou em branco vira None."""
    texto = recorta(linha, ini, fim).strip()
    if not texto or set(texto) <= {"0"}:
        return None
    if len(texto) != 8 or not texto.isdigit():
        raise ValueError(f"data inválida em {ini}-{fim}: {texto!r}")
    dia, mes, ano = int(texto[0:2]), int(texto[2:4]), int(texto[4:8])
    return date(ano, mes, dia)


def escreve_num(valor: int, tamanho: int) -> str:
    texto = str(int(valor))
    if len(texto) > tamanho:
        raise ValueError(f"número {valor} não cabe em {tamanho} posições")
    return texto.rjust(tamanho, "0")


def escreve_alfa(texto: str, tamanho: int) -> str:
    return texto[:tamanho].ljust(tamanho, " ")


def escreve_valor(valor: Decimal, tamanho: int) -> str:
    centavos = int((Decimal(valor).quantize(CENTAVO) * 100).to_integral_value())
    texto = str(abs(centavos))
    if len(texto) > tamanho:
        raise ValueError(f"valor {valor} não cabe em {tamanho} posições")
    return texto.rjust(tamanho, "0")


def escreve_data(valor, tamanho: int = 8) -> str:
    if not valor:
        return "0" * tamanho
    return valor.strftime("%d%m%Y")


def data_aaaammdd(valor) -> str:
    return valor.strftime("%Y%m%d") if valor else "0" * 8


# --------------------------------------------------------------------------
# CNAB 240 - extrato de conta corrente para conciliação bancária
# (FEBRABAN, layout de arquivo 103, lote 033, segmento E)
# --------------------------------------------------------------------------

CNAB_HEADER_ARQUIVO = (240, [
    ("banco", 1, 3, "num"),
    ("lote", 4, 7, "num"),
    ("registro", 8, 8, "alfa"),
    ("cnab", 9, 17, "alfa"),
    ("tipo_inscricao", 18, 18, "num"),
    ("inscricao", 19, 32, "alfa"),
    ("convenio", 33, 52, "alfa"),
    ("agencia", 53, 57, "num"),
    ("agencia_dv", 58, 58, "alfa"),
    ("conta", 59, 70, "num"),
    ("conta_dv", 71, 71, "alfa"),
    ("dv", 72, 72, "alfa"),
    ("nome_empresa", 73, 102, "alfa"),
    ("nome_banco", 103, 132, "alfa"),
    ("cnab2", 133, 142, "alfa"),
    ("codigo_remessa_retorno", 143, 143, "num"),
    ("data_geracao", 144, 151, "data"),
    ("hora_geracao", 152, 157, "num"),
    ("nsa", 158, 163, "num"),
    ("versao_layout", 164, 166, "num"),
    ("densidade", 167, 171, "num"),
    ("reservado_banco", 172, 191, "alfa"),
    ("reservado_empresa", 192, 211, "alfa"),
    ("cnab3", 212, 240, "alfa"),
])

CNAB_HEADER_LOTE = (240, [
    ("banco", 1, 3, "num"),
    ("lote", 4, 7, "num"),
    ("registro", 8, 8, "alfa"),
    ("operacao", 9, 9, "alfa"),
    ("servico", 10, 11, "num"),
    ("forma_lancamento", 12, 13, "num"),
    ("versao_lote", 14, 16, "num"),
    ("cnab", 17, 17, "alfa"),
    ("tipo_inscricao", 18, 18, "num"),
    ("inscricao", 19, 32, "alfa"),
    ("convenio", 33, 52, "alfa"),
    ("agencia", 53, 57, "num"),
    ("agencia_dv", 58, 58, "alfa"),
    ("conta", 59, 70, "num"),
    ("conta_dv", 71, 71, "alfa"),
    ("dv", 72, 72, "alfa"),
    ("nome_empresa", 73, 102, "alfa"),
    ("cnab2", 103, 142, "alfa"),
    ("data_saldo_inicial", 143, 150, "data"),
    ("valor_saldo_inicial", 151, 168, "valor"),
    ("situacao_saldo_inicial", 169, 169, "alfa"),
    ("posicao_saldo_inicial", 170, 170, "alfa"),
    ("moeda", 171, 173, "alfa"),
    ("sequencia_extrato", 174, 178, "num"),
    ("cnab3", 179, 240, "alfa"),
])

CNAB_DETALHE_E = (240, [
    ("banco", 1, 3, "num"),
    ("lote", 4, 7, "num"),
    ("registro", 8, 8, "alfa"),
    ("num_registro", 9, 13, "num"),
    ("segmento", 14, 14, "alfa"),
    ("cnab", 15, 17, "alfa"),
    ("tipo_inscricao", 18, 18, "num"),
    ("inscricao", 19, 32, "alfa"),
    ("convenio", 33, 52, "alfa"),
    ("agencia", 53, 57, "num"),
    ("agencia_dv", 58, 58, "alfa"),
    ("conta", 59, 70, "num"),
    ("conta_dv", 71, 71, "alfa"),
    ("dv", 72, 72, "alfa"),
    ("nome_empresa", 73, 102, "alfa"),
    ("cnab2", 103, 108, "alfa"),
    ("natureza", 109, 111, "alfa"),
    ("tipo_complemento", 112, 113, "num"),
    ("complemento", 114, 133, "alfa"),
    ("cpmf", 134, 134, "alfa"),
    ("data_contabil", 135, 142, "data"),
    ("data_lancamento", 143, 150, "data"),
    ("valor", 151, 168, "valor"),
    ("tipo_lancamento", 169, 169, "alfa"),
    ("categoria", 170, 172, "num"),
    ("codigo_historico", 173, 176, "alfa"),
    ("historico", 177, 201, "alfa"),
    ("documento", 202, 240, "alfa"),
])

CNAB_TRAILER_LOTE = (240, [
    ("banco", 1, 3, "num"),
    ("lote", 4, 7, "num"),
    ("registro", 8, 8, "alfa"),
    ("cnab", 9, 17, "alfa"),
    ("brancos1", 18, 142, "alfa"),
    ("data_saldo_final", 143, 150, "data"),
    ("valor_saldo_final", 151, 168, "valor"),
    ("situacao_saldo_final", 169, 169, "alfa"),
    ("posicao_saldo_final", 170, 170, "alfa"),
    ("qtd_registros", 171, 176, "num"),
    ("soma_debitos", 177, 194, "valor"),
    ("soma_creditos", 195, 212, "valor"),
    ("brancos2", 213, 240, "alfa"),
])

CNAB_TRAILER_ARQUIVO = (240, [
    ("banco", 1, 3, "num"),
    ("lote", 4, 7, "num"),
    ("registro", 8, 8, "alfa"),
    ("cnab", 9, 17, "alfa"),
    ("qtd_lotes", 18, 23, "num"),
    ("qtd_registros", 24, 29, "num"),
    ("qtd_contas", 30, 35, "num"),
    ("cnab2", 36, 240, "alfa"),
])

# --------------------------------------------------------------------------
# Rede - Extrato Eletrônico Financeiro (EEFI)
# --------------------------------------------------------------------------

REDE_EEFI_030 = (125, [
    ("tipo", 1, 3, "alfa"),
    ("data_emissao", 4, 11, "data"),
    ("adquirente", 12, 19, "alfa"),
    ("descricao", 20, 53, "alfa"),
    ("nome_comercial", 54, 75, "alfa"),
    ("sequencia", 76, 81, "num"),
    ("pv", 82, 90, "num"),
    ("tipo_processamento", 91, 105, "alfa"),
    ("versao", 106, 125, "alfa"),
])

REDE_EEFI_032 = (34, [
    ("tipo", 1, 3, "alfa"),
    ("pv", 4, 12, "alfa"),
    ("nome_comercial", 13, 34, "alfa"),
])

REDE_EEFI_034 = (140, [
    ("tipo", 1, 3, "alfa"),
    ("pv", 4, 12, "num"),
    ("documento", 13, 23, "num"),
    ("data_lancamento", 24, 31, "data"),
    ("valor", 32, 46, "valor"),
    ("indicador", 47, 47, "alfa"),
    ("banco", 48, 50, "num"),
    ("agencia", 51, 56, "num"),
    ("conta", 57, 67, "num"),
    ("data_movimento", 68, 75, "data"),
    ("rv", 76, 84, "num"),
    ("data_rv", 85, 92, "data"),
    ("bandeira", 93, 93, "alfa"),
    ("tipo_transacao", 94, 94, "num"),
    ("valor_bruto_rv", 95, 109, "valor"),
    ("valor_taxa", 110, 124, "valor"),
    ("parcela", 125, 129, "alfa"),
    ("status_credito", 130, 131, "alfa"),
    ("pv_original", 132, 140, "num"),
])

REDE_EEFI_035 = (300, [
    ("tipo", 1, 3, "alfa"),
    ("pv_ajustado", 4, 12, "num"),
    ("rv_ajustado", 13, 21, "num"),
    ("data_ajuste", 22, 29, "data"),
    ("valor_ajuste", 30, 44, "valor"),
    ("indicador", 45, 45, "alfa"),
    ("motivo_codigo", 46, 47, "num"),
    ("motivo", 48, 75, "alfa"),
    ("cartao", 76, 91, "num"),
    ("data_transacao", 92, 99, "data"),
    ("rv_original", 100, 108, "num"),
    ("referencia", 109, 123, "alfa"),
    ("data_carta", 124, 131, "data"),
    ("mes_referencia", 132, 137, "num"),
    ("pv_original", 138, 146, "num"),
    ("data_rv_original", 147, 154, "alfa"),
    ("valor_transacao", 155, 169, "valor"),
    ("tipo_ajuste", 170, 170, "alfa"),
    ("data_credito", 171, 178, "data"),
    ("novo_valor_parcela", 179, 193, "valor"),
    ("valor_original_parcela", 194, 208, "valor"),
    ("valor_bruto_rv_original", 209, 223, "valor"),
    ("valor_cancelamento", 224, 238, "valor"),
    ("nsu", 239, 250, "num"),
    ("autorizacao", 251, 256, "alfa"),
    ("tipo_debito", 257, 257, "alfa"),
    ("ordem_debito", 258, 268, "num"),
    ("valor_debito_total", 269, 283, "valor"),
    ("valor_pendente", 284, 298, "valor"),
    ("bandeira_origem", 299, 299, "alfa"),
    ("bandeira_ajustada", 300, 300, "alfa"),
])

REDE_EEFI_052 = (100, [
    ("tipo", 1, 3, "alfa"),
    ("qtd_matrizes", 4, 7, "num"),
    ("qtd_registros", 8, 13, "num"),
    ("pv_grupo", 14, 22, "num"),
    ("qtd_resumos", 23, 26, "num"),
    ("valor_creditos", 27, 41, "valor"),
    ("qtd_antecipados", 42, 47, "num"),
    ("valor_antecipado", 48, 62, "valor"),
    ("qtd_ajustes_credito", 63, 66, "num"),
    ("valor_ajustes_credito", 67, 81, "valor"),
    ("qtd_ajustes_debito", 82, 85, "num"),
    ("valor_ajustes_debito", 86, 100, "valor"),
])

# --------------------------------------------------------------------------
# Cielo - Extrato Eletrônico v15
# --------------------------------------------------------------------------

CIELO_HEADER = (250, [
    ("tipo", 1, 1, "alfa"),
    ("estabelecimento", 2, 11, "alfa"),
    ("data_processamento", 12, 19, "alfa"),
    ("periodo_inicial", 20, 27, "alfa"),
    ("periodo_final", 28, 35, "alfa"),
    ("sequencia", 36, 42, "num"),
    ("adquirente", 43, 47, "alfa"),
    ("opcao_extrato", 48, 49, "num"),
    ("transmissao", 50, 50, "alfa"),
    ("caixa_postal", 51, 70, "alfa"),
    ("versao", 71, 73, "alfa"),
    ("hierarquia", 74, 75, "alfa"),
    ("cadastro_completo", 76, 76, "alfa"),
    ("uso_cielo", 77, 250, "alfa"),
])

CIELO_D = (400, [
    ("tipo", 1, 1, "alfa"),
    ("estabelecimento", 2, 11, "alfa"),
    ("cnpj_titular", 12, 25, "alfa"),
    ("cnpj_movimento", 26, 39, "alfa"),
    ("cnpj_recebedor", 40, 53, "alfa"),
    ("bandeira", 54, 56, "alfa"),
    ("tipo_liquidacao", 57, 59, "alfa"),
    ("matriz_pagamento", 60, 69, "alfa"),
    ("status_pagamento", 70, 71, "alfa"),
    ("sinal_bruto", 72, 72, "alfa"),
    ("valor_bruto", 73, 85, "valor"),
    ("sinal_taxa", 86, 86, "alfa"),
    ("valor_taxa", 87, 99, "valor"),
    ("sinal_liquido", 100, 100, "alfa"),
    ("valor_liquido", 101, 113, "valor"),
    ("banco", 114, 117, "alfa"),
    ("agencia", 118, 122, "alfa"),
    ("conta", 123, 142, "alfa"),
    ("conta_dv", 143, 143, "alfa"),
    ("qtd_lancamentos", 144, 149, "num"),
    ("tipo_lancamento", 150, 151, "alfa"),
    ("chave_ur", 152, 251, "alfa"),
    ("tipo_lancamento_original", 252, 253, "alfa"),
    ("tipo_antecipacao", 254, 254, "alfa"),
    ("numero_antecipacao", 255, 263, "alfa"),
    ("taxa_antecipacao", 264, 267, "alfa"),
    ("data_pagamento", 268, 275, "alfa"),
    ("data_envio_banco", 276, 283, "alfa"),
    ("data_vencimento_original", 284, 291, "alfa"),
    ("estabelecimento_pagamento", 292, 301, "alfa"),
    ("indicador_pendente", 302, 302, "alfa"),
    ("indicador_reenvio", 303, 303, "alfa"),
    ("indicador_gravame", 304, 304, "alfa"),
    ("cnpj_negociador", 305, 318, "alfa"),
    ("indicador_saldo_aberto", 319, 319, "alfa"),
    ("uso_cielo", 320, 400, "alfa"),
])

CIELO_E = (760, [
    ("tipo", 1, 1, "alfa"),
    ("estabelecimento", 2, 11, "alfa"),
    ("bandeira_liquidacao", 12, 14, "alfa"),
    ("tipo_liquidacao", 15, 17, "alfa"),
    ("parcela", 18, 19, "num"),
    ("total_parcelas", 20, 21, "num"),
    ("autorizacao", 22, 27, "alfa"),
    ("tipo_lancamento", 28, 29, "alfa"),
    ("chave_ur", 30, 129, "alfa"),
    ("codigo_transacao", 130, 151, "alfa"),
    ("codigo_ajuste", 152, 155, "alfa"),
    ("forma_pagamento", 156, 158, "alfa"),
    ("ind_promo", 159, 159, "alfa"),
    ("ind_dcc", 160, 160, "alfa"),
    ("ind_comissao_minima", 161, 161, "alfa"),
    ("ind_recebimento_auto", 162, 162, "alfa"),
    ("ind_taxa_zero", 163, 163, "alfa"),
    ("ind_rejeitada", 164, 164, "alfa"),
    ("ind_venda_tardia", 165, 165, "alfa"),
    ("bin", 166, 171, "alfa"),
    ("cartao", 172, 175, "alfa"),
    ("nsu", 176, 181, "alfa"),
    ("nota_fiscal", 182, 191, "alfa"),
    ("tid", 192, 211, "alfa"),
    ("pedido", 212, 231, "alfa"),
    ("taxa_mdr", 232, 236, "alfa"),
    ("taxa_recebimento_auto", 237, 241, "alfa"),
    ("taxa_venda", 242, 246, "alfa"),
    ("sinal_total", 247, 247, "alfa"),
    ("valor_total", 248, 260, "valor"),
    ("sinal_bruto", 261, 261, "alfa"),
    ("valor_bruto", 262, 274, "valor"),
    ("sinal_liquido", 275, 275, "alfa"),
    ("valor_liquido", 276, 288, "valor"),
    ("sinal_comissao", 289, 289, "alfa"),
    ("valor_comissao", 290, 302, "valor"),
    ("sinal_comissao_minima", 303, 303, "alfa"),
    ("valor_comissao_minima", 304, 316, "valor"),
    ("sinal_entrada", 317, 317, "alfa"),
    ("valor_entrada", 318, 330, "valor"),
    ("sinal_tarifa_mdr", 331, 331, "alfa"),
    ("valor_tarifa_mdr", 332, 344, "valor"),
    ("sinal_receba_rapido", 345, 345, "alfa"),
    ("valor_recebimento_auto", 346, 358, "valor"),
    ("sinal_saque", 359, 359, "alfa"),
    ("valor_saque", 360, 372, "valor"),
    ("sinal_tarifa_embarque", 373, 373, "alfa"),
    ("valor_tarifa_embarque", 374, 386, "valor"),
    ("sinal_pendente", 387, 387, "alfa"),
    ("valor_pendente", 388, 400, "valor"),
    ("sinal_divida", 401, 401, "alfa"),
    ("valor_divida", 402, 414, "valor"),
    ("sinal_cobrado", 415, 415, "alfa"),
    ("valor_cobrado", 416, 428, "valor"),
    ("sinal_tarifa_admin", 429, 429, "alfa"),
    ("valor_tarifa_admin", 430, 442, "valor"),
    ("sinal_promo", 443, 443, "alfa"),
    ("valor_promo", 444, 456, "valor"),
    ("sinal_dcc", 457, 457, "alfa"),
    ("valor_dcc", 458, 470, "valor"),
    ("hora", 471, 476, "alfa"),
    ("grupo_cartoes", 477, 478, "alfa"),
    ("cnpj_recebedor", 479, 492, "alfa"),
    ("bandeira_autorizacao", 493, 495, "alfa"),
    ("codigo_unico_venda", 496, 510, "alfa"),
    ("codigo_original_venda", 511, 525, "alfa"),
    ("efeito_negociacao", 526, 540, "alfa"),
    ("canal", 541, 543, "alfa"),
    ("terminal", 544, 551, "alfa"),
    ("tipo_lancamento_original", 552, 553, "alfa"),
    ("tipo_transacao", 554, 556, "alfa"),
    ("uso_cielo1", 557, 560, "alfa"),
    ("modelo_precificacao", 561, 565, "alfa"),
    ("data_autorizacao", 566, 573, "alfa"),
    ("data_captura", 574, 581, "alfa"),
    ("data_lancamento", 582, 589, "alfa"),
    ("data_original", 590, 597, "alfa"),
    ("lote", 598, 604, "alfa"),
    ("transacao_processada", 605, 626, "alfa"),
    ("motivo_rejeicao", 627, 629, "alfa"),
    ("data_vencimento_original", 630, 637, "alfa"),
    ("matriz_pagamento", 638, 647, "alfa"),
    ("tipo_cartao", 648, 649, "alfa"),
    ("origem_cartao", 650, 650, "alfa"),
    ("ind_mdr_tipo_cartao", 651, 651, "alfa"),
    ("ind_parcelado_cliente", 652, 652, "alfa"),
    ("banco", 653, 656, "alfa"),
    ("agencia", 657, 661, "alfa"),
    ("conta", 662, 681, "alfa"),
    ("conta_dv", 682, 682, "alfa"),
    ("arn", 683, 705, "alfa"),
    ("ind_negociacao", 706, 706, "alfa"),
    ("tipo_captura", 707, 708, "alfa"),
    ("cnpj_negociador", 709, 722, "alfa"),
    ("uso_cielo2", 723, 760, "alfa"),
])

CIELO_TRAILER = (80, [
    ("tipo", 1, 1, "alfa"),
    ("total_registros", 2, 12, "num"),
    ("sinal_liquido", 13, 13, "alfa"),
    ("valor_liquido", 14, 30, "valor"),
    ("total_registros_e", 31, 41, "num"),
    ("sinal_bruto", 42, 42, "alfa"),
    ("valor_bruto", 43, 59, "valor"),
    ("uso_cielo", 60, 80, "alfa"),
])

# --------------------------------------------------------------------------
# Rede - Extrato Eletrônico de Vendas Débito (EEVD), arquivo separado por
# vírgula com campos de tamanho fixo
# --------------------------------------------------------------------------

REDE_EEVD_00 = [
    ("tipo", 2, "num"), ("pv_matriz", 9, "num"), ("data_emissao", 8, "data"),
    ("data_movimento", 8, "data"), ("descricao", 39, "alfa"), ("adquirente", 8, "alfa"),
    ("nome_comercial", 26, "alfa"), ("sequencia", 6, "num"),
    ("tipo_processamento", 15, "alfa"), ("versao", 20, "alfa"),
]

REDE_EEVD_01 = [
    ("tipo", 2, "num"), ("pv", 9, "num"), ("data_credito", 8, "data"),
    ("data_resumo", 8, "data"), ("rv", 9, "num"), ("qtd_comprovantes", 6, "num"),
    ("valor_bruto", 15, "valor"), ("valor_desconto", 15, "valor"),
    ("valor_liquido", 15, "valor"), ("tipo_resumo", 1, "alfa"), ("banco", 3, "num"),
    ("agencia", 6, "num"), ("conta", 11, "num"), ("bandeira", 1, "alfa"),
]

REDE_EEVD_02 = [
    ("tipo", 2, "num"), ("pv", 9, "num"), ("qtd_resumos", 3, "num"),
    ("qtd_comprovantes", 6, "num"), ("valor_bruto", 15, "valor"),
    ("valor_desconto", 15, "valor"), ("valor_liquido", 15, "valor"),
    ("valor_bruto_predatado", 15, "valor"), ("valor_desconto_predatado", 15, "valor"),
    ("valor_liquido_predatado", 15, "valor"),
]

REDE_EEVD_03 = REDE_EEVD_02

REDE_EEVD_04 = REDE_EEVD_02 + [("qtd_registros", 6, "num")]

REDE_EEVD_05 = [
    ("tipo", 2, "num"), ("pv", 9, "num"), ("rv", 9, "num"), ("data_cv", 8, "data"),
    ("valor_bruto", 15, "valor"), ("valor_desconto", 15, "valor"),
    ("valor_liquido", 15, "valor"), ("cartao", 19, "alfa"), ("tipo_transacao", 1, "alfa"),
    ("nsu", 12, "num"), ("data_credito", 8, "data"), ("status", 2, "num"),
    ("hora", 6, "num"), ("terminal", 8, "alfa"), ("tipo_captura", 2, "num"),
    ("reservado", 5, "num"), ("valor_compra", 15, "valor"), ("valor_saque", 15, "valor"),
    ("bandeira", 1, "alfa"),
]

REDE_EEVD_08 = [
    ("tipo", 2, "num"), ("pv", 9, "num"), ("rv", 9, "num"), ("data_cv", 8, "data"),
    ("nsu", 12, "num"), ("valor_bruto", 15, "valor"), ("valor_cancelamento", 15, "valor"),
    ("motivo", 2, "num"), ("data_credito", 8, "data"), ("novo_valor", 15, "valor"),
    ("tipo_transacao", 1, "alfa"),
]

# layout EEVD: nome do layout -> lista de campos (posição implícita pela ordem)
EEVD_REGISTROS = {
    "00": REDE_EEVD_00,
    "01": REDE_EEVD_01,
    "02": REDE_EEVD_02,
    "03": REDE_EEVD_03,
    "04": REDE_EEVD_04,
    "05": REDE_EEVD_05,
    "08": REDE_EEVD_08,
}

# --------------------------------------------------------------------------
# tabelas de domínio
# --------------------------------------------------------------------------

# Rede: bandeira em uma posição
BANDEIRA_REDE = {"V": "Visa", "M": "Mastercard", "E": "Elo", "A": "Amex"}
BANDEIRA_REDE_INV = {v: k for k, v in BANDEIRA_REDE.items()}

# Cielo: código de três posições (tabela III do manual)
BANDEIRA_CIELO = {"001": "Visa", "002": "Mastercard", "006": "Elo", "005": "Amex"}
BANDEIRA_CIELO_INV = {v: k for k, v in BANDEIRA_CIELO.items()}

# Rede EEVD: tipo de transação -> modalidade canônica
TRANSACAO_REDE = {"V": "cartao_debito", "C": "cartao_credito", "P": "cartao_parcelado"}

# Cielo E: tipo de transação (554-556) -> modalidade
TRANSACAO_CIELO = {"001": "cartao_debito", "002": "cartao_credito", "003": "cartao_parcelado"}

# Cielo E: forma de pagamento (156-158)
FORMA_PAGAMENTO_CIELO = {"001": "cartao_debito", "002": "cartao_credito", "003": "cartao_parcelado", "005": "pix"}

# CNAB: categoria do lançamento (170-172) -> tipo de histórico
CATEGORIA_CNAB = {
    "101": "credito", "102": "credito", "201": "credito",
    "301": "debito", "302": "debito", "401": "debito",
}
