-- =====================================================================
-- SIGECEN · Motor de validación espacial (reglas RV-01 a RV-08)
-- Cada función inserta sus hallazgos en sig_error_validacion y devuelve la cantidad de
-- errores encontrados. Las capas se muestran en EPSG:4326 (columna geom), pero las reglas
-- se calculan sobre la geometría original (geom_nativa) cuando está en un sistema proyectado:
-- reproyectar curva los bordes largos y genera solapes y huecos falsos de algunos m².
-- El parámetro p_srid se conserva por compatibilidad.
-- =====================================================================

ALTER TABLE sig_area_empadronamiento ADD COLUMN IF NOT EXISTS geom_nativa geometry;

-- Geometría sobre la que se calculan las reglas: la original (si está en un sistema proyectado)
-- o la almacenada en EPSG:4326 (en ese caso las áreas se miden con el tipo geography).
CREATE OR REPLACE FUNCTION sig_calc(g geometry, nativa geometry) RETURNS geometry
LANGUAGE sql STABLE AS $$
  SELECT CASE WHEN nativa IS NOT NULL AND ST_SRID(nativa) NOT IN (0, 4326)
                AND EXISTS (SELECT 1 FROM spatial_ref_sys WHERE srid = ST_SRID(nativa) AND proj4text NOT LIKE '%longlat%')
              THEN nativa ELSE g END $$;

CREATE OR REPLACE FUNCTION sig_area_m2(g geometry) RETURNS double precision
LANGUAGE sql IMMUTABLE AS $$
  SELECT CASE WHEN ST_SRID(g) = 4326 THEN ST_Area(g::geography) ELSE ST_Area(g) END $$;

CREATE OR REPLACE FUNCTION sig_a4326(g geometry) RETURNS geometry
LANGUAGE sql IMMUTABLE AS $$ SELECT CASE WHEN ST_SRID(g) = 4326 THEN g ELSE ST_Transform(g, 4326) END $$;

-- RV-01 Geometría inválida
CREATE OR REPLACE FUNCTION sig_rv01(p_ej bigint, p_capa bigint, p_srid int) RETURNS int LANGUAGE plpgsql AS $$
DECLARE n int; BEGIN
  INSERT INTO sig_error_validacion (ejecucion_id, regla_id, area_id, descripcion, geom, estado, observacion)
  SELECT p_ej, 'RV-01', a.id, 'Geometría inválida: ' || ST_IsValidReason(sig_calc(a.geom, a.geom_nativa)),
         ST_PointOnSurface(ST_MakeValid(a.geom)), 'PENDIENTE', ''
  FROM sig_area_empadronamiento a
  WHERE a.capa_id = p_capa AND NOT ST_IsValid(sig_calc(a.geom, a.geom_nativa));
  GET DIAGNOSTICS n = ROW_COUNT; RETURN n; END $$;

-- RV-02 Superposición entre áreas (sobre geometrías reparadas)
CREATE OR REPLACE FUNCTION sig_rv02(p_ej bigint, p_capa bigint, p_tol double precision, p_srid int) RETURNS int LANGUAGE plpgsql AS $$
DECLARE n int; BEGIN
  WITH v AS (
    SELECT id, ST_MakeValid(sig_calc(geom, geom_nativa)) AS g FROM sig_area_empadronamiento WHERE capa_id = p_capa
  ), pares AS (
    SELECT a.id AS a_id, b.id AS b_id, ST_CollectionExtract(ST_Intersection(a.g, b.g), 3) AS inter
    FROM v a JOIN v b ON a.id < b.id AND a.g && b.g AND ST_Intersects(a.g, b.g) AND NOT ST_Touches(a.g, b.g)
  )
  INSERT INTO sig_error_validacion (ejecucion_id, regla_id, area_id, area_2_id, descripcion, medida, geom, estado, observacion)
  SELECT p_ej, 'RV-02', a_id, b_id,
         'Superposición de ' || round(sig_area_m2(inter)::numeric, 1) || ' m² con el área ' || b_id,
         round(sig_area_m2(inter)::numeric, 2), sig_a4326(inter), 'PENDIENTE', ''
  FROM pares WHERE NOT ST_IsEmpty(inter) AND sig_area_m2(inter) > p_tol;
  GET DIAGNOSTICS n = ROW_COUNT; RETURN n; END $$;

