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
    # el plan: portada, las de Jumbo, las de Metro y los textos complementarios
    r = c.post("/api/plan/tarjeta", json={"campana_id": m, "otra_id": j}, headers=H)
    assert r.status_code == 200, r.text
    d = r.json()
    assert d["cliente"] == "tarjeta" and d["biblia"] == "tarjeta" and d["estado"] == "limpio"
    assert [(p["tipo"], p["hoja"]) for p in d["piezas"]] == [("tarjeta_portada", "Portada")] + [("tarjeta", "Jumbo")] * 3 + [("tarjeta", "Metro")] * 2 + [("tarjeta_textos", "Textos complementarios")]
    assert [g["cadena"] for g in d["generaciones"]] == ["jumbo", "metro"]
    assert all(p["con_copy"] for p in d["piezas"]) and d["piezas"][1]["formatos"] == ["historia", "post"] and not d["piezas"][-1]["wireframe"]
    assert "tarjeta" not in d["tipos"]
    pid = d["id"]
    assert jumbo.get(f"/api/plan/{pid}").status_code == 403
    assert [p["id"] for p in c.get("/api/plan?cliente=tarjeta").json()] == [pid]
    # el Excel de las dinámicas es el de la generación, no el del plan
    assert c.get(f"/api/plan/{pid}/excel").status_code == 404 and c.post(f"/api/plan/{pid}/exportar", headers=H).status_code == 404


def test_sin_llave_los_textos_son_los_de_la_plataforma(admin):
    j, m = _sembrar("jumbo", sin_confirmar=1), _sembrar("metro")
    c = _usuario(admin, "tar2", {"tarjeta": ["generar"]})
    d = c.post("/api/plan/tarjeta", json={"campana_id": j, "otra_id": m}, headers=H).json()
    assert any("sin cruce o sin revisar" in a for a in d["avisos"])
    pid = d["id"]
    c.post(f"/api/plan/{pid}/generar", json={}, headers=H)
    assert _esperar(c, pid)["estado"] == "listo"
    d = c.get(f"/api/plan/{pid}").json()
    por = {p["tipo"]: p for p in reversed(d["piezas"])}
    assert all(p["estado"] == "listo" for p in d["piezas"])
    pollo = next(p for p in d["piezas"] if p["tipo"] == "tarjeta" and "pollo" in p["titulo"].lower())
    assert pollo["origen"] == "datos" and pollo["copy"]["porcentaje"] == "40%" and pollo["copy"]["descripcion"] == "En pollo fresco y congelado"
    assert pollo["alternativas"] == []                                  # sin llave, una sola opción
    assert d["piezas"][0]["copy"] == {"hasta": "Hasta 40%", "vigencia": "Válido del 18 al 20 de septiembre 2026"} and d["piezas"][0]["origen"] == "datos"
    assert por["tarjeta_textos"]["origen"] == "muestra" and "40% de descuento" in por["tarjeta_textos"]["copy"]["principal_1"]
    # pedir un cambio sin llave se explica
    r = c.post(f"/api/plan/{pid}/piezas/{pollo['id']}/regenerar", json={"indicacion": "más corto"}, headers=H)
    assert r.status_code == 502 and "llave" in r.json()["detail"]
    # bocetos: historia y post, con y sin captura; la portada también; los textos no tienen
    for pz in (pollo, d["piezas"][0]):
        for fm in ("historia", "post", "otro"):
            w = c.get(f"/api/plan/{pid}/piezas/{pz['id']}/wireframe.png?formato={fm}&v={pz['version']}")
            assert w.status_code == 200 and w.content[:8] == b"\x89PNG\r\n\x1a\n"
    tam = lambda fm: Image.open(io.BytesIO(c.get(f"/api/plan/{pid}/piezas/{pollo['id']}/wireframe.png?formato={fm}").content)).size   # noqa: E731
    assert tam("historia") == (1080, 1920) and tam("post") == (1080, 1080)
    assert c.get(f"/api/plan/{pid}/piezas/{por['tarjeta_textos']['id']}/wireframe.png").status_code == 404
    # editar el porcentaje o la descripción a mano
    r = c.put(f"/api/plan/{pid}/piezas/{pollo['id']}", json={"campos": {"descripcion": "En pollo fresco, congelado y apanado."}}, headers=H)
    assert r.status_code == 200 and r.json()["origen"] == "editado"


