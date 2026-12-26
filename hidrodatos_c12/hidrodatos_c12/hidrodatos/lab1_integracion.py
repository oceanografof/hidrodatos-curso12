"""
Laboratorio No. 1 · Integración de fuentes heterogéneas (S1, S2, S3, S5, S6) en PostGIS.

Zona de integración (esquema `integracion`): se carga TODO lo que se lee, con su linaje
(_fuente, _archivo, _cargado_en). Aquí no se borran duplicados ni se "arreglan" atributos de negocio:
solo se resuelve la interoperabilidad sintáctica (formato → tabla) y el CRS (→ EPSG:32617).
La limpieza semántica y la conciliación ocurren en el Estudio de Caso (caso_calidad.py).
"""
import time
from datetime import datetime

import geopandas as gpd
import pandas as pd
from sqlalchemy import text

from .catalogos import CATEGORIA_ZONA, MAPEO_S6
from .comun import a_decimal, copiar_df, corregir_lat_lon, log, registrar
from .config import CRS_TRABAJO, DATOS, motor

AHORA = datetime.now().isoformat(timespec="seconds")


def _linaje(df, fuente, archivo):
    df["_fuente"], df["_archivo"], df["_cargado_en"] = fuente, archivo, AHORA
    return df


def preparar_bd(eng):
    with eng.begin() as c:
        c.execute(text("CREATE EXTENSION IF NOT EXISTS postgis"))
        for esq in ("silver", "integracion", "ref", "maestro", "gold", "calidad"):
            c.execute(text(f"CREATE SCHEMA IF NOT EXISTS {esq}"))


def sembrar_s1(eng):
    """Simula la base Silver del Curso 11 a partir de los exportes activos_s1.csv / estaciones_s1.csv.
    Si su base del Curso 11 ya tiene silver.activos y silver.estaciones, este paso se omite."""
    with eng.connect() as c:
        existe = c.execute(text("SELECT to_regclass('silver.activos') IS NOT NULL")).scalar()
    if existe:
        log("S1 ya existe en silver: se usa tal cual")
        return
    for nombre in ("activos", "estaciones"):
        df = pd.read_csv(DATOS / f"{nombre}_s1.csv")
        g = gpd.GeoDataFrame(df, geometry=gpd.points_from_xy(df.x, df.y), crs=CRS_TRABAJO)
        g.rename_geometry("geom").to_postgis(nombre, eng, schema="silver", if_exists="replace", index=False)
    log("S1 sembrado en silver.activos y silver.estaciones")


def integrar_s1(eng):
    with eng.begin() as c:
        for t in ("activos", "estaciones"):
            c.execute(text(f"DROP TABLE IF EXISTS integracion.{t}_s1"))
            c.execute(text(f"CREATE TABLE integracion.{t}_s1 AS SELECT *, 'S1'::text AS _fuente, "
                           f"'silver.{t}'::text AS _archivo, now()::text AS _cargado_en FROM silver.{t}"))
        n_a = c.execute(text("SELECT count(*) FROM integracion.activos_s1")).scalar()
        n_e = c.execute(text("SELECT count(*) FROM integracion.estaciones_s1")).scalar()
    registrar("lab1_carga", "integracion.activos_s1", {"leidas": n_a, "cargadas": n_a})
    registrar("lab1_carga", "integracion.estaciones_s1", {"leidas": n_e, "cargadas": n_e})


def integrar_s2(eng):
    """XML → tabla. Todo como texto: los tipos se infieren y validan en el perfilamiento."""
    s2 = pd.read_xml(DATOS / "activos_oeste.xml", xpath=".//activo", dtype=str)
    leidas = len(s2)
    lat = pd.to_numeric(s2.latitud, errors="coerce")
    lon = pd.to_numeric(s2.longitud, errors="coerce")
    s2 = _linaje(s2, "S2", "activos_oeste.xml")
    s2["_fila_xml"] = range(1, leidas + 1)          # orden del archivo: sirve para auditar duplicados
    g = gpd.GeoDataFrame(s2, geometry=gpd.points_from_xy(lon, lat), crs=4326).to_crs(CRS_TRABAJO)
    g.rename_geometry("geom").to_postgis("activos_s2", eng, schema="integracion", if_exists="replace", index=False)
    registrar("lab1_carga", "integracion.activos_s2", {
        "leidas": leidas, "cargadas": len(g), "codigos_distintos": int(s2.codigo.nunique()),
        "codigos_repetidos": int(s2.codigo.duplicated().sum()), "tipo_nulo": int(s2.tipo.isna().sum())})
    log(f"S2: {leidas} activos leídos del XML")


