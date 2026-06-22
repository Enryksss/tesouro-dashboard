"""
Motor de análise financeira para títulos de renda fixa.

Implementa:
  - Simulação de investimento com IR regressivo e taxa de custódia B3
  - Duration de Macaulay e Duration Modificada
  - Convexidade (segunda derivada do preço em relação à taxa)
  - Construção e interpolação da curva de juros (estrutura a termo)
  - Análise de marcação a mercado (MTM)
"""

from __future__ import annotations
import math
from datetime import date
from typing import Sequence

import numpy as np
import pandas as pd
from scipy.interpolate import CubicSpline

from app.models.schemas import (
    AnaliseCarteira,
    CurvaJuros,
    ResultadoSimulacao,
    Titulo,
    TipoTitulo,
)


# ---------------------------------------------------------------------------
# Tabela regressiva de IR (Lei 11.033/2004)
# ---------------------------------------------------------------------------

def aliquota_ir(dias: int) -> float:
    if dias <= 180:
        return 0.225
    if dias <= 360:
        return 0.200
    if dias <= 720:
        return 0.175
    return 0.150


# ---------------------------------------------------------------------------
# Simulador de Investimento
# ---------------------------------------------------------------------------

def simular_investimento(
    titulo: Titulo,
    valor_inicial: float,
    prazo_anos: float,
    ipca_projetado: float = 5.5,
    selic_projetada: float = 10.5,
) -> ResultadoSimulacao:
    """
    Estima rendimento líquido de um título até o prazo informado.

    Descontos:
      - IR pela tabela regressiva sobre o ganho nominal
      - Taxa de custódia B3: 0,20% a.a. sobre o valor investido
      - IOF não aplicado (prazo >= 30 dias)
    """
    dias = int(prazo_anos * 365)
    taxa_efetiva = _taxa_efetiva_anual(titulo, ipca_projetado, selic_projetada)

    valor_bruto = valor_inicial * (1 + taxa_efetiva) ** prazo_anos
    ganho_bruto = valor_bruto - valor_inicial

    aliq = aliquota_ir(dias)
    ir = ganho_bruto * aliq

    custodia = valor_inicial * 0.002 * prazo_anos  # 0,20% a.a. sobre principal

    valor_liquido = valor_bruto - ir - custodia
    rent_total = (valor_liquido / valor_inicial - 1) * 100
    rent_aa = ((valor_liquido / valor_inicial) ** (1 / prazo_anos) - 1) * 100

    return ResultadoSimulacao(
        titulo_nome=titulo.nome,
        valor_inicial=round(valor_inicial, 2),
        prazo_anos=prazo_anos,
        ipca_projetado=ipca_projetado,
        taxa_efetiva_aa=round(taxa_efetiva * 100, 4),
        valor_bruto=round(valor_bruto, 2),
        ganho_bruto=round(ganho_bruto, 2),
        aliquota_ir=round(aliq * 100, 1),
        ir_valor=round(ir, 2),
        custodia_valor=round(custodia, 2),
        valor_liquido=round(valor_liquido, 2),
        rentabilidade_liquida_aa=round(rent_aa, 4),
        rentabilidade_liquida_total=round(rent_total, 4),
    )


def _taxa_efetiva_anual(
    titulo: Titulo,
    ipca: float,
    selic: float,
) -> float:
    """Retorna taxa efetiva anual como decimal (não percentual)."""
    if titulo.tipo == TipoTitulo.SELIC:
        return selic / 100
    if titulo.tipo in (TipoTitulo.IPCA, TipoTitulo.IPCA_JUROS):
        # Capitalização composta: (1+IPCA)(1+spread) - 1
        return (1 + ipca / 100) * (1 + titulo.taxa_juros / 100) - 1
    return titulo.taxa_juros / 100


# ---------------------------------------------------------------------------
# Duration e Convexidade
# ---------------------------------------------------------------------------

def calcular_duration_convexidade(
    titulo: Titulo,
    selic: float = 10.5,
    ipca: float = 5.5,
    choque_bps: int = 100,
) -> AnaliseCarteira:
    """
    Calcula Duration de Macaulay, Duration Modificada e Convexidade.

    Para títulos sem cupom (zero-coupon):
      - Duration de Macaulay = anos até vencimento
      - Duration Modificada  = D_mac / (1 + y)
      - Convexidade          = T*(T+1) / (1+y)^2

    Para títulos com cupom semestral (NTN-B, NTN-F):
      Fluxos de caixa descontados pela taxa efetiva.

    A variação estimada de preço dado um choque de taxa:
      ΔP/P ≈ -DM * Δy + 0.5 * C * Δy²
    """
    taxa = _taxa_efetiva_anual(titulo, ipca, selic)
    T = titulo.anos_ate_vencimento
    preco = titulo.preco_unitario

    if titulo.tipo in (TipoTitulo.IPCA_JUROS,) or "JUROS" in titulo.nome.upper():
        d_mac, convex = _duration_com_cupom(titulo, taxa)
    else:
        # Zero-coupon / bullet
        d_mac = T
        convex = T * (T + 1) / (1 + taxa) ** 2

    d_mod = d_mac / (1 + taxa)
    delta_y = choque_bps / 10_000

    # Aproximação de 2ª ordem (Taylor)
    var_estimada = (-d_mod * delta_y + 0.5 * convex * delta_y**2) * 100

    # Preço "real" pós-choque pelo modelo de fluxo descontado
    nova_taxa = taxa + delta_y
    preco_novo = _preco_pos_choque(titulo, taxa, nova_taxa)
    var_real = ((preco_novo / preco) - 1) * 100 if preco > 0 else 0.0

    return AnaliseCarteira(
        duration_macaulay=round(d_mac, 4),
        duration_modificada=round(d_mod, 4),
        convexidade=round(convex, 4),
        preco_atual=preco,
        variacao_taxa_bps=choque_bps,
        variacao_preco_estimada=round(var_estimada, 4),
        variacao_preco_real=round(var_real, 4),
    )


