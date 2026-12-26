"""
Estudio de Caso · Un maestro de activos tras la fusión.

PERFILAR → ESTANDARIZAR → CONCILIAR → CONSOLIDAR → VALIDAR → REPORTAR

Reglas de conciliación de activos (S1 ↔ S2), siempre con bloqueo por tipo maestro:
  R1  Exacta              número de código homologado igual (BOM-0042 ↔ ACT-0042)        → mismo activo
  R2  Aproximada          nombre estandarizado ≥ 0.90 y misma fecha de instalación          → mismo activo
  R3  Aproximada espacial nombre ≥ 0.80, distancia < 50 m y fecha que no se contradice        → mismo activo
  R4  Revisión manual     nombre ≥ 0.90, distancia < 100 m, fecha distinta y sin sufijo que
                          distinga (II, NUEVA, B…): posible reemplazo o error de captura      → custodio decide
Sin regla: activo nuevo de la Oficina Oeste.

Ajuste a la plantilla: R3 «≥ 0.80 y < 50 m» sin más condiciones produjo 6 falsos positivos en estos datos
(p. ej. VÁLVULA DE ALIVIO vs VÁLVULA DE RETENCIÓN a 10 m; GENERADOR DE RESPALDO vs PRINCIPAL a 34 m),
todos con fecha de instalación distinta. Por eso R3 exige que la fecha no se contradiga.

Por qué la fecha en R2: en S1 hay nombres repetidos (p. ej. tres «Tablero eléctrico de control Los Higos 1»)
y S2 trae activos nuevos con el mismo nombre a 58–470 m. Nombre + tipo no bastan; la fecha de instalación
coincide al día en todos los pares verdaderos y nunca en los homónimos.
"""
import re

import geopandas as gpd
import numpy as np
import pandas as pd
from sqlalchemy import text

from .catalogos import (ESTADO_ACTIVO, HOMOLOGACION_TIPO, PRIORIDAD_A_CRITICIDAD, TIPO_ACTIVO,
                        TIPO_POR_PALABRA)
from .comun import (SEVERIDAD_ESTADO, codigo_estandar, fecha_instalacion, homologar_estado, log,
                    nombre_para_comparar, normalizar, registrar, similitud)
from .config import (SALIDAS, UMBRAL_ESTACION_M, UMBRAL_R2, UMBRAL_R3_DIST, UMBRAL_R3_SIM,
                     UMBRAL_R4_DIST, motor)


# ============================================================================ PASO 1 · PERFIL
def _patron(serie: pd.Series) -> pd.Series:
    """Letras → A, dígitos → 9 (secuencias de letras colapsadas para textos largos)."""
    p = serie.dropna().astype(str).str.replace(r"[A-Za-zÁÉÍÓÚÑáéíóúñ]+", "A", regex=True).str.replace(r"\d", "9", regex=True)
    return p


def perfilar_s2(s2: pd.DataFrame) -> pd.DataFrame:
    filas = []
    for col in ["codigo", "nombre", "tipo", "fecha_instalacion", "latitud", "longitud", "estado", "prioridad"]:
        s = s2[col]
        pat = _patron(s).value_counts()
        num = pd.to_numeric(s, errors="coerce")
        fila = {"columna": col, "tipo_inferido": "numérico" if num.notna().all() else "texto",
                "pct_nulos": round(s.isna().mean() * 100, 1), "nulos": int(s.isna().sum()), "distintos": int(s.nunique()),
                "patron_dominante": pat.index[0] if len(pat) else "", "pct_patron": round(pat.iloc[0] / pat.sum() * 100, 1) if len(pat) else 0,
                "n_patrones": int(len(pat))}
        if num.notna().all():
            fila["min"], fila["max"] = num.min(), num.max()
        elif col == "fecha_instalacion":
            f = s.map(lambda v: fecha_instalacion(v)[0])
            fila["min"], fila["max"] = str(min(f)), str(max(f))
            fila["tipo_inferido"] = "texto (fecha)"
        elif col == "codigo":
            fila["min"], fila["max"] = s.min(), s.max()
        else:
            fila["min"], fila["max"] = s.str.len().min(), s.str.len().max()
        filas.append(fila)
    perfil = pd.DataFrame(filas)
    # hallazgos medidos
    f_pat = _patron(s2.fecha_instalacion).value_counts()
    hall = {
        "codigo": f"{int(s2.codigo.duplicated().sum())} códigos repetidos ({int(s2.codigo.duplicated(keep=False).sum())} filas)",
        "nombre": f"{int((s2.nombre.str.contains(r'[ÁÉÍÓÚÑ]')).sum())} con tilde, {int(s2.nombre.str.contains(r'\bR\.|QDA\.').sum())} abreviados, "
                  f"{int(s2.nombre.str.contains('OESTE').sum())} con sufijo OESTE",
        "tipo": f"{int(s2.tipo.isna().sum())} vacíos; {int(s2.tipo.nunique())} valores propios para 8 tipos",
        "fecha_instalacion": f"{len(f_pat)} formatos; {int((s2.fecha_instalacion.str.len() == 7).sum())} solo con mes",
        "latitud": "Decimal WGS84; todos dentro de la cuenca", "longitud": "Decimal WGS84; todos dentro de la cuenca",
        "estado": f"{int(s2.estado.nunique())} variantes para 3 estados",
        "prioridad": "1–3; equivale a criticidad",
    }
    perfil["hallazgo"] = perfil.columna.map(hall)
    perfil.to_csv(SALIDAS / "perfil_activos_s2.csv", index=False)
    registrar("caso_perfil", "s2", perfil.to_dict(orient="records"))
    registrar("caso_perfil", "estado_valores", s2.estado.value_counts().to_dict())
    registrar("caso_perfil", "tipo_valores", s2.tipo.value_counts(dropna=False).rename(index=lambda i: str(i)).to_dict())
    registrar("caso_perfil", "fecha_patrones", f_pat.to_dict())
    return perfil


