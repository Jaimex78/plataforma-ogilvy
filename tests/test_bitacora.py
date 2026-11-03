"""Bitácora de aprendizaje del plan de medios: lo que se aprueba, se cambia a mano y se ajusta con la IA queda a la vista del equipo,
la IA lo usa al redactar y el equipo puede quitar lo que no quiere que se aprenda. Corre solo (cada archivo de pruebas por separado)."""
import json
import time

import pytest  # noqa: F401  (el fixture `admin` se importa de test_plan)
from test_plan import H, TMP, _esperar, _ia_falsa, _libro, _usuario, admin  # noqa: F401
from backend.core import plan_aprendizaje as AP, plan_servicio as S  # noqa: E402
from backend.db.conexion import db  # noqa: E402


def _bit(c, cliente="jumbo", **q):
    r = c.get("/api/plan-bitacora", params={"cliente": cliente, **q})
    assert r.status_code == 200, r.text
    return r.json()


def _plan_generado(admin, nombre, cliente="jumbo", campana="", tono="defecto"):
    admin.put("/api/ia", json={"clave": "sk-test-" + "b" * 40}, headers=H)
    c = _usuario(admin, nombre, {cliente: ["plan_medios"]})
    url = "/api/plan" + ("?cliente=metro" if cliente == "metro" else "")
    pid = c.post(url, files={"archivo": ("p.xlsx", _libro(), "application/octet-stream")}, data={"biblia": "electro"}, headers=H).json()["id"]
    c.put(f"/api/plan/{pid}/opciones", json={"duracion_spot": 10, "duracion_cuna": 20, "campana": campana, "tono": tono}, headers=H)
    c.post(f"/api/plan/{pid}/generar", json={}, headers=H)
    assert _esperar(c, pid)["estado"] == "listo"
    return c, pid


def _pieza(c, pid, tipo):
    return next(p for p in c.get(f"/api/plan/{pid}").json()["piezas"] if p["tipo"] == tipo)


def test_lo_que_se_edita_se_ajusta_y_se_aprueba_queda_en_la_bitacora(admin, monkeypatch):
    admin.delete("/api/plan-aprendizaje", headers=H)
    ia = _ia_falsa(monkeypatch)
    c, pid = _plan_generado(admin, "bita1", campana="Día del padre", tono="festivo")
    assert _bit(c)["cuenta"] == {"aprobado": 0, "editado": 0, "ajuste": 0, "quitado": 0}            # generar no es aprender
    spot = _pieza(c, pid, "spot")
    original = spot["copy"]["locucion"]
    # a mano: una entrada por campo, con lo que había y lo que quedó
    c.put(f"/api/plan/{pid}/piezas/{spot['id']}", json={"campos": {"locucion": "Texto uno que corrige el equipo."}}, headers=H)
    c.put(f"/api/plan/{pid}/piezas/{spot['id']}", json={"campos": {"locucion": "Texto dos, la última versión del equipo."}}, headers=H)
    b = _bit(c, clase="editado")
    assert b["cuenta"]["editado"] == 1 and len(b["entradas"]) == 1                                 # editar dos veces no llena la bitácora
    e = b["entradas"][0]
    assert e["clase"] == "editado" and e["tipo"] == "spot" and e["por"] == "Bita1" and e["tono"] == "Alegre y festivo" and e["campana"] == "Día del padre"
    assert e["cambios"] == [{"campo": "locucion", "etiqueta": "Locución", "antes": original, "despues": "Texto dos, la última versión del equipo."}]
    # dejarlo como estaba al principio: no hay nada que aprender
    c.put(f"/api/plan/{pid}/piezas/{spot['id']}", json={"campos": {"locucion": original}}, headers=H)
    assert _bit(c)["cuenta"]["editado"] == 0
    # con la IA: queda lo que pidieron y cómo cambió el texto
    z = _pieza(c, pid, "digital")
    r = c.post(f"/api/plan/{pid}/piezas/{z['id']}/ajustar", json={"campo": "ap_titular", "indicacion": "Sin signos de exclamación"}, headers=H)
    assert r.status_code == 200, r.text
    aj = _bit(c, clase="ajuste")["entradas"]
    assert len(aj) == 1 and aj[0]["indicacion"] == "Sin signos de exclamación" and aj[0]["cambios"][0]["campo"] == "ap_titular"
    assert aj[0]["cambios"][0]["antes"] == z["copy"]["ap_titular"] and aj[0]["cambios"][0]["despues"].startswith("Ajustado con")
    c.post(f"/api/plan/{pid}/piezas/{spot['id']}/regenerar", json={"indicacion": "Más corto"}, headers=H)
    assert _bit(c)["cuenta"]["ajuste"] == 2
    # regenerar sin pedir nada no es una enseñanza
    c.post(f"/api/plan/{pid}/piezas/{spot['id']}/regenerar", json={}, headers=H)
    assert _bit(c)["cuenta"]["ajuste"] == 2
    # aprobar: cada texto aprobado queda una sola vez, con el tono y la campaña, y quién lo aprobó
    assert c.post(f"/api/plan/{pid}/aprobar", headers=H).status_code == 200
    ap = _bit(c, clase="aprobado")
    assert ap["cuenta"]["aprobado"] >= 5 and {x["tipo"] for x in ap["entradas"]} >= {"spot", "cuna", "digital", "mail"}
    spot_ap = next(x for x in ap["entradas"] if x["tipo"] == "spot")
    assert spot_ap["por"] == "Bita1" and spot_ap["tono"] == "Alegre y festivo" and spot_ap["campana"] == "Día del padre" and spot_ap["plan_id"] == pid
    assert spot_ap["campos"][0]["etiqueta"] == "Locución" and spot_ap["campos"][0]["texto"] == spot_ap["copy"]["locucion"]
    assert ap["tonos"][0] == {"tono": "Alegre y festivo", "n": ap["cuenta"]["aprobado"]}
    n = ap["cuenta"]["aprobado"]
    c.post(f"/api/plan/{pid}/exportar", headers=H)                                                 # descargar de nuevo no duplica
    assert _bit(c)["cuenta"]["aprobado"] == n
    # un texto cambiado después y aprobado otra vez actualiza la misma entrada
    time.sleep(0.05)
    c.put(f"/api/plan/{pid}/piezas/{spot['id']}", json={"campos": {"locucion": "Locución final aprobada por el equipo."}}, headers=H)
    c.post(f"/api/plan/{pid}/aprobar", headers=H)
    ap2 = _bit(c, clase="aprobado")
    assert ap2["cuenta"]["aprobado"] == n
    assert next(x for x in ap2["entradas"] if x["tipo"] == "spot")["copy"]["locucion"] == "Locución final aprobada por el equipo."
    # filtro por tipo y paginación
    assert {x["tipo"] for x in _bit(c, tipo="mail")["entradas"]} == {"mail"}
    assert _bit(c, desplazar=1000)["entradas"] == []
    assert ia["prompts"]                                                                           # la IA falsa sí corrió
    admin.put("/api/ia", json={"clave": ""}, headers=H)


