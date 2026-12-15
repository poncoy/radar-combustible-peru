"""Pasa la clave de Gemini del portapapeles a agente/.env sin mostrarla.

Uso: copia la clave en AI Studio y ejecuta: python -m agente.guardar_clave
"""
import os
import subprocess
import sys
from pathlib import Path

ENV = Path(__file__).parent / ".env"
NOMBRE = "GOOGLE_API_KEY"


def main() -> int:
    clave = subprocess.run(["pbpaste"], capture_output=True, text=True, check=True).stdout.strip()
    if not 30 <= len(clave) <= 200 or any(c.isspace() for c in clave):
        print("El portapapeles no parece una clave. Cópiala de nuevo en AI Studio y repite.")
        return 1
    lineas = ENV.read_text().splitlines() if ENV.exists() else []
    lineas = [l for l in lineas if not l.startswith(NOMBRE + "=")] + [f"{NOMBRE}={clave}"]
    ENV.write_text("\n".join(lineas) + "\n")
    os.chmod(ENV, 0o600)
    subprocess.run(["pbcopy"], input="", text=True, check=True)     # no dejarla en el portapapeles
    print("Clave guardada en agente/.env.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
