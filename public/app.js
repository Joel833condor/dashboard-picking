const PAGE_SIZE = 100;
let currentOffset = 0;
let lastDetailRows = [];
let filterOptions = {
  meses: [],
  dias: [],
  ets: [],
  planillas: [],
  fechas_pk: [],
  pickings: [],
  placas: [],
};

const state = {
  mes: [],
  status: [],
  repro: [],
  tipo_des: [],
  dia_de_carga: [],
  et: [],
  planilla: [],
  picking_fecha_pk: [],
  picking_pk: [],
  ruta_placa: [],
  q: "",
};

const MONTH_NAMES = {
  "01": "ENERO",
  "02": "FEBRERO",
  "03": "MARZO",
  "04": "ABRIL",
  "05": "MAYO",
  "06": "JUNIO",
  "07": "JULIO",
  "08": "AGOSTO",
  "09": "SEPTIEMBRE",
  "10": "OCTUBRE",
  "11": "NOVIEMBRE",
  "12": "DICIEMBRE",
};

const fmtInt = (n) => Number(n || 0).toLocaleString("es-PE");
const fmtDec = (n, d = 2) =>
  Number(n || 0).toLocaleString("es-PE", {
    minimumFractionDigits: d,
    maximumFractionDigits: d,
  });

function fmtDatePe(iso) {
  if (!iso || !iso.includes("-")) return iso || "";
  const [y, m, d] = iso.split("-");
  return `${d}/${m}/${y}`;
}

function fmtMesLabel(ym) {
  if (!ym || !ym.includes("-")) return ym;
  const [y, m] = ym.split("-");
  return `${MONTH_NAMES[m] || m} ${y}`;
}

function showError(msg) {
  const el = document.getElementById("errorBanner");
  if (!msg) {
    el.classList.add("hidden");
    el.textContent = "";
    return;
  }
  el.textContent = msg;
  el.classList.remove("hidden");
}

function renderSlicerButtons(containerId, items, stateKey, labelFn = (x) => x, activeColor = "bg-sky-500 text-white border-sky-600") {
  const container = document.getElementById(containerId);
  const selected = state[stateKey];
  container.innerHTML = items
    .map((val) => {
      const active = selected.includes(val);
      const cls = active
        ? activeColor
        : "bg-sky-50 hover:bg-sky-100 text-slate-700 border-sky-200";
      return `<button data-key="${stateKey}" data-val="${val}" class="px-2 py-1 rounded border text-[11px] font-medium text-left truncate transition ${cls}">${labelFn(val)}</button>`;
    })
    .join("");

  container.querySelectorAll("button").forEach((btn) => {
    btn.addEventListener("click", () => {
      const k = btn.dataset.key;
      const v = btn.dataset.val;
      const idx = state[k].indexOf(v);
      if (idx >= 0) {
        state[k].splice(idx, 1);
      } else {
        state[k].push(v);
      }
      if (k === "mes" && state.mes.length > 0) {
        state.dia_de_carga = state.dia_de_carga.filter((d) =>
          state.mes.some((m) => d.startsWith(m))
        );
      }
      currentOffset = 0;
      renderAllSlicers();
      loadData();
    });
  });
}

function renderAllSlicers() {
  renderSlicerButtons("slicerMes", filterOptions.meses, "mes", fmtMesLabel);
  renderSlicerButtons("slicerStatus", ["PREPARADO", "REPROGRAMACION", "PENDIENTE"], "status");
  renderSlicerButtons("slicerRepro", ["NO", "SI"], "repro");
  renderSlicerButtons("slicerTipo", ["LOCAL", "PROVINCIA"], "tipo_des", (x) => x, "bg-pink-500 text-white border-pink-600");

  const diasVisibles =
    state.mes.length > 0
      ? filterOptions.dias.filter((d) => state.mes.some((m) => d.startsWith(m)))
      : filterOptions.dias.slice(-14);
  renderSlicerButtons("slicerDia", diasVisibles, "dia_de_carga", fmtDatePe);

  renderSlicerButtons("slicerEt", filterOptions.ets, "et");
  renderSlicerButtons("slicerPlanilla", filterOptions.planillas, "planilla");
  renderSlicerButtons("slicerFechaPk", filterOptions.fechas_pk, "picking_fecha_pk", fmtDatePe);
  renderSlicerButtons("slicerPicking", filterOptions.pickings, "picking_pk");
  renderSlicerButtons("slicerPlaca", filterOptions.placas, "ruta_placa");
}