def integrar_s3(eng):
    """CSV con coordenadas mezcladas: decimal, GMS y lat/long invertidas."""
    s3 = pd.read_csv(DATOS / "puntos_ambientales.csv", dtype=str)
    leidas = len(s3)
    filas = []
    for r in s3.itertuples():
        lat, f1 = a_decimal(r.latitud)
        lon, f2 = a_decimal(r.longitud)
        lat, lon, invertida = corregir_lat_lon(lat, lon)
        filas.append({"lat_dd": lat, "lon_dd": lon, "formato_coord": f1 if f1 == f2 else f"{f1}/{f2}",
                      "coord_invertida": invertida})
    s3 = pd.concat([s3, pd.DataFrame(filas)], axis=1)
    validas = s3.lat_dd.notna() & s3.lon_dd.notna()
    s3 = _linaje(s3, "S3", "puntos_ambientales.csv")
    g = gpd.GeoDataFrame(s3[validas], geometry=gpd.points_from_xy(s3[validas].lon_dd, s3[validas].lat_dd),
                         crs=4326).to_crs(CRS_TRABAJO)
    g.rename_geometry("geom").to_postgis("estaciones_s3", eng, schema="integracion", if_exists="replace", index=False)
    # Lo que no se pudo interpretar no se pierde: va a una tabla de rechazos que alimenta la cuarentena
    s3.loc[~validas, ["punto", "nombre_sitio", "latitud", "longitud", "formato_coord"]].astype(str).to_sql(
        "s3_rechazados", eng, schema="integracion", if_exists="replace", index=False)
    registrar("lab1_carga", "integracion.estaciones_s3", {
        "leidas": leidas, "cargadas": len(g), "rechazadas": int((~validas).sum()),
        "en_gms": int((s3.formato_coord == "GMS").sum()), "invertidas": int(s3.coord_invertida.sum())})
    log(f"S3: {leidas} puntos · {int((s3.formato_coord == 'GMS').sum())} en GMS · "
        f"{int(s3.coord_invertida.sum())} con lat/long invertidas")


def integrar_s5(eng, fuente_gdf=None):
    """GeoJSON (CRS84) → EPSG:32617. Si se pasa el GeoDataFrame descargado del OGC API (Lab 2), se usa ese."""
    s5 = fuente_gdf if fuente_gdf is not None else gpd.read_file(DATOS / "zonas_proteccion.geojson")
    leidas = len(s5)
    s5 = _linaje(s5, "S5", "OGC API Features" if fuente_gdf is not None else "zonas_proteccion.geojson")
    s5["categoria_es"] = s5["category"].map(CATEGORIA_ZONA)       # homologación semántica (idioma)
    s5 = s5.to_crs(CRS_TRABAJO)
    s5["area_calc_ha"] = (s5.geometry.area / 10_000).round(1)
    s5.rename_geometry("geom").to_postgis("zonas_s5", eng, schema="integracion", if_exists="replace", index=False)
    registrar("lab1_carga", "integracion.zonas_s5", {"leidas": leidas, "cargadas": len(s5)})


def _tiempo_lectura(funcion, ruta, repeticiones=3):
    """Tiempo de lectura en segundos: el mínimo de varias repeticiones (descarta ruido del sistema)."""
    tiempos = []
    for _ in range(repeticiones):
        t = time.perf_counter(); funcion(ruta); tiempos.append(time.perf_counter() - t)
    return min(tiempos)


def convertir_s6_a_parquet():
    """Equivale a convertir_a_parquet.py: un Parquet por año, respetando el esquema de cada año.
    La comparación de velocidad hace antes una lectura de calentamiento, para no medir la carga de la librería."""
    resumen = []
    archivos = sorted(DATOS.glob("lecturas_*.csv.gz"))
    for csv in archivos:
        destino = csv.with_name(csv.name.replace(".csv.gz", ".parquet"))
        df = pd.read_csv(csv)
        col_fecha = "fecha_hora" if "fecha_hora" in df.columns else "ts"
        df[col_fecha] = pd.to_datetime(df[col_fecha])
        df.to_parquet(destino, index=False, compression="snappy")
    pd.read_parquet(archivos[0].with_name(archivos[0].name.replace(".csv.gz", ".parquet")))   # calentamiento
    pd.read_csv(archivos[0])
    for csv in archivos:
        destino = csv.with_name(csv.name.replace(".csv.gz", ".parquet"))
        resumen.append({"anio": csv.name[9:13], "filas": len(pd.read_parquet(destino)),
                        "csv_gz_mb": round(csv.stat().st_size / 1e6, 2), "csv_seg": round(_tiempo_lectura(pd.read_csv, csv), 4),
                        "parquet_mb": round(destino.stat().st_size / 1e6, 2),
                        "parquet_seg": round(_tiempo_lectura(pd.read_parquet, destino), 4),
                        "columnas": list(pd.read_parquet(destino).columns)})
    registrar("lab1_s6", "parquet", resumen)
    return resumen


