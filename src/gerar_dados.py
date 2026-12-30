"""Gera o movimento sintético que alimenta os arquivos de extrato.

Nada aqui é dado real: vendas, taxas, liquidações e saldos são inventados com
seed fixa. O que é fiel à realidade são os formatos dos arquivos (ver
docs/layouts.md) e o encadeamento entre eles: cada venda entra no extrato de
captura do adquirente, fecha em um resumo de vendas (lote) e o lote vira um
crédito no extrato financeiro e no extrato bancário.

Os defeitos plantados de propósito ficam registrados em
data/defeitos_plantados.json, que é o que os testes e o relatório de qualidade
usam para conferir se a ingestão encontrou cada um.
"""

from __future__ import annotations

import random
from datetime import date, timedelta
from decimal import Decimal, ROUND_HALF_UP

CENTAVO = Decimal("0.01")

MODALIDADES = ["pix", "cartao_debito", "cartao_credito", "cartao_parcelado"]
PESO_MODALIDADE = {"pix": 0.34, "cartao_debito": 0.22, "cartao_credito": 0.26, "cartao_parcelado": 0.18}

# O EEVD da Rede cobre só débito nesta versão: o EEVC (vendas crédito) não é
# gerado, então a Rede entra apenas com o que tem arquivo de captura.
MODALIDADES_POR_ADQUIRENTE = {
    "Rede": ["cartao_debito"],
    "Cielo": ["cartao_credito", "cartao_parcelado", "pix", "cartao_debito"],
}

BIN = {"Visa": "401234", "Mastercard": "531234", "Elo": "636368", "Amex": "372512"}


def _q(valor) -> Decimal:
    return Decimal(valor).quantize(CENTAVO, rounding=ROUND_HALF_UP)


def _sorteia_modalidade(rnd):
    sorte = rnd.random()
    acumulado = 0.0
    for modalidade in MODALIDADES:
        acumulado += PESO_MODALIDADE[modalidade]
        if sorte <= acumulado:
            return modalidade
    return MODALIDADES[-1]


