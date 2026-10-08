"""Subidas de capturas: cualquier formato de imagen (con la extensión equivocada o sin ninguna), .zip con carpetas,
archivos sin extensión dentro del .zip, y archivos que llegan al paso equivocado. No necesita datos del cliente.
  .venv/bin/python -m pytest tests/test_subidas.py -s"""
import io
import os
import tempfile
import zipfile
from pathlib import Path

import pytest
from PIL import Image

TMP = tempfile.mkdtemp()
os.environ["TARJETA_DATA"] = TMP

from fastapi.testclient import TestClient  # noqa: E402
from backend.main import app  # noqa: E402

H = {"X-PP": "1"}
CLAVE = "Ogilvy-Tarjeta-2026x"


def foto(formato, color=(200, 60, 20), tam=(120, 80), modo="RGB", **kw):
    b = io.BytesIO()
    Image.new(modo, tam, color).save(b, formato, **kw)
    return b.getvalue()


def zipear(archivos):
    b = io.BytesIO()
    with zipfile.ZipFile(b, "w") as z:
        for n, d in archivos.items():
            z.writestr(n, d)
    return b.getvalue()


def pdf_minimo():
    import pymupdf
    d = pymupdf.open()
    d.new_page().insert_text((72, 72), "hola")
    return d.tobytes()


@pytest.fixture(scope="module")
def ana():
    with TestClient(app):
        pass
    tmp = next(l.split(":", 1)[1].strip() for l in (Path(TMP) / "ADMIN-INICIAL.txt").read_text().splitlines() if l.startswith("Contraseña"))
    adm = TestClient(app)
    r = adm.post("/api/login", json={"usuario": "admin", "clave": tmp}, headers=H)
    adm.headers["Authorization"] = "Bearer " + r.json()["token"]
    if r.json()["debe_cambiar"]:
        rc = adm.post("/api/cambiar-clave", json={"actual": tmp, "nueva": CLAVE}, headers=H)
        adm.headers["Authorization"] = "Bearer " + rc.json()["token"]
    assert adm.post("/api/usuarios", json={"usuario": "ana", "nombre": "Ana", "rol": "tarjeta", "clave": "Temporal-2026a"}, headers=H).status_code == 200
    c = TestClient(app)
    r = c.post("/api/login", json={"usuario": "ana", "clave": "Temporal-2026a"}, headers=H)
    c.headers["Authorization"] = "Bearer " + r.json()["token"]
    if r.json()["debe_cambiar"]:
        rc = c.post("/api/cambiar-clave", json={"actual": "Temporal-2026a", "nueva": CLAVE}, headers=H)
        c.headers["Authorization"] = "Bearer " + rc.json()["token"]
    return c


@pytest.fixture()
def trabajo(ana):
    r = ana.post("/api/trabajos", json={"cadena": "jumbo"}, headers=H)
    assert r.status_code == 200, r.text
    return r.json()["id"]


def subir(ana, tid, paso, archivos):
    return ana.post(f"/api/trabajos/{tid}/{paso}", files=[("archivos", a) for a in archivos], headers=H).json()


def ver(ana, tid, cid):
    r = ana.get(f"/api/trabajos/{tid}/capturas/{cid}/imagen", headers=H)
    assert r.status_code == 200, r.text
    assert r.headers["content-type"] in ("image/png", "image/jpeg")
    Image.open(io.BytesIO(r.content)).load()  # el navegador la podría dibujar
    return r


def test_formatos_disfrazados_y_sin_extension(ana, trabajo):
    r = subir(ana, trabajo, "capturas", [
        ("a.png", foto("PNG")),
        ("b.png", foto("JPEG")),                      # JPEG con extensión .png
        ("c.png", foto("WEBP")),                      # WEBP con extensión .png
        ("d.png", foto("GIF", modo="P")),             # GIF con extensión .png
        ("sin_extension", foto("PNG", color=(1, 2, 3))),
        ("e.bmp", foto("BMP", color=(9, 9, 9))),
        ("f.tiff", foto("TIFF", color=(7, 7, 7))),
        ("g.png", foto("AVIF", color=(5, 5, 90))),    # AVIF con extensión .png
    ])
    assert not r["errores"], r["errores"]
    assert len(r["creadas"]) == 8
    for c in r["creadas"]:
        ver(ana, trabajo, c["id"])
    nombres = [c["nombre"] for c in r["creadas"]]
    assert all(n.lower().endswith((".png", ".jpg")) for n in nombres), nombres
    # PNG y JPG sanos pasan intactos; lo demás (WEBP, GIF, BMP, TIFF, AVIF) se convierte
    conv = {c["nombre"]: c["convertida"] for c in r["creadas"]}
    assert conv["a.png"] is False and conv["b.jpg"] is False and conv["sin_extension.png"] is False, conv
    assert sum(conv.values()) == 5, conv


