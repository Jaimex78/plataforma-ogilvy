"""PPT de ofertas de Tarjeta Cencosud: del plan armado con una o dos generaciones (Jumbo y Metro) a la PPT.
Siembra dos generaciones sintéticas en una base temporal (sin datos del cliente) y prueba permisos, textos, bocetos y la PPT.
Corre aparte de las demás (comparten variable de entorno):  .venv/bin/python -m pytest tests/test_ppt_tarjeta.py"""
import io
import json
import os
import tempfile
import time
from pathlib import Path

TMP = tempfile.mkdtemp()
os.environ["TARJETA_DATA"] = TMP
os.environ.pop("OPENAI_API_KEY", None)

import pytest  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402
from PIL import Image  # noqa: E402
from backend.core import plan_ia as IA, plan_tarjeta as PT  # noqa: E402
from backend.db.conexion import db  # noqa: E402
from backend.main import app  # noqa: E402

H = {"X-PP": "1"}
CLAVE = "Ogilvy-Prueba-2026x"


def _fila(cadena, n, **k):
    base = {"pagina": "1", "nomenclatura": f"{'FAJ-MIJ' if cadena == 'jumbo' else 'OTR-MIM'}-260831-{n:03d}", "producto": "", "descripcion_folleto": "",
            "tmc_dto": None, "pague_tmc": None, "lleve_tmc": None, "pvp_tmc": None, "observaciones": None, "unidades": "2.000 unidades",
            "vigencia": "18 AL 20 SEPTIEMBRE", "legales": None}
    base.update(k)
    return base


MATRICES = {
    "jumbo": [_fila("jumbo", 66, producto="En pollo fresco y congelado", tmc_dto="40", descripcion_folleto="30% OMP O 40% TMC POLLO"),
              _fila("jumbo", 24, producto="Granos Diana y Maritza", tmc_dto="40", descripcion_folleto="30% 2DA OMP O 40% 2DA TMC GRANOS", observaciones="COMBINALO COMO QUIERAS"),
              _fila("jumbo", 74, producto="En toallas y protectores", pague_tmc=2, lleve_tmc=4, vigencia="19 DE SEPTIEMBRE")],
    "metro": [_fila("metro", 57, producto="En cerdo fresco y congelado", tmc_dto="30"),
              _fila("metro", 13, producto="En aceites de oliva y Cuisine & Co soya", tmc_dto="35")],
}


def _png(color) -> bytes:
    b = io.BytesIO()
    Image.new("RGB", (600, 400), color).save(b, "PNG")
    return b.getvalue()


def _sembrar(cadena: str, estado="revision", sin_confirmar=0) -> int:
    """Una generación sintética: matriz, una captura confirmada por fila y, si se pide, capturas pendientes."""
    carpeta = Path(TMP) / "uploads" / f"sem-{cadena}"
    carpeta.mkdir(parents=True, exist_ok=True)
    with db() as c:
        uid = c.execute("SELECT id FROM usuario ORDER BY id LIMIT 1").fetchone()["id"]
        cid = c.execute("INSERT INTO campana(nombre,tipo,cadena,creada_por,creada_en,estado) VALUES(?,?,?,?,?,?)",
                        (f"{cadena.capitalize()} · prueba", "general", cadena, uid, time.time(), estado)).lastrowid
        c.execute("INSERT INTO matriz(campana_id,cadena,archivo_id,filas,meta,aprobada_confirmada) VALUES(?,?,?,?,?,1)",
                  (cid, cadena, None, json.dumps(MATRICES[cadena]), "{}"))
        for i, f in enumerate(MATRICES[cadena]):
            ruta = carpeta / f"cap-{cid}-{i}.png"
            ruta.write_bytes(_png((200, 220 - i * 30, 240)))
            aid = c.execute("INSERT INTO archivo(campana_id,tipo,cadena,nombre,ruta,subido_por,subido_en) VALUES(?,?,?,?,?,?,?)",
                            (cid, "captura", cadena, ruta.name, str(ruta), uid, time.time())).lastrowid
            c.execute("INSERT INTO captura(campana_id,archivo_id,nombre,cadena,hash,estado,decision) VALUES(?,?,?,?,?,?,?)",
                      (cid, aid, ruta.name, cadena, f"h{cid}{i}", "confirmada", json.dumps({"filas": [f["nomenclatura"]], "ajustes": {}, "nota": ""})))
        for j in range(sin_confirmar):
            c.execute("INSERT INTO captura(campana_id,archivo_id,nombre,cadena,hash,estado) VALUES(?,?,?,?,?,'pendiente')", (cid, None, f"pend{j}.png", cadena, f"p{cid}{j}"))
    return cid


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


