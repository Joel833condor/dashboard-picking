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
ALLOWED_TABLES = {"tabla_ruta", "tabla_picking", "tabla_pedidos"}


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


def supabase_request(
    method: str,
    resource: str,
    params: list[tuple[str, str]] | None = None,
    payload: object | None = None,
    extra_headers: dict[str, str] | None = None,
):
    """Ejecuta una petición REST contra Supabase usando la llave de servidor."""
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
        **(extra_headers or {}),
    }
    data_bytes = None
    if payload is not None:
        headers["Content-Type"] = "application/json"
        data_bytes = json.dumps(payload, ensure_ascii=False).encode("utf-8")

    req = urllib.request.Request(url, data=data_bytes, headers=headers, method=method)
    with urllib.request.urlopen(req, timeout=30) as resp:
        raw = resp.read().decode("utf-8")
        data = json.loads(raw) if raw else []
        content_range = resp.headers.get("Content-Range", "")
        total = None
        if "/" in content_range:
            tail = content_range.split("/")[-1]
            if tail.isdigit():
                total = int(tail)
        return data, total


def supabase_get(resource: str, params: list[tuple[str, str]] | None = None, count_exact: bool = False):
    extra = {"Prefer": "count=exact"} if count_exact else None
    return supabase_request("GET", resource, params=params, extra_headers=extra)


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


def row_matches_filters(row: dict, active: dict[str, list[str]], search: str, exclude_key: str) -> bool:
    """Evalúa en memoria si una fila cumple todos los filtros activos excepto exclude_key."""
    if exclude_key != "mes" and active["mes"]:
        dia = row.get("dia_de_carga") or ""
        if dia[:7] not in active["mes"]:
            return False

    for field in ("status", "tipo_des", "repro", "et", "dia_de_carga", "picking_fecha_pk"):
        if exclude_key != field and active[field]:
            if (row.get(field) or "") not in active[field]:
                return False

    if exclude_key != "planilla" and active["planilla"]:
        if str(row.get("planilla") or "") not in active["planilla"]:
            return False

    if exclude_key != "picking_pk" and active["picking_pk"]:
        pk_val = row.get("picking_pk") or "POR ASIGNAR"
        if pk_val not in active["picking_pk"]:
            return False

    if exclude_key != "ruta_placa" and active["ruta_placa"]:
        placa_val = row.get("ruta_placa") or "PENDIENTE"
        if placa_val not in active["ruta_placa"]:
            return False

    if search:
        s = search.lower()
        cli = (row.get("cliente") or "").lower()
        fac = (row.get("factura_preimpresa") or "").lower()
        if s not in cli and s not in fac:
            return False

    return True


class DashboardHandler(SimpleHTTPRequestHandler):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, directory=str(PUBLIC_DIR), **kwargs)

    def end_headers(self):
        if self.path == "/" or self.path.endswith((".html", ".js")) or ".js?" in self.path:
            self.send_header("Cache-Control", "no-store, no-cache, must-revalidate")
        super().end_headers()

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
                rows = fetch_all_filtered(
                    [],
                    "status,repro,tipo_des,dia_de_carga,et,planilla,picking_fecha_pk,picking_pk,ruta_placa,cliente,factura_preimpresa",
                )
                filter_keys = (
                    "mes",
                    "status",
                    "repro",
                    "tipo_des",
                    "dia_de_carga",
                    "et",
                    "planilla",
                    "picking_fecha_pk",
                    "picking_pk",
                    "ruta_placa",
                )
                active = {k: split_vals(qs, k) for k in filter_keys}
                search = (qs.get("q") or [""])[0].strip()

                def subset(exclude_key: str) -> list[dict]:
                    return [r for r in rows if row_matches_filters(r, active, search, exclude_key)]

                meses = sorted({r["dia_de_carga"][:7] for r in subset("mes") if r.get("dia_de_carga")}, reverse=True)
                statuses = sorted({r["status"] for r in subset("status") if r.get("status")})
                repros = sorted({r["repro"] for r in subset("repro") if r.get("repro")})
                tipos = sorted({r["tipo_des"] for r in subset("tipo_des") if r.get("tipo_des")})
                dias = sorted({r["dia_de_carga"] for r in subset("dia_de_carga") if r.get("dia_de_carga")})
                ets = sorted({r["et"] for r in subset("et") if r.get("et")})
                planillas = sorted({str(r["planilla"]) for r in subset("planilla") if r.get("planilla")})
                fechas_pk = sorted({r["picking_fecha_pk"] for r in subset("picking_fecha_pk") if r.get("picking_fecha_pk")}, reverse=True)

                pk_sub = subset("picking_pk")
                pickings = sorted({r["picking_pk"] for r in pk_sub if r.get("picking_pk")})
                if any(not r.get("picking_pk") for r in pk_sub):
                    pickings.insert(0, "POR ASIGNAR")

                placa_sub = subset("ruta_placa")
                placas = sorted({r["ruta_placa"] for r in placa_sub if r.get("ruta_placa")})
                if any(not r.get("ruta_placa") for r in placa_sub):
                    placas.insert(0, "PENDIENTE")

                self.send_json(
                    {
                        "meses": meses,
                        "statuses": statuses,
                        "repros": repros,
                        "tipos": tipos,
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

    def do_POST(self):
        parsed = urllib.parse.urlparse(self.path)
        if not parsed.path.startswith("/api/tabla/"):
            self.send_json({"error": "Ruta no encontrada"}, status=404)
            return

        table = parsed.path.removeprefix("/api/tabla/").strip()
        if table not in ALLOWED_TABLES:
            self.send_json({"error": f"Tabla no permitida: {table}"}, status=400)
            return

        try:
            length = int(self.headers.get("Content-Length", "0"))
            body = json.loads(self.rfile.read(length).decode("utf-8"))
            rows = body.get("rows") if isinstance(body, dict) else None
            if not isinstance(rows, list) or not rows:
                self.send_json({"error": "Se requiere una lista 'rows' no vacía"}, status=400)
                return

            extra_headers = {"Prefer": "return=representation"}
            params: list[tuple[str, str]] = []
            if table in ("tabla_ruta", "tabla_picking"):
                extra_headers["Prefer"] = "resolution=merge-duplicates,return=representation"
                params.append(("on_conflict", "emb"))

            inserted_total = 0
            for i in range(0, len(rows), 500):
                batch = rows[i : i + 500]
                res, _ = supabase_request("POST", table, params=params, payload=batch, extra_headers=extra_headers)
                inserted_total += len(res) if isinstance(res, list) else len(batch)

            self.send_json({"ok": True, "table": table, "inserted": inserted_total})
        except urllib.error.HTTPError as exc:
            err_body = exc.read().decode("utf-8", errors="replace")
            self.send_json({"error": f"Supabase HTTP {exc.code}: {err_body}"}, status=exc.code)
        except (RuntimeError, ValueError, urllib.error.URLError) as exc:
            self.send_json({"error": str(exc)}, status=500)


if __name__ == "__main__":
    _, _, port = get_config()
    server = ThreadingHTTPServer(("127.0.0.1", port), DashboardHandler)
    print(f"Dashboard disponible en http://127.0.0.1:{port}")
    server.serve_forever()
