# Diccionario de datos

> Generado automáticamente con `python -m src.diccionario` desde los comentarios de la base.
> No editar a mano: cambiar el comentario en una migración nueva y regenerar.

## Capa `bronze`

Datos tal como llegan de Osinergmin (sin transformar).

### `bronze.archivo` (tabla)

Un registro por archivo descargado (Excel de precios o JSON de ArcGIS). Retención: 3 días.

| Columna | Tipo | Nulos | Descripción |
|---|---|---|---|
| `archivo_hash` | text | no | SHA-256 del archivo: identifica el archivo y evita reprocesarlo. |
| `fuente` | text | no | precios (Osinergmin SCOP) o grifos (ArcGIS de Osinergmin). |
| `url` | text | no | Dirección exacta desde donde se descargó. |
| `tamano_bytes` | bigint | no | Tamaño del archivo descargado. |
| `filas` | integer | no | Filas leídas del archivo; base de la regla de caída brusca de filas. |
| `modificado_en` | timestamp with time zone | sí | Fecha de modificación que informa el servidor de Osinergmin. |
| `corrida_id` | bigint | no | Corrida que lo cargó (ops.corrida). |
| `cargado_en` | timestamp with time zone | no | Cuándo se guardó en la base. |
| `contenido` | bytea | sí | Bytes exactos descargados (Excel o JSON de ArcGIS). Permite reprocesar sin volver a descargar. |

### `bronze.grifos_raw` (tabla)

Puntos de ArcGIS (capas 35 y 36) en JSON, sin transformar. Solo del último archivo.

| Columna | Tipo | Nulos | Descripción |
|---|---|---|---|
| `archivo_hash` | text | no | Archivo de origen (bronze.archivo). |
| `capa` | smallint | no | Capa de ArcGIS: 35 o 36. |
| `objectid` | integer | no | Identificador del punto dentro de la capa. |
| `datos` | jsonb | no | Atributos originales del punto, con lon y lat. |

### `bronze.precios_raw` (tabla)

Filas del Excel de precios en JSON, sin transformar. Solo del último archivo.

| Columna | Tipo | Nulos | Descripción |
|---|---|---|---|
| `archivo_hash` | text | no | Archivo de origen (bronze.archivo). |
| `fila` | integer | no | Número de fila en el Excel original. |
| `datos` | jsonb | no | Las 18 columnas originales como texto. |

## Capa `silver`

Datos limpios, tipados y validados por las reglas de calidad.

### `silver.cuarentena` (tabla)

Datos apartados: no se borran, se pueden revisar y explicar.

| Columna | Tipo | Nulos | Descripción |
|---|---|---|---|
| `cuarentena_id` | bigint | no | Identificador de la fila apartada. |
| `corrida_id` | bigint | no | Corrida que la detectó. |
| `origen` | text | no | precio o grifo. |
| `regla` | text | no | Regla de calidad que no cumplió (ver docs/calidad.md). |
| `detalle` | text | sí | Explicación legible del motivo. |
| `registro` | jsonb | no | Fila original completa, para revisarla. |
| `detectado_en` | timestamp with time zone | no | Cuándo se apartó. |

### `silver.grifo` (tabla)

Grifos de todo el Perú. Sin coordenadas si metodo_cruce = sin_cruce (no se inventan).

| Columna | Tipo | Nulos | Descripción |
|---|---|---|---|
| `codigo_osinerg` | text | no | Código único del establecimiento en Osinergmin (clave). |
| `nro_registro` | text | no | Registro de hidrocarburos vigente; llave del cruce con ArcGIS (campo N). |
| `ruc` | text | sí | RUC de la empresa que opera el grifo. |
| `razon_social` | text | sí | Nombre legal de la empresa. |
| `marca` | text | sí | Marca comercial, si la informa. |
| `actividad` | text | sí | Tipo de establecimiento según Osinergmin. |
| `departamento` | text | no | Ubicación política: departamento. |
| `provincia` | text | no | Ubicación política: provincia (LIMA o PROV. CONST. DEL CALLAO en la web). |
| `distrito` | text | no | Ubicación política: distrito. |
| `direccion` | text | sí | Dirección informada a Osinergmin. |
| `lat` | double precision | sí | Latitud (WGS84). NULL si no cruzó o cayó fuera de su región. |
| `lon` | double precision | sí | Longitud (WGS84). NULL si no cruzó o cayó fuera de su región. |
| `capa_gis` | smallint | sí | Capa de ArcGIS de donde salió la coordenada. |
| `metodo_cruce` | text | no | Cómo se obtuvo la ubicación desde ArcGIS. Medido el 2026-12-10: 94.3 % nro_registro, 5.1 % codigo_osinerg. |
| `actualizado_en` | timestamp with time zone | no | Última vez que se actualizó el registro. |

### `silver.precio` (tabla)

Precio vigente validado. fecha_registro la informa el grifo a Osinergmin.

