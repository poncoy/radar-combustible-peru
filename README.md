# Radar de combustible Perú

Pipeline de datos que toma los precios oficiales de combustible de **Osinergmin**, los valida, los cruza con la ubicación de cada grifo y los publica para una web que recomienda dónde cargar según el **ahorro neto** (precio menos el costo de desviarse).

**🗺️ Web: https://poncoy.github.io/radar-combustible-peru/**

> **Estado (2026-12-10) — MVP publicado:** mapa de grifos de Lima y Callao, semáforo de precios, recomendación por ahorro neto y «Cómo llegar», con datos oficiales actualizados automáticamente. Pendiente: app instalable en el celular, rutas reales (hoy la distancia es en línea recta) y más regiones.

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
| **gold** | Historial de cambios de precio y vista de consumo | Lo que usa la web; el historial solo crece cuando un precio cambia |
| **ops** | Corridas, resultados de calidad y migraciones aplicadas | Monitoreo y auditoría |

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
.github/workflows/     # ci.yml (pruebas) e ingesta.yml (programada)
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

**Límites conocidos:** pensado para decenas o cientos de miles de filas por corrida, no para cientos de millones. Para ese salto está prevista la Entrega 2 (Databricks + Delta Lake).

---

## Automatización (GitHub Actions)

| Workflow | Cuándo | Qué hace |
|---|---|---|
| `ci.yml` | En cada push | Corre las pruebas (pytest) |
| `ingesta.yml` | Precios cada 3 h; coordenadas los lunes; o a mano ("Run workflow") | Aplica migraciones, ejecuta la fuente y respalda el archivo original como artifact (90 días) |
| `publicar.yml` | Después de cada ingesta exitosa, o al cambiar la web | Exporta gold a JSON y publica la web en GitHub Pages |

Corre en servidores de GitHub: no depende de una computadora encendida. La cadena de conexión está en *GitHub Secrets*. Si una corrida falla, queda en rojo, se registra en `ops.corrida` con el motivo y GitHub avisa por correo.

**Respaldo:** cada archivo nuevo se guarda en `data/respaldo/<fuente>/AAAA/MM/` (en local) y como artifact en GitHub (90 días), además de 3 días dentro de la base.

---

## La web

- **Semáforo:** entre los grifos del radio con precio vigente, verde = tercio más barato, ámbar = medio, rojo = más caro; gris = precio con más de 15 días.
- **Ahorro neto:** `(precio_más_cercano − precio) × cantidad − (2 × km_extra ÷ rendimiento) × precio`. La referencia es el grifo más cercano con precio vigente; cantidad y rendimiento los ingresa el usuario (con unidades para GLP y GNV).
- **Privacidad:** la ubicación se usa solo en el navegador; no se envía ni se guarda.
- La web lee un JSON estático: la base de datos nunca queda expuesta a internet.

---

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
python -m http.server 8000 --directory web       # abrir http://localhost:8000
```

---

## Decisiones

- **PostgreSQL en vez de un data warehouse:** el volumen es pequeño (miles de filas), y SQL con funciones de ventana basta. Costo US$0.
- **Bronze en JSONB:** la fuente puede cambiar de columnas sin aviso; el contrato se valida en Python, no en la tabla.
- **Bronze guarda el archivo original y solo las filas del último:** un Excel en filas JSONB ocupa ~25 MB y el original ~1.7 MB (medido). Guardar 3 días de filas (~300 MB) arriesgaba el plan gratis; con el original son ~20 MB y cualquier archivo se puede reprocesar. El historial real está en `gold.precio_historial`, que solo guarda cambios.
- **El semáforo se calcula en el navegador:** depende del radio que elija el usuario.
- **Sin coordenadas inventadas:** un grifo sin cruce se guarda, pero no se muestra en el mapa.

---

## Fuentes

- Precios: Osinergmin, SCOP — *Últimos precios registrados* (`Ultimos-Precios-Registrados-EVPC.xlsx`).
- Coordenadas: Osinergmin, servicio ArcGIS `HIDROCARBUROS_LIQUIDOS`, capas 35 y 36.
- Mapa: © colaboradores de OpenStreetMap, con Leaflet.

Los términos de reutilización de los datos de Osinergmin están pendientes de revisión.
