"""
Subcuencas, lectura canónica y producto Gold `gold.lluvia_subcuenca_diaria`.

IMPORTANTE · subcuencas provisionales
El Curso 11 entrega silver.subcuencas (12 polígonos). Ese archivo no venía en el paquete de datos,
así que aquí se construyen 12 polígonos PROVISIONALES con un diagrama de Voronoi a partir del
centro (mediana) de las estaciones de cada grupo de nombre, recortado al área de servicio.
Si existe silver.subcuencas, se usa esa tabla y este paso se omite.
"""
import geopandas as gpd
import pandas as pd
import shapely
from shapely.geometry import MultiPoint, box
from sqlalchemy import text

from .catalogos import SUBCUENCAS
from .comun import log, registrar
from .config import CRS_TRABAJO, motor


def construir_subcuencas(eng, margen_m=3000):
    with eng.connect() as c:
        real = c.execute(text("SELECT to_regclass('silver.subcuencas') IS NOT NULL")).scalar()
    if real:
        with eng.begin() as c:
            c.execute(text("DROP TABLE IF EXISTS gold.subcuencas"))
            c.execute(text("CREATE TABLE gold.subcuencas AS SELECT *, 'silver.subcuencas (Curso 11)' AS origen FROM silver.subcuencas"))
        log("Subcuencas: se usa silver.subcuencas del Curso 11")
        return
    est = gpd.read_postgis("SELECT estacion_id, nombre, geom FROM silver.estaciones", eng, geom_col="geom")
    act = gpd.read_postgis("SELECT geom FROM silver.activos UNION ALL SELECT geom FROM integracion.activos_s2", eng, geom_col="geom")
    est["grupo"] = est.nombre.str.replace("Estación ", "", regex=False).str.replace(r"\s\d+$", "", regex=True)
    centros = est.assign(x=est.geometry.x, y=est.geometry.y).groupby("grupo")[["x", "y"]].median()
    xmin, ymin, xmax, ymax = pd.concat([est.geometry, act.geometry]).total_bounds
    area = box(xmin - margen_m, ymin - margen_m, xmax + margen_m, ymax + margen_m)
    celdas = shapely.voronoi_polygons(MultiPoint(list(zip(centros.x, centros.y))), extend_to=area)
    filas = []
    for i, nombre in enumerate(SUBCUENCAS, start=1):
        p = shapely.Point(centros.loc[nombre, "x"], centros.loc[nombre, "y"])
        celda = next(g for g in celdas.geoms if g.contains(p))
        filas.append({"id_subcuenca": f"SC-{i:02d}", "nombre": nombre, "geometry": celda.intersection(area)})
    sc = gpd.GeoDataFrame(filas, crs=CRS_TRABAJO)
    sc["area_km2"] = (sc.area / 1e6).round(1)
    sc["origen"] = "PROVISIONAL (Voronoi de estaciones) · reemplazar por silver.subcuencas del Curso 11"
    sc.rename_geometry("geom").to_postgis("subcuencas", eng, schema="gold", if_exists="replace", index=False)
    with eng.begin() as c:
        c.execute(text("DROP TABLE IF EXISTS ref.area_servicio"))
        c.execute(text("CREATE TABLE ref.area_servicio AS SELECT 'Cuenca HidroDatos'::text AS nombre, ST_Union(geom) AS geom FROM gold.subcuencas"))
    log(f"Subcuencas provisionales: {len(sc)} polígonos")


SQL_LECTURA = """
    SELECT estacion_id, ts, lluvia_mm, nivel_m, temp_c, NULL::real AS humedad_pct,
           'S6'::text AS fuente, NULL::text AS id_fuente
      FROM integracion.lecturas_s6 WHERE {filtro}
    UNION ALL
    SELECT x.estacion_id, l.ts, l.lluvia_mm, NULL, l.temp_c, l.humedad_pct, 'S4', l.codigo_estacion
      FROM integracion.lecturas_s4 l
      JOIN ref.estacion_s4_s1 x ON x.codigo_s4 = l.codigo_estacion
     WHERE x.estacion_id IS NOT NULL AND {filtro_l}"""

SQL_GOLD = """
    WITH diaria AS (
        SELECT estacion_id, ts::date AS fecha, sum(lluvia_mm::numeric) AS lluvia_mm,   -- numeric: suma exacta, no depende del orden
               count(lluvia_mm)::numeric / count(*) AS fraccion_valida,
               string_agg(DISTINCT fuente, ',') AS fuente
          FROM canonico.lectura WHERE {filtro} GROUP BY 1, 2)
    SELECT es.id_subcuenca, d.fecha,
           round(avg(d.lluvia_mm)::numeric, 1) AS lluvia_acumulada_mm,
           count(DISTINCT d.estacion_id)      AS n_estaciones,
           round(100 * avg(d.fraccion_valida), 1) AS completitud_pct,
           string_agg(DISTINCT d.fuente, ',')  AS fuente
      FROM diaria d JOIN gold.estacion_subcuenca es USING (estacion_id)
     GROUP BY 1, 2"""