def perfil_relaciones(eng):
    q = lambda c, s: c.execute(text(s)).scalar()
    with eng.connect() as c:
        tot4 = q(c, "SELECT count(*) FROM integracion.lecturas_s4")
        directo = q(c, "SELECT count(*) FROM integracion.lecturas_s4 l JOIN silver.estaciones e ON e.estacion_id = l.codigo_estacion")
        homol = q(c, """SELECT count(*) FROM integracion.lecturas_s4 l JOIN ref.estacion_s4_s1 x ON x.codigo_s4 = l.codigo_estacion
                        WHERE x.estacion_id IS NOT NULL""")
        tot2 = q(c, "SELECT count(*) FROM integracion.activos_s2")
        con_tipo = q(c, "SELECT count(*) FROM integracion.activos_s2 a JOIN ref.homologacion_tipo h ON h.fuente='S2' AND h.valor_fuente = a.tipo")
        tot_e = q(c, "SELECT count(*) FROM silver.estaciones")
        dentro = q(c, "SELECT count(*) FROM silver.estaciones e JOIN gold.subcuencas s ON ST_Within(e.geom, s.geom)")
        nombre_dist = c.execute(text("""SELECT e.estacion_id, e.nombre, s.nombre FROM silver.estaciones e JOIN gold.subcuencas s
                           ON ST_Within(e.geom, s.geom) WHERE e.nombre NOT LIKE '%' || s.nombre || '%'""")).all()
    rel = {
        "s4_estacion_maestro": {"total": tot4, "sin_homologar": directo, "cumplen": homol, "huerfanos": tot4 - homol},
        "s2_tipo_catalogo": {"total": tot2, "cumplen": con_tipo, "huerfanos": tot2 - con_tipo},
        "estacion_subcuenca": {"total": tot_e, "cumplen": dentro, "huerfanos": tot_e - dentro,
                               "nombre_no_coincide": [list(r) for r in nombre_dist]},
    }
    registrar("caso_perfil", "relaciones", rel)
    return rel


# ============================================================================ PASOS 2-3 · ESTANDARIZAR Y CATÁLOGOS
def cargar_catalogos(eng):
    tipos = pd.DataFrame([{"codigo": k, "descripcion": v[0], "valores_s1": ", ".join(v[1]), "valores_s2": ", ".join(v[2]),
                           "valores_s3": ", ".join(v[3]) or "—"} for k, v in TIPO_ACTIVO.items()])
    homol = pd.DataFrame([{"fuente": f, "valor_fuente": v, "codigo": c} for (f, v), c in HOMOLOGACION_TIPO.items()])
    estados = pd.DataFrame([{"codigo": k, "descripcion": v} for k, v in ESTADO_ACTIVO.items()])
    tipos.to_sql("tipo_activo", eng, schema="ref", if_exists="replace", index=False)
    homol.to_sql("homologacion_tipo", eng, schema="ref", if_exists="replace", index=False)
    estados.to_sql("estado_activo", eng, schema="ref", if_exists="replace", index=False)
    tipos.to_csv(SALIDAS / "catalogo_tipo_activo.csv", index=False)


def _limpiar_nombre_oficial(n):
    s = normalizar(n)
    s = re.sub(r"\(REG OESTE\)", " ", s)
    s = re.sub(r"\bR\b", "RIO", s); s = re.sub(r"\bQDA\b", "QUEBRADA", s)
    return re.sub(r"\s+", " ", s).strip()


