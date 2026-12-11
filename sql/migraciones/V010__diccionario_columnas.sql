-- Diccionario de datos DENTRO de la base: cada columna explica qué es.
-- docs/diccionario.md se genera desde aquí (python -m src.diccionario), así no se desactualiza.

-- bronze: datos tal cual llegan
COMMENT ON TABLE  bronze.archivo IS 'Un registro por archivo descargado (Excel de precios o JSON de ArcGIS). Retención: 3 días.';
COMMENT ON COLUMN bronze.archivo.archivo_hash  IS 'SHA-256 del archivo: identifica el archivo y evita reprocesarlo.';
COMMENT ON COLUMN bronze.archivo.fuente        IS 'precios (Osinergmin SCOP) o grifos (ArcGIS de Osinergmin).';
COMMENT ON COLUMN bronze.archivo.url           IS 'Dirección exacta desde donde se descargó.';
COMMENT ON COLUMN bronze.archivo.tamano_bytes  IS 'Tamaño del archivo descargado.';
COMMENT ON COLUMN bronze.archivo.filas         IS 'Filas leídas del archivo; base de la regla de caída brusca de filas.';
COMMENT ON COLUMN bronze.archivo.modificado_en IS 'Fecha de modificación que informa el servidor de Osinergmin.';
COMMENT ON COLUMN bronze.archivo.corrida_id    IS 'Corrida que lo cargó (ops.corrida).';
COMMENT ON COLUMN bronze.archivo.cargado_en    IS 'Cuándo se guardó en la base.';

COMMENT ON TABLE  bronze.precios_raw IS 'Filas del Excel de precios en JSON, sin transformar. Solo del último archivo.';
COMMENT ON COLUMN bronze.precios_raw.archivo_hash IS 'Archivo de origen (bronze.archivo).';
COMMENT ON COLUMN bronze.precios_raw.fila         IS 'Número de fila en el Excel original.';
COMMENT ON COLUMN bronze.precios_raw.datos        IS 'Las 18 columnas originales como texto.';

COMMENT ON TABLE  bronze.grifos_raw IS 'Puntos de ArcGIS (capas 35 y 36) en JSON, sin transformar. Solo del último archivo.';
COMMENT ON COLUMN bronze.grifos_raw.archivo_hash IS 'Archivo de origen (bronze.archivo).';
COMMENT ON COLUMN bronze.grifos_raw.capa         IS 'Capa de ArcGIS: 35 o 36.';
COMMENT ON COLUMN bronze.grifos_raw.objectid     IS 'Identificador del punto dentro de la capa.';
COMMENT ON COLUMN bronze.grifos_raw.datos        IS 'Atributos originales del punto, con lon y lat.';

-- silver: datos limpios y validados
COMMENT ON COLUMN silver.producto.cod_producto IS 'Código del producto en Osinergmin (ej.: 126 = gasohol regular).';
COMMENT ON COLUMN silver.producto.nombre       IS 'Nombre técnico de Osinergmin.';
COMMENT ON COLUMN silver.producto.unidad       IS 'Unidad de venta: Galones, Metros Cúbicos o Kilogramos.';
COMMENT ON COLUMN silver.producto.precio_min   IS 'Precio mínimo aceptado (S/ por unidad). Debajo: cuarentena.';
COMMENT ON COLUMN silver.producto.precio_max   IS 'Precio máximo aceptado (S/ por unidad). Encima: cuarentena.';
COMMENT ON COLUMN silver.producto.orden        IS 'Orden en el selector de la web.';

