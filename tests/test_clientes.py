"""Clientes, módulos y accesos: lo que cada persona ve y puede hacer. No usa datos del cliente."""
import io
import os
import tempfile
import time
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
    assert slugs == ["tarjeta", "jumbo", "metro", "puntos", "easy"]
    assert [m["id"] for m in yo["clientes"][4]["modulos"]] == ["cuadro_easy", "mailing_easy"]   # Easy: cuadro de materiales y mailings (sin plan de medios)
    assert [m["id"] for m in yo["clientes"][1]["modulos"]] == ["plan_medios", "cuadro_jumbo"]   # Jumbo: sus dinámicas y el cuadro de materiales (en proceso)
    assert [m["id"] for m in yo["clientes"][2]["modulos"]] == ["plan_medios", "plantillas"]   # Metro llegó después, con el mismo módulo y sus plantillas de Excel
    assert [m["id"] for m in yo["clientes"][3]["modulos"]] == ["cuadro_materiales"]   # Puntos: su cuadro de materiales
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
    # pedir un módulo que el cliente no tiene se ignora; un cliente en proceso no da acceso a nadie que no administre
    luz = crear(admin, "luz", rol="usuario", acceso={"jumbo": ["generar", "tableros"]})
    assert luz.get("/api/yo").json()["clientes"] == []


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
    r = admin.post("/api/clientes", json={"nombre": "Metro Cencosud", "primario": "#FFD100", "secundario": "#E30613", "modulos": ["reportes", "historial"]}, headers=H)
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
    admin.put(f"/api/clientes/{cid}", json={"nombre": "Metro Cencosud", "primario": "red; background:url(x)", "secundario": "#000000", "modulos": ["reportes"]}, headers=H)
    c = next(k for k in admin.get("/api/clientes").json() if k["id"] == cid)
    assert c["primario"] == "#007AFF" and c["modulos"] == ["reportes"]
    # una persona con acceso lo ve con su tema; un cliente inactivo desaparece
    pe = crear(admin, "pedro", rol="usuario", acceso={"metro-cencosud": ["reportes"]})
    assert [k["slug"] for k in pe.get("/api/yo").json()["clientes"]] == ["metro-cencosud"]
    admin.put(f"/api/clientes/{cid}", json={"nombre": "Metro Cencosud", "primario": "#FFD100", "secundario": "#E30613", "modulos": ["reportes"], "activo": False}, headers=H)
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


def test_editar_y_eliminar_personas(admin):
    r = admin.post("/api/usuarios", json={"usuario": "marta", "nombre": "Marta Gil", "cargo": "Analista", "correo": "marta@ejemplo.co", "clave": "Temporal-2026a", "rol": "usuario", "acceso": {"tarjeta": ["reportes"]}}, headers=H)
    assert r.status_code == 200
    m = next(u for u in admin.get("/api/usuarios").json() if u["usuario"] == "marta")
    assert m["cargo"] == "Analista" and m["correo"] == "marta@ejemplo.co"
    assert admin.put(f"/api/usuarios/{m['id']}", json={"nombre": "Marta Gil Ruiz", "cargo": "Líder", "correo": "malo", "rol": "usuario", "acceso": {}}, headers=H).status_code == 422
    ok = admin.put(f"/api/usuarios/{m['id']}", json={"nombre": "Marta Gil Ruiz", "cargo": "Líder de datos", "correo": "m.gil@ejemplo.co", "rol": "usuario", "acceso": {"tarjeta": ["historial"]}}, headers=H)
    assert ok.status_code == 200
    m = next(u for u in admin.get("/api/usuarios").json() if u["usuario"] == "marta")
    assert (m["nombre"], m["cargo"], m["acceso"]) == ("Marta Gil Ruiz", "Líder de datos", {"tarjeta": ["historial"]})
    # solo administración edita y elimina
    marta = entrar("marta", "Temporal-2026a")
    assert marta.put(f"/api/usuarios/{m['id']}", json={"nombre": "x", "rol": "admin", "acceso": {}}, headers=H).status_code == 403
    assert marta.delete(f"/api/usuarios/{m['id']}", headers=H).status_code == 403
    assert admin.delete(f"/api/usuarios/{m['id']}", headers=H).status_code == 200
    assert all(u["usuario"] != "marta" for u in admin.get("/api/usuarios").json())
    yo_id = next(u["id"] for u in admin.get("/api/usuarios").json() if u["usuario"] == "admin")
    assert admin.delete(f"/api/usuarios/{yo_id}", headers=H).status_code == 422