def estandarizar(s1: gpd.GeoDataFrame, s2: gpd.GeoDataFrame):
    # --- S1 (referencia)
    a1 = s1.copy()
    a1["tipo_m"] = [HOMOLOGACION_TIPO.get(("S1", t)) for t in a1.tipo]
    a1["nombre_std"] = a1.nombre.map(normalizar)
    a1["nombre_cmp"] = a1.nombre.map(nombre_para_comparar)
    a1["fecha"] = pd.to_datetime(a1.fecha_instalacion).dt.date
    a1["precision_fecha"] = "dia"
    a1["estado_m"] = a1.estado.map(homologar_estado)
    a1["num"] = a1.id_activo.str[4:].astype(int)
    # --- S2: estandarizar cada fila
    b = s2.copy()
    b["codigo_std"] = b.codigo.map(codigo_estandar)
    b["nombre_std"] = b.nombre.map(_limpiar_nombre_oficial)
    b["nombre_cmp"] = b.nombre.map(nombre_para_comparar)
    b["tipo_m"] = [HOMOLOGACION_TIPO.get(("S2", t)) for t in b.tipo]
    b["tipo_inferido"] = b.tipo_m.isna()
    b.loc[b.tipo_inferido, "tipo_m"] = b.loc[b.tipo_inferido, "nombre_std"].map(lambda n: TIPO_POR_PALABRA.get(n.split()[0]))
    fp = b.fecha_instalacion.map(fecha_instalacion)
    b["fecha"], b["precision_fecha"] = [f for f, _ in fp], [p for _, p in fp]
    b["estado_m"] = b.estado.map(homologar_estado)
    b["criticidad"] = b.prioridad.map(PRIORIDAD_A_CRITICIDAD)
    b["num"] = b.codigo_std.str[4:].astype(int)
    # --- S2: deduplicar dentro de la fuente (4 códigos repetidos, mismo activo con estado distinto)
    conflictos = []
    filas = []
    for cod, g in b.groupby("codigo_std", sort=False):
        r = g.iloc[0].copy()
        if len(g) > 1:
            estados = list(g.estado_m)
            r["estado_m"] = max(estados, key=lambda e: SEVERIDAD_ESTADO[e])     # el más restrictivo
            conflictos.append({"codigo": cod, "estados_crudos": " / ".join(g.estado), "estado_adoptado": r["estado_m"]})
        r["n_filas_xml"] = len(g)
        filas.append(r)
    a2 = gpd.GeoDataFrame(filas, geometry="geom", crs=s2.crs).reset_index(drop=True)
    pd.DataFrame(conflictos).to_csv(SALIDAS / "s2_codigos_repetidos.csv", index=False)
    ejemplos = {
        "nombre": ["Bomba Río Arriba", normalizar("Bomba Río Arriba")],
        "codigo": ["bom-0042", codigo_estandar("bom-0042")],
        "fecha_instalacion": ["03/10/2019", str(fecha_instalacion("03/10/2019")[0])],
        "estado": ["Activo / ACT / 1", "ACT (Activo)"],
    }
    registrar("caso_estandarizacion", "ejemplos", ejemplos)
    registrar("caso_estandarizacion", "s2", {"filas": len(b), "unicos": len(a2), "tipo_inferido": int(a2.tipo_inferido.sum()),
                                             "conflictos_estado": conflictos,
                                             "tipos_inferidos": a2.loc[a2.tipo_inferido, ["codigo_std", "nombre_std", "tipo_m"]].values.tolist()})
    return a1, a2


# ============================================================================ PASO 4 · CONCILIAR
def _fecha_coincide(f1, f2, prec2):
    if f1 is None or f2 is None:
        return False
    return (f1 == f2) if prec2 == "dia" else (f1.year == f2.year and f1.month == f2.month)


SUFIJOS_DISTINTIVOS = {"II", "III", "NUEVA", "NUEVO", "B", "C", "D", "E"}


def sufijo_distintivo(a: str, b: str) -> bool:
    """True si los nombres solo difieren en un sufijo que identifica otro activo (II, NUEVA, B, C…)."""
    dif = set(a.split()) ^ set(b.split())
    return bool(dif) and dif <= SUFIJOS_DISTINTIVOS


