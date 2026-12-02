"""Licencias asignadas por correo y amarradas a un computador (2026-12-02).
Complementa tests/test_licencias.py: el contrato de la consulta sigue igual; `device` y `deviceName` son opcionales."""
import os
import sqlite3
import tempfile
import time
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
EQUIPO_A = "a1b2c3d4-0000-4000-8000-000000000001"
EQUIPO_B = "a1b2c3d4-0000-4000-8000-000000000002"


@pytest.fixture(autouse=True)
def _limites_en_cero():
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


def verificar(clave, app_="InDesign", **extra):
    r = TestClient(app).get("/api/licenses/verify", params={"key": clave, "app": app_, **extra})
    assert r.status_code == 200, r.text
    return r.json()


def test_asignar_por_correos_varios_a_la_vez(admin):
    r = admin.post("/api/licenses", headers=H, json={"emails": "Ana@Ogilvy.com, luis@ogilvy.com\nmalcorreo; ana@ogilvy.com",
                                                      "application": "indesign", "expiresAt": None, "notes": "Equipo Metro"})
    assert r.status_code == 200, r.text
    d = r.json()
    assert d["application"] == "InDesign"
    assert sorted(l["email"] for l in d["created"]) == ["ana@ogilvy.com", "luis@ogilvy.com"]       # en minúsculas y sin repetir
    assert [s["email"] for s in d["skipped"]] == ["malcorreo"] and d["skipped"][0]["reason"] == "invalid_email"
    assert all(l["key"].startswith("INDES-") and l["device"] is None and l["linkedUser"] is False for l in d["created"])
    # el mismo correo y la misma aplicación otra vez: se omite, no se duplica
    r2 = admin.post("/api/licenses", headers=H, json={"emails": ["ana@ogilvy.com"], "application": "InDesign"})
    assert r2.json()["created"] == [] and r2.json()["skipped"][0]["reason"] == "exists"
    # otra aplicación para el mismo correo sí se puede
    r3 = admin.post("/api/licenses", headers=H, json={"emails": ["ana@ogilvy.com"], "application": "Illustrator"})
    assert len(r3.json()["created"]) == 1


def test_un_correo_con_nombre_y_sin_correos_no_crea_nada(admin):
    r = admin.post("/api/licenses", headers=H, json={"emails": "sofia@ogilvy.com", "name": "Sofía Farieta", "application": "InDesign"})
    l = r.json()["created"][0]
    assert l["name"] == "Sofía Farieta" and l["user"]["name"] == "Sofía Farieta"
    assert verificar(l["key"])["user"] == "Sofía Farieta"
    assert admin.post("/api/licenses", headers=H, json={"emails": " , ", "application": "InDesign"}).status_code == 422
    assert admin.post("/api/licenses", headers=H, json={"application": "InDesign"}).status_code == 422


def test_el_correo_de_un_usuario_de_la_plataforma_queda_ligado(admin):
    r = admin.post("/api/usuarios", headers=H, json={"usuario": "carla", "nombre": "Carla Ruiz", "clave": "Temporal-2026a",
                                                      "correo": "carla@ogilvy.com"})
    assert r.status_code == 200, r.text
    uid = r.json()["id"]
    with db() as c:                                   # por si el alta de usuarios no guarda el correo, se asegura aquí
        c.execute("UPDATE usuario SET correo='carla@ogilvy.com' WHERE id=?", (uid,))
    l = admin.post("/api/licenses", headers=H, json={"emails": "CARLA@ogilvy.com", "application": "InDesign"}).json()["created"][0]
    assert l["linkedUser"] is True and l["userId"] == uid and l["user"]["name"] == "Carla Ruiz"
    # crear por persona para la misma aplicación choca con la que ya tiene por correo
    assert admin.post("/api/licenses", headers=H, json={"userId": uid, "application": "InDesign"}).status_code == 409
    # si la cuenta se desactiva, la licencia deja de servir (como en la primera versión)
    with db() as c:
        c.execute("UPDATE usuario SET activo=0 WHERE id=?", (uid,))
    assert verificar(l["key"])["reason"] == "user_inactive"


def test_la_primera_activacion_amarra_el_equipo(admin):
    l = admin.post("/api/licenses", headers=H, json={"emails": "equipo1@ogilvy.com", "application": "InDesign"}).json()["created"][0]
    k = l["key"]
    a = verificar(k, device=EQUIPO_A, deviceName="Mac de Ana")
    assert a["active"] is True and a["reason"] is None and "device" not in a
    assert verificar(k, device=EQUIPO_A)["active"] is True                    # el mismo equipo sigue entrando
    b = verificar(k, device=EQUIPO_B, deviceName="PC de Luis")
    assert b["active"] is False and b["reason"] == "other_device" and b["device"] == "Mac de Ana"
    assert verificar(k)["active"] is True                                     # sin device: como la primera versión
    lista = admin.get("/api/licenses").json()["licenses"]
    reg = next(x for x in lista if x["key"] == k)
    assert reg["device"]["name"] == "Mac de Ana" and reg["device"]["since"]
    # liberar: el próximo equipo que la active se queda con ella
    r = admin.post(f"/api/licenses/{l['id']}/release-device", headers=H)
    assert r.status_code == 200 and r.json()["device"] is None
    assert verificar(k, device=EQUIPO_B, deviceName="PC de Luis")["active"] is True
    assert verificar(k, device=EQUIPO_A)["reason"] == "other_device"