-- RV-03 Huecos: vacíos encerrados por las áreas (anillos interiores de la unión)
CREATE OR REPLACE FUNCTION sig_rv03(p_ej bigint, p_capa bigint, p_min double precision, p_grande double precision, p_srid int)
RETURNS int LANGUAGE plpgsql AS $$
DECLARE n int; BEGIN
  WITH u AS (
    SELECT (ST_Dump(ST_Union(ST_MakeValid(sig_calc(geom, geom_nativa))))).geom AS p
    FROM sig_area_empadronamiento WHERE capa_id = p_capa
  ), h AS (
    SELECT ST_MakePolygon(ST_InteriorRingN(p, i)) AS hueco
    FROM u, generate_series(1, ST_NumInteriorRings(p)) i
    WHERE ST_GeometryType(p) = 'ST_Polygon'
  )
  INSERT INTO sig_error_validacion (ejecucion_id, regla_id, area_id, descripcion, medida, geom, estado, observacion)
  SELECT p_ej, 'RV-03',
         (SELECT a.id FROM sig_area_empadronamiento a WHERE a.capa_id = p_capa
            AND ST_DWithin(a.geom, sig_a4326(h.hueco), 0) ORDER BY a.id LIMIT 1),
         CASE WHEN sig_area_m2(hueco) < p_grande
              THEN 'Hueco de ' || round(sig_area_m2(hueco)::numeric, 1) || ' m² sin área asignada (posible error de digitalización)'
              ELSE 'Vacío de ' || round((sig_area_m2(hueco) / 10000)::numeric, 2) || ' ha: revisar con criterio territorial' END,
         round(sig_area_m2(hueco)::numeric, 2), sig_a4326(hueco), 'PENDIENTE', ''
  FROM h WHERE sig_area_m2(hueco) >= p_min;
  GET DIAGNOSTICS n = ROW_COUNT; RETURN n; END $$;

-- RV-04 Código duplicado, vacío o con formato incorrecto
CREATE OR REPLACE FUNCTION sig_rv04(p_ej bigint, p_capa bigint, p_regex text) RETURNS int LANGUAGE plpgsql AS $$
DECLARE n int; BEGIN
  INSERT INTO sig_error_validacion (ejecucion_id, regla_id, area_id, descripcion, geom, estado, observacion)
  SELECT p_ej, 'RV-04', a.id,
         CASE WHEN a.codigo_ea IS NULL OR a.codigo_ea = '' THEN 'Código vacío'
              WHEN a.codigo_ea !~ p_regex THEN 'Formato de código incorrecto: ' || a.codigo_ea
              ELSE 'Código duplicado: ' || a.codigo_ea END,
         ST_PointOnSurface(ST_MakeValid(a.geom)), 'PENDIENTE', ''
  FROM sig_area_empadronamiento a
  WHERE a.capa_id = p_capa AND (
        a.codigo_ea IS NULL OR a.codigo_ea = '' OR a.codigo_ea !~ p_regex
     OR a.codigo_ea IN (SELECT codigo_ea FROM sig_area_empadronamiento
                        WHERE capa_id = p_capa GROUP BY codigo_ea HAVING count(*) > 1));
  GET DIAGNOSTICS n = ROW_COUNT; RETURN n; END $$;

-- RV-05 Área que abarca más de una unidad administrativa
CREATE OR REPLACE FUNCTION sig_rv05(p_ej bigint, p_capa bigint) RETURNS int LANGUAGE plpgsql AS $$
DECLARE n int; BEGIN
  INSERT INTO sig_error_validacion (ejecucion_id, regla_id, area_id, descripcion, medida, geom, estado, observacion)
  SELECT p_ej, 'RV-05', a.id,
         'El área abarca ' || a.n_unidades_admin || ' unidades administrativas (' || a.cod_admin || ')',
         a.n_unidades_admin, ST_PointOnSurface(ST_MakeValid(a.geom)), 'PENDIENTE', ''
  FROM sig_area_empadronamiento a
  WHERE a.capa_id = p_capa AND a.n_unidades_admin > 1;
  GET DIAGNOSTICS n = ROW_COUNT; RETURN n; END $$;

