"""Llena el cuaderno PDF editable con los resultados del pipeline (salidas/resultados.json)."""
import json
import math
import sys
from pathlib import Path

import pymupdf

RAIZ = Path(__file__).resolve().parents[1]
R = json.loads((RAIZ / "salidas" / "resultados.json").read_text(encoding="utf-8"))
ORIGEN, DESTINO = Path(sys.argv[1]), Path(sys.argv[2])

n = lambda x: f"{x:,}".replace(",", " ")          # 10 080
pc = lambda x: f"{x:.1f} %".replace(".", ",")      # 99,5 %
ind = {i["dimension"]: i for i in R["caso_reporte"]["indicadores"]}
val = {v["n"]: v for v in R["caso_validacion"]["reglas"]}
rel = R["caso_perfil"]["relaciones"]
perf = {p["columna"]: p for p in R["caso_perfil"]["s2"]}
mae = R["caso_maestro"]["activos"]
api = R["lab2_api"]
ogc = R["lab2_ogc"]["s5"]
fic = R["metadatos"]["ficha"]
pq = R["lab1_s6"]["parquet"]
csv_mb = sum(p["csv_gz_mb"] for p in pq) / len(pq); pq_mb = sum(p["parquet_mb"] for p in pq) / len(pq)
csv_s = sum(p["csv_seg"] for p in pq) / len(pq); pq_s = sum(p["parquet_seg"] for p in pq) / len(pq)
bb = ogc["bbox_cuenca"]
# La velocidad varía según la carga de la máquina: se informa un piso redondeado a múltiplos de 5, no una cifra falsamente exacta
VECES = f"más de {int((csv_s / pq_s) // 5 * 5)} veces"

