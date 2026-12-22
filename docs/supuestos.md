# Supuestos y fuentes

[← Volver al inicio](../README.md)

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
