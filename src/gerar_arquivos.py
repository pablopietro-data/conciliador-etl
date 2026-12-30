"""Gera os arquivos brutos do ETL nos layouts reais.

Uso:
    python src/gerar_arquivos.py                 # período do data/contrato.json
    python src/gerar_arquivos.py --inicio 2026-10-01 --fim 2026-10-03 --saida /tmp/raw
"""

from __future__ import annotations

import argparse
import json
import sys
from datetime import date, timedelta
from decimal import Decimal
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import gerar_dados
import render_cielo
import render_cnab
import render_rede

RAIZ = Path(__file__).resolve().parent.parent
CONTRATO = RAIZ / "data" / "contrato.json"


def _escreve(caminho: Path, linhas, quebra="\n"):
    caminho.parent.mkdir(parents=True, exist_ok=True)
    with open(caminho, "w", encoding="ascii", errors="replace", newline="") as arquivo:
        arquivo.write(quebra.join(linhas) + quebra)


def _soma(itens, campo):
    return sum((item[campo] for item in itens), Decimal("0.00"))


def gerar(inicio: date, fim: date, saida: Path, contrato: dict | None = None,
          sem_defeitos: bool = False, saida_defeitos: Path | None = None):
    contrato = contrato or json.loads(CONTRATO.read_text(encoding="utf-8"))
    dados = gerar_dados.gerar(contrato, inicio, fim, sem_defeitos=sem_defeitos)
    vendas = dados["vendas"]
    lotes = dados["lotes"]
    lancamentos = dados["lancamentos"]
    defeitos = dados["defeitos"]

    contas = {c["banco"]: c for c in contrato["contas"]}
    primeiro_dia = inicio - timedelta(days=3)
    ultimo_dia = fim + timedelta(days=32)

    # saldo corrente de cada conta, dia a dia, para o CNAB encadear saldo
    saldos = {banco: Decimal(str(conta["saldo_inicial"])) for banco, conta in contas.items()}
    dia_quebrado = (inicio + timedelta(days=15)).isoformat()
    dia_vazio = next((d for d in (inicio + timedelta(days=i) for i in range(0, 62))
                      if d.weekday() == 6 and d.day not in (5, 10, 20)
                      and not any(l["data"] == d for l in lancamentos)), None)

    arquivos = []
    dia = primeiro_dia
    while dia <= ultimo_dia:
        lancamentos_dia = [l for l in lancamentos if l["data"] == dia]
        for banco, conta in contas.items():
            do_dia = sorted([l for l in lancamentos_dia if l["conta"] == banco],
                            key=lambda l: (l["tipo"] != "credito", l["documento"]))
            if not do_dia and not (inicio <= dia <= fim):
                continue
            saldo_inicial = saldos[banco]
            saldo_final = do_dia[-1]["saldo_apos"] if do_dia else saldo_inicial
            if not sem_defeitos and dia.isoformat() == dia_quebrado and do_dia:
                saldo_inicial = saldo_inicial + Decimal("1000.00")
            linhas = render_cnab.render_cnab(dia, conta, do_dia, saldo_inicial, saldo_final,
                                             sequencia=(dia - primeiro_dia).days + 1)
            nome = f"cnab240_{banco}_{dia.strftime('%Y%m%d')}.ret"
            arquivos.append((saida / "cnab240" / nome, linhas, "\r\n"))

            if not sem_defeitos and dia.isoformat() == dia_quebrado and len(linhas) > 2:
                defeitos.append({
                    "tipo": "LINHA_TRUNCADA", "chave": nome,
                    "detalhe": "registro de detalhe com 235 posições em vez de 240",
                    "esperado": "rejeicao", "onde": "cnab240"})
                arquivos[-1] = (arquivos[-1][0], linhas[:2] + [linhas[2][:235]] + linhas[3:], "\r\n")

        for loja in contrato["lojas"]:
            vendas_dia = [v for v in vendas if (v.get("data_arquivo") or v["data"]) == dia]
            lotes_dia = [l for l in lotes if l["data_credito"] == dia]

            if vendas_dia:
                linhas = render_rede.render_eevd(dia, loja, vendas_dia, contas["341"])
                nome = f"rede_eevd_{loja['rede_pv']}_{dia.strftime('%Y%m%d')}.csv"
                arquivos.append((saida / "rede_eevd" / nome, linhas, "\n"))

            if lotes_dia:
                linhas = render_rede.render_eefi(dia, loja, lotes_dia, contas["341"])
                nome = f"rede_eefi_{loja['rede_pv']}_{dia.strftime('%Y%m%d')}.txt"
                arquivos.append((saida / "rede_eefi" / nome, linhas, "\n"))

            if vendas_dia:
                linhas = render_cielo.render_cielo03(dia, loja, vendas_dia)
                nome = f"cielo03_{loja['cielo_ec']}_{dia.strftime('%Y%m%d')}.txt"
                arquivos.append((saida / "cielo03" / nome, linhas, "\r\n"))

            if lotes_dia:
                linhas = render_cielo.render_cielo04(dia, loja, lotes_dia, contas["237"])
                nome = f"cielo04_{loja['cielo_ec']}_{dia.strftime('%Y%m%d')}.txt"
                arquivos.append((saida / "cielo04" / nome, linhas, "\r\n"))

        for banco in contas:
            do_dia = sorted([l for l in lancamentos if l["data"] == dia and l["conta"] == banco],
                            key=lambda l: (l["tipo"] != "credito", l["documento"]))
            if do_dia:
                saldos[banco] = do_dia[-1]["saldo_apos"]
        dia += timedelta(days=1)

    if dia_vazio and not sem_defeitos:
        defeitos.append({"tipo": "ARQUIVO_SEM_MOVIMENTO",
                         "chave": f"cnab240_341_{dia_vazio.strftime('%Y%m%d')}.ret",
                         "detalhe": "extrato do dia sai só com header e trailer, sem lançamento",
                         "esperado": "tratado", "onde": "cnab240"})

    # defeitos que vivem no arquivo, não no dado
    if not sem_defeitos:
        _defeitos_de_renderizacao(arquivos, defeitos, inicio)

    for caminho, linhas, quebra in arquivos:
        _escreve(caminho, linhas, quebra)

    resumo = {
        "periodo": {"inicio": inicio.isoformat(), "fim": fim.isoformat()},
        "arquivos": len(arquivos),
        "vendas": len(vendas),
        "lotes": len(lotes),
        "lancamentos": len(lancamentos),
        "valor_bruto": str(_soma(vendas, "bruto")),
        "valor_taxa": str(_soma(vendas, "taxa")),
        "valor_liquido": str(_soma(vendas, "liquido")),
        "lancamentos_credito": str(_soma([l for l in lancamentos if l["tipo"] == "credito"], "valor")),
        "lancamentos_debito": str(_soma([l for l in lancamentos if l["tipo"] == "debito"], "valor")),
        "por_layout": {},
    }
    for caminho, _, _ in arquivos:
        resumo["por_layout"][caminho.parent.name] = resumo["por_layout"].get(caminho.parent.name, 0) + 1

    if not sem_defeitos:
        (saida_defeitos or RAIZ / "data" / "defeitos_plantados.json").write_text(
        json.dumps({"seed": contrato["seed"], "periodo": resumo["periodo"],
                    "defeitos": defeitos}, ensure_ascii=False, indent=2), encoding="utf-8")
    (saida / "_geracao.json").write_text(json.dumps(resumo, ensure_ascii=False, indent=2),
                                         encoding="utf-8")
    return resumo, arquivos