def test_una_licencia_que_no_sirve_no_amarra_equipo(admin):
    l = admin.post("/api/licenses", headers=H, json={"emails": "pausa@ogilvy.com", "application": "InDesign"}).json()["created"][0]
    admin.patch(f"/api/licenses/{l['id']}", headers=H, json={"isActive": False})
    assert verificar(l["key"], device=EQUIPO_A)["reason"] == "inactive"
    assert verificar(l["key"], "Illustrator", device=EQUIPO_A)["reason"] == "inactive"
    admin.patch(f"/api/licenses/{l['id']}", headers=H, json={"isActive": True})
    assert verificar(l["key"], "Illustrator", device=EQUIPO_A)["reason"] == "wrong_app"
    lista = admin.get("/api/licenses").json()["licenses"]
    assert next(x for x in lista if x["id"] == l["id"])["device"] is None


def test_regenerar_libera_el_equipo(admin):
    l = admin.post("/api/licenses", headers=H, json={"emails": "regen@ogilvy.com", "application": "InDesign"}).json()["created"][0]
    verificar(l["key"], device=EQUIPO_A, deviceName="Mac")
    n = admin.post(f"/api/licenses/{l['id']}/regenerate", headers=H).json()
    assert n["key"] != l["key"] and n["device"] is None
    assert verificar(l["key"])["reason"] == "not_found"
    assert verificar(n["key"], device=EQUIPO_B)["active"] is True


def test_un_identificador_de_equipo_raro_no_amarra(admin):
    l = admin.post("/api/licenses", headers=H, json={"emails": "raro@ogilvy.com", "application": "InDesign"}).json()["created"][0]
    assert verificar(l["key"], device="x' OR 1=1 --")["active"] is True
    assert next(x for x in admin.get("/api/licenses").json()["licenses"] if x["id"] == l["id"])["device"] is None


def test_liberar_y_correos_solo_para_la_administracion(admin):
    anon = TestClient(app)
    assert anon.post("/api/licenses", headers=H, json={"emails": "x@ogilvy.com", "application": "InDesign"}).status_code in (401, 403)
    lid = admin.get("/api/licenses").json()["licenses"][0]["id"]
    assert anon.post(f"/api/licenses/{lid}/release-device", headers=H).status_code in (401, 403)
    # una persona que no es admin tampoco ve ni toca las licencias
    r = admin.post("/api/usuarios", headers=H, json={"usuario": "diseno1", "nombre": "Diseño Uno", "clave": "Temporal-2026a"})
    assert r.status_code == 200, r.text
    normal = entrar("diseno1", "Temporal-2026a")
    assert normal.get("/api/licenses").status_code == 403
    assert normal.post("/api/licenses", headers=H, json={"emails": "x@ogilvy.com", "application": "InDesign"}).status_code == 403
    assert normal.post(f"/api/licenses/{lid}/release-device", headers=H).status_code == 403


def test_la_tabla_de_la_primera_version_se_migra_sin_perder_nada(tmp_path):
    """Una base con la tabla de la primera versión (usuario_id obligatorio, sin correo ni equipo) queda en la nueva forma."""
    c = sqlite3.connect(tmp_path / "v1.sqlite")
    c.row_factory = sqlite3.Row
    c.executescript("""
      CREATE TABLE usuario(id INTEGER PRIMARY KEY, usuario TEXT, nombre TEXT, correo TEXT, activo INTEGER DEFAULT 1);
      INSERT INTO usuario VALUES(1,'ana','Ana','Ana@Ogilvy.com',1),(2,'sin','Sin Correo',NULL,1);
      CREATE TABLE licencia(
        id TEXT PRIMARY KEY, clave TEXT NOT NULL UNIQUE, aplicacion TEXT NOT NULL, aplicacion_norm TEXT NOT NULL,
        usuario_id INTEGER NOT NULL REFERENCES usuario(id) ON DELETE CASCADE,
        activa INTEGER NOT NULL DEFAULT 1, vence_en REAL, notas TEXT,
        creada_por INTEGER REFERENCES usuario(id) ON DELETE SET NULL,
        ultima_consulta REAL, consultas INTEGER NOT NULL DEFAULT 0,
        creada_en REAL NOT NULL, actualizada_en REAL NOT NULL,
        UNIQUE(usuario_id, aplicacion_norm));
      CREATE INDEX ix_licencia_aplicacion ON licencia(aplicacion_norm);""")
    ahora = time.time()
    c.execute("INSERT INTO licencia VALUES('l1','INDES-AAAA-BBBB-CCCC-DDDD','InDesign','indesign',1,1,NULL,'n',1,NULL,3,?,?)", (ahora, ahora))
    c.execute("INSERT INTO licencia VALUES('l2','ILLUS-AAAA-BBBB-CCCC-DDDD','Illustrator','illustrator',2,0,NULL,NULL,1,NULL,0,?,?)", (ahora, ahora))
    lic.migrar(c)
    lic.migrar(c)                                     # una segunda vez no hace nada
    cols = {r["name"]: r for r in c.execute("PRAGMA table_info(licencia)")}
    assert {"correo", "nombre", "equipo_id", "equipo_nombre", "equipo_desde"} <= set(cols) and not cols["usuario_id"]["notnull"]
    filas = {r["id"]: r for r in c.execute("SELECT * FROM licencia")}
    assert filas["l1"]["correo"] == "ana@ogilvy.com" and filas["l1"]["consultas"] == 3 and filas["l1"]["notas"] == "n"
    assert filas["l2"]["correo"] is None and filas["l2"]["activa"] == 0
    idx = {r["name"] for r in c.execute("PRAGMA index_list(licencia)")}
    assert {"ix_licencia_aplicacion", "ux_licencia_correo"} <= idx