def test_respaldos_de_la_base(admin):
    antes = [x["nombre"] for x in admin.get("/api/respaldos").json()["items"]]   # al arrancar ya se hizo el respaldo automático
    assert len(antes) <= 1
    time.sleep(1.1)
    r = admin.post("/api/respaldos", headers=H)
    assert r.status_code == 200 and r.json()["nombre"].startswith("tarjeta-") and r.json()["nombre"].endswith(".sqlite")
    nombre = r.json()["nombre"]
    assert nombre in [x["nombre"] for x in admin.get("/api/respaldos").json()["items"]]
    d = admin.get(f"/api/respaldos/{nombre}")
    assert d.status_code == 200 and d.content[:15] == b"SQLite format 3"        # es una base real y legible
    assert admin.get("/api/respaldos/..%2Ftarjeta.sqlite").status_code == 404   # no sale de su carpeta
    assert admin.get("/api/respaldos/otro.sqlite").status_code == 404
    # se conservan solo los últimos N
    admin.put("/api/configuracion", json={"respaldos_max": 2}, headers=H)
    for _ in range(3):
        time.sleep(1.1)
        admin.post("/api/respaldos", headers=H)
    assert len(admin.get("/api/respaldos").json()["items"]) == 2
    # solo administración
    pe = crear(admin, "rita", rol="usuario", acceso={"tarjeta": ["reportes"]})
    assert pe.get("/api/respaldos").status_code == 403 and pe.post("/api/respaldos", headers=H).status_code == 403


def test_jumbo_llama_dinamicas_fds_a_su_plan_y_tiene_el_cuadro_de_materiales(admin):
    por_slug = {c["slug"]: c for c in admin.get("/api/yo").json()["clientes"]}
    jumbo = {m["id"]: m for m in por_slug["jumbo"]["modulos"]}
    assert jumbo["plan_medios"]["nombre"] == "Dinámicas FDS" and jumbo["plan_medios"]["listo"] is True
    assert jumbo["cuadro_jumbo"]["nombre"] == "Cuadro de materiales" and jumbo["cuadro_jumbo"]["listo"] is True
    assert jumbo["cuadro_jumbo"]["vista"] == "#/cm"
    # el mismo módulo en Metro conserva su nombre, y Puntos tiene su propio cuadro de materiales
    assert {m["id"]: m["nombre"] for m in por_slug["metro"]["modulos"]} == {"plan_medios": "Plan de medios", "plantillas": "Plantillas"}
    assert {m["id"]: m["nombre"] for m in por_slug["puntos"]["modulos"]} == {"cuadro_materiales": "Cuadro de materiales"}
    # administración recibe el nombre propio para mostrarlo en Usuarios y Clientes
    lista = {c["slug"]: c for c in admin.get("/api/clientes").json()}
    assert lista["jumbo"]["nombres_modulos"] == {"plan_medios": "Dinámicas FDS"} and lista["metro"]["nombres_modulos"] == {}


def test_el_equipo_de_jumbo_ve_dinamicas_fds_y_el_cuadro_solo_si_se_le_da(admin):
    ana = crear(admin, "ana.jumbo", rol="usuario", acceso={"jumbo": ["plan_medios"]})
    mods = [(m["id"], m["nombre"]) for m in ana.get("/api/yo").json()["clientes"][0]["modulos"]]
    assert mods == [("plan_medios", "Dinámicas FDS")]
    luis = crear(admin, "luis.jumbo", rol="usuario", acceso={"jumbo": ["plan_medios", "cuadro_jumbo"]})
    assert [m["id"] for m in luis.get("/api/yo").json()["clientes"][0]["modulos"]] == ["plan_medios", "cuadro_jumbo"]
    # el plan sigue funcionando con el módulo de siempre
    assert ana.get("/api/plan?cliente=jumbo").status_code == 200


def test_el_cuadro_de_jumbo_se_agrega_una_sola_vez_a_una_base_que_ya_existia(admin):
    from backend.clientes import sembrar
    from backend.db.conexion import db
    with db() as c:
        c.execute("DELETE FROM ajuste WHERE clave='jumbo_cuadro_sembrado'")
        c.execute("UPDATE cliente SET modulos='[\"plan_medios\"]' WHERE slug='jumbo'")
        sembrar(c)
        assert c.execute("SELECT modulos FROM cliente WHERE slug='jumbo'").fetchone()["modulos"] == '["plan_medios", "cuadro_jumbo"]'
        # si administración lo quita después, un reinicio no lo vuelve a poner
        c.execute("UPDATE cliente SET modulos='[\"plan_medios\"]' WHERE slug='jumbo'")
        sembrar(c)
        assert c.execute("SELECT modulos FROM cliente WHERE slug='jumbo'").fetchone()["modulos"] == '["plan_medios"]'
        c.execute("UPDATE cliente SET modulos='[\"plan_medios\", \"cuadro_jumbo\"]' WHERE slug='jumbo'")

