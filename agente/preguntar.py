"""Hace UNA pregunta al agente y muestra qué herramienta usó, tokens, latencia y costo.

Uso: python -m agente.preguntar "¿Dónde cargo GLP cerca de Lince?"
"""
import asyncio
import contextlib
import os
import sys
import time
from pathlib import Path

# Precio de lista del plan de pago (US$ por 1M de tokens) para estimar el costo, aunque se pague 0.
USD_ENTRADA, USD_SALIDA = 0.30, 2.50
MAX_LLAMADAS_AL_MODELO = 5


def cargar_env() -> None:
    env = Path(__file__).parent / ".env"
    if env.exists():
        for linea in env.read_text().splitlines():
            if "=" in linea and not linea.startswith("#"):
                nombre, valor = linea.split("=", 1)
                os.environ.setdefault(nombre.strip(), valor.strip().strip("\"'"))


def con_contexto(texto: str, anteriores: list[str]) -> str:
    if not anteriores:
        return texto
    previos = "\n".join(f"- {m}" for m in anteriores)
    return f"Lo que la persona escribió antes:\n{previos}\nSu mensaje de ahora:\n{texto}"


async def preguntar(texto: str, anteriores: list[str] | None = None) -> dict:
    escrito = " ".join([*(anteriores or []), texto])
    texto = con_contexto(texto, anteriores or [])
    cargar_env()
    from google.adk.agents.run_config import RunConfig
    from google.adk.runners import InMemoryRunner
    from google.genai import types

    from agente import redaccion
    from agente.agent import root_agent

    runner = InMemoryRunner(agent=root_agent, app_name="radar")
    sesion = await runner.session_service.create_session(app_name="radar", user_id="local")
    herramientas_usadas, resultados, partes, entrada, salida, llamadas = [], [], [], 0, 0, 0
    inicio = time.perf_counter()
    eventos = runner.run_async(
        user_id="local", session_id=sesion.id,
        new_message=types.Content(role="user", parts=[types.Part(text=texto)]),
        run_config=RunConfig(max_llm_calls=MAX_LLAMADAS_AL_MODELO))
    async for evento in eventos:
        herramientas_usadas += [(c.name, dict(c.args or {})) for c in evento.get_function_calls()]
        resultados += [r.response for r in evento.get_function_responses()]
        if uso := evento.usage_metadata:
            llamadas += 1
            entrada += uso.prompt_token_count or 0
            salida += (uso.candidates_token_count or 0) + (uso.thoughts_token_count or 0)
        if evento.is_final_response() and evento.content:
            partes += [p.text for p in evento.content.parts or [] if p.text and not p.thought]
        if len(herramientas_usadas) == len(resultados) == 1 and not partes:
            if lista := redaccion.redactar(escrito, herramientas_usadas[0][0], resultados[0]):
                partes = [lista]      # caso común: ya está escrita, sin una segunda llamada al modelo
                break
    with contextlib.suppress(RuntimeError):
        await eventos.aclose()
    return {"respuesta": "".join(partes).strip(), "herramientas": herramientas_usadas,
            "resultados": resultados, "llamadas_modelo": llamadas,
            "tokens_entrada": entrada, "tokens_salida": salida,
            "segundos": round(time.perf_counter() - inicio, 1),
            "costo_usd": round((entrada * USD_ENTRADA + salida * USD_SALIDA) / 1_000_000, 6)}


def main() -> int:
    if len(sys.argv) < 2:
        print(__doc__)
        return 1
    r = asyncio.run(preguntar(" ".join(sys.argv[1:])))
    print(r.pop("respuesta"))
    del r["resultados"]
    print("—", r)
    return 0


if __name__ == "__main__":
    sys.exit(main())
