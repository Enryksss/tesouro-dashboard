/* ============================================================
   Tesouro Direto Dashboard — Frontend JS
   Conecta à API FastAPI e renderiza todos os componentes.
   ============================================================ */

const API = "";  // mesmo domínio

// ── Utilitários ──────────────────────────────────────────────

const fmt_brl = (v) =>
  new Intl.NumberFormat("pt-BR", { style: "currency", currency: "BRL" }).format(v);
const fmt_pct = (v, d = 2) => `${Number(v).toFixed(d)}%`;
const fmt_date = (iso) => {
  if (!iso) return "—";
  const [y, m, d] = String(iso).split(/[-\/T]/);
  return `${d}/${m}/${y}`;
};

async function apiFetch(path) {
  const r = await fetch(API + path);
  if (!r.ok) throw new Error(`API ${path} → ${r.status}`);
  return r.json();
}

async function apiPost(path) {
  const r = await fetch(API + path, { method: "POST" });
  if (!r.ok) throw new Error(`API ${path} → ${r.status}`);
  return r.json();
}

// ── Estado global ─────────────────────────────────────────────

let state = { titulos: [], macro: null, curva: null, simChart: null, curvaCharts: {} };

// ── Inicialização ─────────────────────────────────────────────

document.addEventListener("DOMContentLoaded", async () => {
  setupTabs();
  setupFilters();
  await Promise.all([loadMacro(), loadTitulos()]);
  setupSimulador();
  setupDuration();
  setupComparar();
  setStatus("online");
});

function setStatus(s) {
  const el = document.getElementById("status-badge");
  el.textContent = s === "online" ? "● Dados atualizados" : "● Erro de conexão";
  el.style.background = s === "online" ? "rgba(255,255,255,0.15)" : "rgba(220,50,50,0.4)";
  document.getElementById("last-update").textContent =
    "Atualizado às " + new Date().toLocaleTimeString("pt-BR", { hour: "2-digit", minute: "2-digit" });
}

// ── Tabs ──────────────────────────────────────────────────────

function setupTabs() {
  document.querySelectorAll(".tab").forEach((btn) => {
    btn.addEventListener("click", () => {
      document.querySelectorAll(".tab").forEach((b) => b.classList.remove("active"));
      document.querySelectorAll(".tab-content").forEach((c) => c.classList.remove("active"));
      btn.classList.add("active");
      document.getElementById("tab-" + btn.dataset.tab).classList.add("active");
      if (btn.dataset.tab === "curva" && !state.curva) loadCurva();
    });
  });
}

// ── Macro ─────────────────────────────────────────────────────

async function loadMacro() {
  try {
    const m = await apiFetch("/api/macro");
    state.macro = m;
    renderMacro(m);
  } catch (e) {
    console.error(e);
    setStatus("error");
  }
}

function renderMacro(m) {
  const row = document.getElementById("metrics-row");
  const best = state.titulos.length
    ? state.titulos.reduce((a, b) => (a.taxa_juros > b.taxa_juros ? a : b))
    : null;

  row.innerHTML = `
    ${metricCard("Selic Meta", fmt_pct(m.selic_meta, 2), `<span class="delta-dn">▼ ciclo em queda</span>`)}
    ${metricCard("IPCA 12m", fmt_pct(m.ipca_12m, 2), `Acumulado — ${m.ipca_data}`)}
    ${metricCard("Juro Real", fmt_pct(m.juro_real, 2), "Selic − IPCA")}
    ${metricCard("Títulos Ativos", state.titulos.length || "—", "Para compra hoje")}
    ${metricCard(
      "Melhor Spread",
      best ? best.taxa_display : "—",
      best ? best.nome : ""
    )}
  `;
}

function metricCard(label, value, delta) {
  return `<div class="metric-card">
    <div class="metric-label">${label}</div>
    <div class="metric-value">${value}</div>
    <div class="metric-delta">${delta}</div>
  </div>`;
}

// ── Títulos ───────────────────────────────────────────────────

async function loadTitulos() {
  try {
    state.titulos = await apiFetch("/api/titulos");
    renderTitulos(state.titulos);
    populateTituloSelects();
    if (state.macro) renderMacro(state.macro); // atualiza "melhor spread"
  } catch (e) {
    console.error(e);
  }
}

