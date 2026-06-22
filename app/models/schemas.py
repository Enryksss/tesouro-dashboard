from __future__ import annotations
from datetime import date, datetime
from enum import Enum
from typing import Optional
from pydantic import BaseModel, Field, computed_field


class TipoTitulo(str, Enum):
    SELIC = "pos"          # Tesouro Selic (LFT)
    PREFIXADO = "pre"      # Tesouro Prefixado (LTN / NTN-F)
    IPCA = "ipca"          # Tesouro IPCA+ (NTN-B Principal)
    IPCA_JUROS = "ipca_c"  # Tesouro IPCA+ com Juros Semestrais (NTN-B)


class RiscoInflacao(str, Enum):
    BAIXO = "baixo"
    PROTEGIDO = "protegido"
    EXPOSTO = "exposto"


class Titulo(BaseModel):
    nome: str
    codigo: str
    tipo: TipoTitulo
    vencimento: date
    taxa_juros: float = Field(description="Taxa anual nominal (%)")
    taxa_spread: float = Field(default=0.0, description="Spread sobre indexador (%)")
    preco_unitario: float
    investimento_minimo: float
    indexador: Optional[str] = None

    @computed_field
    @property
    def risco_inflacao(self) -> RiscoInflacao:
        if self.tipo == TipoTitulo.SELIC:
            return RiscoInflacao.BAIXO
        if self.tipo in (TipoTitulo.IPCA, TipoTitulo.IPCA_JUROS):
            return RiscoInflacao.PROTEGIDO
        return RiscoInflacao.EXPOSTO

    @computed_field
    @property
    def taxa_display(self) -> str:
        if self.tipo == TipoTitulo.SELIC:
            return "100% Selic"
        if self.tipo in (TipoTitulo.IPCA, TipoTitulo.IPCA_JUROS):
            return f"IPCA + {self.taxa_juros:.2f}%"
        return f"{self.taxa_juros:.2f}% a.a."

    @computed_field
    @property
    def anos_ate_vencimento(self) -> float:
        return (self.vencimento - date.today()).days / 365.25


class MacroIndicadores(BaseModel):
    selic_meta: float
    selic_data: str
    ipca_12m: float
    ipca_data: str
    juro_real: float
    focus_selic_fim_ano: Optional[float] = None
    atualizado_em: datetime = Field(default_factory=datetime.now)


class ResultadoSimulacao(BaseModel):
    titulo_nome: str
    valor_inicial: float
    prazo_anos: float
    ipca_projetado: float
    taxa_efetiva_aa: float
    valor_bruto: float
    ganho_bruto: float
    aliquota_ir: float
    ir_valor: float
    custodia_valor: float
    valor_liquido: float
    rentabilidade_liquida_aa: float
    rentabilidade_liquida_total: float


class AnaliseCarteira(BaseModel):
    duration_modificada: float = Field(description="Duration modificada em anos")
    duration_macaulay: float = Field(description="Duration de Macaulay em anos")
    convexidade: float
    preco_atual: float
    variacao_taxa_bps: int = Field(description="Choque em basis points")
    variacao_preco_estimada: float = Field(description="% estimado de variação no preço")
    variacao_preco_real: float = Field(description="% real de variação no preço")


class CurvaJuros(BaseModel):
    vencimentos: list[str]
    taxas_pre: list[float]
    taxas_ipca: list[float]
    taxas_selic: list[float]
    data_referencia: date = Field(default_factory=date.today)
