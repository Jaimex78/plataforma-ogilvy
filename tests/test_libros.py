"""Libro de matrices: cada hoja es una matriz. Se publican por separado, se pueden volver a subir sin duplicar
y solo se agrega lo nuevo o lo que cambió. Libro sintético, no necesita datos del cliente.
  .venv/bin/python -m pytest tests/test_libros.py -s"""
import io
import json
import os
import tempfile
from pathlib import Path

import openpyxl
import pytest

TMP = tempfile.mkdtemp()
os.environ["TARJETA_DATA"] = TMP

from fastapi.testclient import TestClient  # noqa: E402
from backend.main import app  # noqa: E402

H = {"X-PP": "1"}
CLAVE = "Ogilvy-Tarjeta-2026x"
COLS = ["nomenclatura", "producto", "vigencia", "estatus", "tmc_dto"]


def libro(hojas: dict, nombre="Libro.xlsx"):
    """hojas: {titulo: [filas]} (cada fila = lista) o {titulo: None} para una hoja que no es matriz."""
    wb = openpyxl.Workbook()
    wb.remove(wb.active)
    for t, filas in hojas.items():
        ws = wb.create_sheet(t)
        if filas is None:
            ws.append(["notas", "x"])
            continue
        ws.append(COLS)
        for f in filas:
            ws.append(f)
    b = io.BytesIO()
    wb.save(b)
    return b.getvalue()


def filas(prefijo, cad, fecha, n, vig, dto=30):
    return [[f"{prefijo}-{cad}-{fecha}-{i:03d}", f"Producto {i}", vig, "OK", dto] for i in range(1, n + 1)]


@pytest.fixture(scope="module")
def mundo():
    with TestClient(app):
        pass
    tmp = next(l.split(":", 1)[1].strip() for l in (Path(TMP) / "ADMIN-INICIAL.txt").read_text().splitlines() if l.startswith("Contraseña"))

    def entrar(u, clave, nueva=None):
        c = TestClient(app)
        r = c.post("/api/login", json={"usuario": u, "clave": clave}, headers=H)
        assert r.status_code == 200, r.text
        c.headers["Authorization"] = "Bearer " + r.json()["token"]
        if r.json()["debe_cambiar"]:
            rc = c.post("/api/cambiar-clave", json={"actual": clave, "nueva": nueva or CLAVE}, headers=H)
            c.headers["Authorization"] = "Bearer " + rc.json()["token"]
        return c
    admin = entrar("admin", tmp)
    for u, rol in (("ana", "tarjeta"), ("carla", "catalogos")):
        assert admin.post("/api/usuarios", json={"usuario": u, "nombre": u.capitalize(), "rol": rol, "clave": "Temporal-2026a"}, headers=H).status_code == 200
    return {"ana": entrar("ana", "Temporal-2026a"), "carla": entrar("carla", "Temporal-2026a")}


def post(c, ruta, datos, **form):
    return c.post(f"/api/biblioteca/libro{ruta}", files={"archivo": ("Libro Jumbo.xlsx", datos)}, data=form, headers=H)


def lista(c, cadena="jumbo"):
    return c.get(f"/api/biblioteca?cadena={cadena}", headers=H).json()


def test_cada_hoja_es_una_matriz(mundo):
    carla, ana = mundo["carla"], mundo["ana"]
    v1 = libro({
        "Hoja 1": filas("FAJ", "MIJ", "260831", 5, "18 AL 20 SEPTIEMBRE"),
        "Hoja 2": filas("ELE", "MIJ", "260831", 3, "18 AL 20 DE SEPTIEMBRE"),
        "Hoja 3": filas("FAJ", "MIJ", "260907", 4, "24 DE SEPTIEMBRE AL 18 DE OCTUBRE"),
        "Notas": None,                                                          # no es matriz: se ignora
        "Hoja 4": filas("FAJ", "MIJ", "260907", 2, "17 OCTURBE"),               # typo en el mes
    })
    a = post(carla, "/analizar", v1)
    assert a.status_code == 200, a.text
    hojas = {h["hoja"]: h for h in a.json()["hojas"]}
    assert set(hojas) == {"Hoja 1", "Hoja 2", "Hoja 3", "Hoja 4"}
    assert hojas["Hoja 1"]["nombre"] == "Hoja 1" and hojas["Hoja 1"]["mes"] == 9          # el nombre es el de la hoja
    assert hojas["Hoja 2"]["nombre"] == "Hoja 2" and hojas["Hoja 2"]["cadena"] == "jumbo"
    assert hojas["Hoja 3"]["mes"] == 9                                          # "24 de septiembre al 18 de octubre": empieza en septiembre
    assert hojas["Hoja 4"]["mes"] == 10                                         # "octurbe" se entiende
    assert all(h["accion"] == "nueva" for h in hojas.values())
    # sin confirmar no se publica; Tarjeta no sube libros
    assert post(carla, "", v1, aprobada="0").status_code == 422
    assert post(ana, "", v1, aprobada="1").status_code == 403
    r = post(carla, "", v1, aprobada="1").json()
    assert len(r["nuevas"]) == 4 and not r["actualizadas"] and not r["sin_cambios"]
    ms = lista(ana)
    assert len(ms) == 4 and {m["hoja"] for m in ms} == {"Hoja 1", "Hoja 2", "Hoja 3", "Hoja 4"}
    assert {m["filas"] for m in ms} == {5, 3, 4, 2}
    assert lista(ana, "metro") == []


