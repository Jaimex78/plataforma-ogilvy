"""Dashboard de administración: cuenta lo que hace el equipo, no lo que hace la administración, y solo lo ve quien administra.
La configuración (y todo lo de administración) queda cerrada para el resto de las personas, en cualquier cliente o módulo.
  .venv/bin/python -m pytest tests/test_dashboard.py"""
import os
import tempfile
import time
from pathlib import Path

import pytest

TMP = tempfile.mkdtemp()
os.environ["TARJETA_DATA"] = TMP

from fastapi.testclient import TestClient  # noqa: E402
from backend.api import dashboard as D  # noqa: E402
from backend.db.conexion import db  # noqa: E402
from backend.main import app  # noqa: E402

H = {"X-PP": "1"}
CLAVE = "Ogilvy-Prueba-2026x"


def _entrar(u, clave):
    c = TestClient(app)
    r = c.post("/api/login", json={"usuario": u, "clave": clave}, headers=H)
    assert r.status_code == 200, r.text
    c.headers["Authorization"] = "Bearer " + r.json()["token"]
    if r.json()["debe_cambiar"]:
        rc = c.post("/api/cambiar-clave", json={"actual": clave, "nueva": CLAVE}, headers=H)
        c.headers["Authorization"] = "Bearer " + rc.json()["token"]
    return c


def _evento(ts, uid, usuario, accion, objeto="", detalle=""):
    with db() as c:
        c.execute("INSERT INTO auditoria(ts,usuario_id,usuario,accion,objeto,detalle,ip) VALUES(?,?,?,?,?,?,?)", (ts, uid, usuario, accion, objeto, detalle, "10.0.0.1"))


@pytest.fixture(scope="module")
def mundo():
    with TestClient(app):
        pass
    tmp = next(l.split(":", 1)[1].strip() for l in (Path(TMP) / "ADMIN-INICIAL.txt").read_text().splitlines() if l.startswith("Contraseña"))
    admin = _entrar("admin", tmp)
    for u, acceso in (("ana", {"tarjeta": ["generar", "reportes"]}), ("bea", {"jumbo": ["plan_medios"]}), ("cris", {"tarjeta": ["creativo"]})):
        r = admin.post("/api/usuarios", json={"usuario": u, "nombre": u.capitalize(), "cargo": "Cargo " + u, "clave": "Temporal-2026a", "acceso": acceso}, headers=H)
        assert r.status_code == 200, r.text
    ana, bea = _entrar("ana", "Temporal-2026a"), _entrar("bea", "Temporal-2026a")     # cris nunca entra
    with db() as c:                                                                     # solo cuentan los eventos que pone esta prueba
        c.execute("DELETE FROM auditoria")
        ids = {r["usuario"]: r["id"] for r in c.execute("SELECT id, usuario FROM usuario")}
    hoy = D._inicio_de_hoy(time.time()) + 1                                             # un segundo después de la medianoche de Bogotá: siempre «hoy»
    ayer, hace10, hace40 = hoy - 3600, hoy - 10 * 86400 + 3600, hoy - 40 * 86400 + 3600
    a, b, ad = ids["ana"], ids["bea"], ids["admin"]
    with db() as c:                                                                     # un plan de cada cliente: el de Jumbo, el de Metro y la PPT de ofertas de Tarjeta
        pj, pm, pt = [c.execute("INSERT INTO plan(cliente,nombre,ruta,creado_por,creado_en) VALUES(?,?,?,?,?)", (cli, f"Plan {cli}", "x", b, hoy)).lastrowid
                      for cli in ("jumbo", "metro", "tarjeta")]
    for ts, uid, u, acc, det in [
        (hoy, a, "ana", "login", ""), (hoy + 5, a, "ana", "iniciar_campana", "Jumbo y Metro"), (hoy + 6, a, "ana", "subir_capturas", "4 capturas"),
        (hoy + 7, a, "ana", "generar", ""), (hoy + 8, a, "ana", "descargar", "Excel Jumbo.xlsx"), (hoy + 9, a, "ana", "cambio_clave", ""),
        (hoy + 9.5, a, "ana", "plan_editar", f"{pt}/3"),
        (ayer, a, "ana", "login", ""), (ayer + 1, a, "ana", "verificar_dinamica", ""),
        (hace10, a, "ana", "iniciar_generacion", "jumbo"), (hace10 + 1, a, "ana", "descargar", "Excel Metro.xlsx"),
        (hoy + 10, b, "bea", "login", ""), (hoy + 11, b, "bea", "plan_subir", str(pj)), (hoy + 12, b, "bea", "plan_generar", str(pj)),
        (hoy + 13, b, "bea", "plan_subir", str(pm)),
        (hace40, b, "bea", "login", ""), (hace40 + 1, b, "bea", "plan_subir", str(pj)),
        # lo que hace la administración no cuenta, ni los eventos sin persona
        (hoy + 20, ad, "admin", "login", ""), (hoy + 21, ad, "admin", "configuracion", ""), (hoy + 22, ad, "admin", "crear_usuario", ""),
        (hoy + 23, ad, "admin", "respaldo_manual", ""), (hoy + 24, ad, "admin", "descargar", "prueba.xlsx"), (hoy + 25, ad, "admin", "plan_subir", "prueba"),
        (hoy + 30, None, None, "login_fallido", ""), (hoy + 31, None, None, "solicitud_acceso", ""),
    ]:
        objeto = det if acc.startswith("plan_") and acc != "plan_tarjeta_crear" and det[:1].isdigit() else ""      # los eventos del plan guardan en objeto el id del plan
        _evento(ts, uid, u, acc, objeto=objeto, detalle="" if objeto else det)
    return {"admin": admin, "ana": ana, "bea": bea}


