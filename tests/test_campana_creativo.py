"""Campaña de Tarjeta (Jumbo y Metro juntas) y el trabajo del Equipo Creativo: permisos, el look de fondo y la PPT con look.
Siembra generaciones sintéticas en una base temporal. Corre aparte de las demás (comparten variable de entorno):
  .venv/bin/python -m pytest tests/test_campana_creativo.py"""
import io
import json
import time

import pytest
from PIL import Image

import test_ppt_tarjeta as T            # fija TARJETA_DATA a una carpeta temporal y trae la siembra de generaciones
from backend.db.conexion import db

H = T.H


@pytest.fixture(scope="module")
def admin():
    from fastapi.testclient import TestClient
    from backend.main import app
    with TestClient(app):
        pass
    tmp = next(l.split(":", 1)[1].strip() for l in (T.Path(T.TMP) / "ADMIN-INICIAL.txt").read_text().splitlines() if l.startswith("Contraseña"))
    return T.entrar("admin", tmp)


def _foto(color, tam=(1600, 900), formato="PNG") -> bytes:
    b = io.BytesIO()
    Image.new("RGB", tam, color).save(b, formato)
    return b.getvalue()


def _pdf(colores) -> bytes:
    import pymupdf
    doc = pymupdf.open()
    for col in colores:
        pag = doc.new_page(width=960, height=540)
        pag.draw_rect(pag.rect, color=None, fill=col)
    return doc.tobytes()


def _plan_aprobado(admin, nombre):
    j, m = T._sembrar("jumbo"), T._sembrar("metro")
    cuentas = T._usuario(admin, nombre, {"tarjeta": ["generar"]})
    pid = cuentas.post("/api/plan/tarjeta", json={"campana_id": j, "otra_id": m}, headers=H).json()["id"]
    assert cuentas.post(f"/api/plan/{pid}/aprobar", headers=H).status_code == 200
    return cuentas, pid, j, m


def test_la_campana_junta_jumbo_y_metro(admin):
    cuentas = T._usuario(admin, "cam1", {"tarjeta": ["generar"]})
    r = cuentas.post("/api/campanas", headers=H)
    assert r.status_code == 200 and r.json()["jumbo_id"] and r.json()["metro_id"] and r.json()["jumbo_id"] != r.json()["metro_id"]
    gid, jid, mid = r.json()["id"], r.json()["jumbo_id"], r.json()["metro_id"]
    assert cuentas.post("/api/campanas").status_code == 403                                   # sin la cabecera anti-CSRF
    d = cuentas.get(f"/api/campanas/{gid}").json()
    assert d["jumbo"]["estado"] == "borrador" and d["metro"]["estado"] == "borrador" and d["ppt"] == []
    # cada cadena es una generación de siempre: se sube y se exporta por separado
    assert cuentas.get(f"/api/trabajos/{jid}").json()["cadena"] == "jumbo" and cuentas.get(f"/api/trabajos/{mid}").json()["cadena"] == "metro"
    assert gid in [g["id"] for g in cuentas.get("/api/campanas").json()]
    assert cuentas.get("/api/campanas/99999").status_code == 404
    # permisos: Jumbo y Creativo no arman campañas de Cuentas
    assert T._usuario(admin, "cam2", {"jumbo": ["plan_medios"]}).post("/api/campanas", headers=H).status_code == 403
    assert T._usuario(admin, "cam3", {"tarjeta": ["creativo"]}).get("/api/campanas").status_code == 403


def test_la_campana_encuentra_su_ppt(admin):
    cuentas = T._usuario(admin, "cam4", {"tarjeta": ["generar"]})
    j, m = T._sembrar("jumbo"), T._sembrar("metro")
    with db() as c:
        uid = c.execute("SELECT id FROM usuario WHERE usuario='cam4'").fetchone()["id"]
        gid = c.execute("INSERT INTO campana_grupo(nombre,creada_por,creada_en,jumbo_id,metro_id) VALUES('Campaña',?,?,?,?)", (uid, time.time(), j, m)).lastrowid
    assert cuentas.get(f"/api/campanas/{gid}").json()["ppt"] == []
    pid = cuentas.post("/api/plan/tarjeta", json={"campana_id": j, "otra_id": m}, headers=H).json()["id"]
    ppt = cuentas.get(f"/api/campanas/{gid}").json()["ppt"]
    assert [p["id"] for p in ppt] == [pid] and ppt[0]["exacto"] is True and ppt[0]["aprobado"] is False
    assert cuentas.get("/api/plan?cliente=tarjeta").json()[0]["generaciones"] == [j, m]


