"""
Serviço de coleta de dados das APIs públicas:
  - Banco Central do Brasil (BCB Open Data / SGS)
  - Tesouro Direto (dados.gov.br / portal próprio)

Todas as fontes são gratuitas e não requerem autenticação.
"""

from __future__ import annotations
import logging
from datetime import date, datetime
from typing import Any

import httpx
from cachetools import TTLCache, cached

from app.core.config import get_settings
from app.models.schemas import MacroIndicadores, Titulo, TipoTitulo

logger = logging.getLogger(__name__)
settings = get_settings()

# Cache em memória — TTL configurável via .env
_macro_cache: TTLCache = TTLCache(maxsize=10, ttl=settings.CACHE_TTL)
_titulos_cache: TTLCache = TTLCache(maxsize=10, ttl=settings.CACHE_TTL)

# Fallback estático para quando as APIs estão indisponíveis
_TITULOS_FALLBACK: list[dict[str, Any]] = [
    {"nome": "Tesouro Selic 2027", "codigo": "LFT270301", "tipo": "pos",
     "vencimento": "2027-03-01", "taxa_juros": 0.0, "preco_unitario": 14842.10, "investimento_minimo": 148.42},
    {"nome": "Tesouro Selic 2029", "codigo": "LFT290301", "tipo": "pos",
     "vencimento": "2029-03-01", "taxa_juros": 0.0, "preco_unitario": 16031.45, "investimento_minimo": 160.31},
    {"nome": "Tesouro Prefixado 2027", "codigo": "LTN270101", "tipo": "pre",
     "vencimento": "2027-01-01", "taxa_juros": 11.89, "preco_unitario": 874.36, "investimento_minimo": 43.72},
    {"nome": "Tesouro Prefixado 2030", "codigo": "LTN300101", "tipo": "pre",
     "vencimento": "2030-01-01", "taxa_juros": 12.33, "preco_unitario": 657.19, "investimento_minimo": 32.86},
    {"nome": "Tesouro Prefixado 2033", "codigo": "LTN330101", "tipo": "pre",
     "vencimento": "2033-01-01", "taxa_juros": 12.71, "preco_unitario": 488.44, "investimento_minimo": 48.84},
    {"nome": "Tesouro IPCA+ 2029", "codigo": "NTNBP290515", "tipo": "ipca",
     "vencimento": "2029-05-15", "taxa_juros": 7.17, "preco_unitario": 4012.55, "investimento_minimo": 40.13},
    {"nome": "Tesouro IPCA+ 2035", "codigo": "NTNBP350515", "tipo": "ipca",
     "vencimento": "2035-05-15", "taxa_juros": 7.29, "preco_unitario": 2931.88, "investimento_minimo": 29.32},
    {"nome": "Tesouro IPCA+ 2045", "codigo": "NTNBP450515", "tipo": "ipca",
     "vencimento": "2045-05-15", "taxa_juros": 7.41, "preco_unitario": 1762.20, "investimento_minimo": 17.62},
    {"nome": "Tesouro IPCA+ c/ Juros 2030", "codigo": "NTNB300815", "tipo": "ipca_c",
     "vencimento": "2030-08-15", "taxa_juros": 7.11, "preco_unitario": 4487.92, "investimento_minimo": 44.88},
    {"nome": "Tesouro IPCA+ c/ Juros 2035", "codigo": "NTNB350815", "tipo": "ipca_c",
     "vencimento": "2035-08-15", "taxa_juros": 7.20, "preco_unitario": 4512.67, "investimento_minimo": 45.13},
    {"nome": "Tesouro IPCA+ c/ Juros 2045", "codigo": "NTNB450815", "tipo": "ipca_c",
     "vencimento": "2045-08-15", "taxa_juros": 7.35, "preco_unitario": 4198.44, "investimento_minimo": 41.98},
    {"nome": "Tesouro Prefixado c/ Juros 2031", "codigo": "NTNF310101", "tipo": "pre",
     "vencimento": "2031-01-01", "taxa_juros": 12.49, "preco_unitario": 1024.88, "investimento_minimo": 102.49},
]


async def _get(url: str, timeout: float = 10.0) -> Any:
    """GET assíncrono com timeout e logging de erros."""
    async with httpx.AsyncClient(timeout=timeout) as client:
        resp = await client.get(url, headers={"Accept": "application/json"})
        resp.raise_for_status()
        return resp.json()


# ---------------------------------------------------------------------------
# Indicadores macro — BCB SGS
# ---------------------------------------------------------------------------

async def fetch_macro_indicadores() -> MacroIndicadores:
    """
    Busca Selic meta (série 432) e IPCA mensal (série 433) do BCB.
    Calcula juro real = Selic − IPCA acumulado 12 meses.
    """
    cache_key = "macro"
    if cache_key in _macro_cache:
        return _macro_cache[cache_key]

    try:
        selic_raw, ipca_raw = await _fetch_selic(), await _fetch_ipca()
        selic_val = float(selic_raw[0]["valor"])
        selic_data = selic_raw[0]["data"]

        # IPCA acumulado 12 meses (produto dos fatores mensais)
        ipca_12m = _acumular_ipca(ipca_raw)
        ipca_data = ipca_raw[-1]["data"] if ipca_raw else ""

        indicadores = MacroIndicadores(
            selic_meta=selic_val,
            selic_data=selic_data,
            ipca_12m=round(ipca_12m, 2),
            ipca_data=ipca_data,
            juro_real=round(selic_val - ipca_12m, 2),
        )
    except Exception as exc:
        logger.warning("Falha ao buscar indicadores macro: %s. Usando fallback.", exc)
        indicadores = MacroIndicadores(
            selic_meta=10.50,
            selic_data=date.today().strftime("%d/%m/%Y"),
            ipca_12m=5.53,
            ipca_data=date.today().strftime("%d/%m/%Y"),
            juro_real=4.97,
            focus_selic_fim_ano=10.00,
        )

    _macro_cache[cache_key] = indicadores
    return indicadores