def _usuario(admin, nombre, acceso):
    r = admin.post("/api/usuarios", json={"usuario": nombre, "nombre": nombre.title(), "clave": "Temporal-2026a", "acceso": acceso}, headers=H)
    assert r.status_code == 200, r.text
    return entrar(nombre, "Temporal-2026a")


def _esperar(c, pid, seg_max=40):
    t0 = time.time()
    while time.time() - t0 < seg_max:
        e = c.get(f"/api/plan/{pid}/estado").json()
        if e["estado"] in ("listo", "error"):
            return e
        time.sleep(0.2)
    raise AssertionError("se quedó generando")


def _ia_falsa(monkeypatch):
    estado = {"n": 0, "prompts": [], "sistemas": []}
    palabras = ["pollo", "granos", "aseo", "frutas", "lácteos", "carnes"]

    def falso(ruta, cuerpo, k, timeout=90, metodo="POST"):
        estado["prompts"].append(cuerpo["messages"][1]["content"])
        estado["sistemas"].append(cuerpo["messages"][0]["content"])
        props = cuerpo["response_format"]["json_schema"]["schema"]["properties"]
        w = palabras[estado["n"] % len(palabras)]
        estado["n"] += 1
        if "Vas a reescribir SOLO" in cuerpo["messages"][1]["content"]:
            texto = {next(iter(props)): f"Ajustado con {w}"}
        elif "descripcion" in props:
            texto = {"descripcion": f"En {w} de las marcas seleccionadas."}
        else:
            texto = {c: f"Texto {c} de {w}" for c in props}
        return {"choices": [{"message": {"content": json.dumps(texto)}}]}
    monkeypatch.setattr(IA, "_post", falso)
    return estado


def _textos_pptx(datos: bytes):
    from pptx import Presentation
    prs = Presentation(io.BytesIO(datos))
    return [" ".join(sh.text_frame.text for sh in sl.shapes if sh.has_text_frame) for sl in prs.slides], \
           [sl.notes_slide.notes_text_frame.text if sl.has_notes_slide else "" for sl in prs.slides]


# ----------------------------------------------------------------------------- textos base (sin servidor)
def test_vigencia_y_textos_base():
    assert PT.vigencia_texto("18 AL 20 SEPTIEMBRE", 2026) == "Válido del 18 al 20 de septiembre 2026"
    assert PT.vigencia_texto("19 DE SEPTIEMBRE", 2026) == "Válido el 19 de septiembre 2026"
    assert PT.vigencia_texto("18 Y 19 SEPTIEMBRE", 2026) == "Válido el 18 y 19 de septiembre 2026"
    assert PT.vigencia_texto("18 al 20 Septiembre 2026", None) == "Válido del 18 al 20 de septiembre 2026"
    assert PT.vigencia_texto(None, 2026) == ""
    f = MATRICES["jumbo"]
    assert PT.base_dinamica({**f[0], "descripcion_folleto": "40% Tarjeta Cencosud En pollo fresco y congelado"}) == {
        "porcentaje": "40%", "descripcion": "En pollo fresco y congelado", "combinalos": "", "vigencia": "Válido del 18 al 20 de septiembre 2026"}
    segunda = PT.base_dinamica({**f[1], "descripcion_folleto": "40% Tarjeta Cencosud 2da unidad Granos Diana y Maritza"})
    assert segunda["descripcion"] == "Granos Diana y Maritza" and segunda["combinalos"] == PT.COMBINALOS      # tal cual la columna «producto», como la captura
    lleva = PT.base_dinamica({**f[2], "descripcion_folleto": "Lleva 4 paga 2 Tarjeta Cencosud En toallas"})
    assert lleva["porcentaje"] == "PAGA 2 LLEVA 4" and lleva["combinalos"] == PT.COMBINALOS and lleva["vigencia"].startswith("Válido el 19 de septiembre")
    assert PT.base_portada(f + MATRICES["metro"]) == {"hasta": "Hasta 40%", "vigencia": "Válido del 18 al 20 de septiembre 2026"}
    assert PT.titulo_portada(f) == ("OFERTAS FDS 18 AL 20", "SEPTIEMBRE")