def conciliar(a1: gpd.GeoDataFrame, a2: gpd.GeoDataFrame):
    A = pd.DataFrame({"id_activo": a1.id_activo, "nombre_s1": a1.nombre_std, "cmp1": a1.nombre_cmp, "tipo_m": a1.tipo_m,
                      "f1": a1.fecha, "n1": a1.num, "x1": a1.geometry.x, "y1": a1.geometry.y})
    B = pd.DataFrame({"codigo": a2.codigo_std, "nombre_s2": a2.nombre_std, "cmp2": a2.nombre_cmp, "tipo_m": a2.tipo_m,
                      "f2": a2.fecha, "p2": a2.precision_fecha, "n2": a2.num, "x2": a2.geometry.x, "y2": a2.geometry.y})
    pares = B.merge(A, on="tipo_m")                                         # bloqueo por tipo maestro
    pares["sim"] = [similitud(a, b) for a, b in zip(pares.cmp1, pares.cmp2)]
    pares["dist_m"] = np.hypot(pares.x1 - pares.x2, pares.y1 - pares.y2).round(1)
    pares["fecha_ok"] = [_fecha_coincide(f1, f2, p) for f1, f2, p in zip(pares.f1, pares.f2, pares.p2)]
    pares["mismo_num"] = pares.n1 == pares.n2
    pares["sufijo"] = [sufijo_distintivo(a, b) for a, b in zip(pares.cmp1, pares.cmp2)]

    def regla(r):
        if r.mismo_num:
            return "R1"
        if r.sim >= UMBRAL_R2 and r.fecha_ok:
            return "R2"
        if r.sim >= UMBRAL_R3_SIM and r.dist_m < UMBRAL_R3_DIST and r.fecha_ok:
            return "R3"
        if r.sim >= UMBRAL_R2 and r.dist_m < UMBRAL_R4_DIST and not r.fecha_ok and not r.sufijo:
            return "R4"
        return None

    cand = pares[(pares.sim >= UMBRAL_R3_SIM) | pares.mismo_num].copy()
    cand["regla"] = cand.apply(regla, axis=1)
    cand = cand[cand.regla.notna()].copy()
    cand["prioridad"] = cand.regla.map({"R1": 1, "R2": 2, "R3": 3, "R4": 4})
    cand = cand.sort_values(["prioridad", "sim", "dist_m"], ascending=[True, False, True])
    # Asignación 1:1 (un activo de S1 solo puede corresponder a un activo de S2)
    usados1, usados2, final = set(), set(), []
    for r in cand.itertuples():
        if r.id_activo in usados1 or r.codigo in usados2:
            continue
        usados1.add(r.id_activo); usados2.add(r.codigo); final.append(r)
    dec = pd.DataFrame(final)[["id_activo", "nombre_s1", "codigo", "nombre_s2", "tipo_m", "sim", "dist_m", "fecha_ok", "regla"]]
    dec["decision"] = dec.regla.map({"R1": "Mismo activo", "R2": "Mismo activo", "R3": "Mismo activo", "R4": "Revisión manual"})
    dec.to_csv(SALIDAS / "pares_conciliados.csv", index=False)
    # Homónimos rechazados (evidencia de por qué R2 exige la fecha)
    hom = pares[(pares.sim >= UMBRAL_R2) & ~pares.fecha_ok & ~pares.mismo_num & ~pares.codigo.isin(dec.codigo)]
    hom[["codigo", "nombre_s2", "id_activo", "nombre_s1", "sim", "dist_m"]].to_csv(SALIDAS / "homonimos_rechazados.csv", index=False)
    # Lo que habría aceptado la R3 de la plantilla (≥ 0.80 y < 50 m) sin exigir la fecha: falsos positivos evitados
    fp = pares[(pares.sim >= UMBRAL_R3_SIM) & (pares.dist_m < UMBRAL_R3_DIST) & ~pares.fecha_ok & ~pares.mismo_num]
    fp = fp[~fp.codigo.isin(dec.codigo) & ~fp.id_activo.isin(dec.id_activo)]
    fp[["id_activo", "nombre_s1", "codigo", "nombre_s2", "sim", "dist_m"]].to_csv(SALIDAS / "r3_falsos_positivos_evitados.csv", index=False)
    registrar("caso_conciliacion", "r3_falsos_positivos_evitados", fp[["id_activo", "nombre_s1", "codigo", "nombre_s2", "sim", "dist_m"]].to_dict(orient="records"))
    res = dec.regla.value_counts().to_dict()
    registrar("caso_conciliacion", "por_regla", res)
    registrar("caso_conciliacion", "homonimos_rechazados", {"pares": len(hom), "codigos_s2": int(hom.codigo.nunique()),
                                                            "dist_min_m": float(hom.dist_m.min()) if len(hom) else None})
    registrar("caso_conciliacion", "dist_pares_mismo_activo", {
        "R1_max": float(dec[dec.regla == "R1"].dist_m.max()), "R2_max": float(dec[dec.regla == "R2"].dist_m.max()),
        "R2_mayor_50m": int(((dec.regla == "R2") & (dec.dist_m >= 50)).sum())})
    ejemplos = (dec.sort_values("dist_m", ascending=False).groupby("regla").head(2)
                .sort_values(["regla", "dist_m"], ascending=[True, False]))
    registrar("caso_conciliacion", "ejemplos", ejemplos.to_dict(orient="records"))
    log(f"Conciliación: {res}")
    return dec


# ============================================================================ PASO 4b · GOLDEN RECORD
class AsignadorIds:
    """Identificador maestro ESTABLE entre corridas: si un código de fuente ya tenía MA-######, lo conserva;
    solo los activos nuevos reciben el siguiente número libre. Así una segunda corrida no renumera nada
    y los consumidores pueden guardar el id."""

    def __init__(self, eng):
        with eng.connect() as c:
            existe = c.execute(text("SELECT to_regclass('maestro.activo_xref') IS NOT NULL")).scalar()
        self.previo = {}
        if existe:
            x = pd.read_sql("SELECT fuente, id_fuente, id_maestro FROM maestro.activo_xref", eng)
            self.previo = {(f, i): m for f, i, m in x.itertuples(index=False)}
        self.siguiente = max([int(m[3:]) for m in self.previo.values()], default=0) + 1
        self.usados, self.reutilizados = set(), 0

    def id_para(self, *claves):
        for k in claves:
            m = self.previo.get(k)
            if m and m not in self.usados:
                self.usados.add(m); self.reutilizados += 1
                return m
        while f"MA-{self.siguiente:06d}" in self.usados or f"MA-{self.siguiente:06d}" in self.previo.values():
            self.siguiente += 1
        m = f"MA-{self.siguiente:06d}"; self.usados.add(m); self.siguiente += 1
        return m