def gerar(contrato, inicio: date, fim: date, sem_defeitos: bool = False):
    """Devolve o movimento do período: vendas, lotes, lançamentos e defeitos."""
    rnd = random.Random(contrato["seed"])
    adquirentes = contrato["adquirentes"]
    lojas = contrato["lojas"]

    vendas, lotes, lancamentos, defeitos = [], [], [], []
    proximo_lote = 1000001
    nsu_seq = 100000
    dia = inicio

    while dia <= fim:
        for nome_adq, cfg in adquirentes.items():
            for loja in lojas:
                for modalidade in MODALIDADES_POR_ADQUIRENTE[nome_adq]:
                    if modalidade == "pix" and loja["nome"] == "LOJA SHOPPING":
                        continue
                    if rnd.random() > 0.62:
                        continue
                    quantidade = rnd.randint(1, 2)
                    lote_id = str(proximo_lote)
                    proximo_lote += 1
                    vendas_lote = []
                    for _ in range(quantidade):
                        nsu_seq += rnd.randint(3, 41)
                        bruto = _q(rnd.uniform(35, 2400))
                        taxa_pct = Decimal(str(cfg["mdr"][modalidade]))
                        taxa = _q(bruto * taxa_pct)
                        liquido = _q(bruto - taxa)
                        bandeira = ""
                        if modalidade != "pix":
                            bandeira = rnd.choice(["Visa", "Mastercard", "Elo", "Amex"])
                        parcelas = 1
                        if modalidade == "cartao_parcelado":
                            parcelas = rnd.choice([2, 3, 4, 6, 10])
                        prazo = cfg["prazo"][modalidade]
                        venda = {
                            "id": f"{nome_adq[:1]}{lote_id}-{len(vendas_lote) + 1:02d}",
                            "adquirente": nome_adq,
                            "loja": loja["nome"],
                            "pv": loja["rede_pv"] if nome_adq == "Rede" else loja["cielo_ec"],
                            "cnpj": loja["cnpj"],
                            "modalidade": modalidade,
                            "bandeira": bandeira,
                            "data": dia,
                            "hora": f"{rnd.randint(8, 21):02d}{rnd.randint(0, 59):02d}{rnd.randint(0, 59):02d}",
                            "parcelas": parcelas,
                            "bruto": bruto,
                            "taxa_pct": taxa_pct,
                            "taxa": taxa,
                            "liquido": liquido,
                            "prevista": dia + timedelta(days=prazo),
                            "nsu": str(nsu_seq),
                            "autorizacao": f"{rnd.randint(100000, 999999)}",
                            "tid": f"TID{rnd.randint(10**15, 10**16 - 1)}" if loja["nome"] == "LOJA ONLINE" else "",
                            "cartao": (BIN[bandeira] + f"{rnd.randint(0, 9999):04d}") if modalidade != "pix" else "",
                            "status": "aprovada",
                            "lote": lote_id,
                        }
                        vendas.append(venda)
                        vendas_lote.append(venda)

                    lote = {
                        "id": lote_id,
                        "adquirente": nome_adq,
                        "loja": loja["nome"],
                        "pv": loja["rede_pv"] if nome_adq == "Rede" else loja["cielo_ec"],
                        "cnpj": loja["cnpj"],
                        "modalidade": modalidade,
                        "data_venda": dia,
                        "data_credito": dia + timedelta(days=cfg["prazo"][modalidade]),
                        "bandeira": vendas_lote[0]["bandeira"],
                        "taxa_pct": Decimal(str(cfg["mdr"][modalidade])),
                        "bruto": _q(sum(v["bruto"] for v in vendas_lote)),
                        "taxa": _q(sum(v["taxa"] for v in vendas_lote)),
                        "liquido": _q(sum(v["liquido"] for v in vendas_lote)),
                        "vendas": vendas_lote,
                        "ajustes": [],
                        "pago": True,
                        "valor_pago": None,
                    }
                    lote["valor_pago"] = lote["liquido"]
                    lotes.append(lote)
        dia += timedelta(days=1)


    # ---------------- defeitos que mexem no lote ----------------
    if not sem_defeitos:
        _defeitos_de_lote(vendas, lotes, defeitos, inicio, fim)

    # ---------------- lançamentos bancários ----------------
    contas = {c["banco"]: c for c in contrato["contas"]}
    dia = inicio - timedelta(days=3)
    while dia <= fim + timedelta(days=32):
        for banco, conta in contas.items():
            entradas = []
            for lote in lotes:
                if lote["adquirente"] != ("Rede" if banco == "341" else "Cielo"):
                    continue
                if lote["data_credito"] == dia and lote["pago"]:
                    entradas.append({
                        "conta": banco, "data": dia, "tipo": "credito",
                        "valor": lote["valor_pago"],
                        "historico": f"CREDITO {lote['adquirente'].upper()}",
                        "documento": f"LIQ{lote['id']}", "lote": lote["id"],
                        "categoria": "201", "natureza": "DPV",
                    })
            if dia.day == 5:
                entradas.append({
                    "conta": banco, "data": dia, "tipo": "debito",
                    "valor": _q(Decimal("89.90")), "historico": "TARIFA PACOTE SERVICOS",
                    "documento": f"TARIFA{dia.strftime('%m%Y')}", "lote": None,
                    "categoria": "301", "natureza": "DPV",
                })
            if dia.day == 10:
                entradas.append({
                    "conta": banco, "data": dia, "tipo": "debito",
                    "valor": _q(Decimal("1240.00")), "historico": "PAGAMENTO FORNECEDOR",
                    "documento": f"PAG{dia.strftime('%m%Y')}", "lote": None,
                    "categoria": "302", "natureza": "DPV",
                })
            if dia.day == 20:
                entradas.append({
                    "conta": banco, "data": dia, "tipo": "credito",
                    "valor": _q(Decimal("3120.45")), "historico": "PIX RECEBIDO CLIENTE",
                    "documento": f"PIX{dia.strftime('%m%Y')}", "lote": None,
                    "categoria": "101", "natureza": "DPV",
                })
            entradas.sort(key=lambda e: (e["tipo"] != "credito", e["documento"]))
            for entrada in entradas:
                lancamentos.append(entrada)
        dia += timedelta(days=1)

    # ---------------- defeitos que mexem no extrato ----------------
    if not sem_defeitos:
        _defeitos_de_banco(lancamentos, defeitos, inicio)

    # o saldo corrente é recalculado no fim, para que a única quebra de
    # encadeamento do extrato seja a que foi plantada de propósito
    for banco, conta in contas.items():
        saldo = Decimal(str(conta["saldo_inicial"]))
        for lancamento in sorted([l for l in lancamentos if l["conta"] == banco],
                                 key=lambda l: (l["data"], l["tipo"] != "credito", l["documento"])):
            saldo = _q(saldo + lancamento["valor"] if lancamento["tipo"] == "credito"
                       else saldo - lancamento["valor"])
            lancamento["saldo_apos"] = saldo

    return {
        "vendas": vendas,
        "lotes": lotes,
        "lancamentos": lancamentos,
        "defeitos": defeitos,
        "periodo": {"inicio": inicio.isoformat(), "fim": fim.isoformat()},
    }


def _registrar(defeitos, tipo, chave, detalhe, esperado, onde):
    defeitos.append({"tipo": tipo, "chave": str(chave), "detalhe": detalhe,
                     "esperado": esperado, "onde": onde})


