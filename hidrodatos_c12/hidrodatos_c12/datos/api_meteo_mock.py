"""
API simulada de la Red Meteorológica Nacional (fuente S4 del caso HidroDatos, Curso 12).
Solo usa la biblioteca estándar de Python 3.8+.

    python api_meteo_mock.py                  # http://localhost:8100
    python api_meteo_mock.py --puerto 8100 --limite-minuto 30

Autenticación: encabezado  X-API-Key: demo-curso12-2026   (clave de práctica, no es secreta)

Endpoints
  GET /v1/salud                                   (sin clave)
  GET /v1/estaciones
  GET /v1/estaciones/{codigo}
  GET /v1/lecturas?codigo_estacion=&desde=&hasta=&pagina=1&limite=500   (fechas en UTC, ISO 8601)

Respuestas de error: 400 parámetro inválido · 401 sin clave · 403 clave inválida · 404 no existe
                     429 demasiadas solicitudes (encabezado Retry-After) · 503 en modo --modo intermitente
"""
import argparse, json, math, os, random, time
from collections import deque
from datetime import datetime, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlparse

CLAVES = {"demo-curso12-2026"}
AQUI = os.path.dirname(os.path.abspath(__file__))
DATOS = json.load(open(os.path.join(AQUI, "datos_api_meteo.json"), encoding="utf-8"))
EST = {e["codigo"]: e for e in DATOS["estaciones"]}
LECT = DATOS["lecturas"]
VENTANA = {}


def parse_fecha(v):
    v = v.replace("Z", "+00:00")
    d = datetime.fromisoformat(v)
    return d if d.tzinfo else d.replace(tzinfo=timezone.utc)


class H(BaseHTTPRequestHandler):
    server_version = "RedMeteoSimulada/1.0"

    def _json(self, code, obj, extra=None):
        b = json.dumps(obj, ensure_ascii=False).encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(b)))
        for k, v in (extra or {}).items():
            self.send_header(k, str(v))
        self.end_headers()
        self.wfile.write(b)

    def _error(self, code, msg, extra=None):
        self._json(code, {"error": {"codigo": code, "mensaje": msg}}, extra)

    def do_GET(self):
        u = urlparse(self.path)
        q = {k: v[-1] for k, v in parse_qs(u.query).items()}
        ruta = u.path.rstrip("/")
        if ruta == "/v1/salud":
            return self._json(200, {"estado": "ok", "hora_utc": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")})
        clave = self.headers.get("X-API-Key")
        if not clave:
            return self._error(401, "Falta el encabezado X-API-Key")
        if clave not in CLAVES:
            return self._error(403, "Clave de API inválida")
        ahora = time.time()
        v = VENTANA.setdefault(clave, deque())
        while v and ahora - v[0] > 60:
            v.popleft()
        if len(v) >= self.server.limite:
            espera = int(60 - (ahora - v[0])) + 1
            return self._error(429, f"Límite de {self.server.limite} solicitudes por minuto superado", {"Retry-After": espera})
        v.append(ahora)
        if self.server.modo == "intermitente" and random.random() < 0.3:
            return self._error(503, "Servicio temporalmente no disponible", {"Retry-After": 2})
        if ruta == "/v1/estaciones":
            return self._json(200, {"total_registros": len(EST), "datos": list(EST.values())})
        if ruta.startswith("/v1/estaciones/"):
            c = ruta.split("/")[-1]
            return self._json(200, EST[c]) if c in EST else self._error(404, f"La estación {c} no existe")
        if ruta == "/v1/lecturas":
            try:
                pagina = int(q.get("pagina", 1)); limite = int(q.get("limite", 500))
                if pagina < 1 or not 1 <= limite <= 1000:
                    raise ValueError
                desde = parse_fecha(q["desde"]) if "desde" in q else None
                hasta = parse_fecha(q["hasta"]) if "hasta" in q else None
            except (ValueError, KeyError):
                return self._error(400, "Parámetros inválidos: pagina ≥ 1, 1 ≤ limite ≤ 1000, fechas ISO 8601")
            cod = q.get("codigo_estacion")
            if cod and cod not in EST:
                return self._error(404, f"La estación {cod} no existe")
            filas = [r for r in LECT if (not cod or r["codigo_estacion"] == cod)
                     and (not desde or parse_fecha(r["fecha_utc"]) > desde) and (not hasta or parse_fecha(r["fecha_utc"]) <= hasta)]
            tp = max(1, math.ceil(len(filas) / limite))
            return self._json(200, {"pagina": pagina, "limite": limite, "total_registros": len(filas), "total_paginas": tp,
                                    "datos": filas[(pagina - 1) * limite: pagina * limite]})
        return self._error(404, "Recurso no encontrado")

    def log_message(self, fmt, *args):
        print(f"{self.address_string()} · {fmt % args}")


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description="API simulada de la red meteorológica (S4)")
    ap.add_argument("--puerto", type=int, default=8100)
    ap.add_argument("--limite-minuto", type=int, default=30)
    ap.add_argument("--modo", choices=["normal", "intermitente"], default="normal")
    a = ap.parse_args()
    srv = ThreadingHTTPServer(("0.0.0.0", a.puerto), H)
    srv.limite, srv.modo = a.limite_minuto, a.modo
    print(f"API meteorológica simulada en http://localhost:{a.puerto}/v1  · clave de práctica: demo-curso12-2026 · modo {a.modo}")
    srv.serve_forever()
