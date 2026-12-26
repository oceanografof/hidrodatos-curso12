# Datos fuente del caso HidroDatos

Datos **ficticios** del Curso 12 (Integración, Calidad e Interoperabilidad de Datos). Son la entrada del pipeline;
todo lo demás se genera a partir de ellos con `python ejecutar_pipeline.py`.

| Fuente | Archivo | Formato | Contenido | CRS | Identificador |
|---|---|---|---|---|---|
| S1 | `activos_s1.csv`, `estaciones_s1.csv` | CSV (exporte de PostGIS) | 1 500 activos y 40 estaciones | EPSG:32617 (x, y) | `id_activo`, `estacion_id` |
| S2 | `activos_oeste.xml` | XML (SIGMA-Oeste v3.2) | 230 filas, 226 activos de la Oficina Regional Oeste | EPSG:4326 | `codigo` BOM-#### |
| S3 | `puntos_ambientales.csv` | CSV | 32 puntos de monitoreo; coordenadas en decimal y GMS | EPSG:4326 | `punto` PM-## |
| S4 | `datos_api_meteo.json` + `api_meteo_mock.py` | API REST JSON (simulada) | 30 estaciones, 10 080 lecturas horarias en UTC | EPSG:4326 | `codigo` PAN-HM-### |
| S5 | `zonas_proteccion.geojson` + `ogcapi_zonas_mock.py` | OGC API – Features (simulado) | 7 zonas de protección, atributos en inglés | CRS84 | `zone_id` ZP-## |
| S6 | `lecturas_2020.csv.gz` … `lecturas_2025.csv.gz` | CSV comprimido → Parquet | 701 440 lecturas cada 3 h; el esquema cambia en 2025 | — | estación + fecha/hora |

* Los `.parquet` no se suben: el pipeline los crea con `convertir_s6_a_parquet()`.
* La clave `demo-curso12-2026` es la clave de práctica de la API simulada; no es un secreto.
* **Datos reales:** si este repositorio se usa con datos de la institución, debe ser privado y seguir la política de
  clasificación de información. La ubicación de infraestructura crítica (activos) no debe publicarse.
