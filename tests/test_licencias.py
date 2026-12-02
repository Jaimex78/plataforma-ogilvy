"""Licencias de plugins: la consulta pública que hace el plugin (sin sesión) y la administración (solo quien administra).
El contrato es el del sistema de licencias de TaskBoard: mismas rutas y mismos campos, para que los plugins no cambien."""
import os
import re
import tempfile
from datetime import datetime, timedelta, timezone
from pathlib import Path

TMP = tempfile.mkdtemp()
os.environ["TARJETA_DATA"] = TMP

import pytest  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402
from backend.api import licencias as api_lic  # noqa: E402
from backend.auth import seguridad as seg  # noqa: E402
from backend.core import licencias as lic  # noqa: E402
from backend.db.conexion import db  # noqa: E402
from backend.main import app  # noqa: E402

H = {"X-PP": "1"}
CLAVE = "Ogilvy-Prueba-2026x"
FORMATO = re.compile(r"^[A-Z0-9]{3,6}(-[A-Z0-9]{4}){4}$")


@pytest.fixture(autouse=True)
def _limites_en_cero():
    """Los límites por IP cuentan lo de todas las pruebas, que salen de la misma conexión: cada prueba parte de cero."""
    seg._intentos_ip.clear()
    api_lic._consultas.clear()
    yield
    seg._intentos_ip.clear()
    api_lic._consultas.clear()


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


def persona(admin, usuario, nombre=None):
    r = admin.post("/api/usuarios", json={"usuario": usuario, "nombre": nombre or usuario.title(), "clave": "Temporal-2026a"}, headers=H)
    assert r.status_code == 200, r.text
    return r.json()["id"]


def licencia(admin, uid, aplicacion="Illustrator", **kw):
    r = admin.post("/api/licenses", json={"userId": uid, "application": aplicacion, **kw}, headers=H)
    assert r.status_code == 200, r.text
    return r.json()


def verificar(**params):
    r = TestClient(app).get("/api/licenses/verify", params=params)
    assert r.status_code == 200, r.text
    return r.json()


def en_lista(admin, lid):
    return next(x for x in admin.get("/api/licenses").json()["licenses"] if x["id"] == lid)


def iso(dias):
    return (datetime.now(timezone.utc) + timedelta(days=dias)).isoformat()


# ---------------------------------------------------------------- la clave
def test_el_prefijo_sale_del_nombre_de_la_aplicacion():
    assert lic.prefijo("Illustrator") == "ILLUS" and lic.prefijo("InDesign") == "INDES"
    assert lic.prefijo("Premiere Pro") == "PREMI" and lic.prefijo("After Effects") == "AFTER"
    assert lic.prefijo("Diseño") == "DISEN"                    # sin acentos ni eñes
    assert lic.prefijo("C4") == "C4X" and lic.prefijo("¡!") == "LIC"      # siempre de 3 a 6 letras o dígitos


def test_la_clave_tiene_el_formato_y_no_se_repite():
    claves = {lic.generar_clave("Illustrator") for _ in range(200)}
    assert len(claves) == 200 and all(FORMATO.match(k) and k.startswith("ILLUS-") for k in claves)
    for nombre in ("C4", "Premiere Pro", "¡!", "Aplicación larguísima de prueba"):
        assert FORMATO.match(lic.generar_clave(nombre))


# ---------------------------------------------------------------- administración
def test_solo_la_administracion_entra(admin):
    uid = persona(admin, "lucia")
    assert TestClient(app).get("/api/licenses").status_code == 401
    assert TestClient(app).post("/api/licenses", json={"userId": uid, "application": "Illustrator"}, headers=H).status_code == 401
    normal = entrar("lucia", "Temporal-2026a")
    assert normal.get("/api/licenses").status_code == 403
    assert normal.post("/api/licenses", json={"userId": uid, "application": "Illustrator"}, headers=H).status_code == 403
    assert normal.patch("/api/licenses/x", json={"isActive": False}, headers=H).status_code == 403
    assert normal.post("/api/licenses/x/regenerate", headers=H).status_code == 403
    assert normal.delete("/api/licenses/x", headers=H).status_code == 403
    # y las escrituras piden el encabezado propio, como el resto de la plataforma
    assert admin.post("/api/licenses", json={"userId": uid, "application": "Illustrator"}).status_code == 403