def _dash(c, dias=30):
    r = c.get(f"/api/dashboard?dias={dias}")
    assert r.status_code == 200, r.text
    return r.json()


def test_solo_lo_ve_quien_administra(mundo):
    assert TestClient(app).get("/api/dashboard").status_code == 401
    assert mundo["ana"].get("/api/dashboard").status_code == 403
    assert mundo["bea"].get("/api/dashboard").status_code == 403
    assert mundo["admin"].get("/api/dashboard").status_code == 200


def test_cuenta_al_equipo_y_no_a_la_administracion(mundo):
    d = _dash(mundo["admin"], 30)
    assert d["kpis"] == {"personas": 2, "ingresos": 3, "campanas": 2, "planes": 2, "descargas": 2}      # nada de admin ni de los eventos sin persona
    assert d["equipo"] == {"con_acceso": 3, "activos": 2, "hoy": 2, "nunca": 1}
    assert len(d["serie"]) == 30 and d["serie"][-1]["acciones"] == 8 and d["serie"][-1]["ingresos"] == 2 and d["serie"][-1]["personas"] == 2
    assert sum(s["acciones"] for s in d["serie"]) == 11
    areas = {a["area"]: (a["acciones"], a["personas"]) for a in d["areas"]}
    # Jumbo y Metro cada uno con su plan de medios; lo que se edita en la PPT de ofertas de Tarjeta cuenta con las campañas de Tarjeta
    assert areas == {"campanas": (6, 1), "plan_jumbo": (2, 1), "plan_metro": (1, 1), "creativo": (0, 0), "matrices": (0, 0), "cuadro": (0, 0), "descargas": (2, 1)}
    assert {a["area"]: a["nombre"] for a in d["areas"]}["plan_metro"] == "Plan de medios · Metro"
    assert [a["area"] for a in d["areas"]][0] == "campanas"                                              # la más usada, primero
    assert d["planes_cliente"] == [{"slug": "jumbo", "nombre": "Jumbo", "n": 1}, {"slug": "metro", "nombre": "Metro", "n": 1}]


def test_personas_y_actividad_reciente(mundo):
    d = _dash(mundo["admin"], 30)
    assert [(p["usuario"], p["estado"], p["ingresos"], p["acciones"]) for p in d["personas"]] == [("ana", "hoy", 2, 8), ("bea", "hoy", 1, 3), ("cris", "nunca", 0, 0)]
    ana = d["personas"][0]
    assert ana["accesos"] == ["Tarjeta Cencosud"] and ana["cargo"] == "Cargo ana" and ana["areas"] == {"campanas": 6, "descargas": 2}
    assert d["personas"][2]["visto"] is None and d["personas"][2]["ultima"] is None                       # quien no ha entrado se ve, marcada
    acciones = [r["accion"] for r in d["reciente"]]
    assert len(acciones) == 11 and "login" not in acciones and "cambio_clave" not in acciones              # solo trabajo
    assert {r["usuario"] for r in d["reciente"]} == {"ana", "bea"}                                       # ni una fila de la administración
    assert d["reciente"] == sorted(d["reciente"], key=lambda r: -r["ts"])


def test_periodos_y_comparacion_con_el_anterior(mundo):
    s = _dash(mundo["admin"], 7)
    assert s["dias"] == 7 and len(s["serie"]) == 7
    assert s["kpis"] == {"personas": 2, "ingresos": 3, "campanas": 1, "planes": 2, "descargas": 1}
    assert s["anterior"] == {"personas": 1, "ingresos": 0, "campanas": 1, "planes": 0, "descargas": 1}   # lo de hace 10 días es el período anterior
    n = _dash(mundo["admin"], 90)
    assert n["dias"] == 90 and len(n["serie"]) == 90 and n["kpis"]["planes"] == 3 and n["kpis"]["ingresos"] == 4
    assert [(x["slug"], x["n"]) for x in n["planes_cliente"]] == [("jumbo", 2), ("metro", 1)]
    assert _dash(mundo["admin"], 5)["dias"] == 30 and _dash(mundo["admin"], 0)["dias"] == 30             # un período raro vuelve al de 30 días


def test_la_configuracion_es_solo_de_administracion(mundo):
    cerradas_get = ["/api/configuracion", "/api/sistema", "/api/respaldos", "/api/usuarios", "/api/clientes", "/api/auditoria", "/api/auditoria.csv",
                    "/api/solicitudes", "/api/ia", "/api/plan-aprendizaje", "/api/plan-backup", "/api/dashboard"]
    for quien in ("ana", "bea"):
        c = mundo[quien]
        for ruta in cerradas_get:
            assert c.get(ruta).status_code == 403, (quien, ruta)
        for metodo, ruta in (("PUT", "/api/configuracion"), ("POST", "/api/configuracion/purgar"), ("POST", "/api/respaldos"), ("PUT", "/api/ia"),
                             ("POST", "/api/ia/probar"), ("PUT", "/api/plan-backup"), ("POST", "/api/plan-backup/ejecutar"), ("DELETE", "/api/plan-aprendizaje"),
                             ("POST", "/api/usuarios"), ("POST", "/api/clientes")):
            assert c.request(metodo, ruta, json={}, headers=H).status_code == 403, (quien, metodo, ruta)
        yo = c.get("/api/yo").json()
        assert yo["admin"] is False
    assert mundo["admin"].get("/api/configuracion").status_code == 200                                    # y quien administra sí entra
