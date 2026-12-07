const PAGE_SIZE = 50;
let currentOffset = 0;
let lastDetailRows = [];

const fmtInt = (n) => Number(n || 0).toLocaleString("es-PE");
const fmtDec = (n, d = 2) =>
  Number(n || 0).toLocaleString("es-PE", {
    minimumFractionDigits: d,
    maximumFractionDigits: d,
  });

function statusBadge(status) {
  const colors = {
    PREPARADO: "bg-emerald-100 text-emerald-800",
    REPROGRAMACION: "bg-amber-100 text-amber-800",
    PENDIENTE: "bg-rose-100 text-rose-800",
  };
  const cls = colors[status] || "bg-slate-100 text-slate-700";
  return `<span class="px-2 py-0.5 rounded-full text-[11px] font-semibold ${cls}">${status || ""}</span>`;
}

function getFilterQuery() {
  const params = new URLSearchParams();
  const map = {
    status: document.getElementById("fStatus").value,
    tipo_des: document.getElementById("fTipo").value,
    et: document.getElementById("fEt").value,
    dia_de_carga: document.getElementById("fFecha").value,
    planilla: document.getElementById("fPlanilla").value.trim(),
    q: document.getElementById("fSearch").value.trim(),
  };
  for (const [k, v] of Object.entries(map)) {
    if (v) params.set(k, v);
  }
  return params;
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

function populateEtOptions(rows) {
  const select = document.getElementById("fEt");
  if (select.options.length > 1) return;
  const ets = [...new Set(rows.map((r) => r.et).filter(Boolean))].sort();
  for (const et of ets) {
    const opt = document.createElement("option");
    opt.value = et;
    opt.textContent = et;
    select.appendChild(opt);
  }
}

function renderStatusTipo(rows) {
  const tbody = document.getElementById("tblStatusTipo");
  let sumPedidos = 0;
  let sumCajas = 0;
  let sumPeso = 0;
  let sumVol = 0;

  const html = rows
    .map((r) => {
      sumPedidos += Number(r.total_pedidos || 0);
      sumCajas += Number(r.total_cajas || 0);
      sumPeso += Number(r.total_peso || 0);
      sumVol += Number(r.total_volumen || 0);
      return `
        <tr class="hover:bg-slate-50">
          <td class="px-3 py-2">${statusBadge(r.status)}</td>
          <td class="px-3 py-2 font-medium">${r.tipo_des || ""}</td>
          <td class="px-3 py-2 text-right">${fmtInt(r.total_pedidos)}</td>
          <td class="px-3 py-2 text-right font-semibold">${fmtInt(r.total_cajas)}</td>
          <td class="px-3 py-2 text-right">${fmtDec(r.total_peso, 2)}</td>
          <td class="px-3 py-2 text-right">${fmtDec(r.total_volumen, 4)}</td>
        </tr>`;
    })
    .join("");

  const totalRow = `
    <tr class="bg-slate-100 font-bold text-slate-900">
      <td class="px-3 py-2" colspan="2">Total general</td>
      <td class="px-3 py-2 text-right">${fmtInt(sumPedidos)}</td>
      <td class="px-3 py-2 text-right">${fmtInt(sumCajas)}</td>
      <td class="px-3 py-2 text-right">${fmtDec(sumPeso, 2)}</td>
      <td class="px-3 py-2 text-right">${fmtDec(sumVol, 4)}</td>
    </tr>`;

  tbody.innerHTML = html + totalRow;
}

function renderKpisFromRows(rows) {
  let pedidos = 0, cajas = 0, peso = 0, vol = 0;
  for (const r of rows) {
    pedidos += Number(r.total_pedidos || 0);
    cajas += Number(r.total_cajas || 0);
    peso += Number(r.total_peso || 0);
    vol += Number(r.total_volumen || 0);
  }
  document.getElementById("kpiPedidos").textContent = fmtInt(pedidos);
  document.getElementById("kpiCajas").textContent = fmtInt(cajas);
  document.getElementById("kpiPeso").textContent = fmtDec(peso, 2);
  document.getElementById("kpiVolumen").textContent = fmtDec(vol, 4);
}

function renderEtFecha(rows) {
  document.getElementById("tblEtFecha").innerHTML = rows
    .map(
      (r) => `
      <tr class="hover:bg-slate-50">
        <td class="px-3 py-2">${statusBadge(r.status)}</td>
        <td class="px-3 py-2">${r.tipo_des || ""}</td>
        <td class="px-3 py-2 font-medium">${r.et || ""}</td>
        <td class="px-3 py-2">${r.dia_de_carga || ""}</td>
        <td class="px-3 py-2 text-right font-semibold">${fmtInt(r.total_cajas)}</td>
        <td class="px-3 py-2 text-right">${fmtDec(r.total_peso, 2)}</td>
        <td class="px-3 py-2 text-right">${fmtDec(r.total_volumen, 4)}</td>
      </tr>`
    )
    .join("");
}

function renderPlanilla(rows) {
  document.getElementById("tblPlanilla").innerHTML = rows
    .map(
      (r) => `
      <tr class="hover:bg-slate-50">
        <td class="px-3 py-2">${statusBadge(r.status)}</td>
        <td class="px-3 py-2">${r.tipo_des || ""}</td>
        <td class="px-3 py-2">${r.et || ""}</td>
        <td class="px-3 py-2">${r.dia_de_carga || ""}</td>
        <td class="px-3 py-2 font-mono font-medium">${r.planilla || ""}</td>
        <td class="px-3 py-2 text-right">${fmtInt(r.total_pedidos)}</td>
        <td class="px-3 py-2 text-right font-semibold">${fmtInt(r.total_cajas)}</td>
        <td class="px-3 py-2 text-right">${fmtDec(r.total_peso, 2)}</td>
        <td class="px-3 py-2 text-right">${fmtDec(r.total_volumen, 4)}</td>
      </tr>`
    )
    .join("");
}

function renderDetalle(rows, total) {
  lastDetailRows = rows;
  document.getElementById("tblDetalle").innerHTML = rows
    .map(
      (r) => `
      <tr class="hover:bg-slate-50">
        <td class="px-3 py-2">${statusBadge(r.status)}</td>
        <td class="px-3 py-2">${r.tipo_des || ""}</td>
        <td class="px-3 py-2">${r.et || ""}</td>
        <td class="px-3 py-2">${r.dia_de_carga || ""}</td>
        <td class="px-3 py-2 font-mono">${r.planilla || ""}</td>
        <td class="px-3 py-2 max-w-[220px] truncate" title="${r.cliente || ""}">${r.cliente || ""}</td>
        <td class="px-3 py-2 font-mono">${r.factura_sap || ""}</td>
        <td class="px-3 py-2 font-mono">${r.factura_preimpresa || ""}</td>
        <td class="px-3 py-2">${r.ruta_placa || '<span class="text-slate-400">PENDIENTE</span>'}</td>
        <td class="px-3 py-2 font-mono">${r.picking_pk || '<span class="text-slate-400">POR ASIGNAR</span>'}</td>
        <td class="px-3 py-2 text-right font-semibold">${fmtInt(r.cantidad)}</td>
        <td class="px-3 py-2 text-right">${fmtDec(r.peso, 2)}</td>
        <td class="px-3 py-2 text-right">${fmtDec(r.cubicaje, 4)}</td>
      </tr>`
    )
    .join("");

  const start = total === 0 ? 0 : currentOffset + 1;
  const end = Math.min(currentOffset + rows.length, total);
  document.getElementById("detailCount").textContent = `${start}-${end} de ${fmtInt(total)}`;
  document.getElementById("btnPrev").disabled = currentOffset === 0;
  document.getElementById("btnNext").disabled = currentOffset + PAGE_SIZE >= total;
}

async function loadDashboard() {
  showError("");
  const params = getFilterQuery();
  try {
    const [resResumen, resDetalle] = await Promise.all([
      fetch(`/api/resumen?${params.toString()}`),
      fetch(`/api/detalle?${params.toString()}&limit=${PAGE_SIZE}&offset=${currentOffset}`),
    ]);

    const resumen = await resResumen.json();
    if (!resResumen.ok) throw new Error(resumen.error || "Error cargando resumen");

    const detalle = await resDetalle.json();
    if (!resDetalle.ok) throw new Error(detalle.error || "Error cargando detalle");

    populateEtOptions(resumen.et_fecha);
    renderStatusTipo(resumen.status_tipo);
    renderEtFecha(resumen.et_fecha);
    renderPlanilla(resumen.planilla);
    renderKpisFromRows(resumen.et_fecha);
    renderDetalle(detalle.rows, detalle.total);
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
  link.download = "resumen_pedidos.csv";
  link.click();
}

for (const id of ["fStatus", "fTipo", "fEt", "fFecha"]) {
  document.getElementById(id).addEventListener("change", () => {
    currentOffset = 0;
    loadDashboard();
  });
}
for (const id of ["fPlanilla", "fSearch"]) {
  document.getElementById(id).addEventListener("keydown", (e) => {
    if (e.key === "Enter") {
      currentOffset = 0;
      loadDashboard();
    }
  });
}

document.getElementById("btnRefresh").addEventListener("click", loadDashboard);
document.getElementById("btnExport").addEventListener("click", exportCsv);
document.getElementById("btnClear").addEventListener("click", () => {
  for (const id of ["fStatus", "fTipo", "fEt", "fFecha", "fPlanilla", "fSearch"]) {
    document.getElementById(id).value = "";
  }
  currentOffset = 0;
  loadDashboard();
});
document.getElementById("btnPrev").addEventListener("click", () => {
  currentOffset = Math.max(0, currentOffset - PAGE_SIZE);
  loadDashboard();
});
document.getElementById("btnNext").addEventListener("click", () => {
  currentOffset += PAGE_SIZE;
  loadDashboard();
});

loadDashboard();
