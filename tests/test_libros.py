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


def filas(prefijo, cad, fecha, n, vig, dto=30.0):   # decimales, como los entrega el .xlsx de Google Sheets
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


# ----------------------------------------------------------------------------- libros .ods: nombres de hoja completos
# Excel no admite nombres de hoja de más de 31 letras: al descargar de Google Sheets como .xlsx los largos se cortan y los repetidos
# pasan a «Hoja 270». El .ods conserva el nombre completo.
from xml.sax.saxutils import escape, quoteattr  # noqa: E402
import zipfile  # noqa: E402

NS = ('xmlns:office="urn:oasis:names:tc:opendocument:xmlns:office:1.0" xmlns:table="urn:oasis:names:tc:opendocument:xmlns:table:1.0" '
      'xmlns:text="urn:oasis:names:tc:opendocument:xmlns:text:1.0"')


def ods(hojas: dict) -> bytes:
    """Un .ods mínimo pero fiel a cómo lo escribe Google Sheets: tipos de celda, relleno repetido hasta el final de la hoja,
    filas vacías repetidas y espacios dentro del texto."""
    def celda(v):
        if v is None:
            return "<table:table-cell/>"
        if isinstance(v, (int, float)):
            return f'<table:table-cell office:value-type="float" office:value="{v}"><text:p>{v}</text:p></table:table-cell>'
        return f'<table:table-cell office:value-type="string"><text:p>{escape(str(v))}</text:p></table:table-cell>'
    cuerpo = ""
    for nombre, filas in hojas.items():
        cuerpo += f"<table:table table:name={quoteattr(nombre)}>"
        cuerpo += '<table:table-column table:number-columns-repeated="30"/>'
        for f in filas or [["notas", "x"]]:
            cuerpo += "<table:table-row>" + "".join(celda(v) for v in f) + '<table:table-cell table:number-columns-repeated="16000"/></table:table-row>'
        cuerpo += '<table:table-row table:number-rows-repeated="1048000"><table:table-cell table:number-columns-repeated="16384"/></table:table-row></table:table>'
    xml = f'<?xml version="1.0" encoding="UTF-8"?><office:document-content {NS} office:version="1.2"><office:body><office:spreadsheet>{cuerpo}</office:spreadsheet></office:body></office:document-content>'
    b = io.BytesIO()
    with zipfile.ZipFile(b, "w") as z:
        z.writestr("mimetype", "application/vnd.oasis.opendocument.spreadsheet", compress_type=zipfile.ZIP_STORED)
        z.writestr("content.xml", xml, compress_type=zipfile.ZIP_DEFLATED)
    return b.getvalue()


def datos_ods(hojas: dict):
    return {t: ([COLS] + f if f is not None else None) for t, f in hojas.items()}


def test_lector_ods(tmp_path):
    from backend.core import ods as O
    largo = "Metro Matriz Biblia Inicial Octavilla 18 al 20 Septiembre 2026"            # 62 letras: en .xlsx no cabe
    f = tmp_path / "libro.ods"
    f.write_bytes(ods({largo: [COLS, ["OTR-MIM-260828-001", "Aceite  Gourmet", "18 AL 20 SEPTIEMBRE", "OK", 30], ["OTR-MIM-260828-002", "Arroz", None, "OK", 12.5]]}))
    assert O.es_ods(f) and not O.es_ods(Path(__file__))
    (h,) = O.leer(f)
    assert h.title == largo and len(h.title) > 31                                       # el nombre completo
    filas = list(h.iter_rows(min_row=1, values_only=True))
    assert filas[0] == tuple(COLS) and filas[1][4] == 30 and isinstance(filas[1][4], float)  # 30.0, como lo entrega el .xlsx de Google
    assert filas[2][4] == 12.5 and filas[2][2] is None
    assert len(filas) < 50                                                              # el relleno hasta el final de la hoja no se expande
    # una hoja ordinaria también se lee por el lector de matrices
    from backend.core import matriz
    (m,) = matriz.leer_libro(f)
    assert m["hoja"] == largo and m["cadena"] == "metro" and len(m["filas"]) == 2
    # no es un ods
    malo = tmp_path / "x.ods"
    malo.write_bytes(b"PK\x03\x04 no es un zip")
    assert not O.es_ods(malo)


