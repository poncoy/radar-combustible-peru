# Decisiones de diseño

Formato corto de ADR: contexto → decisión → consecuencia. Fecha entre paréntesis.

## D1. PostgreSQL (Neon) en vez de un data warehouse (2026-12-10)
- **Contexto:** ~20 mil filas por archivo, presupuesto US$0.
- **Decisión:** Neon PostgreSQL, plan gratuito.
- **Consecuencia:** SQL con funciones de ventana basta para el análisis.

## D2. Bronze en JSONB + archivo original (2026-12-10)
- **Contexto:** Osinergmin puede cambiar columnas sin aviso. Un Excel en filas JSONB ocupa ~25 MB; el original, ~1.7 MB (medido).
- **Decisión:** el contrato se valida en Python; bronze guarda el archivo original 3 días y las filas solo del último archivo. Respaldo de 90 días como artifact de GitHub.
- **Consecuencia:** la base se mantiene en ~60–70 MB y cualquier archivo se puede reprocesar.

## D3. Historial que solo guarda cambios (2026-12-10)
- **Decisión:** `gold.precio_historial` inserta una fila solo cuando el precio cambia.
- **Consecuencia:** se acumula una serie histórica real sin llenar el plan gratis.

## D4. Cruce de ubicación sin inventar coordenadas (2026-12-10)
- **Decisión:** prioridad `nro_registro` → `codigo_osinerg` → RUC + dirección normalizada → sin cruce. Coordenadas fuera de su región se anulan.
- **Consecuencia:** 899 de 906 grifos de Lima y Callao con ubicación; los demás no salen en el mapa.

## D5. Migraciones versionadas propias (2026-12-10)
- **Decisión:** `sql/migraciones/VNNN__*.sql` + `src/migrar.py` con checksum (como Flyway, en 50 líneas).
- **Consecuencia:** el esquema se reproduce en cualquier base; una migración aplicada no se edita.

## D6. Web estática en GitHub Pages (2026-12-10)
- **Decisión:** gold se exporta a un JSON (~340 KB) y la web lo lee; sin servidor.
- **Consecuencia:** US$0 y https gratis. Límite: Pages no es para un negocio; sirve para un portafolio.

## D7. Nombres públicos de combustibles en la base (2026-12-10)
- **Contexto:** «GASOHOL 90 PLUS» o «GAS NATURAL VEHICULAR» no los entiende el usuario final.
- **Decisión:** `silver.producto.nombre_publico` (migración V008); la web no tiene nombres escritos a mano.

## D8. Distancia por calles con un factor de rodeo calibrado (2026-12-10)
- **Contexto:** la línea recta subestima el camino real.
- **Decisión:** muestra estratificada de 436 rutas reales con OSRM (`analisis/factor_rodeo.py`): ×1.33 a ×1.59 según la distancia.
- **Consecuencia:** el error medio de distancia baja de 32 % a 16 %.

## D9. Precio final con traslado, con supuestos citados (2026-12-11)
- **Contexto:** el usuario quiere saber si conviene ir más lejos, como un buscador de vuelos con todo incluido.
- **Decisión:** `precio_final = (surtidor + combustible ida y vuelta + mantenimiento + tiempo × valor de la hora) ÷ cantidad`. Velocidades de TomTom 2025, rendimiento de reportes de taxistas, ingreso promedio del INEI; todo editable por el usuario.
- **Consecuencia:** ranking, colores y Top 3 usan el mismo criterio. Los supuestos sin fuente (antigüedad del auto) están marcados como tales.

## D10. Rutas con OSRM y no con Google Maps (2026-12-11)
- **Contexto:** la API de datos de Google es de pago y exige una clave que no puede ir en una web estática.
- **Decisión:** OSRM (OpenStreetMap, gratis) para el trazo y los km; Google Maps solo como enlace para ver el tráfico real.
- **Consecuencia:** el tiempo es una estimación por hora del día, no tráfico en vivo. El servidor público de OSRM es de demostración: con muchos usuarios habría que montar uno propio.

## D11. Alertas como issues de GitHub (2026-12-11)
- **Decisión:** si la ingesta falla, el workflow abre (o comenta) un issue con la etiqueta `ingesta-fallida` y el enlace al log.
- **Consecuencia:** alerta visible, con historial y sin servicios externos.

