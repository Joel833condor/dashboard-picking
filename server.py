"""Servidor web local para el Dashboard de Picking y Despacho."""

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


ENV = {**load_env(BASE_DIR / ".env"), **os.environ}
SUPABASE_URL = ENV.get("SUPABASE_URL", "").rstrip("/")
SUPABASE_KEY = ENV.get("SUPABASE_SERVICE_ROLE_KEY", "")
PORT = int(ENV.get("PORT", "8080"))


def supabase_get(resource: str, params: dict[str, str] | None = None, count_exact: bool = False):
    """Consulta la REST API de Supabase usando la llave de servidor."""
    if not SUPABASE_URL or not SUPABASE_KEY or "pega_aqui" in SUPABASE_KEY:
        raise RuntimeError(
            "Falta configurar SUPABASE_SERVICE_ROLE_KEY en el archivo .env"
        )
    query = urllib.parse.urlencode(params or {}, safe=".,*()")
    url = f"{SUPABASE_URL}/rest/v1/{resource}"
    if query:
        url = f"{url}?{query}"

    headers = {
        "apikey": SUPABASE_KEY,
        "Authorization": f"Bearer {SUPABASE_KEY}",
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


def build_filters(qs: dict[str, list[str]]) -> dict[str, str]:
    """Convierte parámetros HTTP en filtros PostgREST."""
    params: dict[str, str] = {}
    for field in ("status", "tipo_des", "et", "dia_de_carga", "planilla"):
        val = (qs.get(field) or [""])[0].strip()
        if val:
            params[field] = f"eq.{val}"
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

        if parsed.path == "/api/resumen":
            try:
                filters = build_filters(qs)
                status_tipo, _ = supabase_get(
                    "v_resumen_status_tipo",
                    {k: v for k, v in filters.items() if k in ("status", "tipo_des")},
                )
                et_fecha, _ = supabase_get(
                    "v_resumen_et_fecha",
                    {
                        **{k: v for k, v in filters.items() if k in ("status", "tipo_des", "et", "dia_de_carga")},
                        "limit": "1000",
                    },
                )
                planilla, _ = supabase_get(
                    "v_resumen_planilla",
                    {**filters, "limit": "1000"},
                )
                self.send_json(
                    {
                        "status_tipo": status_tipo,
                        "et_fecha": et_fecha,
                        "planilla": planilla,
                    }
                )
            except (RuntimeError, urllib.error.HTTPError, urllib.error.URLError) as exc:
                self.send_json({"error": str(exc)}, status=500)
            return

        if parsed.path == "/api/detalle":
            try:
                filters = build_filters(qs)
                limit = min(int((qs.get("limit") or ["50"])[0]), 500)
                offset = max(int((qs.get("offset") or ["0"])[0]), 0)
                search = (qs.get("q") or [""])[0].strip()

                params = {
                    **filters,
                    "select": "id,status,tipo_des,et,dia_de_carga,planilla,cliente,factura_sap,factura_preimpresa,ruta_placa,ruta_hora,picking_pk,cantidad,peso,cubicaje",
                    "order": "dia_de_carga.desc,planilla.asc,id.asc",
                    "limit": str(limit),
                    "offset": str(offset),
                }
                if search:
                    params["or"] = f"(cliente.ilike.*{search}*,factura_preimpresa.ilike.*{search}*)"

                rows, total = supabase_get("v_pedidos_completo", params, count_exact=True)
                self.send_json({"rows": rows, "total": total if total is not None else len(rows)})
            except (RuntimeError, urllib.error.HTTPError, urllib.error.URLError) as exc:
                self.send_json({"error": str(exc)}, status=500)
            return

        super().do_GET()


if __name__ == "__main__":
    server = ThreadingHTTPServer(("127.0.0.1", PORT), DashboardHandler)
    print(f"Dashboard disponible en http://127.0.0.1:{PORT}")
    server.serve_forever()
