"""
API HidroDatos 1.0 · lluvia diaria por subcuenca + servicio OGC API – Features de estaciones y subcuencas.

    export PG_URL=postgresql+psycopg2://usuario@host:5432/hidrodatos
    export HD_API_KEYS="operaciones:clave-larga-1,planificacion:clave-larga-2"   # consumidor:clave
    uvicorn api.api:app --port 8300            # documentación interactiva en /docs

/v1/...   API REST con clave (encabezado X-API-Key), límite por minuto y bitácora de accesos.
/ogc/...  OGC API – Features Part 1 (Core + GeoJSON), CRS84. Solo capas no sensibles: estaciones,
          subcuencas y zonas de protección. Los activos (infraestructura crítica) NO se publican.
"""
import json
import os
import time
from collections import defaultdict, deque
from datetime import date, datetime
from pathlib import Path
from typing import List, Optional
from zoneinfo import ZoneInfo

from fastapi import Depends, FastAPI, Header, HTTPException, Query, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from pydantic import BaseModel
from sqlalchemy import create_engine, text

PG_URL = os.environ["PG_URL"]
eng = create_engine(PG_URL, pool_pre_ping=True, future=True)
LIMITE_MINUTO = int(os.environ.get("HD_LIMITE_MINUTO", "60"))
FECHA_MIN = date(2020, 1, 1)
MAX_DIAS = 366
BITACORA = Path(os.environ.get("HD_BITACORA", Path(__file__).resolve().parents[1] / "salidas" / "accesos.log"))
CRS84 = "http://www.opengis.net/def/crs/OGC/1.3/CRS84"
ZONA = ZoneInfo("America/Panama")   # nunca el reloj del servidor: en la nube suele estar en UTC


def hoy() -> date:
    return datetime.now(ZONA).date()


def _claves():
    """HD_API_KEYS = 'consumidor:clave,consumidor2:clave2' → {clave: consumidor}"""
    pares = [p.split(":", 1) for p in os.environ.get("HD_API_KEYS", "").split(",") if ":" in p]
    return {clave.strip(): cons.strip() for cons, clave in pares}


app = FastAPI(
    title="API HidroDatos", version="1.0",
    description="Lluvia diaria por subcuenca y estaciones de HidroDatos. Autenticación con X-API-Key. "
                "El servicio /ogc implementa OGC API – Features (Core, GeoJSON) en CRS84.",
    contact={"name": "Equipo de datos HidroDatos", "email": "datos@hidrodatos.example"},
)


# ----------------------------------------------------------------------------- errores uniformes
def _err(codigo, mensaje, extra=None):
    return JSONResponse({"error": {"codigo": codigo, "mensaje": mensaje}}, status_code=codigo, headers=extra)


@app.exception_handler(HTTPException)
async def http_error(_, exc: HTTPException):
    return _err(exc.status_code, exc.detail, getattr(exc, "headers", None))


@app.exception_handler(RequestValidationError)
async def validacion_error(_, exc: RequestValidationError):
    campos = ", ".join(".".join(str(x) for x in e["loc"][1:]) for e in exc.errors())
    return _err(400, f"Parámetros inválidos: {campos}. Fechas en formato AAAA-MM-DD.")


# ----------------------------------------------------------------------------- bitácora de accesos
@app.middleware("http")
async def bitacora(request: Request, call_next):
    t = time.perf_counter()
    resp = await call_next(request)
    clave = request.headers.get("X-API-Key")
    registro = {"ts": datetime.now().isoformat(timespec="seconds"), "consumidor": _claves().get(clave, "anonimo" if not clave else "clave_invalida"),
                "metodo": request.method, "ruta": request.url.path, "estado": resp.status_code,
                "ms": round((time.perf_counter() - t) * 1000, 1)}
    try:
        BITACORA.parent.mkdir(exist_ok=True)
        with BITACORA.open("a", encoding="utf-8") as f:
            f.write(json.dumps(registro, ensure_ascii=False) + "\n")
    except OSError:
        pass
    return resp


# ----------------------------------------------------------------------------- seguridad
VENTANAS = defaultdict(deque)


def consumidor(x_api_key: Optional[str] = Header(None, description="Clave de API del consumidor")):
    if not x_api_key:
        raise HTTPException(401, "Falta el encabezado X-API-Key")
    cons = _claves().get(x_api_key)
    if not cons:
        raise HTTPException(403, "Clave de API inválida")
    ahora, v = time.time(), VENTANAS[x_api_key]
    while v and ahora - v[0] > 60:
        v.popleft()
    if len(v) >= LIMITE_MINUTO:
        raise HTTPException(429, f"Límite de {LIMITE_MINUTO} solicitudes por minuto superado",
                            headers={"Retry-After": str(int(60 - (ahora - v[0])) + 1)})
    v.append(ahora)
    return cons


