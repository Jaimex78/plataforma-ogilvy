"""El volante de Metro viene en dos PDF («Tiro» y «Retiro») y su matriz es la del volante, no la de la octavilla de la misma semana.
Prueba de punta a punta con PDF, capturas y matrices sintéticos (no necesita datos del cliente), sin OCR, como en el servidor.
  .venv/bin/python -m pytest tests/test_cruce_volante.py"""
import io
import os
import tempfile
import time
import zipfile
from pathlib import Path

import openpyxl
import pymupdf
import pytest

TMP = tempfile.mkdtemp()
os.environ["TARJETA_DATA"] = TMP

from fastapi.testclient import TestClient  # noqa: E402
from backend.core import ocr, pdfs, sugerir  # noqa: E402
from backend.main import app  # noqa: E402

H = {"X-PP": "1"}
COLS = ["pagina", "nomenclatura", "producto", "vigencia", "estatus", "tmc_dto"]
R = pymupdf.Rect(100, 100, 420, 300)           # la «dinámica» de cada página: de ahí salen las capturas


def _pdf(ruta: Path, producto: str, pct: str, color, paginas=1):
    doc = pymupdf.open()
    for k in range(paginas):
        pag = doc.new_page(width=800, height=752)
        for i, col in enumerate(((0.9, 0.3, 0.3), (0.2, 0.6, 0.9), (0.3, 0.8, 0.4), (0.9, 0.8, 0.2))):     # ruido distinto en cada página
            pag.draw_rect(pymupdf.Rect(20 + 150 * i + 40 * k, 340 + 25 * i, 150 + 150 * i + 40 * k, 440 + 25 * i), color=None, fill=col)
        pag.draw_rect(R, color=None, fill=color)
        pag.insert_text((112, 160), pct, fontsize=30)
        pag.insert_text((112, 220), producto, fontsize=13)
    doc.save(ruta)
    return doc


def _captura(pdf: Path) -> bytes:
    with pymupdf.open(pdf) as d:
        return d[0].get_pixmap(dpi=72, clip=R).tobytes("png")


def _libro() -> bytes:
    wb = openpyxl.Workbook()
    wb.remove(wb.active)
    hojas = {
        "Metro Matriz Biblia Inicial Octavilla 22 al 25 Octubre 2026": [[1, "OTR-MIM-261005-021", "Jabón Palmolive granada", "22 AL 25 OCTUBRE", "OK", None]],
        "Metro Matriz Biblia Inicial Volante 22 al 25 Octubre 2026": [
            [1, "OTR-MIM-261005-074", "En aceite Gourmet multiusos, Olivetto y Diana", "22 AL 25 OCTUBRE", "OK", 30.0],
            [2, "OTR-MIM-261005-040", "En desodorantes, cuidado facial y cremas corporales", "22 AL 25 OCTUBRE", "OK", 25.0]],
        "Metro Matriz Biblia Inicial Octavilla 16 al 18 Octubre 2026": [[1, "OTR-MIM-260928-032", "Producto de otra semana", "16 AL 18 OCTUBRE", "OK", None]],
    }
    for t, filas in hojas.items():
        ws = wb.create_sheet(t)
        ws.append(COLS)
        for f in filas:
            ws.append(f)
    b = io.BytesIO()
    wb.save(b)
    return b.getvalue()


def _entrar(usuario, clave, nueva=None):
    c = TestClient(app)
    r = c.post("/api/login", json={"usuario": usuario, "clave": clave}, headers=H)
    assert r.status_code == 200, r.text
    c.headers["Authorization"] = "Bearer " + r.json()["token"]
    if r.json()["debe_cambiar"]:
        rc = c.post("/api/cambiar-clave", json={"actual": clave, "nueva": nueva or "Ogilvy-Prueba-2026x"}, headers=H)
        c.headers["Authorization"] = "Bearer " + rc.json()["token"]
    return c