def test_creativo_ve_solo_lo_aprobado_y_pone_el_look(admin):
    cuentas, pid, j, m = _plan_aprobado(admin, "cue1")
    sin_check = cuentas.post("/api/plan/tarjeta", json={"campana_id": T._sembrar("metro")}, headers=H).json()["id"]
    cre = T._usuario(admin, "cre1", {"tarjeta": ["creativo"]})
    # permisos: solo ve lo de Creativo
    assert cre.get("/api/plan?cliente=tarjeta").status_code == 403 and cre.get(f"/api/plan/{pid}").status_code == 403
    assert cuentas.get("/api/creativo").status_code == 403
    lista = cre.get("/api/creativo").json()
    assert pid in [p["id"] for p in lista] and sin_check not in [p["id"] for p in lista]       # solo las que Cuentas ya aprobó
    d = cre.get(f"/api/creativo/{pid}").json()
    assert d["dinamicas"] == 5 and d["look"] is None and d["aprobado"]["vigente"] is True
    # sin look no hay PPT con look; la de Cuentas sí se puede bajar tal cual
    assert cre.get(f"/api/creativo/{pid}/ppt").status_code == 409
    base = cre.get(f"/api/creativo/{pid}/ppt?con_look=0")
    assert base.status_code == 200 and "CON%20LOOK" not in base.headers["content-disposition"]
    # el look: dos imágenes, la primera es la portada y la segunda el interior
    portada, interior = _foto((10, 30, 120)), _foto((200, 60, 20))
    r = cre.post(f"/api/creativo/{pid}/look", files=[("archivos", ("portada.png", portada, "image/png")), ("archivos", ("interior.jpg", interior, "image/jpeg"))], headers=H)
    assert r.status_code == 200 and r.json()["look"]["nombres"] == ["portada.png", "interior.jpg"] and r.json()["look"]["por"]
    for cual in ("portada", "interior"):
        im = cre.get(f"/api/creativo/{pid}/look/{cual}")
        assert im.status_code == 200 and Image.open(io.BytesIO(im.content)).size[0] <= 720
    assert cre.get(f"/api/creativo/{pid}/look/otro").status_code == 404
    # la PPT con look: el fondo de cada lámina es el de Creativo y lo demás queda adelante
    from pptx import Presentation
    r = cre.get(f"/api/creativo/{pid}/ppt")
    assert r.status_code == 200 and "CON%20LOOK" in r.headers["content-disposition"]
    prs = Presentation(io.BytesIO(r.content))
    colores = []
    for sl in prs.slides:
        fondo = sl.shapes[0]
        assert fondo.shape_type == 13 and fondo.left == 0 and fondo.top == 0 and fondo.width == prs.slide_width      # el fondo va primero: todo lo demás queda adelante
        with Image.open(io.BytesIO(fondo.image.blob)) as im:
            colores.append(im.convert("RGB").getpixel((100, 100)))
    assert colores[0][2] > 100 and colores[0][0] < 60                                       # la portada lleva el primer fondo
    assert all(c[0] > 150 and c[2] < 80 for c in colores[1:-1])                              # las del medio, el segundo
    assert colores[-1] == colores[0]                                                         # y el cierre vuelve a la portada, como en la PPT del equipo
    assert len(prs.slides) >= 8 and any(sh.has_text_frame and "OFERTAS FDS" in sh.text_frame.text for sh in prs.slides[0].shapes)
    # el texto que va directo sobre el fondo se lee: blanco sobre la portada oscura
    mes = next(r for sh in prs.slides[0].shapes if sh.has_text_frame for p in sh.text_frame.paragraphs for r in p.runs if r.text == "SEPTIEMBRE")
    assert str(mes.font.color.rgb) == "FFFFFF"
    # un solo archivo sirve para todas las láminas; un PDF aporta una página por fondo
    r = cre.post(f"/api/creativo/{pid}/look", files=[("archivos", ("unico.png", portada, "image/png"))], headers=H)
    assert r.status_code == 200
    r = cre.post(f"/api/creativo/{pid}/look", files=[("archivos", ("look.pdf", _pdf([(0.1, 0.5, 0.2), (0.9, 0.9, 0.1)]), "application/pdf"))], headers=H)
    assert r.status_code == 200 and r.json()["look"]["nombres"] == ["look.pdf"]
    a, b = (Image.open(io.BytesIO(cre.get(f"/api/creativo/{pid}/look/{k}").content)).convert("RGB").getpixel((50, 50)) for k in ("portada", "interior"))
    assert a[1] > 100 and a[0] < 80 and b[0] > 200 and b[1] > 200 and b[2] < 80
    # una PPT también sirve: se toma la imagen de fondo de sus dos primeras láminas
    pptx = cre.get(f"/api/creativo/{pid}/ppt").content
    r = cre.post(f"/api/creativo/{pid}/look", files=[("archivos", ("look.pptx", pptx, "application/octet-stream"))], headers=H)
    assert r.status_code == 200
    # lo que no es un fondo se rechaza con una explicación
    for nombre, cont in (("notas.txt", b"hola"), ("roto.png", b"no soy una imagen"), ("roto.pdf", b"%PDF-no")):
        r = cre.post(f"/api/creativo/{pid}/look", files=[("archivos", (nombre, cont, "application/octet-stream"))], headers=H)
        assert r.status_code == 422 and r.json()["detail"], nombre
    assert cre.post(f"/api/creativo/{pid}/look", files=[("archivos", (f"{i}.png", portada, "image/png")) for i in range(5)], headers=H).status_code == 422
    assert cre.post(f"/api/creativo/{pid}/look", files=[("archivos", ("x.png", portada, "image/png"))]).status_code == 403          # sin la cabecera anti-CSRF
    # quitar el look
    r = cre.delete(f"/api/creativo/{pid}/look", headers=H)
    assert r.status_code == 200 and r.json()["look"] is None
    assert cre.get(f"/api/creativo/{pid}/ppt").status_code == 409 and cre.get(f"/api/creativo/{pid}/look/portada").status_code == 404


