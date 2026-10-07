"""Clientes, módulos y accesos: lo que cada persona ve y puede hacer. No usa datos del cliente."""
import io
import os
import tempfile
from pathlib import Path

TMP = tempfile.mkdtemp()
os.environ["TARJETA_DATA"] = TMP

import pytest  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402
from backend.main import app  # noqa: E402

H = {"X-PP": "1"}
CLAVE = "Ogilvy-Prueba-2026x"


def entrar(usuario, clave, nueva=None):
    c = TestClient(app)
    r = c.post("/api/login", json={"usuario": usuario, "clave": clave}, headers=H)
    assert r.status_code == 200, r.text
    c.headers["Authorization"] = "Bearer " + r.json()["token"]
    if r.json()["debe_cambiar"]:
        rc = c.post("/api/cambiar-clave", json={"actual": clave, "nueva": nueva or CLAVE}, headers=H)
        assert rc.status_code == 200
        c.headers["Authorization"] = "Bearer " + rc.json()["token"]
    return c


@pytest.fixture(scope="module")
def admin():
    with TestClient(app):
        pass
    tmp = next(l.split(":", 1)[1].strip() for l in (Path(TMP) / "ADMIN-INICIAL.txt").read_text().splitlines() if l.startswith("Contraseña"))
    return entrar("admin", tmp)


def crear(admin, usuario, **kw):
    r = admin.post("/api/usuarios", json={"usuario": usuario, "nombre": usuario.title(), "clave": "Temporal-2026a", **kw}, headers=H)
    assert r.status_code == 200, r.text
    return entrar(usuario, "Temporal-2026a")


def test_clientes_iniciales_y_vista_del_admin(admin):
    yo = admin.get("/api/yo").json()
    slugs = [c["slug"] for c in yo["clientes"]]
    assert slugs == ["tarjeta", "jumbo"]
    t = yo["clientes"][0]
    assert t["primario"] == "#EF7D00" and t["logo"] and {m["id"] for m in t["modulos"]} >= {"generar", "reportes", "historial", "biblioteca"}


def test_acceso_por_modulo(admin):
    # solo reportes de Tarjeta: ve ese módulo y nada más
    ana = crear(admin, "ana", rol="usuario", acceso={"tarjeta": ["reportes"]})
    cl = ana.get("/api/yo").json()["clientes"]
    assert [c["slug"] for c in cl] == ["tarjeta"] and [m["id"] for m in cl[0]["modulos"]] == ["reportes"]
    assert ana.get("/api/reportes?rango=mes").status_code == 200
    assert ana.get("/api/historial").status_code == 403
    assert ana.get("/api/trabajos").status_code == 403
    assert ana.post("/api/trabajos", json={"cadena": "jumbo"}, headers=H).status_code == 403
    assert ana.get("/api/usuarios").status_code == 403           # administración solo para administración
    # pedir un módulo que el cliente no tiene se ignora
    luz = crear(admin, "luz", rol="usuario", acceso={"jumbo": ["generar", "tableros"]})
    assert [m["id"] for m in luz.get("/api/yo").json()["clientes"][0]["modulos"]] == ["tableros"]


def test_roles_de_versiones_anteriores_siguen_igual(admin):
    t = crear(admin, "tomas", rol="tarjeta")
    assert t.post("/api/trabajos", json={"cadena": "jumbo"}, headers=H).status_code == 200
    assert t.get("/api/biblioteca").status_code == 200
    k = crear(admin, "karen", rol="catalogos")
    assert k.post("/api/trabajos", json={"cadena": "jumbo"}, headers=H).status_code == 403
    png = b"\x89PNG\r\n\x1a\n" + b"0" * 10
    assert [m["id"] for m in k.get("/api/yo").json()["clientes"][0]["modulos"]] == ["biblioteca"]


