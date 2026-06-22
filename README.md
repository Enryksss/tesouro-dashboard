# Tesouro Direto Dashboard

Dashboard de análise de títulos públicos federais brasileiros, construído com **FastAPI + Python + Chart.js**.

## Arquitetura

```
tesouro_dashboard/
├── app/
│   ├── api/
│   │   └── routes.py          # Endpoints REST (FastAPI)
│   ├── core/
│   │   └── config.py          # Settings (pydantic-settings + .env)
│   ├── models/
│   │   └── schemas.py         # Pydantic models (Titulo, MacroIndicadores, ...)
│   ├── services/
│   │   ├── data_fetcher.py    # Coleta BCB SGS + Tesouro Direto (httpx + TTLCache)
│   │   └── analytics.py       # Motor financeiro (duration, convexidade, simulação)
│   └── main.py                # App factory + APScheduler
├── frontend/
│   ├── static/
│   │   ├── css/main.css
│   │   └── js/app.js          # SPA vanilla JS → consome a API
│   └── templates/
│       └── index.html
├── tests/
│   └── test_analytics.py      # pytest — 18 testes unitários
├── run.py                     # Entrypoint uvicorn
├── requirements.txt
└── .env.example
```

## Fontes de Dados (gratuitas, sem autenticação)

| Fonte | Endpoint | Dados |
|-------|----------|-------|
| BCB SGS série 432 | `api.bcb.gov.br` | Selic meta |
| BCB SGS série 433 | `api.bcb.gov.br` | IPCA mensal |
| BCB Olinda / Focus | `olinda.bcb.gov.br` | Expectativas de mercado |
| Tesouro Direto CSV | `cdn.tesouro.gov.br` | Preços e taxas diários |

## Endpoints da API

| Método | Rota | Descrição |
|--------|------|-----------|
| `GET` | `/api/macro` | Selic, IPCA 12m, juro real |
| `GET` | `/api/titulos?tipo=pre` | Lista de títulos (filtrável por tipo) |
| `GET` | `/api/curva` | Estrutura a termo interpolada (Cubic Spline) |
| `POST` | `/api/simular?codigo=...&valor=...` | Simulação com IR e custódia B3 |
| `GET` | `/api/duration/{codigo}?choque_bps=100` | Duration + convexidade + MTM |
| `GET` | `/api/comparar?valor=10000&prazo_anos=2` | Ranking de rentabilidade líquida |

## Instalação e Execução

```bash
# 1. Clone e entre na pasta
cd tesouro_dashboard

# 2. Ambiente virtual
python -m venv .venv
source .venv/bin/activate        # Windows: .venv\Scripts\activate

# 3. Dependências
pip install -r requirements.txt

# 4. Variáveis de ambiente
cp .env.example .env

# 5. Rodar
python run.py
# → http://localhost:8000
```

## Testes

```bash
pytest tests/ -v
```

## Funcionalidades

### Dashboard
- Indicadores macro em tempo real (Selic, IPCA, juro real)
- Tabela de todos os títulos disponíveis com filtros por tipo
- Curva de juros interpolada (Cubic Spline) para 1–30 anos

### Simulador
- Valor bruto, IR (tabela regressiva), custódia B3 (0,20% a.a.)
- IPCA e Selic projetados configuráveis
- Gráfico de decomposição do resultado

### Análise de Risco
- **Duration de Macaulay** — prazo médio ponderado dos fluxos
- **Duration Modificada** — sensibilidade do preço à taxa
- **Convexidade** — ajuste de 2ª ordem (Taylor) para grandes choques
- **Marcação a mercado** — variação estimada vs. variação real do preço dado um choque de taxa configurável em basis points

### Comparativo
- Tabela ranqueada por rentabilidade líquida para qualquer prazo e valor
- Filtra automaticamente títulos com vencimento inferior ao prazo escolhido

## Configuração (.env)

```env
CACHE_TTL=300               # Cache em segundos (padrão: 5 min)
DATA_REFRESH_MINUTES=5      # Atualização automática do scheduler
APP_PORT=8000
```