def test_crear_una_licencia(admin):
    uid = persona(admin, "ana", "Ana Gómez")
    l = licencia(admin, uid, "Illustrator", notes="  Equipo de diseño  ")
    assert FORMATO.match(l["key"]) and l["key"].startswith("ILLUS-")
    assert l["application"] == "Illustrator" and l["userId"] == uid and l["isActive"] is True
    assert l["expiresAt"] is None and l["notes"] == "Equipo de diseño" and l["checks"] == 0 and l["lastCheckedAt"] is None
    assert l["expired"] is False and l["status"] == "active"
    assert l["user"] == {"id": uid, "name": "Ana Gómez", "username": "ana", "email": "", "isActive": True}
    assert l["createdBy"]["name"] == "Administrador" and l["createdAt"].endswith("Z") and l["updatedAt"].endswith("Z")
    d = admin.get("/api/licenses").json()
    assert any(x["id"] == l["id"] for x in d["licenses"])
    assert d["applications"][:5] == ["Illustrator", "InDesign", "Photoshop", "Premiere Pro", "After Effects"]


def test_una_sola_licencia_por_persona_y_aplicacion(admin):
    uid = persona(admin, "beto", "Beto Ruiz")
    licencia(admin, uid, "Diseñador Pro")
    for otra in ("Diseñador Pro", "diseñador pro", "DISENADOR  PRO", " Disenador Pro "):       # ni mayúsculas ni acentos ni espacios la hacen otra
        r = admin.post("/api/licenses", json={"userId": uid, "application": otra}, headers=H)
        assert r.status_code == 409 and "Beto Ruiz ya tiene una licencia de Diseñador Pro" in r.json()["detail"]
    licencia(admin, uid, "InDesign")                                        # otra aplicación sí
    licencia(admin, persona(admin, "caro"), "Diseñador Pro")                # y otra persona también
    assert "Diseñador Pro" in admin.get("/api/licenses").json()["applications"]      # las ya usadas se ofrecen después de las predefinidas


def test_el_nombre_de_la_aplicacion_queda_como_ya_existe(admin):
    uid = persona(admin, "dani")
    assert licencia(admin, uid, "photoshop")["application"] == "Photoshop"
    assert licencia(admin, uid, "  after   effects ")["application"] == "After Effects"


def test_lo_que_no_se_puede_crear(admin):
    uid = persona(admin, "elsa")
    crear = lambda **kw: admin.post("/api/licenses", json={"userId": uid, "application": "Illustrator", **kw}, headers=H)   # noqa: E731
    assert crear(application="A").status_code == 422 and crear(application="x" * 41).status_code == 422
    assert crear(notes="n" * 501).status_code == 422
    assert crear(expiresAt="mañana").status_code == 422
    assert crear(userId=999999).status_code == 404
    assert crear(notes="n" * 500, expiresAt="2099-01-31").status_code == 200


def test_editar_vencimiento_notas_y_estado(admin):
    l = licencia(admin, persona(admin, "fede"), "InDesign")
    r = admin.patch(f"/api/licenses/{l['id']}", json={"expiresAt": "2099-01-31", "notes": "Renovar en enero"}, headers=H).json()
    assert r["expiresAt"] == "2099-02-01T04:59:59.000Z" and r["notes"] == "Renovar en enero"       # hasta el final de ese día en Colombia
    assert r["isActive"] is True and r["key"] == l["key"]
    r = admin.patch(f"/api/licenses/{l['id']}", json={"isActive": False}, headers=H).json()
    assert r["isActive"] is False and r["status"] == "inactive" and r["expiresAt"] == "2099-02-01T04:59:59.000Z"   # lo que no se manda no cambia
    r = admin.patch(f"/api/licenses/{l['id']}", json={"expiresAt": None, "isActive": True, "notes": ""}, headers=H).json()
    assert r["expiresAt"] is None and r["notes"] == "" and r["status"] == "active"
    assert admin.patch(f"/api/licenses/{l['id']}", json={"notes": "n" * 501}, headers=H).status_code == 422
    assert admin.patch("/api/licenses/no-existe", json={"isActive": False}, headers=H).status_code == 404


