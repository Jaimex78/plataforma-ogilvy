"""Plantillas de Excel del plan de medios: las arma la plataforma con los mismos encabezados que sabe leer, y quien las baja las puede subir tal cual.
Corre solo (cada archivo de pruebas por separado)."""
import io
import json
from datetime import date

import openpyxl
import pytest
from test_plan import H, _usuario, admin  # noqa: F401
from backend import clientes
from backend.core import plan_excel as X, plan_plantillas as PL
from backend.db.conexion import db

XLSX = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"


def _leer(clave, marca, tmp_path, ejemplo):
    f = tmp_path / f"{clave}-{marca}-{int(ejemplo)}.xlsx"
    f.write_bytes(PL.construir(clave, marca, ejemplo))
    hoy = X.hoy_bogota()
    if clave == "electro":
        return X.limpiar(f, marca)
    if clave == "food":
        return X.limpiar_food(f, marca)
    return X.limpiar_mes(f, marca, date(hoy.year, hoy.month, 1))


@pytest.mark.parametrize("marca", ["metro", "jumbo"])
def test_cada_plantilla_con_ejemplo_la_lee_la_plataforma(marca, tmp_path):
    por = {}
    for clave in ("electro", "food", "mes"):
        if marca not in PL.PLANTILLAS[clave]["marcas"]:
            with pytest.raises(ValueError):
                PL.construir(clave, marca)
            continue
        r = _leer(clave, marca, tmp_path, ejemplo=True)
        assert r["ignoradas"] == [] and r["avisos"] == []                    # la hoja «Instrucciones» no se lee y no se avisa de ella
        por[clave] = {h["nombre"]: (h["tipo"], len(h["dinamicas"])) for h in r["hojas"]}
    assert por["electro"]["Comercial"] == ("spot", 2) and por["electro"]["Mail FDS"] == ("mail", 1) and por["electro"]["Radio Digital"] == ("radio_digital", 0)
    assert por["food"] == {"Food · TV": ("spot", 1), "Food · Cuña": ("cuna", 1), "Food · Digital": ("digital", 1), "Food · WhatsApp": ("whatsapp", 1)}
    if marca == "metro":
        assert sorted(t for t, _ in por["mes"].values()) == ["cuna", "spot"]


def test_una_plantilla_vacia_se_reconoce_aunque_no_tenga_filas(tmp_path):
    # Electro vacío: las hojas se leen (sin dinámicas); Food y el calendario dicen que no hay dinámicas, no que no encontraron la tabla
    assert {h["nombre"]: len(h["dinamicas"]) for h in _leer("electro", "metro", tmp_path, False)["hojas"]}["Comercial"] == 0
    with pytest.raises(ValueError, match="no hay dinámicas de Metro"):
        _leer("food", "metro", tmp_path, False)
    with pytest.raises(ValueError, match="no hay nada de Metro"):
        _leer("mes", "metro", tmp_path, False)


def test_los_encabezados_son_los_que_lee_la_plataforma(tmp_path):
    wb = openpyxl.load_workbook(io.BytesIO(PL.construir("electro", "metro")))
    assert wb.sheetnames[0] == "Instrucciones"
    for hoja, _, _ in PL.HOJAS_ELECTRO:
        ws = wb[hoja]
        fila = [c.value for c in ws[7]][1:]
        assert set(X._columnas(fila)) == {k for k, _ in X.CAMPOS}, hoja                       # no falta ni sobra ningún campo
        assert ws["E8"].number_format == "@" and ws.freeze_panes == "A8"                      # el EAN va como texto
    wb = openpyxl.load_workbook(io.BytesIO(PL.construir("food", "metro")))
    ws = wb["Propuesta Dinamica FDS"]
    assert {"bandera", "desc", "vigencia", "propuesta", "masivos", "digital", "dirigidas", "legales", "foto_ubic"} <= set(X._buscar_encabezado_food(ws)[1])
    wb = openpyxl.load_workbook(io.BytesIO(PL.construir("mes", "metro")))
    assert len(wb.sheetnames) == 3 and wb.sheetnames[0] == "Instrucciones"
    hoy = X.hoy_bogota()
    assert X._mes_de_hoja(wb.sheetnames[1], hoy.year) == (hoy.year, hoy.month)               # la hoja dice el mes y el año
    assert set(X._buscar_encabezado_mes(wb[wb.sheetnames[1]])[1]) >= {"fecha", "medio", "desc", "duracion", "vigencia", "regular", "directo", "tmc", "puntos"}


