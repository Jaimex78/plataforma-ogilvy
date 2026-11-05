"""Puntos Cencosud · cuadro de materiales: del Excel del cliente a la PPT con wireframes y el .zip con las imágenes.
Sin red: las descargas se simulan. Lo que sí se prueba de verdad es que el servidor NO se deje usar para llegar a direcciones internas.
Después de subir el Excel la plataforma pregunta si lleva KV (un KV de fondo en cada bodegón, o «Sin KV» y el fondo genérico de siempre).
  .venv/bin/python -m pytest tests/test_puntos.py"""
import datetime as dt
import io
import os
import socket
import tempfile
import time
import zipfile
from pathlib import Path

import openpyxl
import pytest
from PIL import Image

TMP = tempfile.mkdtemp()
os.environ["TARJETA_DATA"] = TMP

from fastapi.testclient import TestClient  # noqa: E402
from pptx import Presentation  # noqa: E402
from backend.api import dashboard as DASH  # noqa: E402
from backend.core import puntos_excel as PE, puntos_imagenes as PI, puntos_ppt as PP, puntos_servicio as PS, puntos_wire as PW  # noqa: E402
from backend.main import app  # noqa: E402

H = {"X-PP": "1"}
CLAVE = "Ogilvy-Prueba-2026x"
LARGO = "Realiza compras en Suavizante Downy y obtén hasta 40% Dto. Cupón redimible exclusivo en tiendas Jumbo y Metro. Válido 1 transacción. " * 3


def _jpeg(color=(200, 30, 30), tam=(60, 34)) -> bytes:
    b = io.BytesIO()
    Image.new("RGB", tam, color).save(b, "JPEG")
    return b.getvalue()


def _excel(filas, titulo_fila=3, extra_hoja=True) -> bytes:
    """filas: (sector, sección, inicio, fin, descripción, legales, [links])"""
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = "Redes Sociales"
    ws["A1"] = "Mi Promo °°°JUMBO°°°METRO°°°"
    ws.merge_cells("A1:G2")
    for i, t in enumerate(["Sector", "Sección", "Fecha Inicio", "Fecha Fin", "Descripción Dinámica", "Legales", "Observaciones", "Imagen"], 1):
        ws.cell(titulo_fila, i, t)
    for r, (sec, sub, ini, fin, desc, leg, links) in enumerate(filas, titulo_fila + 1):
        for c, v in enumerate([sec, sub, ini, fin, desc, leg, None], 1):
            ws.cell(r, c, v)
        for k, l in enumerate(links):
            ws.cell(r, 8 + k, l)             # la primera bajo «Imagen» y las demás en columnas sin título
    if extra_hoja:
        oculta = wb.create_sheet("Oculta")
        oculta.sheet_state = "hidden"
        oculta["A1"], oculta["B1"] = "Sector", "Descripción Dinámica"
        oculta["A2"], oculta["B2"] = "Fantasma", "Hasta 10% Dto en nada"
    b = io.BytesIO()
    wb.save(b)
    return b.getvalue()


D1, D2 = dt.datetime(2026, 10, 1), dt.datetime(2026, 10, 31)
FILAS = [("Abarrotes", "Droguería", D1, D2, "Hasta 40% Dto en Suavizante Downy, Top Terra y Jabones", LARGO, ["https://cdn.example.com/a/uno.jpg?17", "https://cdn.example.com/a/dos.jpg?18"]),
         ("Abarrotes", "Rancho", D1, D2, "Hasta 25% Dto en Ybarra", "Legal corto.", ["https://cdn.example.com/a/tres.jpg"]),
         ("Textil", "Halloween", dt.datetime(2026, 10, 19), dt.datetime(2026, 11, 2), "Hasta 20% Dto en Disfraces de Halloween", "Otro legal.", ["https://cdn.example.com/a/uno.jpg?17"]),
         ("Textil", "Textil", D1, D2, "Hasta 50% Dto en ropa exterior Levi's", "Legal.", ["https://cdn.example.com/a/cuatro.jpg"]),
         ("Textil", "Mascotas", D1, D2, "2x1 en collares", "Legal.", [])]


# ----------------------------------------------------------------------------- el Excel
def test_el_excel_se_lee_por_titulos_y_trae_lo_que_debe():
    filas, _ = PE.leer(_excel(FILAS))
    assert len(filas) == 5 and all(d.hoja == "Redes Sociales" for d in filas)           # la hoja oculta no cuenta
    d = filas[0]
    assert (d.sector, d.seccion, d.hasta, d.porcentaje, d.productos) == ("Abarrotes", "Droguería", True, "40", "Suavizante Downy, Top Terra y Jabones")
    assert d.vigencia == "Válido del 01 al 31 de octubre de 2026" and len(d.links) == 2 and d.legales.startswith("Realiza compras")
    assert filas[2].vigencia == "Válido del 19 de octubre al 02 de noviembre de 2026"
    # sin porcentaje y sin imágenes: se avisa, no se inventa
    sin = filas[4]
    assert sin.porcentaje == "" and sin.productos == "2x1 en collares" and any("porcentaje" in a for a in sin.avisos) and any("links" in a for a in sin.avisos)


def test_un_excel_que_no_es_de_pauta_dice_por_que():
    with pytest.raises(PE.ErrorExcel, match="No pude abrir"):
        PE.leer(b"esto no es un excel")
    wb = openpyxl.Workbook()
    wb.active["A1"] = "cualquier cosa"
    b = io.BytesIO()
    wb.save(b)
    with pytest.raises(PE.ErrorExcel, match="Sector"):
        PE.leer(b.getvalue())


def test_los_textos_de_vigencia_y_descripcion():
    d = dt.date
    assert PE.texto_vigencia(d(2026, 10, 1), d(2026, 10, 31)) == "Válido del 01 al 31 de octubre de 2026"
    assert PE.texto_vigencia(d(2026, 10, 10), d(2026, 10, 10)) == "Válido el 10 de octubre de 2026"
    assert PE.texto_vigencia(d(2026, 12, 20), d(2027, 1, 5)) == "Válido del 20 de diciembre de 2026 al 05 de enero de 2027"
    assert PE.texto_vigencia(None, d(2026, 10, 31)) == "Válido hasta el 31 de octubre de 2026" and PE.texto_vigencia(None, None) == ""
    assert PE.separar_descripcion("Hasta 40% Dto en Blancox, Binner y Mon Ami") == (True, "40", "Blancox, Binner y Mon Ami")
    assert PE.separar_descripcion("25% de descuento en Ybarra") == (False, "25", "Ybarra")
    assert PE.separar_descripcion("Llévate 2 por 1") == (False, "", "Llévate 2 por 1")


# ----------------------------------------------------------------------------- que no se use el servidor para llegar adentro
@pytest.mark.parametrize("url", ["file:///etc/passwd", "ftp://x.com/a.jpg", "gopher://x.com/", "https://user:pw@example.com/a.jpg", "https://example.com:8443/a.jpg",
                                 "http://example.com:22/", "//example.com/a.jpg", "https:///sin-host", "x" * 3000])
def test_links_con_forma_peligrosa_se_rechazan_antes_de_resolver(url):
    with pytest.raises(PI.ErrorLink):
        PI.validar_url(url)


@pytest.mark.parametrize("ip", ["127.0.0.1", "10.0.0.5", "172.16.3.4", "192.168.1.1", "169.254.169.254", "100.64.0.1", "0.0.0.0", "::1", "fe80::1", "fc00::1", "::ffff:127.0.0.1"])
def test_nombres_que_resuelven_a_direcciones_internas_se_rechazan(monkeypatch, ip):
    fam = socket.AF_INET6 if ":" in ip else socket.AF_INET
    monkeypatch.setattr(socket, "getaddrinfo", lambda *a, **k: [(fam, socket.SOCK_STREAM, 6, "", (ip, 0))])
    with pytest.raises(PI.ErrorLink, match="no es pública"):
        PI.resolver_publica("sitio.example.com")
    r = PI.descargar("https://sitio.example.com/a.jpg")
    assert not r.ok and "pública" in r.error