def test_la_ia_usa_lo_aprendido_y_deja_de_usarlo_cuando_se_quita(admin, monkeypatch):
    admin.delete("/api/plan-aprendizaje", headers=H)
    ia = _ia_falsa(monkeypatch)
    c, pid = _plan_generado(admin, "bita2")
    spot = _pieza(c, pid, "spot")
    c.put(f"/api/plan/{pid}/piezas/{spot['id']}", json={"campos": {"locucion": "Frase corregida: sin adornos y al grano."}}, headers=H)
    c.post(f"/api/plan/{pid}/aprobar", headers=H)
    # el plan siguiente de la misma marca se escribe viendo lo aprobado y lo corregido
    ia["prompts"].clear()
    c2, pid2 = _plan_generado(admin, "bita2b")
    todos = "\n".join(ia["prompts"])
    assert "Cambios que el equipo hizo a textos anteriores" in todos and "Corrigieron a mano «Locución»" in todos
    assert "Frase corregida: sin adornos y al grano." in todos
    assert "ya aprobó en otros planes" in todos
    # quitar las entradas: la IA deja de verlas, pero la bitácora las conserva
    todas = _bit(c, clase="todo")["entradas"]
    for e in todas:
        assert c.put(f"/api/plan-bitacora/{e['id']}", params={"cliente": "jumbo"}, json={"activo": False}, headers=H).status_code == 200
    assert _bit(c)["entradas"] == [] and _bit(c, clase="quitado")["cuenta"]["quitado"] == len(todas)
    q = _bit(c, clase="quitado")["entradas"][0]
    assert q["activo"] is False and q["quitado_por"] == "Bita2" and q["quitado_en"]
    ia["prompts"].clear()
    s2 = _pieza(c2, pid2, "spot")
    c2.post(f"/api/plan/{pid2}/piezas/{s2['id']}/regenerar", json={}, headers=H)
    nuevo = "\n".join(ia["prompts"])
    assert "Frase corregida" not in nuevo and "Cambios que el equipo hizo" not in nuevo and "ya aprobó en otros planes" not in nuevo
    # volver a ponerlas
    for e in todas:
        assert c.put(f"/api/plan-bitacora/{e['id']}", params={"cliente": "jumbo"}, json={"activo": True}, headers=H).status_code == 200
    assert _bit(c)["cuenta"]["editado"] == 1 and _bit(c, clase="quitado")["entradas"] == []
    ia["prompts"].clear()
    c2.post(f"/api/plan/{pid2}/piezas/{s2['id']}/regenerar", json={}, headers=H)
    assert "Frase corregida: sin adornos y al grano." in "\n".join(ia["prompts"])
    admin.put("/api/ia", json={"clave": ""}, headers=H)