# ----------------------------------------------------------------------------- modelos
class Estacion(BaseModel):
    id_maestro: str
    codigo_oficial: str
    nombre: str
    subtipo: str
    elevacion_m: float
    activa: bool
    id_subcuenca: Optional[str]
    codigo_s4: Optional[str]
    lon: float
    lat: float


class Subcuenca(BaseModel):
    id_subcuenca: str
    nombre: str
    area_km2: float
    origen: str


class LluviaDiaria(BaseModel):
    fecha: date
    lluvia_acumulada_mm: float
    n_estaciones: int
    completitud_pct: float


class Lectura(BaseModel):
    ts: datetime
    lluvia_mm: Optional[float]
    nivel_m: Optional[float]
    temp_c: Optional[float]
    fuente: str


def _filas(sql, **p):
    with eng.connect() as c:
        return [dict(r) for r in c.execute(text(sql), p).mappings().all()]


def _rango(desde: date, hasta: date):
    if desde > hasta:
        raise HTTPException(400, "Fechas fuera de rango: 'desde' es posterior a 'hasta'")
    if desde < FECHA_MIN or hasta > hoy():
        raise HTTPException(400, f"Fechas fuera de rango: datos disponibles desde {FECHA_MIN} hasta hoy")
    if (hasta - desde).days > MAX_DIAS:
        raise HTTPException(400, f"Fechas fuera de rango: máximo {MAX_DIAS} días por consulta")


SQL_EST = """SELECT id_maestro, codigo_oficial, nombre, subtipo, elevacion_m, activa, id_subcuenca, codigo_s4,
                    round(ST_X(ST_Transform(geom, 4326))::numeric, 6)::float AS lon,
                    round(ST_Y(ST_Transform(geom, 4326))::numeric, 6)::float AS lat
               FROM maestro.estacion"""


# ----------------------------------------------------------------------------- /v1 (API REST)
@app.get("/salud", tags=["monitoreo"], summary="Disponibilidad, frescura y calidad del dato (sin clave)")
def salud():
    """Lo que un consumidor revisa antes de usar el dato: si la base responde, hasta qué fecha hay lluvia,
    cuándo se procesó, qué tan completo está el último día y cuántos registros siguen en cuarentena."""
    try:
        with eng.connect() as c:
            g = c.execute(text("""SELECT max(fecha), max(procesado_en),
                       (SELECT round(avg(completitud_pct), 1) FROM gold.lluvia_subcuenca_diaria
                         WHERE fecha = (SELECT max(fecha) FROM gold.lluvia_subcuenca_diaria))
                  FROM gold.lluvia_subcuenca_diaria""")).one()
            v = c.execute(text("SELECT count(*) FILTER (WHERE fallan > 0), count(*) FROM calidad.validaciones")).one()
            q = c.execute(text("SELECT count(*) FROM calidad.cuarentena WHERE estado = 'ABIERTO'")).scalar()
        dias = (hoy() - g[0]).days if g[0] else None
        return {"estado": "ok", "bd": "ok", "ultima_fecha_lluvia": str(g[0]), "dias_de_atraso": dias,
                "procesado_en": str(g[1]), "completitud_ultimo_dia_pct": float(g[2]) if g[2] is not None else None,
                "reglas_con_fallas": f"{v[0]} de {v[1]}", "registros_en_cuarentena": q,
                "hora_panama": datetime.now(ZONA).isoformat(timespec="seconds")}
    except Exception:
        return _err(503, "Base de datos no disponible", {"Retry-After": "30"})


@app.get("/v1/estaciones", response_model=List[Estacion], tags=["estaciones"], summary="Estaciones del maestro")
def estaciones(subcuenca: Optional[str] = Query(None, examples=["SC-03"]), _c: str = Depends(consumidor)):
    sql = SQL_EST + (" WHERE id_subcuenca = :s" if subcuenca else "") + " ORDER BY id_maestro"
    return _filas(sql, s=subcuenca)