def test_si_un_nombre_resuelve_a_una_publica_y_a_una_interna_se_rechaza(monkeypatch):
    monkeypatch.setattr(socket, "getaddrinfo", lambda *a, **k: [(socket.AF_INET, socket.SOCK_STREAM, 6, "", ("8.8.8.8", 0)), (socket.AF_INET, socket.SOCK_STREAM, 6, "", ("127.0.0.1", 0))])
    with pytest.raises(PI.ErrorLink):
        PI.resolver_publica("doble.example.com")


@pytest.fixture
def red_simulada(monkeypatch):
    """Todos los nombres resuelven a una pública; _pedir devuelve lo que diga el diccionario `respuestas` (por ruta)."""
    monkeypatch.setattr(socket, "getaddrinfo", lambda host, *a, **k: [(socket.AF_INET, socket.SOCK_STREAM, 6, "", ("93.184.216.34", 0))])
    respuestas, llamadas = {}, []

    def falso(esquema, nombre, puerto, ruta, ip):
        llamadas.append((nombre, ruta, ip))
        return respuestas.get(ruta) or (404, {}, b"", None)
    monkeypatch.setattr(PI, "_pedir", falso)
    return respuestas, llamadas


def test_descarga_buena_y_el_nombre_del_archivo(red_simulada):
    resp, llamadas = red_simulada
    resp["/a/uno.jpg?17"] = (200, {"content-type": "image/jpeg"}, _jpeg(), None)
    r = PI.descargar("https://cdn.example.com/a/uno.jpg?17")
    assert r.ok and r.nombre == "uno.jpg" and (r.ancho, r.alto) == (60, 34)
    assert llamadas[0][2] == "93.184.216.34"                          # se conecta a la dirección validada, no al nombre


@pytest.mark.parametrize("estado,cab,datos,texto", [
    (404, {}, b"", "no abre"), (500, {}, b"", "respondió 500"),
    (200, {"content-type": "text/html"}, b"<html>", "no es una imagen"),
    (200, {"content-type": "image/jpeg"}, b"no soy una imagen", "no es una imagen válida"),
    (200, {"content-type": "image/jpeg"}, b"", "vacío"),
])
def test_descargas_que_fallan_dicen_por_que(red_simulada, estado, cab, datos, texto):
    resp, _ = red_simulada
    resp["/x.jpg"] = (estado, cab, datos, None)
    r = PI.descargar("https://cdn.example.com/x.jpg")
    assert not r.ok and texto in r.error


def test_una_redireccion_a_una_direccion_interna_se_corta(monkeypatch):
    monkeypatch.setattr(socket, "getaddrinfo", lambda host, *a, **k: [(socket.AF_INET, socket.SOCK_STREAM, 6, "", ("127.0.0.1" if host == "interno.example.com" else "93.184.216.34", 0))])
    visitas = []
    monkeypatch.setattr(PI, "_pedir", lambda e, n, p, ruta, ip: visitas.append(n) or ((302, {}, b"", "http://interno.example.com/secreto") if n == "cdn.example.com" else (200, {"content-type": "image/jpeg"}, _jpeg(), None)))
    r = PI.descargar("https://cdn.example.com/a.jpg")
    assert not r.ok and "pública" in r.error and visitas == ["cdn.example.com"]       # nunca se pidió la interna


def test_demasiadas_redirecciones(red_simulada):
    resp, _ = red_simulada
    resp["/a"] = (302, {}, b"", "/a")
    assert "redirige demasiadas" in PI.descargar("https://cdn.example.com/a").error


def test_zip_ordenado_con_indice(red_simulada):
    resp, _ = red_simulada
    for ruta in ("/a/uno.jpg?17", "/a/dos.jpg?18", "/a/tres.jpg", "/a/cuatro.jpg"):
        resp[ruta] = (200, {"content-type": "image/jpeg"}, _jpeg(), None)
    filas, _ = PE.leer(_excel(FILAS))
    res = PI.descargar_todas([l for d in filas for l in d.links])
    assert len(res) == 4                                              # el link repetido se baja una sola vez
    z, indice = PI.armar_zip(filas, res, "Pauta")
    nombres = zipfile.ZipFile(io.BytesIO(z)).namelist()
    assert any(n.startswith("01 Abarrotes - Droguería - Suavizante Downy") and n.endswith("/1 uno.jpg") for n in nombres)
    assert any(n.endswith("/2 dos.jpg") for n in nombres) and any(n.startswith("03 Textil - Halloween") and n.endswith("/1 uno.jpg") for n in nombres)
    assert "INDICE.csv" in nombres and "LEEME.txt" in nombres and len(indice) == 5
    assert sum(1 for f in indice if f["archivo"]) == 5               # 2 + 1 + 1 + 1


def test_limpieza_de_nombres_de_carpeta():
    assert PI.limpiar_nombre('a/b\\c:d*e?f"g<h>i|j') == "a b c d e f g h i j"
    assert PI.limpiar_nombre("  ...  ") == "sin nombre" and len(PI.limpiar_nombre("x" * 500)) <= 80


# ----------------------------------------------------------------------------- wireframes y PPT
def test_el_wireframe_se_dibuja_con_y_sin_datos():
    filas, _ = PE.leer(_excel(FILAS))
    for d in filas:
        im = PW.pieza(d, [_jpeg()] * len(d.links) if d.links else [])
        assert im.size == (1080, 566)
    d = filas[0]
    assert PW.pieza(d, [None, _jpeg()]).size == (1080, 566)                      # una imagen que no se pudo bajar
    d.legales = LARGO * 6                                                        # legales larguísimos: se achican, no revientan
    assert PW.pieza(d, []).size == (1080, 566)
    assert PW.portada([_jpeg()] * 40, 40).size == (1080, 566) and PW.cierre().size == (1080, 566)


def _construir(filas, bytes_por_link=None):
    res = {l.strip(): PI.Resultado(l.strip(), True, l.rsplit("/", 1)[-1].split("?")[0], _jpeg(), 60, 34) for d in filas for l in d.links}
    z, idx = PI.armar_zip(filas, res)
    return PP.construir(filas, res, idx), idx


def test_la_ppt_respeta_la_plantilla_y_llena_las_piezas():
    filas, _ = PE.leer(_excel(FILAS))
    datos, _ = _construir(filas)
    prs = Presentation(io.BytesIO(datos))
    plantilla = Presentation(str(PP.PLANTILLA))
    # portada, título, portada y cierre, 2 láminas de Linkad (5 dinámicas: 4 + 1) y el cierre: ninguna lámina vacía de otros formatos
    assert len(prs.slides) == 6
    t = lambda s: " ".join(sh.text_frame.text for sh in s.shapes if sh.has_text_frame)
    assert "CM OFERTAS CPI MI PROMO" in t(prs.slides[1]) and "OCTUBRE 2026" in t(prs.slides[1])
    assert "Portada y cierre" in t(prs.slides[2]) and "Linkad" in t(prs.slides[3]) and "Linkad" in t(prs.slides[4])
    imgs = lambda s: sum(1 for sh in s.shapes if sh.shape_type == 13)
    assert imgs(prs.slides[2]) == 2 and imgs(prs.slides[3]) == 4 and imgs(prs.slides[4]) == 1      # el clon sale vacío, sin restos de la primera
    assert "Descuento: Hasta 40%" in prs.slides[3].notes_slide.notes_text_frame.text and "Legales:" in prs.slides[3].notes_slide.notes_text_frame.text
    assert "Revisar:" in prs.slides[4].notes_slide.notes_text_frame.text                             # la dinámica 5 no trae % ni imágenes
    assert t(prs.slides[5]) == "" and len(prs.slides[5].shapes) == 0                                  # el cierre de la plantilla, tal cual
    for lamina in prs.slides:
        assert "1080x1080" not in t(lamina) and "Story" not in t(lamina) and "GOOGLE" not in t(lamina)   # lo que no tiene información no se agrega
    # las secciones de PowerPoint reflejan lo que quedó: todos los ids existen y ninguna lámina queda sin sección
    import re
    import zipfile
    x = zipfile.ZipFile(io.BytesIO(datos)).read("ppt/presentation.xml").decode()
    assert re.findall(r'<p14:section name="([^"]+)"', x) == ["Portada", "Portada y cierre", "Linkad 1080x565", "Ofertas adicionales"]
    assert re.findall(r'<p:sldId id="(\d+)"', x) == re.findall(r'<p14:sldId id="(\d+)"', x)