-- RV-06 Carga de viviendas fuera del rango definido
CREATE OR REPLACE FUNCTION sig_rv06(p_ej bigint, p_capa bigint, p_min int, p_max int) RETURNS int LANGUAGE plpgsql AS $$
DECLARE n int; BEGIN
  INSERT INTO sig_error_validacion (ejecucion_id, regla_id, area_id, descripcion, medida, geom, estado, observacion)
  SELECT p_ej, 'RV-06', a.id,
         'Viviendas = ' || a.n_viviendas || ' (rango permitido ' || p_min || '–' || p_max || ')',
         a.n_viviendas, ST_PointOnSurface(ST_MakeValid(a.geom)), 'PENDIENTE', ''
  FROM sig_area_empadronamiento a
  WHERE a.capa_id = p_capa AND a.n_viviendas IS NOT NULL AND a.n_viviendas NOT BETWEEN p_min AND p_max;
  GET DIAGNOSTICS n = ROW_COUNT; RETURN n; END $$;

-- RV-07 Viviendas que no quedaron dentro de ninguna área tras geocodificar
CREATE OR REPLACE FUNCTION sig_rv07(p_ej bigint, p_capa bigint) RETURNS int LANGUAGE plpgsql AS $$
DECLARE n int; BEGIN
  INSERT INTO sig_error_validacion (ejecucion_id, regla_id, descripcion, geom, estado, observacion)
  SELECT p_ej, 'RV-07', 'Vivienda ' || coalesce(nullif(v.codigo_origen, ''), v.id::text) || ' fuera de todas las áreas',
         v.geom, 'PENDIENTE', ''
  FROM sig_vivienda v WHERE v.capa_id = p_capa AND v.area_id IS NULL;
  GET DIAGNOSTICS n = ROW_COUNT; RETURN n; END $$;

-- RV-08 Astillas: partes de polígono por debajo del área mínima
CREATE OR REPLACE FUNCTION sig_rv08(p_ej bigint, p_capa bigint, p_min double precision, p_srid int) RETURNS int LANGUAGE plpgsql AS $$
DECLARE n int; BEGIN
  WITH partes AS (
    SELECT a.id, (ST_Dump(ST_MakeValid(sig_calc(a.geom, a.geom_nativa)))).geom AS p
    FROM sig_area_empadronamiento a WHERE a.capa_id = p_capa
  )
  INSERT INTO sig_error_validacion (ejecucion_id, regla_id, area_id, descripcion, medida, geom, estado, observacion)
  SELECT p_ej, 'RV-08', id, 'Parte de ' || round(sig_area_m2(p)::numeric, 1) || ' m² (astilla)',
         round(sig_area_m2(p)::numeric, 2), sig_a4326(p), 'PENDIENTE', ''
  FROM partes WHERE ST_Dimension(p) = 2 AND sig_area_m2(p) < p_min;
  GET DIAGNOSTICS n = ROW_COUNT; RETURN n; END $$;

-- Geocodificación (RF-10): asigna cada vivienda al área que la contiene y actualiza el conteo
CREATE OR REPLACE FUNCTION sig_geocodificar(p_capa_viv bigint, p_capa_ea bigint) RETURNS int LANGUAGE plpgsql AS $$
DECLARE n int; BEGIN
  UPDATE sig_vivienda SET area_id = NULL WHERE capa_id = p_capa_viv AND area_id IS NOT NULL;
  UPDATE sig_vivienda v SET area_id = a.id
  FROM sig_area_empadronamiento a
  WHERE v.capa_id = p_capa_viv AND a.capa_id = p_capa_ea
    AND v.geom && a.geom AND ST_Intersects(a.geom, v.geom);
  GET DIAGNOSTICS n = ROW_COUNT;
  RETURN n; END $$;