def test_resubir_no_duplica_y_agrega_lo_nuevo(mundo):
    carla, ana = mundo["carla"], mundo["ana"]
    antes = {m["hoja"]: m for m in lista(ana)}
    # el equipo renombra una matriz a mano: esa edición se respeta
    h1 = antes["Hoja 1"]
    assert carla.put(f"/api/biblioteca/{h1['id']}", json={"nombre": "Octavilla 18 al 20 de septiembre", "mes": 9, "anio": 2026}, headers=H).status_code == 200
    v2 = libro({
        "Hoja 1": filas("FAJ", "MIJ", "260831", 5, "18 AL 20 SEPTIEMBRE"),                 # igual
        "Hoja 2": filas("ELE", "MIJ", "260831", 4, "18 AL 20 DE SEPTIEMBRE"),              # cambió (4 filas)
        "Hoja 3": filas("FAJ", "MIJ", "260907", 4, "24 DE SEPTIEMBRE AL 18 DE OCTUBRE"),  # igual
        "Hoja 4": filas("FAJ", "MIJ", "260907", 2, "17 OCTURBE"),                          # igual
        "Hoja 5": filas("OTR", "MIJ", "260921", 6, "09 AL 12 OCTUBRE"),                    # nueva
    })
    a = {h["hoja"]: h["accion"] for h in post(carla, "/analizar", v2).json()["hojas"]}
    assert a == {"Hoja 1": "igual", "Hoja 2": "actualiza", "Hoja 3": "igual", "Hoja 4": "igual", "Hoja 5": "nueva"}
    r = post(carla, "", v2, aprobada="1", hojas=json.dumps(["Hoja 2", "Hoja 5"])).json()
    assert len(r["nuevas"]) == 1 and len(r["actualizadas"]) == 1 and not r["sin_cambios"]
    r = post(carla, "", v2, aprobada="1").json()            # todas otra vez: no cambia nada
    assert not r["nuevas"] and not r["actualizadas"] and len(r["sin_cambios"]) == 5
    despues = {m["hoja"]: m for m in lista(ana)}
    assert len(despues) == 5
    assert despues["Hoja 1"]["nombre"] == "Octavilla 18 al 20 de septiembre"   # el nombre editado se respeta
    assert despues["Hoja 2"]["filas"] == 4 and despues["Hoja 5"]["nombre"] == "Hoja 5"
    assert {m["id"] for m in antes.values()} <= {m["id"] for m in despues.values()}


def test_el_nombre_es_el_de_la_hoja_sin_inventar(mundo):
    carla = mundo["carla"]
    v = libro({"Jumbo Matriz Electro Biblia Ini": filas("ELE", "MIJ", "261001", 3, "02 AL 04 DE OCTUBRE"),
               "Hoja 317": filas("FAJ", "MIJ", "261203", 4, "03 AL 20 DICIEMBRE 2026")})
    r = post(carla, "", v, aprobada="1").json()
    assert sorted(r["nuevas"]) == ["Hoja 317", "Jumbo Matriz Electro Biblia Ini"]        # tal cual se llaman en el libro
    # la misma hoja en el libro de Metro conserva su nombre: la cadena las separa
    m = libro({"Hoja 317": filas("OTR", "MIM", "261203", 2, "03 AL 20 DICIEMBRE 2026")})
    r = carla.post("/api/biblioteca/libro", files={"archivo": ("Copia de Metro Matrices.xlsx", m)}, data={"aprobada": "1"}, headers=H).json()
    assert r["nuevas"] == ["Hoja 317"]
    # otro libro de Jumbo con una hoja que se llama igual pero trae otra cosa: se distingue con un número
    v2 = libro({"Hoja 317": filas("FAJ", "MIJ", "270101", 5, "05 AL 10 ENERO 2027")})
    r = post(carla, "", v2, aprobada="1").json()
    assert r["nuevas"] == ["Hoja 317 (2)"]
    # el listado cuenta de dónde salió
    m317 = [x for x in lista(carla) if x["nombre"] == "Hoja 317"][0]
    assert m317["hoja"] == "Hoja 317" and m317["libro"] == "Libro Jumbo.xlsx"


