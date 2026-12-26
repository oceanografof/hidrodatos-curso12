"""
Laboratorio No. 2 · Consumo de la API REST de la red meteorológica (S4) y del OGC API Features (S5).

- La clave de API se lee de METEO_API_KEY y viaja en el encabezado X-API-Key (nunca en la URL).
- 429 y 503 se reintentan respetando Retry-After; cualquier otro 4xx detiene el proceso.
- La hora UTC de S4 se convierte a America/Panama (hora local de S1).
- Se construye la tabla de correspondencias S4 → S1 (dato de referencia para el Estudio de Caso).
"""
import os
import re
import time

import geopandas as gpd
import numpy as np
import pandas as pd
import requests
from sqlalchemy import text

from .comun import copiar_df, log, normalizar, registrar, similitud
from .config import CRS_TRABAJO, METEO_URL, OGC_URL, SALIDAS, UMBRAL_ESTACION_M, ZONA_HORARIA, motor


def _clave():
    clave = os.environ.get("METEO_API_KEY")
    if not clave:
        raise RuntimeError("Defina METEO_API_KEY (variable de entorno)")
    return clave


def get_con_reintentos(url, params=None, headers=None, max_intentos=6, sesion=None):
    """GET con reintentos: 429/503 respetan Retry-After; errores de red usan espera exponencial."""
    s = sesion or requests
    for intento in range(1, max_intentos + 1):
        try:
            r = s.get(url, params=params, headers=headers, timeout=10)
        except (requests.ConnectionError, requests.Timeout):
            time.sleep(min(2 ** intento, 30)); continue
        if r.status_code in (429, 503):
            espera = int(r.headers.get("Retry-After", 5))
            log(f"  {r.status_code} en {url} · espera {espera} s (intento {intento})")
            time.sleep(espera); continue
        r.raise_for_status()
        return r
    raise RuntimeError(f"Sin respuesta válida tras {max_intentos} intentos: {url}")


def pruebas_api_s4():
    """Pruebas de la Parte A (las mismas que se hacen en Postman), con resultados reales."""
    res = {}
    r = requests.get(f"{METEO_URL}/estaciones", timeout=10)
    res["sin_clave"] = {"codigo": r.status_code, "registros": 0, "mensaje": r.json().get("error", {}).get("mensaje")}
    r = requests.get(f"{METEO_URL}/estaciones", headers={"X-API-Key": "clave-falsa"}, timeout=10)
    res["clave_invalida"] = {"codigo": r.status_code, "registros": 0}
    r = requests.get(f"{METEO_URL}/lecturas", headers={"X-API-Key": _clave()}, params={"pagina": 1, "limite": 1000}, timeout=10)
    js = r.json()
    res["pagina_1"] = {"codigo": r.status_code, "registros": len(js["datos"]), "total_registros": js["total_registros"],
                       "total_paginas": js["total_paginas"]}
    r = requests.get(f"{METEO_URL}/lecturas", headers={"X-API-Key": _clave()}, params={"limite": 5000}, timeout=10)
    res["limite_invalido"] = {"codigo": r.status_code}
    r = requests.get(f"{METEO_URL}/estaciones/PAN-HM-999", headers={"X-API-Key": _clave()}, timeout=10)
    res["estacion_inexistente"] = {"codigo": r.status_code}
    registrar("lab2_api", "pruebas", res)
    return res


def prueba_exceso_solicitudes():
    """Envía solicitudes seguidas hasta recibir 429 (límite por minuto del servidor)."""
    h = {"X-API-Key": _clave()}
    for i in range(1, 80):
        r = requests.get(f"{METEO_URL}/estaciones", headers=h, timeout=10)
        if r.status_code == 429:
            out = {"codigo": 429, "solicitud_n": i, "retry_after_s": int(r.headers.get("Retry-After", 0)),
                   "mensaje": r.json()["error"]["mensaje"]}
            registrar("lab2_api", "exceso", out)
            return out
    return {"codigo": None}