# ----------------------------------------------------------------------------- el plan
def test_el_plan_de_tarjeta_junta_jumbo_y_metro(admin):
    j, m = _sembrar("jumbo"), _sembrar("metro")
    c = _usuario(admin, "tar1", {"tarjeta": ["generar"]})
    # permisos: Jumbo sin Tarjeta no entra, y Tarjeta sin Jumbo no ve el plan de medios
    jumbo = _usuario(admin, "jum1", {"jumbo": ["plan_medios"]})
    assert jumbo.post("/api/plan/tarjeta", json={"campana_id": j}, headers=H).status_code == 403
    assert c.get("/api/plan").status_code == 403 and c.get("/api/plan?cliente=tarjeta").status_code == 200
    assert c.post("/api/plan/tarjeta", json={"campana_id": j}).status_code == 403            # sin la cabecera anti-CSRF
    # dos generaciones de la misma cadena, o una que no está lista, no se pueden juntar
    assert c.post("/api/plan/tarjeta", json={"campana_id": j, "otra_id": j}, headers=H).status_code == 422
    otra_jumbo = _sembrar("jumbo")
    assert "otra cadena" in c.post("/api/plan/tarjeta", json={"campana_id": j, "otra_id": otra_jumbo}, headers=H).json()["detail"]
    borrador = _sembrar("metro", estado="borrador")
    assert c.post("/api/plan/tarjeta", json={"campana_id": j, "otra_id": borrador}, headers=H).status_code == 409
    assert c.post("/api/plan/tarjeta", json={"campana_id": 9999}, headers=H).status_code == 404
    # el plan: portada, las de Jumbo y las de Metro; nace listo, con los textos de la matriz
    r = c.post("/api/plan/tarjeta", json={"campana_id": m, "otra_id": j}, headers=H)
    assert r.status_code == 200, r.text
    d = r.json()
    assert d["cliente"] == "tarjeta" and d["biblia"] == "tarjeta" and d["estado"] == "listo"
    assert [(p["tipo"], p["hoja"]) for p in d["piezas"]] == [("tarjeta_portada", "Portada")] + [("tarjeta", "Jumbo")] * 3 + [("tarjeta", "Metro")] * 2
    assert [g["cadena"] for g in d["generaciones"]] == ["jumbo", "metro"]
    assert all(p["con_copy"] and p["copy"] and p["estado"] == "listo" and p["ia"] is False for p in d["piezas"])
    assert d["piezas"][1]["formatos"] == ["historia", "post"]
    assert "tarjeta" not in d["tipos"]
    pid = d["id"]
    assert jumbo.get(f"/api/plan/{pid}").status_code == 403
    assert [p["id"] for p in c.get("/api/plan?cliente=tarjeta").json()] == [pid]
    # el Excel de las dinámicas es el de la generación, no el del plan
    assert c.get(f"/api/plan/{pid}/excel").status_code == 404 and c.post(f"/api/plan/{pid}/exportar", headers=H).status_code == 404