V = {
    # ---------------------------------------------------------------- portada
    "p01_001": "Jorge F. Rodríguez C.", "p01_003": "jfrodriguez@umip.ac.pa", "p01_005": "Samuel Díaz Correa",
    "p01_006": "23 de diciembre de 2026",
    # ---------------------------------------------------------------- 1.1 diagnóstica
    "p06_007": "Integrar es reunir datos de varias fuentes en un mismo lugar; interoperar es que los sistemas se entiendan entre sí "
               "(mismo significado, códigos y unidades) sin intervención manual. Copiar S2 a PostGIS es integrar; saber que BOM-0016 "
               "y ACT-0016 son el mismo activo es interoperar.",
    "p06_008": "Interfaz web que expone recursos por URL y métodos HTTP (GET, POST, PUT, DELETE), casi siempre en JSON. Sí: con Python "
               "(requests) y curl; en el curso, la API S4 con clave en encabezado, paginación y reintentos.",
    "p06_009": "Las coordenadas no coinciden: grados (≈ -80,5; 8,4) frente a metros (≈ 550 000; 930 000). La unión espacial no "
               "encuentra nada o ubica los puntos en otra parte del mundo y las distancias no tienen sentido. Hay que transformar a un "
               "solo CRS (to_crs / ST_Transform) antes de unir.",
    "p06_010": "Nombres de estaciones y sitios (Río/Rio, El Caño/El Cano, abreviaturas), formatos de fecha (dd/mm/aaaa vs aaaa-mm-dd) "
               "y husos horarios (UTC vs hora local) en las series hidrometeorológicas y de nivel del mar.",
    # ---------------------------------------------------------------- 1.2 patrones
    "p07_001": "Hub (lotes ETL)", "p07_002": "Carga nocturna al concentrador PostGIS, que transforma y distribuye a todos",
    "p07_003": "Virtualización", "p07_004": "Consulta ocasional de S5 en su origen (OGC API, bbox) sin copiar los polígonos",
    "p07_005": "Hub + Servicios", "p07_006": "Un maestro central publicado por API/OGC: evita 8 integraciones punto a punto",
    # ---------------------------------------------------------------- 1.3 niveles
    "p07_007": "Sintáctica", "p07_008": "pd.read_xml(xpath='.//activo') → tabla integracion.activos_s2",
    "p07_009": "Semántica", "p07_010": "Catálogo ref.tipo_activo: BOMBA CENTRIF. y B-CEN → BOM (Bomba)",
    "p07_011": "Semántica", "p07_012": "Convertir UTC → America/Panama (UTC−5) al cargar; se guarda también fecha_utc",
    "p07_013": "Organizacional", "p07_014": "Acuerdo de intercambio firmado por los propietarios del dato de ambas oficinas",
    # ---------------------------------------------------------------- Lab 1 · A inventario
    "p08_001": "Oficina Regional Oeste", "p08_002": "XML", "p08_003": "230 filas (226 activos) · nocturna", "p08_004": "4326",
    "p08_005": "codigo BOM-####", "p08_006": "Media: 4 códigos repetidos, 8 sin tipo, 3 formatos de fecha",
    "p08_007": "Monitoreo ambiental", "p08_008": "CSV / Excel", "p08_009": "32 puntos · por visita", "p08_010": "4326 dec./GMS",
    "p08_011": "punto PM-##", "p08_012": "Baja: 6 en GMS, 1 lat/long invertida, 3 duplicados",
    "p08_013": "Red Meteorológica Nacional", "p08_014": "API REST JSON", "p08_015": "30 estaciones · 10 080 lecturas horarias",
    "p08_016": "4326", "p08_017": "PAN-HM-###", "p08_018": "Media: UTC, 52 lluvias nulas, 4 estaciones externas",
    "p08_019": "Agencia Ambiental", "p08_020": "OGC API · GeoJSON", "p08_021": "7 polígonos · revisión anual", "p08_022": "CRS84",
    "p08_023": "zone_id ZP-##", "p08_024": "Alta en geometría; atributos en inglés",
    "p08_025": "Equipo de datos", "p08_026": "Parquet por año", "p08_027": "701 440 lecturas 2020–2025 · cada 3 h",
    "p08_028": "— (por estación)", "p08_029": "estacion + fecha_hora", "p08_030": "Alta; el esquema cambia en 2025",
    # ---------------------------------------------------------------- B formatos
    "p08_031": "Semiestructurado; tipos básicos", "p08_032": "No nativa (atributos)", "p08_033": "Estándar de las APIs; admite anidar",
    "p08_034": "Respuestas de la API S4 y de la API HidroDatos",
    "p08_035": "Etiquetas; esquema XSD opcional", "p08_036": "No (lat/long como etiquetas)", "p08_037": "Autodescriptivo y validable",
    "p08_038": "S2 · activos_oeste.xml",
    "p08_039": "Columnar con esquema y tipos", "p08_040": "No nativa (GeoParquet sí)",
    "p08_041": f"{round((1 - pq_mb / csv_mb) * 100)} % menos espacio y se lee {VECES} más rápido que CSV.gz",
    "p08_042": "Histórico S6 2020–2025",
    "p08_043": "JSON + geometría", "p08_044": "Sí (CRS84 lon/lat)", "p08_045": "Estándar web; lo leen QGIS y navegadores",
    "p08_046": "S5 zonas y respuestas del OGC API",
    "p08_047": "SQLite con esquema, tipos e índices", "p08_048": "Sí (varias capas, cualquier CRS)", "p08_049": "Un solo archivo con varias capas",
    "p08_050": "Entrega a usuarios de QGIS (hidrodatos_publico.gpkg)",
    "p08_051": f"S6 está en Parquet porque son 701 440 lecturas: el formato columnar guarda el esquema y los tipos (la fecha como timestamp, "
               f"no texto), pesa {csv_mb:.2f} → {pq_mb:.2f} MB por año y se lee {VECES} más rápido; además permite leer "
               "solo las columnas necesarias. A un usuario de QGIS le entregaría un GeoPackage (estaciones, subcuencas y zonas en un solo "
               "archivo) o la conexión al OGC API – Features.",
    # ---------------------------------------------------------------- C modelo canónico
    "p09_001": "nombre, subtipo, elevación, activa, subcuenca, geom", "p09_002": "S1 (referencia), S3, S4",
    "p09_003": "ME-000001 (alias EST-###, PAN-HM-###)",
    "p09_004": "estación, ts local, lluvia_mm, nivel_m, temp_c, fuente", "p09_005": "S6, S4", "p09_006": "estacion_id + ts + fuente",
    "p09_007": "nombre, categoría (ES), estado legal, área, geom", "p09_008": "S5", "p09_009": "ZP-## (origen único)",
    "p09_010": "Propietario y custodio definidos; catálogos en ref.*; linaje en cada fila (_fuente, _cargado_en)",
    "p09_011": "Datos compartidos por API con OpenAPI y no por correo; acceso con clave y bitácora",
    "p09_012": "OGC API – Features (CRS84), GeoJSON, ISO 19115-1/19119; EPSG:32617 de trabajo",
    "p09_013": (
        "PATRÓN: HUB (concentrador PostGIS) para integrar + SERVICIOS para publicar\n"
        "FUENTES --> ZONA DE INTEGRACIÓN (PostGIS · esquema integracion · EPSG:32617)\n"
        "  S1 PostGIS: SQL · hub diario          S2 XML: lote nocturno · hub          S3 CSV: lote · GMS→decimal\n"
        "  S4 API REST: HTTPS + clave · JSON paginado     S5 OGC API: GeoJSON CRS84 · bbox     S6 Parquet: lote por año\n"
        "ZONA DE INTEGRACIÓN --> MAESTRO (estandarizar · catálogos ref.* · conciliar R1–R4)\n"
        "  maestro.activo (1 634) · maestro.estacion (40) · ref.estacion_s4_s1 · ref.estacion_externa\n"
        "MAESTRO --> GOLD:  canonico.lectura (S6 + S4, hora local) → gold.lluvia_subcuenca_diaria (12 subcuencas)\n"
        "SERVICIOS:  API REST /v1 (JSON · X-API-Key · OpenAPI)  ·  OGC API – Features /ogc (GeoJSON CRS84)  ·  GeoPackage\n"
        "CONSUMIDORES:  Operaciones (API lluvia) · Planificación (OGC + QGIS) · 8 áreas (maestro por API) · Dirección (reporte de calidad)"),
    # ---------------------------------------------------------------- D matriz de mapeo
    "p10_001": "texto", "p10_002": "geometría", "p10_003": "G + M/60 + S/3600 (O/S negativos); corregir lat/long invertidas; 4326 → 32617",
    "p10_004": "texto ISO", "p10_005": "timestamp", "p10_006": "to_datetime(utc=True) → America/Panama (UTC−5); se guarda también fecha_utc",
    "p10_007": "texto", "p10_008": "texto", "p10_009": "Tabla ref.estacion_s4_s1 (nombre + < 50 m); 4 externas sin par",
    "p10_010": "real", "p10_011": "real", "p10_012": "rename precip → lluvia_mm (esquema v1 2020–2024); 2025 ya trae lluvia_mm",
    "p10_013": "S2 · <estado>", "p10_014": "texto", "p10_015": "activo.estado", "p10_016": "texto",
    "p10_017": "Activo/activo/ACT/1 → ACT; Inactivo → INA; FUERA DE SERVICIO → FDS",
    "p10_018": "S2 · <fecha_instalacion>", "p10_019": "texto", "p10_020": "activo.fecha_instalacion", "p10_021": "fecha",
    "p10_022": "dd/mm/aaaa, aaaa-mm-dd y aaaa-mm (día 1 + precisión «mes»)",
    # ---------------------------------------------------------------- E carga
    "p10_023": "230", "p10_024": "230", "p10_025": "0 · se cargan los 4 códigos repetidos; se resuelven en el Estudio de Caso",
    "p10_026": "32", "p10_027": "32", "p10_028": "0 · 6 GMS convertidos y 1 lat/long invertida corregida; 3 duplicados se conservan",
    "p10_029": "7", "p10_030": "7", "p10_031": "0 · descargadas del OGC API; CRS84 → 32617 (área ± 0,05 %)",
    # ---------------------------------------------------------------- 2.1 API REST
    "p11_001": "Crear un recurso", "p11_002": "POST /estaciones/EST-014/lecturas  (lectura en el cuerpo JSON)",
    "p11_003": "Actualizar (PUT completo, PATCH parcial)", "p11_004": "PATCH /activos/MA-001635  {\"estado\": \"INA\"}",
    "p11_005": "Eliminar un recurso", "p11_006": "DELETE /estaciones/EST-030/lecturas?desde=2026-10-18 (solo administrador)",
    "p11_007": "Recurso creado", "p11_008": "Leer el id o el encabezado Location devuelto",
    "p11_009": "Solicitud inválida", "p11_010": "Corregir parámetros (p. ej. limite > 1000 en S4); no reintentar igual",
    "p11_011": "Sin autenticación / sin permiso", "p11_012": "Revisar X-API-Key o pedir acceso; no reintentar",
    "p11_013": "Recurso no encontrado", "p11_014": "Verificar el código (PAN-HM-999 no existe); registrar y seguir",
    "p11_015": "Demasiadas solicitudes", "p11_016": "Esperar Retry-After (60 s en S4) y reintentar",
    "p11_017": "Error / servicio no disponible", "p11_018": "Reintentar con espera (Retry-After o exponencial); alertar si persiste",
    "p11_019": "El servidor identifica al consumidor con un secreto. En S4: encabezado X-API-Key leído de METEO_API_KEY; sin clave 401, clave inválida 403.",
    "p11_020": "Partir la respuesta en bloques. S4 usa pagina y limite (máx. 1000): 10 080 lecturas = 11 páginas; total_paginas indica cuándo parar.",
    "p11_021": "Máximo de solicitudes por ventana. S4: 30 por minuto por clave; al excederlo responde 429 con Retry-After (60 s).",
    # ---------------------------------------------------------------- Lab 2 · A pruebas
    "p12_001": "Postman", "p12_002": str(api["pruebas"]["pagina_1"]["codigo"]), "p12_003": n(api["pruebas"]["pagina_1"]["registros"]),
    "p12_004": f"total_registros {n(api['pruebas']['pagina_1']['total_registros'])} · {api['pruebas']['pagina_1']['total_paginas']} páginas",
    "p12_005": "200", "p12_006": n(api["descarga"]["registros"]), "p12_007": "11 páginas, 0 duplicados; UTC → local 18–31 oct",
    "p12_008": "Python", "p12_009": "429", "p12_010": "0", "p12_011": "Al pasar de 30 solicitudes/min; Retry-After 60 s",
    "p12_012": "PAN-HM-120", "p12_013": "Quebrada Honda", "p12_014": "EST-002", "p12_015": "Mismo nombre y 16,5 m (el número NO coincide)",
    "p12_016": "PAN-HM-105", "p12_017": "Santiago Norte", "p12_018": "— (externa)", "p12_019": "Sin par: a 52 km de la cuenca → ref.estacion_externa",
    # ---------------------------------------------------------------- B servicios OGC
    "p13_001": "Entidades con geometría y atributos", "p13_017": "estaciones", "p13_002": "QGIS / GeoPandas",
    "p13_003": "Teselas precalculadas (imagen)", "p13_004": "?service=WMTS&request=GetCapabilities  (luego GetTile por capa)",
    "p13_005": "QGIS / visor web", "p13_006": "Entidades GeoJSON como recursos web",
    "p13_018": "zonas_proteccion", "p13_019": "cuenca*", "p13_007": "Python requests / QGIS",
    "p13_008": "OGC API – Features (o WFS): devuelve atributos + geometría; WMS/WMTS solo imagen",
    "p13_009": "Ofrece solo CRS84 (lon/lat WGS84); se pidió CRS84 y se reproyectó a EPSG:32617",
    "p13_010": f"{ogc['en_bbox']} de {ogc['total']} ({ogc['ids_en_bbox'][0]} a {ogc['ids_en_bbox'][-1]}); ZP-07 queda fuera. *bbox={bb[0]},{bb[1]},{bb[2]},{bb[3]}",
    "p13_011": "CRS84 (EPSG:4326)", "p13_012": "EPSG:32617", "p13_013": "GeoPandas · to_crs", "p13_014": "Área recalculada = area_ha (± 0,05 %)",
    "p13_015": "GeoPandas · to_crs", "p13_016": "40 puntos; lon −80,58 a −80,23; lat 8,33 a 8,60",
    "p13_020": f"{R['lab2_crs']['ejercicio_gms']['lat']:.4f}", "p13_021": f"{R['lab2_crs']['ejercicio_gms']['lon']:.4f}",
    # ---------------------------------------------------------------- C/D verificación
    "p14_001": "Sin GeoServer en mi entorno: 40 puntos verificados en /ogc",
    "p14_002": "12 polígonos con nombre (/ogc, CRS84)", "p14_003": "200 · 14 filas (18–31 oct 2026)",
    "p14_004": "404 · «Sin datos para la subcuenca SC-99…»",
    # ---------------------------------------------------------------- metadatos
    "p15_007": fic["titulo"], "p15_008": ", ".join(fic["palabras_clave"]),
    "p15_009": "Equipo de datos HidroDatos (custodio) · datos@hidrodatos.example",
    "p15_010": ", ".join(f"{v:.4f}" for v in fic["bbox_crs84"]) + " (CRS84)",
    "p15_011": "Almacenamiento EPSG:32617; publicación CRS84 (lon/lat)",
    "p15_012": "S1 silver + S4 API (UTC→local, PAN-HM→EST) + S6 Parquet (precip→lluvia_mm); suma diaria y promedio por subcuenca",
    "p15_013": "Publicado 2026-12-19 · carga diaria nocturna; datos 2020-01-01 a 2026-10-31",
    "p15_014": "Estaciones y lluvia: uso interno con clave; activos (infraestructura crítica) no se publican",
    "p15_015": "OGC API – Features Parte 1 (Core, GeoJSON) 1.0 + API REST OpenAPI 3.0.3",
    "p15_016": "/ogc/collections, /items?bbox&limit&offset, /items/{id}; /v1/estaciones, /v1/subcuencas/{id}/lluvia",
    "p15_017": "http://localhost:8300/ogc  ·  /v1  ·  documentación en /docs",
    # ---------------------------------------------------------------- Estudio de caso
    "p16_001": "Una parte importante de S2 (cerca de un tercio) ya existe en S1 con otro código. Creemos que el nombre estandarizado y la "
               "ubicación bastarán para conciliarlos y que el maestro quedará entre 1 600 y 1 700 activos.",
    "p17_001": "texto", "p17_002": "0 %", "p17_003": str(perf["nombre"]["distintos"]), "p17_004": f"{perf['nombre']['min']}–{perf['nombre']['max']} car.",
    "p17_005": "A A A A A 9", "p17_006": perf["nombre"]["hallazgo"],
    "p17_007": "texto", "p17_008": pc(perf["tipo"]["pct_nulos"]), "p17_009": str(perf["tipo"]["distintos"]), "p17_010": "—",
    "p17_011": "A. / A-A", "p17_012": perf["tipo"]["hallazgo"],
    "p17_013": "texto (fecha)", "p17_014": "0 %", "p17_015": str(perf["fecha_instalacion"]["distintos"]),
    "p17_016": f"{perf['fecha_instalacion']['min']} / {perf['fecha_instalacion']['max']}",
    "p17_017": f"99/99/9999 ({perf['fecha_instalacion']['pct_patron']:.0f} %)", "p17_018": perf["fecha_instalacion"]["hallazgo"],
    "p17_019": "numérico", "p17_020": "0 %", "p17_021": str(perf["latitud"]["distintos"]),
    "p17_022": "8,325–8,600 / −80,582 a −80,418", "p17_023": "9.999999", "p17_024": "Decimal WGS84; todos dentro de la cuenca",
    "p17_025": "texto", "p17_026": "0 %", "p17_027": str(perf["estado"]["distintos"]), "p17_028": "—",
    "p17_029": f"A ({perf['estado']['pct_patron']:.0f} %)", "p17_030": perf["estado"]["hallazgo"],
    "p17_031": f"{n(rel['s4_estacion_maestro']['cumplen'])} de {n(rel['s4_estacion_maestro']['total'])}",
    "p17_032": n(rel["s4_estacion_maestro"]["huerfanos"]), "p17_033": "0 sin homologar; los 1 344 son de 4 estaciones externas",
    "p17_034": f"{rel['s2_tipo_catalogo']['cumplen']} de {rel['s2_tipo_catalogo']['total']}", "p17_035": str(rel["s2_tipo_catalogo"]["huerfanos"]),
    "p17_036": "8 vacíos; se infieren del nombre",
    "p17_037": f"{rel['estacion_subcuenca']['cumplen']} de {rel['estacion_subcuenca']['total']}", "p17_038": "0",
    "p17_039": "EST-038 «Quebrada Honda 4» cae en Cerro Azul",
    "p17_040": "1. Duplicados entre fuentes que no se ven a simple vista: 92 de los 226 activos de S2 ya están en S1 con otro código, y hay "
               "homónimos (mismo nombre, otro activo) a 58–470 m. Nombre + tipo no bastan: se necesita la fecha de instalación.\n"
               "2. S2 no tiene estándar de captura: 6 variantes de estado, 16 códigos de tipo propios (8 vacíos), 3 formatos de fecha "
               "(35 solo con mes) y 4 códigos repetidos con estados contradictorios.\n"
               "3. Coordenadas heterogéneas: en S3 hay 6 puntos en GMS, 1 con lat/long invertidas y 3 duplicados; en S4, 4 estaciones fuera "
               "de la cuenca y 52 lecturas sin lluvia.",
    "p18_001": "Prefijo en mayúsculas + guion + 4 dígitos", "p18_002": "BOM-0042",
    "p18_003": "dd/mm/aaaa → ISO; aaaa-mm → día 1 + precisión «mes»", "p18_004": "2019-10-03",
    "p18_005": "GMS → decimal (O/S negativos); invertidas se corrigen; → 32617", "p18_006": "8,4700 (lat)",
    "p18_007": "Catálogo ref.estado_activo: ACT, INA, FDS", "p18_008": "ACT (Activo)",
    "p18_009": "Válvula", "p18_010": "VLV, VALV.", "p18_011": "—",
    "p18_012": "Hidrom., Meteor., Pluviom. (subtipos)", "p18_013": "—", "p18_014": "Est., Estacion, Pto., nombre de sitio",
    "p18_015": "GEN", "p18_016": "Generador", "p18_017": "Generador", "p18_018": "GEN, GEN. DIESEL", "p18_019": "—",
    "p18_020": "SNV", "p18_021": "Sensor de nivel", "p18_022": "Sensor de nivel", "p18_023": "SENSOR NIV., SENS-NIV", "p18_024": "—",
    "p18_025": "Jefatura de Operaciones (dueña del inventario)",
    "p18_026": "Analista de gestión de activos", "p18_027": "Mantiene catálogos, resuelve la revisión manual y vigila la calidad",
    "p18_028": "Equipo de datos", "p18_029": "Opera el pipeline, las reglas, la API y el monitoreo",
    "p18_030": "Ubicación, tipo, fecha y criticidad: S1 (validado con GNSS y catálogo oficial). Estado: S2 para la región oeste "
               "(corte más reciente, 2026-11-30, y es quien opera esos activos). Activos nuevos: S2 estandarizado.",
    "p19_001": "Mismo activo (exige misma fecha)", "p19_002": "Mismo activo (si la fecha no se contradice)",
    "p19_003": "Aproximada con conflicto", "p19_004": "Nombre + distancia + fecha", "p19_005": "≥ 0.90, < 100 m, fecha distinta",
    "p19_006": "ACT-0016 · VALVULA DE ALIVIO QUEBRADA HONDA 2", "p19_007": "BOM-0016 · VALVULA DE ALIVIO QUEBRADA HONDA 2",
    "p19_008": "1.00", "p19_009": "25,7", "p19_010": "R1", "p19_011": "Mismo activo",
    "p19_012": "ACT-1051 · BOMBA DOSIFICADORA RIO GRANDE ALTO 4 B", "p19_013": "BOM-5086 · BOMBA DOSIFICADORA R. GRANDE ALTO 4 B OESTE",
    "p19_014": "1.00", "p19_015": "145,2", "p19_016": "R2", "p19_017": "Mismo activo",
    "p19_018": "ACT-1064 · TUBERIA DE DRENAJE RIO INDIO BAJO 1", "p19_019": "BOM-6038 · TUBERIA DE DRENAJE RIO INDIO BAJO 1",
    "p19_020": "1.00", "p19_021": "57,9", "p19_022": "R4", "p19_023": "Revisión manual",
    "p19_024": "S1 (catálogo oficial)", "p19_025": "Si S1 no tiene: S2 homologado; si S2 está vacío, inferido del nombre (marcado)",
    "p19_026": "S1 (precisión al día)", "p19_027": "La de mayor precisión; «solo mes» de S2 nunca reemplaza un día",
    "p19_028": "S2 (corte 2026-11-30)", "p19_029": "La más reciente; si una fuente se contradice, la más restrictiva (FDS > INA > ACT)",
    "p19_030": f"{n(mae['registros_antes'])} (1 500 S1 + 230 S2)", "p19_031": f"{mae['pares_mismo_activo']} + {mae['duplicados_intra_s2']} repetidos en S2",
    "p19_032": f"{mae['revision_manual']} (BOM-6038)", "p19_033": n(mae["maestros"]),
    "p20_001": f"{val[1]['fallan']} (antes {val[1]['fallan_antes']})",
    "p20_002": "Validez", "p20_003": f"{val[2]['fallan']} (antes {val[2]['fallan_antes']})", "p20_004": "Rechazar y escalar al custodio",
    "p20_005": "Exactitud posicional", "p20_006": str(val[3]["fallan"]), "p20_007": "Rechazar y corregir en origen",
    "p20_008": "Exactitud posicional", "p20_009": str(val[4]["fallan"]), "p20_010": "Marcar y revisar en campo",
    "p20_011": "Consistencia", "p20_012": f"{val[5]['fallan']} (máx. 38,8 m)", "p20_013": "Revisar la correspondencia",
    "p20_014": "Lectura con lluvia no nula, 0–150 mm y temperatura 5–45 °C", "p20_015": "Validez",
    "p20_016": f"{val[6]['fallan']} de {n(R['caso_validacion']['lecturas_evaluadas'])}", "p20_017": "Marcar; no publicar el valor",
    "p20_018": pc(ind["Completitud"]["antes"]), "p20_019": pc(ind["Completitud"]["despues"]), "p20_020": ind["Completitud"]["cumple"],
    "p20_021": pc(ind["Unicidad"]["antes"]), "p20_022": pc(ind["Unicidad"]["despues"]), "p20_023": ind["Unicidad"]["cumple"],
    "p20_024": pc(ind["Validez"]["antes"]), "p20_025": pc(ind["Validez"]["despues"]), "p20_026": ind["Validez"]["cumple"],
    "p20_027": pc(ind["Consistencia"]["antes"]), "p20_028": pc(ind["Consistencia"]["despues"]), "p20_029": ind["Consistencia"]["cumple"],
    "p20_030": pc(ind["Exactitud posicional"]["antes"]), "p20_031": pc(ind["Exactitud posicional"]["despues"]),
    "p20_032": ind["Exactitud posicional"]["cumple"],
    "p20_033": f"• Tras la fusión, HidroDatos tiene {n(mae['maestros'])} activos reales, no 1 730: 92 de los 226 activos de la Oficina Oeste "
               "ya estaban registrados con otro código y 4 estaban repetidos en su propio sistema.\n"
               f"• La Oficina Oeste aporta {mae['nuevos_s2']} activos nuevos; 1 caso (una tubería en Río Indio Bajo) necesita verificación en campo.\n"
               "• Según el inventario más reciente, 50 activos de la región oeste están inactivos o fuera de servicio; 3 de ellos figuraban "
               "como activos en el sistema central.\n"
               "• Los cinco indicadores cumplen su meta tras la conciliación. Para sostenerlo: un solo catálogo de tipos y estados, "
               "y toda alta de activo pasa por el maestro.",
    # ---------------------------------------------------------------- Sesión 4
    "p21_001": "Zona de integración + ETL por lotes", "p21_002": "Python (pandas, GeoPandas), PostGIS", "p21_003": "Equipo de datos",
    "p21_004": "maestro.activo / estacion + ref.*", "p21_005": "PostGIS, reglas R1–R4, rapidfuzz", "p21_006": "Custodio del dato",
    "p21_007": "API REST /v1 + OGC API /ogc + GeoPackage", "p21_008": "FastAPI, uvicorn (GeoServer opcional)", "p21_009": "Equipo de datos",
    "p21_010": "Claves por consumidor, HTTPS, roles en BD", "p21_011": "X-API-Key, TLS en el proxy, roles PostgreSQL", "p21_012": "Seguridad TI",
    "p21_013": "/salud, bitácora accesos.log, pruebas", "p21_014": "pytest, Postman, alertas por correo", "p21_015": "Equipo de datos",
    "p21_016": "Operaciones, Planificación, 8 áreas", "p21_017": "Postman, QGIS, ArcGIS Pro, tableros", "p21_018": "Áreas usuarias",
    "p21_019": "Cada clave pertenece a un consumidor; /v1 es solo lectura; los activos solo con rol interno en la BD",
    "p21_020": "API de lluvia y maestro",
    "p21_021": "HTTPS/TLS 1.2+ en el proxy (nginx); conexión a PostgreSQL con sslmode=require", "p21_022": "API, OGC API, PostGIS",
    "p21_023": "No se publican activos (infraestructura crítica) ni su criticidad; el GeoPackage interno es restringido",
    "p21_024": "OGC API, GeoPackage",
    "p21_025": "accesos.log: consumidor, ruta, código y ms de cada solicitud; revisión mensual", "p21_026": "API /v1 y /ogc",
    "p22_001": "Sí",
    "p22_002": "SC-03?desde=2026-10-31&hasta=2026-10-18", "p22_003": "400 «Fechas fuera de rango»", "p22_004": "Sí",
    "p22_005": "GET /ogc/collections/estaciones/items", "p22_006": "40 entidades lon/lat CRS84", "p22_007": "Sí",
    "p22_008": "canonico.lectura (S4) ⋈ maestro.estacion", "p22_009": "8 736 unidas, 0 huérfanas", "p22_010": "Sí",
    "p22_011": "Límite de solicitudes", "p22_012": "4 GET seguidos con límite de 3/min", "p22_013": "429 + Retry-After", "p22_014": "Sí",
    "p23_009": "Percentil 95 de ms en accesos.log", "p23_010": "≤ 500 ms", "p23_011": "Equipo de datos",
    "p23_012": "% de respuestas 5xx sobre el total (accesos.log)", "p23_013": "≤ 1 % diario", "p23_014": "Equipo de datos + TI",
    "p23_015": "Días entre hoy y la última fecha que informa /salud", "p23_016": "≤ 1 día", "p23_017": "Custodio + Operaciones",
    "p23_018": "Solicitudes por consumidor y ruta (accesos.log)", "p23_019": "Informe mensual; 429 > 5 %", "p23_020": "Propietario del dato",
    "p23_021": "Archivo XML por SFTP, nocturno", "p23_022": "XML → tabla (read_xml)", "p23_023": "Tipos, estados y fechas homologados; BOM ↔ MA",
    "p23_024": "Acuerdo de fusión; custodio en el Oeste",
    "p23_025": "HTTPS + X-API-Key", "p23_026": "JSON (OpenAPI 3.0.3)", "p23_027": "lluvia_mm diaria, hora local, SC-##",
    "p23_028": "Acuerdo de servicio (99 %)",
    "p23_029": "HTTP · OGC API Features", "p23_030": "GeoJSON / GeoPackage", "p23_031": "CRS84 declarado; atributos en español",
    "p23_032": "Metadatos ISO 19115 publicados",
    "p23_033": "S5 → HidroDatos", "p23_034": "HTTP · OGC API (bbox)", "p23_035": "GeoJSON CRS84", "p23_036": "Categorías EN → ES",
    "p23_037": "Convenio con la Agencia Ambiental",
    # ---------------------------------------------------------------- Proyecto Final (proyecto propio: intrusión salina)
    "p24_011": "Detectar y anticipar la intrusión salina en el lago Gatún para apoyar decisiones de esclusaje y gestión del agua",
    "p24_012": "Red hidrometeorológica de la CHCP, sensores de conductividad/salinidad del lago, registros de esclusajes y capa de estaciones (geoespacial)",
    "p24_013": "Hub (Lakehouse) con cargas por lotes + servicios API para la consulta en línea",
    "p24_014": "Estación y sensor de monitoreo; fuente autoritativa: inventario oficial de la red",
    "p24_015": "API de salinidad diaria por estación y sector + OGC API Features de estaciones",
    "p24_016": "Clave por consumidor, HTTPS, bitácora; no publicar la ubicación de infraestructura crítica",
    "p24_017": "Completitud ≥ 95 % de lecturas, 100 % de estaciones homologadas, frescura ≤ 1 día",
    "p24_018": "Supuestos: acceso a los datos de la red y de esclusajes; códigos de estación homologables entre sistemas.\n"
               "Riesgos: cambios de esquema en los sensores, huecos por mantenimiento, husos horarios distintos y unidades mezcladas "
               "(µS/cm frente a PSU).",
    "p25_001": "Decisión que apoya, 6 fuentes S1–S6 e inventario", "p25_002": "Jorge F. Rodríguez C.",
    "p25_003": "Diagrama hub + servicios; matriz de mapeo (precip → lluvia_mm, PAN-HM → EST)", "p25_004": "Jorge F. Rodríguez C.",
    "p25_005": "/docs en vivo: SC-03/lluvia (200), sin clave (401); QGIS conectado a /ogc", "p25_006": "Jorge F. Rodríguez C.",
    "p25_007": "1 730 → 1 634 activos; reglas R1–R4; reporte antes/después", "p25_008": "Jorge F. Rodríguez C.",
    "p25_009": "Controles 4.2, pytest 24/24, accesos.log e indicadores", "p25_010": "Jorge F. Rodríguez C.",
    "p25_011": "Respuestas preparadas a las 5 preguntas guía", "p25_012": "Equipo",
    "p25_013": "• Respaldo: capturas de /docs, Postman y QGIS por si falla la red.\n"
               "• No mostrar .env ni claves: usar una clave de demostración que se revoca al terminar.\n"
               "• ¿Por qué hub? 6 fuentes y más de 8 consumidores: un concentrador evita decenas de conexiones punto a punto.\n"
               "• Semántica: catálogos ref.* acordados con las áreas; S4 → S1 por nombre + distancia, nunca por el número del código.\n"
               "• Sin duplicados: índice único (fuente, id_fuente) en maestro.activo_xref + prueba HAVING count > 1 = 0 filas.\n"
               "• Si una fuente cambia su esquema: MAPEO_S6 por versión y la regla 2 rechaza valores fuera de catálogo. "
               "Si deja de responder: reintentos con Retry-After y alerta por frescura > 1 día.",
    "p29_025": "Reutilizar el patrón hub + servicios del caso para el Lakehouse de intrusión salina en el lago Gatún.",
    "p29_026": "Fuentes: red CHCP (lluvia, nivel), sensores de conductividad/salinidad, esclusajes y capa geoespacial de estaciones.",
    "p29_027": "Homologar los códigos de estación entre sistemas por nombre + distancia (< 50 m), nunca solo por el número.",
    "p29_028": "Un CRS de trabajo (EPSG:32617) y hora local America/Panama; guardar también UTC.",
    "p29_029": "Catálogo de unidades: conductividad µS/cm ↔ salinidad PSU, con la conversión documentada.",
    "p29_030": "Matriz de mapeo versionada por año para absorber los cambios de esquema de los sensores.",
    "p29_031": "Publicar la salinidad diaria por estación con OpenAPI y las estaciones por OGC API – Features.",
    "p29_032": "Reglas de calidad: rango físico, completitud diaria, frescura ≤ 1 día y unicidad del maestro.",
    "p29_033": "Validar con los custodios de la red quién es propietario y quién custodio del maestro de estaciones.",
    "p31_001": (
        "Actividad 4.3 · TODO completado (archivo openapi.yaml, validado con openapi-spec-validator)\n"
        "components.schemas.LluviaDiaria: {fecha: date, lluvia_acumulada_mm: number ≥ 0, n_estaciones: integer, completitud_pct: number}\n"
        "components.schemas.Error: {error: {codigo: integer, mensaje: string}}\n"
        "components.responses: 400 fechas fuera de rango · 401 falta X-API-Key · 403 clave inválida · 429 + encabezado Retry-After\n"
        "/subcuencas/{id}/lluvia: parámetros id, desde y hasta (obligatorios) → 200 [LluviaDiaria] · 400 · 401 · 403 · 404 · 429\n"
        "/estaciones: GET ?subcuenca=SC-03 → 200 [Estacion] · 401 · 403 · 429\n"
        "/estaciones/{id}: acepta ME-######, EST-### o PAN-HM-### → 200 Estacion · 401 · 404 · 429\n\n"
        "Resumen de la ejecución real del pipeline (2026-12-19)\n"
        "S6: 701 440 lecturas (584 640 esquema v1 + 116 800 esquema v2) · S4: 10 080 lecturas en 11 páginas, 26 de 30 estaciones homologadas\n"
        "Maestro: 1 730 registros → 1 634 activos (R1 50 · R2 42 · R4 1) · 40 estaciones · 4 estaciones externas\n"
        "Gold: 26 472 filas de lluvia diaria en 12 subcuencas (2020-01-01 a 2026-10-31) · Pruebas: 24/24 aprobadas\n"
        "Subcuencas PROVISIONALES (Voronoi de estaciones): reemplazar por silver.subcuencas del Curso 11."),
}

