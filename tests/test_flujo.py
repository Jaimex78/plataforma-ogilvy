"""Prueba de punta a punta con el caso 01 (Jumbo y Metro): roles, biblioteca, generación, verificación,
Excel por cadena, configuración y registro de actividad. Corre contra una base temporal.
Necesita samples/caso-01-octavilla-18-20-sept (datos del cliente, no versionados).
  .venv/bin/python -m pytest tests/test_flujo.py -s"""
import io
import os
import tempfile
import time
from pathlib import Path

import pytest

TMP = tempfile.mkdtemp()
os.environ["TARJETA_DATA"] = TMP
CASO = Path(__file__).resolve().parent.parent / "samples" / "caso-01-octavilla-18-20-sept"
pytestmark = pytest.mark.skipif(not (CASO / "capturas").exists() or not any((CASO / "matrices").glob("*.xlsx")),
                                reason="faltan las muestras del caso 01")

from fastapi.testclient import TestClient  # noqa: E402
from backend.main import app  # noqa: E402

H = {"X-PP": "1"}
CLAVE = "Ogilvy-Tarjeta-2026x"
ESPERADO = {
    "jumbo-01": "066", "jumbo-02": "024", "jumbo-03": "016", "jumbo-04": "075", "jumbo-05": "080", "jumbo-06": "058",
    "jumbo-07": "059", "jumbo-08": "7-4", "jumbo-10": "047", "jumbo-11": "007",
    "metro-01": "057", "metro-02": "066", "metro-03": "013", "metro-04": "065", "metro-05": "023", "metro-06": "033",
    "metro-07": "051", "metro-08": "050", "metro-09": "040", "metro-10": "045", "metro-11": "007",
}
COLS_JUMBO = ["captura", "pagina", "nomenclatura", "producto", "descripcion_folleto", "tmc_dto", "pague_tmc",
              "lleve_tmc", "legales", "pvp_tmc", "pum", "nota_diferencia"]
COLS_METRO = ["captura", "pagina", "nomenclatura", "producto", "gramaje", "gramaje_2", "gramaje_3", "und_prom",
              "und_prom_2", "und_prom_3", "descripcion_folleto", "tmc_dto", "pague_tmc", "lleve_tmc", "legales",
              "pvp_tmc", "pum", "nota_diferencia"]
# Lo que debe ver el equipo de Tarjeta por fila: (sufijo de nomenclatura) -> (tmc_dto, descripcion_folleto)
DESC = {
    "jumbo": {"-066": (40, "40% Tarjeta Cencosud En pollo fresco y congelado"),
              "-024": (40, "40% Tarjeta Cencosud 2da unidad Granos Diana y Maritza"),
              "7-4": (None, "Lleva 4 paga 2 Tarjeta Cencosud En toallas")},
    "metro": {"-057": (30, "30% Tarjeta Cencosud En cerdo fresco y congelado"),
              "-066": (25, "25% Tarjeta Cencosud En bebidas lácteas")},
}


def sesion(usuario, clave, nueva=None):
    c = TestClient(app)
    r = c.post("/api/login", json={"usuario": usuario, "clave": clave}, headers=H)
    assert r.status_code == 200, r.text
    c.headers["Authorization"] = "Bearer " + r.json()["token"]   # sin cookies: el token viaja en Authorization
    if r.json()["debe_cambiar"]:
        rc = c.post("/api/cambiar-clave", json={"actual": clave, "nueva": nueva or CLAVE}, headers=H)
        assert rc.status_code == 200
        c.headers["Authorization"] = "Bearer " + rc.json()["token"]
    return c


