"""
Testes unitários do motor de análise financeira.
Execute com: pytest tests/ -v
"""

import math
from datetime import date, timedelta
import pytest

from app.models.schemas import Titulo, TipoTitulo
from app.services.analytics import (
    aliquota_ir,
    construir_curva_juros,
    simular_investimento,
    calcular_duration_convexidade,
    comparar_titulos,
)


# ── Fixtures ──────────────────────────────────────────────────

def _titulo(tipo=TipoTitulo.PREFIXADO, taxa=12.0, anos=3):
    venc = date.today() + timedelta(days=int(anos * 365))
    return Titulo(
        nome=f"Test {tipo.value}",
        codigo=f"TST{tipo.value.upper()}",
        tipo=tipo,
        vencimento=venc,
        taxa_juros=taxa,
        preco_unitario=1000.0,
        investimento_minimo=100.0,
    )


# ── aliquota_ir ───────────────────────────────────────────────

class TestAliquotaIR:
    def test_ate_180_dias(self):
        assert aliquota_ir(180) == 0.225

    def test_ate_360_dias(self):
        assert aliquota_ir(360) == 0.200

    def test_ate_720_dias(self):
        assert aliquota_ir(720) == 0.175

    def test_acima_720_dias(self):
        assert aliquota_ir(721) == 0.150

    def test_longo_prazo(self):
        assert aliquota_ir(3650) == 0.150


# ── simular_investimento ──────────────────────────────────────

class TestSimulacao:
    def test_prefixado_valor_bruto(self):
        t = _titulo(TipoTitulo.PREFIXADO, taxa=12.0, anos=2)
        sim = simular_investimento(t, 10_000, 2)
        esperado = 10_000 * (1.12 ** 2)
        assert math.isclose(sim.valor_bruto, round(esperado, 2), rel_tol=1e-4)

    def test_liquido_menor_que_bruto(self):
        t = _titulo(TipoTitulo.PREFIXADO, taxa=12.0, anos=2)
        sim = simular_investimento(t, 10_000, 2)
        assert sim.valor_liquido < sim.valor_bruto

    def test_ir_correto_para_prazo_longo(self):
        t = _titulo(TipoTitulo.PREFIXADO, taxa=12.0, anos=3)
        sim = simular_investimento(t, 10_000, 3)
        assert sim.aliquota_ir == 15.0  # >720 dias

    def test_selic_taxa_efetiva(self):
        t = _titulo(TipoTitulo.SELIC, taxa=0.0, anos=2)
        sim = simular_investimento(t, 10_000, 2, selic_projetada=10.5)
        assert math.isclose(sim.taxa_efetiva_aa, 10.5, rel_tol=1e-4)

    def test_ipca_taxa_efetiva_capitalizada(self):
        t = _titulo(TipoTitulo.IPCA, taxa=7.0, anos=2)
        sim = simular_investimento(t, 10_000, 2, ipca_projetado=5.5)
        esperado = ((1.055) * (1.07) - 1) * 100
        assert math.isclose(sim.taxa_efetiva_aa, esperado, rel_tol=1e-3)

    def test_rentabilidade_total_consistente(self):
        t = _titulo(TipoTitulo.PREFIXADO, taxa=12.0, anos=2)
        sim = simular_investimento(t, 10_000, 2)
        rent = (sim.valor_liquido / sim.valor_inicial - 1) * 100
        assert math.isclose(sim.rentabilidade_liquida_total, rent, rel_tol=1e-4)


# ── duration e convexidade ────────────────────────────────────

class TestDuration:
    def test_duration_zero_coupon_igual_a_anos(self):
        anos = 5
        t = _titulo(TipoTitulo.PREFIXADO, taxa=12.0, anos=anos)
        result = calcular_duration_convexidade(t)
        # Para zero-coupon: DM = anos / (1 + y)
        assert math.isclose(result.duration_macaulay, anos, abs_tol=0.15)

    def test_duration_modificada_menor_que_macaulay(self):
        t = _titulo(TipoTitulo.PREFIXADO, taxa=12.0, anos=5)
        result = calcular_duration_convexidade(t)
        assert result.duration_modificada < result.duration_macaulay

    def test_variacao_negativa_para_choque_positivo(self):
        t = _titulo(TipoTitulo.PREFIXADO, taxa=12.0, anos=5)
        result = calcular_duration_convexidade(t, choque_bps=100)
        assert result.variacao_preco_estimada < 0

    def test_maior_duration_maior_sensibilidade(self):
        t_curto = _titulo(TipoTitulo.PREFIXADO, taxa=12.0, anos=2)
        t_longo = _titulo(TipoTitulo.PREFIXADO, taxa=12.0, anos=10)
        r_curto = calcular_duration_convexidade(t_curto, choque_bps=100)
        r_longo = calcular_duration_convexidade(t_longo, choque_bps=100)
        assert abs(r_longo.variacao_preco_estimada) > abs(r_curto.variacao_preco_estimada)


# ── curva de juros ────────────────────────────────────────────

class TestCurvaJuros:
    def _titulos_curva(self):
        return [
            _titulo(TipoTitulo.PREFIXADO, taxa=11.5, anos=1),
            _titulo(TipoTitulo.PREFIXADO, taxa=12.0, anos=3),
            _titulo(TipoTitulo.PREFIXADO, taxa=12.5, anos=5),
            _titulo(TipoTitulo.IPCA, taxa=7.0, anos=2),
            _titulo(TipoTitulo.IPCA, taxa=7.3, anos=5),
            _titulo(TipoTitulo.SELIC, taxa=0.0, anos=2),
        ]

    def test_curva_tem_9_pontos(self):
        curva = construir_curva_juros(self._titulos_curva())
        assert len(curva.taxas_pre) == 9
        assert len(curva.taxas_ipca) == 9
        assert len(curva.taxas_selic) == 9

    def test_taxas_positivas(self):
        curva = construir_curva_juros(self._titulos_curva())
        assert all(t >= 0 for t in curva.taxas_pre)
        assert all(t >= 0 for t in curva.taxas_ipca)


# ── comparar_titulos ──────────────────────────────────────────

class TestComparar:
    def test_ordena_por_rentabilidade(self):
        titulos = [
            _titulo(TipoTitulo.PREFIXADO, taxa=10.0, anos=3),
            _titulo(TipoTitulo.PREFIXADO, taxa=14.0, anos=3),
            _titulo(TipoTitulo.SELIC, taxa=0.0, anos=3),
        ]
        df = comparar_titulos(titulos, valor=10_000, prazo_anos=2)
        rents = df["Rent. líquida a.a. (%)"].tolist()
        assert rents == sorted(rents, reverse=True)

    def test_exclui_titulos_vencidos(self):
        titulos = [
            _titulo(TipoTitulo.PREFIXADO, taxa=12.0, anos=3),
            _titulo(TipoTitulo.PREFIXADO, taxa=12.0, anos=1),  # prazo 1a < 2a
        ]
        df = comparar_titulos(titulos, valor=10_000, prazo_anos=2)
        assert len(df) == 1