| Columna | Tipo | Nulos | Descripción |
|---|---|---|---|
| `codigo_osinerg` | text | no | Grifo (silver.grifo). |
| `cod_producto` | text | no | Producto (silver.producto). |
| `precio` | numeric(8,2) | no | Precio en soles por unidad, validado contra el rango del producto. |
| `fecha_registro` | timestamp with time zone | no | Cuándo el grifo informó este precio a Osinergmin. |
| `archivo_hash` | text | no | Linaje: archivo de bronze del que salió. |

### `silver.producto` (tabla)

Productos reconocidos y su rango de precio aceptable (S/ por unidad).

| Columna | Tipo | Nulos | Descripción |
|---|---|---|---|
| `cod_producto` | text | no | Código del producto en Osinergmin (ej.: 126 = gasohol regular). |
| `nombre` | text | no | Nombre técnico de Osinergmin. |
| `unidad` | text | no | Unidad de venta: Galones, Metros Cúbicos o Kilogramos. |
| `precio_min` | numeric(8,2) | no | Precio mínimo aceptado (S/ por unidad). Debajo: cuarentena. |
| `precio_max` | numeric(8,2) | no | Precio máximo aceptado (S/ por unidad). Encima: cuarentena. |
| `nombre_publico` | text | no | Nombre que se muestra en la web (lenguaje común). |
| `grupo` | text | no | Agrupación para el selector: Gasolinas, Diésel, Gas. |
| `orden` | smallint | no | Orden en el selector de la web. |

## Capa `gold`

Datos listos para consumir (web, análisis).

### `gold.precio_historial` (tabla)

Serie real de cambios de precio por grifo, acumulada desde el 2026-12-10. Base de las Entregas 2 y 3.

| Columna | Tipo | Nulos | Descripción |
|---|---|---|---|
| `codigo_osinerg` | text | no | Grifo. |
| `cod_producto` | text | no | Producto. |
| `precio` | numeric(8,2) | no | Nuevo precio (S/ por unidad). |
| `vigente_desde` | timestamp with time zone | no | Fecha de registro informada por el grifo. |
| `detectado_en` | timestamp with time zone | no | Cuándo lo detectó el pipeline. |
| `corrida_id` | bigint | no | Corrida que lo detectó. |

### `gold.precio_vigente` (vista)

Precio vigente con ubicación. El semáforo se calcula en el navegador según el radio elegido.

| Columna | Tipo | Nulos | Descripción |
|---|---|---|---|
| `codigo_osinerg` | text | sí | Grifo. |
| `razon_social` | text | sí | Nombre legal de la empresa. |
| `marca` | text | sí | Marca comercial, si la informa. |
| `distrito` | text | sí | Ubicación política: distrito. |
| `provincia` | text | sí | Ubicación política: provincia (LIMA o PROV. CONST. DEL CALLAO en la web). |
| `direccion` | text | sí | Dirección informada a Osinergmin. |
| `lat` | double precision | sí | Latitud (WGS84). NULL si no cruzó o cayó fuera de su región. |
| `lon` | double precision | sí | Longitud (WGS84). NULL si no cruzó o cayó fuera de su región. |
| `cod_producto` | text | sí | Código del producto en Osinergmin (ej.: 126 = gasohol regular). |
| `producto` | text | sí | Nombre técnico del producto (Osinergmin). |
| `unidad` | text | sí | Unidad de venta: Galones, Metros Cúbicos o Kilogramos. |
| `precio` | numeric(8,2) | sí | Nuevo precio (S/ por unidad). |
| `fecha_registro` | timestamp with time zone | sí | Cuándo el grifo informó este precio a Osinergmin. |
| `dias_antiguedad` | integer | sí | Días desde que el grifo informó el precio. |
| `precio_antiguo` | boolean | sí | TRUE si el precio tiene más de 15 días (puede haber cambiado). |

### `gold.ranking_distrito` (vista)

Ranking de precio por distrito y producto (RANK, PERCENT_RANK). Excluye precios con más de 15 días.

| Columna | Tipo | Nulos | Descripción |
|---|---|---|---|
| `distrito` | text | sí | Ubicación política: distrito. |
| `cod_producto` | text | sí | Código del producto en Osinergmin (ej.: 126 = gasohol regular). |
| `producto` | text | sí | Nombre del producto que se muestra en la web. |
| `codigo_osinerg` | text | sí | Grifo. |
| `razon_social` | text | sí | Nombre legal de la empresa. |
| `direccion` | text | sí | Dirección informada a Osinergmin. |
| `precio` | numeric(8,2) | sí | Nuevo precio (S/ por unidad). |
| `puesto` | bigint | sí | 1 = más barato del distrito para ese producto (RANK, empates comparten puesto). |
| `grifos_en_distrito` | bigint | sí | Grifos con precio actualizado en el distrito (COUNT OVER). |
| `percentil` | numeric | sí | 0 = el más barato, 1 = el más caro (PERCENT_RANK). |
| `sobre_el_mas_barato` | numeric | sí | Soles por encima del más barato del distrito (MIN OVER). |
| `promedio_distrito` | numeric | sí | Precio promedio del distrito (AVG OVER). |

