"""Servidor web local para el Dashboard de Picking y Despacho."""

import calendar
from collections import defaultdict
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
import json
import os
import pathlib
import urllib.error
import urllib.parse
import urllib.request

BASE_DIR = pathlib.Path(__file__).resolve().parent
PUBLIC_DIR = BASE_DIR / "public"


def load_env(path: pathlib.Path) -> dict[str, str]:
    """Carga variables clave=valor desde un archivo .env sin dependencias externas."""
    env: dict[str, str] = {}
    if not path.exists():
        return env
    for raw_line in path.read_text(encoding="utf-8").splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, val = line.split("=", 1)
        env[key.strip()] = val.strip().strip('"').strip("'")
    return env


def get_config():
    env = {**load_env(BASE_DIR / ".env"), **os.environ}
    return (
        env.get("SUPABASE_URL", "").rstrip("/"),
        env.get("SUPABASE_SERVICE_ROLE_KEY", ""),
        int(env.get("PORT", "8080")),
    )


def supabase_get(resource: str, params: list[tuple[str, str]] | None = None, count_exact: bool = False):
    """Consulta la REST API de Supabase usando la llave de servidor."""
    supabase_url, supabase_key, _ = get_config()
    if not supabase_url or not supabase_key or "pega_aqui" in supabase_key:
        raise RuntimeError(
            "Falta configurar SUPABASE_SERVICE_ROLE_KEY en el archivo .env"
        )
    query = urllib.parse.urlencode(params or [], safe=".,*()")
    url = f"{supabase_url}/rest/v1/{resource}"
    if query:
        url = f"{url}?{query}"

    headers = {
        "apikey": supabase_key,
        "Authorization": f"Bearer {supabase_key}",
        "Accept": "application/json",
    }
    if count_exact:
        headers["Prefer"] = "count=exact"

    req = urllib.request.Request(url, headers=headers, method="GET")
    with urllib.request.urlopen(req, timeout=30) as resp:
        data = json.loads(resp.read().decode("utf-8"))
        content_range = resp.headers.get("Content-Range", "")
        total = None
        if "/" in content_range:
            tail = content_range.split("/")[-1]
            if tail.isdigit():
                total = int(tail)
        return data, total


def split_vals(qs: dict[str, list[str]], key: str) -> list[str]:
    """Extrae múltiples valores (repetidos o separados por coma) de un parámetro."""
    out: list[str] = []
    for raw in qs.get(key) or []:
        for part in raw.split(","):
            val = part.strip()
            if val and val not in out:
                out.append(val)
    return out


def quote_in(vals: list[str], numeric: bool = False) -> str:
    if numeric:
        return f"in.({','.join(vals)})"
    escaped = [f'"{v.replace(chr(34), "")}"' for v in vals]
    return f"in.({','.join(escaped)})"


def build_detail_filters(qs: dict[str, list[str]]) -> list[tuple[str, str]]:
    """Convierte parámetros HTTP (simples o múltiples) en filtros PostgREST."""
    params: list[tuple[str, str]] = []
    and_clauses: list[str] = []

    for field, is_num in (
        ("status", False),
        ("tipo_des", False),
        ("repro", False),
        ("et", False),
        ("dia_de_carga", False),
        ("planilla", True),
        ("picking_fecha_pk", False),
    ):
        vals = split_vals(qs, field)
        if len(vals) == 1:
            params.append((field, f"eq.{vals[0]}"))
        elif len(vals) > 1:
            params.append((field, quote_in(vals, numeric=is_num)))

    meses = [m for m in split_vals(qs, "mes") if len(m) == 7 and "-" in m]
    if meses:
        mes_parts = []
        for ym in meses:
            y, m = ym.split("-")
            last_day = calendar.monthrange(int(y), int(m))[1]
            mes_parts.append(f"and(dia_de_carga.gte.{y}-{m}-01,dia_de_carga.lte.{y}-{m}-{last_day:02d})")
        if len(mes_parts) == 1:
            and_clauses.append(mes_parts[0])
        else:
            and_clauses.append(f"or({','.join(mes_parts)})")

    placas = split_vals(qs, "ruta_placa")
    if placas:
        has_null = "PENDIENTE" in placas
        real_placas = [p for p in placas if p != "PENDIENTE"]
        if has_null and not real_placas:
            params.append(("ruta_placa", "is.null"))
        elif real_placas and not has_null:
            params.append(("ruta_placa", f"eq.{real_placas[0]}" if len(real_placas) == 1 else quote_in(real_placas)))
        else:
            and_clauses.append(f"or(ruta_placa.is.null,ruta_placa.{quote_in(real_placas)})")

    pickings = split_vals(qs, "picking_pk")
    if pickings:
        has_null = "POR ASIGNAR" in pickings
        real_pks = [p for p in pickings if p != "POR ASIGNAR"]
        if has_null and not real_pks:
            params.append(("picking_pk", "is.null"))
        elif real_pks and not has_null:
            params.append(("picking_pk", f"eq.{real_pks[0]}" if len(real_pks) == 1 else quote_in(real_pks)))
        else:
            and_clauses.append(f"or(picking_pk.is.null,picking_pk.{quote_in(real_pks)})")

    search = (qs.get("q") or [""])[0].strip()
    if search:
        and_clauses.append(f"or(cliente.ilike.*{search}*,factura_preimpresa.ilike.*{search}*)")

    if and_clauses:
        params.append(("and", f"({','.join(and_clauses)})"))

    return params