@pytest.fixture(scope="module")
def mundo():
    with TestClient(app):  # dispara el arranque (base de datos y admin)
        pass
    tmp = next(l.split(":", 1)[1].strip() for l in (Path(TMP) / "ADMIN-INICIAL.txt").read_text().splitlines() if l.startswith("Contraseña"))
    admin = sesion("admin", tmp)
    for u, rol in (("ana", "tarjeta"), ("carla", "catalogos"), ("carlos", "catalogos")):
        assert admin.post("/api/usuarios", json={"usuario": u, "nombre": u.capitalize(), "rol": rol, "clave": "Temporal-2026a"}, headers=H).status_code == 200
    return {"admin": admin, "ana": sesion("ana", "Temporal-2026a"), "carla": sesion("carla", "Temporal-2026a"), "carlos": sesion("carlos", "Temporal-2026a")}


def mat(ch):
    return next((CASO / "matrices").glob(f"{ch.capitalize()}*.xlsx"))


def test_seguridad_basica(mundo):
    c = TestClient(app)
    assert c.get("/api/trabajos").status_code == 401
    assert c.post("/api/login", json={"usuario": "admin", "clave": "x"}).status_code == 403  # sin encabezado anti-CSRF
    for _ in range(5):
        assert c.post("/api/login", json={"usuario": "nadie", "clave": "x"}, headers=H).status_code == 401


def test_biblioteca_y_roles(mundo):
    carla, carlos, ana, admin = mundo["carla"], mundo["carlos"], mundo["ana"], mundo["admin"]
    # la matriz se analiza: cadena, mes y año salen solos
    a = carla.post("/api/biblioteca/analizar", files={"archivo": (mat("jumbo").name, mat("jumbo").read_bytes())}, headers=H).json()
    assert a["cadena"] == "jumbo" and a["mes"] == 9 and a["anio"] == 2026 and a["tiene_estatus"]
    ids = {}
    for ch in ("jumbo", "metro"):
        m = mat(ch)
        r = carla.post("/api/biblioteca", files={"archivo": (m.name, m.read_bytes())},
                       data={"cadena": ch, "mes": "9", "anio": "2026", "aprobada": "1"}, headers=H)
        assert r.status_code == 200, r.text
        ids[ch] = r.json()["id"]
    mundo["ids"] = ids
    # sin confirmar "aprobada" no se publica; Tarjeta no sube ni edita
    m = mat("jumbo")
    assert carla.post("/api/biblioteca", files={"archivo": (m.name, m.read_bytes())}, data={"cadena": "jumbo", "mes": "9", "anio": "2026", "aprobada": "0"}, headers=H).status_code == 422
    assert ana.post("/api/biblioteca/analizar", files={"archivo": (m.name, m.read_bytes())}, headers=H).status_code == 403
    assert ana.put(f"/api/biblioteca/{ids['jumbo']}", json={"nombre": "x", "mes": 9, "anio": 2026}, headers=H).status_code == 403
    # Catalogos edita lo suyo, no lo de otro Catalogos; el administrador edita todo
    assert carla.put(f"/api/biblioteca/{ids['jumbo']}", json={"nombre": "Octavilla 18 al 20 de septiembre", "mes": 9, "anio": 2026}, headers=H).status_code == 200
    assert carlos.put(f"/api/biblioteca/{ids['jumbo']}", json={"nombre": "hack", "mes": 9, "anio": 2026}, headers=H).status_code == 403
    assert carlos.delete(f"/api/biblioteca/{ids['jumbo']}", headers=H).status_code == 403
    assert admin.put(f"/api/biblioteca/{ids['metro']}", json={"nombre": "Octavilla 18 al 20 de septiembre", "mes": 9, "anio": 2026}, headers=H).status_code == 200
    # una matriz de Jumbo no se puede reemplazar por una de Metro
    mm = mat("metro")
    assert carla.post(f"/api/biblioteca/{ids['jumbo']}/reemplazar", files={"archivo": (mm.name, mm.read_bytes())}, headers=H).status_code == 422
    # Tarjeta ve la biblioteca agrupable por año y mes
    lista = ana.get("/api/biblioteca?cadena=jumbo").json()
    assert lista and lista[0]["anio"] == 2026 and lista[0]["mes"] == 9 and lista[0]["mes_nombre"] == "Septiembre"
    assert ana.get("/api/usuarios").status_code == 403
    assert carla.get("/api/trabajos").status_code == 403  # Catalogos no genera


