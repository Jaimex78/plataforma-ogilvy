#!/bin/bash
# Despliegue automático de Plataforma Ogilvy (plataformas.colombiaogilvy.com).
#
# Lo llama GitHub Actions (.github/workflows/desplegar.yml) por SSH con una llave que en authorized_keys
# está restringida a este script:
#   restrict,command="/home/tarjetas_user/tarjetas-cencosud/desplegar.sh" ssh-ed25519 AAAA… github-actions-plataforma-ogilvy
# El código llega por la entrada estándar como tar de `git archive`; el comando pedido es
#   desplegar <commit de 40 caracteres> <usuario de GitHub>
#
# Pasos: espera si hay trabajo en curso · respalda la base · arma app-nueva desde el paquete · la prueba en
# el puerto 8798 con una copia de la base · cambia app por app-nueva y reinicia · si no responde, vuelve a
# la anterior. Cada intento queda en respaldos/despliegues.log.
#
# La copia que corre está en el servidor (~/tarjetas-cencosud/desplegar.sh). Si cambias este archivo,
# cópialo allá a mano: el despliegue no se reemplaza a sí mismo.

set -euo pipefail
BASE="$HOME/tarjetas-cencosud"
PY="$BASE/.venv/bin/python"
REG="$BASE/respaldos/despliegues.log"
PUBLICO="https://plataformas.colombiaogilvy.com/"

read -r -a ARGS <<< "${SSH_ORIGINAL_COMMAND:-}"
[ "${ARGS[0]:-}" = "desplegar" ] || { echo "Uso: desplegar <commit> <autor>"; exit 2; }
SHA="${ARGS[1]:-}"
AUTOR="${ARGS[2]:-desconocido}"
[[ "$SHA" =~ ^[0-9a-f]{40}$ ]] || { echo "Commit no válido."; exit 2; }
[[ "$AUTOR" =~ ^[A-Za-z0-9_.-]{1,40}$ ]] || AUTOR=desconocido
CORTO=${SHA:0:7}

# Commits que no se deben publicar (p. ej. una corrida vieja que se quedó en cola y saldría encima de algo más nuevo).
if [ -f "$BASE/no-desplegar.txt" ] && grep -qx "$SHA" "$BASE/no-desplegar.txt"; then
  echo "El commit $CORTO está en no-desplegar.txt: no se publica."
  echo "$(date -u +%FT%TZ) $CORTO $AUTOR omitido:no-desplegar" >> "$REG"
  exit 0
fi

exec 9>"$BASE/.despliegue.lock"
flock -n 9 || { echo "Ya hay un despliegue en curso. Vuelve a lanzarlo cuando termine."; exit 3; }

log() { echo "[$(date -u +%H:%M:%S)] $*"; }
anotar() { mkdir -p "$(dirname "$REG")"; echo "$(date -u +%FT%TZ) $CORTO $AUTOR $1" >> "$REG"; }

TMP=$(mktemp -d "$BASE/.despliegue-XXXXXX")
trap 'rm -rf "$TMP"' EXIT

log "Recibiendo el commit $CORTO de $AUTOR…"
head -c 300000000 > "$TMP/paquete.tar"
tar -tf "$TMP/paquete.tar" > /dev/null 2>&1 || { log "El paquete llegó dañado."; anotar "fallo:paquete"; exit 4; }