def test_regenerar_cambia_la_clave_y_reinicia_las_consultas(admin):
    l = licencia(admin, persona(admin, "gabi"), "Photoshop")
    assert verificar(key=l["key"])["active"] and en_lista(admin, l["id"])["checks"] == 1
    r = admin.post(f"/api/licenses/{l['id']}/regenerate", headers=H).json()
    assert r["key"] != l["key"] and FORMATO.match(r["key"]) and r["key"].startswith("PHOTO-")
    assert r["checks"] == 0 and r["lastCheckedAt"] is None
    assert verificar(key=l["key"]) == {"exists": False, "active": False, "reason": "not_found"}     # la anterior deja de servir
    assert verificar(key=r["key"])["active"] is True
    assert admin.post("/api/licenses/no-existe/regenerate", headers=H).status_code == 404


def test_eliminar_una_licencia_y_eliminar_a_la_persona(admin):
    uid = persona(admin, "hugo")
    a, b = licencia(admin, uid, "Illustrator"), licencia(admin, uid, "InDesign")
    assert admin.delete(f"/api/licenses/{a['id']}", headers=H).json() == {"ok": True}
    assert verificar(key=a["key"])["reason"] == "not_found" and verificar(key=b["key"])["active"]
    assert admin.delete(f"/api/licenses/{a['id']}", headers=H).status_code == 404
    # si se elimina a la persona, se van sus licencias
    assert admin.delete(f"/api/usuarios/{uid}", headers=H).status_code == 200
    assert verificar(key=b["key"])["reason"] == "not_found"
    assert all(x["userId"] != uid for x in admin.get("/api/licenses").json()["licenses"])


def test_eliminar_a_quien_creo_la_licencia_no_la_tumba(admin):
    otra = persona(admin, "ines", "Inés Admin")
    with db() as c:
        c.execute("UPDATE usuario SET rol='admin' WHERE id=?", (otra,))
    creadora = entrar("ines", "Temporal-2026a")
    l = licencia(creadora, persona(admin, "juan"), "Illustrator")
    assert l["createdBy"]["name"] == "Inés Admin"
    assert admin.delete(f"/api/usuarios/{otra}", headers=H).status_code == 200
    assert en_lista(admin, l["id"])["createdBy"] is None and verificar(key=l["key"])["active"]


def test_la_administracion_queda_en_la_actividad_sin_la_clave(admin):
    l = licencia(admin, persona(admin, "kike"), "Illustrator")
    admin.patch(f"/api/licenses/{l['id']}", json={"isActive": False}, headers=H)
    r = admin.post(f"/api/licenses/{l['id']}/regenerate", headers=H).json()
    admin.delete(f"/api/licenses/{l['id']}", headers=H)
    filas = [x for x in admin.get("/api/auditoria?accion=licencia").json() if x["detalle"].startswith("kike")]
    assert {x["accion"] for x in filas} == {"licencia_crear", "licencia_editar", "licencia_regenerar", "licencia_eliminar"}
    assert not any(k in (x["detalle"] or "") + (x["objeto"] or "") for x in filas for k in (l["key"], r["key"]))


# ---------------------------------------------------------------- la consulta pública
def test_una_clave_vigente_responde_activa_y_cuenta_la_consulta(admin):
    l = licencia(admin, persona(admin, "lina", "Lina Pérez"), "Illustrator", expiresAt="2099-01-31T00:00:00.000Z")
    esperado = {"exists": True, "active": True, "reason": None, "application": "Illustrator", "user": "Lina Pérez",
                "expiresAt": "2099-01-31T00:00:00.000Z"}
    assert verificar(key=l["key"], app="Illustrator") == esperado
    assert verificar(key=l["key"]) == esperado                                    # app es opcional
    assert verificar(key="  " + l["key"].lower() + " ", app="ILLUSTRATOR") == esperado     # siempre se compara en mayúsculas
    x = en_lista(admin, l["id"])
    assert x["checks"] == 3 and x["lastCheckedAt"] is not None


