# Cómo funciona, en detalle

[← Volver al inicio](../README.md)

## 🔄 ¿Cada cuánto se actualizan los datos?

| Dato | Frecuencia automática | Horas (Lima) |
|---|---|---|
| **Precios** de combustible | Cada hora | A los 23 minutos de cada hora |
| **Ubicación** de los grifos | Una vez por semana | Lunes 5:47 a. m. |
| **Web** (mapa y listas) | Después de cada carga de precios exitosa | Pocos minutos después de cada carga |

- **Quién dispara la carga:** un cronjob externo gratuito en [cron-job.org](https://cron-job.org) llama cada hora a la API de GitHub (`workflow_dispatch`). El `schedule` de GitHub queda solo como respaldo, porque saltaba la mayoría de las corridas ([D14](decisiones.md)). Si el archivo de Osinergmin no cambió, la carga termina en ~1 segundo sin tocar los datos.
- **Osinergmin** publica sus precios en su propio ritmo; los grifos informan cada cambio y puede pasar un tiempo hasta que aparece. La web muestra siempre la fecha del último archivo y la fecha en que cada grifo informó su precio.
- Cada ejecución queda registrada (hora, filas leídas, filas apartadas, errores) y se puede consultar en la pestaña **Actions** del repositorio o en la vista `ops.monitoreo_corrida`. Si una carga falla, se abre sola un issue de alerta.
- El horario de precios se cambia en el cronjob de cron-job.org. El respaldo y la carga semanal de ubicaciones están en [`.github/workflows/ingesta.yml`](../.github/workflows/ingesta.yml) (`cron`, en hora UTC = Lima + 5 h).
- **Costo de la base:** cada carga dura ~9 s en promedio y la base pesa ~66 MB; aun con 24 cargas al día, el consumo estimado es de unas 15 CU-horas al mes, por debajo de las 100 del plan gratuito de Neon ([límites](https://neon.com/faqs/free-plan-limits-and-quotas)).

Proyecto de portafolio, sin fines comerciales. Fuente de los datos: Osinergmin (ver [Fuentes](../README.md#fuentes)).

---

## Calidad de datos

| # | Regla | Severidad | Efecto |
|---|---|---|---|
| 1 | Columnas esperadas presentes | bloqueante | Si falta una, la corrida se detiene sin tocar silver ni gold |
| 1b | Columnas nuevas | aviso | Se registran y se guardan en bronze |
| 2 | Precio legible y en rango de su producto | cuarentena | Rangos en `silver.producto` |
| 3 | Producto reconocido y activo | cuarentena | |
| 4 | Sin duplicados por grifo y producto | cuarentena | Se conserva el registro más reciente |
| 5 | Fecha no futura / precio antiguo (más de 15 días) | cuarentena / aviso | Los antiguos se publican en gris |
| 6 | Coordenadas dentro del Perú y de su región | cuarentena | Se anula la coordenada; el grifo se conserva |
| 7 | Caída brusca de filas (menos del 70 %) | bloqueante | Evita publicar un archivo incompleto |
| 8 | Repetir una corrida no duplica | — | Hash del archivo + claves primarias |

Nada se borra en silencio: lo apartado queda en `silver.cuarentena` con la regla y la fila original.

---

## Cifras medidas (2026-12-10)

| Medida | Valor |
|---|---|
| Filas del Excel (todo el Perú) | 19 747 |
| Grifos con precio (Perú / Lima + Callao) | 5751 / 906 |
| Precios válidos tras calidad | 19 715 (32 en cuarentena) |
| Grifos de Lima + Callao con coordenadas | 899 de 906 (99.2 %) |
| Método de cruce (Perú) | 5005 por N.º de registro, 348 por código, 2 por RUC + dirección, 396 sin cruce |
| Tiempo de una corrida completa (descarga + carga en Neon) | 8–14 s |
| Repetir la corrida con el mismo archivo | `sin_cambios` en ~1 s, sin duplicar |
| Cambios de precio detectados entre dos archivos del mismo día | 192 |
| Espacio en Neon | ~56 MB (estable: ~60–70 MB; crece solo el historial) |

Hallazgo clave: el campo `N` de ArcGIS coincide con `NRO_REGISTRO` del Excel, lo que permite cruzar sin depender de direcciones escritas a mano.

---

## Cómo crece sin reescribirse

| Si se necesita… | Se hace… |
|---|---|
| Una columna o tabla nueva | Un archivo `sql/migraciones/V007__....sql`; `python -m src.migrar` lo aplica una sola vez |
| Una fuente nueva (ej.: tipo de cambio BCRP) | Un módulo en `src/fuentes/` + una línea en el registro |
| Otra región (ej.: Arequipa) | Una entrada en `REGIONES` de `config.py` |
| Un producto nuevo o cambiar un rango | Una migración que actualiza `silver.producto` |
| Una regla de calidad nueva | Una función en `quality.py` que usa `Revision.apartar()` |
| Más volumen | Ya se usa `COPY` e índices; el cruce es por conjuntos (pandas `merge`), no fila por fila |

**Límites conocidos:** pensado para decenas o cientos de miles de filas por corrida, no para cientos de millones.

---

## Automatización (GitHub Actions)

| Workflow | Cuándo | Qué hace |
|---|---|---|
| `ci.yml` | En cada push | Corre las pruebas (pytest) |
| `ingesta.yml` | Precios cada hora (disparo externo); coordenadas los lunes; o a mano ("Run workflow") | Aplica migraciones, ejecuta la fuente y respalda el archivo original como artifact (90 días) |
| `publicar.yml` | Después de cada ingesta exitosa, o al cambiar la web | Exporta gold a JSON y publica la web en GitHub Pages |

Corre en servidores de GitHub: no depende de una computadora encendida. La cadena de conexión está en *GitHub Secrets*.

**Monitoreo y alertas:** cada corrida queda en `ops.corrida` (vista `ops.monitoreo_corrida` para compararla con la anterior). Si una ingesta falla, el workflow **abre un issue** con la etiqueta `ingesta-fallida` y el enlace al log; si ya hay uno abierto, lo comenta. Cuando la ingesta vuelve a funcionar, **cierra el issue solo**.

**Respaldo:** cada archivo nuevo se guarda en `data/respaldo/<fuente>/AAAA/MM/` (en local), como artifact en GitHub (90 días), en la base (3 días) y de forma **permanente** en un release mensual del repositorio (`respaldo-AAAA-MM`).

---

## La web

- **Semáforo:** entre los grifos del radio con precio vigente, verde = tercio más barato, ámbar = medio, rojo = más caro; gris = precio con más de 15 días.
- **Ahorro neto:** `(precio_más_cercano − precio) × cantidad − (2 × km_extra ÷ rendimiento) × precio`. La referencia es el grifo más cercano con precio vigente; cantidad y rendimiento los ingresa el usuario (con unidades para GLP y GNV).
- **Privacidad:** la ubicación no se guarda; para medir las rutas por calles se consulta a OSRM (OpenStreetMap).
- La web lee un JSON estático: la base de datos nunca queda expuesta a internet.

---

### SQL con funciones de ventana (`V009`)

| Vista | Funciones | Responde |
|---|---|---|
| `gold.variacion_precio` | `LAG`, `ROW_NUMBER` | ¿Cuánto subió o bajó cada precio frente al anterior, y cada cuántos días cambia? |
| `gold.ranking_distrito` | `RANK`, `PERCENT_RANK`, `MIN/AVG/COUNT OVER` | ¿Qué puesto ocupa cada grifo en su distrito y cuánto está sobre el más barato? |
| `ops.monitoreo_corrida` | `LAG` | ¿Cayeron las filas frente a la corrida anterior? ¿Hubo huecos en la programación? |

```sql
-- Los 3 más baratos de cada distrito para gasohol regular
SELECT distrito, puesto, razon_social, precio, sobre_el_mas_barato
FROM gold.ranking_distrito
WHERE cod_producto = '126' AND puesto <= 3
ORDER BY distrito, puesto;
```

### Código

```
src/
  config.py            # todo lo ajustable: URLs, umbrales, regiones, retención
  extract.py           # descarga con reintentos y hash
  transform.py         # tipado y cruce de coordenadas (operaciones por conjuntos)
  quality.py           # reglas de calidad: bloqueante / cuarentena / aviso
  load.py              # PostgreSQL: COPY masivo, upsert, historial
  fuentes/             # una fuente = un módulo con correr(conn, corrida_id)
    precios_scop.py
    grifos_arcgis.py
  pipeline.py          # corrida controlada: transacción única y registro en ops
  publish.py           # exporta gold a web/data/precios.json
  respaldo.py          # copia de cada archivo nuevo fuera de la base
  migrar.py            # migraciones versionadas de la base
  diccionario.py       # genera docs/diccionario.md desde los comentarios de la base
.github/workflows/     # ci.yml (pruebas), ingesta.yml (programada) y publicar.yml (web)
analisis/              # calibración del factor de rodeo con rutas reales
agente/                # agente de IA: herramientas, guardas, servidor, chat y evaluación
docs/                  # arquitectura y linaje, diccionario, calidad, decisiones
web/                   # index.html + app.js + styles.css (Leaflet, sin frameworks)
sql/migraciones/       # V001__...sql, V002__...sql (se aplican una vez, en orden)
tests/                 # pytest con muestras pequeñas y ficticias
exploracion/           # prueba de cruce inicial (evidencia)
```