def test_la_ppt_con_muchas_dinamicas():
    filas, _ = PE.leer(_excel(FILAS * 5))                   # 25 dinámicas -> 7 láminas de Linkad
    datos, _ = _construir(filas)
    prs = Presentation(io.BytesIO(datos))
    assert len(prs.slides) == 3 + 7 + 1                                          # portada, título, portada y cierre, 7 de Linkad y el cierre
    assert sum(1 for s in prs.slides for sh in s.shapes if sh.shape_type == 13) == 25 + 2


# ----------------------------------------------------------------------------- permisos y flujo
def _entrar(u, clave, nueva=CLAVE):
    c = TestClient(app)
    r = c.post("/api/login", json={"usuario": u, "clave": clave}, headers=H)
    assert r.status_code == 200, r.text
    c.headers["Authorization"] = "Bearer " + r.json()["token"]
    if r.json()["debe_cambiar"]:
        c.headers["Authorization"] = "Bearer " + c.post("/api/cambiar-clave", json={"actual": clave, "nueva": nueva}, headers=H).json()["token"]
    return c


@pytest.fixture(scope="module")
def mundo():
    with TestClient(app):
        pass
    tmp = next(l.split(":", 1)[1].strip() for l in (Path(TMP) / "ADMIN-INICIAL.txt").read_text().splitlines() if l.startswith("Contraseña"))
    admin = _entrar("admin", tmp)
    for u, acc in (("luisa", {"puntos": ["cuadro_materiales"]}), ("ana", {"tarjeta": ["generar"]}), ("bea", {"jumbo": ["plan_medios"]})):
        assert admin.post("/api/usuarios", json={"usuario": u, "nombre": u.title(), "clave": "Temporal-2026a", "acceso": acc}, headers=H).status_code == 200
    return {"admin": admin, "luisa": _entrar("luisa", "Temporal-2026a"), "ana": _entrar("ana", "Temporal-2026a"), "bea": _entrar("bea", "Temporal-2026a")}


@pytest.fixture
def descargas_falsas(monkeypatch):
    def falso(urls, avance=None):
        out = {}
        for i, u in enumerate(dict.fromkeys(x.strip() for x in urls), 1):
            out[u] = PI.Resultado(u, "falla" not in u, u.rsplit("/", 1)[-1].split("?")[0], _jpeg() if "falla" not in u else b"", 60, 34, "" if "falla" not in u else "El link no abre (404): ya no existe o no es público.")
            if avance:
                avance(i, len(urls))
        return out
    monkeypatch.setattr(PS.PI, "descargar_todas", falso)


def _esperar(c, cid, seg=30):
    t0 = time.time()
    while time.time() - t0 < seg:
        e = c.get(f"/api/puntos/cuadros/{cid}/estado").json()
        if e["estado"] != "procesando":
            return e
        time.sleep(0.2)
    raise AssertionError("se quedó procesando")


def test_puntos_existe_como_cliente_con_su_modulo(mundo):
    yo = mundo["admin"].get("/api/yo").json()
    p = next(c for c in yo["clientes"] if c["slug"] == "puntos")
    assert p["nombre"] == "Puntos" and p["primario"] == "#873894" and [m["id"] for m in p["modulos"]] == ["cuadro_materiales"] and p["logo"]
    assert (PS.config.FRONTEND / "assets" / "tc" / "logo-puntos.png").exists()
    luisa = mundo["luisa"].get("/api/yo").json()
    assert [c["slug"] for c in luisa["clientes"]] == ["puntos"]                                  # solo ve su cliente


def test_solo_quien_tiene_el_modulo_lo_usa(mundo):
    assert TestClient(app).get("/api/puntos/cuadros").status_code == 401
    for quien in ("ana", "bea"):
        assert mundo[quien].get("/api/puntos/cuadros").status_code == 403
        assert mundo[quien].post("/api/puntos/cuadros", files={"archivo": ("a.xlsx", _excel(FILAS))}, headers=H).status_code == 403
    assert mundo["luisa"].get("/api/puntos/cuadros").status_code == 200 and mundo["admin"].get("/api/puntos/cuadros").status_code == 200


def test_archivos_que_no_sirven_se_rechazan_con_el_motivo(mundo):
    c = mundo["luisa"]
    r = c.post("/api/puntos/cuadros", files={"archivo": ("pauta.xls", b"x")}, headers=H)
    assert r.status_code == 422 and ".xlsx" in r.json()["detail"]
    r = c.post("/api/puntos/cuadros", files={"archivo": ("pauta.xlsx", b"no es excel")}, headers=H)
    assert r.status_code == 422 and "No pude abrir" in r.json()["detail"]
    assert c.post("/api/puntos/cuadros", files={"archivo": ("pauta.xlsx", _excel(FILAS))}).status_code == 403          # sin la cabecera anti-CSRF


def test_flujo_completo_con_una_imagen_caida(mundo, descargas_falsas):
    c = mundo["luisa"]
    filas = FILAS[:2] + [("Textil", "Textil", D1, D2, "Hasta 50% Dto en ropa", "Legal.", ["https://cdn.example.com/falla.jpg", "https://cdn.example.com/buena.jpg"])]
    r = c.post("/api/puntos/cuadros", files={"archivo": ("Pauta Mi Promo Octubre 2026[58].xlsx", _excel(filas))}, headers=H)
    assert r.status_code == 200, r.text
    cid = r.json()["id"]
    assert c.post(f"/api/puntos/cuadros/{cid}/kv", data={"sin_kv": "1"}, headers=H).status_code == 200
    assert _esperar(c, cid)["estado"] == "listo"
    d = c.get(f"/api/puntos/cuadros/{cid}").json()
    assert d["nombre"] == "Pauta Mi Promo Octubre 2026" and d["mes"] == "Octubre 2026" and d["con_kv"] is False and d["kvs"] == []
    assert d["resumen"] == {"dinamicas": 3, "imagenes": 5, "descargadas": 4, "fallidas": 1, "con_avisos": 0}
    caida = d["dinamicas"][2]["imagenes"][0]
    assert caida["ok"] is False and "404" in caida["error"] and d["dinamicas"][0]["imagenes"][0]["ok"] is True
    ppt = c.get(f"/api/puntos/cuadros/{cid}/ppt")
    assert ppt.status_code == 200 and ppt.content[:2] == b"PK" and "CM%20OFERTAS%20CPI%20MI%20PROMO%20-%20Octubre%202026.pptx" in ppt.headers["content-disposition"]
    assert len(Presentation(io.BytesIO(ppt.content)).slides) == 3 + 1 + 1                          # 3 dinámicas: una lámina de Linkad
    z = c.get(f"/api/puntos/cuadros/{cid}/zip")
    assert z.status_code == 200 and z.headers["content-type"] == "application/zip"
    zf = zipfile.ZipFile(io.BytesIO(z.content))
    assert len([n for n in zf.namelist() if n.endswith(".jpg")]) == 4 and "No se pudo descargar" in zf.read("INDICE.csv").decode("utf-8-sig")
    assert c.get(f"/api/puntos/cuadros/{cid}/miniatura/1/1").headers["content-type"] == "image/jpeg"
    assert c.get(f"/api/puntos/cuadros/{cid}/miniatura/3/1").status_code == 404                  # la que no se pudo bajar no tiene miniatura
    assert c.get(f"/api/puntos/cuadros/{cid}/otra").status_code == 404 and c.get("/api/puntos/cuadros/9999").status_code == 404
    assert c.get("/api/puntos/cuadros").json()[0]["id"] == cid
    # se registra lo que hizo, y el Dashboard lo cuenta como uso de Puntos
    acc = [a["accion"] for a in mundo["admin"].get("/api/auditoria?usuario=luisa").json()]
    assert "cuadro_subir" in acc and "descargar" in acc
    assert DASH.area_de("cuadro_subir") == "cuadro"