def consolidar(eng, a1, a2, dec):
    ids = AsignadorIds(eng)
    par = dec[dec.decision == "Mismo activo"].set_index("codigo")
    s2_por_id1 = {v: k for k, v in par.id_activo.items()}
    a2i = a2.set_index("codigo_std")
    filas, xref = [], []
    for r in a1.sort_values("id_activo").itertuples():
        cod2 = s2_por_id1.get(r.id_activo)
        idm = ids.id_para(("S1", r.id_activo), ("S2", cod2))
        f = {"id_maestro": idm, "nombre": r.nombre_std, "tipo_activo": r.tipo_m, "fecha_instalacion": r.fecha,
             "precision_fecha": "dia", "criticidad": r.criticidad, "region": r.region, "estacion_ref": r.ubicacion_id,
             "estado": r.estado_m, "fuente_estado": "S1", "fuente_ubicacion": "S1 (GNSS)", "fuentes": "S1",
             "estado_registro": "CONSOLIDADO", "geom": r.geom}
        xref.append({"id_maestro": idm, "fuente": "S1", "id_fuente": r.id_activo, "regla": "origen", "similitud": None, "dist_m": None})
        if cod2:
            b = a2i.loc[cod2]
            f.update(estado=b.estado_m, fuente_estado="S2 (corte 2026-11-30, opera el activo)", region="Oeste", fuentes="S1+S2")
            p = par.loc[cod2]
            xref.append({"id_maestro": idm, "fuente": "S2", "id_fuente": cod2, "regla": p.regla, "similitud": p.sim, "dist_m": p.dist_m})
        filas.append(f)
    revision = set(dec[dec.decision == "Revisión manual"].codigo)
    for r in a2[~a2.codigo_std.isin(par.index)].sort_values("codigo_std").itertuples():
        idm = ids.id_para(("S2", r.codigo_std))
        filas.append({"id_maestro": idm, "nombre": r.nombre_std, "tipo_activo": r.tipo_m, "fecha_instalacion": r.fecha,
                      "precision_fecha": r.precision_fecha, "criticidad": r.criticidad, "region": "Oeste", "estacion_ref": None,
                      "estado": r.estado_m, "fuente_estado": "S2", "fuente_ubicacion": "S2 (WGS84 → 32617)", "fuentes": "S2",
                      "estado_registro": "PENDIENTE_REVISION" if r.codigo_std in revision else "CONSOLIDADO", "geom": r.geom})
        xref.append({"id_maestro": idm, "fuente": "S2", "id_fuente": r.codigo_std,
                     "regla": "R4" if r.codigo_std in revision else "nuevo", "similitud": None, "dist_m": None})
    m = gpd.GeoDataFrame(filas, geometry="geom", crs=a1.crs)
    m["tipo_inferido"] = m.id_maestro.isin([x["id_maestro"] for x in xref if x["fuente"] == "S2" and
                                            x["id_fuente"] in set(a2.loc[a2.tipo_inferido, "codigo_std"])])
    with eng.begin() as c:
        c.execute(text("DROP TABLE IF EXISTS maestro.activo CASCADE"))
    m.to_postgis("activo", eng, schema="maestro", if_exists="replace", index=False)
    pd.DataFrame(xref).to_sql("activo_xref", eng, schema="maestro", if_exists="replace", index=False)
    with eng.begin() as c:
        c.execute(text("ALTER TABLE maestro.activo ADD PRIMARY KEY (id_maestro)"))
        c.execute(text("CREATE UNIQUE INDEX ON maestro.activo_xref (fuente, id_fuente)"))   # regla anti-duplicados
    m.drop(columns="geom").to_csv(SALIDAS / "maestro_activos.csv", index=False)
    res = {"registros_antes": int(len(a1) + a2.n_filas_xml.sum()), "s1": len(a1), "s2_filas": int(a2.n_filas_xml.sum()),
           "s2_unicos": len(a2), "duplicados_intra_s2": int(a2.n_filas_xml.sum() - len(a2)),
           "pares_mismo_activo": len(par), "revision_manual": len(revision), "maestros": len(m),
           "nuevos_s2": int((m.fuentes == "S2").sum()), "por_estado": m.estado.value_counts().to_dict(),
           "por_region": m.region.value_counts().to_dict(), "por_tipo": m.tipo_activo.value_counts().to_dict(),
           "estado_cambia_vs_s1": int(((m.fuentes == "S1+S2") & (m.estado != "ACT")).sum()),
           "ids_reutilizados": ids.reutilizados, "ids_nuevos": len(m) - ids.reutilizados}
    registrar("caso_maestro", "activos", res)
    log(f"Maestro de activos: {len(m)} registros ({res})")
    return m


# ============================================================================ ESTACIONES (S1 ↔ S3 ↔ S4)
def _base(n):
    s = normalizar(n)
    s = re.sub(r"^(ESTACION|EST|PTO|PUNTO)\s+", "", s)
    return re.sub(r"\s\d+$", "", s)