function renderStatusTipo(rows) {
  const tbody = document.getElementById("tblStatusTipo");
  let sumCajas = 0;
  let sumPeso = 0;
  let sumVol = 0;

  const html = rows
    .map((r) => {
      sumCajas += Number(r.total_cajas || 0);
      sumPeso += Number(r.total_peso || 0);
      sumVol += Number(r.total_volumen || 0);
      return `
        <tr class="hover:bg-slate-50">
          <td class="px-2 py-1 font-semibold">${r.status || ""}</td>
          <td class="px-2 py-1">${r.tipo_des || ""}</td>
          <td class="px-2 py-1 text-right font-semibold">${fmtInt(r.total_cajas)}</td>
          <td class="px-2 py-1 text-right">${fmtDec(r.total_peso, 3)}</td>
          <td class="px-2 py-1 text-right">${fmtDec(r.total_volumen, 5)}</td>
        </tr>`;
    })
    .join("");

  const totalRow = `
    <tr class="bg-black text-white font-bold">
      <td class="px-2 py-1" colspan="2">Total general</td>
      <td class="px-2 py-1 text-right">${fmtInt(sumCajas)}</td>
      <td class="px-2 py-1 text-right">${fmtDec(sumPeso, 3)}</td>
      <td class="px-2 py-1 text-right">${fmtDec(sumVol, 5)}</td>
    </tr>`;

  tbody.innerHTML = html + totalRow;
}

function renderDetalle(rows, total, totals) {
  lastDetailRows = rows;
  const titleEl = document.getElementById("detailTitle");
  if (state.dia_de_carga.length === 1) {
    titleEl.textContent = `DETALLE DE PEDIDOS PROGRAMADOS - ${fmtDatePe(state.dia_de_carga[0]).slice(0, 5)}`;
  } else if (state.dia_de_carga.length > 1) {
    titleEl.textContent = `DETALLE DE PEDIDOS PROGRAMADOS (${state.dia_de_carga.length} DÍAS)`;
  } else {
    titleEl.textContent = "DETALLE DE PEDIDOS PROGRAMADOS";
  }

  document.getElementById("tblDetalle").innerHTML = rows
    .map((r) => {
      const statusCls =
        r.status === "PREPARADO"
          ? "text-emerald-700 font-semibold"
          : r.status === "REPROGRAMACION"
          ? "text-amber-700 font-semibold"
          : "text-rose-700 font-semibold";
      return `
        <tr class="hover:bg-sky-50">
          <td class="px-2 py-1 border-r border-slate-200 ${statusCls}">${r.status || ""}</td>
          <td class="px-2 py-1 border-r border-slate-200">${r.tipo_des || ""}</td>
          <td class="px-2 py-1 border-r border-slate-200 whitespace-nowrap">${fmtDatePe(r.dia_de_carga)}</td>
          <td class="px-2 py-1 border-r border-slate-200 font-mono font-semibold">${r.planilla || ""}</td>
          <td class="px-2 py-1 border-r border-slate-200 max-w-[240px] truncate" title="${r.cliente || ""}">${r.cliente || ""}</td>
          <td class="px-2 py-1 border-r border-slate-200 font-mono font-semibold">${r.factura_sap || ""}</td>
          <td class="px-2 py-1 border-r border-slate-200 font-mono">${r.factura_preimpresa || ""}</td>
          <td class="px-2 py-1 border-r border-slate-200 text-right font-semibold">${fmtInt(r.cantidad)}</td>
          <td class="px-2 py-1 border-r border-slate-200 text-right">${fmtDec(r.peso, 3)}</td>
          <td class="px-2 py-1 text-right">${fmtDec(r.cubicaje, 5)}</td>
        </tr>`;
    })
    .join("");

  document.getElementById("tblDetalleFoot").innerHTML = `
    <tr>
      <td class="px-2 py-1.5" colspan="7">Total general (${fmtInt(total)} pedidos)</td>
      <td class="px-2 py-1.5 text-right">${fmtInt(totals?.cajas || 0)}</td>
      <td class="px-2 py-1.5 text-right">${fmtDec(totals?.peso || 0, 3)}</td>
      <td class="px-2 py-1.5 text-right">${fmtDec(totals?.volumen || 0, 5)}</td>
    </tr>`;

  const start = total === 0 ? 0 : currentOffset + 1;
  const end = Math.min(currentOffset + rows.length, total);
  document.getElementById("detailCount").textContent = `${fmtInt(total)} registros`;
  document.getElementById("pageInfo").textContent = `Mostrando ${start} - ${end} de ${fmtInt(total)}`;
  document.getElementById("btnPrev").disabled = currentOffset === 0;
  document.getElementById("btnNext").disabled = currentOffset + PAGE_SIZE >= total;
}

