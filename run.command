#!/bin/bash
# Plataforma Tarjeta Cencosud · doble clic para iniciar en local
cd "$(dirname "$0")"
if [ ! -d .venv ]; then
  echo "Creando entorno (solo la primera vez)…"
  python3 -m venv .venv
fi
source .venv/bin/activate
pip install -q -r requirements.txt
VIEJO=$(lsof -tiTCP:8770 -sTCP:LISTEN 2>/dev/null)
if [ -n "$VIEJO" ]; then echo "$VIEJO" | xargs kill 2>/dev/null; sleep 1; fi
echo ""
echo "  Ogilvy · Plataforma Tarjeta Cencosud"
echo "  Abriendo http://127.0.0.1:8770"
echo "  (deja esta ventana abierta mientras usas la plataforma)"
echo ""
(sleep 2; open "http://127.0.0.1:8770") &
python -m backend.main