def fetch_all_filtered(filters: list[tuple[str, str]], select_cols: str) -> list[dict]:
    rows: list[dict] = []
    for offset in range(0, 10000, 1000):
        batch, _ = supabase_get(
            "v_pedidos_completo",
            [*filters, ("select", select_cols), ("limit", "1000"), ("offset", str(offset))],
        )
        rows.extend(batch)
        if len(batch) < 1000:
            break
    return rows


class DashboardHandler(SimpleHTTPRequestHandler):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, directory=str(PUBLIC_DIR), **kwargs)

    def send_json(self, payload: dict, status: int = 200):
        body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        parsed = urllib.parse.urlparse(self.path)
        qs = urllib.parse.parse_qs(parsed.query)

        if parsed.path == "/api/filtros":
            try:
                rows = fetch_all_filtered([], "dia_de_carga,et,planilla,picking_fecha_pk,picking_pk,ruta_placa")
                meses = sorted({r["dia_de_carga"][:7] for r in rows if r.get("dia_de_carga")}, reverse=True)
                dias = sorted({r["dia_de_carga"] for r in rows if r.get("dia_de_carga")})
                ets = sorted({r["et"] for r in rows if r.get("et")})
                planillas = sorted({str(r["planilla"]) for r in rows if r.get("planilla")})
                fechas_pk = sorted({r["picking_fecha_pk"] for r in rows if r.get("picking_fecha_pk")}, reverse=True)
                pickings = sorted({r["picking_pk"] for r in rows if r.get("picking_pk")})
                if any(not r.get("picking_pk") for r in rows):
                    pickings.insert(0, "POR ASIGNAR")
                placas = sorted({r["ruta_placa"] for r in rows if r.get("ruta_placa")})
                if any(not r.get("ruta_placa") for r in rows):
                    placas.insert(0, "PENDIENTE")

                self.send_json(
                    {
                        "meses": meses,
                        "dias": dias,
                        "ets": ets,
                        "planillas": planillas,
                        "fechas_pk": fechas_pk,
                        "pickings": pickings,
                        "placas": placas,
                    }
                )
            except (RuntimeError, urllib.error.HTTPError, urllib.error.URLError) as exc:
                self.send_json({"error": str(exc)}, status=500)
            return

        if parsed.path == "/api/resumen":
            try:
                filters = build_detail_filters(qs)
                if not filters:
                    status_tipo, _ = supabase_get("v_resumen_status_tipo")
                else:
                    rows = fetch_all_filtered(filters, "status,tipo_des,cantidad,peso,cubicaje")
                    grouped: dict[tuple[str, str], dict] = defaultdict(
                        lambda: {"total_pedidos": 0, "total_cajas": 0, "total_peso": 0.0, "total_volumen": 0.0}
                    )
                    for r in rows:
                        key = (r.get("status") or "", r.get("tipo_des") or "")
                        g = grouped[key]
                        g["total_pedidos"] += 1
                        g["total_cajas"] += int(r.get("cantidad") or 0)
                        g["total_peso"] += float(r.get("peso") or 0)
                        g["total_volumen"] += float(r.get("cubicaje") or 0)

                    status_tipo = [
                        {
                            "status": k[0],
                            "tipo_des": k[1],
                            "total_pedidos": v["total_pedidos"],
                            "total_cajas": v["total_cajas"],
                            "total_peso": round(v["total_peso"], 3),
                            "total_volumen": round(v["total_volumen"], 5),
                        }
                        for k, v in sorted(grouped.items())
                    ]
                self.send_json({"status_tipo": status_tipo})
            except (RuntimeError, urllib.error.HTTPError, urllib.error.URLError) as exc:
                self.send_json({"error": str(exc)}, status=500)
            return

        if parsed.path == "/api/detalle":
            try:
                filters = build_detail_filters(qs)
                limit = min(int((qs.get("limit") or ["100"])[0]), 500)
                offset = max(int((qs.get("offset") or ["0"])[0]), 0)

                page_params = [
                    *filters,
                    ("select", "id,status,tipo_des,repro,et,dia_de_carga,planilla,cliente,factura_sap,factura_preimpresa,ruta_placa,ruta_hora,picking_pk,picking_fecha_pk,cantidad,peso,cubicaje"),
                    ("order", "dia_de_carga.desc,planilla.asc,id.asc"),
                    ("limit", str(limit)),
                    ("offset", str(offset)),
                ]
                rows, total = supabase_get("v_pedidos_completo", page_params, count_exact=True)

                agg_rows = fetch_all_filtered(filters, "cantidad,peso,cubicaje")
                sum_cajas = sum(int(i.get("cantidad") or 0) for i in agg_rows)
                sum_peso = sum(float(i.get("peso") or 0) for i in agg_rows)
                sum_volumen = sum(float(i.get("cubicaje") or 0) for i in agg_rows)

                self.send_json(
                    {
                        "rows": rows,
                        "total": total if total is not None else len(rows),
                        "totals": {
                            "cajas": sum_cajas,
                            "peso": round(sum_peso, 3),
                            "volumen": round(sum_volumen, 5),
                        },
                    }
                )
            except (RuntimeError, urllib.error.HTTPError, urllib.error.URLError) as exc:
                self.send_json({"error": str(exc)}, status=500)
            return

        super().do_GET()


if __name__ == "__main__":
    _, _, port = get_config()
    server = ThreadingHTTPServer(("127.0.0.1", port), DashboardHandler)
    print(f"Dashboard disponible en http://127.0.0.1:{port}")
    server.serve_forever()
