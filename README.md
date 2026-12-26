[README.md](https://github.com/user-attachments/files/36877067/README.md)
# HidroDatos · Curso 12 — Pipeline de integración, calidad e interoperabilidad

Autor: Jorge F. Rodríguez C., Oceanógrafo Físico con Ingeniería de Datos

Manual de operación, escrito para quien opere la solución dentro de un año.

## 1. Qué hace

Toma las seis fuentes del caso y produce:

| Producto | Dónde queda |
|---|---|
| Zona de integración (todo lo leído, con linaje, EPSG:32617) | esquema `integracion` |
| Catálogos y correspondencias (tipos, estados, S4→S1, S3→S1, estaciones externas) | esquema `ref` |
| Maestro único de activos (1 634) y de estaciones (40) | `maestro.activo`, `maestro.activo_xref`, `maestro.estacion` |
| Lectura canónica (S6 + S4 en hora local) | `canonico.lectura` |
| Lluvia diaria por subcuenca | `gold.lluvia_subcuenca_diaria`, `gold.subcuencas` |
| Validaciones y reporte de calidad | `calidad.validaciones`, `calidad.reporte` |
| API REST con clave + OGC API – Features | `api/api.py` (puerto 8300) |
| Exportes y evidencias | `salidas/` |

## 2. Instalación

```bash
python -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env        # complete PG_URL y las claves; no suba .env al repositorio
set -a && source .env && set +a
psql -c "CREATE DATABASE hidrodatos"        # PostgreSQL 14+ con PostGIS 3
```

Los archivos fuente (S2 a S6 y los dos servicios simulados) van en `datos/`.

## 3. Ejecución

```bash
python ejecutar_pipeline.py                  # levanta la API S4 y el OGC API S5 simulados y corre todo (~10 s)
uvicorn api.api:app --port 8300              # publica la API; documentación en http://localhost:8300/docs
python ejecutar_pipeline.py --reprocesar 2026-10-20   # reprocesa una sola fecha (canonico + gold), en una transacción
pytest -v tests/                             # 24 pruebas de integración
psql "$PG_URL_PSQL" -f sql/validaciones.sql  # reglas de calidad en SQL
```

Para usar los servicios reales, levántelos aparte y ejecute `python ejecutar_pipeline.py --sin-mocks`
con `METEO_URL` y `OGC_URL` apuntando a ellos.

Consumir en QGIS: Capa → Agregar capa WFS / OGC API – Features → URL `http://servidor:8300/ogc`
(colecciones `estaciones`, `subcuencas`, `zonas_proteccion`). También puede abrir `salidas/hidrodatos_publico.gpkg`.

## 4. Orden del pipeline

1. **Lab 1** (`hidrodatos/lab1_integracion.py`): S1 de silver → `integracion`; S2 XML; S3 CSV (GMS → decimal, lat/long invertidas); S5 GeoJSON; S6 CSV → Parquet → tabla única con la matriz de mapeo (`precip → lluvia_mm`).
2. **Lab 2** (`hidrodatos/lab2_consumo.py`): API S4 con clave en encabezado, paginación, reintentos 429/503 con `Retry-After`, UTC → America/Panama; correspondencia PAN-HM → EST; OGC API S5 con filtro bbox; exporte de estaciones a 4326.
3. **Subcuencas** (`hidrodatos/subcuencas_gold.py`): usa `silver.subcuencas` si existe; si no, crea 12 polígonos **provisionales**.
4. **Caso** (`hidrodatos/caso_calidad.py`): perfil, estandarización, catálogos, conciliación R1–R4, golden record, maestro de estaciones.
5. **Gold**: `canonico.lectura` y `gold.lluvia_subcuenca_diaria`.
6. **Calidad**: 6 reglas de validación y reporte antes/después.

## 5. Decisiones que debe conocer el operador

* **Subcuencas provisionales.** El paquete del curso no traía `silver.subcuencas`. Se construyó un Voronoi de 12 celdas a partir de la mediana de las estaciones de cada grupo de nombre. Cargue la capa oficial en `silver.subcuencas` (columnas `id_subcuenca`, `nombre`, `geom` en 32617) y vuelva a ejecutar: el pipeline la usará automáticamente.
* **Fechas de S2** se interpretan como dd/mm/aaaa. Lo confirma que los 92 pares verdaderos S1↔S2 coinciden al día con esta lectura.
* **Estado «1» de S2** = Activo (supuesto; confirmar con la Oficina Oeste).
* **Códigos repetidos en S2** (4): mismo activo con estado distinto; prevalece el estado más restrictivo (Fuera de servicio > Inactivo > Activo).
* **Estaciones externas S4** (PAN-HM-105, 116, 143, 182): están a 14–52 km de la cuenca. Quedan en `ref.estacion_externa` y no entran al Gold.
* **R3 ajustada.** La regla «nombre ≥ 0.80 y < 50 m» de la plantilla daba 6 falsos positivos (vea `salidas/r3_falsos_positivos_evitados.csv`); ahora exige además que la fecha no se contradiga.
* **Revisión manual pendiente**: BOM-6038 vs ACT-1064 (mismo nombre, 58 m, fecha distinta). Queda como `PENDIENTE_REVISION` en el maestro.

## 6. Repositorio en GitHub

| Carpeta | Qué guarda | ¿En el repositorio? |
|---|---|---|
| `hidrodatos/`, `api/`, `sql/`, `tests/`, `herramientas/` | Código del pipeline, la API, las reglas y las pruebas | Sí |
| `datos/` | Datos fuente del caso (5,3 MB; ver `datos/README.md`) | Sí |
| `docs/` | Cuaderno lleno y respuestas de sustentación | Sí |
| `salidas/`, `datos/*.parquet` | Resultados generados | No: se regeneran con el pipeline |
| `.env` | Contraseñas y claves | **Nunca** (está en `.gitignore`) |

Cada `push` a `main` ejecuta `.github/workflows/pruebas.yml`: GitHub levanta una base PostGIS temporal, corre el
pipeline completo y las 24 pruebas, y guarda las evidencias en la pestaña **Actions**. Las claves reales de producción
van en **Settings → Secrets and variables → Actions**, nunca en el código.

## 7. Operación diaria

* **Idempotencia.** Cada etapa reemplaza su tabla completa y las claves únicas impiden duplicados; ejecutar dos veces deja
  el mismo resultado. Los identificadores `MA-######` son estables: si un código de fuente ya tenía uno, lo conserva.
* **Reproceso de una fecha.** `--reprocesar AAAA-MM-DD` borra y recalcula solo esa fecha en una transacción: si falla, no
  queda nada a medias. La lluvia se suma en `numeric` para que el resultado no dependa del orden de las filas.
* **Cuarentena.** `calidad.cuarentena` lista cada registro rechazado o dudoso con su regla, acción y quién lo corrige.
  Se corrige en el sistema de origen, nunca a mano en el maestro; la siguiente corrida lo vuelve a evaluar.
* **Confiabilidad para el consumidor.** `GET /salud` (sin clave): última fecha, días de atraso, hora de proceso,
  completitud del último día, reglas con fallas y registros en cuarentena.

## 8. Si algo falla

| Síntoma | Causa probable | Acción |
|---|---|---|
| `RuntimeError: Defina PG_URL` | variables no cargadas | `set -a && source .env` |
| 401/403 de la API S4 | `METEO_API_KEY` ausente o incorrecta | revisar la clave con el proveedor |
| Muchos 429 | más de 30 solicitudes por minuto | el cliente ya espera `Retry-After`; no bajar el límite de página (1000) |
| S6 nuevo año con otras columnas | cambio de esquema | agregar la versión a `MAPEO_S6` en `catalogos.py` |
| Valor de tipo nuevo en S2 | catálogo propio cambió | la regla 2 lo rechaza; el custodio agrega la equivalencia en `TIPO_ACTIVO` |
| `/salud` devuelve 503 | base de datos caída | reiniciar PostgreSQL; la API reintenta con `pool_pre_ping` |

Bitácora de accesos de la API: `salidas/accesos.log` (una línea JSON por solicitud: consumidor, ruta, estado, ms).