def test_el_modulo_de_plantillas_es_de_metro_y_se_baja_por_la_api(admin):
    sin = _usuario(admin, "plant0", {"metro": ["plan_medios"]})                              # sin el módulo no entra aunque tenga el plan de medios
    assert sin.get("/api/plan-plantillas", params={"cliente": "metro"}).status_code == 403
    c = _usuario(admin, "plant1", {"metro": ["plan_medios", "plantillas"]})
    lista = c.get("/api/plan-plantillas", params={"cliente": "metro"}).json()
    assert [x["clave"] for x in lista] == ["electro", "food", "mes"] and all(x["desc"] and x["hojas"] for x in lista)
    for clave in ("electro", "food", "mes"):
        for ejemplo in (False, True):
            r = c.get(f"/api/plan-plantillas/{clave}", params={"cliente": "metro", "ejemplo": ejemplo})
            assert r.status_code == 200 and r.headers["content-type"] == XLSX and r.content[:2] == b"PK"
            assert "Plantilla" in r.headers["content-disposition"] and (".xlsx" in r.headers["content-disposition"])
            assert ("ejemplo" in r.headers["content-disposition"]) == ejemplo
    assert c.get("/api/plan-plantillas/nada", params={"cliente": "metro"}).status_code == 404
    assert c.get("/api/plan-plantillas", params={"cliente": "tarjeta"}).status_code == 422
    assert c.get("/api/plan-plantillas", params={"cliente": "jumbo"}).status_code == 403    # ese cliente no se lo dieron
    # administración las ve en cualquier marca, pero el calendario del mes es solo de Metro
    assert [x["clave"] for x in admin.get("/api/plan-plantillas", params={"cliente": "jumbo"}).json()] == ["electro", "food"]
    assert admin.get("/api/plan-plantillas/mes", params={"cliente": "jumbo"}).status_code == 404
    # lo que baja de la plataforma se puede subir tal cual como un plan
    datos = c.get("/api/plan-plantillas/electro", params={"cliente": "metro", "ejemplo": True}).content
    up = _usuario(admin, "plant2", {"metro": ["plan_medios"]})
    r = up.post("/api/plan?cliente=metro", files={"archivo": ("Plantilla.xlsx", datos, "application/octet-stream")}, data={"biblia": "electro"}, headers=H)
    assert r.status_code == 200, r.text
    assert {p["tipo"] for p in r.json()["piezas"]} >= {"spot", "cuna", "social", "mail"}                   # lo digital de Metro son redes sociales
    # sin sesión no hay descarga
    from fastapi.testclient import TestClient
    from backend.main import app
    assert TestClient(app).get("/api/plan-plantillas/electro").status_code == 401
    # Metro trae el módulo, y los demás clientes no
    assert "plantillas" in clientes.por_slug("metro")["modulos"] and "plantillas" not in clientes.por_slug("jumbo")["modulos"]


def test_quienes_ya_tenian_el_plan_de_metro_reciben_las_plantillas_una_sola_vez(admin):
    antes = _usuario(admin, "plant3", {"metro": ["plan_medios"]})
    otro = _usuario(admin, "plant4", {"jumbo": ["plan_medios"], "metro": ["plan_medios"]})
    solo_jumbo = _usuario(admin, "plant5", {"jumbo": ["plan_medios"]})
    ids = {}
    with db() as c:
        for u in ("plant3", "plant4", "plant5"):
            ids[u] = c.execute("SELECT id FROM usuario WHERE usuario=?", (u,)).fetchone()["id"]
        c.execute("DELETE FROM ajuste WHERE clave='metro_plantillas_sembrado'")
        c.execute("UPDATE cliente SET modulos='[\"plan_medios\"]' WHERE slug='metro'")                # como estaba Metro antes de las plantillas
        clientes.sembrar(c)
        acceso = {u: json.loads(c.execute("SELECT acceso FROM usuario WHERE id=?", (i,)).fetchone()["acceso"]) for u, i in ids.items()}
        assert json.loads(c.execute("SELECT modulos FROM cliente WHERE slug='metro'").fetchone()["modulos"]) == ["plan_medios", "plantillas"]
    assert acceso["plant3"] == {"metro": ["plan_medios", "plantillas"]}
    assert acceso["plant4"] == {"jumbo": ["plan_medios"], "metro": ["plan_medios", "plantillas"]}
    assert acceso["plant5"] == {"jumbo": ["plan_medios"]}
    assert antes.get("/api/plan-plantillas", params={"cliente": "metro"}).status_code == 200
    assert solo_jumbo.get("/api/plan-plantillas", params={"cliente": "metro"}).status_code == 403
    # si administración se las quita después, un reinicio no se las devuelve
    r = admin.put(f"/api/usuarios/{ids['plant3']}/acceso", json={"rol": "usuario", "acceso": {"metro": ["plan_medios"]}}, headers=H)
    assert r.status_code == 200, r.text
    with db() as c:
        clientes.sembrar(c)
        assert json.loads(c.execute("SELECT acceso FROM usuario WHERE id=?", (ids["plant3"],)).fetchone()["acceso"]) == {"metro": ["plan_medios"]}
