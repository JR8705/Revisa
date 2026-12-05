from datetime import date
from decimal import Decimal

import pytest

from api.comparacao import (
    diferenca_percentual,
    gerar_comparacao,
    referencia_comunidade,
)
from api.regras import inicio_janela

D = Decimal


def linhas_de(*valores, categoria=13):
    return [(i, categoria, D(v)) for i, v in enumerate(valores, start=1)]


class TestInicioJanela:
    @pytest.mark.parametrize(
        ("hoje", "meses", "esperado"),
        [
            (date(2026, 12, 5), 24, date(2024, 12, 5)),
            (date(2026, 1, 31), 1, date(2025, 12, 31)),
            (date(2026, 3, 31), 1, date(2026, 2, 28)),
            (date(2024, 2, 29), 24, date(2022, 2, 28)),
            (date(2024, 2, 29), 48, date(2020, 2, 29)),
            (date(2026, 12, 5), 0, date(2026, 12, 5)),
        ],
    )
    def test_janela(self, hoje, meses, esperado):
        assert inicio_janela(hoje, meses) == esperado


class TestReferenciaComunidade:
    def test_abaixo_do_minimo_nao_tem_referencia(self):
        assert referencia_comunidade(linhas_de(1, 2, 3, 4), 5) == {}

    def test_no_minimo_tem_referencia(self):
        assert referencia_comunidade(linhas_de(10, 20, 30, 40, 50), 5) == {
            13: {"mediana": D("30.00"), "usuarios": 5}
        }

    def test_mediana_par_e_a_media_dos_dois_do_meio(self):
        r = referencia_comunidade(linhas_de(10, 20, 30, 41, 50, 60), 5)
        assert r[13]["mediana"] == D("35.50")

    def test_mediana_arredonda_para_centavos(self):
        r = referencia_comunidade(linhas_de("10.01", "10.02", 1, 1, 99, 99), 5)
        assert r[13]["mediana"] == D("10.02")

    def test_valor_falso_nao_puxa_a_mediana(self):
        r = referencia_comunidade(linhas_de(420, 420, 420, 420, 5000), 5)
        assert r[13]["mediana"] == D("420.00")

    def test_um_valor_por_usuario(self):
        linhas = [(1, 13, D("9000"))] * 10 + linhas_de(10, 20, 30, 40)
        assert referencia_comunidade(linhas, 5) == {}

    def test_usuario_com_varios_valores_entra_pela_mediana_dele(self):
        linhas = [(9, 13, D("100")), (9, 13, D("300")), (9, 13, D("9000"))]
        linhas += linhas_de(100, 200, 400, 500)
        r = referencia_comunidade(linhas, 5)
        assert r[13] == {"mediana": D("300.00"), "usuarios": 5}

    def test_categorias_separadas(self):
        linhas = linhas_de(1, 2, 3, 4, 5, categoria=13) + linhas_de(1, 2, categoria=17)
        r = referencia_comunidade(linhas, 5)
        assert set(r) == {13}


class TestDiferenca:
    @pytest.mark.parametrize(
        ("valor", "mediana", "esperado"),
        [
            ("690.00", "430.00", "60.5"),
            ("430.00", "430.00", "0.0"),
            ("215.00", "430.00", "-50.0"),
            ("0.00", "430.00", "-100.0"),
        ],
    )
    def test_percentual(self, valor, mediana, esperado):
        assert diferenca_percentual(D(valor), D(mediana)) == D(esperado)


class TestGerarComparacao:
    def item(self, id_categoria, valor="690.00"):
        return {"id": 1, "id_categoria": id_categoria, "valor_unitario": D(valor)}

    def test_com_comunidade_e_mercado(self):
        comunidade = {13: {"mediana": D("430.00"), "usuarios": 7}}
        faixas = {13: (D("350.00"), D("500.00"))}
        [r] = gerar_comparacao([self.item(13)], comunidade, faixas, (28, 29))
        assert r["comunidade"] == {
            "mediana": D("430.00"),
            "usuarios": 7,
            "diferenca_percentual": D("60.5"),
        }
        assert r["mercado"] == {"valor_min": D("350.00"), "valor_max": D("500.00")}
        assert r["id"] == 1

    def test_sem_dados(self):
        [r] = gerar_comparacao([self.item(13)], {}, {}, (28, 29))
        assert r["comunidade"] is None
        assert r["mercado"] is None

    def test_categoria_generica_fica_sem_referencia(self):
        comunidade = {28: {"mediana": D("300.00"), "usuarios": 9}}
        faixas = {28: (D("1.00"), D("2.00"))}
        [r] = gerar_comparacao([self.item(28)], comunidade, faixas, (28, 29))
        assert r["comunidade"] is None
        assert r["mercado"] is None

    def test_nao_altera_a_referencia_recebida(self):
        comunidade = {13: {"mediana": D("430.00"), "usuarios": 7}}
        gerar_comparacao([self.item(13)], comunidade, {}, (28, 29))
        assert comunidade == {13: {"mediana": D("430.00"), "usuarios": 7}}

    def test_lista_vazia(self):
        assert gerar_comparacao([], {}, {}, (28, 29)) == []