@pytest.fixture(scope="module")
def mundo():
    with TestClient(app):
        pass
    tmp = next(l.split(":", 1)[1].strip() for l in (Path(TMP) / "ADMIN-INICIAL.txt").read_text().splitlines() if l.startswith("Contraseña"))
    admin = _entrar("admin", tmp)
    for u, rol in (("ana", "tarjeta"), ("carla", "catalogos")):
        assert admin.post("/api/usuarios", json={"usuario": u, "nombre": u.capitalize(), "rol": rol, "clave": "Temporal-2026a"}, headers=H).status_code == 200
    carla = _entrar("carla", "Temporal-2026a")
    r = carla.post("/api/biblioteca/libro", files={"archivo": ("Metro Matrices 15.xlsx", _libro())}, data={"aprobada": "1"}, headers=H)
    assert r.status_code == 200, r.text
    ana = _entrar("ana", "Temporal-2026a")
    ids = {m["nombre"]: m["id"] for m in ana.get("/api/biblioteca?cadena=metro").json()}
    return {"ana": ana, "ids": ids}


# ----------------------------------------------------------------------------- unidades
def test_dos_pdf_de_una_pagina_nunca_comparten_numero(tmp_path):
    for nombre in ("Tiro Volante Food 22 al 25 de octubre de 2026.pdf", "Retiro Volante Food 22 al 25 de octubre de 2026.pdf"):
        _pdf(tmp_path / nombre, nombre, "10 %", (0.5, 0.5, 0.5))
    p = pdfs.cargar_paginas(sorted(tmp_path.glob("*.pdf")), "metro")
    assert [(x["pagina"], x["archivo"].split()[0]) for x in p] == [(1, "Tiro"), (2, "Retiro")]          # el frente es la 1 y el reverso, la 2
    # con número en el nombre manda el número; si dos lo repiten, el segundo recibe el primero libre
    d2 = tmp_path / "b"
    d2.mkdir()
    for nombre in ("P01_a.pdf", "P01_b.pdf", "P03_c.pdf", "sin numero.pdf"):
        _pdf(d2 / nombre, nombre, "10 %", (0.5, 0.5, 0.5))
    assert sorted((x["archivo"], x["pagina"]) for x in pdfs.cargar_paginas(sorted(d2.glob("*.pdf")), "jumbo")) == [("P01_a.pdf", 1), ("P01_b.pdf", 2), ("P03_c.pdf", 3), ("sin numero.pdf", 4)]
    # un PDF de varias páginas sigue numerando por página
    d3 = tmp_path / "c"
    d3.mkdir()
    _pdf(d3 / "todo.pdf", "x", "10 %", (0.5, 0.5, 0.5), paginas=3)
    assert [x["pagina"] for x in pdfs.cargar_paginas([d3 / "todo.pdf"], "jumbo")] == [1, 2, 3]


def test_la_sugerencia_distingue_el_volante_de_la_octavilla():
    mats = [{"id": 1, "nombre": "Jumbo Matriz Biblia Inicial Octavilla 22 al 25 Octubre 2026", "vigencias": ["22 AL 25 OCTUBRE"]},
            {"id": 2, "nombre": "Jumbo Matriz Biblia Inicial Volante 22 al 25 Octubre 2026", "vigencias": ["22 AL 25 OCTUBRE", "24 DE OCTUBRE"]},
            {"id": 3, "nombre": "Jumbo Matriz Electro Biblia Inicial Octavilla 22 al 25 de Octubre", "vigencias": ["22 AL 25 DE OCTUBRE"]},
            {"id": 4, "nombre": "Jumbo Matriz Biblia Inicial Volante 16 al 18 Octubre 2026", "vigencias": ["16 AL 18 OCTUBRE"]}]
    s = sugerir.sugerir(["P01_Volante_22-25_OCTUBRE_2026_VF.pdf", "P02_Volante_22-25_OCTUBRE_2026_VF.pdf"], "Del 22 al 25 de octubre de 2026", mats)
    assert s["id"] == 2 and "Volante" in s["motivo"] and "22 al 25" in s["motivo"]
    assert sugerir.sugerir(["Tiro Volante Food 22 al 25 de octubre de 2026.pdf"], "", mats)["id"] == 2          # Metro lo nombra de otra forma
    assert sugerir.sugerir(["volante.pdf"], "", mats) is None                                                    # sin fecha no se adivina
    assert sugerir.sugerir(["P01_Volante_5-9_NOVIEMBRE.pdf"], "", mats) is None                                  # ninguna matriz de esa fecha
    assert sugerir.sugerir(["P01_Octavilla_22-25.pdf"], "", mats[:1] + mats[2:3]) is None                        # dos casi iguales: mejor no sugerir que sugerir mal