def integrar_s6(eng):
    """Une los 6 años aplicando la matriz de mapeo según la versión de esquema detectada."""
    partes = []
    for pq in sorted(DATOS.glob("lecturas_*.parquet")):
        df = pd.read_parquet(pq)
        version = "v1" if "precip" in df.columns else "v2"
        df = df.rename(columns=MAPEO_S6[version])[list(MAPEO_S6[version].values())]
        df["esquema"], df["anio_archivo"] = version, int(pq.stem[-4:])
        partes.append(df)
    s6 = pd.concat(partes, ignore_index=True)
    s6["ts"] = pd.to_datetime(s6["ts"]).dt.strftime("%Y-%m-%d %H:%M:%S")   # hora local (sin zona) de S1
    s6["_fuente"] = "S6"
    with eng.begin() as c:
        c.execute(text("DROP TABLE IF EXISTS integracion.lecturas_s6"))
        c.execute(text("""CREATE TABLE integracion.lecturas_s6 (estacion_id text, ts timestamp, lluvia_mm real,
                          nivel_m real, temp_c real, esquema text, anio_archivo int, _fuente text)"""))
    raw = eng.raw_connection()
    try:
        copiar_df(s6, "integracion.lecturas_s6", raw)
    finally:
        raw.close()
    por_esquema = s6.groupby("esquema").size().to_dict()
    registrar("lab1_carga", "integracion.lecturas_s6", {"leidas": len(s6), "cargadas": len(s6), "por_esquema": por_esquema})
    log(f"S6: {len(s6):,} lecturas (esquemas {por_esquema})")


def inventario(eng):
    """Inventario de fuentes con volúmenes reales (Lab 1, Parte A)."""
    with eng.connect() as c:
        n = lambda q: c.execute(text(q)).scalar()
        filas = [
            ("S1", "Equipo de datos HidroDatos", "PostGIS", f"{n('SELECT count(*) FROM silver.activos')} activos y "
             f"{n('SELECT count(*) FROM silver.estaciones')} estaciones · diario", "32617", "id_activo / estacion_id"),
            ("S2", "Oficina Regional Oeste (SIGMA-Oeste v3.2)", "XML", f"{n('SELECT count(*) FROM integracion.activos_s2')} registros · nocturno",
             "4326 (lat/long)", "codigo BOM-####"),
            ("S3", "Monitoreo ambiental", "CSV / Excel", f"{n('SELECT count(*) FROM integracion.estaciones_s3')} puntos · visitas mensuales",
             "4326 (decimal y GMS)", "punto PM-##"),
            ("S4", "Red Meteorológica Nacional (externa)", "API REST JSON", "30 estaciones · horario (UTC)", "4326", "PAN-HM-###"),
            ("S5", "Agencia Ambiental", "OGC API Features / GeoJSON", f"{n('SELECT count(*) FROM integracion.zonas_s5')} polígonos · anual",
             "CRS84 (4326)", "zone_id ZP-##"),
            ("S6", "Equipo de datos (histórico)", "Parquet por año", f"{n('SELECT count(*) FROM integracion.lecturas_s6'):,} lecturas 2020–2025 · cada 3 h",
             "— (por estación)", "estacion + fecha/hora"),
        ]
    df = pd.DataFrame(filas, columns=["id", "propietario", "formato", "volumen_frecuencia", "crs", "identificador"])
    df.to_csv(__import__("hidrodatos.config", fromlist=["SALIDAS"]).SALIDAS / "inventario_fuentes.csv", index=False)
    return df


def ejecutar(s5_desde_ogc=None):
    eng = motor()
    preparar_bd(eng)
    sembrar_s1(eng)
    integrar_s1(eng)
    integrar_s2(eng)
    integrar_s3(eng)
    integrar_s5(eng, s5_desde_ogc)
    convertir_s6_a_parquet()
    integrar_s6(eng)
    inventario(eng)
    log("Laboratorio 1 completo")


if __name__ == "__main__":
    ejecutar()
