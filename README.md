# Radar de combustible Perú

[![Pruebas](https://github.com/poncoy/radar-combustible-peru/actions/workflows/ci.yml/badge.svg)](https://github.com/poncoy/radar-combustible-peru/actions/workflows/ci.yml)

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

📚 Documentación: [cómo funciona](docs/como-funciona.md) · [arquitectura y linaje](docs/arquitectura.md) · [diccionario de datos](docs/diccionario.md) · [calidad](docs/calidad.md) · [decisiones](docs/decisiones.md)

📎 **¿De dónde salen los números?** Cada supuesto de la web tiene su fuente en [Supuestos y fuentes](docs/supuestos.md).

## El agente

```
pregunta → Gemini elige la herramienta → consulta fija a PostgreSQL (solo lectura)
         → respuesta → revisión de cifras → tarjeta gráfica en el chat
```

- **Qué responde:** dónde conviene cargar (con el costo del viaje), el más barato o más caro, promedios y rangos, comparación entre distritos, cambios de precio y si conviene ir a otro distrito.
- **Qué no responde:** colas, calidad del combustible, medios de pago ni predicciones; Osinergmin no publica esos datos. Tampoco la marca comercial: la fuente solo trae la razón social.
- **Privacidad:** lo que se escribe se envía a Google Gemini, y el lugar mencionado, a OpenStreetMap. El botón «¿Cuál me queda más cerca?» calcula la distancia en el navegador.
- **Código:** carpeta [`agente/`](agente/); la evaluación está en [`agente/evaluacion/`](agente/evaluacion/).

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
python -m src.diccionario                        # regenera docs/diccionario.md
python -m http.server 8000 --directory web       # abrir http://localhost:8000
```

---

## Decisiones

Resumen en [docs/decisiones.md](docs/decisiones.md) (14 decisiones con contexto y consecuencia, y riesgos conocidos).

---

## Fuentes

Proyecto de portafolio, sin fines comerciales.

- Precios: Osinergmin, SCOP — *Últimos precios registrados* (`Ultimos-Precios-Registrados-EVPC.xlsx`).
- Coordenadas: Osinergmin, servicio ArcGIS `HIDROCARBUROS_LIQUIDOS`, capas 35 y 36.
- Mapa: © colaboradores de OpenStreetMap, con Leaflet.

Los términos de reutilización de los datos de Osinergmin están pendientes de revisión.
