"""
Servicio OGC API – Features simulado con las zonas de protección ambiental (fuente S5, Curso 12).
Implementa lo esencial de la Parte 1 (Core) con GeoJSON. Solo usa la biblioteca estándar de Python.

    python ogcapi_zonas_mock.py              # http://localhost:8200

  GET /                                         página de inicio (landing page)
  GET /conformance                              clases de conformidad
  GET /collections                              colecciones disponibles
  GET /collections/zonas_proteccion             descripción de la colección (extensión, CRS)
  GET /collections/zonas_proteccion/items?bbox=minlon,minlat,maxlon,maxlat&limit=10&offset=0&category=Wetland
  GET /collections/zonas_proteccion/items/{id}

Las coordenadas están en CRS84 (longitud, latitud en WGS84), como exige el estándar.
"""
import argparse, json, os
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlparse

AQUI = os.path.dirname(os.path.abspath(__file__))
FC = json.load(open(os.path.join(AQUI, "zonas_proteccion.geojson"), encoding="utf-8"))
COL = "zonas_proteccion"
CRS84 = "http://www.opengis.net/def/crs/OGC/1.3/CRS84"


def bbox_de(f):
    xs = [p[0] for p in f["geometry"]["coordinates"][0]]; ys = [p[1] for p in f["geometry"]["coordinates"][0]]
    return min(xs), min(ys), max(xs), max(ys)


EXT = [min(bbox_de(f)[0] for f in FC["features"]), min(bbox_de(f)[1] for f in FC["features"]),
       max(bbox_de(f)[2] for f in FC["features"]), max(bbox_de(f)[3] for f in FC["features"])]


class H(BaseHTTPRequestHandler):
    def _send(self, code, obj, tipo="application/json"):
        b = json.dumps(obj, ensure_ascii=False).encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", tipo + "; charset=utf-8")
        self.send_header("Content-Length", str(len(b)))
        self.send_header("Access-Control-Allow-Origin", "*")
        self.end_headers(); self.wfile.write(b)

    def do_GET(self):
        u = urlparse(self.path); q = {k: v[-1] for k, v in parse_qs(u.query).items()}
        base = f"http://{self.headers.get('Host', 'localhost:8200')}"
        p = u.path.rstrip("/") or "/"
        col = {"id": COL, "title": "Zonas de protección ambiental", "description": "Fuente S5 del caso HidroDatos (datos ficticios)",
               "extent": {"spatial": {"bbox": [EXT], "crs": CRS84}}, "crs": [CRS84], "itemType": "feature",
               "links": [{"href": f"{base}/collections/{COL}/items", "rel": "items", "type": "application/geo+json", "title": "Elementos"}]}
        if p == "/":
            return self._send(200, {"title": "OGC API – Features simulado · HidroDatos", "links": [
                {"href": f"{base}/", "rel": "self", "type": "application/json"},
                {"href": f"{base}/conformance", "rel": "conformance", "type": "application/json"},
                {"href": f"{base}/collections", "rel": "data", "type": "application/json"}]})
        if p == "/conformance":
            return self._send(200, {"conformsTo": ["http://www.opengis.net/spec/ogcapi-features-1/1.0/conf/core",
                                                   "http://www.opengis.net/spec/ogcapi-features-1/1.0/conf/geojson"]})
        if p == "/collections":
            return self._send(200, {"collections": [col], "links": [{"href": f"{base}/collections", "rel": "self"}]})
        if p == f"/collections/{COL}":
            return self._send(200, col)
        if p == f"/collections/{COL}/items":
            try:
                limit = min(int(q.get("limit", 10)), 100); offset = int(q.get("offset", 0))
                bb = [float(v) for v in q["bbox"].split(",")] if "bbox" in q else None
                if bb and len(bb) != 4:
                    raise ValueError
            except ValueError:
                return self._send(400, {"code": "InvalidParameterValue", "description": "bbox=minlon,minlat,maxlon,maxlat; limit y offset enteros"})
            fs = FC["features"]
            if bb:
                fs = [f for f in fs if not (bbox_de(f)[0] > bb[2] or bbox_de(f)[2] < bb[0] or bbox_de(f)[1] > bb[3] or bbox_de(f)[3] < bb[1])]
            for campo in ("category", "zone_id"):
                if campo in q:
                    fs = [f for f in fs if f["properties"][campo] == q[campo]]
            pag = fs[offset: offset + limit]
            links = [{"href": f"{base}{self.path}", "rel": "self", "type": "application/geo+json"}]
            if offset + limit < len(fs):
                sig = {**q, "offset": offset + limit, "limit": limit}
                links.append({"href": f"{base}{u.path}?" + "&".join(f"{k}={v}" for k, v in sig.items()), "rel": "next", "type": "application/geo+json"})
            return self._send(200, {"type": "FeatureCollection", "numberMatched": len(fs), "numberReturned": len(pag),
                                    "features": pag, "links": links}, "application/geo+json")
        if p.startswith(f"/collections/{COL}/items/"):
            fid = p.split("/")[-1]
            f = next((f for f in FC["features"] if f["id"] == fid), None)
            return self._send(200, f, "application/geo+json") if f else self._send(404, {"code": "NotFound", "description": f"{fid} no existe"})
        return self._send(404, {"code": "NotFound", "description": "Recurso no encontrado"})

    def log_message(self, fmt, *args):
        print(f"{self.address_string()} · {fmt % args}")


if __name__ == "__main__":
    ap = argparse.ArgumentParser(); ap.add_argument("--puerto", type=int, default=8200)
    a = ap.parse_args()
    print(f"OGC API – Features simulado en http://localhost:{a.puerto}/collections/{COL}/items")
    ThreadingHTTPServer(("0.0.0.0", a.puerto), H).serve_forever()
