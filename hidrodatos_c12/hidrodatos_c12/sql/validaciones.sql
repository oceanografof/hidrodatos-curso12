-- Reglas de validación de los datos integrados (Estudio de Caso, Paso 5).
-- Cada consulta devuelve el número de registros que FALLAN la regla (0 = cumple).
-- psql "$PG_URL_PSQL" -f sql/validaciones.sql

-- 1 · Unicidad · id_maestro único y no nulo → bloquear la carga
SELECT 'R1 id_maestro unico' AS regla,
       (SELECT count(*) FROM (SELECT id_maestro FROM maestro.activo GROUP BY 1 HAVING count(*) > 1) d)
     + (SELECT count(*) FROM maestro.activo WHERE id_maestro IS NULL) AS fallan;

-- 2 · Validez · tipo_activo existe en ref.tipo_activo → rechazar y escalar al custodio
SELECT 'R2 tipo en catalogo', count(*) FROM maestro.activo a
  LEFT JOIN ref.tipo_activo t ON t.codigo = a.tipo_activo WHERE t.codigo IS NULL;

-- 3 · Exactitud posicional · geometría válida y en EPSG:32617
SELECT 'R3 geometria valida 32617', count(*) FROM (
       SELECT geom FROM maestro.activo UNION ALL SELECT geom FROM maestro.estacion) g
 WHERE geom IS NULL OR NOT ST_IsValid(geom) OR ST_SRID(geom) <> 32617;

-- 4 · Exactitud posicional · activo dentro del área de servicio
SELECT 'R4 dentro del area', count(*) FROM maestro.activo a, ref.area_servicio s WHERE NOT ST_Within(a.geom, s.geom);

-- 5 · Consistencia · estación a menos de 50 m de su par en S4
SELECT 'R5 estacion vs S4 < 50 m', count(*) FROM maestro.estacion WHERE codigo_s4 IS NOT NULL AND dist_s4_m >= 50;

-- 6 · Validez · lectura con lluvia no nula y en rango físico
SELECT 'R6 lectura en rango', count(*) FROM canonico.lectura
 WHERE lluvia_mm IS NULL OR lluvia_mm < 0 OR lluvia_mm > 150 OR temp_c < 5 OR temp_c > 45;

-- Prueba de integración 4.4 · el maestro no tiene duplicados (debe devolver 0 filas)
SELECT id_maestro, count(*) FROM maestro.activo GROUP BY id_maestro HAVING count(*) > 1;

-- Regla preventiva: ninguna clave de fuente puede apuntar a dos registros maestros
-- (ya creada por el pipeline: CREATE UNIQUE INDEX ON maestro.activo_xref (fuente, id_fuente);)
