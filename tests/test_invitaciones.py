"""Usuarios nuevos y contraseñas olvidadas: la persona crea su propia contraseña con un enlace de un solo uso.
Y quién ve la configuración: solo la administración, en el menú, en la ruta y en la API."""
import os
import re
import tempfile
import time
from pathlib import Path

TMP = tempfile.mkdtemp()
os.environ["TARJETA_DATA"] = TMP

import pytest  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402
from backend.auth import seguridad as seg  # noqa: E402
from backend.db.conexion import db  # noqa: E402
from backend.main import app  # noqa: E402

H = {"X-PP": "1"}
CLAVE = "Ogilvy-Prueba-2026x"


@pytest.fixture(autouse=True)
def _sin_intentos_acumulados():
    """El límite por IP cuenta los fallos de todas las pruebas, que salen de la misma conexión: cada prueba parte de cero."""
    seg._intentos_ip.clear()
    yield
    seg._intentos_ip.clear()


def entrar(usuario, clave):
    c = TestClient(app)
    r = c.post("/api/login", json={"usuario": usuario, "clave": clave}, headers=H)
    assert r.status_code == 200, r.text
    c.headers["Authorization"] = "Bearer " + r.json()["token"]
    if r.json()["debe_cambiar"]:
        rc = c.post("/api/cambiar-clave", json={"actual": clave, "nueva": CLAVE}, headers=H)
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
    r = admin.post("/api/usuarios", json={"usuario": usuario, "nombre": usuario.title(), **kw}, headers=H)
    assert r.status_code == 200, r.text
    return r.json()


def ver(token):
    return TestClient(app).post("/api/invitacion/ver", json={"token": token}, headers=H)


def aceptar(token, clave):
    return TestClient(app).post("/api/invitacion/aceptar", json={"token": token, "clave": clave}, headers=H)


def test_crear_un_usuario_da_un_enlace_y_la_persona_crea_su_contrasena(admin):
    r = crear(admin, "ana", acceso={"jumbo": ["plan_medios"]})
    token = r["invitacion"]["token"]
    assert len(token) >= 40 and r["invitacion"]["vence_en"] > time.time() + 6 * 86400
    # el enlace es lo único que sirve: nadie puede entrar a una cuenta sin contraseña conocida
    for intento in ("", "ana", "Temporal-2026a", token):
        assert TestClient(app).post("/api/login", json={"usuario": "ana", "clave": intento}, headers=H).status_code == 401
    # en la lista de la administración queda como pendiente
    fila = next(u for u in admin.get("/api/usuarios").json() if u["usuario"] == "ana")
    assert fila["invitacion"]["vencida"] is False and fila["debe_cambiar"]
    # la pantalla del enlace dice a quién es, sin dar nada más
    v = ver(token)
    assert v.status_code == 200 and v.json() == {"usuario": "ana", "nombre": "Ana", "vence_en": r["invitacion"]["vence_en"], "clave_min": 10}
    # una contraseña floja se rechaza y NO gasta el enlace
    for floja in ("corta1A", "todominusculas123", "TODOMAYUSCULAS123", "SinNumerosAquiii"):
        assert aceptar(token, floja).status_code == 422
    assert ver(token).status_code == 200
    # la buena la deja adentro de una vez, ya sin pedir cambiar nada
    a = aceptar(token, "Mi-clave-nueva-2026")
    assert a.status_code == 200 and a.json()["usuario"] == "ana" and a.json()["debe_cambiar"] is False and a.json()["token"]
    c = TestClient(app)
    c.headers["Authorization"] = "Bearer " + a.json()["token"]
    assert c.get("/api/yo").json()["usuario"] == "ana" and c.get("/api/plan").status_code == 200
    # un solo uso
    assert ver(token).status_code == 410 and aceptar(token, "Otra-clave-2026x").status_code == 410
    assert TestClient(app).post("/api/login", json={"usuario": "ana", "clave": "Mi-clave-nueva-2026"}, headers=H).status_code == 200
    # ya no figura como pendiente
    assert next(u for u in admin.get("/api/usuarios").json() if u["usuario"] == "ana")["invitacion"] is None