def test_libro_ods_conserva_los_nombres_completos(mundo):
    carla, ana = mundo["carla"], mundo["ana"]
    A = "Metro Matriz Biblia Inicial Octavilla 18 al 20 Septiembre 2026"
    B = "Metro Matriz Electro Biblia Inicial Octavilla 18 al 20 de Septiembre"
    libro_ods = ods(datos_ods({A: filas("OTR", "MIM", "261101", 3, "18 AL 20 SEPTIEMBRE"), B: filas("ELE", "MIM", "261101", 2, "18 AL 20 DE SEPTIEMBRE")}))
    a = carla.post("/api/biblioteca/libro/analizar", files={"archivo": ("Metro Matrices 14.ods", libro_ods)}, headers=H)
    assert a.status_code == 200, a.text
    j = a.json()
    assert j["formato"] == "ods" and j["nombres_cortados"] == [] and {h["nombre"] for h in j["hojas"]} == {A, B}
    r = carla.post("/api/biblioteca/libro", files={"archivo": ("Metro Matrices 14.ods", libro_ods)}, data={"aprobada": "1"}, headers=H)
    assert r.status_code == 200, r.text
    assert sorted(r.json()["nuevas"]) == sorted([A, B])
    assert {m["nombre"] for m in lista(ana, "metro")} >= {A, B}


def test_xlsx_cortado_avisa_y_el_ods_lo_arregla_sin_duplicar(mundo):
    carla, ana = mundo["carla"], mundo["ana"]
    A = "Metro Matriz Biblia Inicial Octavilla 02 al 04 Octubre 2026"
    B = "Metro Matriz Biblia Inicial Octavilla 09 al 12 Octubre 2026"          # al cortar a 31 letras, A y B quedarían iguales
    cortado = "Metro Matriz Biblia Inicial Oct"
    c1, c2 = filas("OTR", "MIM", "262001", 3, "02 AL 04 OCTUBRE"), filas("OTR", "MIM", "262002", 4, "09 AL 12 OCTUBRE")
    xlsx = libro({cortado: c1, "Hoja 400": c2})                                  # así baja de Google Sheets en .xlsx
    a = carla.post("/api/biblioteca/libro/analizar", files={"archivo": ("Metro Matrices 15.xlsx", xlsx)}, headers=H).json()
    assert a["formato"] == "xlsx" and set(a["nombres_cortados"]) == {cortado, "Hoja 400"}      # la plataforma avisa
    carla.post("/api/biblioteca/libro", files={"archivo": ("Metro Matrices 15.xlsx", xlsx)}, data={"aprobada": "1"}, headers=H)
    antes = {m["nombre"]: m["id"] for m in lista(ana, "metro")}
    assert cortado in antes and "Hoja 400" in antes
    n_antes = len(antes)
    # el mismo libro en .ods, con los nombres completos
    libro_ods = ods(datos_ods({A: c1, B: c2}))
    j = carla.post("/api/biblioteca/libro/analizar", files={"archivo": ("Metro Matrices 15.ods", libro_ods)}, headers=H).json()
    por = {h["hoja"]: h for h in j["hojas"]}
    assert por[A]["accion"] == "renombra" and por[A]["antes"] == cortado and por[B]["accion"] == "renombra" and por[B]["antes"] == "Hoja 400"
    r = carla.post("/api/biblioteca/libro", files={"archivo": ("Metro Matrices 15.ods", libro_ods)}, data={"aprobada": "1"}, headers=H).json()
    assert sorted(r["renombradas"]) == sorted([A, B]) and not r["nuevas"]
    despues = {m["nombre"]: m["id"] for m in lista(ana, "metro")}
    assert len(despues) == n_antes and despues[A] == antes[cortado] and despues[B] == antes["Hoja 400"]   # mismas matrices, nombre completo
    # volver a subir el .xlsx cortado no las degrada ni las duplica
    j = carla.post("/api/biblioteca/libro/analizar", files={"archivo": ("Metro Matrices 15.xlsx", xlsx)}, headers=H).json()
    assert {h["accion"] for h in j["hojas"]} == {"igual"}
    carla.post("/api/biblioteca/libro", files={"archivo": ("Metro Matrices 15.xlsx", xlsx)}, data={"aprobada": "1"}, headers=H)
    assert {m["nombre"]: m["id"] for m in lista(ana, "metro")} == despues
    # y el .ods otra vez ya no cambia nada
    j = carla.post("/api/biblioteca/libro/analizar", files={"archivo": ("Metro Matrices 15.ods", libro_ods)}, headers=H).json()
    assert {h["accion"] for h in j["hojas"]} == {"igual"}