# ----------------------------------------------------------------------------- el KV
# Los KV son fondos limpios: uno general, uno por dinámica y/o «Portada» y «Cierre». Se suben como imágenes sueltas o en un .zip, el servidor propone
# a qué pieza va cada uno y la persona confirma. Los nombres de abajo son los de los KV reales de octubre, con sus dinámicas.
DIN6 = [("Abarrotes", "Droguería", D1, D2, "Hasta 40% Dto en Suavizante Downy, Top Terra, Jabones en barra y Jabones Coco Varela", "L1.", ["https://cdn.example.com/a/1.jpg"]),
        ("Abarrotes", "Droguería", D1, D2, "Hasta 40% Dto en Blancox, Binner, Limpiadores Beckmann y Limpiapisos Mon Ami", "L2.", ["https://cdn.example.com/a/2.jpg"]),
        ("Abarrotes", "Rancho", D1, D2, "Hasta 25% Dto en Ybarra, San Jorge y Toning", "L3.", ["https://cdn.example.com/a/3.jpg"]),
        ("Textil", "Textil", D1, D2, "Hasta 50% Dto en ropa exterior Levi's dama y caballero", "L4.", ["https://cdn.example.com/a/4.jpg"]),
        ("Textil", "Halloween Pets", dt.datetime(2026, 10, 10), dt.datetime(2026, 10, 12), "Hasta 25% Dto en Disfraces para Mascotas", "L5.", ["https://cdn.example.com/a/5.jpg"]),
        ("Textil", "Halloween", dt.datetime(2026, 10, 19), dt.datetime(2026, 10, 22), "Hasta 20% Dto en Disfraces de Halloween", "L6.", ["https://cdn.example.com/a/6.jpg"])]
COLOR = {"Suavizantes": (200, 10, 10), "Detergentes": (10, 10, 200), "Aceite": (200, 200, 10), "Levi´s": (10, 200, 200), "Disfraces mascota": (200, 10, 200),
         "Disfraces": (120, 60, 10), "Portada": (10, 120, 60), "Cierre": (250, 250, 250)}


def _png(color=(10, 200, 10), tam=(1080, 566), modo="RGB") -> bytes:
    b = io.BytesIO()
    Image.new(modo, tam, color).save(b, "PNG")
    return b.getvalue()


def _zip(entradas: dict) -> bytes:
    b = io.BytesIO()
    with zipfile.ZipFile(b, "w") as z:
        for nombre, datos in entradas.items():
            z.writestr(nombre, datos)
    return b.getvalue()


def _subir(c, filas=FILAS[:3], nombre="Pauta.xlsx") -> int:
    r = c.post("/api/puntos/cuadros", files={"archivo": (nombre, _excel(filas))}, headers=H)
    assert r.status_code == 200, r.text
    return r.json()["id"]


def _kvs(c, cid, *archivos):
    return c.post(f"/api/puntos/cuadros/{cid}/kv", files=[("kv", (n, b, "application/octet-stream")) for n, b in archivos], headers=H)


def _sin(c, cid):
    return c.post(f"/api/puntos/cuadros/{cid}/kv", data={"sin_kv": "1"}, headers=H)


def _asignar(c, cid, portada=None, cierre=None, dinamicas=None):
    return c.post(f"/api/puntos/cuadros/{cid}/kv/asignar", json={"portada": portada, "cierre": cierre, "dinamicas": dinamicas or {}}, headers=H)


def _bodegones(ppt: bytes) -> dict:
    """Las imágenes que arma la plataforma en la PPT: la portada y el cierre (lámina 3) y las piezas (láminas de Linkad)."""
    prs = Presentation(io.BytesIO(ppt))
    sal = {"portada": [], "piezas": []}
    for sl in prs.slides:
        for sh in sl.shapes:
            if sh.shape_type == 13 and sh.width in (PP.Emu(5_400_000), PP.Emu(PP.ANCHO_PIEZA)):
                sal["portada" if sh.width == 5_400_000 else "piezas"].append(Image.open(io.BytesIO(sh.image.blob)).convert("RGB"))
    return sal


def _cerca(px, rgb, tol=14):
    return all(abs(a - b) <= tol for a, b in zip(px, rgb))


def _franja(im):
    """Un punto de la franja de arriba, que ningún elemento del wireframe tapa: ahí se ve el KV tal cual."""
    return im.getpixel((540, 12))


def test_al_subir_el_excel_pregunta_por_el_kv_y_no_arma_nada_todavia(mundo, monkeypatch):
    llamadas = []
    monkeypatch.setattr(PS.PI, "descargar_todas", lambda urls, avance=None: llamadas.append(urls) or {})
    c = mundo["luisa"]
    cid = _subir(c)
    time.sleep(0.5)
    assert llamadas == []                                                                       # no se descargó ni se armó nada
    assert c.get(f"/api/puntos/cuadros/{cid}/estado").json()["estado"] == "kv"
    d = c.get(f"/api/puntos/cuadros/{cid}").json()
    assert d["estado"] == "kv" and d["con_kv"] is False and d["kvs"] == [] and d["asignacion"] is None and d["resumen"] is None and d["dinamicas"] == []
    assert {k: d["lectura"][k] for k in ("dinamicas", "imagenes", "mes", "con_avisos")} == {"dinamicas": 3, "imagenes": 4, "mes": "Octubre 2026", "con_avisos": 0}
    assert [x["n"] for x in d["lectura"]["lista"]] == [1, 2, 3] and d["lectura"]["lista"][0]["productos"] == "Suavizante Downy, Top Terra y Jabones"   # para la pantalla de asignar
    assert c.get(f"/api/puntos/cuadros/{cid}/ppt").status_code == 409 and c.get(f"/api/puntos/cuadros/{cid}/zip").status_code == 409
    assert c.get(f"/api/puntos/cuadros/{cid}/kv/1").status_code == 404                          # todavía no hay KV
    assert next(x for x in c.get("/api/puntos/cuadros").json() if x["id"] == cid)["estado"] == "kv"
    assert _asignar(c, cid).status_code == 409                                                  # no se puede asignar lo que no se ha subido


def test_un_reinicio_no_toca_a_los_cuadros_que_esperan_el_kv_ni_la_asignacion(mundo):
    uno, dos = _subir(mundo["luisa"]), _subir(mundo["luisa"])
    assert _kvs(mundo["luisa"], dos, ("a.png", _png())).status_code == 200
    with PS.db() as c:
        PS.al_arrancar(c)
    assert [mundo["luisa"].get(f"/api/puntos/cuadros/{x}/estado").json()["estado"] for x in (uno, dos)] == ["kv", "asignar"]


def test_sin_kv_entrega_el_generico_de_siempre(mundo, descargas_falsas):
    c = mundo["luisa"]
    cid = _subir(c, FILAS[:4])
    assert _sin(c, cid).status_code == 200
    assert _esperar(c, cid)["estado"] == "listo"
    d = c.get(f"/api/puntos/cuadros/{cid}").json()
    assert d["con_kv"] is False and d["kvs"] == [] and d["asignacion"] is None and next(x for x in c.get("/api/puntos/cuadros").json() if x["id"] == cid)["kv"] is False
    ppt = c.get(f"/api/puntos/cuadros/{cid}/ppt").content
    # lo mismo que armaba antes de que existiera el KV: se construye por la vía de siempre y las imágenes salen idénticas
    filas, _ = PE.leer(_excel(FILAS[:4]))
    res = PS.PI.descargar_todas([l for x in filas for l in x.links])
    antes = PP.construir(filas, res, PS.PI.armar_zip(filas, res, "Pauta")[1])
    a, b = _bodegones(ppt), _bodegones(antes)
    assert len(a["piezas"]) == 4 == len(b["piezas"]) and len(a["portada"]) == 2
    assert all(x.tobytes() == y.tobytes() for x, y in zip(a["piezas"] + a["portada"], b["piezas"] + b["portada"]))
    assert not any("KV" in sl.notes_slide.notes_text_frame.text for sl in Presentation(io.BytesIO(ppt)).slides if sl.has_notes_slide)


