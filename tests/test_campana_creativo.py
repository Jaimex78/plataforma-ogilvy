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


def _pixel(datos: bytes, x: int, y: int):
    with Image.open(io.BytesIO(datos)) as im:
        return im.convert("RGB").getpixel((x, y))


def _domina(px, canal: int) -> bool:
    """¿El color es sobre todo de ese canal (0 rojo, 1 verde, 2 azul)? El degradado oscuro de la caja cambia el brillo, no el tono."""
    otros = max(v for i, v in enumerate(px) if i != canal)
    return px[canal] > 40 and px[canal] > 1.8 * otros


def _cajas_de_la_ppt(datos: bytes):
    """Las imágenes de historia (9:16) de la PPT, en orden."""
    from pptx import Presentation
    out = []
    for sl in Presentation(io.BytesIO(datos)).slides:
        for sh in sl.shapes:
            if sh.shape_type == 13 and abs(sh.width / sh.height - 9 / 16) < 0.02:
                out.append(sh.image.blob)
    return out


def test_creativo_ve_solo_lo_aprobado_y_pone_el_fondo_de_las_cajas(admin):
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
    assert [z["tipo"] for z in d["piezas"]] == ["tarjeta_portada"] + ["tarjeta"] * 5 and all(z["propio"] is None for z in d["piezas"])
    assert [(g["cadena"], g["dinamicas"]) for g in d["generaciones"]] == [("jumbo", 3), ("metro", 2)] and all(g["id"] for g in d["generaciones"])
    dins = [z for z in d["piezas"] if z["tipo"] == "tarjeta"]
    # sin fondo no hay PPT con look; la de Cuentas sí se puede bajar tal cual
    assert cre.get(f"/api/creativo/{pid}/ppt").status_code == 409
    base = cre.get(f"/api/creativo/{pid}/ppt?con_look=0")
    assert base.status_code == 200 and "CON%20LOOK" not in base.headers["content-disposition"]
    # el fondo de las cajas: una vertical para la historia y una cuadrada para el post
    azul, naranja = (10, 30, 120), (220, 90, 20)
    historia, post = _foto(azul, (900, 1600)), _foto(naranja, (1200, 1200))
    r = cre.post(f"/api/creativo/{pid}/look", files=[("archivos", ("historia.png", historia, "image/png")), ("archivos", ("post.jpg", post, "image/jpeg"))], headers=H)
    assert r.status_code == 200 and r.json()["look"]["nombres"] == ["historia.png", "post.jpg"] and r.json()["look"]["por"]
    for cual, esperado in (("historia", azul), ("post", naranja)):
        im = cre.get(f"/api/creativo/{pid}/look/{cual}")
        assert im.status_code == 200 and Image.open(io.BytesIO(im.content)).size[0] <= 360
        assert all(abs(a - b) < 14 for a, b in zip(_pixel(im.content, 20, 20), esperado))
    assert cre.get(f"/api/creativo/{pid}/look/otro").status_code == 404
    # la caja de cada dinámica con el fondo puesto (Creativo) y sin él (Cuentas, en grises)
    z = dins[0]["id"]
    con = cre.get(f"/api/creativo/{pid}/piezas/{z}/wireframe.png?formato=historia")
    assert con.status_code == 200 and Image.open(io.BytesIO(con.content)).size == (1080, 1920)
    assert _domina(_pixel(con.content, 1050, 300), 2)                                          # el fondo se ve donde no hay elementos
    sin = cuentas.get(f"/api/plan/{pid}/piezas/{z}/wireframe.png?formato=historia")
    assert _pixel(sin.content, 1050, 300) == (228, 231, 235)                                   # Cuentas sigue viendo el boceto en grises
    chica = cre.get(f"/api/creativo/{pid}/piezas/{z}/wireframe.png?formato=historia&ancho=320")
    assert chica.status_code == 200 and chica.headers["content-type"] == "image/jpeg" and Image.open(io.BytesIO(chica.content)).size == (320, 569)
    cp = cre.get(f"/api/creativo/{pid}/piezas/{z}/wireframe.png?formato=post")
    assert Image.open(io.BytesIO(cp.content)).size == (1080, 1080) and _domina(_pixel(cp.content, 1000, 400), 0)
    # la PPT con look: cada caja lleva el fondo y la PPT en sí conserva sus láminas
    r = cre.get(f"/api/creativo/{pid}/ppt")
    assert r.status_code == 200 and "CON%20LOOK" in r.headers["content-disposition"]
    cajas = _cajas_de_la_ppt(r.content)
    assert len(cajas) >= 6 and all(_domina(_pixel(c, int(Image.open(io.BytesIO(c)).width * 0.95), 60), 2) for c in cajas)
    sin_look = _cajas_de_la_ppt(base.content)
    assert all(_pixel(c, int(Image.open(io.BytesIO(c)).width * 0.95), 60)[2] > 200 for c in sin_look)       # grises sin look
    from pptx import Presentation
    assert len(Presentation(io.BytesIO(r.content)).slides) == len(Presentation(io.BytesIO(base.content)).slides)
    # una dinámica con otro fondo: el suyo manda sobre el general
    r = cre.post(f"/api/creativo/{pid}/piezas/{z}/look", files={"archivo": ("cocina.png", _foto((20, 120, 40), (1500, 900)), "image/png")}, headers=H)
    assert r.status_code == 200 and next(x for x in r.json()["piezas"] if x["id"] == z)["propio"]["nombre"] == "cocina.png"
    assert sum(1 for x in r.json()["piezas"] if x["propio"]) == 1
    propia = cre.get(f"/api/creativo/{pid}/piezas/{z}/wireframe.png?formato=historia").content
    otra = cre.get(f"/api/creativo/{pid}/piezas/{dins[1]['id']}/wireframe.png?formato=historia").content
    assert _domina(_pixel(propia, 1050, 300), 1) and _domina(_pixel(otra, 1050, 300), 2)
    verdes = [c for c in _cajas_de_la_ppt(cre.get(f"/api/creativo/{pid}/ppt").content) if _domina(_pixel(c, int(Image.open(io.BytesIO(c)).width * 0.95), 60), 1)]
    assert len(verdes) == 1
    assert cre.post(f"/api/creativo/{pid}/piezas/999999/look", files={"archivo": ("x.png", azul and historia, "image/png")}, headers=H).status_code == 404
    # lo que no es un fondo se rechaza con una explicación
    for nombre, cont in (("notas.txt", b"hola"), ("roto.png", b"no soy una imagen"), ("look.pdf", b"%PDF-1.4")):
        r = cre.post(f"/api/creativo/{pid}/look", files=[("archivos", (nombre, cont, "application/octet-stream"))], headers=H)
        assert r.status_code == 422 and r.json()["detail"], nombre
    assert cre.post(f"/api/creativo/{pid}/look", files=[("archivos", (f"{i}.png", post, "image/png")) for i in range(3)], headers=H).status_code == 422
    assert cre.post(f"/api/creativo/{pid}/look", files=[("archivos", ("x.png", post, "image/png"))]).status_code == 403          # sin la cabecera anti-CSRF
    # un solo archivo sirve para las dos cajas
    assert cre.post(f"/api/creativo/{pid}/look", files=[("archivos", ("unico.png", historia, "image/png"))], headers=H).status_code == 200
    assert _pixel(cre.get(f"/api/creativo/{pid}/look/post").content, 20, 20)[2] > 90
    # quitar: primero el de la dinámica y luego el general
    assert cre.delete(f"/api/creativo/{pid}/piezas/{z}/look", headers=H).json()["piezas"][1]["propio"] is None
    r = cre.delete(f"/api/creativo/{pid}/look", headers=H)
    assert r.status_code == 200 and r.json()["look"] is None
    assert cre.get(f"/api/creativo/{pid}/ppt").status_code == 409 and cre.get(f"/api/creativo/{pid}/look/historia").status_code == 404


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