def _duration_com_cupom(titulo: Titulo, taxa: float) -> tuple[float, float]:
    """Duration de Macaulay e convexidade para títulos com cupom semestral."""
    T = titulo.anos_ate_vencimento
    cupom_aa = 0.06  # NTN-B paga 6% a.a. em cupons semestrais
    vf = titulo.preco_unitario  # valor de face aproximado (usa PU)
    n_periodos = max(1, int(T * 2))  # semestrais

    fluxos = []
    for i in range(1, n_periodos + 1):
        t_i = i / 2  # em anos
        cf = vf * cupom_aa / 2
        if i == n_periodos:
            cf += vf  # principal no último cupom
        pv_cf = cf / (1 + taxa) ** t_i
        fluxos.append((t_i, pv_cf))

    preco_calc = sum(pv for _, pv in fluxos)
    if preco_calc == 0:
        return T, T * (T + 1) / (1 + taxa) ** 2

    d_mac = sum(t * pv for t, pv in fluxos) / preco_calc
    convex = sum(t * (t + 1) * pv for t, pv in fluxos) / (preco_calc * (1 + taxa) ** 2)
    return d_mac, convex


def _preco_pos_choque(titulo: Titulo, taxa_orig: float, taxa_nova: float) -> float:
    """Reprecia o título sob nova taxa (modelo simplificado bullet)."""
    T = titulo.anos_ate_vencimento
    vf = titulo.preco_unitario * (1 + taxa_orig) ** T  # valor futuro implícito
    return vf / (1 + taxa_nova) ** T


# ---------------------------------------------------------------------------
# Curva de Juros — Estrutura a Termo
# ---------------------------------------------------------------------------

def construir_curva_juros(titulos: list[Titulo]) -> CurvaJuros:
    """
    Extrai pontos da curva dos títulos disponíveis e interpola via
    Cubic Spline para uma grade de vencimentos anuais.
    """
    hoje = date.today()

    pre_pontos: list[tuple[float, float]] = []
    ipca_pontos: list[tuple[float, float]] = []
    selic_pontos: list[tuple[float, float]] = []

    for t in titulos:
        anos = max(0.1, (t.vencimento - hoje).days / 365.25)
        if t.tipo == TipoTitulo.PREFIXADO:
            pre_pontos.append((anos, t.taxa_juros))
        elif t.tipo in (TipoTitulo.IPCA, TipoTitulo.IPCA_JUROS):
            ipca_pontos.append((anos, t.taxa_juros))
        elif t.tipo == TipoTitulo.SELIC:
            selic_pontos.append((anos, 10.50))  # proxy: Selic meta

    anos_grade = [1, 2, 3, 5, 7, 10, 15, 20, 30]
    labels = [f"{a}a" for a in anos_grade]

    taxas_pre = _interpolar(pre_pontos, anos_grade)
    taxas_ipca = _interpolar(ipca_pontos, anos_grade)
    taxas_selic = _interpolar(selic_pontos or [(1, 10.5), (2, 10.5)], anos_grade)

    return CurvaJuros(
        vencimentos=labels,
        taxas_pre=taxas_pre,
        taxas_ipca=taxas_ipca,
        taxas_selic=taxas_selic,
    )


def _interpolar(pontos: list[tuple[float, float]], grade: list[int]) -> list[float]:
    if len(pontos) < 2:
        val = pontos[0][1] if pontos else 0.0
        return [round(val, 2)] * len(grade)

    pontos_sorted = sorted(pontos, key=lambda x: x[0])
    xs = [p[0] for p in pontos_sorted]
    ys = [p[1] for p in pontos_sorted]

    cs = CubicSpline(xs, ys, extrapolate=True)
    resultado = []
    for g in grade:
        val = float(cs(g))
        resultado.append(round(max(0.0, val), 2))
    return resultado


# ---------------------------------------------------------------------------
# Análise comparativa entre títulos
# ---------------------------------------------------------------------------

def comparar_titulos(
    titulos: list[Titulo],
    valor: float = 10_000,
    prazo_anos: float = 2,
    ipca: float = 5.5,
    selic: float = 10.5,
) -> pd.DataFrame:
    """
    Retorna DataFrame com simulação padronizada para comparação de todos
    os títulos elegíveis (prazo <= anos_ate_vencimento).
    """
    registros = []
    for t in titulos:
        if t.anos_ate_vencimento < prazo_anos:
            continue
        sim = simular_investimento(t, valor, prazo_anos, ipca, selic)
        registros.append({
            "Título": t.nome,
            "Tipo": t.tipo.value,
            "Vencimento": t.vencimento.strftime("%d/%m/%Y"),
            "Taxa (% a.a.)": t.taxa_display,
            "Taxa efetiva (%)": round(sim.taxa_efetiva_aa, 2),
            "Valor bruto (R$)": sim.valor_bruto,
            "IR (R$)": sim.ir_valor,
            "Alíquota IR (%)": sim.aliquota_ir,
            "Valor líquido (R$)": sim.valor_liquido,
            "Rent. líquida a.a. (%)": sim.rentabilidade_liquida_aa,
            "Rent. líquida total (%)": sim.rentabilidade_liquida_total,
        })
    df = pd.DataFrame(registros)
    if not df.empty:
        df.sort_values("Rent. líquida a.a. (%)", ascending=False, inplace=True)
        df.reset_index(drop=True, inplace=True)
    return df