V.update({'p11_019': 'Secreto que identifica al consumidor. S4: encabezado X-API-Key (METEO_API_KEY); sin clave da 401.', 'p11_020': 'Respuesta en bloques. S4: pagina y limite (máx. 1000); 10 080 lecturas = 11 páginas.', 'p11_021': 'Máx. de solicitudes por ventana. S4: 30/min por clave; al exceder, 429 + Retry-After 60 s.', 'p15_012': 'S1 + S4 API (UTC→local, PAN-HM→EST) + S6 Parquet (precip→lluvia_mm); promedio por subcuenca', 'p21_023': 'No se publican activos (infraestructura crítica) ni su criticidad; GeoPackage interno restringido', 'p24_011': 'Detectar y anticipar la intrusión salina en el lago Gatún para decidir esclusajes y uso del agua', 'p24_012': 'Red CHCP, sensores de salinidad del lago, registros de esclusajes y capa de estaciones (geoespacial)', 'p29_025': 'Reutilizar el patrón hub + servicios del caso en el Lakehouse de intrusión salina del lago Gatún.', 'p29_026': 'Fuentes: red CHCP (lluvia, nivel), sensores de salinidad, esclusajes y capa de estaciones.', 'p29_027': 'Homologar códigos de estación por nombre + distancia (< 50 m), nunca solo por el número.'})