### `gold.variacion_precio` (vista)

Subidas y bajadas de precio por grifo y producto (LAG). variacion es NULL en el primer precio conocido.

| Columna | Tipo | Nulos | Descripción |
|---|---|---|---|
| `codigo_osinerg` | text | sí | Grifo. |
| `cod_producto` | text | sí | Código del producto en Osinergmin (ej.: 126 = gasohol regular). |
| `producto` | text | sí | Nombre del producto que se muestra en la web. |
| `vigente_desde` | timestamp with time zone | sí | Fecha de registro informada por el grifo. |
| `precio` | numeric(8,2) | sí | Nuevo precio (S/ por unidad). |
| `precio_anterior` | numeric | sí | Precio previo del mismo grifo y producto (LAG). |
| `variacion` | numeric | sí | Diferencia en soles frente al precio anterior. |
| `variacion_pct` | numeric | sí | Diferencia porcentual frente al precio anterior. |
| `dias_desde_cambio_anterior` | integer | sí | Días entre este cambio y el anterior. |
| `es_el_ultimo` | boolean | sí | TRUE en el cambio más reciente (ROW_NUMBER). |

## Capa `ops`

Monitoreo y control: corridas, calidad y migraciones.

### `ops.corrida` (tabla)

Bitácora de corridas: tiempos, filas y estado. Base del monitoreo y las alertas.

| Columna | Tipo | Nulos | Descripción |
|---|---|---|---|
| `corrida_id` | bigint | no | Número de corrida. |
| `fuente` | text | no | precios o grifos. |
| `inicio` | timestamp with time zone | no | Inicio (UTC; usar AT TIME ZONE 'America/Lima'). |
| `fin` | timestamp with time zone | sí | Fin (UTC). |
| `estado` | text | no | sin_cambios = el archivo tenía el mismo hash que la última carga y no se reprocesó. |
| `archivo_hash` | text | sí | Archivo procesado. |
| `filas_leidas` | integer | sí | Filas leídas del archivo. |
| `filas_cargadas` | integer | sí | Filas que pasaron la calidad y se cargaron. |
| `filas_rechazadas` | integer | sí | Filas enviadas a cuarentena. |
| `mensaje_error` | text | sí | Error, si la corrida falló. |
| `github_run_id` | text | sí | Ejecución de GitHub Actions (vacío si se corrió en local). |

### `ops.migracion` (tabla)

Migraciones aplicadas a la base (control de versiones del esquema).

| Columna | Tipo | Nulos | Descripción |
|---|---|---|---|
| `version` | text | no | Número de versión (VNNN). |
| `archivo` | text | no | Nombre del archivo SQL. |
| `checksum` | text | no | SHA-256 del archivo: si cambia después de aplicarse, se detiene. |
| `aplicada_en` | timestamp with time zone | no | Cuándo se aplicó. |

### `ops.resultado_calidad` (tabla)

Bloqueante detiene la corrida; cuarentena aparta filas; aviso solo registra.

| Columna | Tipo | Nulos | Descripción |
|---|---|---|---|
| `corrida_id` | bigint | no | Corrida evaluada. |
| `regla` | text | no | Nombre de la regla (ver docs/calidad.md). |
| `severidad` | text | no | bloqueante, cuarentena o aviso. |
| `filas_afectadas` | integer | no | Filas que no cumplieron. |
| `aprobada` | boolean | no | TRUE si la regla se cumplió o solo es aviso. |
| `detalle` | text | sí | Explicación legible. |

### `ops.monitoreo_corrida` (vista)

Bitácora con comparación contra la corrida anterior (LAG): detecta caídas de filas y huecos en la programación.

| Columna | Tipo | Nulos | Descripción |
|---|---|---|---|
| `corrida_id` | bigint | sí | Corrida que lo detectó. |
| `fuente` | text | sí | precios o grifos. |
| `estado` | text | sí | sin_cambios = el archivo tenía el mismo hash que la última carga y no se reprocesó. |
| `inicio_lima` | timestamp without time zone | sí | Inicio de la corrida en hora de Lima. |
| `segundos` | numeric | sí | Duración de la corrida en segundos. |
| `filas_leidas` | integer | sí | Filas leídas del archivo. |
| `filas_leidas_anterior` | integer | sí | Filas leídas en la corrida anterior de la misma fuente (LAG). |
| `cambio_filas_pct` | numeric | sí | Cambio porcentual de filas frente a la corrida anterior. |
| `filas_cargadas` | integer | sí | Filas que pasaron la calidad y se cargaron. |
| `filas_rechazadas` | integer | sí | Filas enviadas a cuarentena. |
| `desde_corrida_anterior` | interval | sí | Tiempo desde la corrida anterior: detecta huecos en la programación. |
| `github_run_id` | text | sí | Ejecución de GitHub Actions (vacío si se corrió en local). |
| `mensaje_error` | text | sí | Error, si la corrida falló. |