@pytest.mark.parametrize("ch,cols", [("jumbo", COLS_JUMBO), ("metro", COLS_METRO)])
def test_generacion(mundo, ch, cols):
    ana = mundo["ana"]
    tid = ana.post("/api/trabajos", json={"cadena": ch}, headers=H).json()["id"]
    caps = sorted((CASO / "capturas").glob(f"{ch}-*.png"))
    r = ana.post(f"/api/trabajos/{tid}/capturas", files=[("archivos", (p.name, p.read_bytes(), "image/png")) for p in caps], headers=H).json()
    assert len(r["creadas"]) == len(caps) and not r["errores"]
    z = next((CASO / "pdf").glob(f"{ch.capitalize()}*.zip"))
    assert ana.post(f"/api/trabajos/{tid}/pdf", files=[("archivos", (z.name, z.read_bytes(), "application/zip"))], headers=H).json()["cargados"][0]["paginas"] == 8
    # no se genera sin matriz; la matriz de la otra cadena se rechaza
    assert ana.post(f"/api/trabajos/{tid}/generar", headers=H).status_code == 422
    otra = mundo["ids"]["metro" if ch == "jumbo" else "jumbo"]
    assert ana.put(f"/api/trabajos/{tid}/matriz", json={"matriz_id": otra}, headers=H).status_code == 422
    assert ana.put(f"/api/trabajos/{tid}/matriz", json={"matriz_id": mundo["ids"][ch]}, headers=H).status_code == 200
    assert ana.post(f"/api/trabajos/{tid}/generar", headers=H).status_code == 200
    t0 = time.time()
    while time.time() - t0 < 600:
        e = ana.get(f"/api/trabajos/{tid}/estado").json()
        if e["estado"] in ("revision", "error"):
            break
        time.sleep(2)
    assert e["estado"] == "revision", e
    lista = ana.get(f"/api/trabajos/{tid}/capturas").json()
    por = {c["nombre"][:-4]: c for c in lista}
    esperado = {k: v for k, v in ESPERADO.items() if k.startswith(ch)}
    aciertos = sum(1 for k, v in esperado.items() if (por[k]["candidatas"] or [{}])[0].get("nomenclatura", "").endswith(v))
    print(f"\n{ch}: {aciertos}/{len(esperado)} en primera opción · {time.time()-t0:.0f}s")
    assert aciertos >= len(esperado) - 1
    auto = sum(1 for c in lista if not c["duplicada_de"] and c["estado"] == "confirmada" and c["decision"].get("auto"))
    pend = [c for c in lista if not c["duplicada_de"] and c["estado"] == "pendiente"]
    print(f"   confirmadas sola: {auto} · para verificar: {len(pend)}")
    assert auto + len(pend) == len([c for c in lista if not c["duplicada_de"]]) and auto > 0
    for c in pend:  # verificación rápida de lo dudoso
        assert ana.put(f"/api/trabajos/{tid}/capturas/{c['id']}/decision", json={"filas": [c["candidatas"][0]["nomenclatura"]]}, headers=H).status_code == 200
    assert ana.put(f"/api/trabajos/{tid}/capturas/{lista[0]['id']}/decision", json={"filas": ["NO-EXISTE"]}, headers=H).status_code == 422
    nombre = ana.post(f"/api/trabajos/{tid}/exportar", headers=H).json()["archivo"]
    xl = ana.get(f"/api/descargas/{nombre}")
    assert xl.status_code == 200
    import openpyxl
    ws = openpyxl.load_workbook(io.BytesIO(xl.content)).worksheets[0]
    assert [c.value for c in ws[1]] == cols
    assert "omp_dto" not in cols and "puntos_dto" not in cols  # solo lo de TMC (tarjeta)
    ix = {c.value: i for i, c in enumerate(ws[1])}
    filas_x = {str(r[ix["nomenclatura"]].value): r for r in ws.iter_rows(min_row=2)}
    for suf, (pd, desc) in DESC[ch].items():
        r = next(v for k, v in filas_x.items() if k.endswith(suf))
        assert r[ix["tmc_dto"]].value == pd, (suf, r[ix["tmc_dto"]].value)
        assert str(r[ix["descripcion_folleto"]].value).startswith(desc), (suf, r[ix["descripcion_folleto"]].value)
    assert ws.max_row - 1 == len({c["nomenclatura"] for c in [x["candidatas"][0] for x in lista if not x["duplicada_de"]]})
    assert len(ws._images) == ws.max_row - 1
    print(f"   Excel: {ws.max_row-1} filas · {len(cols)} columnas")