def test_el_enlace_no_se_guarda_y_un_enlace_inventado_no_sirve(admin):
    token = crear(admin, "beto")["invitacion"]["token"]
    with db() as c:
        volcado = " ".join(str(tuple(r)) for t in ("invitacion", "usuario", "auditoria") for r in c.execute(f"SELECT * FROM {t}"))
    assert token not in volcado                                           # en la base solo queda su huella
    for malo in ("", "x" * 43, token[:-1] + ("A" if token[-1] != "A" else "B"), "../../etc/passwd"):
        r = ver(malo)
        assert r.status_code == 410 and "ya se usó o venció" in r.json()["detail"]


def test_vencida_o_desactivada_no_sirve(admin):
    r = crear(admin, "carla")
    token = r["invitacion"]["token"]
    with db() as c:
        c.execute("UPDATE invitacion SET vence_en=? WHERE usuario_id=?", (time.time() - 5, r["id"]))
    assert ver(token).status_code == 410 and aceptar(token, "Mi-clave-nueva-2026").status_code == 410
    assert next(u for u in admin.get("/api/usuarios").json() if u["usuario"] == "carla")["invitacion"]["vencida"] is True
    # la administración hace otro y ese sí sirve; el anterior queda invalidado
    nuevo = admin.post(f"/api/usuarios/{r['id']}/invitacion", headers=H).json()["invitacion"]["token"]
    assert ver(token).status_code == 410 and ver(nuevo).status_code == 200
    # si desactivan a la persona antes de que lo use, tampoco
    admin.post(f"/api/usuarios/{r['id']}/activo", json={"activo": False}, headers=H)
    assert ver(nuevo).status_code == 410
    assert admin.post(f"/api/usuarios/{r['id']}/invitacion", headers=H).status_code == 409
    admin.post(f"/api/usuarios/{r['id']}/activo", json={"activo": True}, headers=H)
    assert aceptar(admin.post(f"/api/usuarios/{r['id']}/invitacion", headers=H).json()["invitacion"]["token"], "Mi-clave-nueva-2026").status_code == 200


def test_restablecer_con_enlace_deja_sin_efecto_la_clave_de_antes(admin):
    r = crear(admin, "diana", clave="Temporal-2026a")                     # el camino de antes sigue existiendo
    assert "invitacion" not in r
    assert entrar("diana", "Temporal-2026a")
    assert TestClient(app).post("/api/login", json={"usuario": "diana", "clave": CLAVE}, headers=H).status_code == 200
    abierta = entrar("diana", CLAVE)                                          # una sesión que ya estaba abierta
    assert abierta.get("/api/yo").status_code == 200
    enlace = admin.post(f"/api/usuarios/{r['id']}/invitacion", headers=H).json()["invitacion"]["token"]
    assert abierta.get("/api/yo").status_code == 401                          # al hacer un enlace nuevo, esa sesión también deja de servir
    assert TestClient(app).post("/api/login", json={"usuario": "diana", "clave": CLAVE}, headers=H).status_code == 401
    assert aceptar(enlace, "Clave-despues-del-enlace-1").status_code == 200
    assert TestClient(app).post("/api/login", json={"usuario": "diana", "clave": "Clave-despues-del-enlace-1"}, headers=H).status_code == 200
    # la cuenta bloqueada por intentos se desbloquea al crear la contraseña nueva
    for _ in range(5):
        TestClient(app).post("/api/login", json={"usuario": "diana", "clave": "mala"}, headers=H)
    assert TestClient(app).post("/api/login", json={"usuario": "diana", "clave": "Clave-despues-del-enlace-1"}, headers=H).status_code == 429
    enlace = admin.post(f"/api/usuarios/{r['id']}/invitacion", headers=H).json()["invitacion"]["token"]
    assert aceptar(enlace, "Clave-despues-del-enlace-2").status_code == 200


