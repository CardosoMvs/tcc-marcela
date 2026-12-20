/* Explorador de pixels brutos — uso x estoque de COS (Paraná, 1985–2025) */
(() => {
  "use strict";

  const $ = (s) => document.querySelector(s);
  const $$ = (s) => Array.from(document.querySelectorAll(s));
  const root = document.documentElement;

  const D = window.DASH_DATA;
  if (!D) {
    document.body.innerHTML =
      '<div class="error">dashboard/data.js não encontrado. Rode <code>python scripts/build_dashboard.py</code> e recarregue.</div>';
    return;
  }
  if (typeof echarts === "undefined") {
    document.body.innerHTML =
      '<div class="error">ECharts não carregou (CDN). Verifique a conexão e recarregue.</div>';
    return;
  }

  const ANOS = D.meta.anos;
  const USOS = D.meta.usos;
  const NU = USOS.length;
  const NY = ANOS.length;
  const MUNS = D.meta.municipios;
  const IME = D.meta.imediatas;
  const INT = D.meta.intermediarias;
  const INTERVALOS = D.meta.intervalos;
  const INTERVAL_KEYS = INTERVALOS.map((iv) => iv.join("-"));
  const PIX_M2 = Number(D.meta.pixel_area_m2) || 819;
  const PIX_HA = PIX_M2 / 10000;
  const MUN_BY_V = new Map(MUNS.map((m) => [m.v, m]));
  const IME_BY_V = new Map(IME.map((m) => [m.v, m]));
  const INT_BY_V = new Map(INT.map((m) => [m.v, m]));

  const nf0 = new Intl.NumberFormat("pt-BR", { maximumFractionDigits: 0 });
  const nf1 = new Intl.NumberFormat("pt-BR", { maximumFractionDigits: 1 });
  const nf2 = new Intl.NumberFormat("pt-BR", { maximumFractionDigits: 2 });
  const fmt0 = (v) => (v == null || !isFinite(v) ? "—" : nf0.format(v));
  const fmt1 = (v) => (v == null || !isFinite(v) ? "—" : nf1.format(v));
  const fmt2 = (v) => (v == null || !isFinite(v) ? "—" : nf2.format(v));
  const esc = (s) =>
    String(s).replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));

  // estoque em toneladas -> Mt, ou Gt quando passa de 1 bilhão de t
  function stockInfo(t) {
    if (t == null || !isFinite(t)) return { num: "—", unit: "Mt", text: "—" };
    if (t >= 1e9) return { num: fmt2(t / 1e9), unit: "Gt", text: fmt2(t / 1e9) + " Gt" };
    return { num: fmt1(t / 1e6), unit: "Mt", text: fmt1(t / 1e6) + " Mt" };
  }
  const stockText = (t) => stockInfo(t).text;

  const S = {
    nivel: "estado",
    id: null,
    ano: ANOS[NY - 1],
    intervalo: INTERVAL_KEYS.includes("1985-2025") ? "1985-2025" : INTERVAL_KEYS[INTERVAL_KEYS.length - 1],
    visiveis: new Set(),
    mapMetric: "carbono",
    mapBase: root.dataset.theme === "dark" ? "escuro" : "claro",
    scatterTodos: false,
  };

  let lastAgg = null;
  const CACHE = new Map();
  const charts = {};

  /* ------------------------------ tema ------------------------------ */
  function cssVar(name) {
    return getComputedStyle(root).getPropertyValue(name).trim();
  }
  function colors() {
    return {
      text: cssVar("--text") || "#191919",
      text2: cssVar("--text-2") || "#5f6b76",
      grid: cssVar("--grid") || "#e6eaee",
      surface: cssVar("--surface") || "#ffffff",
      border: cssVar("--border") || "rgba(11,11,11,.09)",
    };
  }
  function setTheme(t) {
    root.dataset.theme = t;
    localStorage.setItem("tccTheme", t);
    const b = $("#themeBtn");
    if (b) b.textContent = t === "dark" ? "☀" : "☾";
    renderAll();
  }
  const savedTheme = localStorage.getItem("tccTheme");
  root.dataset.theme = savedTheme || (matchMedia("(prefers-color-scheme: dark)").matches ? "dark" : "light");

  /* ------------------------------ helpers ------------------------------ */
  function chart(id) {
    if (!charts[id]) charts[id] = echarts.init($("#" + id));
    return charts[id];
  }
  function noData(id, msg) {
    if (charts[id]) {
      charts[id].dispose();
      delete charts[id];
    }
    $("#" + id).innerHTML = '<div class="empty-chart">' + esc(msg) + "</div>";
  }
  function prep(id) {
    const el = $("#" + id);
    if (el.querySelector(".empty-chart")) el.innerHTML = "";
    return chart(id);
  }
  function baseColors() {
    const c = colors();
    return {
      textStyle: { color: c.text, fontFamily: "system-ui, sans-serif" },
      tooltip: {
        backgroundColor: c.surface,
        borderColor: c.border,
        textStyle: { color: c.text, fontSize: 12 },
        extraCssText: "box-shadow:0 8px 24px rgba(0,0,0,.12);border-radius:8px;",
      },
    };
  }
  function axis(c) {
    return {
      axisLine: { lineStyle: { color: c.grid } },
      axisTick: { lineStyle: { color: c.grid } },
      axisLabel: { color: c.text2 },
      splitLine: { lineStyle: { color: c.grid } },
    };
  }
  const areaShort = (v) => (v >= 1000 ? fmt0(v) + " ha" : fmt1(v) + " ha");

  /* ------------------------------ seleção ------------------------------ */
  function selecionados() {
    if (S.nivel === "estado") return MUNS.map((m) => m.v);
    if (S.nivel === "intermediaria") return MUNS.filter((m) => m.int === S.id).map((m) => m.v);
    if (S.nivel === "imediata") return MUNS.filter((m) => m.ime === S.id).map((m) => m.v);
    return [S.id];
  }
  function regionNome() {
    if (S.nivel === "estado") return "Paraná (total)";
    if (S.nivel === "intermediaria") return (INT_BY_V.get(S.id) || {}).nome || "—";
    if (S.nivel === "imediata") return (IME_BY_V.get(S.id) || {}).nome || "—";
    return (MUN_BY_V.get(S.id) || {}).nome || "—";
  }
  function firstAvailable(level) {
    const pool = level === "intermediaria" ? INT : level === "imediata" ? IME : MUNS;
    for (const x of pool) {
      const ok =
        level === "municipio"
          ? !!D.municipios[x.v]
          : MUNS.some((m) => (level === "intermediaria" ? m.int === x.v : m.ime === x.v) && D.municipios[m.v]);
      if (ok) return x.v;
    }
    return pool[0].v;
  }

  /* ------------------------------ agregação ------------------------------ */
  function agregar(vs, key) {
    if (CACHE.has(key)) return CACHE.get(key);
    const A = Array.from({ length: NY }, () => new Float64Array(NU)); // área (ha)
    const P = Array.from({ length: NY }, () => new Float64Array(NU)); // pixels
    const SM = Array.from({ length: NY }, () => new Float64Array(NU)); // soma carbono
    const NN = Array.from({ length: NY }, () => new Float64Array(NU)); // pixels c/ carbono
    const SH = Array.from({ length: NY }, () => new Float64Array(NU)); // estoque (t)
    const T = {};
    INTERVAL_KEYS.forEach((k) => (T[k] = new Float64Array(NU * NU)));
    let presentes = 0;
    for (const v of vs) {
      const m = D.municipios[v];
      if (!m) continue;
      presentes++;
      const info = MUN_BY_V.get(v);
      // f = hectares por pixel do município (área oficial IBGE / nº de pixels)
      const f = info && info.f ? info.f : PIX_HA;
      for (let y = 0; y < NY; y++) {
        const a = m.a[y], s = m.s[y], n = m.n[y];
        const AY = A[y], PY = P[y], SY = SM[y], NYY = NN[y], SHY = SH[y];
        for (let u = 0; u < NU; u++) {
          AY[u] += a[u] * f;
          PY[u] += a[u];
          SY[u] += s[u];
          NYY[u] += n[u];
          SHY[u] += s[u] * f;
        }
      }
      if (m.t) {
        for (const ik of Object.keys(m.t)) {
          const arr = T[ik];
          if (!arr) continue;
          for (const tr of m.t[ik]) arr[tr[0] * NU + tr[1]] += tr[2] * f; // ha
        }
      }
    }
    const out = { A, P, SM, NN, SH, T, presentes };
    CACHE.set(key, out);
    return out;
  }

  const areaHa = (agg, y, i) => agg.A[y][i];
  const meanC = (agg, y, i) => (agg.NN[y][i] > 0 ? agg.SM[y][i] / agg.NN[y][i] : null);
  const stockT = (agg, y, i) => agg.SH[y][i];
  function totAreaHa(agg, y) {
    let s = 0;
    for (let i = 0; i < NU; i++) s += agg.A[y][i];
    return s;
  }
  function totPixels(agg, y) {
    let s = 0;
    for (let i = 0; i < NU; i++) s += agg.P[y][i];
    return s;
  }
  function totMeanC(agg, y) {
    let s = 0, n = 0;
    for (let i = 0; i < NU; i++) {
      s += agg.SM[y][i];
      n += agg.NN[y][i];
    }
    return n > 0 ? s / n : null;
  }
  function totStockT(agg, y) {
    let s = 0;
    for (let i = 0; i < NU; i++) s += agg.SH[y][i];
    return s;
  }

  function top10(agg) {
    const yi = ANOS.indexOf(S.ano);
    return USOS.map((u, i) => ({ i, v: agg.A[yi][i] }))
      .filter((x) => x.v > 0)
      .sort((a, b) => b.v - a.v)
      .slice(0, 10)
      .map((x) => x.i);
  }
  function allWithArea(agg) {
    const yi = ANOS.indexOf(S.ano);
    return USOS.map((u, i) => i).filter((i) => agg.A[yi][i] > 0);
  }
  function setVisible(arr) {
    S.visiveis = new Set(arr);
    $$("#usoChecks input[type=checkbox]").forEach((cb) => {
      cb.checked = S.visiveis.has(+cb.dataset.i);
    });
  }

  /* ------------------------------ KPIs e cobertura ------------------------------ */
  function updateCoverage() {
    const cov = D.meta.cobertura || { n: 0, total: MUNS.length, atualizado: "" };
    const pct = cov.total ? (100 * cov.n) / cov.total : 0;
    const badge = $("#covBadge");
    badge.innerHTML = "<b>" + fmt0(cov.n) + "</b>/" + fmt0(cov.total) + " municípios";
    if (cov.n < cov.total) badge.classList.add("warn");
    $("#covBadge2").textContent = fmt0(cov.n) + "/" + fmt0(cov.total) + " municípios agregados";
    $("#covText").innerHTML = "<b>" + fmt0(cov.n) + "</b> de " + fmt0(cov.total) + " municípios agregados";
    $("#covBar").style.width = pct.toFixed(1) + "%";
    let quando = cov.atualizado || "";
    const dt = new Date(quando);
    if (!isNaN(dt.getTime())) quando = dt.toLocaleString("pt-BR");
    $("#covNote").textContent =
      "Última agregação: " + quando + ". Os downloads continuam; rode build_dashboard.py novamente e recarregue para atualizar.";
    if (cov.n < cov.total) {
      $("#covNote").classList.add("warn");
    }
  }

  function updateKPIs(agg) {
    const yi = ANOS.indexOf(S.ano);
    const sem = agg.presentes === 0;
    $("#kArea").textContent = sem ? "—" : fmt0(totAreaHa(agg, yi));
    $("#kCarb").textContent = sem ? "—" : fmt1(totMeanC(agg, yi));
    const st = totStockT(agg, yi);
    const si = stockInfo(st);
    $("#kStock").textContent = sem ? "—" : si.num;
    $("#kStockUnit").textContent = (sem ? "Mt" : si.unit) + " (aprox.)";
    $("#kPix").textContent = sem ? "—" : fmt1(totPixels(agg, yi) / 1e6);
    const selN = selecionados().length;
    $("#kMun").textContent = fmt0(agg.presentes) + " / " + fmt0(selN);
    const cov = D.meta.cobertura || { n: 0, total: MUNS.length };
    $("#kCov").textContent = fmt0(cov.n) + " / " + fmt0(cov.total);
    updateCoverage();
  }

  /* ------------------------------ classes visíveis ------------------------------ */
  function buildUsoChecks() {
    const box = $("#usoChecks");
    box.innerHTML = "";
    USOS.forEach((u, i) => {
      const row = document.createElement("label");
      row.className = "use-row";
      row.innerHTML =
        '<input type="checkbox" data-i="' + i + '">' +
        '<span class="swatch" style="background:' + u.cor + '"></span>' +
        '<span class="name" title="' + esc(u.nome) + '">' + esc(u.cod) + " — " + esc(u.nome) + "</span>" +
        '<span class="val" data-val="' + i + '"></span>';
      row.querySelector("input").addEventListener("change", (e) => {
        if (e.target.checked) S.visiveis.add(i);
        else S.visiveis.delete(i);
        renderVisualCharts();
      });
      box.appendChild(row);
    });
  }
  function updateUsoValues(agg) {
    const yi = ANOS.indexOf(S.ano);
    $$("#usoChecks .val").forEach((el) => {
      const i = +el.dataset.val;
      const a = agg.presentes ? areaHa(agg, yi, i) : 0;
      el.textContent = a > 0 ? areaShort(a) : "";
    });
  }

  /* ------------------------------ gráficos ------------------------------ */
  function renderComp(agg) {
    const vis = Array.from(S.visiveis).filter(
      (i) => USOS[i] && ANOS.some((_, y) => agg.A[y][i] > 0)
    );
    if (!agg.presentes || !vis.length) {
      noData("compChart", "Sem classes visíveis com área neste recorte. Use “Top 10” ou marque classes.");
      return;
    }
    const c = colors();
    const ch = prep("compChart");
    const series = vis.map((i) => ({
      name: USOS[i].nome,
      type: "line",
      stack: "total",
      symbol: "none",
      lineStyle: { width: 0 },
      areaStyle: { opacity: 0.84 },
      emphasis: { focus: "series" },
      itemStyle: { color: USOS[i].cor },
      data: ANOS.map((_, y) => +areaHa(agg, y, i).toFixed(2)),
    }));
    ch.setOption(
      Object.assign(baseColors(), {
        tooltip: Object.assign(baseColors().tooltip, {
          trigger: "axis",
          valueFormatter: (v) => fmt0(v) + " ha",
        }),
        legend: {
          type: "scroll",
          bottom: 0,
          textStyle: { color: c.text2, fontSize: 11 },
          pageTextStyle: { color: c.text2 },
        },
        grid: { left: 88, right: 24, top: 30, bottom: 58 },
        xAxis: Object.assign({ type: "category", data: ANOS, boundaryGap: false }, axis(c)),
        yAxis: Object.assign(
          { type: "value", name: "ha", nameTextStyle: { color: c.text2 }, nameGap: 12 },
          axis(c)
        ),
        series,
      }),
      true
    );
  }

  function renderHeat(agg) {
    const rows = USOS.map((u, i) => i).filter((i) => ANOS.some((_, y) => agg.NN[y][i] > 0));
    if (!agg.presentes || !rows.length) {
      noData("heatChart", "Sem estoque de COS válido neste recorte.");
      return;
    }
    const data = [];
    let max = 0;
    let min = Infinity;
    rows.forEach((i, ri) => {
      ANOS.forEach((_, y) => {
        const v = meanC(agg, y, i);
        if (v != null && isFinite(v)) {
          data.push([y, ri, +v.toFixed(1)]);
          if (v > max) max = v;
          if (v < min) min = v;
        }
      });
    });
    if (!isFinite(min)) min = 0;
    min = Math.max(0, Math.floor(min));
    max = Math.max(min + 1, Math.ceil(max));
    const hmin = $("#heatMin");
    const hmax = $("#heatMax");
    if (hmin) hmin.textContent = fmt1(min);
    if (hmax) hmax.textContent = fmt1(max);
    const c = colors();
    const ch = prep("heatChart");
    ch.setOption(
      Object.assign(baseColors(), {
        tooltip: Object.assign(baseColors().tooltip, {
          formatter: (p) => {
            const i = rows[p.value[1]];
            return (
              "<b>" + esc(USOS[i].nome) + "</b><br>" +
              ANOS[p.value[0]] + ": <b>" + fmt1(p.value[2]) + " t/ha</b>"
            );
          },
        }),
        grid: { left: 172, right: 26, top: 20, bottom: 46 },
        xAxis: Object.assign({ type: "category", data: ANOS, splitArea: { show: true } }, axis(c)),
        yAxis: Object.assign(
          {},
          axis(c),
          {
            type: "category",
            data: rows.map((i) => USOS[i].nome),
            splitArea: { show: true },
            axisLabel: { color: c.text2, fontSize: 10, width: 158, overflow: "truncate" },
          }
        ),
        visualMap: {
          show: false,
          min,
          max,
          inRange: { color: ["#ffffe5", "#fff7bc", "#fee391", "#fec44f", "#fe9929", "#ec7014", "#cc4c02", "#993404", "#662506"] },
        },
        series: [
          {
            type: "heatmap",
            data,
            emphasis: { itemStyle: { borderColor: c.text, borderWidth: 1 } },
          },
        ],
      }),
      true
    );
  }

  function renderLine(agg) {
    const vis = Array.from(S.visiveis).filter((i) => ANOS.some((_, y) => agg.NN[y][i] > 0));
    if (!agg.presentes || !vis.length) {
      noData("lineChart", "Sem classes visíveis com estoque de COS válido.");
      return;
    }
    const c = colors();
    const ch = prep("lineChart");
    const series = vis.map((i) => ({
      name: USOS[i].nome,
      type: "line",
      showSymbol: false,
      connectNulls: false,
      lineStyle: { width: 1.8 },
      itemStyle: { color: USOS[i].cor },
      data: ANOS.map((_, y) => {
        const v = meanC(agg, y, i);
        return v == null ? null : +v.toFixed(2);
      }),
    }));
    ch.setOption(
      Object.assign(baseColors(), {
        tooltip: Object.assign(baseColors().tooltip, {
          trigger: "axis",
          valueFormatter: (v) => (v == null ? "—" : fmt1(v) + " t/ha"),
        }),
        legend: {
          type: "scroll",
          bottom: 0,
          textStyle: { color: c.text2, fontSize: 11 },
          pageTextStyle: { color: c.text2 },
        },
        grid: { left: 58, right: 24, top: 32, bottom: 58 },
        xAxis: Object.assign({ type: "category", data: ANOS, boundaryGap: false }, axis(c)),
        yAxis: Object.assign(
          { type: "value", name: "t/ha", nameGap: 12, nameTextStyle: { color: c.text2 } },
          axis(c)
        ),
        series,
      }),
      true
    );
  }

  function renderScatter(agg) {
    const todos = !!S.scatterTodos;
    const yi = ANOS.indexOf(S.ano);
    const title = $("#scatterTitle");
    if (title) {
      title.textContent = todos
        ? "Área × estoque de COS — média de todos os anos"
        : "Área × estoque de COS no ano";
    }
    const sub = $("#scatterSub");
    if (sub) {
      sub.innerHTML = todos
        ? "Média de 1985 a 2025 · <b>●</b> mapa: COS médio dos pixels válidos · " +
          "<b>○</b> treinamento (todos os anos) · X = área média anual."
        : "Ano: <b>" + S.ano + "</b> · <b>●</b> média do mapa no ano · " +
          "<b>○</b> média do treinamento (todos os anos; não usa o ano do gráfico).";
    }
    const aMean = (i) => {
      let s = 0;
      for (let y = 0; y < NY; y++) s += areaHa(agg, y, i);
      return s / NY;
    };
    const allYears = (i) => {
      let sm = 0, nn = 0, sh = 0;
      for (let y = 0; y < NY; y++) {
        sm += agg.SM[y][i];
        nn += agg.NN[y][i];
        sh += agg.SH[y][i];
      }
      return { a: aMean(i), c: nn > 0 ? sm / nn : null, stock: sh / NY };
    };
    const pts = USOS.map((u, i) => {
      if (todos) {
        const x = allYears(i);
        return { i, a: x.a, c: x.c, stock: x.stock };
      }
      return { i, a: areaHa(agg, yi, i), c: meanC(agg, yi, i), stock: stockT(agg, yi, i) };
    }).filter((p) => p.a > 0 && p.c != null && isFinite(p.c));

    // Média dos pontos de treinamento por classe, todos os anos juntos.
    const trein = D.treinamento || {};
    const tPts = USOS.map((u, i) => {
      const t = trein[String(u.cod)];
      const a = todos ? aMean(i) : areaHa(agg, yi, i);
      return t && t.media_t_ha != null && a > 0
        ? { i, a, c: t.media_t_ha, n: t.n, zeros: t.zeros || 0 }
        : null;
    }).filter(Boolean);

    if (!agg.presentes || (!pts.length && !tPts.length)) {
      noData("scatterChart", todos
        ? "Sem área/estoque de COS válidos na média de todos os anos."
        : "Sem área/estoque de COS válidos no ano selecionado.");
      return;
    }
    const top = new Set(
      pts.slice().sort((a, b) => b.a - a.a).slice(0, 12).map((p) => p.i)
    );
    const data = pts.map((p) => ({
      name: USOS[p.i].nome,
      value: [+p.a.toFixed(2), +p.c.toFixed(1)],
      stock: p.stock,
      itemStyle: { color: USOS[p.i].cor },
      label: { show: top.has(p.i) },
    }));
    const tData = tPts.map((p) => ({
      name: USOS[p.i].nome,
      value: [+p.a.toFixed(2), +p.c.toFixed(1)],
      n: p.n,
      zeros: p.zeros,
      itemStyle: { color: "rgba(0,0,0,0)", borderColor: USOS[p.i].cor, borderWidth: 2 },
    }));
    const c = colors();
    const ch = prep("scatterChart");
    ch.setOption(
      Object.assign(baseColors(), {
        tooltip: Object.assign(baseColors().tooltip, {
          formatter: (p) => {
            if (p.seriesIndex === 1) {
              return (
                "<b>" + esc(p.name) + "</b><br>" +
                "Área" + (todos ? " média anual" : "") + ": <b>" + fmt0(p.value[0]) + " ha</b><br>" +
                "COS médio (treinamento): <b>" + fmt1(p.value[1]) + " t/ha</b><br>" +
                "n = <b>" + fmt0(p.data.n) + "</b> pontos" +
                (p.data.zeros ? " (" + fmt0(p.data.zeros) + " com COS 0 ignorados)" : "") +
                "<br><i>todos os anos" +
                (todos ? " (X = área média anual)" : "; não considera o ano do gráfico (X = área da classe no ano)") +
                "</i>"
              );
            }
            return (
              "<b>" + esc(p.name) + "</b><br>" +
              "Área" + (todos ? " média anual" : "") + ": <b>" + fmt0(p.value[0]) + " ha</b><br>" +
              "COS médio (mapa, " + (todos ? "média 1985–2025" : S.ano) + "): <b>" +
              fmt1(p.value[1]) + " t/ha</b><br>" +
              (todos ? "Estoque médio anual" : "Estoque de COS") + ": <b>" +
              stockText(p.data.stock) + "</b>"
            );
          },
        }),
        grid: { left: 66, right: 30, top: 46, bottom: 54 },
        xAxis: Object.assign(
          { type: "log", name: "ha (log)", nameTextStyle: { color: c.text2 } },
          axis(c)
        ),
        yAxis: Object.assign(
          { type: "value", name: "t/ha", nameGap: 12, nameTextStyle: { color: c.text2 } },
          axis(c)
        ),
        series: [
          {
            name: "Mapa (" + (todos ? "média 1985–2025" : S.ano) + ")",
            type: "scatter",
            data,
            symbol: "circle",
            symbolSize: 11,
            label: { position: "right", color: c.text2, fontSize: 9, formatter: (p) => p.name },
            labelLayout: { hideOverlap: true },
            emphasis: { scale: 1.6, label: { show: true } },
            z: 2,
          },
          {
            name: "Treinamento (todos os anos)",
            type: "scatter",
            data: tData,
            symbol: "circle",
            symbolSize: 11,
            z: 3,
            emphasis: { scale: 1.6 },
          },
        ],
      }),
      true
    );
  }

  function renderSankey(agg) {
    const arr = agg.T[S.intervalo];
    if (!agg.presentes || !arr) {
      noData("sankeyChart", "Sem transições para este recorte.");
      return;
    }
    const flows = [];
    for (let f = 0; f < NU; f++) {
      for (let t = 0; t < NU; t++) {
        if (f === t) continue;
        const n = arr[f * NU + t];
        if (n > 0) flows.push({ f, t, n });
      }
    }
    flows.sort((a, b) => b.n - a.n);
    const top = flows.slice(0, 20);
    if (!top.length) {
      noData("sankeyChart", "Nenhuma conversão entre classes neste intervalo.");
      return;
    }
    const c = colors();
    const ch = prep("sankeyChart");
    const [a, b] = S.intervalo.split("-");
    const labels = top.map((x) => USOS[x.f].nome + " → " + USOS[x.t].nome);
    const vals = top.map((x) => +x.n.toFixed(1));
    $("#sankeySub").textContent =
      "20 maiores fluxos de pixels entre classes no intervalo " + a + " → " + b +
      " (origem → destino; área em ha).";
    ch.setOption(
      Object.assign(baseColors(), {
        tooltip: Object.assign(baseColors().tooltip, {
          trigger: "axis",
          axisPointer: { type: "shadow" },
          formatter: (ps) => {
            const x = top[ps[0].dataIndex];
            return (
              "<b>" + esc(USOS[x.f].nome) + " → " + esc(USOS[x.t].nome) + "</b><br>" +
              "Área convertida: <b>" + fmt0(vals[ps[0].dataIndex]) + " ha</b>"
            );
          },
        }),
        grid: { left: 290, right: 130, top: 16, bottom: 36 },
        xAxis: Object.assign({}, axis(c), {
          type: "value",
          name: "ha",
          nameTextStyle: { color: c.text2 },
          splitNumber: 4,
          axisLabel: {
            color: c.text2,
            formatter: (v) =>
              v >= 1e6 ? (v / 1e6).toFixed(1) + " mi" :
              v >= 1e3 ? (v / 1e3).toFixed(0) + " mil" : v,
          },
        }),
        yAxis: Object.assign(
          {},
          axis(c),
          {
            type: "category",
            inverse: true,
            data: labels,
            axisLabel: { color: c.text2, fontSize: 10, width: 275, overflow: "truncate" },
          }
        ),
        series: [
          {
            type: "bar",
            data: vals.map((v, i) => ({
              value: v,
              itemStyle: { color: USOS[top[i].t].cor },
            })),
            barMaxWidth: 18,
            label: {
              show: true,
              position: "right",
              color: c.text2,
              fontSize: 10,
              formatter: (p) => fmt0(p.value) + " ha",
            },
          },
        ],
      }),
      true
    );
  }

  function renderNet(agg) {
    const arr = agg.T[S.intervalo];
    if (!agg.presentes || !arr) {
      noData("netChart", "Sem transições para este intervalo.");
      return;
    }
    const rows = USOS.map((u, i) => {
      let g = 0, l = 0;
      for (let f = 0; f < NU; f++) {
        if (f !== i) g += arr[f * NU + i];
        if (f !== i) l += arr[i * NU + f];
      }
      return { i, g, l, net: g - l };
    }).filter((x) => x.g + x.l > 0);
    rows.sort((a, b) => b.net - a.net);
    if (!rows.length) {
      noData("netChart", "Nenhuma conversão entre classes neste intervalo.");
      return;
    }
    const c = colors();
    const ch = prep("netChart");
    ch.setOption(
      Object.assign(baseColors(), {
        tooltip: Object.assign(baseColors().tooltip, {
          trigger: "axis",
          formatter: (ps) => {
            const i = rows[ps[0].dataIndex].i;
            const r = rows[ps[0].dataIndex];
            return (
              "<b>" + esc(USOS[i].nome) + "</b><br>" +
              "Ganho bruto: <b>" + fmt0(r.g) + " ha</b><br>" +
              "Perda bruta: <b>" + fmt0(r.l) + " ha</b><br>" +
              "Líquido: <b>" + (r.net >= 0 ? "+" : "") + fmt0(r.net) + " ha</b>"
            );
          },
        }),
        legend: { bottom: 0, textStyle: { color: c.text2 }, pageTextStyle: { color: c.text2 } },
        grid: { left: 84, right: 24, top: 28, bottom: 96 },
        xAxis: Object.assign(
          {},
          axis(c),
          {
            type: "category",
            data: rows.map((r) => USOS[r.i].nome),
            axisLabel: { color: c.text2, fontSize: 9, rotate: 38, interval: 0, width: 110, overflow: "truncate" },
          }
        ),
        yAxis: Object.assign({}, axis(c), {
          type: "value",
          name: "ha",
          nameTextStyle: { color: c.text2 },
          axisLabel: {
            color: c.text2,
            formatter: (v) =>
              Math.abs(v) >= 1e6 ? (v / 1e6).toFixed(1) + " mi" :
              Math.abs(v) >= 1e3 ? (v / 1e3).toFixed(0) + " mil" : v,
          },
        }),
        series: [
          {
            name: "Ganho bruto",
            type: "bar",
            stack: "fluxo",
            itemStyle: { color: "#238b45" },
            data: rows.map((r) => +r.g.toFixed(2)),
          },
          {
            name: "Perda bruta",
            type: "bar",
            stack: "fluxo",
            itemStyle: { color: "#d03535" },
            data: rows.map((r) => -+r.l.toFixed(2)),
          },
        ],
      }),
      true
    );
  }

  function renderTable(agg) {
    const yi = ANOS.indexOf(S.ano);
    const arr = agg.T[S.intervalo];
    const total = totAreaHa(agg, yi) || 1;
    const rows = USOS.map((u, i) => {
      let g = 0, l = 0;
      if (arr) {
        for (let f = 0; f < NU; f++) {
          if (f !== i) g += arr[f * NU + i];
          if (f !== i) l += arr[i * NU + f];
        }
      }
      return {
        i,
        area: areaHa(agg, yi, i),
        c: meanC(agg, yi, i),
        stock: stockT(agg, yi, i),
        g,
        l,
        net: g - l,
      };
    }).filter((r) => r.area > 0 || r.g + r.l > 0);
    rows.sort((a, b) => b.area - a.area);

    const table = $("#useTable");
    if (!rows.length) {
      table.innerHTML = '<tbody><tr><td class="empty">Sem dados para este recorte.</td></tr></tbody>';
      $("#tableNote").textContent = "";
      return;
    }
    const head =
      "<thead><tr>" +
      '<th>Classe</th><th class="num">Área (ha)</th><th class="num">% área</th>' +
      '<th class="num">COS médio (t/ha)</th><th class="num">Estoque de COS (Mt/Gt)</th>' +
      '<th class="num">Ganho (ha)</th><th class="num">Perda (ha)</th><th class="num">Líquido (ha)</th>' +
      "</tr></thead>";
    const body = rows
      .map((r) => {
        const u = USOS[r.i];
        const off = S.visiveis.has(r.i) ? "" : " off";
        return (
          '<tr data-i="' + r.i + '" class="' + off.trim() + '">' +
          '<td class="name"><span class="dot" style="background:' + u.cor + '"></span>' + esc(u.nome) + "</td>" +
          '<td class="num">' + fmt0(r.area) + "</td>" +
          '<td class="num">' + fmt1((100 * r.area) / total) + "%</td>" +
          '<td class="num">' + (r.c == null ? "—" : fmt1(r.c)) + "</td>" +
          '<td class="num">' + (r.stock == null ? "—" : stockText(r.stock)) + "</td>" +
          '<td class="num">' + fmt0(r.g) + "</td>" +
          '<td class="num">' + fmt0(r.l) + "</td>" +
          '<td class="num">' + (r.net >= 0 ? "+" : "") + fmt0(r.net) + "</td>" +
          "</tr>"
        );
      })
      .join("");
    table.innerHTML = head + "<tbody>" + body + "</tbody>";
    const [a, b] = S.intervalo.split("-");
    $("#tableNote").textContent =
      "Área e estoque no ano " + S.ano + "; ganho/perda no intervalo " + a + "–" + b +
      ". Clique numa linha para marcar/desmarcar a classe. Área calibrada pela área oficial do IBGE de cada município; estoque de COS aproximado.";
  }

  function renderVisualCharts() {
    if (!lastAgg) return;
    renderComp(lastAgg);
    renderLine(lastAgg);
    renderScatter(lastAgg);
    renderTable(lastAgg);
  }

  /* ------------------------------ mapa ------------------------------ */
  let map = null;
  let geoLayer = null;
  let baseLayer = null;
  let selSet = new Set();
  let mapScale = { lo: 0, hi: 1 };
  let mapScaleKey = "";
  const BASES = {
    claro: {
      url: "https://server.arcgisonline.com/ArcGIS/rest/services/Canvas/World_Light_Gray_Base/MapServer/tile/{z}/{y}/{x}",
      attribution: "© Esri, HERE, Garmin, © OpenStreetMap contributors",
      maxZoom: 16,
    },
    escuro: {
      url: "https://server.arcgisonline.com/ArcGIS/rest/services/Canvas/World_Dark_Gray_Base/MapServer/tile/{z}/{y}/{x}",
      attribution: "© Esri, HERE, Garmin",
      maxZoom: 16,
    },
    osm: {
      url: "https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png",
      attribution: "© OpenStreetMap",
      subdomains: "abc", maxZoom: 19,
    },
    satelite: {
      url: "https://server.arcgisonline.com/ArcGIS/rest/services/World_Imagery/MapServer/tile/{z}/{y}/{x}",
      attribution: "© Esri, Maxar, Earthstar Geographics", maxZoom: 18,
    },
  };

  function metricLabel(m) {
    return m === "area" ? "Área" : m === "estoque" ? "Estoque de COS total" : "Estoque de COS médio";
  }
  function fmtMetric(v) {
    if (v == null || !isFinite(v)) return "—";
    if (S.mapMetric === "area") return fmt0(v) + " ha";
    if (S.mapMetric === "estoque") return stockText(v);
    return fmt1(v) + " t/ha";
  }
  function metricRaw(v) {
    const d = D.municipios[v];
    if (!d) return null;
    const info = MUN_BY_V.get(v);
    const f = info && info.f ? info.f : PIX_HA;
    const yi = ANOS.indexOf(S.ano);
    const a = d.a[yi], s = d.s[yi], n = d.n[yi];
    if (S.mapMetric === "area") {
      let t = 0;
      for (let u = 0; u < NU; u++) t += a[u];
      return t * f;
    }
    if (S.mapMetric === "estoque") {
      let t = 0;
      for (let u = 0; u < NU; u++) t += s[u];
      return t * f;
    }
    let sum = 0, cnt = 0;
    for (let u = 0; u < NU; u++) {
      sum += s[u];
      cnt += n[u];
    }
    return cnt > 0 ? sum / cnt : null;
  }
  function rampColor(t) {
    const stops = [
      [255, 255, 229],
      [255, 247, 188],
      [254, 227, 145],
      [254, 196, 79],
      [254, 153, 41],
      [236, 112, 20],
      [204, 76, 2],
      [153, 52, 4],
      [102, 37, 6],
    ];
    if (t == null || !isFinite(t)) return "#e9edf0";
    t = Math.max(0, Math.min(1, t));
    const p = t * (stops.length - 1);
    const i = Math.min(stops.length - 2, Math.floor(p));
    const f = p - i;
    const a = stops[i], b = stops[i + 1];
    return "rgb(" + Math.round(a[0] + (b[0] - a[0]) * f) + "," +
      Math.round(a[1] + (b[1] - a[1]) * f) + "," +
      Math.round(a[2] + (b[2] - a[2]) * f) + ")";
  }
  function ensureMapScale() {
    const key = S.mapMetric + ":" + S.ano;
    if (key === mapScaleKey) return;
    const vals = [];
    for (const m of MUNS) {
      const d = D.municipios[m.v];
      if (!d) continue;
      const val = metricRaw(m.v);
      if (val != null && isFinite(val)) vals.push(val);
    }
    vals.sort((a, b) => a - b);
    const lo = vals.length ? vals[Math.floor(vals.length * 0.05)] : 0;
    const hi = vals.length ? vals[Math.min(vals.length - 1, Math.floor(vals.length * 0.95))] : 1;
    mapScale = { lo, hi: hi > lo ? hi : lo + 1 };
    mapScaleKey = key;
    $("#mapMin").textContent = fmtMetric(lo);
    $("#mapMax").textContent = fmtMetric(hi);
  }
  function styleFeature(feature) {
    const v = feature.properties.v;
    const d = D.municipios[v];
    const inSel = selSet.has(v);
    const destaque = S.nivel !== "estado" && inSel;
    if (!d) return { color: "#b9c0c6", weight: 0.4, fillColor: "#eef1f3", fillOpacity: 0.35 };
    const raw = metricRaw(v);
    const fill = raw == null ? "#e9edf0" : rampColor((raw - mapScale.lo) / (mapScale.hi - mapScale.lo));
    return {
      color: destaque ? "#111111" : "#ffffff",
      weight: destaque ? 1.5 : 0.45,
      fillColor: fill,
      fillOpacity: 0.86,
    };
  }
  function tooltipHTML(feature) {
    const v = feature.properties.v;
    const m = MUN_BY_V.get(v);
    const d = D.municipios[v];
    const nome = m ? m.nome : feature.properties.nome;
    let html = "<b>" + esc(nome) + "</b>";
    if (!d) return html + "<br><span>sem dados agregados</span>";
    const raw = metricRaw(v);
    html += "<br>" + metricLabel(S.mapMetric) + ": <b>" + fmtMetric(raw) + "</b>";
    return html;
  }
  function setBaseLayer(key) {
    if (!map) return;
    if (baseLayer) {
      map.removeLayer(baseLayer);
      baseLayer = null;
    }
    const cfg = BASES[key];
    const el = map.getContainer();
    if (!cfg) {
      el.style.background = "var(--surface-2)";
      return;
    }
    el.style.background = "";
    baseLayer = L.tileLayer(cfg.url, {
      attribution: cfg.attribution,
      maxZoom: cfg.maxZoom || 19,
      subdomains: cfg.subdomains || "abc",
    }).addTo(map);
    if (geoLayer) geoLayer.bringToFront();
  }

  function initMap() {
    if (!window.L || !window.DASH_GEO) {
      $("#map").innerHTML = '<div class="empty-chart">Mapa indisponível (Leaflet/geo.js não carregou).</div>';
      return;
    }
    map = L.map("map", { zoomControl: true, attributionControl: true, zoomSnap: 0.25 }).setView([-24.6, -51.2], 7);
    setBaseLayer(S.mapBase);
    geoLayer = L.geoJSON(window.DASH_GEO, {
      style: styleFeature,
      onEachFeature: (feature, layer) => {
        layer.bindTooltip(() => tooltipHTML(feature), { sticky: true });
        layer.on("click", () => {
          S.nivel = "municipio";
          S.id = feature.properties.v;
          $("#nivelSel").value = "municipio";
          buildRegiaoOptions();
          renderAll();
        });
      },
    }).addTo(map);
    map.fitBounds(geoLayer.getBounds(), { padding: [8, 8] });
    setTimeout(() => {
      map.invalidateSize();
      map.fitBounds(geoLayer.getBounds(), { padding: [8, 8] });
    }, 350);
  }
  function renderMap() {
    if (!map) initMap();
    if (!map || !geoLayer) return;
    selSet = new Set(selecionados());
    ensureMapScale();
    geoLayer.eachLayer((l) => l.setStyle(styleFeature(l.feature)));
  }

  /* ------------------------------ seletores ------------------------------ */
  function buildRegiaoOptions() {
    const sel = $("#regiaoSel");
    const field = $("#regiaoField");
    sel.innerHTML = "";
    if (S.nivel === "estado") {
      field.classList.add("hidden");
      S.id = null;
      return;
    }
    field.classList.remove("hidden");
    const opts =
      S.nivel === "intermediaria"
        ? INT.map((x) => ({ v: x.v, label: x.nome }))
        : S.nivel === "imediata"
        ? IME.map((x) => ({ v: x.v, label: x.nome }))
        : MUNS.map((x) => ({ v: x.v, label: x.nome }));
    if (!opts.some((o) => o.v === S.id)) S.id = firstAvailable(S.nivel);
    opts.forEach((o) => {
      const el = document.createElement("option");
      el.value = o.v;
      el.textContent = o.label;
      sel.appendChild(el);
    });
    sel.value = S.id;
  }

  function renderAll() {
    const vs = selecionados();
    const key = S.nivel + ":" + S.id;
    const agg = agregar(vs, key);
    lastAgg = agg;
    updateKPIs(agg);
    updateUsoValues(agg);
    const passos = [
      ["composição", () => renderComp(agg)],
      ["heatmap", () => renderHeat(agg)],
      ["carbono", () => renderLine(agg)],
      ["dispersão", () => renderScatter(agg)],
      ["conversões", () => renderSankey(agg)],
      ["ganho/perda", () => renderNet(agg)],
      ["tabela", () => renderTable(agg)],
      ["mapa", () => renderMap()],
    ];
    for (const [nome, fn] of passos) {
      try {
        fn();
      } catch (e) {
        console.error("Falha no bloco " + nome, e);
      }
    }
  }

  /* ------------------------------ init ------------------------------ */
  function init() {
    $("#themeBtn").textContent = root.dataset.theme === "dark" ? "☀" : "☾";
    $("#themeBtn").addEventListener("click", () => {
      setTheme(root.dataset.theme === "dark" ? "light" : "dark");
    });
    const expand = $("#expandBtn");
    if (expand) {
      expand.addEventListener("click", () => {
        const q = new URLSearchParams({
          painel: "1",
          nivel: S.nivel,
          ano: S.ano,
          intervalo: S.intervalo,
        });
        if (S.id != null) q.set("id", S.id);
        if (S.visiveis.size) q.set("visiveis", Array.from(S.visiveis).join(","));
        if (S.scatterTodos) q.set("scatter", "todos");
        const base = location.href.split("#")[0].split("?")[0];
        window.open(base + "?" + q.toString(), "_blank", "noopener");
      });
    }

    $("#nivelSel").innerHTML =
      '<option value="estado">Estado total</option>' +
      '<option value="intermediaria">Região intermediária</option>' +
      '<option value="imediata">Região imediata</option>' +
      '<option value="municipio">Município</option>';
    $("#anoSel").innerHTML = ANOS.map((a) => '<option value="' + a + '">' + a + "</option>").join("");
    $("#intervaloSel").innerHTML = INTERVALOS.map(
      (iv) => '<option value="' + iv.join("-") + '">' + iv[0] + " → " + iv[1] + "</option>"
    ).join("");
    $("#nivelSel").value = S.nivel;
    $("#anoSel").value = S.ano;
    const scAno = $("#scatterAno");
    if (scAno) {
      scAno.innerHTML =
        '<option value="todos">Todos os anos</option>' +
        ANOS.map((a) => '<option value="' + a + '">' + a + "</option>").join("");
      scAno.value = S.scatterTodos ? "todos" : S.ano;
      scAno.addEventListener("change", (e) => {
        const val = e.target.value;
        if (val === "todos") {
          S.scatterTodos = true;
        } else {
          S.scatterTodos = false;
          S.ano = +val;
          $("#anoSel").value = S.ano;
        }
        renderAll();
      });
    }
    $("#intervaloSel").value = S.intervalo;
    $("#mapMetric").value = S.mapMetric;
    $("#mapBase").value = S.mapBase;

    // Estado vindo da URL (abrir em nova guia / modo painel).
    const params = new URLSearchParams(location.search);
    if (params.get("painel") === "1") root.dataset.painel = "1";
    const niveisOK = Array.from($("#nivelSel").options).map((o) => o.value);
    const pn = params.get("nivel");
    if (pn && niveisOK.includes(pn)) {
      S.nivel = pn;
      const pid = Number(params.get("id"));
      S.id = pn === "estado" ? null : (Number.isFinite(pid) && pid > 0 ? pid : null);
      $("#nivelSel").value = S.nivel;
    }
    const pa = Number(params.get("ano"));
    if (ANOS.includes(pa)) {
      S.ano = pa;
      $("#anoSel").value = pa;
      if (scAno) scAno.value = pa;
    }
    const pi = params.get("intervalo");
    if (INTERVAL_KEYS.includes(pi)) {
      S.intervalo = pi;
      $("#intervaloSel").value = pi;
    }
    if (params.get("scatter") === "todos") {
      S.scatterTodos = true;
      if (scAno) scAno.value = "todos";
    }
    let urlVis = null;
    const pv = params.get("visiveis");
    if (pv) {
      urlVis = pv.split(",").map(Number).filter((i) => Number.isInteger(i) && i >= 0 && i < NU);
    }

    buildUsoChecks();
    buildRegiaoOptions();

    $("#nivelSel").addEventListener("change", (e) => {
      S.nivel = e.target.value;
      if (S.nivel === "estado") S.id = null;
      else S.id = firstAvailable(S.nivel);
      buildRegiaoOptions();
      renderAll();
    });
    $("#regiaoSel").addEventListener("change", (e) => {
      S.id = +e.target.value;
      renderAll();
    });
    $("#anoSel").addEventListener("change", (e) => {
      S.ano = +e.target.value;
      S.scatterTodos = false;
      const sc = $("#scatterAno");
      if (sc) sc.value = S.ano;
      renderAll();
    });
    $("#intervaloSel").addEventListener("change", (e) => {
      S.intervalo = e.target.value;
      renderAll();
    });
    $("#mapMetric").addEventListener("change", (e) => {
      S.mapMetric = e.target.value;
      mapScaleKey = "";
      renderMap();
    });
    $("#mapBase").addEventListener("change", (e) => {
      S.mapBase = e.target.value;
      setBaseLayer(S.mapBase);
    });

    $("#topBtn").addEventListener("click", () => {
      if (!lastAgg) return;
      setVisible(top10(lastAgg));
      renderVisualCharts();
    });
    $("#allBtn").addEventListener("click", () => {
      if (!lastAgg) return;
      setVisible(allWithArea(lastAgg));
      renderVisualCharts();
    });
    $("#noneBtn").addEventListener("click", () => {
      setVisible([]);
      renderVisualCharts();
    });

    $("#useTable").addEventListener("click", (e) => {
      const tr = e.target.closest("tr[data-i]");
      if (!tr) return;
      const i = +tr.dataset.i;
      if (S.visiveis.has(i)) S.visiveis.delete(i);
      else S.visiveis.add(i);
      setVisible(Array.from(S.visiveis));
      renderVisualCharts();
    });

    window.addEventListener("resize", () => {
      Object.values(charts).forEach((c) => c.resize());
      if (map) map.invalidateSize();
    });

    updateCoverage();
    const vs = selecionados();
    const agg = agregar(vs, S.nivel + ":" + S.id);
    setVisible(urlVis && urlVis.length ? urlVis : top10(agg));
    renderAll();
  }

  init();
})();