async def _fetch_selic() -> list[dict]:
    return await _get(settings.BCB_SELIC_URL)


async def _fetch_ipca() -> list[dict]:
    return await _get(settings.BCB_IPCA_URL)


def _acumular_ipca(dados: list[dict]) -> float:
    """Converte 12 retornos mensais em variação acumulada anual."""
    fator = 1.0
    for item in dados:
        fator *= 1 + float(item["valor"]) / 100
    return (fator - 1) * 100


# ---------------------------------------------------------------------------
# Títulos do Tesouro Direto
# ---------------------------------------------------------------------------

async def fetch_titulos() -> list[Titulo]:
    """
    Tenta buscar preços e taxas atuais do portal do Tesouro Direto.
    A API pública retorna JSON com estrutura proprietária que é parseada abaixo.
    Em caso de falha usa o fallback estático atualizado periodicamente.
    """
    cache_key = "titulos"
    if cache_key in _titulos_cache:
        return _titulos_cache[cache_key]

    titulos = await _parse_tesouro_api() or _titulos_from_fallback()
    _titulos_cache[cache_key] = titulos
    return titulos


async def _parse_tesouro_api() -> list[Titulo] | None:
    """
    O Tesouro Direto expõe os dados via:
    https://www.tesourodireto.com.br/json/br/com/b3/tesourodireto/enums/BrCom.B3.TesouroDireto.Enum.js
    e também via dados.gov.br (CSV diário).

    Tentamos o CSV do dados.gov.br primeiro por ser mais estável.
    """
    csv_url = (
        "https://www.tesourodireto.com.br/json/br/com/b3/tesourodireto/"
        "enums/BrCom.B3.TesouroDireto.Enum.js"
    )
    try:
        # Alternativa: dados abertos B3/STN via CSV
        import io
        import pandas as pd

        csv_open = (
            "https://cdn.tesouro.gov.br/sistemas-internos/apex/producao/sistemas/"
            "sistd/dados_cadastro_titulos_tesouro_direto.csv"
        )
        async with httpx.AsyncClient(timeout=15) as client:
            r = await client.get(csv_open)
            r.raise_for_status()
            df = pd.read_csv(io.StringIO(r.text), sep=";", encoding="latin1")

        titulos = _parse_csv_tesouro(df)
        if titulos:
            logger.info("Títulos carregados via CSV Tesouro (%d)", len(titulos))
            return titulos
    except Exception as exc:
        logger.warning("CSV Tesouro indisponível: %s", exc)

    return None


def _parse_csv_tesouro(df) -> list[Titulo]:
    """Normaliza o CSV do Tesouro Direto para o schema Titulo."""
    import pandas as pd
    titulos = []
    for _, row in df.iterrows():
        try:
            nome = str(row.get("NomeTitulo", "")).strip()
            venc_raw = str(row.get("DataVencimento", "")).strip()
            taxa_raw = str(row.get("TaxaCompra", "0")).replace(",", ".").strip()
            preco_raw = str(row.get("PUCompra", "0")).replace(",", ".").strip()

            if not nome or not venc_raw:
                continue

            tipo = _inferir_tipo(nome)
            taxa = float(taxa_raw) if taxa_raw else 0.0
            preco = float(preco_raw) if preco_raw else 0.0
            venc = pd.to_datetime(venc_raw, dayfirst=True).date()

            titulos.append(Titulo(
                nome=nome,
                codigo=nome.replace(" ", "")[:20],
                tipo=tipo,
                vencimento=venc,
                taxa_juros=taxa,
                preco_unitario=preco,
                investimento_minimo=round(preco * 0.01, 2),
            ))
        except Exception:
            continue
    return titulos


def _inferir_tipo(nome: str) -> TipoTitulo:
    n = nome.upper()
    if "SELIC" in n:
        return TipoTitulo.SELIC
    if "IPCA" in n and "JUROS" in n:
        return TipoTitulo.IPCA_JUROS
    if "IPCA" in n:
        return TipoTitulo.IPCA
    return TipoTitulo.PREFIXADO


def _titulos_from_fallback() -> list[Titulo]:
    """Constrói lista de Titulo a partir do fallback estático."""
    result = []
    for d in _TITULOS_FALLBACK:
        result.append(Titulo(
            nome=d["nome"],
            codigo=d["codigo"],
            tipo=TipoTitulo(d["tipo"]),
            vencimento=date.fromisoformat(d["vencimento"]),
            taxa_juros=d["taxa_juros"],
            preco_unitario=d["preco_unitario"],
            investimento_minimo=d["investimento_minimo"],
        ))
    return result