UN_DIA = "ts >= CAST(:f AS date) AND ts < CAST(:f AS date) + 1"     # filtro por rango: usa el índice (estacion_id, ts)


def lectura_canonica(eng):
    """Entidad canónica `lectura`: S6 (histórico) + S4 (red externa homologada a EST-###), hora local."""
    with eng.begin() as c:
        c.execute(text("CREATE SCHEMA IF NOT EXISTS canonico"))
        c.execute(text("DROP TABLE IF EXISTS canonico.lectura"))
        c.execute(text("CREATE TABLE canonico.lectura AS " + SQL_LECTURA.format(filtro="true", filtro_l="true")))
        c.execute(text("CREATE INDEX ON canonico.lectura (estacion_id, ts)"))
        n = dict(c.execute(text("SELECT fuente, count(*) FROM canonico.lectura GROUP BY 1")).all())
    registrar("gold", "lectura_canonica", n)


def lluvia_subcuenca_diaria(eng):
    """Carga completa: lluvia diaria de cada estación (suma del día local) y promedio aritmético por subcuenca."""
    with eng.begin() as c:
        c.execute(text("DROP TABLE IF EXISTS gold.estacion_subcuenca"))
        c.execute(text("""CREATE TABLE gold.estacion_subcuenca AS
            SELECT e.estacion_id, s.id_subcuenca FROM silver.estaciones e
            JOIN gold.subcuencas s ON ST_Within(e.geom, s.geom)"""))
        c.execute(text("DROP TABLE IF EXISTS gold.lluvia_subcuenca_diaria"))
        c.execute(text("CREATE TABLE gold.lluvia_subcuenca_diaria AS " + SQL_GOLD.format(filtro="true")))
        c.execute(text("ALTER TABLE gold.lluvia_subcuenca_diaria ADD PRIMARY KEY (id_subcuenca, fecha)"))
        c.execute(text("ALTER TABLE gold.lluvia_subcuenca_diaria ADD COLUMN procesado_en timestamp DEFAULT now()"))
        r = c.execute(text("""SELECT count(*), count(DISTINCT id_subcuenca), min(fecha), max(fecha)
                              FROM gold.lluvia_subcuenca_diaria""")).one()
    registrar("gold", "lluvia_subcuenca_diaria", {"filas": r[0], "subcuencas": r[1], "desde": r[2], "hasta": r[3]})
    log(f"Gold: {r[0]:,} filas de lluvia diaria en {r[1]} subcuencas ({r[2]} → {r[3]})")


def reprocesar_fecha(eng, fecha: str):
    """Reprocesa UNA fecha sin tocar las demás: en una sola transacción borra y recalcula esa fecha en
    canonico.lectura y en gold.lluvia_subcuenca_diaria. Si algo falla, PostgreSQL deshace todo (atomicidad).
    Ejecutarla dos veces deja el mismo resultado (idempotente)."""
    p = {"f": fecha}
    with eng.begin() as c:
        borradas = c.execute(text(f"DELETE FROM canonico.lectura WHERE {UN_DIA}"), p).rowcount
        c.execute(text("INSERT INTO canonico.lectura " +
                       SQL_LECTURA.format(filtro=UN_DIA, filtro_l=UN_DIA.replace("ts", "l.ts"))), p)
        nuevas = c.execute(text(f"SELECT count(*) FROM canonico.lectura WHERE {UN_DIA}"), p).scalar()
        c.execute(text("DELETE FROM gold.lluvia_subcuenca_diaria WHERE fecha = CAST(:f AS date)"), p)
        c.execute(text("INSERT INTO gold.lluvia_subcuenca_diaria (id_subcuenca, fecha, lluvia_acumulada_mm, n_estaciones, "
                       "completitud_pct, fuente) " + SQL_GOLD.format(filtro=UN_DIA)), p)
        filas = c.execute(text("SELECT count(*) FROM gold.lluvia_subcuenca_diaria WHERE fecha = CAST(:f AS date)"), p).scalar()
    log(f"Reprocesada {fecha}: {borradas} → {nuevas} lecturas canónicas, {filas} filas Gold")
    return {"fecha": fecha, "lecturas_antes": borradas, "lecturas_despues": nuevas, "filas_gold": filas}


def ejecutar_gold():
    eng = motor()
    lectura_canonica(eng)
    lluvia_subcuenca_diaria(eng)


if __name__ == "__main__":
    eng = motor(); construir_subcuencas(eng); ejecutar_gold()