# ----------------------------------------------------------------------------- de punta a punta
def test_el_volante_de_metro_con_tiro_y_retiro(mundo, monkeypatch):
    monkeypatch.setattr(ocr, "leer", lambda *a, **k: [])                        # el servidor no tiene OCR: todo se apoya en el PDF y en la matriz
    ana, ids = mundo["ana"], mundo["ids"]
    tiro, retiro = Path(TMP) / "Tiro Volante Food 22 al 25 de octubre de 2026.pdf", Path(TMP) / "Retiro Volante Food 22 al 25 de octubre de 2026.pdf"
    _pdf(tiro, "En aceite Gourmet multiusos, Olivetto y Diana", "20 % 30 %", (0.95, 0.85, 0.3))
    _pdf(retiro, "En desodorantes, cuidado facial y cremas corporales", "25 % 30 %", (0.4, 0.8, 0.9))
    tid = ana.post("/api/trabajos", json={"cadena": "metro"}, headers=H).json()["id"]
    r = ana.post(f"/api/trabajos/{tid}/capturas", files=[("archivos", ("metro1.png", _captura(tiro), "image/png")), ("archivos", ("metro2.png", _captura(retiro), "image/png"))], headers=H)
    assert len(r.json()["creadas"]) == 2
    z = io.BytesIO()
    with zipfile.ZipFile(z, "w") as zf:
        zf.write(tiro, tiro.name)
        zf.write(retiro, retiro.name)
    r = ana.post(f"/api/trabajos/{tid}/pdf", files=[("archivos", ("Metro del 22 al 25.zip", z.getvalue(), "application/zip"))], headers=H).json()
    assert r["cargados"][0]["paginas"] == 2
    # la plataforma sabe cuál es la matriz por el nombre de los PDF, y lo dice aunque se elija otra
    volante, octavilla = ids["Metro Matriz Biblia Inicial Volante 22 al 25 Octubre 2026"], ids["Metro Matriz Biblia Inicial Octavilla 22 al 25 Octubre 2026"]
    t = ana.get(f"/api/trabajos/{tid}").json()
    assert t["sugerida"]["id"] == volante and "Volante" in t["sugerida"]["motivo"] and t["matriz_id"] is None
    assert ana.put(f"/api/trabajos/{tid}/matriz", json={"matriz_id": octavilla}, headers=H).status_code == 200
    t = ana.get(f"/api/trabajos/{tid}").json()
    assert t["sugerida"]["id"] == volante and t["matriz_id"] == octavilla                               # elegida otra: el front avisa
    # con la matriz equivocada nada coincide: es lo que le pasó a quien lo probó con material real
    assert ana.post(f"/api/trabajos/{tid}/generar", headers=H).status_code == 200
    _esperar(ana, tid)
    assert {c["estado"] for c in ana.get(f"/api/trabajos/{tid}/capturas").json()} <= {"sin_cruce", "pendiente"}
    # con la del volante, cada captura va a su PDF y a su dinámica
    assert ana.put(f"/api/trabajos/{tid}/matriz", json={"matriz_id": volante}, headers=H).status_code == 200
    assert ana.get(f"/api/trabajos/{tid}").json()["sugerida"]["id"] == volante
    assert ana.post(f"/api/trabajos/{tid}/generar", headers=H).status_code == 200
    _esperar(ana, tid)
    caps = {c["nombre"]: c for c in ana.get(f"/api/trabajos/{tid}/capturas").json()}
    for nombre, nom, pagina, pdf in (("metro1.png", "OTR-MIM-261005-074", 1, "Tiro"), ("metro2.png", "OTR-MIM-261005-040", 2, "Retiro")):
        c = caps[nombre]
        assert c["estado"] == "confirmada" and c["decision"]["filas"] == [nom], (nombre, c["estado"], c.get("candidatas"))
        assert c["ubicacion"]["pagina"] == pagina and c["ubicacion"]["archivo"].startswith(pdf)


def _esperar(c, tid, seg=60):
    t0 = time.time()
    while time.time() - t0 < seg:
        e = c.get(f"/api/trabajos/{tid}/estado").json()
        if e["estado"] in ("revision", "error"):
            assert e["estado"] == "revision", e
            return
        time.sleep(0.3)
    raise AssertionError("no terminó")
