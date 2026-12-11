# Calidad de datos

Las reglas están en `src/quality.py` y se prueban en `tests/test_quality.py`. Cada corrida guarda el
resultado de **todas** las reglas en `ops.resultado_calidad`, aprueben o no.

## Severidades

| Severidad | Qué pasa | Por qué |
|---|---|---|
| **bloqueante** | La corrida se detiene y hace *rollback*: silver y gold quedan como estaban | Un archivo roto no debe reemplazar datos buenos |
| **cuarentena** | La fila se aparta a `silver.cuarentena` con la regla, el motivo y la fila original | Nada se borra en silencio; se puede revisar y explicar |
| **aviso** | Solo se registra | Situaciones normales que conviene vigilar |

## Reglas

| # | Regla (`ops.resultado_calidad.regla`) | Severidad | Qué revisa |
|---|---|---|---|
| 1 | `columnas_esperadas` | bloqueante | Las 18 columnas del contrato con el Excel (`config.COLUMNAS_EXCEL`) |
| 1b | `columnas_nuevas` | aviso | Columnas que Osinergmin agregue sin aviso (se guardan en bronze) |
| 2 | `precio_en_rango` | cuarentena | Precio legible y dentro del rango de su producto (`silver.producto`) |
| 3 | `producto_reconocido` | cuarentena | El código de producto existe en el catálogo |
| 3b | `producto_activo` | cuarentena | Osinergmin marca el producto como activo en ese grifo |
| 4 | `sin_duplicados` | cuarentena | Un precio por grifo y producto (se queda el más reciente) |
| 5 | `fecha_no_futura` | cuarentena | La fecha de registro no es posterior a hoy |
| 5b | `precio_antiguo` | aviso | Precio con más de 15 días (la web lo muestra en gris) |
| 6 | `coordenadas_validas` | cuarentena | Coordenada dentro del Perú y de la caja de su región; si no, se anula y el grifo se conserva |
| 6b | `grifo_con_coordenadas` | aviso | Grifos sin ubicación (no se inventan coordenadas) |
| 7 | `caida_de_filas` | bloqueante | El archivo trae al menos el 70 % de las filas de la última carga |
| 8 | Idempotencia | — | Hash del archivo + claves primarias: repetir una corrida no duplica |
| — | `cambios_de_precio` | aviso | Cuántos precios cambiaron (alimenta `gold.precio_historial`) |

Los rangos de precio y el umbral de 15 días salen de los datos medidos el 2026-12-10 (p90 de antigüedad = 12 días).

## Resultados acumulados (al 2026-12-11)

| Regla | Severidad | Filas afectadas (todas las corridas) |
|---|---|---|
| `producto_activo` | cuarentena | 68 |
| `precio_en_rango` | cuarentena | 60 |
| `producto_reconocido` | cuarentena | 4 |
| `coordenadas_validas` | cuarentena | 4 |
| `fecha_no_futura`, `sin_duplicados` | cuarentena | 0 |
| `columnas_esperadas`, `caida_de_filas` | bloqueante | 0 (nunca se bloqueó una corrida) |

## Consultas útiles

```sql
-- Qué se apartó en la última corrida y por qué
SELECT regla, detalle, registro
FROM silver.cuarentena
WHERE corrida_id = (SELECT max(corrida_id) FROM ops.corrida)
ORDER BY regla;

-- Corridas con caída de filas o huecos en la programación
SELECT corrida_id, fuente, estado, inicio_lima, filas_leidas, cambio_filas_pct, desde_corrida_anterior
FROM ops.monitoreo_corrida
ORDER BY corrida_id DESC
LIMIT 20;
```