COMMENT ON COLUMN silver.grifo.codigo_osinerg IS 'Código único del establecimiento en Osinergmin (clave).';
COMMENT ON COLUMN silver.grifo.nro_registro   IS 'Registro de hidrocarburos vigente; llave del cruce con ArcGIS (campo N).';
COMMENT ON COLUMN silver.grifo.ruc            IS 'RUC de la empresa que opera el grifo.';
COMMENT ON COLUMN silver.grifo.razon_social   IS 'Nombre legal de la empresa.';
COMMENT ON COLUMN silver.grifo.marca          IS 'Marca comercial, si la informa.';
COMMENT ON COLUMN silver.grifo.actividad      IS 'Tipo de establecimiento según Osinergmin.';
COMMENT ON COLUMN silver.grifo.departamento   IS 'Ubicación política: departamento.';
COMMENT ON COLUMN silver.grifo.provincia      IS 'Ubicación política: provincia (LIMA o PROV. CONST. DEL CALLAO en la web).';
COMMENT ON COLUMN silver.grifo.distrito       IS 'Ubicación política: distrito.';
COMMENT ON COLUMN silver.grifo.direccion      IS 'Dirección informada a Osinergmin.';
COMMENT ON COLUMN silver.grifo.lat            IS 'Latitud (WGS84). NULL si no cruzó o cayó fuera de su región.';
COMMENT ON COLUMN silver.grifo.lon            IS 'Longitud (WGS84). NULL si no cruzó o cayó fuera de su región.';
COMMENT ON COLUMN silver.grifo.capa_gis       IS 'Capa de ArcGIS de donde salió la coordenada.';
COMMENT ON COLUMN silver.grifo.actualizado_en IS 'Última vez que se actualizó el registro.';

COMMENT ON COLUMN silver.precio.codigo_osinerg IS 'Grifo (silver.grifo).';
COMMENT ON COLUMN silver.precio.cod_producto   IS 'Producto (silver.producto).';
COMMENT ON COLUMN silver.precio.precio         IS 'Precio en soles por unidad, validado contra el rango del producto.';
COMMENT ON COLUMN silver.precio.fecha_registro IS 'Cuándo el grifo informó este precio a Osinergmin.';
COMMENT ON COLUMN silver.precio.archivo_hash   IS 'Linaje: archivo de bronze del que salió.';

COMMENT ON COLUMN silver.cuarentena.cuarentena_id IS 'Identificador de la fila apartada.';
COMMENT ON COLUMN silver.cuarentena.corrida_id    IS 'Corrida que la detectó.';
COMMENT ON COLUMN silver.cuarentena.origen        IS 'precio o grifo.';
COMMENT ON COLUMN silver.cuarentena.regla         IS 'Regla de calidad que no cumplió (ver docs/calidad.md).';
COMMENT ON COLUMN silver.cuarentena.detalle       IS 'Explicación legible del motivo.';
COMMENT ON COLUMN silver.cuarentena.registro      IS 'Fila original completa, para revisarla.';
COMMENT ON COLUMN silver.cuarentena.detectado_en  IS 'Cuándo se apartó.';

-- gold: listo para consumir
COMMENT ON COLUMN gold.precio_historial.codigo_osinerg IS 'Grifo.';
COMMENT ON COLUMN gold.precio_historial.cod_producto   IS 'Producto.';
COMMENT ON COLUMN gold.precio_historial.precio         IS 'Nuevo precio (S/ por unidad).';
COMMENT ON COLUMN gold.precio_historial.vigente_desde  IS 'Fecha de registro informada por el grifo.';
COMMENT ON COLUMN gold.precio_historial.detectado_en   IS 'Cuándo lo detectó el pipeline.';
COMMENT ON COLUMN gold.precio_historial.corrida_id     IS 'Corrida que lo detectó.';

COMMENT ON COLUMN gold.precio_vigente.dias_antiguedad IS 'Días desde que el grifo informó el precio.';
COMMENT ON COLUMN gold.precio_vigente.precio_antiguo  IS 'TRUE si el precio tiene más de 15 días (puede haber cambiado).';

COMMENT ON COLUMN gold.variacion_precio.precio_anterior            IS 'Precio previo del mismo grifo y producto (LAG).';
COMMENT ON COLUMN gold.variacion_precio.variacion                  IS 'Diferencia en soles frente al precio anterior.';
COMMENT ON COLUMN gold.variacion_precio.variacion_pct              IS 'Diferencia porcentual frente al precio anterior.';
COMMENT ON COLUMN gold.variacion_precio.dias_desde_cambio_anterior IS 'Días entre este cambio y el anterior.';
COMMENT ON COLUMN gold.variacion_precio.es_el_ultimo               IS 'TRUE en el cambio más reciente (ROW_NUMBER).';