def _defeitos_de_lote(vendas, lotes, defeitos, inicio, fim):
    """Defeitos que vivem nos lotes e nas vendas, antes do extrato bancário."""

    # 1. MDR acima do contrato em um lote da Rede
    candidatos = [l for l in lotes if l["adquirente"] == "Rede"]
    lote = candidatos[len(candidatos) // 3]
    novo_pct = lote["taxa_pct"] + Decimal("0.0050")
    lote["taxa_pct"] = novo_pct
    lote["taxa"] = _q(lote["bruto"] * novo_pct)
    lote["liquido"] = _q(lote["bruto"] - lote["taxa"])
    lote["valor_pago"] = lote["liquido"]
    _registrar(defeitos, "MDR_ACIMA_CONTRATO", lote["id"],
               f"MDR {novo_pct * 100:.2f}% contra 1,69% do contrato", "qualidade", "lote")

    # 2. Venda capturada e nunca liquidada
    candidatos = [l for l in lotes if l["adquirente"] == "Cielo" and l["modalidade"] == "cartao_credito"]
    lote = candidatos[len(candidatos) // 2]
    lote["pago"] = False
    _registrar(defeitos, "VENDA_SEM_LIQUIDACAO", lote["id"],
               "lote capturado no CIELO03 e ausente do CIELO04 e do extrato bancário",
               "qualidade", "lote")

    # 3. Valor creditado diferente do líquido do lote
    candidatos = [l for l in lotes if l["adquirente"] == "Rede" and l["pago"]]
    lote = candidatos[len(candidatos) // 4]
    lote["valor_pago"] = _q(lote["liquido"] - Decimal("0.02"))
    _registrar(defeitos, "VALOR_LIQUIDO_DIVERGENTE", lote["id"],
               "lote de R$ %.2f creditado com R$ 0,02 a menos" % lote["liquido"],
               "qualidade", "lote")

    # 4. Chargeback descontado dentro do repasse
    candidatos = [l for l in lotes if l["adquirente"] == "Rede" and l["pago"]
                  and l["id"] != lote["id"]]
    lote = candidatos[len(candidatos) // 5]
    valor_cb = _q(lote["liquido"] * Decimal("0.35"))
    lote["ajustes"].append({"motivo_codigo": 1, "motivo": "CHARGEBACK",
                            "valor": valor_cb, "tipo": "D",
                            "data": lote["data_credito"] - timedelta(days=1)})
    lote["valor_pago"] = _q(lote["liquido"] - valor_cb)
    _registrar(defeitos, "CHARGEBACK_NO_REPASSE", lote["id"],
               "chargeback de R$ %.2f descontado dentro do crédito do lote" % valor_cb,
               "qualidade", "lote")

    # 5. NSU duplicado no arquivo de captura (reprocessamento)
    candidatos = [v for v in vendas if v["adquirente"] == "Cielo"]
    venda = candidatos[len(candidatos) // 3]
    venda["duplicar"] = True
    _registrar(defeitos, "NSU_DUPLICADO", venda["nsu"],
               "mesmo NSU reapresentado no CIELO03 como reprocessamento", "dedupe", "venda")

    # 6. Data fora do período do arquivo
    candidatos = [v for v in vendas if v["adquirente"] == "Rede" and v["data"].month == inicio.month]
    venda = candidatos[len(candidatos) // 2]
    venda["data_arquivo"] = venda["data"]
    venda["data"] = fim + timedelta(days=15)
    venda["prevista"] = venda["data"] + timedelta(days=1)
    _registrar(defeitos, "DATA_FORA_DO_PERIODO", venda["nsu"],
               "venda datada de %s dentro do arquivo de %s"
               % (venda["data"].isoformat(), venda["data_arquivo"].isoformat()),
               "qualidade", "venda")

    # 7. Pix com bandeira preenchida
    candidatos = [v for v in vendas if v["adquirente"] == "Cielo" and v["modalidade"] == "pix"]
    venda = candidatos[len(candidatos) // 2]
    venda["bandeira"] = "Visa"
    _registrar(defeitos, "PIX_COM_BANDEIRA", venda["nsu"],
               "Pix com bandeira Visa no registro E do CIELO03", "qualidade", "venda")


def _defeitos_de_banco(lancamentos, defeitos, inicio):
    """Defeitos que vivem no extrato bancário."""

    # 8. Crédito no banco sem origem no adquirente
    dia = inicio + timedelta(days=20)
    valor = _q(Decimal("4875.30"))
    lancamentos.append({
        "conta": "341", "data": dia, "tipo": "credito", "valor": valor,
        "historico": "CREDITO REDE", "documento": "LIQ9999999", "lote": "9999999",
        "categoria": "201", "natureza": "DPV", "saldo_apos": Decimal("0.00"),
    })
    _registrar(defeitos, "LIQUIDACAO_SEM_VENDA", "9999999",
               "crédito de R$ 4.875,30 no extrato sem lote correspondente no adquirente",
               "qualidade", "lancamento")

    # 9. Saldo inicial do extrato quebrado em um dia
    _registrar(defeitos, "SALDO_ENCADEADO_QUEBRADO", (inicio + timedelta(days=15)).isoformat(),
               "saldo inicial do dia não fecha com o saldo final do dia anterior",
               "qualidade", "conta")