def test_enlace_json_para_illustrator(admin):
    """Cada cadena tiene un enlace .json con los datos del Excel: público (Illustrator no inicia sesión) pero imposible de adivinar."""
    from fastapi.testclient import TestClient
    from backend.main import app
    j, m = T._sembrar("jumbo"), T._sembrar("metro")
    cuentas = T._usuario(admin, "enl1", {"tarjeta": ["generar"]})
    cre = T._usuario(admin, "enl2", {"tarjeta": ["creativo"]})
    assert cuentas.get(f"/api/trabajos/{j}/enlace").json() == {"existe": False, "ruta": None, "creado_en": None, "cadena": "jumbo"}
    r = cuentas.post(f"/api/trabajos/{j}/enlace", headers=H)
    assert r.status_code == 200 and r.json()["existe"] and r.json()["ruta"].startswith("/matriz/") and r.json()["ruta"].endswith("/jumbo.json")
    ruta = r.json()["ruta"]
    assert len(ruta.split("/")[2]) >= 30                                                        # el código no se adivina
    assert cuentas.post(f"/api/trabajos/{j}/enlace", headers=H).json()["ruta"] == ruta          # pedirlo otra vez devuelve el mismo
    # lo lee quien no tiene sesión, como Illustrator
    anonimo = TestClient(app)
    d = anonimo.get(ruta)
    assert d.status_code == 200 and d.headers["access-control-allow-origin"] == "*" and "no-store" in d.headers["cache-control"]
    datos = d.json()
    assert datos["cadena"] == "jumbo" and datos["total"] == 3 and len(datos["dinamicas"]) == 3
    primera = next(x for x in datos["dinamicas"] if "pollo" in x["producto"].lower())
    assert primera["nomenclatura"].startswith("FAJ-MIJ-260831") and float(primera["tmc_dto"]) == 40 and primera["captura"]
    assert primera["pieza"] == {"porcentaje": "40%", "descripcion": "En pollo fresco y congelado", "combinalos": "", "vigencia": "Válido del 18 al 20 de septiembre 2026"}
    assert "captura" in primera and "descripcion_folleto" in primera                          # las columnas del Excel, con los mismos nombres
    # Metro tiene el suyo; el de una cadena no abre el de la otra
    rm = cuentas.post(f"/api/trabajos/{m}/enlace", headers=H).json()["ruta"]
    assert rm != ruta and anonimo.get(rm).json()["cadena"] == "metro" and anonimo.get(rm).json()["total"] == 2
    # direcciones que no sirven
    assert anonimo.get("/matriz/no-existe/jumbo.json").status_code == 404
    assert anonimo.get(ruta.replace(".json", ".txt")).status_code == 404
    assert anonimo.get(ruta.rsplit("/", 1)[0] + "/otro.json").status_code == 200              # el nombre es solo de adorno: manda el código
    # Creativo lo ve y lo crea, pero renovarlo es de Cuentas
    assert cre.get(f"/api/trabajos/{j}/enlace").json()["ruta"] == ruta
    assert cre.post(f"/api/trabajos/{j}/enlace", json={"renovar": True}, headers=H).status_code == 403
    assert T._usuario(admin, "enl3", {"jumbo": ["plan_medios"]}).get(f"/api/trabajos/{j}/enlace").status_code == 403
    assert cuentas.post(f"/api/trabajos/{j}/enlace").status_code == 403                         # sin la cabecera anti-CSRF
    # renovar: el anterior deja de servir
    nueva = cuentas.post(f"/api/trabajos/{j}/enlace", json={"renovar": True}, headers=H).json()["ruta"]
    assert nueva != ruta and anonimo.get(ruta).status_code == 404 and anonimo.get(nueva).status_code == 200
    # quitar
    assert cre.delete(f"/api/trabajos/{j}/enlace", headers=H).status_code == 403
    assert cuentas.delete(f"/api/trabajos/{j}/enlace", headers=H).status_code == 200
    assert anonimo.get(nueva).status_code == 404 and cuentas.get(f"/api/trabajos/{j}/enlace").json()["existe"] is False
    assert cuentas.post("/api/trabajos/999999/enlace", headers=H).status_code == 404


