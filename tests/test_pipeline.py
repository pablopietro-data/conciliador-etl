"""Testes do pipeline: gerador, parsers, dedupe, checagens e carga.

Roda com: python -m unittest discover -s tests -v
"""

from __future__ import annotations

import json
import shutil
import sys
import tempfile
import unittest
from datetime import date
from decimal import Decimal
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RAIZ / "src"))

import carregar_bigquery
import checar_qualidade
import gerar_arquivos
import ingerir
from parsers import cnab240, cielo, rede_eefi, rede_eevd
from parsers.base import detectar_layout, ler_arquivo

CONTRATO = json.loads((RAIZ / "data" / "contrato.json").read_text(encoding="utf-8"))


def _primeiro(diretorio: Path, padrao: str) -> Path:
    arquivos = sorted(diretorio.rglob(padrao))
    assert arquivos, f"nenhum arquivo {padrao} em {diretorio}"
    return arquivos[0]


class TestGeracao(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = Path(tempfile.mkdtemp(prefix="etl-teste-"))
        gerar_arquivos.gerar(date(2026, 10, 1), date(2026, 10, 5), cls.tmp / "raw", CONTRATO)

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(cls.tmp, ignore_errors=True)

    def test_mesma_seed_mesmo_arquivo(self):
        outro = Path(tempfile.mkdtemp(prefix="etl-teste2-"))
        try:
            gerar_arquivos.gerar(date(2026, 10, 1), date(2026, 10, 5), outro / "raw", CONTRATO)
            primeiro = _primeiro(self.tmp / "raw", "rede_eevd_*.csv")
            segundo = outro / "raw" / primeiro.parent.name / primeiro.name
            self.assertEqual(primeiro.read_bytes(), segundo.read_bytes())
        finally:
            shutil.rmtree(outro, ignore_errors=True)

    def test_tamanho_dos_registros(self):
        for caminho in (self.tmp / "raw").rglob("cnab240_*.ret"):
            for linha in caminho.read_text(encoding="ascii").replace("\r\n", "\n").split("\n"):
                if linha:
                    self.assertEqual(len(linha), 240, f"{caminho.name}: {len(linha)} posições")
            break
        for caminho in (self.tmp / "raw").rglob("cielo03_*.txt"):
            for linha in caminho.read_text(encoding="ascii").replace("\r\n", "\n").split("\n"):
                if linha and linha[0] == "E":
                    self.assertEqual(len(linha), 760)
            break
        for caminho in (self.tmp / "raw").rglob("rede_eefi_*.txt"):
            for linha in caminho.read_text(encoding="ascii").split("\n"):
                if linha.startswith("034"):
                    self.assertEqual(len(linha), 140)
                if linha.startswith("052"):
                    self.assertEqual(len(linha), 100)
            break

    def test_deteccao_de_layout_pelo_conteudo(self):
        for caminho, esperado in [
                (_primeiro(self.tmp / "raw", "rede_eevd_*.csv"), "rede_eevd"),
                (_primeiro(self.tmp / "raw", "rede_eefi_*.txt"), "rede_eefi"),
                (_primeiro(self.tmp / "raw", "cielo03_*.txt"), "cielo"),
                (_primeiro(self.tmp / "raw", "cnab240_*.ret"), "cnab240")]:
            linhas, _ = ler_arquivo(caminho)
            self.assertEqual(detectar_layout(caminho.name, linhas[0]), esperado)

    def test_eevd_confere_totais(self):
        caminho = _primeiro(self.tmp / "raw", "rede_eevd_*.csv")
        linhas, tamanho = ler_arquivo(caminho)
        resultado = rede_eevd.parse(caminho.name, linhas, tamanho)
        self.assertEqual(resultado["rejeicoes"], [])
        detalhes = [l.split(",") for l in linhas if l.startswith("05,")]
        soma = sum(Decimal(int(d[6])) for d in detalhes) / 100
        self.assertEqual(sum(v["valor_liquido"] for v in resultado["vendas"]), soma)
        total = next(l.split(",") for l in linhas if l.startswith("04,"))
        self.assertEqual(int(total[10]), len(linhas))

    def test_eefi_le_credito_e_taxa(self):
        caminho = _primeiro(self.tmp / "raw", "rede_eefi_*.txt")
        linhas, tamanho = ler_arquivo(caminho)
        resultado = rede_eefi.parse(caminho.name, linhas, tamanho)
        self.assertEqual(resultado["rejeicoes"], [])
        if resultado["liquidacoes"]:
            credito = resultado["liquidacoes"][0]
            taxa = resultado["taxas"][0]
            self.assertEqual(credito["tipo"], "credito")
            self.assertGreater(credito["valor"], 0)
            self.assertEqual(credito["resumo"], taxa["resumo"])
            self.assertLess(taxa["pct"], Decimal("0.10"))

    def test_cielo_le_venda(self):
        caminho = _primeiro(self.tmp / "raw", "cielo03_*.txt")
        linhas, tamanho = ler_arquivo(caminho)
        resultado = cielo.parse(caminho.name, linhas, tamanho)
        self.assertEqual(resultado["rejeicoes"], [])
        venda = resultado["vendas"][0]
        self.assertEqual(venda["adquirente"], "Cielo")
        self.assertIn(venda["modalidade"], {"pix", "cartao_debito", "cartao_credito", "cartao_parcelado"})
        self.assertEqual(venda["valor_bruto"] - venda["valor_taxa"], venda["valor_liquido"])
        if venda["modalidade"] == "pix":
            self.assertEqual(venda["bandeira"], "")

    def test_cnab_le_lancamento(self):
        caminho = _primeiro(self.tmp / "raw", "cnab240_*.ret")
        linhas, tamanho = ler_arquivo(caminho)
        resultado = cnab240.parse(caminho.name, linhas, tamanho)
        self.assertEqual(resultado["rejeicoes"], [])
        if resultado["liquidacoes"]:
            lancamento = resultado["liquidacoes"][0]
            self.assertEqual(lancamento["fonte"], "banco")
            self.assertIn(lancamento["tipo"], {"credito", "debito"})
            self.assertTrue(lancamento["historico"])


class TestRejeicaoEDedupe(unittest.TestCase):
    def test_linha_truncada_vira_rejeicao(self):
        linhas = ["34100000" + " " * 227, "3410001E" + " " * 227]
        resultado = cnab240.parse("teste.ret", linhas, 480)
        self.assertEqual(len(resultado["rejeicoes"]), 2)
        self.assertIn("posições", resultado["rejeicoes"][0]["motivo"])

    def test_caractere_de_controle_vira_rejeicao(self):
        linha = "34100000" + " " * 65 + "EMPRESA\x07LTDA" + " " * 160
        resultado = cnab240.parse("teste.ret", [linha], 240)
        self.assertEqual(len(resultado["rejeicoes"]), 1)
        self.assertIn("controle", resultado["rejeicoes"][0]["motivo"])

    def test_duplicidade_descarta_reprocessamento(self):
        tmp = Path(tempfile.mkdtemp(prefix="etl-dedupe-"))
        try:
            gerar_arquivos.gerar(date(2026, 10, 1), date(2026, 10, 3), tmp / "raw", CONTRATO)
            primeira = ingerir.ingerir(tmp / "raw", tmp / "canonico")
            segunda = ingerir.ingerir(tmp / "raw", tmp / "canonico2")
            self.assertEqual(primeira["vendas"], segunda["vendas"])
            self.assertGreaterEqual(primeira["duplicados"], 1)
        finally:
            shutil.rmtree(tmp, ignore_errors=True)


class TestQualidade(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = Path(tempfile.mkdtemp(prefix="etl-qualidade-"))
        cls.base = cls.tmp / "sujo"
        cls.defeitos_json = cls.tmp / "defeitos_plantados.json"
        gerar_arquivos.gerar(date(2026, 10, 1), date(2026, 11, 30), cls.base / "raw", CONTRATO,
                             saida_defeitos=cls.defeitos_json)
        ingerir.ingerir(cls.base / "raw", cls.base / "canonico")
        cls.relatorio = checar_qualidade.checar(cls.base, CONTRATO)
        cls.defeitos = checar_qualidade.conferir_defeitos(cls.relatorio, cls.base, cls.defeitos_json)

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(cls.tmp, ignore_errors=True)

    def test_todos_os_defeitos_encontrados(self):
        nao_detectados = [d["tipo"] for d in self.defeitos["nao_detectados"]]
        self.assertEqual(nao_detectados, [], f"passaram batido: {nao_detectados}")
        self.assertEqual(self.defeitos["detectados"], self.defeitos["total"])

    def test_invariante_liquido_fecha(self):
        check = next(c for c in self.relatorio["checks"] if c["id"] == "liquido_bruto")
        self.assertEqual(check["status"], "ok")

    def test_base_limpa_passa_em_tudo(self):
        limpo = self.tmp / "limpo"
        gerar_arquivos.gerar(date(2026, 10, 1), date(2026, 11, 30), limpo / "raw", CONTRATO,
                             sem_defeitos=True, saida_defeitos=self.defeitos_json)
        ingerir.ingerir(limpo / "raw", limpo / "canonico")
        relatorio = checar_qualidade.checar(limpo, CONTRATO)
        falhas = [c["id"] for c in relatorio["checks"] if c["status"] != "ok"]
        self.assertEqual(falhas, [], f"base limpa acusou: {falhas}")

    def test_carga_local_valida_esquema(self):
        esquema = carregar_bigquery.ler_esquema()
        relatorio = carregar_bigquery.carga_local(self.base, esquema, "projeto-teste", "dataset")
        self.assertEqual(relatorio["modo"], "local")
        for nome, info in relatorio["tabelas"].items():
            self.assertEqual(info["problemas"], [], f"{nome} com problema de esquema")
            self.assertGreater(info["registros"], 0)


if __name__ == "__main__":
    unittest.main()
