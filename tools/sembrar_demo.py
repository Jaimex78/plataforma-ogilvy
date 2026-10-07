"""Crea una instancia de demostración: usuarios de cada rol, la biblioteca con las matrices del caso 01 y
una generación de Jumbo ya cruzada (con umbral alto para que haya dinámicas por verificar).
Uso: .venv/bin/python tools/sembrar_demo.py /ruta/a/carpeta-demo
Deja las credenciales de demo en <carpeta>/DEMO-CREDENCIALES.txt."""
import os
import secrets
import sys
import time
from pathlib import Path

destino = Path(sys.argv[1]).resolve()
destino.mkdir(parents=True, exist_ok=True)
os.environ["TARJETA_DATA"] = str(destino)
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from fastapi.testclient import TestClient  # noqa: E402
from backend.main import app  # noqa: E402

CASO = Path(__file__).resolve().parent.parent / "samples" / "caso-01-octavilla-18-20-sept"
H = {"X-PP": "1"}
clave = lambda: "Demo" + secrets.token_urlsafe(8) + "9a"  # noqa: E731
cl = {"admin": clave(), "ana": clave(), "carla": clave()}


def entrar(c, u, temporal, definitiva):
    c.headers.pop("Authorization", None)
    r = c.post("/api/login", json={"usuario": u, "clave": temporal}, headers=H)
    assert r.status_code == 200
    c.headers["Authorization"] = "Bearer " + r.json()["token"]   # el login ahora devuelve un token (Bearer)
    assert c.post("/api/cambiar-clave", json={"actual": temporal, "nueva": definitiva}, headers=H).status_code == 200


with TestClient(app) as c:
    tmp = next(l.split(":", 1)[1].strip() for l in (destino / "ADMIN-INICIAL.txt").read_text().splitlines() if l.startswith("Contraseña"))
    entrar(c, "admin", tmp, cl["admin"])
    (destino / "ADMIN-INICIAL.txt").unlink()
    c.put("/api/configuracion", json={"umbral_seguro": 0.93}, headers=H)  # solo para la demo: fuerza dudas
    for u, rol in (("ana", "tarjeta"), ("carla", "catalogos")):
        c.post("/api/usuarios", json={"usuario": u, "nombre": u.capitalize() + " (demo)", "rol": rol, "clave": "Temporal-2026a"}, headers=H)
    entrar(c, "carla", "Temporal-2026a", cl["carla"])
    for ch in ("jumbo", "metro"):
        m = next((CASO / "matrices").glob(f"{ch.capitalize()}*.xlsx"))
        r = c.post("/api/biblioteca", files={"archivo": (m.name, m.read_bytes())},
                   data={"cadena": ch, "mes": "9", "anio": "2026", "aprobada": "1"}, headers=H)
        c.put(f"/api/biblioteca/{r.json()['id']}", json={"nombre": "Octavilla 18 al 20 de septiembre", "mes": 9, "anio": 2026}, headers=H)
    entrar(c, "ana", "Temporal-2026a", cl["ana"])
    tid = c.post("/api/trabajos", json={"cadena": "jumbo"}, headers=H).json()["id"]
    caps = sorted((CASO / "capturas").glob("jumbo-*.png"))
    c.post(f"/api/trabajos/{tid}/capturas", files=[("archivos", (p.name, p.read_bytes(), "image/png")) for p in caps], headers=H)
    z = next((CASO / "pdf").glob("Jumbo*.zip"))
    c.post(f"/api/trabajos/{tid}/pdf", files=[("archivos", (z.name, z.read_bytes(), "application/zip"))], headers=H)
    c.put(f"/api/trabajos/{tid}/matriz", json={"matriz_id": 1}, headers=H)
    c.post(f"/api/trabajos/{tid}/generar", headers=H)
    while c.get(f"/api/trabajos/{tid}/estado").json()["estado"] not in ("revision", "error"):
        time.sleep(2)
    print("generación", tid, c.get(f"/api/trabajos/{tid}/estado").json())
    # una segunda generación vacía de Metro para ver el paso a paso
    c.post("/api/trabajos", json={"cadena": "metro"}, headers=H)
(destino / "DEMO-CREDENCIALES.txt").write_text("".join(f"{u}: {p}\n" for u, p in cl.items()))
(destino / "DEMO-CREDENCIALES.txt").chmod(0o600)