function renderTitulos(titulos) {
  const tbody = document.getElementById("titulos-body");
  tbody.innerHTML = titulos.map((t) => {
    const riscoCls = t.risco_inflacao === "baixo" ? "risco-low" : t.risco_inflacao === "protegido" ? "risco-mid" : "risco-hi";
    const riscoTxt = t.risco_inflacao === "baixo" ? "✔ Baixo" : t.risco_inflacao === "protegido" ? "◈ Protegido" : "⚠ Exposto";
    const tipoCls = t.tipo === "pos" ? "pill-pos" : t.tipo === "pre" ? "pill-pre" : "pill-ipca";
    const tipoTxt = t.tipo === "pos" ? "Pós-fixado" : t.tipo === "pre" ? "Prefixado" : "Híbrido IPCA+";
    const anos = Number(t.anos_ate_vencimento).toFixed(1);

    return `<tr onclick="analisarTitulo('${t.codigo}')" data-tipo="${t.tipo}">
      <td style="font-weight:500;">${t.nome}</td>
      <td>${fmt_date(t.vencimento)}</td>
      <td><span class="pill ${tipoCls}">${tipoTxt}</span></td>
      <td style="font-weight:500;">${t.taxa_display}</td>
      <td>${fmt_brl(t.preco_unitario)}</td>
      <td>${fmt_brl(t.investimento_minimo)}</td>
      <td class="${riscoCls}">${riscoTxt}</td>
      <td>${anos}a</td>
    </tr>`;
  }).join("");
}

function setupFilters() {
  document.querySelectorAll(".filter-btn").forEach((btn) => {
    btn.addEventListener("click", () => {
      document.querySelectorAll(".filter-btn").forEach((b) => b.classList.remove("active"));
      btn.classList.add("active");
      const f = btn.dataset.filter;
      const rows = document.querySelectorAll("#titulos-body tr");
      rows.forEach((r) => {
        r.style.display = !f || r.dataset.tipo === f || r.dataset.tipo?.startsWith(f) ? "" : "none";
      });
    });
  });
}

function populateTituloSelects() {
  const selects = ["sim-titulo", "dur-titulo"];
  selects.forEach((id) => {
    const sel = document.getElementById(id);
    if (!sel) return;
    sel.innerHTML = state.titulos.map(
      (t) => `<option value="${t.codigo}">${t.nome} (${t.taxa_display})</option>`
    ).join("");
  });
}

// ── Análise de um título (ao clicar na tabela) ────────────────

async function analisarTitulo(codigo) {
  // Muda para a aba de análise e carrega duration
  document.querySelectorAll(".tab").forEach((b) => b.classList.remove("active"));
  document.querySelectorAll(".tab-content").forEach((c) => c.classList.remove("active"));
  document.querySelector('[data-tab="analise"]').classList.add("active");
  document.getElementById("tab-analise").classList.add("active");

  document.getElementById("dur-titulo").value = codigo;
  document.getElementById("btn-duration").click();
}

// ── Curva de Juros ────────────────────────────────────────────

async function loadCurva() {
  try {
    const curva = await apiFetch("/api/curva");
    state.curva = curva;
    renderCurva(curva);
  } catch (e) {
    console.error(e);
  }
}