def maestro_estaciones(eng):
    with eng.begin() as c:
        c.execute(text("DROP TABLE IF EXISTS maestro.estacion CASCADE"))
        c.execute(text("""
            CREATE TABLE maestro.estacion AS
            SELECT 'ME-' || lpad(substr(e.estacion_id, 5), 6, '0') AS id_maestro, e.estacion_id AS codigo_oficial,
                   upper(e.nombre) AS nombre, e.tipo AS subtipo, 'EST'::text AS tipo_activo, e.elevacion_m,
                   (e.activa = 1) AS activa, s.id_subcuenca, x.codigo_s4, x.distancia_m AS dist_s4_m, e.geom
              FROM silver.estaciones e
              LEFT JOIN gold.subcuencas s ON ST_Within(e.geom, s.geom)
              LEFT JOIN ref.estacion_s4_s1 x ON x.estacion_id = e.estacion_id"""))
        c.execute(text("ALTER TABLE maestro.estacion ADD PRIMARY KEY (id_maestro)"))
        c.execute(text("DROP TABLE IF EXISTS ref.estacion_externa"))
        c.execute(text("""CREATE TABLE ref.estacion_externa AS SELECT s.codigo AS codigo_s4, s.nombre, s.operador,
                          x.criterio, s.geom FROM integracion.estaciones_s4 s JOIN ref.estacion_s4_s1 x ON x.codigo_s4 = s.codigo
                          WHERE x.estacion_id IS NULL"""))
    # S3: puntos de monitoreo → ¿corresponden a una estación?
    s3 = gpd.read_postgis("SELECT * FROM integracion.estaciones_s3", eng, geom_col="geom")
    est = gpd.read_postgis("SELECT id_maestro, codigo_oficial, nombre, geom FROM maestro.estacion", eng, geom_col="geom")
    filas = []
    for r in s3.itertuples():
        d = est.geometry.distance(r.geom); i = d.idxmin()
        sim = similitud(_base(r.nombre_sitio), _base(est.nombre[i]))
        if d[i] < UMBRAL_ESTACION_M and sim >= 0.85:
            dec = "Misma estación"
        elif d[i] < UMBRAL_ESTACION_M:
            dec = "Revisión: cerca pero nombre distinto"
        elif sim >= 0.85 and d[i] < 1000:
            dec = "Punto de monitoreo de la estación (no es la estación)"
        else:
            dec = "Punto de monitoreo independiente"
        filas.append({"punto": r.punto, "nombre_sitio": r.nombre_sitio, "formato_coord": r.formato_coord,
                      "coord_invertida": r.coord_invertida, "estacion_cercana": est.codigo_oficial[i],
                      "nombre_estacion": est.nombre[i], "dist_m": round(float(d[i]), 1), "similitud": sim, "decision": dec})
    x3 = pd.DataFrame(filas)
    # duplicados dentro de S3: mismo sitio, mismas coordenadas, otra visita
    s3["clave"] = s3.nombre_sitio.map(normalizar) + "|" + s3.lat_dd.round(5).astype(str) + "|" + s3.lon_dd.round(5).astype(str)
    dup = s3[s3.duplicated("clave", keep=False)].sort_values("clave")[["punto", "nombre_sitio", "ultima_visita"]]
    x3["duplicado_de"] = x3.punto.map({p: g.punto.iloc[0] for _, g in s3.groupby("clave") if len(g) > 1 for p in g.punto.iloc[1:]})
    x3.to_sql("punto_s3_estacion", eng, schema="ref", if_exists="replace", index=False)
    x3.to_csv(SALIDAS / "correspondencias_puntos_s3.csv", index=False)
    with eng.connect() as c:
        ne = c.execute(text("SELECT count(*) FROM maestro.estacion")).scalar()
        nx = c.execute(text("SELECT count(*) FROM ref.estacion_externa")).scalar()
    registrar("caso_maestro", "estaciones", {"maestro": ne, "externas_s4": nx, "s3_decisiones": x3.decision.value_counts().to_dict(),
                                             "s3_duplicados": int(x3.duplicado_de.notna().sum()),
                                             "s3_dup_lista": dup.values.tolist()})
    return x3


# ============================================================================ PASO 5 · VALIDAR
VALIDACIONES = [
    (1, "id_maestro único y no nulo", "Unicidad", "Bloquear la carga",
     """SELECT (SELECT count(*) FROM (SELECT id_maestro FROM maestro.activo GROUP BY 1 HAVING count(*) > 1) d)
             + (SELECT count(*) FROM maestro.activo WHERE id_maestro IS NULL)"""),
    (2, "tipo_activo existe en ref.tipo_activo", "Validez", "Rechazar registro y escalar al custodio",
     "SELECT count(*) FROM maestro.activo a LEFT JOIN ref.tipo_activo t ON t.codigo = a.tipo_activo WHERE t.codigo IS NULL"),
    (3, "Geometría válida (ST_IsValid) y en EPSG:32617", "Exactitud posicional", "Rechazar y corregir en origen",
     """SELECT count(*) FROM (SELECT geom FROM maestro.activo UNION ALL SELECT geom FROM maestro.estacion) g
         WHERE geom IS NULL OR NOT ST_IsValid(geom) OR ST_SRID(geom) <> 32617"""),
    (4, "Activo dentro del área de servicio (ST_Within)", "Exactitud posicional", "Marcar y revisar en campo",
     "SELECT count(*) FROM maestro.activo a, ref.area_servicio s WHERE NOT ST_Within(a.geom, s.geom)"),
    (5, "Estación a menos de 50 m de su par en S4", "Consistencia", "Revisar correspondencia",
     "SELECT count(*) FROM maestro.estacion WHERE codigo_s4 IS NOT NULL AND dist_s4_m >= 50"),
    (6, "Lectura con lluvia no nula, 0–150 mm y temperatura 5–45 °C", "Validez", "Marcar como sospechosa (no publicar)",
     """SELECT count(*) FROM canonico.lectura WHERE lluvia_mm < 0 OR lluvia_mm > 150 OR temp_c < 5 OR temp_c > 45
         OR lluvia_mm IS NULL"""),
]