def test_las_cajas_se_dibujan_una_vez_y_de_a_una(admin, monkeypatch):
    """El servidor tiene un solo núcleo: cada caja se dibuja una vez, de a una, y se guarda. Las vistas y la PPT salen de ahí."""
    import threading
    from backend.core import plan_servicio as PS, plan_wire_tarjeta as WT
    cuentas, pid, j, m = _plan_aprobado(admin, "cue5")
    cre = T._usuario(admin, "cre5", {"tarjeta": ["creativo"]})
    llamadas = {"n": 0, "ahora": 0, "max": 0}
    lock = threading.Lock()
    orig_d, orig_p = WT.dinamica_img, WT.portada_img

    def vigilado(orig):
        def f(*a, **k):
            with lock:
                llamadas["n"] += 1
                llamadas["ahora"] += 1
                llamadas["max"] = max(llamadas["max"], llamadas["ahora"])
            time.sleep(0.03)
            try:
                return orig(*a, **k)
            finally:
                with lock:
                    llamadas["ahora"] -= 1
        return f
    monkeypatch.setattr(WT, "dinamica_img", vigilado(orig_d))
    monkeypatch.setattr(WT, "portada_img", vigilado(orig_p))
    # la PPT de Cuentas dibuja las cajas una vez (6 piezas x 2 formatos) y la segunda vez sale de la caché
    assert cuentas.get(f"/api/plan/{pid}/ppt").status_code == 200
    assert llamadas["n"] == 12
    assert cuentas.get(f"/api/plan/{pid}/ppt").status_code == 200 and llamadas["n"] == 12
    assert len(list((T.Path(T.TMP) / "uploads" / "plan-tarjeta" / str(pid) / "cache").glob("*.jpg"))) == 12
    # subir el fondo deja las cajas con look dibujándose en segundo plano, de a una, y dice cómo van
    r = cre.post(f"/api/creativo/{pid}/look", files=[("archivos", ("a.png", _foto((10, 30, 120)), "image/png"))], headers=H)
    assert r.status_code == 200 and r.json()["cajas"]["total"] == 12
    t0 = time.time()
    while time.time() - t0 < 20:
        c = cre.get(f"/api/creativo/{pid}").json()["cajas"]
        if c["listo"]:
            break
        time.sleep(0.1)
    assert c["listo"] and c["hechas"] == 12
    n = llamadas["n"]
    assert n == 24 and llamadas["max"] == 1                       # 12 nuevas con el fondo; nunca dos dibujos a la vez
    # con todo preparado, ni la vista previa ni la PPT con look vuelven a dibujar
    z = next(p for p in cre.get(f"/api/creativo/{pid}").json()["piezas"] if p["tipo"] == "tarjeta")["id"]
    chica = cre.get(f"/api/creativo/{pid}/piezas/{z}/wireframe.png?formato=historia&ancho=300")
    assert chica.status_code == 200 and chica.headers["content-type"] == "image/jpeg" and Image.open(io.BytesIO(chica.content)).width == 300
    assert cre.get(f"/api/creativo/{pid}/ppt").status_code == 200 and llamadas["n"] == n
    # varias peticiones a la vez no se pisan: una sola caja nueva se dibuja una vez
    pz = next(p for p in cuentas.get(f"/api/plan/{pid}").json()["piezas"] if p["tipo"] == "tarjeta")
    time.sleep(0.05)
    cuentas.put(f"/api/plan/{pid}/piezas/{pz['id']}", json={"campos": {"descripcion": "Texto nuevo."}}, headers=H)
    hilos = [threading.Thread(target=lambda: cre.get(f"/api/creativo/{pid}/piezas/{pz['id']}/wireframe.png?formato=historia&ancho=200")) for _ in range(6)]
    [h.start() for h in hilos]
    [h.join() for h in hilos]
    assert llamadas["n"] == n + 1 and llamadas["max"] == 1
    # la caché no crece sin límite: lo que ya no corresponde a ningún texto ni fondo se borra al preparar
    cre.delete(f"/api/creativo/{pid}/look", headers=H)
    t0 = time.time()
    while time.time() - t0 < 20 and PS._calentando.get(pid):
        time.sleep(0.1)
    assert len(list((T.Path(T.TMP) / "uploads" / "plan-tarjeta" / str(pid) / "cache").glob("*.jpg"))) <= 12 + 12 + 2


