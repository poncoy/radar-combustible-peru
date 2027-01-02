"""Página de chat del agente. Sin dependencias nuevas.

En tu Mac:  agente/.venv/bin/python -m agente.servidor   ->  http://127.0.0.1:8080
Publicado:  con AGENTE_PUBLICO=1 atiende desde internet, aplica los topes de uso y no registra visitas.
"""
import asyncio
import importlib
import json
import os
import sys
import threading
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from agente import datos, guardas, preguntar, tarjetas, topes

PAGINA = Path(__file__).parent / "web" / "index.html"
MAX_CARACTERES = 300
MAX_ANTERIORES = 3
PUBLICO = os.environ.get("AGENTE_PUBLICO") == "1"
TOPES = topes.Topes()


def _tarjeta(r: dict) -> dict:
    try:
        t = tarjetas.desde(r)
    except Exception as e:      # si la tarjeta falla, la respuesta sale igual en texto
        print(f"error al armar la tarjeta: {type(e).__name__}", file=sys.stderr, flush=True)
        return {}
    return {"tarjeta": t} if t else {}


def responder(cuerpo: bytes) -> tuple[int, dict]:
    """Valida la pregunta y se la pasa al agente. Devuelve (estado HTTP, JSON de respuesta)."""
    try:
        pedido = json.loads(cuerpo)
        texto = pedido["pregunta"].strip()
        anteriores = [m.strip()[:MAX_CARACTERES] for m in (pedido.get("anteriores") or [])[-MAX_ANTERIORES:]]
    except (ValueError, KeyError, TypeError, AttributeError):
        return 400, {"error": "Escribe una pregunta."}
    if not texto:
        return 400, {"error": "Escribe una pregunta."}
    if len(texto) > MAX_CARACTERES:
        return 400, {"error": f"La pregunta es muy larga (máximo {MAX_CARACTERES} caracteres)."}
    datos.precargar_aparte()
    try:
        r = asyncio.run(preguntar.preguntar(texto, anteriores))
    except Exception as e:      # el detalle queda en la consola; al navegador no se le muestra
        print(f"error del agente: {type(e).__name__}", file=sys.stderr, flush=True)
        return 502, {"error": "No pude responder ahora. Intenta de nuevo en un momento."}
    if guardas.cifras_inventadas(r["respuesta"], r["resultados"], [texto, *anteriores]):
        print("respuesta descartada: traía cifras que no salen de los datos", file=sys.stderr, flush=True)
        return 200, {"respuesta": "No pude armar esa respuesta con datos confiables. ¿Me la preguntas de otra forma?",
                     "herramientas": [], "segundos": r["segundos"], "tokens": 0, "costo_usd": r["costo_usd"]}
    return 200, {**_tarjeta(r), "respuesta": r["respuesta"] or "No obtuve respuesta. Intenta reformular la pregunta.",
                 "herramientas": [nombre for nombre, _ in r["herramientas"]],
                 "segundos": r["segundos"],
                 "tokens": r["tokens_entrada"] + r["tokens_salida"],
                 "costo_usd": r["costo_usd"]}


class Manejador(BaseHTTPRequestHandler):
    timeout = 30        # una conexión que no manda nada no se queda ocupando un hilo

    def log_message(self, formato, *argumentos) -> None:
        if not PUBLICO:     # publicado no se escriben direcciones IP en los logs
            super().log_message(formato, *argumentos)

    def _persona(self) -> str:
        reenviado = self.headers.get("X-Forwarded-For", "").split(",")[0].strip()
        return reenviado or self.client_address[0]

    def _enviar(self, estado: int, tipo: str, contenido: bytes) -> None:
        self.send_response(estado)
        self.send_header("Content-Type", tipo)
        self.send_header("Content-Length", str(len(contenido)))
        self.send_header("X-Content-Type-Options", "nosniff")
        self.end_headers()
        self.wfile.write(contenido)

    def do_GET(self) -> None:
        if self.path != "/":
            return self.send_error(HTTPStatus.NOT_FOUND)
        self._enviar(200, "text/html; charset=utf-8", PAGINA.read_bytes())

    def do_POST(self) -> None:
        if self.path != "/preguntar":
            return self.send_error(HTTPStatus.NOT_FOUND)
        # Solo JSON: así otra web abierta en el navegador no puede gastar tu cuota con un formulario.
        if self.headers.get_content_type() != "application/json":
            return self.send_error(HTTPStatus.UNSUPPORTED_MEDIA_TYPE)
        largo = int(self.headers.get("Content-Length") or 0)
        if not 0 < largo <= 8192:
            return self.send_error(HTTPStatus.BAD_REQUEST)
        cuerpo = self.rfile.read(largo)
        motivo = TOPES.rechazo(self._persona()) if PUBLICO else None
        estado, respuesta = (429, {"error": motivo}) if motivo else responder(cuerpo)
        self._enviar(estado, "application/json", json.dumps(respuesta, ensure_ascii=False).encode())


def main() -> None:
    puerto = int(os.environ.get("PORT", "8080"))
    direccion = "0.0.0.0" if PUBLICO else "127.0.0.1"
    preguntar.cargar_env()
    datos.precargar_aparte()
    # la librería de la IA tarda en cargar: se carga ya, no con la primera pregunta
    threading.Thread(target=importlib.import_module, args=("agente.agent",), daemon=True).start()
    print(f"Agente listo en http://{direccion}:{puerto}  (Ctrl+C para cerrar)", flush=True)
    try:
        ThreadingHTTPServer((direccion, puerto), Manejador).serve_forever()
    except KeyboardInterrupt:
        pass


if __name__ == "__main__":
    main()
