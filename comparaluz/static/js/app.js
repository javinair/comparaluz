(() => {
  "use strict";

  const PALETTE = [
    "#2563eb",
    "#059669",
    "#d97706",
    "#7c3aed",
    "#e11d48",
    "#0891b2",
    "#4f46e5",
    "#65a30d",
  ];

  const state = {
    meta: null,
    mode: "day", // "day" | "range" | "month"
    chartTab: "detail", // "detail" | "cumulative" | "breakdown"
    withTaxes: true,
    selectedDate: null,
    selectedRange: null,
    selectedMonth: null,
    payload: null,
    dayPicker: null,
    rangePicker: null,
    chart: null,
    pendingDataFiles: [],
    pendingConfigFile: null,
  };

  const els = {
    modeButtons: document.querySelectorAll(".seg-btn[data-mode]"),
    chartTabs: document.querySelectorAll(".chart-tab[data-chart]"),
    tabDetailLabel: document.getElementById("tab-detail-label"),
    dayWrap: document.getElementById("picker-day-wrap"),
    rangeWrap: document.getElementById("picker-range-wrap"),
    monthWrap: document.getElementById("picker-month-wrap"),
    dayInput: document.getElementById("day-picker"),
    rangeInput: document.getElementById("range-picker"),
    monthSelect: document.getElementById("month-select"),
    btnPrevDay: document.getElementById("btn-prev-day"),
    btnNextDay: document.getElementById("btn-next-day"),
    dayBadges: document.getElementById("day-badges"),
    taxCheckbox: document.getElementById("tax-checkbox"),
    taxLabelText: document.getElementById("tax-label-text"),
    taxDetailText: document.getElementById("tax-detail-text"),
    btnTheme: document.getElementById("btn-theme"),
    btnFiles: document.getElementById("btn-files"),
    btnEmptyUpload: document.getElementById("btn-empty-upload"),
    alertBanner: document.getElementById("alert-banner"),
    emptyState: document.getElementById("empty-state"),
    emptyStateMsg: document.getElementById("empty-state-msg"),
    dashboard: document.getElementById("dashboard"),
    kpiPeriodTag: document.getElementById("kpi-period-tag"),
    kpiImportTotal: document.getElementById("kpi-import-total"),
    kpiImportPeriods: document.getElementById("kpi-import-periods"),
    kpiExportTotal: document.getElementById("kpi-export-total"),
    kpiExportValue: document.getElementById("kpi-export-value"),
    kpiActualBvBadge: document.getElementById("kpi-actual-bv-badge"),
    kpiActualName: document.getElementById("kpi-actual-name"),
    kpiActualTotal: document.getElementById("kpi-actual-total"),
    kpiActualBreakdown: document.getElementById("kpi-actual-breakdown"),
    kpiBestBadge: document.getElementById("kpi-best-badge"),
    kpiBestName: document.getElementById("kpi-best-name"),
    kpiBestTotal: document.getElementById("kpi-best-total"),
    kpiBestDiff: document.getElementById("kpi-best-diff"),
    chartTitle: document.getElementById("chart-title"),
    chartSubtitle: document.getElementById("chart-subtitle"),
    chartContainer: document.getElementById("main-chart"),
    companyCards: document.getElementById("company-cards"),
    tableBody: document.getElementById("detail-table-body"),
    configSummaryBody: document.getElementById("config-summary-body"),
    modal: document.getElementById("files-modal"),
    btnCloseModal: document.getElementById("btn-close-modal"),
    btnReloadLocal: document.getElementById("btn-reload-local"),
    dropData: document.getElementById("drop-data"),
    inputDataFiles: document.getElementById("input-data-files"),
    chkReplaceData: document.getElementById("chk-replace-data"),
    btnUploadData: document.getElementById("btn-upload-data"),
    loadedFilesInfo: document.getElementById("loaded-files-info"),
    dropConfig: document.getElementById("drop-config"),
    inputConfigFile: document.getElementById("input-config-file"),
    selectedConfigName: document.getElementById("selected-config-name"),
    btnUploadConfig: document.getElementById("btn-upload-config"),
    modalFeedback: document.getElementById("modal-feedback"),
  };

  function fmtEur(val) {
    return `${Number(val || 0).toLocaleString("es-ES", {
      minimumFractionDigits: 2,
      maximumFractionDigits: 2,
    })} €`;
  }

  function fmtKwh(val) {
    return `${Number(val || 0).toLocaleString("es-ES", {
      minimumFractionDigits: 2,
      maximumFractionDigits: 2,
    })} kWh`;
  }

  function fmtSignedEur(val) {
    const num = Number(val || 0);
    const prefix = num > 0.0001 ? "+" : "";
    return `${prefix}${fmtEur(num)}`;
  }

  function fmtMonthName(ym) {
    const [y, m] = ym.split("-").map(Number);
    const d = new Date(y, m - 1, 1);
    const label = d.toLocaleDateString("es-ES", { month: "long", year: "numeric" });
    return label.charAt(0).toUpperCase() + label.slice(1);
  }

  function fmtDateShort(iso) {
    const [y, m, d] = iso.split("-").map(Number);
    return new Date(y, m - 1, d).toLocaleDateString("es-ES", {
      weekday: "short",
      day: "2-digit",
      month: "2-digit",
      year: "numeric",
    });
  }

  function taxKey() {
    return state.withTaxes ? "con_impuestos" : "sin_impuestos";
  }

  function cssVar(name) {
    return getComputedStyle(document.documentElement).getPropertyValue(name).trim();
  }

  async function fetchJson(url, options = {}) {
    const res = await fetch(url, options);
    const data = await res.json();
    if (!res.ok) {
      throw new Error(data.error || `Error HTTP ${res.status}`);
    }
    return data;
  }

  function showAlert(msg, isError = false) {
    if (!msg) {
      els.alertBanner.classList.add("hidden");
      return;
    }
    els.alertBanner.textContent = msg;
    els.alertBanner.classList.toggle("alert-error", isError);
    els.alertBanner.classList.remove("hidden");
  }

  function populatePickers(meta) {
    const dates = meta.available_dates || [];
    const months = meta.available_months || [];

    if (state.dayPicker) state.dayPicker.destroy();
    if (state.rangePicker) state.rangePicker.destroy();

    const defaultDay = meta.default_date || dates[dates.length - 1] || null;
    if (!state.selectedDate || !dates.includes(state.selectedDate)) {
      state.selectedDate = defaultDay;
    }

    if (dates.length > 0) {
      state.dayPicker = flatpickr(els.dayInput, {
        locale: "es",
        dateFormat: "Y-m-d",
        altInput: true,
        altFormat: "d/m/Y",
        defaultDate: state.selectedDate,
        enable: dates,
        onChange: (_selected, dateStr) => {
          if (dateStr) {
            state.selectedDate = dateStr;
            loadDataForCurrentMode();
          }
        },
      });

      const defaultStart = dates[0];
      const defaultEnd = dates[dates.length - 1];
      if (!state.selectedRange) {
        state.selectedRange = [defaultStart, defaultEnd];
      }

      state.rangePicker = flatpickr(els.rangeInput, {
        locale: "es",
        mode: "range",
        dateFormat: "Y-m-d",
        altInput: true,
        altFormat: "d/m/Y",
        defaultDate: state.selectedRange,
        enable: dates,
        onChange: (selected) => {
          if (selected.length === 2) {
            const fmt = (d) =>
              `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, "0")}-${String(d.getDate()).padStart(2, "0")}`;
            state.selectedRange = [fmt(selected[0]), fmt(selected[1])];
            loadDataForCurrentMode();
          }
        },
      });
    }

    els.monthSelect.innerHTML = "";
    months.forEach((m) => {
      const opt = document.createElement("option");
      opt.value = m;
      opt.textContent = fmtMonthName(m);
      els.monthSelect.appendChild(opt);
    });
    if (!state.selectedMonth || !months.includes(state.selectedMonth)) {
      state.selectedMonth = months[months.length - 1] || null;
    }
    if (state.selectedMonth) {
      els.monthSelect.value = state.selectedMonth;
    }
  }

  function renderConfigSummary(meta) {
    const cfg = meta.config;
    if (!cfg) {
      els.configSummaryBody.innerHTML = `<p class="meta-note">No hay configuración válida cargada.</p>`;
      return;
    }
    const rows = cfg.companias
      .map((c) => {
        const unitLabel = c.unidad_potencia === "ano" ? "€/kW·año" : "€/kW·día";
        const bvLabel = c.compensacion_sin_tope ? "Batería Virtual (sin tope)" : "Estándar (RD 244/2019)";
        const excLabel =
          c.tipo_excedentes === "omie"
            ? `OMIE 15m (fee ${c.fee_excedentes} €/kWh)`
            : `${c.precio_excedentes} €/kWh`;
        return `<tr>
          <td>${c.actual ? "★ " : ""}${c.nombre}</td>
          <td class="num">${c.potencia_p1} ${unitLabel}</td>
          <td class="num">${c.potencia_p2} ${unitLabel}</td>
          <td class="num">${c.energia_p1} €/kWh</td>
          <td class="num">${c.energia_p2} €/kWh</td>
          <td class="num">${c.energia_p3} €/kWh</td>
          <td class="num">${excLabel}</td>
          <td>${bvLabel}</td>
        </tr>`;
      })
      .join("");

    els.configSummaryBody.innerHTML = `
      <p class="meta-note" style="margin-bottom:10px;">
        Potencia contratada: <strong>${cfg.contrato.potencia_p1_kw} kW (P1)</strong> / <strong>${cfg.contrato.potencia_p2_kw} kW (P2)</strong> ·
        Impuestos: <strong>IEE ${cfg.impuestos.iee_porcentaje}%</strong> + <strong>IVA ${cfg.impuestos.iva_porcentaje}%</strong>
      </p>
      <div class="table-wrap">
        <table class="data-table">
          <thead>
            <tr>
              <th>Compañía</th>
              <th class="num">Potencia P1</th>
              <th class="num">Potencia P2</th>
              <th class="num">Energía P1</th>
              <th class="num">Energía P2</th>
              <th class="num">Energía P3</th>
              <th class="num">Excedentes</th>
              <th>Compensación</th>
            </tr>
          </thead>
          <tbody>${rows}</tbody>
        </table>
      </div>
    `;
  }

  function updateModalFilesInfo(meta) {
    const files = meta.source_files || [];
    els.loadedFilesInfo.textContent = files.length
      ? `Cargados (${meta.total_rows} registros): ${files.join(", ")}`
      : "No hay archivos de datos cargados en data/.";

    if (meta.config) {
      els.taxDetailText.textContent = `IEE ${meta.config.impuestos.iee_porcentaje.toFixed(2).replace(".", ",")}% + IVA ${meta.config.impuestos.iva_porcentaje}%`;
    }
  }

  function updateDayNavigationButtons() {
    const dates = state.meta?.available_dates || [];
    const idx = dates.indexOf(state.selectedDate);
    els.btnPrevDay.disabled = idx <= 0;
    els.btnNextDay.disabled = idx === -1 || idx >= dates.length - 1;
  }

  function renderBadgesAndWarnings(data) {
    els.dayBadges.innerHTML = "";
    const warns = [];

    if (data.modo === "day") {
      if (data.es_festivo) {
        els.dayBadges.innerHTML += `<span class="pill pill-green">Festivo nacional · 24h P3</span>`;
      } else if (data.es_finde) {
        els.dayBadges.innerHTML += `<span class="pill pill-green">Fin de semana · 24h P3</span>`;
      } else {
        els.dayBadges.innerHTML += `<span class="pill pill-primary">Laborable · P1/P2/P3</span>`;
      }
      if (data.es_parcial) {
        els.dayBadges.innerHTML += `<span class="pill pill-warn">Día parcial (${data.muestras} muestras)</span>`;
        warns.push(`Aviso: el día ${data.fecha} contiene ${data.muestras} registros (día incompleto).`);
      }
    } else {
      if (data.dias_sin_datos && data.dias_sin_datos.length > 0) {
        warns.push(
          `Periodo parcial: hay datos de ${data.resumen.dias_con_datos} de ${data.dias_calendario} días calendario (la potencia se prorratea sobre los ${data.resumen.dias_con_datos} días con datos).`
        );
      }
      if (data.resumen.dias_parciales && data.resumen.dias_parciales.length > 0) {
        warns.push(`Incluye días con registros parciales: ${data.resumen.dias_parciales.join(", ")}.`);
      }
    }

    if (state.meta?.config_error) {
      showAlert(state.meta.config_error, true);
    } else if (warns.length > 0) {
      showAlert(warns.join(" "), false);
    } else {
      showAlert(null);
    }
  }

  function renderKPIs(data) {
    const key = taxKey();
    const resumen = data.resumen;
    const companies = data.companias;
    const actual = companies.find((c) => c.actual) || companies[0];
    const best = [...companies].sort(
      (a, b) => a[key].total - b[key].total || b[key].saldo_bv - a[key].saldo_bv
    )[0];

    els.kpiPeriodTag.textContent =
      data.modo === "day"
        ? fmtDateShort(data.fecha)
        : `${resumen.dias_con_datos} ${resumen.dias_con_datos === 1 ? "día" : "días"}`;

    els.kpiImportTotal.textContent = fmtKwh(resumen.kwh_importado);
    els.kpiImportPeriods.textContent = `P1: ${fmtKwh(resumen.kwh_p1)} · P2: ${fmtKwh(resumen.kwh_p2)} · P3: ${fmtKwh(resumen.kwh_p3)}`;

    els.kpiExportTotal.textContent = fmtKwh(resumen.kwh_exportado);
    const actualView = actual[key];
    els.kpiExportValue.textContent = `Bruto actual: ${fmtEur(actualView.excedentes_bruto)} · Comp.: -${fmtEur(actualView.excedentes_aplicados_total)}`;

    els.kpiActualName.textContent = actual.nombre;
    els.kpiActualTotal.textContent = fmtEur(actualView.total);
    els.kpiActualBvBadge.classList.toggle("hidden", !actual.compensacion_sin_tope);
    let actualSub = `Compra ${fmtEur(actualView.compra_energia)} · Pot. ${fmtEur(actualView.potencia_total)}`;
    if (state.withTaxes && actualView.impuestos_total > 0) {
      actualSub += ` · Imp. ${fmtEur(actualView.impuestos_total)}`;
    }
    actualSub += ` · Exc. -${fmtEur(actualView.excedentes_aplicados_total)}`;
    if (actualView.saldo_bv > 0) {
      actualSub += ` · Saldo BV +${fmtEur(actualView.saldo_bv)}`;
    }
    els.kpiActualBreakdown.textContent = actualSub;

    const bestView = best[key];
    els.kpiBestName.textContent = best.nombre;
    els.kpiBestTotal.textContent = fmtEur(bestView.total);

    const diffEur = bestView.diff_eur;
    if (best.nombre === actual.nombre) {
      els.kpiBestBadge.textContent = "Ya es la mejor";
      els.kpiBestBadge.className = "pill pill-primary";
      els.kpiBestDiff.textContent =
        bestView.saldo_bv > 0 ? `Saldo BV acumulado: +${fmtEur(bestView.saldo_bv)}` : "Tu compañía actual lidera este periodo";
    } else if (Math.abs(diffEur) < 0.005) {
      els.kpiBestBadge.textContent = "Empate";
      els.kpiBestBadge.className = "pill pill-success";
      const bvDiff = bestView.saldo_bv - actualView.saldo_bv;
      els.kpiBestDiff.textContent =
        bvDiff > 0 ? `Mismo importe, +${fmtEur(bvDiff)} más en Saldo BV` : "Mismo coste neto que tu compañía actual";
    } else {
      const pctText = bestView.diff_pct !== null ? ` (${bestView.diff_pct.toFixed(1).replace(".", ",")}%)` : "";
      els.kpiBestBadge.textContent = `${fmtSignedEur(diffEur)}${pctText}`;
      els.kpiBestBadge.className = "pill pill-success";
      els.kpiBestDiff.textContent = `Ahorro de ${fmtEur(Math.abs(diffEur))} frente a ${actual.nombre}`;
    }
  }

  function renderSideCardsAndTable(data) {
    const key = taxKey();
    const colorMap = new Map(
      data.companias.map((c, idx) => [c.nombre, PALETTE[idx % PALETTE.length]])
    );
    const sorted = [...data.companias].sort(
      (a, b) => a[key].total - b[key].total || b[key].saldo_bv - a[key].saldo_bv
    );

    els.companyCards.innerHTML = sorted
      .map((c) => {
        const v = c[key];
        const color = colorMap.get(c.nombre) || PALETTE[0];
        let diffBadge = `<span class="pill pill-muted">base</span>`;
        if (!c.actual) {
          if (v.diff_eur < -0.005) {
            const pct = v.diff_pct !== null ? ` (${v.diff_pct.toFixed(1).replace(".", ",")}%)` : "";
            diffBadge = `<span class="pill pill-success">${fmtSignedEur(v.diff_eur)}${pct}</span>`;
          } else if (v.diff_eur > 0.005) {
            const pct = v.diff_pct !== null ? ` (+${v.diff_pct.toFixed(1).replace(".", ",")}%)` : "";
            diffBadge = `<span class="pill pill-danger">${fmtSignedEur(v.diff_eur)}${pct}</span>`;
          } else {
            diffBadge = `<span class="pill pill-muted">0,00 €</span>`;
          }
        }

        const omieAvg =
          c.tipo_excedentes === "omie" && c.precio_excedentes_efectivo !== null
            ? `<span>Media OMIE: <strong>${c.precio_excedentes_efectivo.toFixed(3).replace(".", ",")} €/kWh</strong></span>`
            : "";

        return `
          <div class="company-item ${c.actual ? "is-actual" : ""}">
            <div class="company-item-top">
              <div class="company-name-row">
                <span style="color:${color}">●</span>
                <span>${c.actual ? "★ " : ""}${c.nombre}</span>
                ${c.tipo_excedentes === "omie" ? `<span class="pill pill-omie">OMIE</span>` : ""}
                ${c.compensacion_sin_tope ? `<span class="pill pill-bv">BV</span>` : ""}
              </div>
              <div class="company-total-col">
                <div class="company-total-eur tabular">${fmtEur(v.total)}</div>
              </div>
            </div>
            <div class="company-item-top">
              <div class="company-metrics tabular">
                <span>Compra: <strong>${fmtEur(v.compra_energia)}</strong></span>
                <span>Pot.: <strong>${fmtEur(v.potencia_total)}</strong></span>
                ${state.withTaxes ? `<span>Imp.: <strong>${fmtEur(v.impuestos_total)}</strong></span>` : ""}
                <span>Exc.: <strong>-${fmtEur(v.excedentes_aplicados_total)}</strong></span>
                ${omieAvg}
                ${v.saldo_bv > 0 ? `<span style="color:var(--bv)">Saldo BV: <strong>+${fmtEur(v.saldo_bv)}</strong></span>` : ""}
              </div>
              ${diffBadge}
            </div>
          </div>
        `;
      })
      .join("");

    els.tableBody.innerHTML = sorted
      .map((c) => {
        const v = c[key];
        const parts = [];
        if (Math.abs(v.excedentes_bruto - v.excedentes_aplicados_total) > 0.005) {
          parts.push(`bruto ${fmtEur(v.excedentes_bruto)}`);
        }
        if (c.tipo_excedentes === "omie" && c.precio_excedentes_efectivo !== null) {
          parts.push(`media ${c.precio_excedentes_efectivo.toFixed(3).replace(".", ",")} €/kWh`);
        }
        const excText = parts.length
          ? `-${fmtEur(v.excedentes_aplicados_total)} <small style="color:var(--muted)">(${parts.join(" · ")})</small>`
          : `-${fmtEur(v.excedentes_aplicados_total)}`;
        const diffCell = c.actual
          ? `<span class="pill pill-primary">Base</span>`
          : `<span class="${v.diff_eur < -0.005 ? "pill pill-success" : v.diff_eur > 0.005 ? "pill pill-danger" : "pill pill-muted"}">${fmtSignedEur(v.diff_eur)}</span>`;

        return `
          <tr class="${c.actual ? "row-actual" : ""}">
            <td>
              <strong>${c.actual ? "★ " : ""}${c.nombre}</strong>
              ${c.tipo_excedentes === "omie" ? `<span class="pill pill-omie">OMIE</span>` : ""}
              ${c.compensacion_sin_tope ? `<span class="pill pill-bv">BV</span>` : ""}
            </td>
            <td class="num">${fmtEur(v.compra_energia)}</td>
            <td class="num">${excText}</td>
            <td class="num">${fmtEur(v.potencia_total)}</td>
            <td class="num">${fmtEur(v.impuestos_total)}</td>
            <td class="num"><strong>${fmtEur(v.total)}</strong></td>
            <td class="num">${c.compensacion_sin_tope ? `+${fmtEur(v.saldo_bv)}` : "—"}</td>
            <td class="num">${diffCell}</td>
          </tr>
        `;
      })
      .join("");
  }

  function renderChart(data) {
    if (!state.chart) {
      state.chart = echarts.init(els.chartContainer);
      window.addEventListener("resize", () => state.chart && state.chart.resize());
    }

    const key = taxKey();
    const textColor = cssVar("--text");
    const mutedColor = cssVar("--muted");
    const borderColor = cssVar("--border");
    const companies = data.companias;

    let option;

    if (state.chartTab === "breakdown") {
      els.chartTitle.textContent = "Desglose por compañía";
      els.chartSubtitle.textContent = `${state.withTaxes ? "Con impuestos" : "Sin impuestos"} · Compra, potencia, excedentes aplicados y total neto`;

      const names = companies.map((c) => `${c.actual ? "★ " : ""}${c.nombre}`);
      option = {
        tooltip: {
          trigger: "axis",
          axisPointer: { type: "shadow" },
          valueFormatter: (v) => fmtEur(v),
        },
        legend: { top: 0, textStyle: { color: mutedColor } },
        grid: { left: 56, right: 20, top: 44, bottom: 58 },
        xAxis: {
          type: "category",
          data: names,
          axisLabel: { color: textColor, interval: 0, rotate: 16 },
          axisLine: { lineStyle: { color: borderColor } },
        },
        yAxis: {
          type: "value",
          axisLabel: { color: mutedColor, formatter: "{value} €" },
          splitLine: { lineStyle: { color: borderColor, type: "dashed" } },
        },
        series: [
          {
            name: "Compra energía",
            type: "bar",
            data: companies.map((c) => Number(c[key].compra_energia.toFixed(2))),
            itemStyle: { color: "#f59e0b" },
          },
          {
            name: "Potencia",
            type: "bar",
            data: companies.map((c) => Number(c[key].potencia_total.toFixed(2))),
            itemStyle: { color: "#6366f1" },
          },
          {
            name: "Excedentes aplicados",
            type: "bar",
            data: companies.map((c) => Number((-c[key].excedentes_aplicados_total).toFixed(2))),
            itemStyle: { color: "#10b981" },
          },
          {
            name: "Total neto",
            type: "bar",
            data: companies.map((c) => Number(c[key].total.toFixed(2))),
            itemStyle: { color: "#2563eb" },
          },
        ],
      };
    } else if (data.modo === "day") {
      const horas = data.series.horas;
      const xLabels = horas.map((h) => h.etiqueta);

      const markAreaData = [];
      let segStart = 0;
      for (let i = 1; i <= horas.length; i++) {
        if (i === horas.length || horas[i].periodo !== horas[segStart].periodo) {
          const p = horas[segStart].periodo;
          const bg =
            p === "P1"
              ? "rgba(239, 68, 68, 0.08)"
              : p === "P2"
              ? "rgba(245, 158, 11, 0.08)"
              : "rgba(16, 185, 129, 0.08)";
          markAreaData.push([
            { name: p, xAxis: segStart, itemStyle: { color: bg } },
            { xAxis: i < horas.length ? i : horas.length - 1 },
          ]);
          segStart = i;
        }
      }

      if (state.chartTab === "detail") {
        els.chartTitle.textContent = "Coste/ingreso neto por hora (P1 / P2 / P3)";
        els.chartSubtitle.textContent = `Valores positivos = compra energía · Valores negativos = excedente solar generado`;

        const series = companies.map((c, idx) => {
          const s = data.series.companias[c.nombre][key].horario;
          return {
            name: `${c.actual ? "★ " : ""}${c.nombre}`,
            type: "line",
            smooth: 0.2,
            lineStyle: {
              width: c.actual ? 3.2 : 2,
              type: c.actual ? "solid" : "dashed",
            },
            itemStyle: { color: PALETTE[idx % PALETTE.length] },
            data: s.map((item) => Number(item.neto.toFixed(4))),
            markArea:
              idx === 0
                ? {
                    silent: true,
                    label: { color: mutedColor, fontSize: 10, position: "insideTop", distance: 6 },
                    data: markAreaData,
                  }
                : undefined,
          };
        });

        series.push({
          name: "Importado (kWh)",
          type: "bar",
          yAxisIndex: 1,
          barMaxWidth: 10,
          itemStyle: { color: "rgba(100, 116, 139, 0.25)" },
          data: horas.map((h) => h.kwh_importado),
        });

        option = {
          tooltip: {
            trigger: "axis",
            formatter: (params) => {
              const idx = params[0].dataIndex;
              const h = horas[idx];
              const lines = [
                `<strong>${h.etiqueta} (${h.periodo})</strong>`,
                `Importado: ${fmtKwh(h.kwh_importado)} · Exportado: ${fmtKwh(h.kwh_exportado)}`,
                `<hr style="margin:4px 0;border:none;border-top:1px solid #cbd5e1;" />`,
              ];
              companies.forEach((c, cIdx) => {
                const item = data.series.companias[c.nombre][key].horario[idx];
                lines.push(
                  `<span style="color:${PALETTE[cIdx % PALETTE.length]}">●</span> ${c.actual ? "★ " : ""}${c.nombre}: <strong>${fmtSignedEur(item.neto)}</strong> <small>(compra ${fmtEur(item.compra)}, exc. -${fmtEur(item.excedentes)})</small>`
                );
              });
              return lines.join("<br/>");
            },
          },
          legend: { top: 0, textStyle: { color: mutedColor } },
          grid: { left: 56, right: 56, top: 82, bottom: 28 },
          xAxis: {
            type: "category",
            data: xLabels,
            axisLabel: { color: mutedColor },
            axisLine: { lineStyle: { color: borderColor } },
          },
          yAxis: [
            {
              type: "value",
              axisLabel: { color: mutedColor, formatter: "{value} €" },
              splitLine: { lineStyle: { color: borderColor, type: "dashed" } },
            },
            {
              type: "value",
              name: "kWh",
              nameGap: 10,
              nameTextStyle: { color: mutedColor },
              axisLabel: { color: mutedColor },
              splitLine: { show: false },
            },
          ],
          series,
        };
      } else {
        els.chartTitle.textContent = "Coste acumulado a lo largo del día";
        els.chartSubtitle.textContent = `Incluye la potencia diaria desde las 00:00 y aplica la compensación/BV progresivamente`;

        option = {
          tooltip: {
            trigger: "axis",
            valueFormatter: (v) => fmtEur(v),
          },
          legend: { top: 0, textStyle: { color: mutedColor } },
          grid: { left: 56, right: 20, top: 78, bottom: 28 },
          xAxis: {
            type: "category",
            data: xLabels,
            axisLabel: { color: mutedColor },
            axisLine: { lineStyle: { color: borderColor } },
          },
          yAxis: {
            type: "value",
            axisLabel: { color: mutedColor, formatter: "{value} €" },
            splitLine: { lineStyle: { color: borderColor, type: "dashed" } },
          },
          series: companies.map((c, idx) => ({
            name: `${c.actual ? "★ " : ""}${c.nombre}`,
            type: "line",
            smooth: 0.15,
            lineStyle: {
              width: c.actual ? 3.2 : 2,
              type: c.actual ? "solid" : "dashed",
            },
            itemStyle: { color: PALETTE[idx % PALETTE.length] },
            data: data.series.companias[c.nombre][key].acumulado.map((v) => Number(v.toFixed(3))),
            markArea:
              idx === 0
                ? {
                    silent: true,
                    label: { color: mutedColor, fontSize: 10, position: "insideTop", distance: 6 },
                    data: markAreaData,
                  }
                : undefined,
          })),
        };
      }
    } else {
      const dias = data.series.dias;
      const xLabels = dias.map((d) => d.etiqueta);
      const isCum = state.chartTab === "cumulative";
      els.chartTitle.textContent = isCum ? "Coste acumulado del periodo" : "Evolución diaria por compañía";
      els.chartSubtitle.textContent = isCum
        ? `Compensación y Batería Virtual acumuladas desde el primer día del periodo`
        : `Coste neto individual de cada día (${state.withTaxes ? "con impuestos" : "sin impuestos"})`;

      option = {
        tooltip: {
          trigger: "axis",
          formatter: (params) => {
            const idx = params[0].dataIndex;
            const d = dias[idx];
            const lines = [
              `<strong>${fmtDateShort(d.fecha)}</strong>`,
              `Importado: ${fmtKwh(d.kwh_importado)} · Exportado: ${fmtKwh(d.kwh_exportado)}`,
              `<hr style="margin:4px 0;border:none;border-top:1px solid #cbd5e1;" />`,
            ];
            params.forEach((p) => {
              lines.push(`${p.marker} ${p.seriesName}: <strong>${fmtEur(p.value)}</strong>`);
            });
            return lines.join("<br/>");
          },
        },
        legend: { top: 0, textStyle: { color: mutedColor } },
        grid: { left: 56, right: 20, top: 78, bottom: 28 },
        xAxis: {
          type: "category",
          data: xLabels,
          axisLabel: { color: mutedColor },
          axisLine: { lineStyle: { color: borderColor } },
        },
        yAxis: {
          type: "value",
          axisLabel: { color: mutedColor, formatter: "{value} €" },
          splitLine: { lineStyle: { color: borderColor, type: "dashed" } },
        },
        series: companies.map((c, idx) => {
          const arr = isCum
            ? data.series.companias[c.nombre][key].acumulado
            : data.series.companias[c.nombre][key].diario;
          return {
            name: `${c.actual ? "★ " : ""}${c.nombre}`,
            type: isCum ? "line" : "bar",
            lineStyle: isCum
              ? { width: c.actual ? 3.2 : 2, type: c.actual ? "solid" : "dashed" }
              : undefined,
            itemStyle: { color: PALETTE[idx % PALETTE.length] },
            data: arr.map((v) => Number(v.toFixed(3))),
          };
        }),
      };
    }

    state.chart.setOption(option, true);
  }

  function renderAll() {
    if (!state.payload) return;
    renderBadgesAndWarnings(state.payload);
    renderKPIs(state.payload);
    renderSideCardsAndTable(state.payload);
    renderChart(state.payload);
  }

  async function loadDataForCurrentMode() {
    const meta = state.meta;
    if (!meta || !meta.available_dates.length || !meta.config) {
      els.dashboard.classList.add("hidden");
      els.emptyState.classList.remove("hidden");
      els.emptyStateMsg.textContent = meta?.config_error
        ? `Error en config.yaml: ${meta.config_error}`
        : "Sube un archivo .xlsx o .csv del inversor para empezar a comparar.";
      if (meta?.config_error) showAlert(meta.config_error, true);
      return;
    }

    els.emptyState.classList.add("hidden");
    els.dashboard.classList.remove("hidden");

    try {
      let data;
      if (state.mode === "day") {
        updateDayNavigationButtons();
        data = await fetchJson(`/api/day?date=${encodeURIComponent(state.selectedDate)}`);
      } else if (state.mode === "range") {
        const [start, end] = state.selectedRange;
        data = await fetchJson(`/api/range?start=${encodeURIComponent(start)}&end=${encodeURIComponent(end)}`);
      } else {
        data = await fetchJson(`/api/month?month=${encodeURIComponent(state.selectedMonth)}`);
      }
      state.payload = data;
      renderAll();
    } catch (err) {
      showAlert(err.message, true);
    }
  }

  function setMode(mode) {
    state.mode = mode;
    els.modeButtons.forEach((b) => b.classList.toggle("active", b.dataset.mode === mode));
    els.dayWrap.classList.toggle("hidden", mode !== "day");
    els.rangeWrap.classList.toggle("hidden", mode !== "range");
    els.monthWrap.classList.toggle("hidden", mode !== "month");
    els.tabDetailLabel.textContent = mode === "day" ? "Por hora" : "Evolución diaria";
    loadDataForCurrentMode();
  }

  function setModalFeedback(msg, isError = false) {
    if (!msg) {
      els.modalFeedback.classList.add("hidden");
      return;
    }
    els.modalFeedback.textContent = msg;
    els.modalFeedback.classList.toggle("is-error", isError);
    els.modalFeedback.classList.remove("hidden");
  }

  function bindDropzone(zone, input, onFiles) {
    zone.addEventListener("click", () => input.click());
    zone.addEventListener("keydown", (e) => {
      if (e.key === "Enter" || e.key === " ") {
        e.preventDefault();
        input.click();
      }
    });
    zone.addEventListener("dragover", (e) => {
      e.preventDefault();
      zone.classList.add("dragover");
    });
    zone.addEventListener("dragleave", () => zone.classList.remove("dragover"));
    zone.addEventListener("drop", (e) => {
      e.preventDefault();
      zone.classList.remove("dragover");
      if (e.dataTransfer.files.length) onFiles(Array.from(e.dataTransfer.files));
    });
    input.addEventListener("change", () => {
      if (input.files.length) onFiles(Array.from(input.files));
    });
  }

  async function refreshMeta(andLoad = true) {
    state.meta = await fetchJson("/api/meta");
    populatePickers(state.meta);
    renderConfigSummary(state.meta);
    updateModalFilesInfo(state.meta);
    if (andLoad) await loadDataForCurrentMode();
  }

  function initEvents() {
    els.modeButtons.forEach((btn) =>
      btn.addEventListener("click", () => setMode(btn.dataset.mode))
    );

    els.chartTabs.forEach((tab) =>
      tab.addEventListener("click", () => {
        state.chartTab = tab.dataset.chart;
        els.chartTabs.forEach((t) => t.classList.toggle("active", t === tab));
        if (state.payload) renderChart(state.payload);
      })
    );

    els.btnPrevDay.addEventListener("click", () => {
      const dates = state.meta?.available_dates || [];
      const idx = dates.indexOf(state.selectedDate);
      if (idx > 0) {
        state.selectedDate = dates[idx - 1];
        state.dayPicker.setDate(state.selectedDate, false);
        loadDataForCurrentMode();
      }
    });

    els.btnNextDay.addEventListener("click", () => {
      const dates = state.meta?.available_dates || [];
      const idx = dates.indexOf(state.selectedDate);
      if (idx !== -1 && idx < dates.length - 1) {
        state.selectedDate = dates[idx + 1];
        state.dayPicker.setDate(state.selectedDate, false);
        loadDataForCurrentMode();
      }
    });

    els.monthSelect.addEventListener("change", () => {
      state.selectedMonth = els.monthSelect.value;
      loadDataForCurrentMode();
    });

    els.taxCheckbox.addEventListener("change", () => {
      state.withTaxes = els.taxCheckbox.checked;
      els.taxLabelText.textContent = state.withTaxes ? "Con impuestos" : "Sin impuestos";
      renderAll();
    });

    els.btnTheme.addEventListener("click", () => {
      const next = document.documentElement.dataset.theme === "dark" ? "light" : "dark";
      document.documentElement.dataset.theme = next;
      localStorage.setItem("comparaluz_theme", next);
      if (state.payload) renderChart(state.payload);
    });

    const openModal = () => {
      setModalFeedback(null);
      els.modal.classList.remove("hidden");
    };
    const closeModal = () => els.modal.classList.add("hidden");

    els.btnFiles.addEventListener("click", openModal);
    els.btnEmptyUpload.addEventListener("click", openModal);
    els.btnCloseModal.addEventListener("click", closeModal);
    els.modal.addEventListener("click", (e) => {
      if (e.target === els.modal) closeModal();
    });

    bindDropzone(els.dropData, els.inputDataFiles, (files) => {
      state.pendingDataFiles = files;
      els.dropData.querySelector("p").textContent = `Seleccionados: ${files.map((f) => f.name).join(", ")}`;
      els.btnUploadData.disabled = files.length === 0;
    });

    bindDropzone(els.dropConfig, els.inputConfigFile, (files) => {
      state.pendingConfigFile = files[0] || null;
      els.selectedConfigName.textContent = state.pendingConfigFile
        ? `Seleccionado: ${state.pendingConfigFile.name}`
        : "Ningún archivo seleccionado";
      els.btnUploadConfig.disabled = !state.pendingConfigFile;
    });

    els.btnUploadData.addEventListener("click", async () => {
      if (!state.pendingDataFiles.length) return;
      const fd = new FormData();
      state.pendingDataFiles.forEach((f) => fd.append("files", f));
      fd.append("replace", els.chkReplaceData.checked ? "true" : "false");
      try {
        const res = await fetchJson("/api/upload/data", { method: "POST", body: fd });
        state.pendingDataFiles = [];
        els.btnUploadData.disabled = true;
        els.dropData.querySelector("p").textContent = "Arrastra aquí tus archivos .xlsx o .csv o pulsa para seleccionar";
        setModalFeedback(`Datos actualizados: ${res.saved_files.join(", ")} (${res.total_rows} registros totales).`);
        await refreshMeta(true);
      } catch (err) {
        setModalFeedback(err.message, true);
      }
    });

    els.btnUploadConfig.addEventListener("click", async () => {
      if (!state.pendingConfigFile) return;
      const fd = new FormData();
      fd.append("file", state.pendingConfigFile);
      try {
        await fetchJson("/api/upload/config", { method: "POST", body: fd });
        state.pendingConfigFile = null;
        els.btnUploadConfig.disabled = true;
        els.selectedConfigName.textContent = "Configuración actualizada.";
        setModalFeedback("Archivo config.yaml validado y aplicado correctamente.");
        await refreshMeta(true);
      } catch (err) {
        setModalFeedback(err.message, true);
      }
    });

    els.btnReloadLocal.addEventListener("click", async () => {
      try {
        const meta = await fetchJson("/api/reload", { method: "POST" });
        state.meta = meta;
        populatePickers(meta);
        renderConfigSummary(meta);
        updateModalFilesInfo(meta);
        await loadDataForCurrentMode();
        setModalFeedback(`Carpeta local recargada (${meta.source_files.length} archivos, ${meta.total_rows} registros).`);
      } catch (err) {
        setModalFeedback(err.message, true);
      }
    });
  }

  async function init() {
    const savedTheme = localStorage.getItem("comparaluz_theme");
    if (savedTheme === "dark" || savedTheme === "light") {
      document.documentElement.dataset.theme = savedTheme;
    }
    initEvents();
    try {
      await refreshMeta(true);
    } catch (err) {
      showAlert(`No se pudo inicializar ComparaLuz: ${err.message}`, true);
    }
  }

  document.addEventListener("DOMContentLoaded", init);
})();