def _piezas_por_nom(cre, pid):
    d = cre.get(f"/api/creativo/{pid}").json()
    return d, {z["nomenclatura"]: z for z in d["piezas"] if z["tipo"] == "tarjeta"}, next(z for z in d["piezas"] if z["tipo"] == "tarjeta_portada")


def _laminas(datos: bytes):
    """[(texto de la lámina, [colores de las imágenes que no son el fondo], texto de las notas)]"""
    from pptx import Presentation
    out = []
    for sl in Presentation(io.BytesIO(datos)).slides:
        texto = " ".join(sh.text_frame.text for sh in sl.shapes if sh.has_text_frame)
        fotos = [sh for sh in sl.shapes if sh.shape_type == 13][1:]                       # la primera es el fondo de la lámina
        cols = [_pixel(sh.image.blob, sh.image.size[0] // 2, sh.image.size[1] // 2) for sh in sorted(fotos, key=lambda x: x.left)]
        notas = sl.notes_slide.notes_text_frame.text if sl.has_notes_slide else ""
        out.append((texto, cols, notas))
    return out


def _es(px, rojo=0, verde=0, azul=0):
    return all(abs(a - b) < 25 for a, b in zip(px, (rojo, verde, azul)))


def test_creativo_sube_los_png_finales_y_arma_la_ppt_del_cliente(admin):
    cuentas, pid, j, m = _plan_aprobado(admin, "cue6")
    cre = T._usuario(admin, "cre6", {"tarjeta": ["creativo"]})
    d, por, portada = _piezas_por_nom(cre, pid)
    nom = {k.split("-")[-1] + ("J" if k.startswith("FAJ") else "M"): v for k, v in por.items()}       # 066J, 024J, 074J, 057M, 013M
    assert set(nom) == {"066J", "024J", "074J", "057M", "013M"} and d["armado"]["por_lamina"] == 3
    assert cre.get(f"/api/creativo/{pid}/ppt-cliente").status_code == 409                            # sin arte no hay PPT
    rojo, verde, azul, amarillo, gris = (220, 20, 20), (20, 200, 40), (20, 40, 220), (230, 220, 10), (120, 120, 120)
    envio = [("FAJ-MIJ-260831-066_historia.png", _foto(rojo, (1080, 1920))), ("FAJ-MIJ-260831-066_post.png", _foto(azul, (1080, 1080))),
             ("FAJ-MIJ-260831-024.png", _foto(verde, (900, 1600))), ("OTR-MIM-260831-057 post.jpg", _foto(azul, (1200, 1200), "JPEG")),
             ("portada-historia.png", _foto(gris, (1080, 1920))), ("desconocido.png", _foto(rojo, (1080, 1920))),
             ("FAJ-MIJ-260831-074.png", _foto(amarillo, (1000, 600))), ("notas.txt", b"hola")]
    r = cre.post(f"/api/creativo/{pid}/arte", files=[("archivos", (n, c, "application/octet-stream")) for n, c in envio], headers=H)
    assert r.status_code == 200, r.text
    asig = {a["archivo"]: (a["formato"]) for a in r.json()["asignados"]}
    assert asig == {"FAJ-MIJ-260831-066_historia.png": "historia", "FAJ-MIJ-260831-066_post.png": "post", "FAJ-MIJ-260831-024.png": "historia",
                    "OTR-MIM-260831-057 post.jpg": "post", "portada-historia.png": "historia"}
    sin = {s["archivo"]: s["motivo"] for s in r.json()["sin_asignar"]}
    assert set(sin) == {"desconocido.png", "FAJ-MIJ-260831-074.png", "notas.txt"}
    assert "nomenclatura" in sin["desconocido.png"] and "historia o post" in sin["FAJ-MIJ-260831-074.png"] and "imagen" in sin["notas.txt"]
    d, por, portada = _piezas_por_nom(cre, pid)
    assert por["FAJ-MIJ-260831-066-" if False else next(k for k in por if k.endswith("-066") and k.startswith("FAJ"))]["arte"]["historia"]["nombre"] == "FAJ-MIJ-260831-066_historia.png"
    assert portada["arte"]["historia"] and portada["arte"]["post"] is None
    # a mano, en su lugar: la dinámica que no se pudo asignar
    z74 = nom["074J"]["id"]
    assert cre.post(f"/api/creativo/{pid}/piezas/{z74}/arte/historia", files={"archivo": ("lo-que-sea.png", _foto(amarillo, (1080, 1920)), "image/png")}, headers=H).status_code == 200
    assert cre.post(f"/api/creativo/{pid}/piezas/{z74}/arte/otro", files={"archivo": ("x.png", _foto(rojo), "image/png")}, headers=H).status_code == 404
    assert cre.post(f"/api/creativo/{pid}/piezas/999999/arte/post", files={"archivo": ("x.png", _foto(rojo), "image/png")}, headers=H).status_code == 404
    assert cre.post(f"/api/creativo/{pid}/piezas/{z74}/arte/post", files={"archivo": ("roto.png", b"no soy imagen", "image/png")}, headers=H).status_code == 422
    chica = cre.get(f"/api/creativo/{pid}/piezas/{z74}/arte/historia?ancho=240")
    assert chica.status_code == 200 and chica.headers["content-type"] == "image/jpeg" and Image.open(io.BytesIO(chica.content)).size == (240, 427)
    assert cre.get(f"/api/creativo/{pid}/piezas/{z74}/arte/post").status_code == 404
    # permisos
    assert cuentas.get(f"/api/creativo/{pid}/ppt-cliente").status_code == 403 and cuentas.post(f"/api/creativo/{pid}/arte", files=[("archivos", ("a.png", _foto(rojo), "image/png"))], headers=H).status_code == 403
    assert cre.post(f"/api/creativo/{pid}/arte", files=[("archivos", ("a.png", _foto(rojo), "image/png"))]).status_code == 403
    assert cre.post(f"/api/creativo/{pid}/arte", files=[("archivos", (f"{i}.png", _foto(rojo, (60, 60)), "image/png")) for i in range(13)], headers=H).status_code == 422
    # la PPT del cliente: la estructura de la PPT del equipo, con el arte final y sin capturas, bocetos ni notas
    r = cre.get(f"/api/creativo/{pid}/ppt-cliente")
    assert r.status_code == 200 and "CLIENTE" in r.headers["content-disposition"]
    lams = _laminas(r.content)
    textos = [t for t, _, _ in lams]
    assert "OFERTAS FDS" in textos[0] and any("LEGAL Jumbo" in t for t in textos) and any("LEGAL Metro" in t for t in textos) and "GRACIAS" in textos[-1]
    assert not any("CAPTURA" in t.upper() for t in textos) and all(not n.strip() for _, _, n in lams)      # nada de capturas ni de notas con los textos
    historias_j = next(c for t, c, _ in lams if "OFERTAS JUMBO" in t and "Historias" in t)
    color = {nom["066J"]["id"]: rojo, nom["024J"]["id"]: verde, nom["074J"]["id"]: amarillo}
    esperado = [color[i] for i in d["armado"]["orden"]["jumbo"]]
    assert len(historias_j) == 3 and all(_es(a, *b) for a, b in zip(historias_j, esperado))      # en el orden de la plataforma
    posts_m = next(c for t, c, _ in lams if "OFERTAS METRO" in t and "Posts" in t)
    assert len(posts_m) == 1 and _es(posts_m[0], *azul)
    assert not any("OFERTAS METRO" in t and "Historias" in t for t in textos)                         # Metro no tiene historias: no hay lámina vacía
    assert any("PORTADA" in t for t in textos)
    piezas_en_ppt = lambda ls: sum(len(c) for t, c, _ in ls if "dinámica" not in t)                  # sin los logos de los separadores
    assert piezas_en_ppt(lams) == 6                                                                  # 066 (2) + 024 + 074 + 057 + portada
    # personalizar: cambiar de lugar, quitar una dinámica, piezas por lámina y distribución
    assert cre.put(f"/api/creativo/{pid}/armado", json={"por_lamina": 9}, headers=H).status_code == 422
    assert cre.put(f"/api/creativo/{pid}/armado", json={"distribucion": "otra"}, headers=H).status_code == 422
    jumbo = d["armado"]["orden"]["jumbo"]
    nuevo = [z74] + [i for i in jumbo if i != z74]
    r = cre.put(f"/api/creativo/{pid}/armado", json={"orden": {"jumbo": nuevo, "metro": [999999]}, "excluidas": [nom["024J"]["id"]], "por_lamina": 2}, headers=H)
    assert r.status_code == 200 and r.json()["armado"]["orden"]["jumbo"] == nuevo and r.json()["armado"]["excluidas"] == [nom["024J"]["id"]]
    assert 999999 not in r.json()["armado"]["orden"]["metro"]
    lams = _laminas(cre.get(f"/api/creativo/{pid}/ppt-cliente").content)
    hist = [c for t, c, _ in lams if "OFERTAS JUMBO" in t and "Historias" in t]
    assert len(hist) == 1 and len(hist[0]) == 2 and _es(hist[0][0], *amarillo) and _es(hist[0][1], *rojo)       # 074 primero, 024 fuera
    assert piezas_en_ppt(lams) == 5                                                                  # sin la 024
    r = cre.put(f"/api/creativo/{pid}/armado", json={"distribucion": "por_dinamica", "excluidas": [], "orden": {"jumbo": jumbo}, "pie": True}, headers=H)
    lams = _laminas(cre.get(f"/api/creativo/{pid}/ppt-cliente").content)
    juntas = [(t, c) for t, c, _ in lams if "OFERTAS JUMBO" in t and c and "dinámica" not in t]
    assert len(juntas) == 3 and any(len(c) == 2 for _, c in juntas) and any("FAJ-MIJ-260831-066" in t for t, _ in juntas)    # la historia y el post de la dinámica, juntos y con su referencia
    cre.put(f"/api/creativo/{pid}/armado", json={"portada": False, "legales": False, "divisores": False, "gracias": False, "portada_campana": False}, headers=H)
    textos = [t for t, _, _ in _laminas(cre.get(f"/api/creativo/{pid}/ppt-cliente").content)]
    assert not any("OFERTAS FDS" in t or "LEGAL" in t or "GRACIAS" in t or "PORTADA" in t for t in textos) and not any("dinámica" in t for t in textos)
    # quitar el arte de una dinámica; la plataforma no pierde lo demás
    r = cre.delete(f"/api/creativo/{pid}/piezas/{z74}/arte", headers=H)
    assert r.status_code == 200 and next(z for z in r.json()["piezas"] if z["id"] == z74)["arte"] == {"historia": None, "post": None}
    assert cre.get(f"/api/creativo/{pid}/piezas/{z74}/arte/historia").status_code == 404
    # una PPT que Cuentas todavía no aprobó no se arma
    otro = cuentas.post("/api/plan/tarjeta", json={"campana_id": T._sembrar("metro")}, headers=H).json()["id"]
    assert cre.get(f"/api/creativo/{otro}/ppt-cliente").status_code == 409