def test_la_consulta_no_pide_sesion_ni_encabezados():
    r = TestClient(app).get("/api/licenses/verify?key=ILLUS-AAAA-BBBB-CCCC-DDDD&app=Illustrator")
    assert r.status_code == 200 and r.json() == {"exists": False, "active": False, "reason": "not_found"}
    assert r.headers["cache-control"] == "no-store"


def test_una_clave_mal_escrita_no_llega_a_la_base(monkeypatch):
    def nunca(*a, **k):
        raise AssertionError("una clave con formato inválido no debe consultar la base")
    monkeypatch.setattr(lic, "db", nunca)
    for mala in ("", "hola", "ILLUS-AAAA-BBBB-CCCC", "IL-AAAA-BBBB-CCCC-DDDD", "ILLUSTR-AAAA-BBBB-CCCC-DDDD", "ILLUS-AAA!-BBBB-CCCC-DDDD",
                 "ILLUS-AAAA-BBBB-CCCC-DDDD' OR 1=1"):
        assert verificar(key=mala) == {"exists": False, "active": False, "reason": "invalid_key"}
    assert TestClient(app).get("/api/licenses/verify").json()["reason"] == "invalid_key"


def test_los_motivos_por_los_que_una_clave_no_sirve(admin):
    uid = persona(admin, "mario", "Mario Díaz")
    l = licencia(admin, uid, "InDesign")
    # de otra aplicación
    r = verificar(key=l["key"], app="Illustrator")
    assert r == {"exists": True, "active": False, "reason": "wrong_app", "application": "InDesign", "user": "Mario Díaz", "expiresAt": None}
    assert verificar(key=l["key"], app="indesign")["active"] is True
    # la administración la apagó
    admin.patch(f"/api/licenses/{l['id']}", json={"isActive": False}, headers=H)
    assert verificar(key=l["key"], app="InDesign")["reason"] == "inactive"
    admin.patch(f"/api/licenses/{l['id']}", json={"isActive": True}, headers=H)
    # venció
    admin.patch(f"/api/licenses/{l['id']}", json={"expiresAt": iso(-1)}, headers=H)
    r = verificar(key=l["key"], app="InDesign")
    assert r["active"] is False and r["reason"] == "expired" and r["expiresAt"].endswith("Z")
    assert en_lista(admin, l["id"])["expired"] is True and en_lista(admin, l["id"])["status"] == "expired"
    admin.patch(f"/api/licenses/{l['id']}", json={"expiresAt": iso(30)}, headers=H)
    assert verificar(key=l["key"], app="InDesign")["active"] is True
    # la persona está desactivada en la plataforma
    admin.post(f"/api/usuarios/{uid}/activo", json={"activo": False}, headers=H)
    assert verificar(key=l["key"], app="InDesign")["reason"] == "user_inactive"
    assert en_lista(admin, l["id"])["status"] == "user_inactive" and en_lista(admin, l["id"])["user"]["isActive"] is False
    admin.post(f"/api/usuarios/{uid}/activo", json={"activo": True}, headers=H)
    assert verificar(key=l["key"], app="InDesign")["active"] is True
    # todas las consultas de una clave que existe cuentan, sirva o no
    assert en_lista(admin, l["id"])["checks"] == 7


def test_el_limite_de_consultas_por_conexion():
    c = TestClient(app)
    for _ in range(60):
        assert c.get("/api/licenses/verify?key=ILLUS-AAAA-BBBB-CCCC-DDDD").status_code == 200
    r = c.get("/api/licenses/verify?key=ILLUS-AAAA-BBBB-CCCC-DDDD")
    assert r.status_code == 429 and r.json() == {"error": "Demasiadas consultas, inténtalo en un minuto"}
    # cada conexión lleva su cuenta: otra IP sigue pasando
    assert c.get("/api/licenses/verify?key=ILLUS-AAAA-BBBB-CCCC-DDDD", headers={"CF-Connecting-IP": "203.0.113.9"}).status_code == 200
    # y pasado el minuto vuelve a pasar
    for cola in api_lic._consultas.values():
        for i in range(len(cola)):
            cola[i] -= 61
    assert c.get("/api/licenses/verify?key=ILLUS-AAAA-BBBB-CCCC-DDDD").status_code == 200