## D12. Respaldo permanente en GitHub Releases (2026-12-11)
- **Contexto:** el archivo original vive 3 días en la base y 90 días como artifact; después se perdía.
- **Decisión:** cada archivo nuevo se sube a un release mensual (`respaldo-AAAA-MM`) del mismo repositorio. Se descartó Backblaze B2: otra cuenta y otra credencial por un beneficio que aquí no hace falta.
- **Consecuencia:** ~1.7 MB por archivo, unos 14 MB al día; sin costo mientras el repositorio sea público. Si crece, mover a B2.

## D13. Repositorio recreado (2026-12-11)
- **Contexto:** el primer commit llevaba una línea `Co-Authored-By` de Claude. Se reescribió la historia, pero GitHub conserva el commit huérfano y seguía mostrando a Claude como colaborador. Support no borra datos no sensibles.
- **Decisión:** borrar y recrear el repositorio con el mismo nombre y subir el historial limpio.
- **Consecuencia:** se perdió el historial de ejecuciones y los artifacts; Pages y el secreto `DATABASE_URL` se configuraron de nuevo. Regla: ningún commit lleva firma de Claude.

## D14. Disparador externo para la carga horaria (2026-12-14)
- **Contexto:** en el repositorio recreado, el `schedule` de GitHub Actions corrió 2 de unas 38 veces esperadas (13–14 dic).
- **Decisión:** un cronjob de cron-job.org llama cada hora a `workflow_dispatch` con un token de GitHub de alcance mínimo (solo este repositorio, Actions lectura y escritura).
- **Consecuencia:** costo cero. El token queda guardado en un servicio externo y vence (diciembre 2027): al vencer deja de cargar y hay que regenerarlo. La carga semanal de ubicaciones sigue dependiendo del `schedule` de GitHub.

## Riesgos conocidos
- **Programación de GitHub:** las corridas `schedule` pueden retrasarse o saltarse cuando GitHub está saturado (medido el 2026-12-11: entre la 1:00 a. m. y el mediodía de Lima se esperaban 4 corridas y corrió 1, con ~1.5 h de retraso). Mitigación: disparador externo para precios (D14) y la vista `ops.monitoreo_corrida`, que muestra el tiempo entre corridas.
- **Token del disparador:** si vence o se revoca, la carga horaria se detiene; cron-job.org avisa por correo cuando una ejecución falla.
- **Repositorio inactivo:** GitHub pausa los workflows programados tras 60 días sin actividad.
- **Fuente única:** si Osinergmin cambia la URL o el formato, la corrida se bloquea (regla 1) y abre un issue.

## D15. Ruta real y tráfico por hora antes de recomendar (2026-12-23)
- **Contexto:** en la calle, un grifo estimado a 3.2 km y 11 min estaba a 5.8 km y 37 min (Waze, 8 p. m.).
- **Decisión:** la web mide con OSRM (servicio de tablas) la ruta a cada grifo del radio y aplica el modelo de tráfico por franja horaria del agente. El factor de rodeo (D8) queda solo como respaldo, avisando.
- **Consecuencia:** la ubicación se envía a OSRM al calcular. El tiempo sigue siendo típico, no en vivo. La gasolina y el gasohol del mismo tipo (regular o premium) se muestran como uno solo, con el precio más reciente. El chat usa la misma regla y también mide la ruta real desde el centro del distrito.

## D16. El punto de salida siempre a la vista y corregible (2026-12-24)
- **Contexto:** la web mostraba tiempos desde un punto que no era el del usuario, sin decir desde dónde calculaba: el equipo puede errar cientos de metros o kilómetros, y un toque en el mapa movía el punto sin avisar.
- **Decisión:** se pide la ubicación de alta precisión; se muestra el margen de error; el punto es un pin grande y arrastrable; cerrar un globo ya no lo mueve. Los tiempos dicen «en auto» y, si no caben sobre la ruta sin tapar, van a una esquina del mapa.
- **Consecuencia:** no se puede garantizar que el equipo dé la posición correcta; la corrección queda en manos del usuario.