def test_la_ia_no_toca_la_descripcion_salvo_que_se_pida(admin, monkeypatch):
    admin.put("/api/ia", json={"clave": "sk-test-" + "t" * 40}, headers=H)
    ia = _ia_falsa(monkeypatch)
    j, m = _sembrar("jumbo"), _sembrar("metro")
    c = _usuario(admin, "tar3", {"tarjeta": ["generar"]})
    pid = c.post("/api/plan/tarjeta", json={"campana_id": j, "otra_id": m}, headers=H).json()["id"]
    op = f"/api/plan/{pid}/opciones"
    base = {"duracion_spot": 10, "duracion_cuna": 20}
    assert c.put(op, json={**base, "n_copys": {"tarjeta": 2, "tarjeta_textos": 2}, "campana": "Fin de semana de ahorro", "tono": "festivo"}, headers=H).status_code == 200
    c.post(f"/api/plan/{pid}/generar", json={}, headers=H)
    assert _esperar(c, pid)["estado"] == "listo"
    d = c.get(f"/api/plan/{pid}").json()
    din = [p for p in d["piezas"] if p["tipo"] == "tarjeta"]
    # con llave y todo, la descripción de cada dinámica es la columna «producto» tal cual (igual que la captura): la IA no la reescribe
    assert all(p["origen"] == "datos" and p["alternativas"] == [] for p in din)
    assert next(p for p in din if "pollo" in p["titulo"].lower())["copy"]["descripcion"] == "En pollo fresco y congelado"
    assert next(p for p in din if "granos" in p["titulo"].lower())["copy"]["descripcion"] == "Granos Diana y Maritza"
    assert all(p["copy"]["porcentaje"] for p in din)
    assert next(p for p in din if "pollo" in p["titulo"].lower())["copy"]["porcentaje"] == "40%"
    assert next(p for p in din if "toallas" in p["titulo"].lower())["copy"]["porcentaje"] == "PAGA 2 LLEVA 4"
    textos = next(p for p in d["piezas"] if p["tipo"] == "tarjeta_textos")
    assert textos["origen"] == "ia" and len(textos["alternativas"]) == 2 and textos["copy"]["titulo_3"].startswith("Texto titulo_3")
    prompts = " ".join(ia["prompts"])
    assert "DESCRIPCIÓN" not in prompts and "Alegre y festivo" in prompts and "Fin de semana de ahorro" in prompts      # los prompts son de los textos complementarios
    assert "máximo 125 caracteres" in prompts and "descuento_maximo_con_tarjeta_pct" in prompts
    sistemas = " ".join(ia["sistemas"])
    assert "Eres redactor publicitario de Tarjeta Cencosud" in sistemas and "redactor publicitario de Jumbo" not in sistemas
    # ajustar un solo texto con IA; la portada no usa IA
    p0 = din[0]
    r = c.post(f"/api/plan/{pid}/piezas/{p0['id']}/ajustar", json={"campo": "descripcion", "indicacion": "más corto"}, headers=H)
    assert r.status_code == 200 and r.json()["copy"]["descripcion"].startswith("Ajustado con") and r.json()["copy"]["porcentaje"] == p0["copy"]["porcentaje"]
    ultimo = ia["prompts"][-1]                       # a pedido de la persona sí entra la IA, y solo ve la columna «producto» y debe conservarla
    assert "Ajusta la DESCRIPCIÓN" in ultimo and "producto_de_la_matriz" in ultimo and "conserva exactamente" in ultimo
    portada = d["piezas"][0]
    assert portada["ia"] is False
    r = c.post(f"/api/plan/{pid}/piezas/{portada['id']}/ajustar", json={"campo": "hasta", "indicacion": "más corto"}, headers=H)
    assert r.status_code == 502 and "no con IA" in r.json()["detail"]
    admin.put("/api/ia", json={"clave": ""}, headers=H)