def descargar_s4():
    h = {"X-API-Key": _clave()}
    est = get_con_reintentos(f"{METEO_URL}/estaciones", headers=h).json()["datos"]
    datos, pagina, paginas = [], 1, 0
    while True:
        js = get_con_reintentos(f"{METEO_URL}/lecturas", params={"pagina": pagina, "limite": 1000}, headers=h).json()
        datos += js["datos"]; paginas += 1
        if pagina >= js["total_paginas"]:
            break
        pagina += 1
    df = pd.DataFrame(datos)
    df["ts_utc"] = pd.to_datetime(df.fecha_utc, utc=True)
    df["ts"] = df.ts_utc.dt.tz_convert(ZONA_HORARIA).dt.tz_localize(None)      # hora local sin zona, como S1
    registrar("lab2_api", "descarga", {"codigo": 200, "paginas": paginas, "registros": len(df),
                                       "estaciones": len(est), "duplicados": int(df.duplicated(["codigo_estacion", "fecha_utc"]).sum()),
                                       "desde_local": str(df.ts.min()), "hasta_local": str(df.ts.max())})
    log(f"S4: {len(df):,} lecturas en {paginas} páginas · {len(est)} estaciones")
    return pd.DataFrame(est), df


def _base_nombre_s1(nombre):
    return re.sub(r"\s\d+$", "", normalizar(nombre).replace("ESTACION ", ""))


def homologar_estaciones_s4(eng, est4: pd.DataFrame):
    """Correspondencia PAN-HM-### → EST-###: misma estación si distancia < 50 m y nombre equivalente.
    El número del código NO se usa: PAN-HM-120 corresponde a EST-002, no a un EST-120."""
    s1 = gpd.read_postgis("SELECT estacion_id, nombre, geom FROM silver.estaciones", eng, geom_col="geom")
    g4 = gpd.GeoDataFrame(est4, geometry=gpd.points_from_xy(est4.lon, est4.lat), crs=4326).to_crs(CRS_TRABAJO)
    filas = []
    for r in g4.itertuples():
        d = s1.geometry.distance(r.geometry)
        i = d.idxmin()
        sim = similitud(normalizar(r.nombre), _base_nombre_s1(s1.nombre[i]))
        ok = d[i] < UMBRAL_ESTACION_M and sim >= 0.85
        filas.append({"codigo_s4": r.codigo, "nombre_s4": r.nombre, "estacion_id": s1.estacion_id[i] if ok else None,
                      "nombre_s1": s1.nombre[i] if ok else None, "distancia_m": round(float(d[i]), 1), "similitud": sim,
                      "criterio": "Mismo nombre y distancia < 50 m" if ok else
                      f"Sin par en S1: estación más cercana a {d[i] / 1000:,.1f} km (fuera de la cuenca)"})
    xref = pd.DataFrame(filas).sort_values("codigo_s4")
    xref.to_sql("estacion_s4_s1", eng, schema="ref", if_exists="replace", index=False)
    xref.to_csv(SALIDAS / "correspondencias_estaciones_s4_s1.csv", index=False)
    registrar("lab2_api", "homologacion", {"total": len(xref), "con_par": int(xref.estacion_id.notna().sum()),
                                           "sin_par": int(xref.estacion_id.isna().sum()),
                                           "dist_max_m": float(xref.distancia_m[xref.estacion_id.notna()].max()),
                                           "numero_distinto": int((xref.estacion_id.notna() & (xref.codigo_s4.str[-3:] != xref.estacion_id.fillna("").str[-3:])).sum())})
    return xref


def cargar_s4(eng, est4, lect4):
    g = gpd.GeoDataFrame(est4, geometry=gpd.points_from_xy(est4.lon, est4.lat), crs=4326).to_crs(CRS_TRABAJO)
    g["_fuente"] = "S4"
    g.rename_geometry("geom").to_postgis("estaciones_s4", eng, schema="integracion", if_exists="replace", index=False)
    with eng.begin() as c:
        c.execute(text("DROP TABLE IF EXISTS integracion.lecturas_s4"))
        c.execute(text("""CREATE TABLE integracion.lecturas_s4 (codigo_estacion text, fecha_utc timestamptz, ts timestamp,
                          lluvia_mm real, temp_c real, humedad_pct real, _fuente text)"""))
    df = lect4.assign(_fuente="S4", fecha_utc=lect4.ts_utc.dt.strftime("%Y-%m-%d %H:%M:%S+00"),
                      ts=lect4.ts.dt.strftime("%Y-%m-%d %H:%M:%S"))
    raw = eng.raw_connection()
    try:
        copiar_df(df, "integracion.lecturas_s4", raw,
                  ["codigo_estacion", "fecha_utc", "ts", "lluvia_mm", "temp_c", "humedad_pct", "_fuente"])
    finally:
        raw.close()