def test_heic(ana, trabajo):
    pytest.importorskip("pillow_heif")
    import pillow_heif
    b = io.BytesIO()
    pillow_heif.from_pillow(Image.new("RGB", (64, 64), (10, 120, 200))).save(b, format="HEIF")
    r = subir(ana, trabajo, "capturas", [("IMG_0001.HEIC", b.getvalue()), ("foto.png", b.getvalue() + b"")])
    assert len(r["creadas"]) == 2, r
    for c in r["creadas"]:
        ver(ana, trabajo, c["id"])


def test_zip_con_carpetas_y_archivos_sin_extension(ana, trabajo):
    z = zipear({
        "correo/1.png": foto("PNG", color=(1, 1, 1)),
        "correo/img2": foto("JPEG", color=(2, 2, 2)),                 # sin extensión
        "correo/sub/3.webp": foto("WEBP", color=(3, 3, 3)),
        "__MACOSX/correo/._1.png": b"basura",
        "correo/.DS_Store": b"x",
        "correo/notas.txt": b"hola",
        "correo/dentro.zip": zipear({"4.jpg": foto("JPEG", color=(4, 4, 4))}),   # zip dentro del zip
    })
    r = subir(ana, trabajo, "capturas", [("Correo.zip", z)])
    assert not r["errores"], r["errores"]
    assert len(r["creadas"]) == 4, r["creadas"]
    for c in r["creadas"]:
        ver(ana, trabajo, c["id"])


def test_zip_sin_extension_y_zip_de_imagenes_en_el_paso_pdf(ana, trabajo):
    z = zipear({"x/uno": foto("PNG", color=(11, 1, 1)), "x/dos.jpeg": foto("JPEG", color=(12, 2, 2))})
    r = subir(ana, trabajo, "capturas", [("archivo_sin_nombre", z)])   # zip sin .zip
    assert len(r["creadas"]) == 2, r
    r = subir(ana, trabajo, "pdf", [("Jumbo.zip", zipear({"p/a": foto("PNG", color=(21, 1, 1)), "p/b.png": foto("PNG", color=(22, 1, 1))}))])
    assert r["redirigidos"] and r["redirigidos"][0]["paso"] == "capturas" and len(r["creadas"]) == 2, r
    assert not r["errores"]


def test_pdf_zip_sin_extension_y_pdfs_sin_extension_adentro(ana, trabajo):
    p = pdf_minimo()
    r = subir(ana, trabajo, "pdf", [("Jumbo", zipear({"P01_Jumbo": p, "P02_Jumbo.pdf": p}))])   # zip sin .zip, un PDF sin .pdf
    assert not r["errores"], r["errores"]
    assert r["cargados"] and r["cargados"][0]["paginas"] == 2
    r = subir(ana, trabajo, "pdf", [("solo", p)])        # PDF suelto sin extensión
    assert r["cargados"] and r["cargados"][0]["paginas"] == 1


def test_pdf_en_capturas_y_basura(ana, trabajo):
    r = subir(ana, trabajo, "capturas", [("P01_Jumbo.pdf", pdf_minimo()), ("notas.txt", b"hola mundo"), ("vacio.png", b"")])
    assert r["redirigidos"] and r["redirigidos"][0]["paso"] == "pdf"
    assert {e["archivo"] for e in r["errores"]} == {"notas.txt", "vacio.png"}


def test_captura_vieja_con_formato_raro_se_ve(ana, trabajo):
    """Archivos guardados antes de normalizar: el endpoint los convierte al vuelo."""
    from backend.db.conexion import db
    from backend import config
    ruta = config.UPLOADS / str(trabajo) / "capturas" / "vieja.png"
    ruta.parent.mkdir(parents=True, exist_ok=True)
    ruta.write_bytes(foto("WEBP"))
    with db() as c:
        a = c.execute("INSERT INTO archivo(campana_id,tipo,cadena,nombre,ruta,subido_por,subido_en) VALUES(?,?,?,?,?,1,0)",
                      (trabajo, "captura", "jumbo", "vieja.png", str(ruta))).lastrowid
        cid = c.execute("INSERT INTO captura(campana_id,archivo_id,nombre,cadena,hash) VALUES(?,?,?,?,?)",
                        (trabajo, a, "vieja.png", "jumbo", "hviejo")).lastrowid
    ver(ana, trabajo, cid)


def test_csp_deja_mostrar_imagenes_desde_blob(ana):
    """Las capturas se piden con fetch y se pintan desde un blob: si la CSP no lo permite, salen rotas."""
    csp = ana.get("/api/trabajos", headers=H).headers["content-security-policy"]
    img = next(d for d in csp.split(";") if d.strip().startswith("img-src"))
    assert "blob:" in img and "'self'" in img