def test_un_solo_kv_es_general_va_en_las_piezas_y_la_portada_pero_no_en_el_cierre(mundo, descargas_falsas):
    c = mundo["luisa"]
    cid = _subir(c, FILAS[:4])
    r = _kvs(c, cid, ("Fondo limpio Mi Promo.png", _png((10, 200, 10))))
    assert r.status_code == 200, r.text
    d = r.json()
    assert d["estado"] == "asignar" and [k["nombre"] for k in d["kvs"]] == ["Fondo limpio Mi Promo.png"] and d["kvs"][0]["ancho"] == 1080 and d["kvs"][0]["avisos"] == []
    assert d["asignacion"] == {"portada": 1, "cierre": None, "dinamicas": {"1": 1, "2": 1, "3": 1, "4": 1}}                  # general: a todas las piezas y a la portada
    assert c.get(f"/api/puntos/cuadros/{cid}/kv/1").headers["content-type"] == "image/jpeg"
    assert _asignar(c, cid, **d["asignacion"]).status_code == 200
    assert _esperar(c, cid)["estado"] == "listo"
    d = c.get(f"/api/puntos/cuadros/{cid}").json()
    assert d["con_kv"] is True and d["asignacion"]["portada"] == 1 and next(x for x in c.get("/api/puntos/cuadros").json() if x["id"] == cid)["kv"] is True
    b = _bodegones(c.get(f"/api/puntos/cuadros/{cid}/ppt").content)
    portada, cierre = b["portada"]
    assert len(b["piezas"]) == 4
    for im in [portada] + b["piezas"]:
        assert im.size == (1080, 566) and _cerca(_franja(im), (10, 200, 10)) and _cerca(im.getpixel((1060, 12)), (10, 200, 10))
    assert _cerca(_franja(cierre), (0x19, 0xB5, 0xC5))                                           # el cierre no es un bodegón: sigue turquesa
    veo = portada.getpixel((20, 300))                                                           # la persona queda translúcida: el KV se ve a través
    assert veo[1] > veo[0] + 60 and veo[1] > veo[2] + 60, veo
    notas = [sl.notes_slide.notes_text_frame.text for sl in Presentation(io.BytesIO(c.get(f"/api/puntos/cuadros/{cid}/ppt").content)).slides if sl.has_notes_slide]
    assert sum("KV de fondo: Fondo limpio Mi Promo.png" in n for n in notas) == 1 and sum("KV de la portada de fondo: Fondo limpio Mi Promo.png" in n for n in notas) == 1


def test_un_zip_de_kv_se_empareja_por_nombre_y_la_persona_corrige_lo_que_falta(mundo, descargas_falsas):
    c = mundo["luisa"]
    cid = _subir(c, DIN6)
    entradas = {f"1080x1080px/{n}.jpg": _png(col, (1080, 1080)) for n, col in COLOR.items()}
    entradas.update({"__MACOSX/1080x1080px/._Aceite.jpg": b"basura", "1080x1080px/.DS_Store": b"x", "1080x1080px/LEEME.txt": b"hola", "../../fuera.jpg": _png((1, 2, 3))})
    r = _kvs(c, cid, ("1080x1080px.zip", _zip(entradas)))
    assert r.status_code == 200, r.text
    d = r.json()
    nombres = {k["nombre"]: k["id"] for k in d["kvs"]}
    assert len(nombres) == 9 and "Levi´s.jpg" in nombres and "fuera.jpg" in nombres                  # el nombre raro no estorba; «../../» se queda en el nombre, no en una ruta
    assert [a for a in d["avisos_kv"] if "ignoré 1 archivo" in a] and not any("Aceite" in a for a in d["avisos_kv"])   # LEEME.txt sí avisa; lo de __MACOSX y .DS_Store, no
    a = d["asignacion"]
    id_ = lambda n: nombres[n + ".jpg"]
    assert (a["portada"], a["cierre"]) == (id_("Portada"), id_("Cierre"))
    assert a["dinamicas"] == {"1": id_("Suavizantes"), "2": 0, "3": 0, "4": id_("Levi´s"), "5": id_("Disfraces mascota"), "6": id_("Disfraces")}   # sin repetir «Disfraces»; lo que no empareja lleva la plantilla (0)
    # la persona completa las dos que el nombre no deja saber (hasta entonces llevan la plantilla)
    a["dinamicas"]["2"], a["dinamicas"]["3"] = id_("Detergentes"), id_("Aceite")
    assert _asignar(c, cid, **a).status_code == 200 and _esperar(c, cid)["estado"] == "listo"
    b = _bodegones(c.get(f"/api/puntos/cuadros/{cid}/ppt").content)
    portada, cierre = b["portada"]
    for im, nombre in zip(b["piezas"], ["Suavizantes", "Detergentes", "Aceite", "Levi´s", "Disfraces mascota", "Disfraces"]):
        assert _cerca(_franja(im), COLOR[nombre]), (nombre, _franja(im))
    assert _cerca(_franja(portada), COLOR["Portada"]) and _cerca(_franja(cierre), COLOR["Cierre"])             # con «Cierre» el cierre sí lleva KV
    assert c.get(f"/api/puntos/cuadros/{cid}").json()["asignacion"] == a


def test_varias_imagenes_sueltas_y_un_zip_a_la_vez_y_subir_otra_vez_reemplaza(mundo, descargas_falsas):
    c = mundo["luisa"]
    cid = _subir(c)
    r = _kvs(c, cid, ("uno.png", _png((9, 9, 9))), ("dos.jpg", _png((8, 8, 8))), ("kvs.zip", _zip({"x/tres.png": _png((7, 7, 7)), "x/cuatro.png": _png((6, 6, 6))})))
    assert r.status_code == 200 and [k["nombre"] for k in r.json()["kvs"]] == ["uno.png", "dos.jpg", "tres.png", "cuatro.png"] and [k["id"] for k in r.json()["kvs"]] == [1, 2, 3, 4]
    carpeta = Path(PS.RAIZ / str(cid) / "kv")
    assert sorted(f.name for f in carpeta.iterdir()) == sorted(f"{i}{s}.jpg" for i in (1, 2, 3, 4) for s in ("", "-min"))
    r = _kvs(c, cid, ("nuevo.png", _png((5, 5, 5))))                                            # otra tanda: reemplaza a la anterior
    assert r.status_code == 200 and [k["nombre"] for k in r.json()["kvs"]] == ["nuevo.png"] and sorted(f.name for f in carpeta.iterdir()) == ["1-min.jpg", "1.jpg"]
    assert c.get(f"/api/puntos/cuadros/{cid}/kv/4").status_code == 404
    assert _sin(c, cid).status_code == 200 and _esperar(c, cid)["estado"] == "listo"              # «Sin KV» desde la asignación: se descartan los KV
    d = c.get(f"/api/puntos/cuadros/{cid}").json()
    assert d["con_kv"] is False and d["kvs"] == [] and not carpeta.exists()


def test_dos_kv_con_el_mismo_nombre_no_se_pisan(mundo):
    c = mundo["luisa"]
    cid = _subir(c)
    r = _kvs(c, cid, ("fondo.png", _png((1, 1, 1))), ("fondo.png", _png((2, 2, 2))), ("kvs.zip", _zip({"a/fondo.png": _png((3, 3, 3))})))
    assert [k["nombre"] for k in r.json()["kvs"]] == ["fondo.png", "fondo (2).png", "fondo (3).png"]


