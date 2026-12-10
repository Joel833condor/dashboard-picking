const PAGE_SIZE = 100;
let currentOffset = 0;
let lastDetailRows = [];
let filterOptions = {
  meses: [],
  statuses: [],
  repros: [],
  tipos: [],
  dias: [],
  ets: [],
  planillas: [],
  fechas_pk: [],
  pickings: [],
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

function normCsvDate(val) {
  const s = (val || "").trim();
  const m = s.match(/^(\d{1,2})\/(\d{1,2})\/(\d{4})$/);
  if (m) return `${m[3]}-${m[2].padStart(2, "0")}-${m[1].padStart(2, "0")}`;
  return s;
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

function renderSlicerButtons(containerId, items, stateKey, labelFn = (x) => x, activeColor = "bg-sky-500 text-white border-sky-600", fullWidth = false) {
  const container = document.getElementById(containerId);
  const selected = state[stateKey];
  const widthCls = fullWidth ? "block w-full" : "shrink-0";
  container.innerHTML = items
    .map((val) => {
      const active = selected.includes(val);
      const cls = active
        ? activeColor
        : "bg-sky-50 hover:bg-sky-100 text-slate-700 border-sky-200";
      return `<button data-key="${stateKey}" data-val="${val}" class="${widthCls} px-2 py-1 rounded border text-[11px] leading-tight font-medium text-left truncate transition ${cls}">${labelFn(val)}</button>`;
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
  renderSlicerButtons("slicerStatus", filterOptions.statuses, "status", (x) => x, "bg-sky-500 text-white border-sky-600", true);
  renderSlicerButtons("slicerRepro", filterOptions.repros, "repro");
  renderSlicerButtons("slicerTipo", filterOptions.tipos, "tipo_des", (x) => x, "bg-pink-500 text-white border-pink-600");
  renderSlicerButtons("slicerDia", filterOptions.dias, "dia_de_carga", fmtDatePe);

  renderSlicerButtons("slicerEt", filterOptions.ets, "et");
  renderSlicerButtons("slicerPlanilla", filterOptions.planillas, "planilla", (x) => x, "bg-sky-500 text-white border-sky-600", true);
  renderSlicerButtons("slicerFechaPk", filterOptions.fechas_pk, "picking_fecha_pk", fmtDatePe, "bg-sky-500 text-white border-sky-600", true);
  renderSlicerButtons("slicerPicking", filterOptions.pickings, "picking_pk", (x) => x, "bg-sky-500 text-white border-sky-600", true);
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
    const [resFiltros, resResumen, resDetalle] = await Promise.all([
      fetch(`/api/filtros?${qs}`),
      fetch(`/api/resumen?${qs}`),
      fetch(`/api/detalle?${qs}&limit=${PAGE_SIZE}&offset=${currentOffset}`),
    ]);
    const filtros = await resFiltros.json();
    if (!resFiltros.ok) throw new Error(filtros.error || "Error cargando filtros");
    const resumen = await resResumen.json();
    if (!resResumen.ok) throw new Error(resResumen.error || "Error cargando resumen");
    const detalle = await resDetalle.json();
    if (!resDetalle.ok) throw new Error(detalle.error || "Error cargando detalle");

    filterOptions = filtros;
    renderAllSlicers();
    renderStatusTipo(resumen.status_tipo);
    renderDetalle(detalle.rows, detalle.total, detalle.totals);
  } catch (err) {
    showError(`Error de conexión: ${err.message}`);
  }
}

async function initDashboard() {
  currentOffset = 0;
  await loadData();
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

// --- MODAL DE INSERCIÓN ---
function showModalFeedback(msg, isError = false) {
  const el = document.getElementById("modalFeedback");
  el.textContent = msg;
  el.className = isError
    ? "rounded-md p-2.5 text-xs font-medium bg-red-50 border border-red-300 text-red-800"
    : "rounded-md p-2.5 text-xs font-medium bg-emerald-50 border border-emerald-300 text-emerald-800";
}

async function sendRowsToTable(table, rows) {
  const res = await fetch(`/api/tabla/${table}`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ rows }),
  });
  const data = await res.json();
  if (!res.ok) throw new Error(data.error || "Error al guardar");
  return data.inserted;
}

function parseCsvLine(line) {
  const out = [];
  let cur = "";
  let inQuotes = false;
  for (let i = 0; i < line.length; i++) {
    const ch = line[i];
    if (ch === '"') {
      if (inQuotes && line[i + 1] === '"') {
        cur += '"';
        i++;
      } else {
        inQuotes = !inQuotes;
      }
    } else if (ch === "," && !inQuotes) {
      out.push(cur.trim());
      cur = "";
    } else {
      cur += ch;
    }
  }
  out.push(cur.trim());
  return out;
}

function mapCsvToRows(table, text) {
  const lines = text.split(/\r?\n/).filter((l) => l.trim().length > 0);
  if (lines.length < 2) throw new Error("El CSV no tiene filas de datos");
  const header = parseCsvLine(lines[0]).map((h) => h.toUpperCase());
  const dataLines = lines.slice(1).map(parseCsvLine);

  if (table === "tabla_ruta") {
    return dataLines.map((r) => ({
      emb: Number(r[0]),
      hora: r[1],
      placa: r[2],
      f_carga: normCsvDate(r[3]),
    }));
  }
  if (table === "tabla_picking") {
    return dataLines.map((r) => ({
      emb: Number(r[0]),
      pk: r[1],
      fecha_pk: normCsvDate(r[2]),
    }));
  }
  if (table === "tabla_pedidos") {
    const hasEt = header[0] === "ET";
    const off = hasEt ? 0 : -3;
    return dataLines.map((r) => ({
      et: hasEt ? r[0] : "",
      tipo_des: hasEt ? r[1] : "",
      repro: hasEt ? r[2] : "NO",
      planilla: Number(r[3 + off]),
      dia_de_carga: normCsvDate(r[4 + off]),
      horario: r[5 + off],
      codigo: Number(r[6 + off]),
      cliente: r[7 + off],
      factura_sap: Number(r[8 + off]),
      factura_preimpresa: r[9 + off],
      ciudad: r[10 + off],
      direccion: r[11 + off],
      c_p: r[12 + off],
      cantidad: Number(r[13 + off]),
      peso: Number(r[14 + off]),
      cubicaje: Number(r[15 + off]),
      valor_neto: Number(r[16 + off] || 0),
    }));
  }
  return [];
}

document.getElementById("btnOpenModal").addEventListener("click", () => {
  document.getElementById("modalFeedback").className = "hidden";
  document.getElementById("modalAgregar").classList.remove("hidden");
});
document.getElementById("btnCloseModal").addEventListener("click", () => {
  document.getElementById("modalAgregar").classList.add("hidden");
});

document.querySelectorAll(".tab-btn").forEach((btn) => {
  btn.addEventListener("click", () => {
    const target = btn.dataset.tab;
    document.querySelectorAll(".tab-btn").forEach((b) => {
      const active = b.dataset.tab === target;
      b.className = active
        ? "tab-btn px-3 py-2 text-xs font-bold rounded-t border border-b-0 border-slate-300 bg-white text-indigo-700"
        : "tab-btn px-3 py-2 text-xs font-bold rounded-t border border-b-0 border-transparent text-slate-600 hover:text-slate-900";
    });
    document.querySelectorAll(".tab-panel").forEach((p) => {
      p.classList.toggle("hidden", p.id !== `form_${target}`);
    });
  });
});

for (const table of ["tabla_pedidos", "tabla_picking", "tabla_ruta"]) {
  document.getElementById(`form_${table}`).addEventListener("submit", async (e) => {
    e.preventDefault();
    const fd = new FormData(e.target);
    const obj = Object.fromEntries(fd.entries());
    for (const numField of ["planilla", "codigo", "factura_sap", "cantidad", "peso", "cubicaje", "valor_neto", "emb"]) {
      if (numField in obj) obj[numField] = Number(obj[numField]);
    }
    try {
      const n = await sendRowsToTable(table, [obj]);
      showModalFeedback(`Se guardó ${n} registro en ${table}.`);
      e.target.reset();
      await initDashboard();
    } catch (err) {
      showModalFeedback(err.message, true);
    }
  });
}

document.querySelectorAll(".csv-upload").forEach((input) => {
  input.addEventListener("change", async (e) => {
    const file = e.target.files[0];
    if (!file) return;
    const table = input.dataset.csvTable;
    try {
      const text = await file.text();
      const rows = mapCsvToRows(table, text);
      const n = await sendRowsToTable(table, rows);
      showModalFeedback(`Se cargaron ${n} registros desde CSV en ${table}.`);
      input.value = "";
      await initDashboard();
    } catch (err) {
      showModalFeedback(err.message, true);
    }
  });
});

// --- EVENTOS DE FILTROS ---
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

document.getElementById("btnToggleSlicers").addEventListener("click", (e) => {
  const grid = document.getElementById("topSlicersGrid");
  const summary = document.getElementById("topSummaryCard");
  const leftCol = document.getElementById("topLeftCol");
  const hidden = grid.classList.toggle("hidden");
  summary.classList.toggle("hidden", hidden);
  leftCol.classList.toggle("xl:col-span-8", !hidden);
  leftCol.classList.toggle("xl:col-span-12", hidden);
  e.target.textContent = hidden ? "▼ Mostrar filtros" : "▲ Ocultar filtros";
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
