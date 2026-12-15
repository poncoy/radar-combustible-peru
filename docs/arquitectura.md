# Arquitectura, linaje y responsables

## Flujo

```mermaid
flowchart LR
    A[Osinergmin SCOP<br>Excel de precios] -->|cada hora| E[src/extract.py]
    B[Osinergmin ArcGIS<br>capas 35 y 36] -->|lunes| E
    E --> R[(data/respaldo<br>artifact 90 días)]
    E --> BR[(bronze<br>archivo + filas JSONB)]
    BR --> T[src/transform.py] --> Q{src/quality.py}
    Q -->|aprobado| S[(silver<br>grifo · precio · producto)]
    Q -->|rechazado| C[(silver.cuarentena)]
    S --> G[(gold<br>historial · vigente · ranking · variación)]
    G --> P[src/publish.py] --> W[web/data/precios.json] --> GP[GitHub Pages]
    E -. registra .-> O[(ops.corrida<br>ops.resultado_calidad)]
```

## Capas

| Capa | Para qué | Retención | Se reconstruye desde |
|---|---|---|---|
| `bronze` | Guardar lo que llegó, tal cual | Archivo original 3 días; filas JSONB solo del último archivo | La fuente o el artifact de respaldo (90 días) |
| `silver` | Datos limpios, tipados y validados | Estado actual (se reemplaza) | `bronze` |
| `gold` | Consumo: web y análisis | `precio_historial` crece solo con cambios | `silver` + historial |
| `ops` | Monitoreo y control | Permanente | — |

## Linaje: de la pantalla a la fuente

Cada dato que ve el usuario se puede rastrear hasta el archivo original:

| Lo que ve el usuario | `gold` | `silver` | `bronze` | Fuente |
|---|---|---|---|---|
| Precio del grifo | `precio_vigente.precio` | `precio.precio` | `precios_raw.datos->>'precio_venta'` | Excel SCOP, columna PRECIO_VENTA |
| Fecha «actualizado hace N días» | `precio_vigente.fecha_registro` | `precio.fecha_registro` | `precios_raw.datos->>'fcha_registro'` | Excel SCOP, columna FCHA_REGISTRO |
| Ubicación en el mapa | `precio_vigente.lat/lon` | `grifo.lat/lon` (+ `metodo_cruce`) | `grifos_raw.datos->>'lat'/'lon'` | ArcGIS, geometría del punto (cruce: campo N = NRO_REGISTRO) |
| Nombre del combustible | — | `producto.nombre_publico` | — | Migración V008 (decisión propia) |
| Archivo de origen | — | `precio.archivo_hash` | `archivo.archivo_hash` + `contenido` | URL en `bronze.archivo.url` |
| Corrida que lo cargó | `precio_historial.corrida_id` | `cuarentena.corrida_id` | `archivo.corrida_id` | `ops.corrida.github_run_id` → log en Actions |

Consulta de ejemplo (de un precio publicado a su archivo y su ejecución en GitHub):

```sql
SELECT p.codigo_osinerg, p.cod_producto, p.precio, a.url, a.modificado_en, c.corrida_id, c.github_run_id
FROM silver.precio p
JOIN bronze.archivo a USING (archivo_hash)
JOIN ops.corrida   c ON c.corrida_id = a.corrida_id
WHERE p.codigo_osinerg = '<código>';
```

## Responsables

| Rol | Quién | Responsabilidad |
|---|---|---|
| Dueño del producto y de los datos | Paúl Oncoy | Decide reglas, rangos de precio, supuestos de costo y qué se publica |
| Proveedor de datos | Osinergmin (SCOP y ArcGIS) | Publica precios y ubicaciones; los grifos informan sus precios |
| Ejecución | GitHub Actions (`ingesta.yml`, `publicar.yml`) | Corre la ingesta y publica la web |
| Disparador | cron-job.org | Lanza la ingesta de precios cada hora por la API de GitHub |
| Custodia | Neon (PostgreSQL) | Base de datos; acceso solo con `DATABASE_URL` en GitHub Secrets |
| Alertas | GitHub Issues (etiqueta `ingesta-fallida`) | Una corrida fallida abre un issue con el error y el enlace al log |

## Frecuencias

| Proceso | Cuándo (hora de Lima) | Workflow |
|---|---|---|
| Precios | Cada hora a los :23 | cron-job.org → `ingesta.yml` (`schedule` de GitHub como respaldo) |
| Ubicación de grifos | Lunes 5:47 a. m. | `ingesta.yml` |
| Publicación de la web | Tras cada ingesta exitosa y cada cambio en `web/` | `publicar.yml` |
| Pruebas | Cada push y pull request | `ci.yml` |