def test_kv_que_no_sirve_se_rechaza_con_el_motivo_y_se_puede_reintentar(mundo, monkeypatch, descargas_falsas):
    c = mundo["luisa"]
    cid = _subir(c)
    r = _kvs(c, cid, ("kv.png", b"esto no es una imagen"))
    assert r.status_code == 422 and "No pude abrir" in r.json()["detail"] and "kv.png" in r.json()["detail"]
    gif = io.BytesIO()
    Image.new("RGB", (40, 20), (1, 2, 3)).save(gif, "GIF")
    r = _kvs(c, cid, ("kv.gif", gif.getvalue()))
    assert r.status_code == 422 and ".jpg, .png o .webp" in r.json()["detail"]
    grande = io.BytesIO()
    Image.new("L", (7000, 7000), 7).save(grande, "PNG")                                         # pesa poco y decodificada es enorme
    r = _kvs(c, cid, ("enorme.png", grande.getvalue()))
    assert r.status_code == 422 and "demasiado grande" in r.json()["detail"]
    monkeypatch.setattr(PS, "LIMITE_KV_MB", 0.01)
    r = _kvs(c, cid, ("pesado.png", _png(tam=(400, 300), color=(1, 2, 3)) + b"0" * 20_000))
    assert r.status_code == 422 and "pesa más" in r.json()["detail"]
    monkeypatch.setattr(PS, "LIMITE_KV_MB", 25)
    assert c.post(f"/api/puntos/cuadros/{cid}/kv", headers=H).status_code == 422                 # ni archivos ni «Sin KV»
    assert c.post(f"/api/puntos/cuadros/{cid}/kv", data={"sin_kv": "1"}, files=[("kv", ("v.png", _png(), "image/png"))], headers=H).status_code == 422   # las dos cosas
    assert c.post(f"/api/puntos/cuadros/{cid}/kv", files=[("kv", ("v.png", b"", "image/png"))], headers=H).status_code == 422          # vacío
    assert c.get(f"/api/puntos/cuadros/{cid}/estado").json()["estado"] == "kv"                  # sigue esperando: no se perdió el Excel
    assert _kvs(c, cid, ("bien.png", _png())).status_code == 200


def test_un_kv_malo_entre_varios_se_avisa_y_los_demas_siguen(mundo):
    c = mundo["luisa"]
    cid = _subir(c)
    r = _kvs(c, cid, ("bueno.png", _png()), ("roto.png", b"no es"))
    d = r.json()
    assert r.status_code == 200 and [k["nombre"] for k in d["kvs"]] == ["bueno.png"] and any("No pude usar «roto.png»" in a for a in d["avisos_kv"])


def test_zip_roto_peligroso_o_sin_imagenes(mundo, monkeypatch):
    c = mundo["luisa"]
    cid = _subir(c)
    r = _kvs(c, cid, ("kvs.zip", b"PK\x03\x04esto no es un zip de verdad"))
    assert r.status_code == 422 and "No pude abrir «kvs.zip»" in r.json()["detail"]
    r = _kvs(c, cid, ("kvs.zip", _zip({"LEEME.txt": b"hola", "doc.pdf": b"%PDF"})))
    assert r.status_code == 422 and "ignoré 2 archivos" in r.json()["detail"]
    anidado = _zip({"adentro.zip": _zip({"a.png": _png()})})
    assert _kvs(c, cid, ("kvs.zip", anidado)).status_code == 422                                  # un zip dentro de otro no se abre
    monkeypatch.setattr(PS, "ZIP_ENTRADAS_MAX", 3)
    assert "demasiados" in _kvs(c, cid, ("kvs.zip", _zip({f"{i}.png": _png() for i in range(4)}))).json()["detail"]
    monkeypatch.setattr(PS, "ZIP_ENTRADAS_MAX", 300)
    monkeypatch.setattr(PS, "ZIP_DESCOMPRIMIDO_MB", 0.001)
    assert "al descomprimirse" in _kvs(c, cid, ("kvs.zip", _zip({"a.png": _png()}))).json()["detail"]
    monkeypatch.setattr(PS, "ZIP_DESCOMPRIMIDO_MB", 300)
    monkeypatch.setattr(PS, "KV_MAX", 2)
    assert "máximo es 2" in _kvs(c, cid, ("kvs.zip", _zip({f"{i}.png": _png((i, i, i)) for i in range(3)}))).json()["detail"]
    monkeypatch.setattr(PS, "LIMITE_ZIP_MB", 0.001)
    assert "pesa" in _kvs(c, cid, ("kvs.zip", _zip({"a.png": _png()}))).json()["detail"]                  # el tope del servicio, o el del total de la subida
    assert c.get(f"/api/puntos/cuadros/{cid}/estado").json()["estado"] == "kv"


def test_la_asignacion_se_valida_y_se_confirma_una_sola_vez(mundo, descargas_falsas):
    c = mundo["luisa"]
    cid = _subir(c)
    assert _kvs(c, cid, ("a.png", _png()), ("b.png", _png((3, 3, 3)))).status_code == 200
    assert _asignar(c, cid, portada=9).status_code == 422                                        # un KV que no existe
    assert _asignar(c, cid, dinamicas={"7": 1}).status_code == 422                               # una dinámica que no existe
    assert _asignar(c, cid, cierre=0).status_code == 422
    assert c.post(f"/api/puntos/cuadros/{cid}/kv/asignar", json={"portada": "x"}, headers=H).status_code == 422
    assert c.get(f"/api/puntos/cuadros/{cid}/estado").json()["estado"] == "asignar"             # los intentos malos no cambian nada
    assert _asignar(c, cid, portada=2, dinamicas={"1": 1, "2": None}).status_code == 200
    assert _asignar(c, cid, portada=1).status_code == 409 and _sin(c, cid).status_code == 409 and _kvs(c, cid, ("c.png", _png())).status_code == 409
    assert _esperar(c, cid)["estado"] == "listo"
    d = c.get(f"/api/puntos/cuadros/{cid}").json()
    assert d["asignacion"] == {"portada": 2, "cierre": None, "dinamicas": {"1": 1, "2": None, "3": None}}      # lo que no se nombra queda con el fondo genérico
    todo_none = _subir(c)
    assert _kvs(c, todo_none, ("a.png", _png())).status_code == 200 and _asignar(c, todo_none).status_code == 200      # sin elegir ninguna pieza = sin KV
    assert _esperar(c, todo_none)["estado"] == "listo" and c.get(f"/api/puntos/cuadros/{todo_none}").json()["con_kv"] is False


def test_solo_se_responde_con_permiso_y_queda_en_la_auditoria(mundo, descargas_falsas):
    c = mundo["luisa"]
    cid = _subir(c)
    for quien in ("ana", "bea"):
        assert _sin(mundo[quien], cid).status_code == 403 and _kvs(mundo[quien], cid, ("a.png", _png())).status_code == 403
        assert _asignar(mundo[quien], cid).status_code == 403 and mundo[quien].get(f"/api/puntos/cuadros/{cid}/kv/1").status_code == 403
    assert TestClient(app).post(f"/api/puntos/cuadros/{cid}/kv", data={"sin_kv": "1"}, headers=H).status_code == 401
    assert c.post(f"/api/puntos/cuadros/{cid}/kv", data={"sin_kv": "1"}).status_code == 403            # sin la cabecera anti-CSRF
    assert c.post(f"/api/puntos/cuadros/{cid}/kv/asignar", json={}).status_code == 403
    assert _sin(c, 99999).status_code == 404 and _kvs(c, 99999, ("a.png", _png())).status_code == 404 and _asignar(c, 99999).status_code == 404
    assert _kvs(c, cid, ("a.png", _png())).status_code == 200 and _asignar(c, cid, portada=1).status_code == 200
    assert _esperar(c, cid)["estado"] == "listo"
    acc = [(a["accion"], a["detalle"]) for a in mundo["admin"].get("/api/auditoria?usuario=luisa").json()]
    assert ("puntos_kv", "1 archivo de KV") in acc and ("puntos_kv", "asignó los KV") in acc and DASH.area_de("puntos_kv") is None       # se registra, pero no cuenta como otro uso


