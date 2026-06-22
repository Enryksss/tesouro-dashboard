"""
Endpoints REST da API de Renda Fixa — Tesouro Direto.

GET /api/macro          — Indicadores macroeconômicos (Selic, IPCA, juro real)
GET /api/titulos        — Lista de títulos disponíveis com taxas e preços
GET /api/curva          — Estrutura a termo de taxas de juros (interpolada)
POST /api/simular       — Simulação de investimento com IR e custódia
GET /api/duration/{cod} — Duration e convexidade de um título
GET /api/comparar       — Tabela comparativa (todos os títulos no prazo)
GET /api/health         — Health check
"""

from __future__ import annotations
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi.responses import JSONResponse

from app.core.config import Settings, get_settings
from app.models.schemas import AnaliseCarteira, CurvaJuros, MacroIndicadores, ResultadoSimulacao
from app.services import analytics, data_fetcher

router = APIRouter(prefix="/api", tags=["tesouro"])


# ---------------------------------------------------------------------------
# Health
# ---------------------------------------------------------------------------

@router.get("/health")
async def health():
    return {"status": "ok"}


# ---------------------------------------------------------------------------
# Macro
# ---------------------------------------------------------------------------

@router.get("/macro", response_model=MacroIndicadores)
async def get_macro():
    """Retorna Selic meta, IPCA acumulado 12m e juro real."""
    return await data_fetcher.fetch_macro_indicadores()


# ---------------------------------------------------------------------------
# Títulos
# ---------------------------------------------------------------------------

@router.get("/titulos")
async def get_titulos(
    tipo: Optional[str] = Query(None, description="Filtro: pos | pre | ipca | ipca_c"),
):
    """Lista títulos disponíveis. Filtrável por tipo."""
    titulos = await data_fetcher.fetch_titulos()
    if tipo:
        titulos = [t for t in titulos if t.tipo.value == tipo]
    return [t.model_dump(mode="json") for t in titulos]


# ---------------------------------------------------------------------------
# Curva de juros
# ---------------------------------------------------------------------------

@router.get("/curva", response_model=CurvaJuros)
async def get_curva():
    """Estrutura a termo interpolada (Cubic Spline) para 1–30 anos."""
    titulos = await data_fetcher.fetch_titulos()
    return analytics.construir_curva_juros(titulos)


# ---------------------------------------------------------------------------
# Simulação
# ---------------------------------------------------------------------------

@router.post("/simular", response_model=ResultadoSimulacao)
async def simular(
    codigo: str = Query(..., description="Código do título (ex: LTN270101)"),
    valor: float = Query(10_000, gt=30, description="Valor inicial em R$"),
    prazo_anos: float = Query(2.0, gt=0, le=40, description="Prazo em anos"),
    ipca_proj: float = Query(5.5, description="IPCA projetado (%)"),
    selic_proj: float = Query(10.5, description="Selic projetada (%)"),
):
    titulos = await data_fetcher.fetch_titulos()
    titulo = next((t for t in titulos if t.codigo == codigo), None)
    if not titulo:
        raise HTTPException(404, f"Título '{codigo}' não encontrado.")
    return analytics.simular_investimento(titulo, valor, prazo_anos, ipca_proj, selic_proj)


# ---------------------------------------------------------------------------
# Duration / Convexidade
# ---------------------------------------------------------------------------

@router.get("/duration/{codigo}", response_model=AnaliseCarteira)
async def get_duration(
    codigo: str,
    choque_bps: int = Query(100, description="Choque de taxa em basis points"),
    selic: float = Query(10.5),
    ipca: float = Query(5.5),
):
    titulos = await data_fetcher.fetch_titulos()
    titulo = next((t for t in titulos if t.codigo == codigo), None)
    if not titulo:
        raise HTTPException(404, f"Título '{codigo}' não encontrado.")
    return analytics.calcular_duration_convexidade(titulo, selic, ipca, choque_bps)


# ---------------------------------------------------------------------------
# Comparativo
# ---------------------------------------------------------------------------

@router.get("/comparar")
async def comparar(
    valor: float = Query(10_000, gt=0),
    prazo_anos: float = Query(2.0, gt=0, le=40),
    ipca_proj: float = Query(5.5),
    selic_proj: float = Query(10.5),
):
    """Tabela comparativa de rentabilidade líquida entre todos os títulos elegíveis."""
    titulos = await data_fetcher.fetch_titulos()
    df = analytics.comparar_titulos(titulos, valor, prazo_anos, ipca_proj, selic_proj)
    return df.to_dict(orient="records")