def test_solo_la_administracion_crea_enlaces(admin):
    persona = entrar("ana", "Mi-clave-nueva-2026")
    assert persona.post("/api/usuarios", json={"usuario": "zeta", "nombre": "Zeta"}, headers=H).status_code == 403
    uid = next(u["id"] for u in admin.get("/api/usuarios").json() if u["usuario"] == "beto")
    assert persona.post(f"/api/usuarios/{uid}/invitacion", headers=H).status_code == 403
    assert admin.post(f"/api/usuarios/{uid}/invitacion").status_code == 403           # sin la cabecera anti-CSRF
    assert TestClient(app).post("/api/invitacion/ver", json={"token": "x"}).status_code == 403
    # los enlaces anotan en Actividad quién los creó y quién los usó
    acciones = {f["accion"] for f in admin.get("/api/auditoria").json()}
    assert {"crear_usuario", "invitacion_creada", "invitacion_aceptada"} <= acciones


def test_eliminar_a_la_persona_borra_sus_enlaces(admin):
    r = crear(admin, "elena")
    admin.delete(f"/api/usuarios/{r['id']}", headers=H)
    assert ver(r["invitacion"]["token"]).status_code == 410
    with db() as c:
        assert c.execute("SELECT COUNT(*) FROM invitacion WHERE usuario_id=?", (r["id"],)).fetchone()[0] == 0


def test_frenar_a_quien_prueba_enlaces(admin):
    seg._intentos_ip.clear()
    cli = TestClient(app)
    cod = [cli.post("/api/invitacion/ver", json={"token": f"inventado-{i}"}, headers={**H, "CF-Connecting-IP": "203.0.113.9"}).status_code for i in range(25)]
    assert cod[0] == 410 and 429 in cod
    seg._intentos_ip.clear()


# ----------------------------------------------------------------------------- la configuración es solo de administración
RUTAS_ADMIN = [("get", "/api/configuracion"), ("get", "/api/sistema"), ("get", "/api/respaldos"), ("get", "/api/ia"), ("get", "/api/plan-backup"),
               ("get", "/api/usuarios"), ("get", "/api/clientes"), ("get", "/api/modulos"), ("get", "/api/solicitudes"), ("get", "/api/auditoria")]


def test_quien_no_administra_no_ve_ninguna_configuracion(admin):
    crear(admin, "fabio", clave="Temporal-2026a", acceso={"tarjeta": ["generar", "biblioteca", "reportes", "historial"], "jumbo": ["plan_medios"]})
    p = entrar("fabio", "Temporal-2026a")
    yo = p.get("/api/yo").json()
    assert yo["admin"] is False
    for metodo, ruta in RUTAS_ADMIN:
        assert getattr(p, metodo)(ruta).status_code == 403, ruta
    for ruta, cuerpo in (("/api/configuracion", {"sesion_horas": 1}), ("/api/ia", {"clave": "x" * 30}), ("/api/plan-backup", {"dias": 5}), ("/api/clientes", {})):
        assert p.put(ruta, json=cuerpo, headers=H).status_code in (403, 405, 422) and p.put(ruta, json=cuerpo, headers=H).status_code != 200, ruta
    assert p.post("/api/respaldos", headers=H).status_code == 403
    assert p.post("/api/configuracion/purgar", headers=H).status_code == 403
    # y la pantalla no ofrece ningún acceso a la configuración: ni menú ni ruta
    js = (Path(__file__).resolve().parent.parent / "frontend" / "assets" / "js" / "app.js").read_text(encoding="utf-8")
    assert "if (yo.admin && CLIENTES_CON_AJUSTES.includes(cli.slug))" in js                      # «Configuración» de Jumbo y de Tarjeta, solo admin
    for ruta in ("#/usuarios", "#/clientes", "#/actividad", "#/configuracion"):
        assert re.search(re.escape(f"startsWith('{ruta}')") + r"\) \{ if \(!yo\.admin\) return go\('#/'\)", js), ruta
    assert "if (!yo.admin || !cl || !CLIENTES_CON_AJUSTES.includes(cl.slug)) return go('#/')" in js   # también por la dirección directa
