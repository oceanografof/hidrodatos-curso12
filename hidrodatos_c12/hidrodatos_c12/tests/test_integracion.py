"""
Pruebas de integración (Actividad 4.4): verifican que las piezas funcionen JUNTAS con los datos reales del caso.

    export PG_URL=... HD_API_KEYS="operaciones:op-7f3a9c"
    pytest -v tests/
"""
import os

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, text

os.environ.setdefault("HD_API_KEYS", "operaciones:op-7f3a9c")
from api import api as modulo_api  # noqa: E402

CLAVE = os.environ["HD_API_KEYS"].split(",")[0].split(":", 1)[1]
H = {"X-API-Key": CLAVE}
cli = TestClient(modulo_api.app)
eng = create_engine(os.environ["PG_URL"])


def q(sql):
    with eng.connect() as c:
        return c.execute(text(sql)).scalar()


# ----------------------------------------------------------------------------- datos maestros
def test_maestro_sin_duplicados():
    assert q("SELECT count(*) FROM (SELECT id_maestro FROM maestro.activo GROUP BY 1 HAVING count(*) > 1) d") == 0


def test_cada_id_de_fuente_en_un_solo_maestro():
    assert q("SELECT count(*) FROM (SELECT fuente, id_fuente FROM maestro.activo_xref GROUP BY 1, 2 HAVING count(*) > 1) d") == 0


def test_todos_los_activos_de_s1_y_s2_estan_en_el_maestro():
    falt_s1 = q("SELECT count(*) FROM integracion.activos_s1 a LEFT JOIN maestro.activo_xref x ON x.fuente='S1' AND x.id_fuente=a.id_activo WHERE x.id_maestro IS NULL")
    falt_s2 = q("SELECT count(DISTINCT a.codigo) FROM integracion.activos_s2 a LEFT JOIN maestro.activo_xref x ON x.fuente='S2' AND x.id_fuente=a.codigo WHERE x.id_maestro IS NULL")
    assert (falt_s1, falt_s2) == (0, 0)


def test_tipos_dentro_del_catalogo():
    assert q("SELECT count(*) FROM maestro.activo a LEFT JOIN ref.tipo_activo t ON t.codigo=a.tipo_activo WHERE t.codigo IS NULL") == 0


def test_geometrias_validas_en_32617_y_en_la_cuenca():
    assert q("SELECT count(*) FROM maestro.activo WHERE NOT ST_IsValid(geom) OR ST_SRID(geom) <> 32617") == 0
    assert q("SELECT count(*) FROM maestro.activo a, ref.area_servicio s WHERE NOT ST_Within(a.geom, s.geom)") == 0


def test_lecturas_s4_se_unen_al_maestro():
    """Toda lectura S4 de una estación de la cuenca llega a canonico.lectura con un EST del maestro."""
    huerfanas = q("""SELECT count(*) FROM canonico.lectura l LEFT JOIN maestro.estacion e ON e.codigo_oficial = l.estacion_id
                     WHERE l.fuente = 'S4' AND e.id_maestro IS NULL""")
    unidas = q("SELECT count(*) FROM canonico.lectura WHERE fuente = 'S4'")
    esperadas = q("""SELECT count(*) FROM integracion.lecturas_s4 l JOIN ref.estacion_s4_s1 x ON x.codigo_s4 = l.codigo_estacion
                     WHERE x.estacion_id IS NOT NULL""")
    assert huerfanas == 0 and unidas == esperadas


# ----------------------------------------------------------------------------- API REST
def test_salud_sin_clave():
    r = cli.get("/salud")
    assert r.status_code == 200 and r.json()["bd"] == "ok"


def test_sin_clave_401():
    r = cli.get("/v1/subcuencas/SC-03/lluvia", params={"desde": "2026-10-18", "hasta": "2026-10-31"})
    assert r.status_code == 401


def test_clave_invalida_403():
    r = cli.get("/v1/subcuencas/SC-03/lluvia", params={"desde": "2026-10-18", "hasta": "2026-10-31"}, headers={"X-API-Key": "x"})
    assert r.status_code == 403


def test_lluvia_sc03_una_fila_por_dia():
    r = cli.get("/v1/subcuencas/SC-03/lluvia", params={"desde": "2026-10-18", "hasta": "2026-10-31"}, headers=H)
    fechas = [f["fecha"] for f in r.json()]
    assert r.status_code == 200 and len(fechas) == 14 and len(set(fechas)) == len(fechas)