def test_el_check_y_la_ppt_de_tarjeta(admin):
    j, m = _sembrar("jumbo"), _sembrar("metro")
    c = _usuario(admin, "tar4", {"tarjeta": ["generar"]})
    pid = c.post("/api/plan/tarjeta", json={"campana_id": j, "otra_id": m}, headers=H).json()["id"]
    c.put(f"/api/plan/{pid}/opciones", json={"duracion_spot": 10, "duracion_cuna": 20, "campana": "Ofertas del fin de semana"}, headers=H)
    assert c.post(f"/api/plan/{pid}/aprobar", headers=H).status_code == 409
    assert c.get(f"/api/plan/{pid}/ppt").status_code == 409
    c.post(f"/api/plan/{pid}/generar", json={}, headers=H)
    assert _esperar(c, pid)["estado"] == "listo"
    assert c.post(f"/api/plan/{pid}/aprobar", headers=H).status_code == 200
    r = c.get(f"/api/plan/{pid}/ppt")
    assert r.status_code == 200 and "presentationml" in r.headers["content-type"] and "CENCOSUD" in r.headers["content-disposition"]
    textos, notas = _textos_pptx(r.content)
    todo = " ".join(textos)
    assert "OFERTAS FDS" in textos[0] and "18 AL 20" in textos[0] and "SEPTIEMBRE" in textos[0] and "Ofertas del fin de semana" in textos[0]
    i_jl, i_ml = (next(i for i, t in enumerate(textos) if t.startswith(f"LEGAL {x}") or f" LEGAL {x}" in t) for x in ("Jumbo", "Metro"))
    assert i_jl < i_ml and "DAVIbank pertenece a Davivienda Group" in textos[i_jl]
    assert "PORTADA" in todo and "OFERTAS JUMBO" in todo and "OFERTAS METRO" in todo
    assert todo.index("OFERTAS JUMBO") < todo.index("OFERTAS METRO")                           # Jumbo primero y Metro después, organizadas
    assert "Historias · 1080x1920" in todo and "Posts · 1080x1080" in todo
    assert "TEXTO PRINCIPAL MÁX 125 CARACTERES" in todo and "3 TÍTULOS MÁX 40 CARACTERES" in todo and "5 DESCRIPCIONES MÁX 90 CARACTERES" in todo
    assert textos[-1].strip().endswith("GRACIAS") or "GRACIAS" in textos[-1]
    assert any("Descripción debajo del producto: En pollo fresco y congelado" in n for n in notas)   # los textos de cada pieza, en las notas
    # solo historias: menos láminas
    solo = c.get(f"/api/plan/{pid}/ppt?formatos=historia")
    t2, _ = _textos_pptx(solo.content)
    assert len(t2) < len(textos) and "Posts · 1080x1080" not in " ".join(t2)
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
    c.post(f"/api/plan/{pid}/generar", json={}, headers=H)
    assert _esperar(c, pid)["estado"] == "listo"
    assert c.post(f"/api/plan/{pid}/aprobar", headers=H).status_code == 200
    textos, _ = _textos_pptx(c.get(f"/api/plan/{pid}/ppt").content)
    todo = " ".join(textos)
    assert "OFERTAS METRO" in todo and "OFERTAS JUMBO" not in todo and "LEGAL Jumbo" not in todo and "LEGAL Metro" in todo


def test_el_texto_base_no_levanta_avisos_de_cifras():
    """El año sale de la nomenclatura y los días, de la vigencia: no son cifras inventadas. Un 55% que no está en la matriz sí se marca."""
    f = {**MATRICES["jumbo"][0], "biblia": "tarjeta", "cadena": "jumbo"}
    assert IA.validar("tarjeta", PT.base_dinamica(f), [[f]], {}) == []
    assert IA.validar("tarjeta", {**PT.base_dinamica(f), "descripcion": "En pollo con 55% de ahorro"}, [[f]], {})


def test_la_ia_solo_ve_la_columna_producto_de_la_matriz():
    """Los textos se apoyan solo en «producto»: la descripción del folleto, las observaciones, las unidades y los legales no entran al prompt."""
    f = {**MATRICES["jumbo"][1], "legales": "LEGAL SECRETO", "biblia": "tarjeta", "cadena": "jumbo"}
    d = PT.datos_ia([f])
    txt = json.dumps(d, ensure_ascii=False)
    assert d["producto_de_la_matriz"] == "Granos Diana y Maritza" and d["descuento_tarjeta_cencosud_pct"] == 40
    for fuera in ("2DA", "COMBINALO", "LEGAL SECRETO", "unidades", "2.000"):
        assert fuera not in txt, fuera