def test_cada_marca_aprende_lo_suyo_y_los_permisos_se_respetan(admin, monkeypatch):
    admin.delete("/api/plan-aprendizaje", headers=H)
    admin.delete("/api/plan-aprendizaje", params={"cliente": "metro"}, headers=H)
    _ia_falsa(monkeypatch)
    cj, pj = _plan_generado(admin, "bita3j")
    cm, pm = _plan_generado(admin, "bita3m", cliente="metro")
    sj, sm = _pieza(cj, pj, "spot"), _pieza(cm, pm, "spot")
    cj.put(f"/api/plan/{pj}/piezas/{sj['id']}", json={"campos": {"locucion": "Solo para Jumbo, cambio del equipo."}}, headers=H)
    cm.put(f"/api/plan/{pm}/piezas/{sm['id']}", json={"campos": {"locucion": "Solo para Metro, cambio del equipo."}}, headers=H)
    assert [x["cambios"][0]["despues"] for x in _bit(cj)["entradas"]] == ["Solo para Jumbo, cambio del equipo."]
    assert [x["cambios"][0]["despues"] for x in _bit(cm, cliente="metro")["entradas"]] == ["Solo para Metro, cambio del equipo."]
    # quien tiene Jumbo no lee la bitácora de Metro ni toca sus entradas
    assert cj.get("/api/plan-bitacora", params={"cliente": "metro"}).status_code == 403
    eid_metro = _bit(cm, cliente="metro")["entradas"][0]["id"]
    assert cj.put(f"/api/plan-bitacora/{eid_metro}", params={"cliente": "jumbo"}, json={"activo": False}, headers=H).status_code == 404
    assert cj.put(f"/api/plan-bitacora/{eid_metro}", params={"cliente": "metro"}, json={"activo": False}, headers=H).status_code == 403
    assert _bit(cm, cliente="metro")["cuenta"]["editado"] == 1
    # sin sesión, sin permiso, con parámetros raros y sin la cabecera anti-CSRF
    from fastapi.testclient import TestClient
    from backend.main import app
    assert TestClient(app).get("/api/plan-bitacora").status_code == 401
    sin = _usuario(admin, "bita3s", {"tarjeta": ["generar"]})
    assert sin.get("/api/plan-bitacora").status_code == 403
    assert admin.get("/api/plan-bitacora", params={"cliente": "tarjeta"}).status_code == 422          # Tarjeta no tiene bitácora: su texto sale de la matriz
    assert cj.get("/api/plan-bitacora", params={"cliente": "jumbo", "clase": "todos"}).status_code == 422
    assert cj.put(f"/api/plan-bitacora/{eid_metro}", params={"cliente": "metro"}, json={"activo": False}).status_code in (403, 404)
    eid = _bit(cj)["entradas"][0]["id"]
    assert cj.put(f"/api/plan-bitacora/{eid}", params={"cliente": "jumbo"}, json={"activo": False}).status_code == 403
    # la administración borra todo lo aprendido de una marca, y solo de esa
    admin.delete("/api/plan-aprendizaje", headers=H)
    assert _bit(cj)["cuenta"] == {"aprobado": 0, "editado": 0, "ajuste": 0, "quitado": 0}
    assert _bit(cm, cliente="metro")["cuenta"]["editado"] == 1
    admin.put("/api/ia", json={"clave": ""}, headers=H)


def test_sin_llave_los_textos_de_ejemplo_no_ensenan_nada(admin):
    admin.put("/api/ia", json={"clave": ""}, headers=H)
    admin.delete("/api/plan-aprendizaje", headers=H)
    c = _usuario(admin, "bita4", {"jumbo": ["plan_medios"]})
    pid = c.post("/api/plan", files={"archivo": ("p.xlsx", _libro(), "application/octet-stream")}, headers=H).json()["id"]
    c.post(f"/api/plan/{pid}/generar", json={}, headers=H)
    assert _esperar(c, pid)["estado"] == "listo"
    spot = _pieza(c, pid, "spot")
    assert spot["origen"] == "muestra"
    c.put(f"/api/plan/{pid}/piezas/{spot['id']}", json={"campos": {"locucion": "Lo escribí yo sobre el texto de ejemplo."}}, headers=H)
    c.post(f"/api/plan/{pid}/aprobar", headers=H)
    b = _bit(c)
    assert b["cuenta"]["editado"] == 0 and b["hay_llave"] is False
    # los editados a mano sí valen una vez que hay un texto de verdad detrás... pero los aprobados de ejemplo no
    assert all(x["origen"] != "muestra" for x in _bit(c, clase="aprobado")["entradas"])


