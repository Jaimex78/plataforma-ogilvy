"""Puntos Cencosud · cuadro de materiales: del Excel del cliente a la PPT con wireframes y el .zip con las imágenes.
Sin red: las descargas se simulan. Lo que sí se prueba de verdad es que el servidor NO se deje usar para llegar a direcciones internas.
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
    assert _esperar(c, cid)["estado"] == "listo"
    d = c.get(f"/api/puntos/cuadros/{cid}").json()
    assert d["nombre"] == "Pauta Mi Promo Octubre 2026" and d["mes"] == "Octubre 2026"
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