def test_las_palabras_con_que_se_empareja_un_kv():
    din = [{"n": 1, "sector": "A", "seccion": "Droguería", "productos": "Suavizante Downy y Jabones"}, {"n": 2, "sector": "T", "seccion": "Halloween Pets", "productos": "Disfraces para Mascotas"},
           {"n": 3, "sector": "T", "seccion": "Halloween", "productos": "Disfraces de Halloween"}, {"n": 4, "sector": "T", "seccion": "Textil", "productos": "ropa exterior Levi's dama"}]
    kv = lambda *nombres: [{"id": i, "nombre": n} for i, n in enumerate(nombres, 1)]
    a = PS.proponer(kv("SUAVIZANTES.JPG", "Disfraces.jpg", "Disfraces mascota.jpg", "Levi´s.jpg"), din)
    assert a["dinamicas"] == {"1": 1, "2": 3, "3": 2, "4": 4} and a["portada"] is None and a["cierre"] is None                        # sin general no se inventa nada
    assert PS.proponer(kv("Portada.png", "CIERRE v2.png"), din)["portada"] == 1 and PS.proponer(kv("Portada.png", "CIERRE v2.png"), din)["cierre"] == 2
    g = PS.proponer(kv("fondo-limpio_1080x565.png"), din)                                           # solo ruido en el nombre: es general
    assert g["portada"] == 1 and set(g["dinamicas"].values()) == {1} and g["cierre"] is None
    g = PS.proponer(kv("Suavizantes.png", "KV general.png"), din)                                    # uno con nombre y uno general: el general completa lo demás
    assert g["dinamicas"] == {"1": 1, "2": 2, "3": 2, "4": 2} and g["portada"] == 2
    ninguno = PS.proponer(kv("Aceite.png", "Detergentes.png"), din)                                  # nombres que no dicen nada de las dinámicas: queda todo por asignar a mano
    assert set(ninguno["dinamicas"].values()) == {None} and ninguno["portada"] is None


def test_los_avisos_del_kv_no_frenan_nada():
    _, _, ancho, alto, av = PS._preparar_kv(_png(tam=(600, 300)))
    assert (ancho, alto) == (600, 300) and len(av) == 1 and "borroso" in av[0]
    cuadrado = PS._preparar_kv(_png(tam=(1200, 1200)))[4]                                       # grande, pero no es de la proporción de la pieza
    assert len(cuadrado) == 1 and "recorta" in cuadrado[0] and "borroso" not in cuadrado[0]
    assert PS._preparar_kv(_png(tam=(1080, 566)))[4] == [] and PS._preparar_kv(_png(tam=(2160, 1130)))[4] == []


def test_un_kv_con_transparencia_se_aplana_sobre_blanco_y_uno_enorme_se_reduce():
    jpeg, mini, _, _, _ = PS._preparar_kv(_png((255, 0, 0, 0), tam=(300, 160), modo="RGBA"))
    assert Image.open(io.BytesIO(jpeg)).getpixel((50, 50)) == (255, 255, 255)
    jpeg, mini, ancho, _, _ = PS._preparar_kv(_png((5, 5, 5), tam=(4000, 2100)))
    assert ancho == 4000 and max(Image.open(io.BytesIO(jpeg)).size) == PS.KV_LADO_MAX and max(Image.open(io.BytesIO(mini)).size) == 480


def test_el_fondo_llena_el_lienzo_centrado_y_sin_kv_no_cambia_nada():
    ancho = Image.new("RGB", (2000, 500), (255, 0, 0))
    ancho.paste((0, 0, 255), (1000, 0, 2000, 500))                                               # mitad roja, mitad azul
    b = io.BytesIO()
    ancho.save(b, "PNG")
    f = PW.fondo_kv(b.getvalue())
    assert f.size == (1080, 566) and _cerca(f.getpixel((200, 100)), (255, 0, 0)) and _cerca(f.getpixel((900, 100)), (0, 0, 255))
    alto = Image.new("RGB", (500, 2000), (0, 255, 0))
    alto.paste((255, 255, 0), (0, 1000, 500, 2000))                                              # arriba verde, abajo amarillo
    b = io.BytesIO()
    alto.save(b, "PNG")
    f = PW.fondo_kv(b.getvalue())
    assert _cerca(f.getpixel((500, 50)), (0, 255, 0)) and _cerca(f.getpixel((500, 500)), (255, 255, 0))
    filas, _ = PE.leer(_excel(FILAS[:1]))
    base = PW.pieza(filas[0], [_jpeg()])
    assert base.tobytes() == PW.pieza(filas[0], [_jpeg()], None).tobytes() and base.tobytes() != PW.pieza(filas[0], [_jpeg()], PW.fondo_kv(_png())).tobytes()
    assert PW.portada([_jpeg()], 1).tobytes() == PW.portada([_jpeg()], 1, None).tobytes()
    assert PW.cierre().tobytes() == PW.cierre(None).tobytes() and PW.cierre().tobytes() != PW.cierre(PW.fondo_kv(_png((250, 0, 0)))).tobytes()


# ---------------------------------------------------------------------------- la plantilla de Mi Promo
FONDO_PLANTILLA = (240, 244, 229)          # el crema a verde agua de las piezas del equipo, a lo ancho del lienzo


def test_la_plantilla_es_un_fondo_limpio_del_tamano_de_la_pieza():
    """Dos imágenes de 1080 x 566 con solo el degradado y las nubes turquesa: nada de texto, podio, productos ni logos."""
    assert PS.plantilla_disponible()
    for clave in ("bodegon", "portada"):
        datos = PS._plantilla_bytes(clave)
        im = Image.open(io.BytesIO(datos)).convert("RGB")
        assert im.size == (1080, 566) and len(datos) < 200_000
        assert _cerca(im.getpixel((540, 12)), FONDO_PLANTILLA, 10) and _cerca(im.getpixel((8, 560)), (244, 245, 229), 10) and _cerca(im.getpixel((1070, 8)), (203, 236, 226), 10)
        import numpy as np
        px = [tuple(x) for x in np.asarray(im).reshape(-1, 3).tolist()]
        turquesa = sum(1 for r, g, b in px if r < g - 25 and r < b - 25)
        otros = [p for p in px if not (p[2] >= 200 and p[1] >= 220) and not (p[0] < p[1] - 25 and p[0] < p[2] - 25)]      # ni fondo claro ni turquesa: textos, sombras, logos
        assert 20_000 < turquesa < 150_000, (clave, turquesa)
        assert len(otros) < 1500, (clave, len(otros))                       # solo los bordes suavizados de las nubes
    # la composición de las piezas reales del equipo: la nube de arriba a la izquierda y la nube grande a la derecha (piezas) o abajo (portada)
    teal = lambda px: px[0] < px[1] - 25 and px[0] < px[2] - 25
    piezas, portada = (Image.open(io.BytesIO(PS._plantilla_bytes(k))).convert("RGB") for k in ("bodegon", "portada"))
    assert teal(piezas.getpixel((190, 20))) and not teal(piezas.getpixel((60, 20))) and teal(piezas.getpixel((1040, 330))) and not teal(piezas.getpixel((700, 330)))
    assert teal(portada.getpixel((170, 20))) and not teal(portada.getpixel((400, 20))) and teal(portada.getpixel((700, 500))) and not teal(portada.getpixel((700, 300)))
    assert PS.plantilla("cierre") is None and PS.plantilla("portada")[1] == PS.PLANTILLA_NOMBRE == PS.plantilla(3)[1]
    assert PS.plantilla("portada")[0] != PS.plantilla(3)[0]                  # la portada tiene su propia nube