# ----------------------------------------------------------------------------- OGC API Features (S5)
def bbox_cuenca_crs84(eng, margen_m=2000):
    with eng.connect() as c:
        b = c.execute(text(f"""SELECT ST_XMin(e), ST_YMin(e), ST_XMax(e), ST_YMax(e) FROM (
              SELECT ST_Transform(ST_Envelope(ST_Buffer(ST_Envelope(ST_Collect(geom)), {margen_m})), 4326) e
              FROM silver.estaciones) t""")).one()
    return [round(v, 4) for v in b]


def consumir_ogc_s5(eng):
    lp = requests.get(f"{OGC_URL}/", timeout=10).json()
    conf = requests.get(f"{OGC_URL}/conformance", timeout=10).json()["conformsTo"]
    col = requests.get(f"{OGC_URL}/collections/zonas_proteccion", timeout=10).json()
    todas = requests.get(f"{OGC_URL}/collections/zonas_proteccion/items", params={"limit": 100}, timeout=10).json()
    bbox = bbox_cuenca_crs84(eng)
    filt = requests.get(f"{OGC_URL}/collections/zonas_proteccion/items",
                        params={"bbox": ",".join(map(str, bbox)), "limit": 100}, timeout=10).json()
    malo = requests.get(f"{OGC_URL}/collections/zonas_proteccion/items", params={"bbox": "1,2,3"}, timeout=10)
    gdf = gpd.GeoDataFrame.from_features(todas["features"], crs=4326)
    gdf["zone_id"] = [f["id"] for f in todas["features"]]
    res = {"titulo": lp["title"], "conformidad": conf, "crs_ofrecido": col["crs"], "extent": col["extent"]["spatial"]["bbox"][0],
           "total": todas["numberMatched"], "bbox_cuenca": bbox, "en_bbox": filt["numberMatched"],
           "ids_en_bbox": [f["id"] for f in filt["features"]], "bbox_invalido_codigo": malo.status_code}
    registrar("lab2_ogc", "s5", res)
    log(f"S5 OGC API: {res['total']} zonas · {res['en_bbox']} en el bbox de la cuenca {bbox}")
    return gdf, res


def exportar_para_web_y_qgis(eng):
    """Estaciones 32617 → 4326 (GeoJSON para la web) y GeoPackage para usuarios de QGIS."""
    est = gpd.read_postgis("SELECT estacion_id, nombre, tipo, elevacion_m, activa, geom FROM silver.estaciones", eng, geom_col="geom")
    web = est.to_crs(4326)
    web.to_file(SALIDAS / "estaciones_web_4326.geojson", driver="GeoJSON")
    est.to_file(SALIDAS / "hidrodatos_qgis.gpkg", layer="estaciones", driver="GPKG")
    x, y = web.geometry.x, web.geometry.y
    registrar("lab2_crs", "estaciones_web", {"n": len(web), "lon_min": round(x.min(), 5), "lon_max": round(x.max(), 5),
                                             "lat_min": round(y.min(), 5), "lat_max": round(y.max(), 5)})


def ejercicio_gms():
    from .comun import a_decimal
    lat, _ = a_decimal("8°28'12\"N"); lon, _ = a_decimal("80°24'36\"O")
    registrar("lab2_crs", "ejercicio_gms", {"lat": round(lat, 4), "lon": round(lon, 4)})
    return lat, lon


def ejecutar():
    eng = motor()
    pruebas_api_s4()
    est4, lect4 = descargar_s4()
    homologar_estaciones_s4(eng, est4)
    cargar_s4(eng, est4, lect4)
    gdf5, _ = consumir_ogc_s5(eng)
    exportar_para_web_y_qgis(eng)
    ejercicio_gms()
    prueba_exceso_solicitudes()       # al final: deja la ventana de la API agotada por 1 minuto
    log("Laboratorio 2 (consumo) completo")
    return gdf5


if __name__ == "__main__":
    ejecutar()