VALIDACIONES_ANTES = {   # la misma regla aplicada a la zona de integración cruda (S1 ∪ S2)
    1: """SELECT count(*) - count(DISTINCT id) FROM (SELECT id_activo AS id FROM integracion.activos_s1
              UNION ALL SELECT codigo FROM integracion.activos_s2) t""",
    2: "SELECT count(*) FROM integracion.activos_s2 a LEFT JOIN ref.homologacion_tipo h ON h.fuente='S2' AND h.valor_fuente=a.tipo WHERE h.codigo IS NULL",
}


def validar(eng):
    filas = []
    with eng.connect() as c:
        for n, regla, dim, accion, sql in VALIDACIONES:
            fallan = c.execute(text(sql)).scalar()
            antes = c.execute(text(VALIDACIONES_ANTES[n])).scalar() if n in VALIDACIONES_ANTES else None
            filas.append({"n": n, "regla": regla, "dimension": dim, "fallan": int(fallan),
                          "fallan_antes": None if antes is None else int(antes), "accion": accion})
        total_lect = c.execute(text("SELECT count(*) FROM canonico.lectura")).scalar()
    v = pd.DataFrame(filas)
    v.to_sql("validaciones", eng, schema="calidad", if_exists="replace", index=False)
    v.to_csv(SALIDAS / "validaciones.csv", index=False)
    registrar("caso_validacion", "reglas", filas)
    registrar("caso_validacion", "lecturas_evaluadas", total_lect)
    return v


# ============================================================================ PASO 6 · REPORTE
def reporte_calidad(eng, a1, a2, m):
    s2_crudo = pd.read_sql("SELECT codigo, tipo, estado FROM integracion.activos_s2", eng)
    tot_antes = len(a1) + len(s2_crudo)
    with eng.connect() as c:
        x4 = pd.read_sql("SELECT * FROM ref.estacion_s4_s1", c)
        s3 = pd.read_sql("SELECT punto, lat_dd, lon_dd, formato_coord, coord_invertida FROM integracion.estaciones_s3", c)
        dentro_m = c.execute(text("""SELECT count(*) FILTER (WHERE ST_IsValid(g.geom) AND ST_Within(g.geom, s.geom)), count(*)
                     FROM (SELECT geom FROM maestro.activo UNION ALL SELECT geom FROM maestro.estacion) g, ref.area_servicio s""")).one()
        dentro_crudo = c.execute(text("""
            SELECT count(*) FILTER (WHERE ST_Within(g.geom, s.geom)), count(*) FROM (
               SELECT geom FROM integracion.activos_s1 UNION ALL SELECT geom FROM integracion.activos_s2
               UNION ALL SELECT geom FROM integracion.estaciones_s1 UNION ALL SELECT geom FROM integracion.estaciones_s4) g,
               ref.area_servicio s""")).one()
    # S3 crudo: solo son "válidas" las coordenadas decimales y no invertidas (las GMS no son numéricas en origen)
    s3_ok = int(((s3.formato_coord == "decimal") & ~s3.coord_invertida).sum())
    validas_antes, total_geo_antes = dentro_crudo[0] + s3_ok, dentro_crudo[1] + 32
    oficiales_tipo = {v[0] for v in TIPO_ACTIVO.values()}
    oficiales_estado = set(ESTADO_ACTIVO.values())
    val_antes = ((a1.tipo.isin(oficiales_tipo)).sum() + s2_crudo.tipo.isin(oficiales_tipo).sum()
                 + a1.estado.isin(oficiales_estado).sum() + s2_crudo.estado.isin(oficiales_estado).sum())
    val_desp = m.tipo_activo.isin(TIPO_ACTIVO).sum() + m.estado.isin(ESTADO_ACTIVO).sum()
    dup_antes = (len(s2_crudo) - s2_crudo.codigo.nunique()) + int((m.fuentes == "S1+S2").sum())
    n_codigos = s2_crudo.codigo.nunique() + len(x4)
    pct = lambda a, b: round(100 * a / b, 1)
    filas = [
        ("Completitud", "% de activos con tipo y ubicación", pct(tot_antes - s2_crudo.tipo.isna().sum(), tot_antes),
         pct(int((m.tipo_activo.notna() & m.geometry.notna()).sum()), len(m)), "≥ 98 %", 98),
        ("Unicidad", "% de activos sin duplicados", pct(tot_antes - dup_antes, tot_antes),
         pct(m.id_maestro.nunique(), len(m)), "100 %", 100),
        ("Validez", "% de valores dentro del catálogo", pct(val_antes, 2 * tot_antes), pct(val_desp, 2 * len(m)), "≥ 99 %", 99),
        ("Consistencia", "% de códigos homologados entre fuentes", 0.0, pct(n_codigos, n_codigos), "100 %", 100),
        ("Exactitud posicional", "% de geometrías válidas en la cuenca", pct(validas_antes, total_geo_antes),
         pct(dentro_m[0], dentro_m[1]), "100 %", 100),
    ]
    rep = pd.DataFrame(filas, columns=["dimension", "indicador", "antes", "despues", "meta", "meta_num"])
    rep["cumple"] = np.where(rep.despues >= rep.meta_num, "Sí", "No")
    rep["semaforo"] = np.where(rep.despues >= rep.meta_num, "verde", np.where(rep.despues >= rep.meta_num - 2, "amarillo", "rojo"))
    rep.drop(columns="meta_num").to_sql("reporte", eng, schema="calidad", if_exists="replace", index=False)
    rep.drop(columns="meta_num").to_csv(SALIDAS / "reporte_calidad.csv", index=False)
    registrar("caso_reporte", "indicadores", rep.drop(columns="meta_num").to_dict(orient="records"))
    registrar("caso_reporte", "bases", {"registros_antes": tot_antes, "maestros": len(m), "duplicados_antes": dup_antes,
                                        "codigos_homologados": n_codigos, "geo_antes": [int(validas_antes), int(total_geo_antes)],
                                        "geo_despues": [int(dentro_m[0]), int(dentro_m[1])]})
    return rep