def test_el_nombre_que_puso_una_persona_se_respeta_al_llegar_el_ods(mundo):
    carla, ana = mundo["carla"], mundo["ana"]
    corto, completo = "Hoja 410", "Metro Matriz Biblia Inicial Octavilla 16 al 18 Octubre 2026"
    f = filas("OTR", "MIM", "262101", 3, "16 AL 18 OCTUBRE")
    carla.post("/api/biblioteca/libro", files={"archivo": ("Metro Matrices 16.xlsx", libro({corto: f}))}, data={"aprobada": "1"}, headers=H)
    m = next(x for x in lista(ana, "metro") if x["nombre"] == corto)
    assert carla.put(f"/api/biblioteca/{m['id']}", json={"nombre": "Octavilla del 16", "mes": 10, "anio": 2026}, headers=H).status_code == 200
    libro_ods = ods(datos_ods({completo: f}))
    j = carla.post("/api/biblioteca/libro/analizar", files={"archivo": ("Metro Matrices 16.ods", libro_ods)}, headers=H).json()
    assert j["hojas"][0]["nombre"] == "Octavilla del 16"                          # no se le pisa el nombre a mano
    carla.post("/api/biblioteca/libro", files={"archivo": ("Metro Matrices 16.ods", libro_ods)}, data={"aprobada": "1"}, headers=H)
    assert {x["id"]: x["nombre"] for x in lista(ana, "metro")}[m["id"]] == "Octavilla del 16"


def test_si_hay_duda_no_se_empareja_y_los_nombres_no_se_pisan(mundo):
    carla, ana = mundo["carla"], mundo["ana"]
    mismas = filas("OTR", "MIM", "262201", 2, "20 AL 22 OCTUBRE")             # dos hojas con la misma primera nomenclatura
    r = carla.post("/api/biblioteca/libro", files={"archivo": ("Metro Matrices 17.ods", ods(datos_ods({"Hoja larga Uno": mismas, "Hoja larga Dos": mismas})))},
                   data={"aprobada": "1"}, headers=H).json()
    assert sorted(r["nuevas"]) == ["Hoja larga Dos", "Hoja larga Uno"]
    assert carla.post("/api/biblioteca/libro", files={"archivo": ("Metro Matrices 17.xlsx", libro({"Hoja 1": mismas, "Hoja 2": mismas}))},
                      data={"aprobada": "1"}, headers=H).status_code == 200


def test_ods_en_matriz_suelta(mundo):
    carla = mundo["carla"]
    d = ods(datos_ods({"Hoja larga de prueba": filas("OTR", "MIM", "262301", 2, "01 AL 02 NOVIEMBRE")}))
    a = carla.post("/api/biblioteca/analizar", files={"archivo": ("Metro Octavilla.ods", d)}, headers=H)
    assert a.status_code == 200 and a.json()["cadena"] == "metro" and a.json()["filas"] == 2


# ----------------------------------------------------------------------------- lo que mostraron los archivos reales de Google
def _libro_dos_formatos(hojas_xlsx: dict, hojas_ods: dict):
    return libro(hojas_xlsx), ods(datos_ods(hojas_ods))


def test_la_precision_de_google_y_las_celdas_vacias_no_cuentan_como_cambio(mundo):
    """El .xlsx de Google trae 809.2857142857143 (16 cifras) y su .ods 809.285714285714 (15); una celda vacía en uno es '' y en el otro None."""
    carla, ana = mundo["carla"], mundo["ana"]
    f_x = filas("OTR", "MIM", "263001", 3, "01 AL 03 NOVIEMBRE")
    f_o = [list(f) for f in f_x]
    f_x[0].append(809.2857142857143); f_o[0].append(809.285714285714)         # una columna más con decimales largos
    f_x[1].append(""); f_o[1].append(None)
    f_x[2].append(None); f_o[2].append(None)
    cols = COLS + ["pum"]
    xlsx = libro({"Hoja 500": []})  # hoja vacía para tener el tipo; se reemplaza abajo con los encabezados extendidos
    wb = openpyxl.Workbook(); wb.remove(wb.active); ws = wb.create_sheet("Hoja 500"); ws.append(cols)
    for f in f_x: ws.append(f)
    b = io.BytesIO(); wb.save(b)
    carla.post("/api/biblioteca/libro", files={"archivo": ("Metro Matrices 18.xlsx", b.getvalue())}, data={"aprobada": "1"}, headers=H)
    largo = "Metro Matriz Biblia Inicial Octavilla 01 al 03 Noviembre 2026"
    o = ods({largo: [cols] + f_o})
    j = carla.post("/api/biblioteca/libro/analizar", files={"archivo": ("Metro Matrices 18.ods", o)}, headers=H).json()
    assert [h["accion"] for h in j["hojas"]] == ["renombra"]                  # el mismo contenido: solo recibe su nombre completo