function renderCurva(c) {
  const grid = "#5c7fa3";
  const opts = (min) => ({
    responsive: true, maintainAspectRatio: false,
    plugins: { legend: { display: false } },
    scales: {
      x: { grid: { color: "rgba(0,0,0,0.05)" }, ticks: { color: "#666", font: { size: 11 } } },
      y: { min, grid: { color: "rgba(0,0,0,0.05)" }, ticks: { color: "#666", font: { size: 11 }, callback: (v) => v + "%" } },
    },
  });

  new Chart(document.getElementById("chart-pre"), {
    type: "line",
    data: {
      labels: c.vencimentos,
      datasets: [{
        data: c.taxas_pre, borderColor: "#1a5c3a", backgroundColor: "rgba(26,92,58,0.07)",
        tension: 0.4, fill: true, pointRadius: 4,
      }],
    },
    options: opts(Math.min(...c.taxas_pre) - 0.5),
  });

  new Chart(document.getElementById("chart-ipca"), {
    type: "bar",
    data: {
      labels: c.vencimentos,
      datasets: [{ data: c.taxas_ipca, backgroundColor: "#b8952a", borderRadius: 4 }],
    },
    options: { ...opts(Math.min(...c.taxas_ipca) - 0.3), plugins: { legend: { display: false } } },
  });

  // Benchmark
  const bench = [4.2, 4.2, 4.2, 4.2, 4.2, 4.2, 4.2, 4.2, 4.2];  // poupança proxy
  const cdi =   [10.40, 10.40, 10.40, 10.40, 10.40, 10.40, 10.40, 10.40, 10.40];
  new Chart(document.getElementById("chart-bench"), {
    type: "line",
    data: {
      labels: c.vencimentos,
      datasets: [
        { label: "Prefixado", data: c.taxas_pre, borderColor: "#1a5c3a", tension: 0.4, pointRadius: 3, borderDash: [] },
        { label: "CDI bruto", data: cdi, borderColor: "#b8952a", tension: 0, pointRadius: 0, borderDash: [5, 3] },
        { label: "Poupança", data: bench, borderColor: "#aaa", tension: 0, pointRadius: 0, borderDash: [3, 3] },
      ],
    },
    options: {
      responsive: true, maintainAspectRatio: false,
      plugins: {
        legend: {
          display: true,
          labels: { color: "#555", font: { size: 11 }, boxWidth: 12, padding: 12 },
        },
      },
      scales: {
        x: { grid: { color: "rgba(0,0,0,0.05)" }, ticks: { color: "#666", font: { size: 11 } } },
        y: { grid: { color: "rgba(0,0,0,0.05)" }, ticks: { color: "#666", font: { size: 11 }, callback: (v) => v + "%" } },
      },
    },
  });
}

// ── Simulador ─────────────────────────────────────────────────

function setupSimulador() {
  document.getElementById("btn-simular").addEventListener("click", async () => {
    const codigo = document.getElementById("sim-titulo").value;
    const valor  = document.getElementById("sim-valor").value;
    const prazo  = document.getElementById("sim-prazo").value;
    const ipca   = document.getElementById("sim-ipca").value;
    const selic  = document.getElementById("sim-selic").value;

    const params = new URLSearchParams({ codigo, valor, prazo_anos: prazo, ipca_proj: ipca, selic_proj: selic });
    try {
      const r = await apiPost(`/api/simular?${params}`);
      renderSimResult(r);
    } catch (e) {
      alert("Erro na simulação: " + e.message);
    }
  });
}

function renderSimResult(r) {
  const box = document.getElementById("sim-result");
  box.style.display = "block";

  document.getElementById("result-grid").innerHTML = `
    ${resItem("Valor bruto", fmt_brl(r.valor_bruto))}
    ${resItem("IR (" + r.aliquota_ir + "%)", "-" + fmt_brl(r.ir_valor), "negative")}
    ${resItem("Custódia B3", "-" + fmt_brl(r.custodia_valor), "negative")}
    ${resItem("Valor líquido", fmt_brl(r.valor_liquido), "positive")}
    ${resItem("Rent. líquida a.a.", fmt_pct(r.rentabilidade_liquida_aa), "positive")}
    ${resItem("Rent. líquida total", fmt_pct(r.rentabilidade_liquida_total), "positive")}
  `;

  if (state.simChart) state.simChart.destroy();
  state.simChart = new Chart(document.getElementById("chart-sim"), {
    type: "bar",
    data: {
      labels: ["Valor inicial", "Bruto", "IR", "Custódia", "Líquido"],
      datasets: [{
        data: [r.valor_inicial, r.valor_bruto, r.ir_valor, r.custodia_valor, r.valor_liquido],
        backgroundColor: ["#aaa", "#1a5c3a", "#b83232", "#b8952a", "#2d8c5c"],
        borderRadius: 5,
      }],
    },
    options: {
      responsive: true, maintainAspectRatio: false,
      plugins: { legend: { display: false } },
      scales: {
        x: { grid: { display: false }, ticks: { color: "#666", font: { size: 11 } } },
        y: { grid: { color: "rgba(0,0,0,0.05)" }, ticks: { color: "#666", font: { size: 11 }, callback: (v) => "R$ " + v.toLocaleString("pt-BR") } },
      },
    },
  });
}