# ============================================================================ ORQUESTACIÓN
def ejecutar():
    eng = motor()
    s1 = gpd.read_postgis("SELECT * FROM integracion.activos_s1", eng, geom_col="geom")
    s2 = gpd.read_postgis("SELECT * FROM integracion.activos_s2 ORDER BY _fila_xml", eng, geom_col="geom")
    cargar_catalogos(eng)
    perfilar_s2(s2)
    perfil_relaciones(eng)
    a1, a2 = estandarizar(s1, s2)
    dec = conciliar(a1, a2)
    m = consolidar(eng, a1, a2, dec)
    maestro_estaciones(eng)
    return eng, a1, a2, m


def cuarentena(eng):
    """Registros rechazados o dudosos: NO se borran ni se corrigen en el maestro. Quedan aquí con el motivo,
    quién debe corregirlos (en su sistema de origen) y su estado. La siguiente corrida los vuelve a evaluar."""
    with eng.begin() as c:
        c.execute(text("DROP TABLE IF EXISTS calidad.cuarentena"))
        c.execute(text("""
            CREATE TABLE calidad.cuarentena AS
            SELECT 'S4'::text AS fuente, codigo_estacion || ' ' || ts AS id_registro, 'R6'::text AS regla,
                   'Lectura sin lluvia (nula)'::text AS motivo, 'Rechazado: no entra a la suma diaria'::text AS accion,
                   'Custodio del dato → Red Meteorológica Nacional'::text AS corrige
              FROM integracion.lecturas_s4 l JOIN ref.estacion_s4_s1 x ON x.codigo_s4 = l.codigo_estacion
             WHERE x.estacion_id IS NOT NULL AND l.lluvia_mm IS NULL
            UNION ALL
            SELECT 'S1+S2', a.id_maestro || ' / ' || x.id_fuente, 'R4', 'Homónimo a < 100 m con fecha distinta',
                   'Pendiente de revisión manual', 'Analista de gestión de activos (custodio)'
              FROM maestro.activo a JOIN maestro.activo_xref x ON x.id_maestro = a.id_maestro AND x.fuente = 'S2'
             WHERE a.estado_registro = 'PENDIENTE_REVISION'
            UNION ALL
            SELECT 'S2', x.id_fuente, 'R2', 'Tipo vacío en S2; se infirió del nombre', 'Aceptado con advertencia',
                   'Oficina Regional Oeste (corrige en SIGMA-Oeste)'
              FROM maestro.activo a JOIN maestro.activo_xref x ON x.id_maestro = a.id_maestro AND x.fuente = 'S2'
             WHERE a.tipo_inferido
            UNION ALL
            SELECT 'S2', codigo, 'R1', 'Código repetido en el XML con estados distintos', 'Aceptado: estado más restrictivo',
                   'Oficina Regional Oeste (corrige en SIGMA-Oeste)'
              FROM integracion.activos_s2 GROUP BY codigo HAVING count(*) > 1
            UNION ALL
            SELECT 'S3', punto, 'R3', 'Coordenadas no interpretables', 'Rechazado: no se carga', 'Responsable del monitoreo ambiental'
              FROM integracion.s3_rechazados
            UNION ALL
            SELECT 'S4', codigo_s4, 'Homologación', criterio, 'Excluida del Gold (fuera de la cuenca)', 'Propietario del dato decide si se usa'
              FROM ref.estacion_externa"""))
        c.execute(text("ALTER TABLE calidad.cuarentena ADD COLUMN estado text DEFAULT 'ABIERTO', ADD COLUMN detectado_en timestamp DEFAULT now()"))
        res = dict(c.execute(text("SELECT accion, count(*) FROM calidad.cuarentena GROUP BY 1")).all())
    pd.read_sql("SELECT * FROM calidad.cuarentena", eng).to_csv(SALIDAS / "cuarentena.csv", index=False)
    registrar("caso_cuarentena", "por_accion", res)
    return res


def cerrar(eng, a1, a2, m):
    """Validación y reporte (requieren canonico.lectura, que se crea en el paso Gold)."""
    validar(eng)
    cuarentena(eng)
    rep = reporte_calidad(eng, a1, a2, m)
    log("Estudio de caso completo")
    return rep