@pytest.mark.parametrize("desde,hasta", [("2026-10-31", "2026-10-18"), ("2019-01-01", "2019-01-31"), ("2024-01-01", "2025-12-31")])
def test_fechas_fuera_de_rango_400(desde, hasta):
    r = cli.get("/v1/subcuencas/SC-03/lluvia", params={"desde": desde, "hasta": hasta}, headers=H)
    assert r.status_code == 400 and "fuera de rango" in r.json()["error"]["mensaje"]


def test_fecha_mal_escrita_400():
    r = cli.get("/v1/subcuencas/SC-03/lluvia", params={"desde": "18/10/2026", "hasta": "2026-10-31"}, headers=H)
    assert r.status_code == 400


def test_subcuenca_inexistente_404():
    r = cli.get("/v1/subcuencas/SC-99/lluvia", params={"desde": "2026-10-18", "hasta": "2026-10-31"}, headers=H)
    assert r.status_code == 404 and "SC-99" in r.json()["error"]["mensaje"]


def test_estacion_por_codigo_s4_o_s1():
    a = cli.get("/v1/estaciones/PAN-HM-120", headers=H).json()
    b = cli.get("/v1/estaciones/EST-002", headers=H).json()
    assert a["id_maestro"] == b["id_maestro"] == "ME-000002"


def test_limite_de_solicitudes_429(monkeypatch):
    monkeypatch.setattr(modulo_api, "LIMITE_MINUTO", 3)
    modulo_api.VENTANAS.clear()
    codigos = [cli.get("/v1/subcuencas", headers=H).status_code for _ in range(4)]
    modulo_api.VENTANAS.clear()
    assert codigos[-1] == 429 and codigos[:3] == [200, 200, 200]


# ----------------------------------------------------------------------------- OGC API Features
def test_wfs_estaciones_en_crs_declarado():
    r = cli.get("/ogc/collections/estaciones/items", params={"limit": 1000})
    js = r.json()
    lon, lat = zip(*[f["geometry"]["coordinates"] for f in js["features"]])
    assert r.status_code == 200 and js["numberMatched"] == 40
    assert "CRS84" in r.headers["Content-Crs"]
    assert all(-81 < x < -79.5 for x in lon) and all(8 < y < 9 for y in lat)    # orden lon, lat


def test_subcuencas_12_poligonos_con_nombre():
    js = cli.get("/ogc/collections/subcuencas/items", params={"limit": 100}).json()
    assert js["numberMatched"] == 12 and all(f["properties"]["nombre"] for f in js["features"])
    assert {f["geometry"]["type"] for f in js["features"]} == {"Polygon"}


def test_filtro_bbox():
    js = cli.get("/ogc/collections/estaciones/items", params={"bbox": "-80.60,8.30,-80.50,8.40", "limit": 100}).json()
    assert 0 < js["numberMatched"] < 40


def test_activos_no_se_publican():
    assert cli.get("/ogc/collections/activos/items").status_code == 404


# ----------------------------------------------------------------------------- idempotencia y reproceso (sustentación)
def _huella(excluir_fecha=None):
    """Suma de control de todo el Gold (o de todo menos una fecha)."""
    filtro = "WHERE fecha <> CAST(:f AS date)" if excluir_fecha else ""
    with eng.connect() as c:
        return c.execute(text(f"""SELECT count(*), sum(lluvia_acumulada_mm), sum(n_estaciones), md5(string_agg(
                 id_subcuenca || fecha || lluvia_acumulada_mm || completitud_pct, ',' ORDER BY id_subcuenca, fecha))
                 FROM gold.lluvia_subcuenca_diaria {filtro}"""), {"f": excluir_fecha}).one()


def test_reprocesar_una_fecha_no_toca_las_demas_y_es_idempotente():
    from hidrodatos.subcuencas_gold import reprocesar_fecha
    fecha = "2026-10-20"
    otras_antes, todo_antes = _huella(fecha), _huella()
    r1 = reprocesar_fecha(eng, fecha)
    r2 = reprocesar_fecha(eng, fecha)                       # dos veces seguidas
    assert _huella(fecha) == otras_antes                    # las demás fechas, idénticas
    assert _huella() == todo_antes                          # y la propia fecha queda igual que antes
    assert r1 == r2 and r1["filas_gold"] == 12


def test_salud_informa_calidad():
    js = cli.get("/salud").json()
    assert js["ultima_fecha_lluvia"] == "2026-10-31" and js["registros_en_cuarentena"] > 0
    assert "completitud_ultimo_dia_pct" in js


def test_cuarentena_tiene_responsable():
    assert q("SELECT count(*) FROM calidad.cuarentena WHERE corrige IS NULL OR motivo IS NULL") == 0
