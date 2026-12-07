"""Servidor web local para el Dashboard de Picking y Despacho."""

import calendar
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


def build_detail_filters(qs: dict[str, list[str]]) -> list[tuple[str, str]]:
    """Convierte parámetros HTTP en filtros PostgREST para v_pedidos_completo."""
    params: list[tuple[str, str]] = []
    for field in ("status", "tipo_des", "repro", "et", "dia_de_carga", "planilla", "picking_fecha_pk"):
        val = (qs.get(field) or [""])[0].strip()
        if val:
            params.append((field, f"eq.{val}"))

    mes = (qs.get("mes") or [""])[0].strip()
    if mes and len(mes) == 7 and "-" in mes:
        y, m = mes.split("-")
        last_day = calendar.monthrange(int(y), int(m))[1]
        params.append(("dia_de_carga", f"gte.{y}-{m}-01"))
        params.append(("dia_de_carga", f"lte.{y}-{m}-{last_day:02d}"))

    placa = (qs.get("ruta_placa") or [""])[0].strip()
    if placa == "PENDIENTE":
        params.append(("ruta_placa", "is.null"))
    elif placa:
        params.append(("ruta_placa", f"eq.{placa}"))

    picking = (qs.get("picking_pk") or [""])[0].strip()
    if picking == "POR ASIGNAR":
        params.append(("picking_pk", "is.null"))
    elif picking:
        params.append(("picking_pk", f"eq.{picking}"))

    search = (qs.get("q") or [""])[0].strip()
    if search:
        params.append(("or", f"(cliente.ilike.*{search}*,factura_preimpresa.ilike.*{search}*)"))

    return params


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
                rows: list[dict] = []
                for offset in range(0, 10000, 1000):
                    batch, _ = supabase_get(
                        "v_pedidos_completo",
                        [
                            ("select", "dia_de_carga,et,planilla,picking_fecha_pk,picking_pk,ruta_placa"),
                            ("limit", "1000"),
                            ("offset", str(offset)),
                        ],
                    )
                    rows.extend(batch)
                    if len(batch) < 1000:
                        break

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
                status_tipo, _ = supabase_get("v_resumen_status_tipo")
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

                # Calcular totales reales del conjunto filtrado
                sum_cajas = 0
                sum_peso = 0.0
                sum_volumen = 0.0
                for agg_offset in range(0, 10000, 1000):
                    agg_batch, _ = supabase_get(
                        "v_pedidos_completo",
                        [
                            *filters,
                            ("select", "cantidad,peso,cubicaje"),
                            ("limit", "1000"),
                            ("offset", str(agg_offset)),
                        ],
                    )
                    for item in agg_batch:
                        sum_cajas += int(item.get("cantidad") or 0)
                        sum_peso += float(item.get("peso") or 0)
                        sum_volumen += float(item.get("cubicaje") or 0)
                    if len(agg_batch) < 1000:
                        break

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