def test_renombrar_las_que_ya_tenian_nombre_armado(mundo):
    from backend.core import biblioteca as B
    from backend.db.conexion import db
    carla = mundo["carla"]
    v = libro({"Hoja 801": filas("FAJ", "MIJ", "261203", 4, "03 AL 20 DICIEMBRE 2026"), "Hoja 802": filas("ELE", "MIJ", "261203", 3, "03 AL 20 DICIEMBRE 2026"),
               "Hoja 803": filas("OTR", "MIJ", "261203", 2, "05 AL 07 DICIEMBRE 2026")})
    post(carla, "", v, aprobada="1")
    ms = {m["hoja"]: m for m in lista(carla)}
    with db() as c:   # como quedaron las de antes: dos con el nombre armado por la plataforma y una renombrada por una persona
        for hoja, nombre in (("Hoja 801", "FAJ · 03 al 20 diciembre 2026"), ("Hoja 802", "Electro · 03 al 20 diciembre 2026"), ("Hoja 803", "Mi matriz especial")):
            c.execute("UPDATE biblioteca SET nombre=? WHERE id=?", (nombre, ms[hoja]["id"]))
    vista = B.renombrar_a_hoja(aplicar=False)
    por_id = {x["id"]: x for x in vista["renombradas"]}
    assert por_id[ms["Hoja 801"]["id"]]["despues"] == "Hoja 801" and por_id[ms["Hoja 802"]["id"]]["despues"] == "Hoja 802"
    assert any(x["id"] == ms["Hoja 803"]["id"] for x in vista["editadas_a_mano"])
    assert "FAJ · 03 al 20 diciembre 2026" in {m["nombre"] for m in lista(carla)}                 # la vista previa no cambia nada
    B.renombrar_a_hoja(aplicar=True)
    nombres = {m["hoja"]: m["nombre"] for m in lista(carla)}
    assert nombres["Hoja 801"] == "Hoja 801" and nombres["Hoja 802"] == "Hoja 802" and nombres["Hoja 803"] == "Mi matriz especial"
    assert nombres["Hoja 1"] == "Octavilla 18 al 20 de septiembre"                                 # lo que una persona puso, intacto
    assert B.renombrar_a_hoja(aplicar=True)["renombradas"] == []                                   # repetirlo no cambia nada


def test_la_hoja_elegida_llega_al_trabajo_con_sus_filas(mundo):
    ana = mundo["ana"]
    t = ana.post("/api/trabajos", json={"cadena": "jumbo"}, headers=H).json()["id"]
    m = next(m for m in lista(ana) if m["hoja"] == "Hoja 3")
    assert ana.put(f"/api/trabajos/{t}/matriz", json={"matriz_id": m["id"]}, headers=H).status_code == 200
    assert ana.get(f"/api/trabajos/{t}", headers=H).json()["matriz"]["nombre"] == m["nombre"]


def test_cadenas_separadas_en_un_libro_de_metro(mundo):
    carla, ana = mundo["carla"], mundo["ana"]
    v = libro({"Hoja 270": filas("OTR", "MIM", "260831", 7, "18 AL 20 SEPTIEMBRE")})
    r = carla.post("/api/biblioteca/libro", files={"archivo": ("Copia de Metro Matrices.xlsx", v)}, data={"aprobada": "1"}, headers=H).json()
    assert len(r["nuevas"]) == 1
    assert "Hoja 270" in [m["hoja"] for m in lista(ana, "metro")]
    assert "Hoja 270" not in {m["hoja"] for m in lista(ana, "jumbo")}


def test_libro_sin_matrices(mundo):
    r = post(mundo["carla"], "/analizar", libro({"Notas": None}))
    assert r.status_code == 422 and "nomenclatura" in r.json()["detail"]