@app.get("/v1/estaciones/{id}", response_model=Estacion, tags=["estaciones"], summary="Una estación (ME-###### o EST-###)")
def estacion(id: str, _c: str = Depends(consumidor)):
    f = _filas(SQL_EST + " WHERE id_maestro = :i OR codigo_oficial = :i OR codigo_s4 = :i", i=id.upper())
    if not f:
        raise HTTPException(404, f"La estación {id} no existe")
    return f[0]


@app.get("/v1/estaciones/{id}/lecturas", response_model=List[Lectura], tags=["estaciones"], summary="Lecturas de una estación (hora local)")
def lecturas(id: str, desde: date, hasta: date, pagina: int = Query(1, ge=1), limite: int = Query(500, ge=1, le=1000),
             _c: str = Depends(consumidor)):
    _rango(desde, hasta)
    e = estacion(id, _c)
    return _filas("""SELECT ts, lluvia_mm, nivel_m, temp_c, fuente FROM canonico.lectura
                     WHERE estacion_id = :e AND ts >= :d AND ts < CAST(:h AS date) + 1 ORDER BY ts LIMIT :l OFFSET :o""",
                  e=e["codigo_oficial"], d=desde, h=hasta, l=limite, o=(pagina - 1) * limite)


@app.get("/v1/subcuencas", response_model=List[Subcuenca], tags=["subcuencas"])
def subcuencas(_c: str = Depends(consumidor)):
    return _filas("SELECT id_subcuenca, nombre, area_km2, origen FROM gold.subcuencas ORDER BY 1")


@app.get("/v1/subcuencas/{id}/lluvia", response_model=List[LluviaDiaria], tags=["subcuencas"],
         summary="Lluvia acumulada diaria de una subcuenca",
         responses={400: {"description": "Fechas fuera de rango"}, 401: {"description": "Falta la clave"},
                    403: {"description": "Clave inválida"}, 404: {"description": "Subcuenca sin datos"},
                    429: {"description": "Demasiadas solicitudes"}})
def lluvia(id: str, desde: date = Query(..., examples=["2026-10-18"]), hasta: date = Query(..., examples=["2026-10-31"]),
           _c: str = Depends(consumidor)):
    _rango(desde, hasta)
    filas = _filas("""SELECT fecha, lluvia_acumulada_mm::float AS lluvia_acumulada_mm, n_estaciones, completitud_pct::float AS completitud_pct
                        FROM gold.lluvia_subcuenca_diaria
                       WHERE id_subcuenca = :id AND fecha BETWEEN :d AND :h ORDER BY fecha""", id=id.upper(), d=desde, h=hasta)
    if not filas:
        raise HTTPException(404, f"Sin datos para la subcuenca {id} entre {desde} y {hasta}")
    return filas


# ----------------------------------------------------------------------------- /ogc (OGC API – Features)
COLECCIONES = {
    "estaciones": {"titulo": "Estaciones hidrometeorológicas", "id": "id_maestro",
                   "sql": "SELECT id_maestro, codigo_oficial, nombre, subtipo, elevacion_m, activa, id_subcuenca, geom FROM maestro.estacion"},
    "subcuencas": {"titulo": "Subcuencas", "id": "id_subcuenca",
                   "sql": "SELECT id_subcuenca, nombre, area_km2, origen, geom FROM gold.subcuencas"},
    "zonas_proteccion": {"titulo": "Zonas de protección ambiental (S5)", "id": "zone_id",
                         "sql": "SELECT zone_id, name AS nombre, categoria_es, legal_status, area_ha, last_review, geom FROM integracion.zonas_s5"},
}


def _base(request: Request):
    return str(request.base_url).rstrip("/") + "/ogc"


def _coleccion(request, cid):
    c = COLECCIONES[cid]
    with eng.connect() as cn:
        b = cn.execute(text(f"SELECT ST_XMin(e), ST_YMin(e), ST_XMax(e), ST_YMax(e) FROM "
                            f"(SELECT ST_Extent(ST_Transform(geom, 4326))::geometry e FROM ({c['sql']}) t) x")).one()
    base = _base(request)
    return {"id": cid, "title": c["titulo"], "itemType": "feature", "crs": [CRS84],
            "extent": {"spatial": {"bbox": [[round(v, 6) for v in b]], "crs": CRS84}},
            "links": [{"href": f"{base}/collections/{cid}/items", "rel": "items", "type": "application/geo+json"},
                      {"href": f"{base}/collections/{cid}", "rel": "self", "type": "application/json"}]}