def test_cambiar_acceso_y_no_quitarse_la_administracion(admin):
    ana_id = next(u["id"] for u in admin.get("/api/usuarios").json() if u["usuario"] == "ana")
    r = admin.put(f"/api/usuarios/{ana_id}/acceso", json={"rol": "usuario", "acceso": {"tarjeta": ["historial", "reportes"]}}, headers=H)
    assert r.status_code == 200
    ana = TestClient(app)
    tk = ana.post("/api/login", json={"usuario": "ana", "clave": CLAVE}, headers=H).json()["token"]
    ana.headers["Authorization"] = "Bearer " + tk
    assert ana.get("/api/historial").status_code == 200
    yo_id = next(u["id"] for u in admin.get("/api/usuarios").json() if u["usuario"] == "admin")
    assert admin.put(f"/api/usuarios/{yo_id}/acceso", json={"rol": "usuario", "acceso": {}}, headers=H).status_code == 422


def test_crear_cliente_con_logo_y_colores(admin):
    r = admin.post("/api/clientes", json={"nombre": "Metro Cencosud", "primario": "#FFD100", "secundario": "#E30613", "modulos": ["catalogos", "tableros"]}, headers=H)
    assert r.status_code == 200 and r.json()["slug"] == "metro-cencosud"
    cid = r.json()["id"]
    assert admin.post("/api/clientes", json={"nombre": "Metro Cencosud"}, headers=H).status_code == 409
    # logo: solo imágenes y livianas
    from PIL import Image
    b = io.BytesIO(); Image.new("RGB", (40, 20), (200, 10, 10)).save(b, "PNG")
    ok = admin.post(f"/api/clientes/{cid}/logo", files={"archivo": ("l.png", b.getvalue(), "image/png")}, headers=H)
    assert ok.status_code == 200 and ok.json()["logo"].startswith("data:image/png;base64,")
    assert admin.post(f"/api/clientes/{cid}/logo", files={"archivo": ("x.svg", b"<svg onload=alert(1)>", "image/svg+xml")}, headers=H).status_code == 422
    assert admin.post(f"/api/clientes/{cid}/logo", files={"archivo": ("g.png", b"\x89PNG\r\n\x1a\n" + b"0" * 500_000, "image/png")}, headers=H).status_code == 422
    # color inválido cae al valor por defecto, no rompe el tema
    admin.put(f"/api/clientes/{cid}", json={"nombre": "Metro Cencosud", "primario": "red; background:url(x)", "secundario": "#000000", "modulos": ["catalogos"]}, headers=H)
    c = next(k for k in admin.get("/api/clientes").json() if k["id"] == cid)
    assert c["primario"] == "#007AFF" and c["modulos"] == ["catalogos"]
    # una persona con acceso lo ve con su tema; un cliente inactivo desaparece
    pe = crear(admin, "pedro", rol="usuario", acceso={"metro-cencosud": ["catalogos"]})
    assert [k["slug"] for k in pe.get("/api/yo").json()["clientes"]] == ["metro-cencosud"]
    admin.put(f"/api/clientes/{cid}", json={"nombre": "Metro Cencosud", "primario": "#FFD100", "secundario": "#E30613", "modulos": ["catalogos"], "activo": False}, headers=H)
    assert pe.get("/api/yo").json()["clientes"] == []


def test_solicitud_de_acceso_publica_con_limite(admin):
    pub = TestClient(app)
    assert pub.post("/api/solicitud", json={"nombre": "A", "correo": "mal"}, headers=H).status_code == 422
    for i in range(5):
        assert pub.post("/api/solicitud", json={"nombre": "Lucía Peña", "correo": f"lucia{i}@ejemplo.co", "cliente": "Jumbo"}, headers=H).status_code == 200
    assert pub.post("/api/solicitud", json={"nombre": "Lucía Peña", "correo": "otra@ejemplo.co"}, headers=H).status_code == 429
    s = admin.get("/api/solicitudes").json()
    assert len(s) == 5 and s[0]["estado"] == "nueva"
    assert admin.post(f"/api/solicitudes/{s[0]['id']}/atendida", headers=H).status_code == 200
    assert pub.get("/api/solicitudes").status_code == 401        # solo administración las ve