def test_el_texto_sale_de_la_matriz_y_no_se_usa_ia(admin, monkeypatch):
    """Aunque haya llave de OpenAI, en Tarjeta no se llama a la IA: la descripción es la columna «producto» tal cual, como la captura."""
    admin.put("/api/ia", json={"clave": "sk-test-" + "t" * 40}, headers=H)
    ia = _ia_falsa(monkeypatch)
    j, m = _sembrar("jumbo", sin_confirmar=1), _sembrar("metro")
    c = _usuario(admin, "tar2", {"tarjeta": ["generar"]})
    d = c.post("/api/plan/tarjeta", json={"campana_id": j, "otra_id": m}, headers=H).json()
    assert any("sin cruce o sin revisar" in a for a in d["avisos"])
    pid = d["id"]
    por = {p["titulo"].split(" · ")[-1].lower(): p for p in d["piezas"] if p["tipo"] == "tarjeta"}
    pollo = next(p for k, p in por.items() if "pollo" in k)
    assert pollo["origen"] == "datos" and pollo["copy"]["porcentaje"] == "40%" and pollo["copy"]["descripcion"] == "En pollo fresco y congelado"
    assert next(p for k, p in por.items() if "granos" in k)["copy"]["descripcion"] == "Granos Diana y Maritza"       # igual que la captura, sin agregar nada
    assert next(p for k, p in por.items() if "toallas" in k)["copy"]["porcentaje"] == "PAGA 2 LLEVA 4"
    assert pollo["alternativas"] == []                                                       # una sola, sin opciones
    assert d["piezas"][0]["copy"] == {"hasta": "Hasta 40%", "vigencia": "Válido del 18 al 20 de septiembre 2026"}
    assert ia["n"] == 0, "no debió llamar a la IA"
    # ni generar, ni otra propuesta, ni ajustar con IA: se dice por qué
    for ruta, cuerpo in ((f"/api/plan/{pid}/generar", {}), (f"/api/plan/{pid}/piezas/{pollo['id']}/regenerar", {"indicacion": "más corto"}),
                         (f"/api/plan/{pid}/piezas/{pollo['id']}/ajustar", {"campo": "descripcion", "indicacion": "más corto"})):
        r = c.post(ruta, json=cuerpo, headers=H)
        assert r.status_code == 409 and "no usa IA" in r.json()["detail"], ruta
    assert ia["n"] == 0
    # bocetos: historia y post, con y sin captura; la portada también
    for pz in (pollo, d["piezas"][0]):
        for fm in ("historia", "post", "otro"):
            w = c.get(f"/api/plan/{pid}/piezas/{pz['id']}/wireframe.png?formato={fm}&v={pz['version']}")
            assert w.status_code == 200 and w.content[:8] == b"\x89PNG\r\n\x1a\n"
    tam = lambda fm: Image.open(io.BytesIO(c.get(f"/api/plan/{pid}/piezas/{pollo['id']}/wireframe.png?formato={fm}").content)).size   # noqa: E731
    assert tam("historia") == (1080, 1920) and tam("post") == (1080, 1080)
    # editar a mano (por ejemplo, agregar las marcas que se ven en los logos de la captura)
    r = c.put(f"/api/plan/{pid}/piezas/{pollo['id']}", json={"campos": {"descripcion": "En pollo fresco, congelado y apanado."}}, headers=H)
    assert r.status_code == 200 and r.json()["origen"] == "editado" and r.json()["copy"]["descripcion"] == "En pollo fresco, congelado y apanado."
    admin.put("/api/ia", json={"clave": ""}, headers=H)