def test_usar_la_plantilla_arma_el_cuadro_con_ella_en_las_piezas_y_la_portada_pero_no_en_el_cierre(mundo, descargas_falsas):
    c = mundo["luisa"]
    cid = _subir(c, FILAS[:4])
    d = c.get(f"/api/puntos/cuadros/{cid}").json()
    assert d["plantilla"]["id"] == 0 and d["plantilla"]["nombre"] == "Plantilla Mi Promo"           # la pantalla la ofrece desde la pregunta
    assert c.get(f"/api/puntos/cuadros/{cid}/kv/0").headers["content-type"] == "image/jpeg"           # y se ve antes de elegirla
    assert c.post(f"/api/puntos/cuadros/{cid}/kv", data={"plantilla": "1"}, headers=H).json() == {"ok": True}
    assert _esperar(c, cid)["estado"] == "listo"
    d = c.get(f"/api/puntos/cuadros/{cid}").json()
    assert d["con_kv"] is True and d["kvs"] == [] and d["asignacion"] == {"portada": 0, "cierre": None, "dinamicas": {"1": 0, "2": 0, "3": 0, "4": 0}}
    fila = next(x for x in c.get("/api/puntos/cuadros").json() if x["id"] == cid)
    assert fila["kv"] is True and fila["solo_plantilla"] is True and d["solo_plantilla"] is True       # la lista y el resumen dicen «con la plantilla», no «con KV»
    ppt = c.get(f"/api/puntos/cuadros/{cid}/ppt").content
    portada, cierre = _bodegones(ppt)["portada"]
    piezas = _bodegones(ppt)["piezas"]
    assert len(piezas) == 4
    for im in [portada] + piezas:
        assert _cerca(_franja(im), FONDO_PLANTILLA, 10), _franja(im)                                 # el fondo es el de la plantilla, no el liso
    assert _cerca(_franja(cierre), (0x19, 0xB5, 0xC5))                                               # el cierre sigue turquesa
    turquesa = lambda p: p[0] < p[1] - 25 and p[0] < p[2] - 25
    assert turquesa(piezas[0].getpixel((1040, 540))) and turquesa(portada.getpixel((600, 560)))      # las nubes: la grande a la derecha en las piezas y abajo en la portada
    assert not turquesa(piezas[0].getpixel((700, 12))) and not turquesa(portada.getpixel((200, 560)))   # y el resto es fondo claro
    notas = [sl.notes_slide.notes_text_frame.text for sl in Presentation(io.BytesIO(ppt)).slides if sl.has_notes_slide]
    assert sum("KV de fondo: Plantilla Mi Promo" in n for n in notas) == 1 and sum("KV de la portada de fondo: Plantilla Mi Promo" in n for n in notas) == 1


def test_al_subir_kv_las_piezas_sin_kv_llevan_la_plantilla_y_se_puede_cambiar_en_el_selector(mundo, descargas_falsas):
    c = mundo["luisa"]
    cid = _subir(c, FILAS[:4])
    d = _kvs(c, cid, ("Suavizantes.png", _png((10, 200, 10)))).json()
    assert d["asignacion"]["dinamicas"]["1"] == 1 and set(list(d["asignacion"]["dinamicas"].values())[1:]) == {0} and d["asignacion"]["portada"] == 0     # el nombre solo dice la 1
    assert _asignar(c, cid, cierre=0).status_code == 422                                              # el cierre no lleva plantilla
    assert _asignar(c, cid, portada=0, dinamicas={"1": 1, "2": 0, "3": None, "4": 0}).status_code == 200
    assert _esperar(c, cid)["estado"] == "listo"
    d = c.get(f"/api/puntos/cuadros/{cid}").json()
    assert d["asignacion"] == {"portada": 0, "cierre": None, "dinamicas": {"1": 1, "2": 0, "3": None, "4": 0}} and [k["nombre"] for k in d["kvs"]] == ["Suavizantes.png"]
    piezas = _bodegones(c.get(f"/api/puntos/cuadros/{cid}/ppt").content)["piezas"]
    assert _cerca(_franja(piezas[0]), (10, 200, 10)) and _cerca(_franja(piezas[1]), FONDO_PLANTILLA, 10) and _cerca(_franja(piezas[3]), FONDO_PLANTILLA, 10)
    assert not _cerca(_franja(piezas[2]), FONDO_PLANTILLA, 10) and not _cerca(_franja(piezas[2]), (10, 200, 10))      # la 3 se dejó sin KV: fondo liso
    assert d["solo_plantilla"] is False                                                                # con un KV de la persona ya no es «solo la plantilla»


def test_la_pregunta_del_kv_pide_una_sola_cosa_y_solo_con_permiso(mundo, descargas_falsas):
    c = mundo["luisa"]
    cid = _subir(c)
    assert c.post(f"/api/puntos/cuadros/{cid}/kv", data={"plantilla": "1", "sin_kv": "1"}, headers=H).status_code == 422
    assert c.post(f"/api/puntos/cuadros/{cid}/kv", data={}, headers=H).status_code == 422
    assert _kvs(c, cid, ("a.png", _png())).status_code == 200
    assert c.post(f"/api/puntos/cuadros/{cid}/kv", files=[("kv", ("a.png", _png(), "image/png"))], data={"plantilla": "1"}, headers=H).status_code == 422
    for quien in ("ana", "bea"):
        assert mundo[quien].post(f"/api/puntos/cuadros/{cid}/kv", data={"plantilla": "1"}, headers=H).status_code == 403
        assert mundo[quien].get("/api/puntos/plantillas").status_code == 403 and mundo[quien].get(f"/api/puntos/cuadros/{cid}/kv/0").status_code == 403
    assert TestClient(app).post(f"/api/puntos/cuadros/{cid}/kv", data={"plantilla": "1"}, headers=H).status_code == 401
    assert c.post(f"/api/puntos/cuadros/{cid}/kv", data={"plantilla": "1"}).status_code == 403            # sin la cabecera anti-CSRF
    assert c.post(f"/api/puntos/cuadros/99999/kv", data={"plantilla": "1"}, headers=H).status_code == 404
    assert c.post(f"/api/puntos/cuadros/{cid}/kv", data={"plantilla": "1"}, headers=H).status_code == 200            # desde la asignación también se puede cambiar de idea
    assert _esperar(c, cid)["estado"] == "listo"
    assert c.post(f"/api/puntos/cuadros/{cid}/kv", data={"plantilla": "1"}, headers=H).status_code == 409           # y se responde una sola vez
    acc = [(a["accion"], a["detalle"]) for a in mundo["admin"].get("/api/auditoria?usuario=luisa").json()]
    assert ("puntos_kv", "plantilla Mi Promo") in acc


def test_las_plantillas_se_pueden_bajar_para_usarlas_fuera(mundo):
    r = mundo["luisa"].get("/api/puntos/plantillas")
    assert r.status_code == 200 and r.headers["content-type"] == "application/zip" and "Plantillas%20Mi%20Promo.zip" in r.headers["content-disposition"]
    with zipfile.ZipFile(io.BytesIO(r.content)) as z:
        assert sorted(z.namelist()) == ["Plantilla Mi Promo, piezas.jpg", "Plantilla Mi Promo, portada.jpg"]
        assert all(Image.open(io.BytesIO(z.read(n))).size == (1080, 566) for n in z.namelist())


def test_la_vista_previa_de_la_plantilla_se_ve_antes_de_elegirla_y_pide_sesion(mundo):
    c = mundo["luisa"]
    for clave in ("piezas", "portada"):
        r = c.get(f"/api/puntos/plantilla/{clave}")
        assert r.status_code == 200 and r.headers["content-type"] == "image/jpeg"
        ancho, alto = Image.open(io.BytesIO(r.content)).size
        assert ancho <= 520 and abs(ancho / alto - 1080 / 566) < 0.02                                   # la misma proporción de la pieza
    assert c.get("/api/puntos/plantilla/cierre").status_code == 404                                    # el cierre no tiene plantilla
    assert TestClient(app).get("/api/puntos/plantilla/piezas").status_code == 401                      # sin sesión
    assert mundo["ana"].get("/api/puntos/plantilla/piezas").status_code == 403                         # sin el módulo de Puntos


def test_si_el_proceso_se_interrumpe_no_queda_procesando_para_siempre(mundo):
    with PS.db() as c:
        cid = c.execute("INSERT INTO cuadro(nombre,archivo,ruta,creado_por,creado_en,estado) VALUES('x','x.xlsx','',1,?, 'procesando')", (time.time(),)).lastrowid
        PS.al_arrancar(c)
    e = mundo["luisa"].get(f"/api/puntos/cuadros/{cid}/estado").json()
    assert e["estado"] == "error" and "reinició" in e["mensaje"]


def test_el_servidor_no_depende_de_librerias_que_no_instala():
    """httpx solo está en el equipo de desarrollo (lo usa TestClient); el servidor no lo trae. Si el código de la plataforma lo importa, no arranca."""
    import re
    reqs = (Path(__file__).resolve().parent.parent / "requirements.txt").read_text().lower()
    ajenas = [m for m in ("httpx", "requests", "aiohttp") if m not in reqs]
    for f in (Path(__file__).resolve().parent.parent / "backend").rglob("*.py"):
        for m in ajenas:
            assert not re.search(rf"^\s*(import|from)\s+{m}\b", f.read_text(encoding="utf-8"), re.M), f"{f.name} importa {m}, que el servidor no instala"