def test_lo_aprobado_antes_de_la_bitacora_pasa_a_ella_una_sola_vez(admin, monkeypatch):
    admin.delete("/api/plan-aprendizaje", headers=H)
    _ia_falsa(monkeypatch)
    c, pid = _plan_generado(admin, "bita5", campana="Madres", tono="familiar")
    spot = _pieza(c, pid, "spot")
    with db() as cx:
        cx.execute("DELETE FROM plan_conocimiento")
        cx.execute("DELETE FROM ajuste WHERE clave='conocimiento_migrado'")
        cx.execute("INSERT OR REPLACE INTO plan_aprobado(plan_id, zid, tipo, copy, ts) VALUES(?,?,?,?,?)",
                   (pid, spot["id"], "spot", json.dumps(spot["copy"], ensure_ascii=False), 1700000000.0))
        S._traer_aprobados(cx)
        S._traer_aprobados(cx)                                                                    # la segunda vez no duplica
    b = _bit(c, clase="aprobado")
    assert b["cuenta"]["aprobado"] == 1
    e = b["entradas"][0]
    assert e["tipo"] == "spot" and e["tono"] == "Familiar y cálido" and e["campana"] == "Madres" and e["ts"] == 1700000000.0 and e["plan_nombre"] == "p.xlsx"
    admin.put("/api/ia", json={"clave": ""}, headers=H)


def test_las_diagramaciones_se_pueden_olvidar(admin, monkeypatch):
    admin.delete("/api/plan-aprendizaje", headers=H)
    _ia_falsa(monkeypatch)
    c, pid = _plan_generado(admin, "bita6", campana="Navidad")
    dig = _pieza(c, pid, "digital")
    c.post(f"/api/plan/{pid}/piezas/{dig['id']}/diagramacion", json={"diag": 2}, headers=H)
    c.post(f"/api/plan/{pid}/exportar", headers=H)
    d = _bit(c)["diagramaciones"]
    assert any(x["tipo"] == "digital" and x["campana"] == "navidad" and x["diag"] == 2 for x in d)
    r = c.post("/api/plan-bitacora/diagramacion/olvidar", params={"cliente": "jumbo"}, json={"tipo": "digital", "campana": "navidad", "diag": 2}, headers=H)
    assert r.status_code == 200
    assert not any(x["tipo"] == "digital" and x["diag"] == 2 for x in _bit(c)["diagramaciones"])
    assert c.post("/api/plan-bitacora/diagramacion/olvidar", params={"cliente": "jumbo"}, json={"tipo": "digital", "campana": "navidad", "diag": 2}, headers=H).status_code == 404
    admin.put("/api/ia", json={"clave": ""}, headers=H)


def test_las_lecciones_son_cortas_y_de_la_misma_pieza_no_se_repiten(admin):
    with db() as cx:
        cx.execute("DELETE FROM plan_conocimiento")
        cx.execute("INSERT INTO plan(id, cliente, nombre, ruta, creado_por, creado_en) VALUES(9001, 'jumbo', 'x.xlsx', 'x', 1, 0)")
        largo = "palabra " * 200
        for i in range(8):
            AP.anotar_ajuste(cx, cliente="jumbo", pid=9001, plan_nombre="x", zid=i + 1, titulo="t", tipo="spot", indicacion="Más corto " + largo,
                             cambios=[{"campo": "locucion", "etiqueta": "Locución", "antes": largo, "despues": "corto " + str(i)}], por="a", tono="", campana="")
        ls = AP.lecciones(cx, "spot", 9001, 99)
        assert len(ls) == AP.MAX_LECCIONES and all(len(x) < 700 for x in ls) and "corto 7" in ls[0]      # lo más nuevo primero
        assert all("corto 7" not in x for x in AP.lecciones(cx, "spot", 9001, 8))                      # la pieza que se está escribiendo no se cita a sí misma
        assert AP.lecciones(cx, "mail", 9001, 99) == []                                                # solo textos del mismo tipo
        cx.execute("DELETE FROM plan_conocimiento")
        cx.execute("DELETE FROM plan WHERE id=9001")