def test_el_check_y_la_ppt_de_tarjeta(admin):
    j, m = _sembrar("jumbo"), _sembrar("metro")
    c = _usuario(admin, "tar4", {"tarjeta": ["generar"]})
    pid = c.post("/api/plan/tarjeta", json={"campana_id": j, "otra_id": m}, headers=H).json()["id"]
    assert c.get(f"/api/plan/{pid}/ppt").status_code == 409                                    # sin el check no hay PPT
    assert c.post(f"/api/plan/{pid}/aprobar", headers=H).status_code == 200                    # el plan ya está listo para revisar
    r = c.get(f"/api/plan/{pid}/ppt")
    assert r.status_code == 200 and "presentationml" in r.headers["content-type"] and "CENCOSUD" in r.headers["content-disposition"]
    textos, notas = _textos_pptx(r.content)
    todo = " ".join(textos)
    assert "OFERTAS FDS" in textos[0] and "18 AL 20" in textos[0] and "SEPTIEMBRE" in textos[0]
    i_jl, i_ml = (next(i for i, t in enumerate(textos) if t.startswith(f"LEGAL {x}") or f" LEGAL {x}" in t) for x in ("Jumbo", "Metro"))
    assert i_jl < i_ml and "DAVIbank pertenece a Davivienda Group" in textos[i_jl]
    assert "PORTADA" in todo and "OFERTAS JUMBO" in todo and "OFERTAS METRO" in todo
    assert todo.index("OFERTAS JUMBO") < todo.index("OFERTAS METRO")                           # Jumbo primero y Metro después, organizadas
    assert "Historias · 1080x1920" in todo and "Posts · 1080x1080" in todo
    assert "TEXTO PRINCIPAL" not in todo and "TÍTULOS" not in todo                             # nada de textos redactados
    assert textos[-1].strip().endswith("GRACIAS") or "GRACIAS" in textos[-1]
    assert any("Descripción debajo del producto: En pollo fresco y congelado" in n for n in notas)   # los textos de cada pieza, en las notas
    # solo historias: menos láminas
    solo = c.get(f"/api/plan/{pid}/ppt?formatos=historia")
    t2, _ = _textos_pptx(solo.content)
    assert len(t2) < len(textos) and "Posts · 1080x1080" not in " ".join(t2)
    # el texto de Tarjeta no entra a la memoria de ejemplos de la IA
    from backend.db.conexion import db
    with db() as cx:
        assert cx.execute("SELECT COUNT(*) FROM plan_aprobado WHERE tipo LIKE 'tarjeta%'").fetchone()[0] == 0
    # un cambio después del check lo quita
    time.sleep(0.05)
    pz = next(p for p in c.get(f"/api/plan/{pid}").json()["piezas"] if p["tipo"] == "tarjeta")
    c.put(f"/api/plan/{pid}/piezas/{pz['id']}", json={"campos": {"descripcion": "En lo que cambió después del check."}}, headers=H)
    assert c.get(f"/api/plan/{pid}/ppt").status_code == 409
    assert c.post(f"/api/plan/{pid}/aprobar", headers=H).status_code == 200
    assert "En lo que cambió después del check." in " ".join(_textos_pptx(c.get(f"/api/plan/{pid}/ppt").content)[1])
    # Jumbo sin Tarjeta no baja la PPT
    jumbo = _usuario(admin, "jum2", {"jumbo": ["plan_medios"]})
    assert jumbo.get(f"/api/plan/{pid}/ppt").status_code == 403


def test_una_sola_cadena_tambien_sirve(admin):
    m = _sembrar("metro")
    c = _usuario(admin, "tar5", {"tarjeta": ["generar"]})
    pid = c.post("/api/plan/tarjeta", json={"campana_id": m}, headers=H).json()["id"]
    assert c.post(f"/api/plan/{pid}/aprobar", headers=H).status_code == 200
    textos, _ = _textos_pptx(c.get(f"/api/plan/{pid}/ppt").content)
    todo = " ".join(textos)
    assert "OFERTAS METRO" in todo and "OFERTAS JUMBO" not in todo and "LEGAL Jumbo" not in todo and "LEGAL Metro" in todo


def test_el_excel_de_cada_generacion_sigue_bajando(admin):
    """La PPT no reemplaza al Excel de siempre: cada generación sigue exportando el suyo, por cadena, con la misma sesión de Tarjeta."""
    import openpyxl
    j, m = _sembrar("jumbo"), _sembrar("metro")
    c = _usuario(admin, "tar6", {"tarjeta": ["generar"]})
    pid = c.post("/api/plan/tarjeta", json={"campana_id": j, "otra_id": m}, headers=H).json()["id"]
    for gen, filas in ((j, 3), (m, 2)):
        r = c.post(f"/api/trabajos/{gen}/exportar", headers=H)
        assert r.status_code == 200, r.text
        d = c.get("/api/descargas/" + r.json()["archivo"])
        assert d.status_code == 200 and d.content[:4] == b"PK\x03\x04"
        ws = openpyxl.load_workbook(io.BytesIO(d.content)).worksheets[0]
        assert sum(1 for f in ws.iter_rows(min_row=2, values_only=True) if any(f)) >= filas
    assert c.post(f"/api/plan/{pid}/aprobar", headers=H).status_code == 200            # y la PPT sale igual, al mismo tiempo
    assert c.get(f"/api/plan/{pid}/ppt").status_code == 200