function resItem(label, value, cls = "") {
  return `<div class="res-item">
    <div class="res-label">${label}</div>
    <div class="res-value ${cls}">${value}</div>
  </div>`;
}

// ── Duration & Convexidade ────────────────────────────────────

function setupDuration() {
  document.getElementById("btn-duration").addEventListener("click", async () => {
    const codigo = document.getElementById("dur-titulo").value;
    const bps    = document.getElementById("dur-bps").value;
    const selic  = state.macro?.selic_meta ?? 10.5;
    const ipca   = state.macro?.ipca_12m ?? 5.5;

    const params = new URLSearchParams({ choque_bps: bps, selic, ipca });
    try {
      const r = await apiFetch(`/api/duration/${codigo}?${params}`);
      renderDuration(r, bps);
    } catch (e) {
      alert("Erro: " + e.message);
    }
  });
}

function renderDuration(r, bps) {
  const box = document.getElementById("duration-result");
  box.style.display = "block";

  document.getElementById("dur-grid").innerHTML = `
    ${durItem("Duration Macaulay", r.duration_macaulay.toFixed(2) + " anos")}
    ${durItem("Duration Modificada", r.duration_modificada.toFixed(2) + " anos")}
    ${durItem("Convexidade", r.convexidade.toFixed(2))}
    ${durItem("Preço atual", fmt_brl(r.preco_atual))}
    ${durItem("Var. estimada (Δ" + bps + "bps)", fmt_pct(r.variacao_preco_estimada, 2), r.variacao_preco_estimada < 0 ? "color:#b83232" : "color:#1a5c3a")}
    ${durItem("Var. real (modelo)", fmt_pct(r.variacao_preco_real, 2), r.variacao_preco_real < 0 ? "color:#b83232" : "color:#1a5c3a")}
  `;

  const dm = r.duration_modificada;
  const risco = dm < 2 ? "baixo (título curto)" : dm < 5 ? "moderado" : "alto — sensível a variações de taxa";
  document.getElementById("dur-insight").innerHTML =
    `<strong>Interpretação:</strong> Duration Modificada de ${dm.toFixed(2)} anos indica risco ${risco}. 
    Um aumento de ${bps}bps na taxa implica queda estimada de ${Math.abs(r.variacao_preco_estimada).toFixed(2)}% no preço do título (marcação a mercado).
    A convexidade de ${r.convexidade.toFixed(2)} ${r.convexidade > 5 ? "protege parcialmente em cenários de alta volatilidade" : "tem impacto marginal no curto prazo"}.`;
}

function durItem(label, value, style = "") {
  return `<div class="dur-item">
    <div class="dur-label">${label}</div>
    <div class="dur-value" style="${style}">${value}</div>
  </div>`;
}

// ── Comparativo ───────────────────────────────────────────────

function setupComparar() {
  document.getElementById("btn-comparar").addEventListener("click", async () => {
    const valor = document.getElementById("cmp-valor").value;
    const prazo = document.getElementById("cmp-prazo").value;
    const ipca  = state.macro?.ipca_12m ?? 5.5;
    const selic = state.macro?.selic_meta ?? 10.5;

    const params = new URLSearchParams({ valor, prazo_anos: prazo, ipca_proj: ipca, selic_proj: selic });
    try {
      const rows = await apiFetch(`/api/comparar?${params}`);
      renderComparar(rows);
    } catch (e) {
      alert("Erro: " + e.message);
    }
  });

  // carrega ao abrir a página
  setTimeout(() => document.getElementById("btn-comparar").click(), 800);
}

function renderComparar(rows) {
  const tbody = document.getElementById("cmp-body");
  const rankCls = ["rank-first", "rank-second", "rank-third"];
  tbody.innerHTML = rows.map((r, i) => `
    <tr class="${rankCls[i] || ""}">
      <td>${i + 1}</td>
      <td style="font-weight:500;">${r["Título"]}</td>
      <td>${fmt_pct(r["Taxa efetiva (%)"], 2)}</td>
      <td style="font-weight:500;">${fmt_brl(r["Valor líquido (R$)"])}</td>
      <td style="color:#1a5c3a;font-weight:600;">${fmt_pct(r["Rent. líquida a.a. (%)"], 2)}</td>
      <td>${fmt_pct(r["Rent. líquida total (%)"], 2)}</td>
    </tr>`).join("");
}
