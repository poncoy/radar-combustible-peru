"""Genera la clave de agente_lectura sin mostrarla.

Uso: python -m agente.preparar_usuario
Escribe agente/.env (ignorado por git) y deja el SQL, ya con la clave, en el portapapeles.
Si agente/.env ya existe, no cambia la clave: solo vuelve a copiar el SQL.
"""
import os
import secrets
import subprocess
import sys
from pathlib import Path
from urllib.parse import urlsplit, urlunsplit

AQUI = Path(__file__).parent


def copiar_sql(clave: str) -> None:
    sql = (AQUI / "sql" / "usuario_lectura.sql").read_text()
    subprocess.run(["pbcopy"], input=sql.replace("'PON_AQUI_LA_CLAVE'", f"'{clave}'"), text=True, check=True)
    print("Listo. Pega (Cmd+V) en el SQL Editor de Neon y pulsa Run.")


def main() -> int:
    destino = AQUI / ".env"
    if destino.exists():      # ya hay clave: no se cambia, solo se vuelve a copiar el SQL
        url = next(l.split("=", 1)[1] for l in destino.read_text().splitlines()
                   if l.startswith("AGENTE_DATABASE_URL="))
        copiar_sql(urlsplit(url.strip()).password)
        return 0
    duena = next(l.split("=", 1)[1].strip().strip("\"'")
                 for l in (AQUI.parent / ".env").read_text().splitlines()
                 if l.startswith("DATABASE_URL="))
    partes = urlsplit(duena)
    clave = secrets.token_urlsafe(24) + "aA1_"
    red = f"agente_lectura:{clave}@{partes.netloc.rsplit('@', 1)[1]}"
    url = urlunsplit(partes._replace(netloc=red))
    with open(os.open(destino, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600), "w") as f:
        f.write(f"AGENTE_DATABASE_URL={url}\n")
    copiar_sql(clave)
    return 0


if __name__ == "__main__":
    sys.exit(main())
