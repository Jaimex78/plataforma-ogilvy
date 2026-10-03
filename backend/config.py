"""Rutas y ajustes. Todo cuelga de DATA_DIR para poder moverlo a un servidor sin tocar código."""
import os
import secrets
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
DATA = Path(os.environ.get("TARJETA_DATA") or os.environ.get("PUNTOS_DATA") or RAIZ / "data")
UPLOADS = DATA / "uploads"
EXPORTS = DATA / "exports"
BIBLIOTECA = DATA / "biblioteca"
LOGS = DATA / "logs"
DB_PATH = DATA / "tarjeta.sqlite"
FRONTEND = RAIZ / "frontend"
CONFIG = RAIZ / "config"

PUERTO = int(os.environ.get("TARJETA_PUERTO") or os.environ.get("PUNTOS_PUERTO") or "8770")
SESION_HORAS = 8
INTENTOS_MAX = 5
BLOQUEO_MIN = 5
CLAVE_MIN = 10
# En servidor (HTTPS) debe ir en 1: la cookie solo viaja cifrada.
COOKIE_SEGURA = (os.environ.get("TARJETA_HTTPS") or os.environ.get("PUNTOS_HTTPS") or "0") == "1"

for d in (DATA, UPLOADS, EXPORTS, LOGS, BIBLIOTECA):
    d.mkdir(parents=True, exist_ok=True)
# La base se llamaba puntos.sqlite antes de que la plataforma pasara a Tarjeta Cencosud.
if (DATA / "puntos.sqlite").exists() and not DB_PATH.exists():
    (DATA / "puntos.sqlite").rename(DB_PATH)


def clave_secreta() -> str:
    """Clave de firma de sesiones. Variable de entorno, o archivo local creado en el primer arranque."""
    env = os.environ.get("TARJETA_SECRET") or os.environ.get("PUNTOS_SECRET")
    if env:
        return env
    f = DATA / ".secret"
    if not f.exists():
        f.write_text(secrets.token_urlsafe(48))
        f.chmod(0o600)
    return f.read_text().strip()