# 1. No cortar a nadie: un reinicio mata los cruces, las redacciones del plan y los cuadros en curso.
#    Una tarea que no avanza en 2 minutos se da por colgada (quedó de un reinicio anterior): esa no frena.
ocupado() {
  "$PY" - "$BASE/data/tarjeta.sqlite" <<'PYEOF'
import sqlite3, sys
c = sqlite3.connect(f"file:{sys.argv[1]}?mode=ro", uri=True)
filas = []
for tabla, estado in (("campana", "cruzando"), ("plan", "generando"), ("cuadro", "procesando")):
    try:
        filas += [f"{tabla}:{r[0]}:{r[1]}:{r[2]}" for r in c.execute(f"SELECT id, progreso, mensaje FROM {tabla} WHERE estado = ? ORDER BY id", (estado,))]
    except sqlite3.OperationalError:
        pass
print(f"{len(filas)}|{'/'.join(filas)}")
PYEOF
}
anterior=""; quietas=0; libre=0
for _ in $(seq 1 30); do
  r=$(ocupado); n=${r%%|*}; huella=${r#*|}
  if [ "$n" = 0 ]; then libre=1; break; fi
  if [ "$huella" = "$anterior" ]; then quietas=$((quietas + 1)); else quietas=0; anterior="$huella"; fi
  if [ "$quietas" -ge 6 ]; then
    log "Hay $n tarea(s) marcadas en curso que no avanzan desde hace 2 minutos: quedaron colgadas de un reinicio anterior. Sigo."
    libre=1; break
  fi
  log "Hay $n tarea(s) en curso (cruce, redacción o cuadro). Espero 20 s…"
  sleep 20
done
if [ "$libre" != 1 ]; then
  log "La plataforma sigue ocupada después de 10 minutos. No despliego para no cortar a nadie: relanza el despliegue más tarde."
  anotar "aplazado:ocupada"
  exit 5
fi

# 2. Respaldo de la base (se guardan los últimos 20).
mkdir -p "$BASE/respaldos/auto"
RESPALDO="$BASE/respaldos/auto/antes-$CORTO-$(date -u +%Y%m%d-%H%M%S).sqlite"
"$PY" - "$BASE/data/tarjeta.sqlite" "$RESPALDO" <<'PYEOF'
import sqlite3, sys
s = sqlite3.connect(sys.argv[1]); d = sqlite3.connect(sys.argv[2])
s.backup(d); d.close(); s.close()
PYEOF
ls -1t "$BASE"/respaldos/auto/antes-*.sqlite 2>/dev/null | tail -n +21 | xargs -r rm -f
log "Base respaldada en respaldos/auto/$(basename "$RESPALDO")."

# 3. Código nuevo, armado desde cero: así lo que se borra en git también se borra aquí.
NUEVA="$BASE/app-nueva"
rm -rf "$NUEVA"; mkdir -p "$NUEVA"
tar -xf "$TMP/paquete.tar" -C "$NUEVA"
# Lo que no va en git a propósito (logos e ilustraciones de Ogilvy) se conserva del código en uso.
if [ -d "$BASE/app/frontend/assets/ogilvy" ]; then
  mkdir -p "$NUEVA/frontend/assets"
  cp -a "$BASE/app/frontend/assets/ogilvy" "$NUEVA/frontend/assets/"
fi
echo "$SHA" > "$NUEVA/VERSION"
if ! cmp -s "$NUEVA/requirements.txt" "$BASE/app/requirements.txt"; then
  log "Cambiaron las dependencias: instalando…"
  "$BASE/.venv/bin/pip" install -q -r "$NUEVA/requirements.txt"
fi

# 4. Prueba de la versión nueva en el puerto 8798, con una copia de la base (no toca los datos reales).
mkdir -p "$TMP/datos"
cp "$RESPALDO" "$TMP/datos/tarjeta.sqlite"
( cd "$NUEVA" && TARJETA_DATA="$TMP/datos" TARJETA_PUERTO=8798 TARJETA_HTTPS=0 exec "$PY" -m backend.main ) > "$TMP/prueba.log" 2>&1 &
PRUEBA=$!
ok=0
for _ in $(seq 1 45); do
  sleep 1
  if curl -fsS -o /dev/null http://127.0.0.1:8798/; then ok=1; break; fi
done
kill "$PRUEBA" 2>/dev/null || true
wait "$PRUEBA" 2>/dev/null || true
if [ "$ok" != 1 ]; then
  log "La versión nueva no arrancó en la prueba. Producción sigue igual. Últimas líneas:"
  tail -25 "$TMP/prueba.log" || true
  rm -rf "$NUEVA"
  anotar "fallo:prueba"
  exit 6
fi
log "La versión nueva arrancó bien en la prueba."

# 5. Cambio y reinicio. Si no responde en 45 s, vuelve sola a la versión anterior.
ANTES="$BASE/app-antes-auto-$CORTO"
rm -rf "$ANTES"
mv "$BASE/app" "$ANTES"
mv "$NUEVA" "$BASE/app"
pkill -u "$(id -un)" -f "[b]ackend.main" || true
sleep 1
"$BASE/vigilante.sh" 9>&-   # sin el candado: si no, producción lo hereda y bloquea el próximo despliegue
ok=0
for _ in $(seq 1 45); do
  sleep 1
  if curl -fsS -o /dev/null http://127.0.0.1:8770/; then ok=1; break; fi
done
if [ "$ok" != 1 ]; then
  log "La versión nueva no respondió en producción: vuelvo a la anterior."
  rm -rf "$BASE/app-fallida-$CORTO"
  mv "$BASE/app" "$BASE/app-fallida-$CORTO"
  mv "$ANTES" "$BASE/app"
  pkill -u "$(id -un)" -f "[b]ackend.main" || true
  sleep 1
  "$BASE/vigilante.sh" 9>&-   # sin el candado: si no, producción lo hereda y bloquea el próximo despliegue
  anotar "fallo:arranque-revertido"
  exit 7
fi

# Se guardan las 5 versiones anteriores más recientes de los despliegues automáticos.
ls -1dt "$BASE"/app-antes-auto-* 2>/dev/null | tail -n +6 | xargs -r rm -rf
anotar "ok"
log "Desplegado $CORTO. Versión anterior en $(basename "$ANTES")."
curl -fsS -o /dev/null -w "Sitio público: %{http_code}\n" "$PUBLICO" || log "Aviso: no pude comprobar el sitio público desde el servidor."
