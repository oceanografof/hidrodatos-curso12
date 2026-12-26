"""Exportes para QGIS y ficha de metadatos ISO 19115-1 / ISO 19119 del servicio publicado."""
import json
from datetime import date

import geopandas as gpd
from sqlalchemy import text

from .comun import registrar
from .config import SALIDAS

PUBLICO = SALIDAS / "hidrodatos_publico.gpkg"       # se puede entregar a otras áreas
INTERNO = SALIDAS / "hidrodatos_interno.gpkg"       # contiene infraestructura crítica: acceso restringido


def exportar_qgis(eng):
    capas_pub = {
        "estaciones": "SELECT id_maestro, codigo_oficial, nombre, subtipo, elevacion_m, activa, id_subcuenca, geom FROM maestro.estacion",
        "subcuencas": "SELECT id_subcuenca, nombre, area_km2, origen, geom FROM gold.subcuencas",
        "zonas_proteccion": "SELECT zone_id, name, categoria_es, legal_status, area_ha, last_review, geom FROM integracion.zonas_s5",
    }
    for capa, sql in capas_pub.items():
        gpd.read_postgis(sql, eng, geom_col="geom").to_file(PUBLICO, layer=capa, driver="GPKG")
    gpd.read_postgis("SELECT * FROM maestro.activo", eng, geom_col="geom").to_file(INTERNO, layer="activos_maestro", driver="GPKG")


def metadatos(eng):
    with eng.connect() as c:
        b = c.execute(text("""SELECT ST_XMin(e), ST_YMin(e), ST_XMax(e), ST_YMax(e)
                              FROM (SELECT ST_Transform(ST_Envelope(ST_Union(geom)), 4326) e FROM gold.subcuencas) t""")).one()
        rango = c.execute(text("SELECT min(fecha), max(fecha) FROM gold.lluvia_subcuenca_diaria")).one()
    ficha = {
        "titulo": "HidroDatos · Estaciones, subcuencas y lluvia diaria por subcuenca",
        "resumen": "Estaciones hidrometeorológicas (40), subcuencas (12) y lluvia acumulada diaria por subcuenca "
                   f"({rango[0]} a {rango[1]}), integradas de S1, S4 y S6.",
        "palabras_clave": ["hidrometeorología", "lluvia", "subcuenca", "estaciones", "HidroDatos", "Panamá"],
        "responsable": "Equipo de datos HidroDatos · custodio del dato maestro",
        "contacto": "datos@hidrodatos.example",
        "bbox_crs84": [round(v, 4) for v in b],
        "crs": {"almacenamiento": "EPSG:32617", "publicacion": "CRS84 (OGC:CRS84, lon/lat WGS84)"},
        "linaje": "S1 silver (PostGIS) + S4 API REST (UTC→local, PAN-HM→EST) + S6 Parquet 2020–2025 (precip→lluvia_mm); "
                  "suma diaria por estación y promedio por subcuenca.",
        "fecha_publicacion": str(date.today()),
        "frecuencia": "Diaria (carga nocturna); S4 horaria",
        "restricciones": "Uso interno CC-BY 4.0 para estaciones y lluvia; activos (infraestructura crítica) no se publican.",
        "servicio": {"tipo": "OGC API – Features Part 1 (Core, GeoJSON) + API REST (OpenAPI 3.0.3)", "version": "1.0",
                     "operaciones": ["GET /ogc/collections", "GET /ogc/collections/{id}/items?bbox&limit&offset",
                                     "GET /ogc/collections/{id}/items/{fid}", "GET /v1/estaciones", "GET /v1/subcuencas/{id}/lluvia"],
                     "url": "http://localhost:8300/ogc  ·  http://localhost:8300/v1  ·  docs: /docs"},
    }
    (SALIDAS / "metadatos_servicio.json").write_text(json.dumps(ficha, ensure_ascii=False, indent=2, default=str), encoding="utf-8")
    registrar("metadatos", "ficha", ficha)
    return ficha