def test_si_cuentas_cambia_algo_creativo_espera_el_check(admin):
    cuentas, pid, j, m = _plan_aprobado(admin, "cue2")
    cre = T._usuario(admin, "cre2", {"tarjeta": ["creativo"]})
    assert cre.post(f"/api/creativo/{pid}/look", files=[("archivos", ("a.png", _foto((9, 9, 9)), "image/png"))], headers=H).status_code == 200
    assert cre.get(f"/api/creativo/{pid}/ppt").status_code == 200
    time.sleep(0.05)
    pz = next(p for p in cuentas.get(f"/api/plan/{pid}").json()["piezas"] if p["tipo"] == "tarjeta")
    cuentas.put(f"/api/plan/{pid}/piezas/{pz['id']}", json={"campos": {"descripcion": "Algo distinto."}}, headers=H)
    r = cre.get(f"/api/creativo/{pid}/ppt")
    assert r.status_code == 409 and "check" in r.json()["detail"]                        # Creativo no baja una PPT que Cuentas cambió sin volver a aprobar
    assert cre.get(f"/api/creativo/{pid}").json()["aprobado"]["vigente"] is False
    cuentas.post(f"/api/plan/{pid}/aprobar", headers=H)
    r = cre.get(f"/api/creativo/{pid}/ppt")
    assert r.status_code == 200 and any("Algo distinto." in n for n in [sl.notes_slide.notes_text_frame.text for sl in __import__("pptx").Presentation(io.BytesIO(r.content)).slides if sl.has_notes_slide])


def test_el_look_solo_es_de_tarjeta(admin):
    """Un plan de Jumbo (plan de medios) no se ve ni se viste desde Creativo."""
    cre = T._usuario(admin, "cre3", {"tarjeta": ["creativo"]})
    with db() as c:
        uid = c.execute("SELECT id FROM usuario WHERE usuario='cre3'").fetchone()["id"]
        pid = c.execute("INSERT INTO plan(cliente,nombre,ruta,creado_por,creado_en,meta) VALUES('jumbo','Plan de Jumbo','',?,?,?)",
                        (uid, time.time(), json.dumps({"aprobado": {"por": "x", "en": time.time()}}))).lastrowid
    assert cre.get(f"/api/creativo/{pid}").status_code == 404
    assert pid not in [p["id"] for p in cre.get("/api/creativo").json()]
    assert cre.post(f"/api/creativo/{pid}/look", files=[("archivos", ("a.png", _foto((1, 1, 1)), "image/png"))], headers=H).status_code == 404
    assert cre.get("/api/creativo/999999").status_code == 404