function buildQuery() {
  const params = new URLSearchParams();
  for (const [k, v] of Object.entries(state)) {
    if (Array.isArray(v)) {
      if (v.length > 0) params.set(k, v.join(","));
    } else if (v) {
      params.set(k, v);
    }
  }
  return params;
}

async function loadData() {
  showError("");
  try {
    const params = buildQuery();
    const qs = params.toString();
    const [resResumen, resDetalle] = await Promise.all([
      fetch(`/api/resumen?${qs}`),
      fetch(`/api/detalle?${qs}&limit=${PAGE_SIZE}&offset=${currentOffset}`),
    ]);
    const resumen = await resResumen.json();
    if (!resResumen.ok) throw new Error(resResumen.error || "Error cargando resumen");
    const detalle = await resDetalle.json();
    if (!resDetalle.ok) throw new Error(detalle.error || "Error cargando detalle");

    renderStatusTipo(resumen.status_tipo);
    renderDetalle(detalle.rows, detalle.total, detalle.totals);
  } catch (err) {
    showError(`Error de conexión: ${err.message}`);
  }
}

async function initDashboard() {
  showError("");
  try {
    const resFiltros = await fetch("/api/filtros");
    const filtros = await resFiltros.json();
    if (!resFiltros.ok) throw new Error(filtros.error || "Error cargando filtros");

    filterOptions = filtros;
    renderAllSlicers();
    await loadData();
  } catch (err) {
    showError(`Error de conexión: ${err.message}`);
  }
}

function exportCsv() {
  if (!lastDetailRows.length) return;
  const headers = Object.keys(lastDetailRows[0]);
  const csv = [
    headers.join(","),
    ...lastDetailRows.map((row) =>
      headers.map((h) => `"${String(row[h] ?? "").replace(/"/g, '""')}"`).join(",")
    ),
  ].join("\n");
  const blob = new Blob([csv], { type: "text/csv;charset=utf-8;" });
  const link = document.createElement("a");
  link.href = URL.createObjectURL(blob);
  link.download = "detalle_pedidos_programados.csv";
  link.click();
}

document.querySelectorAll("[data-clear]").forEach((btn) => {
  btn.addEventListener("click", () => {
    state[btn.dataset.clear] = [];
    currentOffset = 0;
    renderAllSlicers();
    loadData();
  });
});

document.getElementById("fSearch").addEventListener("keydown", (e) => {
  if (e.key === "Enter") {
    state.q = e.target.value.trim();
    currentOffset = 0;
    loadData();
  }
});

document.getElementById("btnClearAll").addEventListener("click", () => {
  for (const k of Object.keys(state)) {
    state[k] = Array.isArray(state[k]) ? [] : "";
  }
  document.getElementById("fSearch").value = "";
  currentOffset = 0;
  renderAllSlicers();
  loadData();
});

document.getElementById("btnRefresh").addEventListener("click", initDashboard);
document.getElementById("btnExport").addEventListener("click", exportCsv);
document.getElementById("btnPrev").addEventListener("click", () => {
  currentOffset = Math.max(0, currentOffset - PAGE_SIZE);
  loadData();
});
document.getElementById("btnNext").addEventListener("click", () => {
  currentOffset += PAGE_SIZE;
  loadData();
});

initDashboard();