def test_hojas_copiadas_con_el_mismo_codigo_se_distinguen_por_su_tamano(mundo):
    """«Beauty Fest» (93 filas) y «Anchetas» (25) empiezan con la misma nomenclatura: no deben confundirse ni duplicarse."""
    carla, ana = mundo["carla"], mundo["ana"]
    grande = filas("FAJ", "MIJ", "263101", 6, "03 AL 20 DICIEMBRE 2026")
    chica = filas("FAJ", "MIJ", "263101", 2, "12 AL 29 NOVIEMBRE 2026")            # misma primera nomenclatura, otro tamaño
    carla.post("/api/biblioteca/libro", files={"archivo": ("Jumbo Matrices 18.xlsx", libro({"Hoja 600": grande, "Hoja 601": chica}))}, data={"aprobada": "1"}, headers=H)
    antes = {m["nombre"]: m["id"] for m in lista(ana, "jumbo")}
    grande2 = [list(f) for f in grande]; grande2[0][4] = 99.0                       # la grande cambió de contenido
    B, C = "Jumbo Matriz Biblia Inicial Folleto Beauty Fest del 03 al 20 diciembre 2026", "Jumbo Matriz Biblia Inicial Folleto Anchetas 12 al 29 de Noviembre 2026"
    o = ods(datos_ods({C: chica, B: grande2}))                                       # y en el libro vienen en otro orden
    j = {h["hoja"]: h for h in carla.post("/api/biblioteca/libro/analizar", files={"archivo": ("Jumbo Matrices 18.ods", o)}, headers=H).json()["hojas"]}
    assert j[B]["accion"] == "actualiza" and j[B]["antes"] == "Hoja 600"
    assert j[C]["accion"] == "renombra" and j[C]["antes"] == "Hoja 601"
    r = carla.post("/api/biblioteca/libro", files={"archivo": ("Jumbo Matrices 18.ods", o)}, data={"aprobada": "1"}, headers=H).json()
    assert not r["nuevas"]
    despues = {m["nombre"]: m["id"] for m in lista(ana, "jumbo")}
    assert despues[B] == antes["Hoja 600"] and despues[C] == antes["Hoja 601"] and len(despues) == len(antes)
    assert "Hoja 600" not in despues and "Hoja 601" not in despues


def test_hoja_con_solo_un_espacio_es_celda_vacia(tmp_path):
    from backend.core import ods as O
    f = tmp_path / "x.ods"
    f.write_bytes(ods({"Hoja larga de prueba": [["a", "b"], ["x", " "], [" ", "y"]]}))
    (h,) = O.leer(f)
    assert list(h.iter_rows(values_only=True)) == [("a", "b"), ("x", None), (None, "y")]


def test_el_sufijo_de_nombre_repetido_no_es_un_cambio(mundo):
    """Si ya había una matriz con ese nombre, la del libro queda «... (2)»; subir el libro otra vez no debe volver a proponer renombrarla."""
    carla, ana = mundo["carla"], mundo["ana"]
    N = "Jumbo Matriz Biblia Inicial Octavilla 18 al 20 Septiembre 2026 prueba de repetido"
    suelta = libro({"Hoja": filas("FAJ", "MIJ", "263201", 3, "18 AL 20 SEPTIEMBRE")})
    r = carla.post("/api/biblioteca", files={"archivo": (f"{N}.xlsx", suelta)}, data={"cadena": "jumbo", "mes": "9", "anio": "2026", "aprobada": "1"}, headers=H)
    assert r.status_code == 200, r.text
    o = ods(datos_ods({N: filas("FAJ", "MIJ", "263202", 4, "18 AL 20 SEPTIEMBRE")}))
    res = carla.post("/api/biblioteca/libro", files={"archivo": ("Jumbo Matrices 19.ods", o)}, data={"aprobada": "1"}, headers=H).json()
    assert res["nuevas"] == [N + " (2)"]
    j = carla.post("/api/biblioteca/libro/analizar", files={"archivo": ("Jumbo Matrices 19.ods", o)}, headers=H).json()
    assert [h["accion"] for h in j["hojas"]] == ["igual"] and j["hojas"][0]["antes"] is None
