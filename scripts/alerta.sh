#!/usr/bin/env bash
# Correos de alerta claros: abre (o cierra) un issue de GitHub, que llega al correo.
# Uso: alerta.sh abrir|cerrar carga|web|atraso [archivo-con-el-error]
# Un solo aviso por problema: mientras siga abierto no se repite.
set -euo pipefail
ACCION=$1; TIPO=$2; DETALLE=${3:-}
WEB="https://poncoy.github.io/radar-combustible-peru"
ETIQUETA="alerta-$TIPO"

ultima() {  # hora de la última actualización que muestra la web
  curl -fsS -m 30 "$WEB/data/precios.json" | python3 -c '
import json,sys,datetime
f=datetime.datetime.fromisoformat(json.load(sys.stdin)["meta"]["ultima_corrida"])
print(f.strftime("%d/%m %H:%M"))' 2>/dev/null || echo "hora desconocida"
}

if [ "$ACCION" = "cerrar" ]; then
  for N in $(gh issue list --label "$ETIQUETA" --state open --json number --jq '.[].number'); do
    gh issue close "$N" --comment "✅ Resuelto. La web muestra datos del $(ultima) (hora de Lima)."
  done
  exit 0
fi

case "$TIPO" in
  carga)
    if [ -f "$DETALLE" ] && grep -q "osinergmin" "$DETALLE" && grep -qE "ConnectionError|Timeout" "$DETALLE"; then
      TITULO="🔴 RADAR · NO SE PUDO LLEGAR A OSINERGMIN (desde GitHub)"
      PASO="GitHub no pudo conectarse a Osinergmin."
    else
      TITULO="🔴 RADAR · FALLÓ LA CARGA DE DATOS (desde GitHub)"
      PASO="La carga empezó pero terminó con error. No es un problema conocido de conexión."
    fi
    PLAN="Tu laptop cargará los precios si está prendida."
    TU="Nada. Si en 2 horas sigue igual, prende la laptop." ;;
  web)
    TITULO="🟠 RADAR · FALLÓ LA PUBLICACIÓN DE LA WEB (GitHub)"
    PASO="Los datos pueden estar cargados, pero GitHub no pudo publicar la web."
    PLAN="La siguiente carga volverá a intentar publicar."
    TU="Nada. Si llega un aviso de precios desactualizados, abre el registro." ;;
  atraso)
    TITULO="🟡 RADAR · PRECIOS DESACTUALIZADOS (más de 3 horas)"
    PASO="Ni GitHub ni tu laptop han actualizado la web en más de 3 horas."
    PLAN="Falló o tu laptop está apagada o dormida."
    TU="Prende la laptop y espera al minuto 25. Si sigue igual, revisa automatizacion/registro.log." ;;
  *) echo "tipo desconocido: $TIPO"; exit 2 ;;
esac

CUERPO=$(printf '**Qué pasó:** %s\n\n**Cuándo:** %s (hora de Lima)\n\n**Te afecta:** la web muestra datos del %s\n\n**Plan B:** %s\n\n**Tú haces:** %s\n\n[Ver el detalle técnico](%s)\n' \
  "$PASO" "$(TZ=America/Lima date '+%d/%m %H:%M')" "$(ultima)" "$PLAN" "$TU" "${LOG:-$WEB}")

if [ "${ALERTA_PRUEBA:-}" = "1" ]; then printf 'ASUNTO: %s\n\n%s\n' "$TITULO" "$CUERPO"; exit 0; fi

gh label create "$ETIQUETA" --color B60205 2>/dev/null || true
ABIERTO=$(gh issue list --label "$ETIQUETA" --state open --json number --jq '.[0].number')
[ -n "$ABIERTO" ] || gh issue create --title "$TITULO" --label "$ETIQUETA" --body "$CUERPO"