def test_historial_y_reportes(mundo):
    ana, admin, carla = mundo["ana"], mundo["admin"], mundo["carla"]
    h = ana.get("/api/historial").json()
    assert h["total"] == 2 and {i["cadena"] for i in h["items"]} == {"jumbo", "metro"}
    j = next(i for i in h["items"] if i["cadena"] == "jumbo")
    assert j["capturas"] == 10 and j["auto"] + j["verificadas"] + j["sin_cruce"] == 10 and j["archivo_export"]
    assert j["duracion"] and j["duracion"] > 0
    assert ana.get("/api/historial?cadena=metro").json()["total"] == 1
    assert ana.get("/api/historial?q=Octavilla&usuario=ana").json()["total"] == 2
    assert ana.get("/api/historial?q=inexistente").json()["total"] == 0
    r = ana.get("/api/reportes?rango=todo").json()
    assert r["kpis"]["generaciones"] == 2 and r["kpis"]["dinamicas"] == 21
    assert r["kpis"]["auto"] + r["estados"]["verificadas"] + r["estados"]["sin_cruce"] + r["estados"]["pendientes"] == 21
    assert r["kpis"]["descargas"] == 2 and r["kpis"]["tiempo_prom"] > 0
    assert sum(m["jumbo"] + m["metro"] for m in r["por_mes"]) == 2
    assert r["por_cadena"]["jumbo"]["dinamicas"] == 10 and r["por_cadena"]["metro"]["dinamicas"] == 11
    assert r["por_usuario"] == []  # Tarjeta no ve el detalle por usuario
    ra = admin.get("/api/reportes?cadena=jumbo").json()
    assert ra["kpis"]["generaciones"] == 1 and ra["kpis"]["descargas"] == 1
    assert ra["por_usuario"][0]["generaciones"] == 1
    assert carla.get("/api/historial").status_code == 403 and carla.get("/api/reportes").status_code == 403


def test_regla_tarjeta():
    from backend.core.servicio import armar_salida, describir
    f = {"producto": "En pollo fresco y congelado", "omp_dto": 30, "tmc_dto": 40, "descripcion_folleto": "40% DTO CON TMC O 20 % DTO CON OMP"}
    o = armar_salida(f)
    assert o["tmc_dto"] == 40 and o["descripcion_folleto"] == "40% Tarjeta Cencosud En pollo fresco y congelado"
    # el nombre del medio de pago se puede cambiar
    assert armar_salida(f, "TMC")["descripcion_folleto"] == "40% TMC En pollo fresco y congelado"
    # el OMP no entra en la descripción
    assert "30" not in o["descripcion_folleto"]
    # segunda unidad, pague/lleve, precio y solo producto
    assert describir({"producto": "Granos", "tmc_dto": 40}, "30% 2DA OMP O 40% 2DA TMC GRANOS").startswith("40% Tarjeta Cencosud 2da unidad")
    assert describir({"producto": "Pañales", "pague_tmc": 2, "lleve_tmc": 3}) == "Lleva 3 paga 2 Tarjeta Cencosud Pañales"
    assert describir({"producto": "Arroz", "pvp_tmc": 18890}) == "$18.890 con Tarjeta Cencosud Arroz"
    assert describir({"producto": "Solo producto", "omp_dto": 30}) == "Solo producto"