def _defeitos_de_renderizacao(arquivos, defeitos, inicio):
    """Planta defeitos no texto do arquivo, do jeito que chegam na vida real."""
    alvos = {}
    for indice, (caminho, linhas, quebra) in enumerate(arquivos):
        alvos.setdefault(caminho.parent.name, []).append(indice)

    def registrar(tipo, chave, detalhe, esperado, onde):
        defeitos.append({"tipo": tipo, "chave": chave, "detalhe": detalhe,
                         "esperado": esperado, "onde": onde})

    # valor não numérico no registro E de um CIELO03
    indice = alvos["cielo03"][len(alvos["cielo03"]) // 2]
    caminho, linhas, quebra = arquivos[indice]
    for posicao, linha in enumerate(linhas):
        if linha.startswith("E"):
            linhas[posicao] = linha[:261] + "1A23400000000" + linha[274:]
            break
    arquivos[indice] = (caminho, linhas, quebra)
    registrar("VALOR_NAO_NUMERICO", caminho.name,
              "valor bruto com letra no lugar de dígito (posições 262-274)",
              "rejeicao", "cielo03")

    # registro de tipo desconhecido no meio do arquivo
    indice = alvos["cielo03"][len(alvos["cielo03"]) // 3]
    caminho, linhas, quebra = arquivos[indice]
    linhas.insert(1, "X" + " " * 759)
    arquivos[indice] = (caminho, linhas, quebra)
    registrar("REGISTRO_DESCONHECIDO", caminho.name,
              "linha com tipo de registro X, que não existe no layout 015",
              "rejeicao", "cielo03")

    # contagem do trailer errada
    indice = alvos["cielo03"][len(alvos["cielo03"]) // 4]
    caminho, linhas, quebra = arquivos[indice]
    trailer = linhas[-1]
    total = int(trailer[1:12]) + 1
    linhas[-1] = trailer[:1] + str(total).rjust(11, "0") + trailer[12:]
    arquivos[indice] = (caminho, linhas, quebra)
    registrar("TRAILER_CONTAGEM_ERRADA", caminho.name,
              "trailer declara um registro a mais do que o arquivo tem",
              "qualidade", "cielo03")

    # caractere fora do ASCII no nome da empresa do CNAB
    indice = alvos["cnab240"][len(alvos["cnab240"]) // 2]
    caminho, linhas, quebra = arquivos[indice]
    cabecalho = linhas[0]
    linhas[0] = cabecalho[:72] + "LOJAS EXEMPLO\x07LTDA".ljust(30) + cabecalho[102:]
    arquivos[indice] = (caminho, linhas, quebra)
    registrar("CARACTERE_INVALIDO", caminho.name,
              "caractere de controle no nome da empresa do CNAB (byte 0x07)",
              "rejeicao", "cnab240")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--inicio")
    parser.add_argument("--fim")
    parser.add_argument("--saida", default=str(RAIZ / "out" / "raw"))
    parser.add_argument("--sem-defeitos", action="store_true")
    args = parser.parse_args()

    contrato = json.loads(CONTRATO.read_text(encoding="utf-8"))
    inicio = date.fromisoformat(args.inicio or contrato["periodo"]["inicio"])
    fim = date.fromisoformat(args.fim or contrato["periodo"]["fim"])
    resumo, _ = gerar(inicio, fim, Path(args.saida), contrato,
                      sem_defeitos=args.sem_defeitos)
    print(json.dumps(resumo, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