# Recuadros de texto libre cuyo límite de 100 caracteres no corresponde a su tamaño: se amplía
AMPLIAR = {"p06_007", "p06_008", "p06_009", "p06_010", "p08_051", "p09_013", "p16_001", "p17_040", "p18_030",
           "p20_033", "p24_018", "p25_013", "p31_001"}

# Casillas: documentación técnica (las 8 se entregan en el paquete)
CHECK = {f"p23_00{i}" for i in range(1, 9)}

FUENTE_MAX = {"p09_013": 8.5, "p31_001": 8.5, "p25_013": 9, "p24_018": 9, "p20_033": 9, "p17_040": 9,
              "p08_051": 9, "p16_001": 9, "p18_030": 9}

# La fuente Helvetica del formulario (WinAnsi) no trae estos signos: se reemplazan por equivalentes seguros
SEGUROS = {"≥": ">=", "≤": "<=", "≈": "~", "−": "-", "⋈": "JOIN", "─": "-", "▶": ">"}


def limpiar(t):
    for a, b in SEGUROS.items():
        t = t.replace(a, b)
    return t


def lineas_necesarias(texto, ancho, f):
    """Simula el ajuste de línea palabra por palabra que hace el visor."""
    total = 0
    for parrafo in texto.split("\n"):
        linea, n_lin = "", 1
        for palabra in parrafo.split(" "):
            prueba = (linea + " " + palabra).strip()
            if pymupdf.get_text_length(prueba, fontname="helv", fontsize=f) <= ancho:
                linea = prueba
            else:
                n_lin += 1; linea = palabra
        total += n_lin
    return total


