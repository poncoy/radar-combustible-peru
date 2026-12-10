"""Configuración central: todo lo ajustable vive aquí, no repartido en el código.

Agregar una región, cambiar un umbral o una URL = editar este archivo.
"""

# ---------- Fuentes ----------
URL_PRECIOS = ("https://www.osinergmin.gob.pe/seccion/centro_documental/hidrocarburos/"
               "SCOP/SCOP-DOCS/{anio}/Registro-precios/Ultimos-Precios-Registrados-EVPC.xlsx")
URL_ARCGIS = ("https://gisem.osinergmin.gob.pe/serverosih/rest/services/"
              "Hidrocarburos_Liquidos/HIDROCARBUROS_LIQUIDOS/MapServer/{capa}/query")
CAPAS_ARCGIS = (35, 36)          # 35 = Grifo y EESS, 36 = Gasocentro y EVP GNV
TAMANO_PAGINA_ARCGIS = 1000      # máximo que acepta el servicio (maxRecordCount)

# ---------- Red ----------
TIMEOUT_SEGUNDOS = 60
INTENTOS_DESCARGA = 3            # el servidor de Osinergmin tuvo timeouts intermitentes

# ---------- Datos ----------
ZONA_HORARIA = "America/Lima"
COLUMNAS_EXCEL = [               # contrato con el Excel SCOP (verificado el 2026-12-10)
    "NRO_REGISTRO", "RUC", "RAZON", "DEPARTAMENTO", "PROVINCIA", "DISTRITO", "DIRECCION",
    "FCHA_REGISTRO", "COD_PRODUCTO", "PRODUCTO", "PRECIO_VENTA", "UNIDAD", "CODIGO_OSINERG",
    "ACTIVIDAD", "COD_ACTIVIDAD", "MARCA", "ULT_PRECIO_DIF_CERO", "PRODUCTO_ACTIVO",
]

# ---------- Calidad ----------
UMBRAL_CAIDA_FILAS = 0.70        # menos del 70 % de filas que la última carga = bloquea
DIAS_PRECIO_ANTIGUO = 15         # medido: p90 = 12 días en Lima y Callao
CAJA_PERU = {"lat": (-18.4, 0.0), "lon": (-81.4, -68.6)}

# Regiones publicadas. Para sumar Arequipa, por ejemplo, se agrega una entrada aquí:
# sus coordenadas se validan contra su caja y la web la puede filtrar.
REGIONES = {
    "lima_callao": {
        "nombre": "Lima Metropolitana y Callao",
        "provincias": {"LIMA", "PROV. CONST. DEL CALLAO"},
        "caja": {"lat": (-12.6, -11.5), "lon": (-77.3, -76.6)},
    },
}

# ---------- Almacenamiento ----------
# Bronze guarda el archivo original N días (~1.7 MB cada uno) y las filas JSONB solo del
# último archivo (~25 MB). Medido el 2026-12-10. El historial real vive en gold.
RETENCION_ARCHIVOS_DIAS = 3

# Copia de cada archivo nuevo fuera de la base (local; en GitHub Actions se sube como artifact)
CARPETA_RESPALDO = "data/respaldo"

# Web: un combustible se muestra solo si lo venden al menos N grifos de la región
MIN_GRIFOS_POR_PRODUCTO = 5