COMMENT ON COLUMN gold.ranking_distrito.puesto              IS '1 = más barato del distrito para ese producto (RANK, empates comparten puesto).';
COMMENT ON COLUMN gold.ranking_distrito.grifos_en_distrito  IS 'Grifos con precio actualizado en el distrito (COUNT OVER).';
COMMENT ON COLUMN gold.ranking_distrito.percentil           IS '0 = el más barato, 1 = el más caro (PERCENT_RANK).';
COMMENT ON COLUMN gold.ranking_distrito.sobre_el_mas_barato IS 'Soles por encima del más barato del distrito (MIN OVER).';
COMMENT ON COLUMN gold.ranking_distrito.promedio_distrito   IS 'Precio promedio del distrito (AVG OVER).';

-- ops: monitoreo
COMMENT ON COLUMN ops.corrida.corrida_id      IS 'Número de corrida.';
COMMENT ON COLUMN ops.corrida.fuente          IS 'precios o grifos.';
COMMENT ON COLUMN ops.corrida.inicio          IS 'Inicio (UTC; usar AT TIME ZONE ''America/Lima'').';
COMMENT ON COLUMN ops.corrida.fin             IS 'Fin (UTC).';
COMMENT ON COLUMN ops.corrida.archivo_hash    IS 'Archivo procesado.';
COMMENT ON COLUMN ops.corrida.filas_leidas    IS 'Filas leídas del archivo.';
COMMENT ON COLUMN ops.corrida.filas_cargadas  IS 'Filas que pasaron la calidad y se cargaron.';
COMMENT ON COLUMN ops.corrida.filas_rechazadas IS 'Filas enviadas a cuarentena.';
COMMENT ON COLUMN ops.corrida.mensaje_error   IS 'Error, si la corrida falló.';
COMMENT ON COLUMN ops.corrida.github_run_id   IS 'Ejecución de GitHub Actions (vacío si se corrió en local).';

COMMENT ON COLUMN ops.resultado_calidad.corrida_id      IS 'Corrida evaluada.';
COMMENT ON COLUMN ops.resultado_calidad.regla           IS 'Nombre de la regla (ver docs/calidad.md).';
COMMENT ON COLUMN ops.resultado_calidad.severidad       IS 'bloqueante, cuarentena o aviso.';
COMMENT ON COLUMN ops.resultado_calidad.filas_afectadas IS 'Filas que no cumplieron.';
COMMENT ON COLUMN ops.resultado_calidad.aprobada        IS 'TRUE si la regla se cumplió o solo es aviso.';
COMMENT ON COLUMN ops.resultado_calidad.detalle         IS 'Explicación legible.';

COMMENT ON TABLE  ops.migracion IS 'Migraciones aplicadas a la base (control de versiones del esquema).';
COMMENT ON COLUMN ops.migracion.version     IS 'Número de versión (VNNN).';
COMMENT ON COLUMN ops.migracion.archivo     IS 'Nombre del archivo SQL.';
COMMENT ON COLUMN ops.migracion.checksum    IS 'SHA-256 del archivo: si cambia después de aplicarse, se detiene.';
COMMENT ON COLUMN ops.migracion.aplicada_en IS 'Cuándo se aplicó.';

COMMENT ON COLUMN ops.monitoreo_corrida.filas_leidas_anterior  IS 'Filas leídas en la corrida anterior de la misma fuente (LAG).';
COMMENT ON COLUMN ops.monitoreo_corrida.cambio_filas_pct       IS 'Cambio porcentual de filas frente a la corrida anterior.';
COMMENT ON COLUMN ops.monitoreo_corrida.desde_corrida_anterior IS 'Tiempo desde la corrida anterior: detecta huecos en la programación.';