def test_migracion_rol_puntos_a_tarjeta(monkeypatch, tmp_path):
    """Una base anterior con el rol 'puntos' pasa a 'tarjeta' sin perder usuarios."""
    import sqlite3
    from backend.db import conexion
    f = tmp_path / "vieja.sqlite"
    c = sqlite3.connect(f)
    c.execute("""CREATE TABLE usuario(id INTEGER PRIMARY KEY, usuario TEXT UNIQUE NOT NULL, nombre TEXT NOT NULL, clave_hash TEXT NOT NULL,
      rol TEXT NOT NULL CHECK(rol IN ('admin','puntos','catalogos')), activo INTEGER NOT NULL DEFAULT 1, debe_cambiar INTEGER NOT NULL DEFAULT 1,
      intentos INTEGER NOT NULL DEFAULT 0, bloqueado_hasta REAL, ultimo_ingreso REAL, creado_en REAL NOT NULL)""")
    c.execute("INSERT INTO usuario(usuario,nombre,clave_hash,rol,creado_en) VALUES('ana','Ana','x','puntos',1)")
    c.execute("INSERT INTO usuario(usuario,nombre,clave_hash,rol,creado_en) VALUES('admin','Admin','x','admin',1)")
    c.commit(); c.close()
    monkeypatch.setattr(conexion, "DB_PATH", f)
    conexion.iniciar()
    conexion.iniciar()  # idempotente
    c = sqlite3.connect(f)
    assert dict(c.execute("SELECT usuario,rol FROM usuario")) == {"ana": "tarjeta", "admin": "admin"}
    c.execute("INSERT INTO usuario(usuario,nombre,clave_hash,rol,creado_en) VALUES('luz','Luz','x','tarjeta',1)")  # el nuevo rol es válido
    c.close()


def test_configuracion_y_actividad(mundo):
    admin, ana = mundo["admin"], mundo["ana"]
    assert ana.get("/api/configuracion").status_code == 403
    cfg = admin.get("/api/configuracion").json()
    assert cfg["ajustes"]["columnas_jumbo"] == COLS_JUMBO
    assert admin.put("/api/configuracion", json={"intentos_max": 1}, headers=H).status_code == 422  # fuera de límites
    assert admin.put("/api/configuracion", json={"columnas_jumbo": ["pagina", "inventada"]}, headers=H).status_code == 422
    assert admin.put("/api/configuracion", json={"etiqueta_medio": "  "}, headers=H).status_code == 422  # no puede ir vacío
    assert admin.put("/api/configuracion", json={"etiqueta_medio": "x" * 50}, headers=H).status_code == 422
    assert admin.put("/api/configuracion", json={"etiqueta_medio": "TMC"}, headers=H).status_code == 200
    assert admin.get("/api/configuracion").json()["ajustes"]["etiqueta_medio"] == "TMC"
    assert admin.put("/api/configuracion", json={"etiqueta_medio": "Tarjeta Cencosud"}, headers=H).status_code == 200
    assert admin.put("/api/configuracion", json={"columnas_jumbo": ["captura", "pagina", "producto"], "umbral_seguro": 0.8}, headers=H).status_code == 200
    assert admin.get("/api/configuracion").json()["ajustes"]["columnas_jumbo"] == ["captura", "pagina", "producto"]
    assert admin.post("/api/configuracion/purgar", headers=H).status_code == 422  # retención en 0
    assert admin.get("/api/sistema").json()["conteos"]["biblioteca"] == 2
    acciones = {a["accion"] for a in admin.get("/api/auditoria?limite=500").json()}
    for esperada in ("login", "cambio_clave", "biblioteca_subir", "biblioteca_editar", "iniciar_generacion", "subir_capturas",
                     "subir_zip", "elegir_matriz", "generar", "generar_excel", "descargar", "configuracion", "login_fallido"):
        assert esperada in acciones, esperada
    csv = admin.get("/api/auditoria.csv?accion=descargar")
    assert csv.status_code == 200 and "descargar" in csv.text
    assert ana.get("/api/auditoria").status_code == 403
