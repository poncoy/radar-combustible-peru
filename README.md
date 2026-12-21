# Radar de combustible Perú

**¿Dónde conviene cargar combustible en Lima y Callao?** Un pipeline carga cada hora los precios oficiales de Osinergmin, una web los pone en el mapa y un agente de IA (**Juan "Mecánico"**) responde preguntas con esos mismos datos.

| 🗺️ [**Ver el mapa**](https://poncoy.github.io/radar-combustible-peru/) | 💬 [**Preguntarle a Juan**](https://radar-combustible-agente.onrender.com/) |
|---|---|

El chat usa un plan gratuito: si estaba dormido, la primera carga tarda cerca de un minuto.

<p>
  <img src="docs/img/mapa.jpg" alt="Mapa con los grifos recomendados y el costo de ir a cada uno" width="68%">
  <img src="docs/img/juan.jpg" alt="Juan responde el precio promedio de GLP y gasolina regular" width="28%">
</p>

## Qué demuestra este proyecto

| Tema | Cómo está resuelto |
|---|---|
| Ingesta | Carga programada cada hora, sin duplicar si el archivo no cambió, con alerta si falla |
| Calidad de datos | Reglas bloqueantes y cuarentena: nada se borra en silencio |
| Modelo | Capas bronze / silver / gold en PostgreSQL y SQL con funciones de ventana |
| Agente de IA | Google ADK + Gemini. El modelo elige entre herramientas fijas; no escribe SQL |
| Seguridad | El agente entra a la base con un usuario de solo lectura, con límite de tiempo, filas y uso |
| Control de respuestas | Una respuesta con un precio que no sale de los datos se descarta |
| Evaluación | 100 preguntas sobre una foto fija de los datos: 93 sin fallos (2026-12-17) |

📚 Documentación: [arquitectura y linaje](docs/arquitectura.md) · [diccionario de datos](docs/diccionario.md) · [calidad](docs/calidad.md) · [decisiones](docs/decisiones.md)

## El agente

```
pregunta → Gemini elige la herramienta → consulta fija a PostgreSQL (solo lectura)
         → respuesta → revisión de cifras → tarjeta gráfica en el chat
```

- **Qué responde:** dónde conviene cargar (con el costo del viaje), el más barato o más caro, promedios y rangos, comparación entre distritos, cambios de precio y si conviene ir a otro distrito.
- **Qué no responde:** colas, calidad del combustible, medios de pago ni predicciones; Osinergmin no publica esos datos. Tampoco la marca comercial: la fuente solo trae la razón social.
- **Privacidad:** lo que se escribe se envía a Google Gemini, y el lugar mencionado, a OpenStreetMap. El botón «¿Cuál me queda más cerca?» calcula la distancia en el navegador.
- **Código:** carpeta [`agente/`](agente/); la evaluación está en [`agente/evaluacion/`](agente/evaluacion/).

> 📎 **¿De dónde salen los números?** Cada supuesto de la web (rendimiento por combustible, velocidades, mantenimiento, valor del tiempo) tiene su fuente en la tabla [Supuestos y fuentes](#distancia-real-factor-de-rodeo-calibrado). Los rendimientos también se explican dentro de la web, en «Mi auto y mi carga».

## 🔄 ¿Cada cuánto se actualizan los datos?

| Dato | Frecuencia automática | Horas (Lima) |
|---|---|---|
| **Precios** de combustible | Cada hora | A los 23 minutos de cada hora |
| **Ubicación** de los grifos | Una vez por semana | Lunes 5:47 a. m. |
| **Web** (mapa y listas) | Después de cada carga de precios exitosa | Pocos minutos después de cada carga |

- **Quién dispara la carga:** un cronjob externo gratuito en [cron-job.org](https://cron-job.org) llama cada hora a la API de GitHub (`workflow_dispatch`). El `schedule` de GitHub queda solo como respaldo, porque saltaba la mayoría de las corridas ([D14](docs/decisiones.md)). Si el archivo de Osinergmin no cambió, la carga termina en ~1 segundo sin tocar los datos.
- **Osinergmin** publica sus precios en su propio ritmo; los grifos informan cada cambio y puede pasar un tiempo hasta que aparece. La web muestra siempre la fecha del último archivo y la fecha en que cada grifo informó su precio.
- Cada ejecución queda registrada (hora, filas leídas, filas apartadas, errores) y se puede consultar en la pestaña **Actions** del repositorio o en la vista `ops.monitoreo_corrida`. Si una carga falla, se abre sola un issue de alerta.
- El horario de precios se cambia en el cronjob de cron-job.org. El respaldo y la carga semanal de ubicaciones están en [`.github/workflows/ingesta.yml`](.github/workflows/ingesta.yml) (`cron`, en hora UTC = Lima + 5 h).
- **Costo de la base:** cada carga dura ~9 s en promedio y la base pesa ~66 MB; aun con 24 cargas al día, el consumo estimado es de unas 15 CU-horas al mes, por debajo de las 100 del plan gratuito de Neon ([límites](https://neon.com/faqs/free-plan-limits-and-quotas)).

Proyecto de portafolio, sin fines comerciales. Fuente de los datos: Osinergmin (ver [Fuentes](#fuentes)).

---

## Arquitectura

```mermaid
flowchart LR
    subgraph Fuentes oficiales
        A[Excel SCOP<br/>precios por grifo<br/>~cada 6 h]
        B[ArcGIS Osinergmin<br/>capas 35 y 36<br/>coordenadas]
    end
    subgraph "GitHub Actions (Python)"
        E[extract] --> Q1[quality<br/>reglas bloqueantes]
        Q1 --> T[transform] --> Q2[quality<br/>cuarentena y avisos] --> L[load]
    end
    subgraph "PostgreSQL (Neon)"
        BR[(bronze<br/>archivo original + filas JSONB)]
        SI[(silver<br/>limpio + coordenadas)]
        CU[(silver.cuarentena)]
        GO[(gold<br/>vigente + historial)]
        OP[(ops<br/>corridas y calidad)]
    end
    A --> E
    B --> E
    L --> BR --> SI --> GO
    L --> CU
    L --> OP
    GO --> W[JSON estático<br/>GitHub Pages + Leaflet]
```

| Capa | Qué guarda | Por qué |
|---|---|---|
| **bronze** | El archivo original (bytes exactos, 3 días) y las filas del último archivo en JSONB | Linaje y reprocesamiento. Si la fuente agrega columnas, no se pierde nada |
| **silver** | Grifos con coordenadas, precio vigente tipado, cuarentena | Una sola versión limpia y validada |
| **gold** | Historial de cambios, vista de consumo y vistas analíticas | Lo que usa la web; el historial solo crece cuando un precio cambia |
| **ops** | Corridas, resultados de calidad, migraciones y monitoreo | Monitoreo y auditoría |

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
- **Privacidad:** la ubicación se usa solo en el navegador; no se envía ni se guarda.
- La web lee un JSON estático: la base de datos nunca queda expuesta a internet.

---

## Distancia real: factor de rodeo calibrado

La web no mide en línea recta: en Lima se maneja por calles. `analisis/factor_rodeo.py` toma una
**muestra estratificada de 436 rutas reales** (40 orígenes al azar × grifos a 0.5–10 km) y mide la
ruta por calles con OSRM (OpenStreetMap). Resultado (2026-12-10):

| Distancia en línea recta | Factor (mediana) | p10–p90 |
|---|---|---|
| 0.5–1 km | ×1.59 | 1.19–2.80 |
| 1–3 km | ×1.48 | 1.23–2.16 |
| 3–5 km | ×1.39 | 1.18–2.22 |
| 5–10 km | ×1.33 | 1.16–2.03 |

Error medio de la distancia: **32 % en línea recta → 16 % con el factor**. Sin tráfico.
Con eso la web estima, desde tu ubicación, los **km por calles y los minutos de ida y de ida y
vuelta** (sin tráfico, medido: 39 km/h; hora punta: 18 km/h, *suposición* aún no calibrada) y
ordena por **precio final**, como un buscador de vuelos con todo incluido:
`precio_final = (precio × cantidad + combustible ida y vuelta + mantenimiento + tiempo × valor de tu hora) ÷ cantidad`.

| Supuesto (editable en la web) | Valor por defecto | Fuente |
|---|---|---|
| Rendimiento en Lima | 30 km/galón | Taxistas y calculadoras peruanas: 28–35 km/galón en tráfico de Lima ([Infobae 2026](https://www.infobae.com/peru/2026/03/03/subiran-las-tarifas-de-taxi-choferes-pasaran-de-s-20-en-gnv-a-mas-de-s-70-diarios-en-gasolina/), [Naran](https://naran.blog/kia-soluto-para-taxi-por-aplicativo-consumo-y-costos/), [Guía Vehicular](https://guiavehicular.net.pe/herramientas/calculadora-consumo-gasolina/)) |
| Rendimiento del GLP | 25 km/galón | **Fuente oficial:** Minem, [RD 382-2021-MINEM/DGH, apéndice](https://www.servilex.pe/documents/ambiente/rd382-2021-MINEM-DGH-anexo.pdf): 1 galón de gasolina equivale a 1.2 galones de GLP (122.33 vs 100.93 MJ/galón), así que 30 ÷ 1.2 = 25. Contraste: el DOE de EE. UU. da 27 % menos energía por galón de propano ([AFDC](https://afdc.energy.gov/fuels/properties)); un BYD S6 2.0 L en Lima rinde ~23 km/galón en ciudad ([Foros Perú](https://www.forosperu.net/temas/glp-y-gnv-cuantos-km-recorro-con-10-soles.681871/)); un taxista dice 40–45 km/galón de GLP frente a 55 de gasolina, es decir 73–82 % ([RPP](https://rpp.pe/lima/actualidad/conductores-expresan-malestar-por-elevado-precio-del-glp-mejor-usamos-gasolina-noticia-1364945)). Rango razonable: 22–27 km/galón. La misma tabla del Minem (1 galón de gasolina = 3.1 m³ de GNV) confirma los 10 km/m³ del GNV |
| Velocidad promedio | 17.2 km/h | [TomTom Traffic Index 2025, Lima](https://www.tomtom.com/traffic-index/city/lima/): 10 km en 34 min 53 s |
| Hora punta | 13.9 km/h mañana, 11.7 km/h noche | [AAP con datos TomTom 2025](https://aap.org.pe/tomtom-2025-lima-pierde-velocidad-y-se-ubica-quinta-a-nivel-mundial-ranking-tomtom-2025/) |
| Consumo atascado (ralentí) | 1 L/h ≈ 0.26 galones/h | [km77](https://www.km77.com/revista/engendro-mecanico/consumo-coche-parado-motor-encendido/?amp=1): 0.5–1.2 L/h |
| Mantenimiento y llantas | S/ 0.10 por km | Autos de taxi por app en Lima: S/ 200–400 al mes ([Formularios Perú](https://formulariosperu.com/consultas/cuanto-gana-un-taxista-de-uber-en-lima-al-mes-realmente-2026/)) con ~4,000–5,000 km |
| Valor de tu hora | S/ 11 | INEI: ingreso promedio Lima 2025 S/ 2,291 al mes ([Gestión](https://gestion.pe/economia/ingreso-mensual-aumento-91-en-lima-durante-segundo-trimestre-del-2025-noticia/)) ÷ ~208 h |
| Antigüedad del auto | +10 % (5–10 años) | **Sin fuente**: estimación; mejor medir el rendimiento propio |

Modelo: el rendimiento en Lima ya incluye el tráfico promedio; si se elige una hora más lenta,
los minutos extra se cobran como consumo en ralentí.
El botón «Simular recorrido real» pide la ruta por calles a OSRM (gratis, sin tráfico) y recalcula;
el tiempo con tráfico se consulta abriendo Google Maps (su API de datos es de pago).

## Ejecutar en local

Requisitos: Python 3.11+ y una base PostgreSQL (se usa Neon, plan gratis).

```bash
python -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
echo "DATABASE_URL=postgresql://..." > .env      # nunca se sube (está en .gitignore)
python -m pytest                                 # pruebas
python -m src.migrar                             # crea o actualiza la base
python -m src.pipeline grifos                    # coordenadas
python -m src.pipeline precios                   # precios
python -m src.publish                            # genera web/data/precios.json
python -m src.diccionario                        # regenera docs/diccionario.md
python -m http.server 8000 --directory web       # abrir http://localhost:8000
```

---

## Decisiones

Resumen en [docs/decisiones.md](docs/decisiones.md) (14 decisiones con contexto y consecuencia, y riesgos conocidos).

---

## Fuentes

- Precios: Osinergmin, SCOP — *Últimos precios registrados* (`Ultimos-Precios-Registrados-EVPC.xlsx`).
- Coordenadas: Osinergmin, servicio ArcGIS `HIDROCARBUROS_LIQUIDOS`, capas 35 y 36.
- Mapa: © colaboradores de OpenStreetMap, con Leaflet.

Los términos de reutilización de los datos de Osinergmin están pendientes de revisión.