def ajustar(texto, ancho, alto, maximo=8.0, minimo=4.6):
    """Mayor tamaño de letra con el que el texto cabe en la caja, con margen para el visor."""
    f = maximo
    while f >= minimo:
        if lineas_necesarias(texto, ancho - 10, f) * f * 1.3 <= alto - 3:
            return round(f, 1)
        f -= 0.2
    return minimo


doc = pymupdf.open(ORIGEN)
llenos, faltan, ampliados = 0, [], []
for p in doc:
    for w in p.widgets():
        nom = w.field_name
        if w.field_type == pymupdf.PDF_WIDGET_TYPE_CHECKBOX:
            if nom in CHECK:
                w.field_value = w.on_state(); w.update(); llenos += 1
            continue
        if nom in V:
            t = limpiar(V[nom])
            ml = doc.xref_get_key(w.xref, "MaxLen")
            limite = int(ml[1]) if ml[0] == "int" else None
            if limite and len(t) > limite:
                if nom in AMPLIAR:
                    w.text_maxlen = 3000; ampliados.append(nom)
                else:
                    raise SystemExit(f"{nom}: {len(t)} caracteres > límite {limite}")
            r = w.rect
            w.text_font = "Helv"
            w.text_fontsize = ajustar(t, r.width - (4 if nom == "p13_018" else 0), r.height, FUENTE_MAX.get(nom, 8.0), 3.8)
            w.field_value = t
            w.update(); llenos += 1
        else:
            faltan.append(nom)
doc.save(DESTINO, garbage=3, deflate=True)
print(f"Campos llenados: {llenos} · sin llenar: {len(faltan)} → {faltan} · límite ampliado en {len(ampliados)}: {ampliados}")