@app.get("/ogc", tags=["OGC API Features"], summary="Página de inicio (landing page)")
def ogc_inicio(request: Request):
    b = _base(request)
    return {"title": "HidroDatos · OGC API – Features", "links": [
        {"href": b, "rel": "self", "type": "application/json"},
        {"href": f"{b}/conformance", "rel": "conformance", "type": "application/json"},
        {"href": f"{b}/collections", "rel": "data", "type": "application/json"},
        {"href": str(request.base_url) + "openapi.json", "rel": "service-desc", "type": "application/vnd.oai.openapi+json;version=3.0"}]}


@app.get("/ogc/conformance", tags=["OGC API Features"])
def ogc_conformidad():
    return {"conformsTo": ["http://www.opengis.net/spec/ogcapi-features-1/1.0/conf/core",
                           "http://www.opengis.net/spec/ogcapi-features-1/1.0/conf/geojson",
                           "http://www.opengis.net/spec/ogcapi-features-1/1.0/conf/oas30"]}


@app.get("/ogc/collections", tags=["OGC API Features"])
def ogc_colecciones(request: Request):
    return {"collections": [_coleccion(request, c) for c in COLECCIONES],
            "links": [{"href": f"{_base(request)}/collections", "rel": "self", "type": "application/json"}]}


@app.get("/ogc/collections/{cid}", tags=["OGC API Features"])
def ogc_coleccion(cid: str, request: Request):
    if cid not in COLECCIONES:
        raise HTTPException(404, f"La colección {cid} no existe")
    return _coleccion(request, cid)


def _features(cid, where="", **p):
    c = COLECCIONES[cid]
    sql = f"""SELECT row_to_json(t)::jsonb - 'geom' - 'g' AS props, t.g AS geometria FROM (
                SELECT s.*, ST_AsGeoJSON(ST_Transform(s.geom, 4326), 6)::json AS g FROM ({c['sql']}) s {where}
                ORDER BY 1 LIMIT :lim OFFSET :off) t"""
    with eng.connect() as cn:
        filas = cn.execute(text(sql), p).all()
        total = cn.execute(text(f"SELECT count(*) FROM ({c['sql']}) s {where}"), p).scalar()
    feats = [{"type": "Feature", "id": r.props[c["id"]], "properties": r.props, "geometry": r.geometria} for r in filas]
    return feats, total


@app.get("/ogc/collections/{cid}/items", tags=["OGC API Features"], summary="Entidades en GeoJSON (CRS84)")
def ogc_items(cid: str, request: Request, bbox: Optional[str] = Query(None, description="minlon,minlat,maxlon,maxlat"),
              limit: int = Query(10, ge=1, le=1000), offset: int = Query(0, ge=0)):
    if cid not in COLECCIONES:
        raise HTTPException(404, f"La colección {cid} no existe")
    where, p = "", {"lim": limit, "off": offset}
    if bbox:
        try:
            x1, y1, x2, y2 = [float(v) for v in bbox.split(",")]
        except ValueError:
            raise HTTPException(400, "bbox=minlon,minlat,maxlon,maxlat")
        where = "WHERE ST_Intersects(ST_Transform(s.geom, 4326), ST_MakeEnvelope(:x1, :y1, :x2, :y2, 4326))"
        p.update(x1=x1, y1=y1, x2=x2, y2=y2)
    feats, total = _features(cid, where, **p)
    url = str(request.url)
    links = [{"href": url, "rel": "self", "type": "application/geo+json"}]
    if offset + limit < total:
        q = dict(request.query_params); q.update(offset=str(offset + limit), limit=str(limit))
        links.append({"href": f"{_base(request)}/collections/{cid}/items?" + "&".join(f"{k}={v}" for k, v in q.items()),
                      "rel": "next", "type": "application/geo+json"})
    return JSONResponse({"type": "FeatureCollection", "numberMatched": total, "numberReturned": len(feats),
                         "timeStamp": datetime.now().isoformat(timespec="seconds"), "features": feats, "links": links},
                        media_type="application/geo+json", headers={"Content-Crs": f"<{CRS84}>"})


@app.get("/ogc/collections/{cid}/items/{fid}", tags=["OGC API Features"])
def ogc_item(cid: str, fid: str):
    if cid not in COLECCIONES:
        raise HTTPException(404, f"La colección {cid} no existe")
    feats, _ = _features(cid, f"WHERE s.{COLECCIONES[cid]['id']} = :fid", fid=fid, lim=1, off=0)
    if not feats:
        raise HTTPException(404, f"{fid} no existe en {cid}")
    return JSONResponse(feats[0], media_type="application/geo+json", headers={"Content-Crs": f"<{CRS84}>"})
