"""Plan de medios de Jumbo: limpieza del Excel, copys (con IA simulada), edición, wireframes y Excel de entrega.
Corre con un Excel armado aquí mismo (no usa datos del cliente). Si existe el real en samples/jumbo-plan-medios/, también lo prueba."""
import io
import os
import tempfile
import time
from pathlib import Path

TMP = tempfile.mkdtemp()
os.environ["TARJETA_DATA"] = TMP
os.environ.pop("OPENAI_API_KEY", None)

import openpyxl  # noqa: E402
import pytest  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402
from backend.core import plan_excel as X, plan_ia as IA  # noqa: E402
from backend.main import app  # noqa: E402

H = {"X-PP": "1"}
CLAVE = "Ogilvy-Prueba-2026x"
ENC = ["Agrupado", "No.", "Sección", "Código EAN/SAP", "Descripción EAN/SAP Sistema", "Descripción Folleto", "Logo Marca",
       "Dimensiones del producto (Alto, Acho, Profundidad) (und) / Bullets", "Observaciones/ Caracteristicas (% Dcto)",
       "Observaciones para agencia", "Foto", "Unid\nDisp.", "Vigencia", "PVP Regular", "PVP OFERTA", "PVP TMC", "Garantía"]


def _libro() -> bytes:
    """Un plan como el del cliente: rótulos Agrupado/No. cruzados, filas de Metro, precios en miles y como texto."""
    wb = openpyxl.Workbook()

    def hoja(nombre, titulo, filas):
        ws = wb.create_sheet(nombre)
        ws["F2"] = titulo
        for j, t in enumerate(ENC, 2):
            ws.cell(row=7, column=j, value=t)
        for i, f in enumerate(filas, 8):
            for j, v in enumerate(f, 2):
                ws.cell(row=i, column=j, value=v)
    wb.remove(wb.active)
    hoja("Comercial", "Comercial Metro | Jumbo", [
        [1, "Spot Jumbo", 40, "LLAMADO", "¡En Jumbo, renueva tu hogar con descuentos! Del 08 al 14 de octubre, hasta 60% con TMC.", None, "MULTIMARCA", None, None, None, "ADJUNTA", 200, "08 AL 14 DE OCTUBRE", None, None, None, "1 AÑO"],
        [2, "Spot Jumbo", 42, "7709562439206", "Smart Tv QLED 4K 43 CAIXUN + BARRA AWEI", "Smart Tv FHD 43\" + Barra", "CAIXUN", "43\" 110 CM", "Ref tv: C43", None, "ADJUNTA", 300, "08 AL 14 DE OCTUBRE", "$ 2.099.900", 849.9, 779.9, "2 AÑOS"],
        [None, None, None, "6954284026741", "Barra de sonido AWEI KA51", None, "AWEI", "NO TIENE MEDIDAS", None, None, None, None, None, None, None, None, None],
        [1, "Tv Metro", 40, "7704353458428", "Nevera HACEB 404lt", "Nevera No Frost", "HACEB", None, None, None, "ADJUNTA", 200, "08 AL 14 DE OCTUBRE", 2878900, 1789900, 1609900, "1 AÑO"],
    ])
    hoja("Cuña", "Cuña Metro | Jumbo", [
        [1, "Cuña Jumbo", 40, "LLAMADO", "¡En Jumbo, renueva tu hogar! Del 08 al 14 de octubre, hasta el 40% de descuento con TMC.", None, "MULTIMARCA", None, None, None, "ADJUNTA", 200, "08 AL 14 DE OCTUBRE", None, None, None, "1 AÑO"],
        [1, "Cuña Metro", 41, "53891178594", "Cafetera OSTER", "Cafetera", "OSTER", None, None, None, "ADJUNTA", 250, "08 AL 14 DE OCTUBRE", 119900, 95900, 69900, "2 AÑOS"],
    ])
    hoja("Digital", "Digital Metro | Jumbo", [
        [1, "Digital Jumbo", 40, "8806096525166", "Lavadora LG 23kg", "Lavadora Carga Superior", "LG", "65,1 x 106 x 68 cm", "Capacidad:23kg//Ref:wt23egtx6", "PRECIO SOLO VALIDO EN TIENDAS", "ADJUNTA", 90, "08 AL 14 DE OCTUBRE", 4459900, 2199899.9999999995, 1979900, "1 AÑO"],
        [1, "Digital Metro", 42, "8806097978374", "Smart TV 70 SAMSUNG", "Smart Tv 70", "SAMSUNG", "70\"", None, None, "ADJUNTA", 300, "08 AL 14 DE OCTUBRE", "$ 4.499.900", "$ 2.399.900", "$ 2.249.900", "1 AÑO"],
    ])
    hoja("Mail FDS", "Mail Metro | Jumbo", [
        [1, "Mail Jumbo", 40, "757638435765", "Nevecon MABE 480 lt", "Nevecon Side by Side", "MABE", "91 x 177 x 58 cm", "Capacidad:480 lt", None, "ADJUNTA", 90, "08 AL 14 DE OCTUBRE", 4402900, 2469900, 2199900, "1 AÑO"],
        [2, "Mail Jumbo", 41, "LLAMADO", "¡RENUEVA TU HOGAR! Hasta 50% de descuento pagando con TMC y 40% con cualquier medio de pago.", "50875820029/6936718340487", None, None, None, "PONER TARIMAS Y UN FONDO LLAMATIVO", "ADJUNTA", 250, "08 AL 14 DE OCTUBRE", None, None, None, "1 AÑO"],
        [1, "Mail Metro", 40, "7704712714813", "Nevera MABE 313", "Nevera", "MABE", None, None, None, "ADJUNTA", 200, "08 AL 14 DE OCTUBRE", 2621900, 1669900, 1479900, "1 AÑO"],
    ])
    hoja("SMS", "SMS Jumbo", [[1, "SMS Metro", 42, "8806096903704", "Smart TV 55 LG", "Smart Tv 55", "LG", "55\"", None, None, "ADJUNTA", 300, "08 AL 12 DE OCTUBRE", 3699900, 1899900, 1699900, "1 AÑO"]])
    hoja("Whatssapp", "Whatsapp Jumbo/Metro", [[1, "Whatsapp Metro"] + [None] * 15])
    wb.create_sheet("Notas").append(["esto no es una hoja del plan"])
    b = io.BytesIO()
    wb.save(b)
    return b.getvalue()


# ----------------------------------------------------------------------------- limpieza (sin servidor)
def test_limpieza(tmp_path):
    f = tmp_path / "plan.xlsx"
    f.write_bytes(_libro())
    r = X.limpiar(f)
    por = {h["nombre"]: h for h in r["hojas"]}
    assert {n: (h["tipo"], h["jumbo"], len(h["dinamicas"])) for n, h in por.items()} == {
        "Comercial": ("spot", 3, 2), "Cuña": ("cuna", 1, 1), "Digital": ("digital", 1, 1), "Mail FDS": ("mail", 2, 2),
        "SMS": ("sms", 0, 0), "Whatssapp": ("whatsapp", 0, 0)}
    assert r["ignoradas"] == ["Notas"]
    # la barra de sonido se pega a la dinámica del TV
    tv = por["Comercial"]["dinamicas"][1]
    assert [d["codigo"] for d in tv] == ["7709562439206", "6954284026741"] and tv[1].get("apoyo")
    # precios: en miles, con signo y con decimales flotantes
    assert (tv[0]["pvp_regular"], tv[0]["pvp_oferta"], tv[0]["pvp_tmc"]) == (2099900, 849900, 779900)
    assert por["Digital"]["dinamicas"][0][0]["pvp_oferta"] == 2199900
    assert any("849.9" in a for a in r["avisos"])
    # rótulos cruzados: el número queda en No. y la etiqueta en Agrupado
    assert tv[0]["no"] == "2" and tv[0]["agrupado"] == "Spot Jumbo"
    # llamado: el texto está en la descripción de sistema y los EAN en la de folleto
    ll = por["Mail FDS"]["dinamicas"][1][0]
    assert ll["llamado"] and ll["texto_llamado"].startswith("¡RENUEVA") and ll["eans"] == ["50875820029", "6936718340487"]
    assert len(r["descartadas"]) == 5 and all("jumbo" not in d["agrupado"].lower() for d in r["descartadas"])


def test_formatos():
    assert X.pesos(2099900) == "$2'099.900" and X.pesos(779900) == "$779.900" and X.pesos(1039900) == "$1'039.900"
    assert X.pesos(779900, apostrofe=False) == "$779.900" and X.pesos(2099900, apostrofe=False) == "$2.099.900"
    assert X.vigencia_corta("08 AL 14 DE OCTUBRE ") == "del 8 al 14 de octubre"
    assert X.vigencia_franja("08 AL 14 DE OCTUBRE") == "VÁLIDO DEL 08 AL 14 DE OCTUBRE"
    assert X.precio("$ 2.099.900")[0] == 2099900 and X.precio(2199899.9999999995)[0] == 2199900 and X.precio("")[0] is None
    assert X.detectar_tipo("Mail FDS") == "mail" and X.detectar_tipo("Radio Digital") == "radio_digital" and X.detectar_tipo("Whatssapp") == "whatsapp"
    assert X.detectar_tipo("Hoja1", ["Cuña Jumbo"]) == "cuna" and X.detectar_tipo("Hoja1") == "otro"


def test_bomba_zip_y_archivos_raros(admin):
    import zipfile
    c = _usuario(admin, "plan7", {"jumbo": ["plan_medios"]})
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr("xl/relleno.bin", b"\0" * (210 * 1024 * 1024))     # pesa unos KB comprimido y 210 MB descomprimido
    assert len(buf.getvalue()) < 2 * 1024 * 1024
    r = c.post("/api/plan", files={"archivo": ("bomba.xlsx", buf.getvalue(), "application/octet-stream")}, headers=H)
    assert r.status_code == 422 and "demasiado grande por dentro" in r.json()["detail"]
    r = c.post("/api/plan", files={"archivo": ("falso.xlsx", b"PK\x03\x04 esto no es un zip", "application/octet-stream")}, headers=H)
    assert r.status_code == 422


def test_no_es_excel():
    with pytest.raises(ValueError):
        X.limpiar(Path(__file__))


def test_validacion_de_cifras():
    din = [[{"codigo": "x", "pvp_tmc": 779900, "vigencia": "08 AL 14 DE OCTUBRE", "unidades": 300, "extras": {}}]]
    ok = {"locucion": "¡En Jumbo! Del 8 al 14 de octubre, TV a $779.900. ¡Te esperamos!"}
    assert IA.validar("spot", ok, din, {}) == []
    mal = {"locucion": "¡En Jumbo! Hasta 70% de descuento, TV a $699.900."}
    av = IA.validar("spot", mal, din, {})
    assert any("70" in a for a in av) and any("699.900" in a for a in av)      # le dice a la persona la cifra como la escribió
    largo = {"locucion": " ".join(["palabra"] * 60)}
    assert any("palabras" in a for a in IA.validar("spot", largo, din, {"duracion_spot": 10}))


# ----------------------------------------------------------------------------- servidor
def entrar(usuario, clave, nueva=None):
    c = TestClient(app)
    r = c.post("/api/login", json={"usuario": usuario, "clave": clave}, headers=H)
    assert r.status_code == 200, r.text
    c.headers["Authorization"] = "Bearer " + r.json()["token"]
    if r.json()["debe_cambiar"]:
        rc = c.post("/api/cambiar-clave", json={"actual": clave, "nueva": nueva or CLAVE}, headers=H)
        assert rc.status_code == 200
        c.headers["Authorization"] = "Bearer " + rc.json()["token"]
    return c


@pytest.fixture(scope="module")
def admin():
    with TestClient(app):
        pass
    tmp = next(l.split(":", 1)[1].strip() for l in (Path(TMP) / "ADMIN-INICIAL.txt").read_text().splitlines() if l.startswith("Contraseña"))
    return entrar("admin", tmp)


def _usuario(admin, nombre, acceso):
    r = admin.post("/api/usuarios", json={"usuario": nombre, "nombre": nombre.title(), "clave": "Temporal-2026a", "acceso": acceso}, headers=H)
    assert r.status_code == 200, r.text
    return entrar(nombre, "Temporal-2026a")


def _esperar(c, pid, hasta=("listo", "error"), seg_max=30):
    t0 = time.time()
    while time.time() - t0 < seg_max:
        e = c.get(f"/api/plan/{pid}/estado").json()
        if e["estado"] in hasta:
            return e
        time.sleep(0.2)
    raise AssertionError("se quedó generando")


def test_jumbo_trae_el_modulo(admin):
    jumbo = next(c for c in admin.get("/api/clientes").json() if c["slug"] == "jumbo")
    assert "plan_medios" in jumbo["modulos"]


def test_permisos(admin):
    sin = _usuario(admin, "sinplan", {"tarjeta": ["generar"]})
    assert sin.get("/api/plan").status_code == 403
    assert sin.post("/api/plan", files={"archivo": ("a.xlsx", b"PK\x03\x04", "application/octet-stream")}, headers=H).status_code == 403
    con = _usuario(admin, "conplan", {"jumbo": ["plan_medios"]})
    assert con.get("/api/plan").status_code == 200
    assert con.get("/api/ia").status_code == 403                       # la configuración de la IA es solo de administración
    assert con.put("/api/ia", json={"clave": "x" * 30}, headers=H).status_code == 403


def test_flujo_completo_sin_llave(admin):
    c = _usuario(admin, "plan1", {"jumbo": ["plan_medios"]})
    # archivos que no son Excel
    assert c.post("/api/plan", files={"archivo": ("a.xlsx", b"hola", "application/octet-stream")}, headers=H).status_code == 422
    r = c.post("/api/plan", files={"archivo": ("Medios electro 08 Octubre.xlsx", _libro(), "application/octet-stream")}, headers=H)
    assert r.status_code == 200, r.text
    d = r.json()
    pid = d["id"]
    assert d["estado"] == "limpio" and d["descartadas"] == 5
    assert [(p["tipo"], p["con_copy"]) for p in d["piezas"]] == [("spot", True), ("spot", True), ("cuna", True), ("digital", True), ("mail", True)]
    # sin llave el copy es de muestra, y se dice
    assert c.post(f"/api/plan/{pid}/generar", json={}, headers=H).status_code == 200
    e = _esperar(c, pid)
    assert e["estado"] == "listo", e
    d = c.get(f"/api/plan/{pid}").json()
    assert all(p["estado"] == "listo" and p["origen"] == "muestra" for p in d["piezas"])
    spot = d["piezas"][1]
    assert "$779.900" in spot["copy"]["locucion"]
    digital = next(p for p in d["piezas"] if p["tipo"] == "digital")
    mail = next(p for p in d["piezas"] if p["tipo"] == "mail")
    assert digital["wireframe"] and mail["wireframe"] and not spot["wireframe"]
    assert digital["copy"]["ci_url"] == ""                              # "precio solo válido en tiendas": sin botón a la web
    assert {"b1_titular", "b2_texto"} <= set(mail["copy"])
    # wireframes
    for p in (digital, mail):
        w = c.get(f"/api/plan/{pid}/piezas/{p['id']}/wireframe.png?v={p['version']}")
        assert w.status_code == 200 and w.headers["content-type"] == "image/png" and w.content[:8] == b"\x89PNG\r\n\x1a\n"
    assert c.get(f"/api/plan/{pid}/piezas/{spot['id']}/wireframe.png").status_code == 404
    # edición: queda como editado y avisa de una cifra que no está en el Excel
    r = c.put(f"/api/plan/{pid}/piezas/{spot['id']}", json={"campos": {"locucion": "¡En Jumbo! Hasta 70% de descuento. ¡Te esperamos!"}}, headers=H)
    assert r.status_code == 200 and r.json()["origen"] == "editado" and any("70" in a for a in r.json()["avisos"])
    assert c.put(f"/api/plan/{pid}/piezas/{spot['id']}", json={"campos": {"no_existe": "x"}}, headers=H).status_code == 422
    # regenerar sin llave devuelve muestra y quita lo editado
    r = c.post(f"/api/plan/{pid}/piezas/{spot['id']}/regenerar", json={}, headers=H)
    assert r.status_code == 200 and r.json()["origen"] == "muestra"
    # y si pide un cambio concreto, un texto de ejemplo no puede obedecer: se dice, no se devuelve lo mismo
    r = c.post(f"/api/plan/{pid}/piezas/{spot['id']}/regenerar", json={"indicacion": "más corto"}, headers=H)
    assert r.status_code == 502 and "llave" in r.json()["detail"]
    # tipo de hoja: se puede cambiar antes de generar; después no
    assert c.put(f"/api/plan/{pid}/hojas", json={"hoja": "Digital", "tipo": "mail"}, headers=H).status_code == 409
    # Excel de entrega
    assert c.get(f"/api/plan/{pid}/excel").status_code == 200      # nunca se armó: se arma al pedirlo, con lo último
    assert c.post(f"/api/plan/{pid}/exportar", headers=H).status_code == 200
    x = c.get(f"/api/plan/{pid}/excel")
    assert x.status_code == 200 and "Plan%20Jumbo" in x.headers["content-disposition"].replace(" ", "%20")
    wb = openpyxl.load_workbook(io.BytesIO(x.content))
    assert wb.sheetnames == ["Plan Jumbo", "Textos del mail", "Limpieza"]
    ws = wb["Plan Jumbo"]
    enc = [c_.value for c_ in ws[1]]
    assert enc[0] == "Hoja" and enc[-3:] == ["Propuesta copy", "Origen del copy", "Wireframe"] and "PVP TMC" in enc
    hojas = [ws.cell(row=r_, column=1).value for r_ in range(2, ws.max_row + 1)]
    assert set(hojas) == {"Comercial", "Cuña", "Digital", "Mail FDS"}       # SMS, WhatsApp: sin filas de Jumbo
    assert len(ws._images) == 2                                             # una imagen digital y una de mail
    assert not any("metro" in str(ws.cell(row=r_, column=3).value or "").lower() for r_ in range(2, ws.max_row + 1))
    # el mail: una sola imagen anclada a su primera fila y unida sobre las filas del mail
    assert any(str(m).startswith(f"{openpyxl.utils.get_column_letter(len(enc))}") for m in ws.merged_cells.ranges)


def test_tipo_de_hoja_se_corrige_antes_de_generar(admin):
    c = _usuario(admin, "plan2", {"jumbo": ["plan_medios"]})
    pid = c.post("/api/plan", files={"archivo": ("p.xlsx", _libro(), "application/octet-stream")}, headers=H).json()["id"]
    r = c.put(f"/api/plan/{pid}/hojas", json={"hoja": "SMS", "tipo": "digital"}, headers=H)
    assert r.status_code == 200
    assert [p["tipo"] for p in r.json()["piezas"]].count("digital") == 1        # SMS no tiene filas de Jumbo: sigue sin piezas
    r = c.put(f"/api/plan/{pid}/hojas", json={"hoja": "Cuña", "tipo": "otro"}, headers=H)
    assert any(p["tipo"] == "otro" and not p["con_copy"] for p in r.json()["piezas"])
    assert c.put(f"/api/plan/{pid}/hojas", json={"hoja": "Cuña", "tipo": "inventado"}, headers=H).status_code == 422
    assert c.put(f"/api/plan/{pid}/opciones", json={"duracion_spot": 15, "duracion_cuna": 30}, headers=H).status_code == 200
    assert c.put(f"/api/plan/{pid}/opciones", json={"duracion_spot": 1, "duracion_cuna": 30}, headers=H).status_code == 422
    o = c.get(f"/api/plan/{pid}").json()["opciones"]
    assert (o["duracion_spot"], o["duracion_cuna"], o["tono"]) == (15, 30, "defecto")            # el tono parte en la voz de siempre


# ----------------------------------------------------------------------------- IA simulada
def test_llave_nunca_vuelve_a_la_pantalla(admin, monkeypatch):
    def sin_red(*a, **k):
        raise IA.ErrorIA("sin red en las pruebas")
    monkeypatch.setattr(IA, "_post", sin_red)
    r = admin.put("/api/ia", json={"clave": "sk-proj-" + "a" * 40, "modelo": "gpt-4.1"}, headers=H)
    assert r.status_code == 200 and r.json()["configurada"] and r.json()["final"] == "…" + "a" * 4
    assert "sk-proj" not in admin.get("/api/ia").text and "sk-proj" not in admin.get("/api/configuracion").text
    assert admin.put("/api/ia", json={"clave": "con espacios y raro"}, headers=H).status_code == 422
    assert admin.put("/api/ia", json={"modelo": "mi modelo!"}, headers=H).status_code == 422
    log = admin.get("/api/auditoria").text
    assert "sk-proj" not in log


def test_con_llave_usa_el_modelo_y_valida(admin, monkeypatch):
    admin.put("/api/ia", json={"clave": "sk-test-" + "b" * 40}, headers=H)
    llamadas = []

    def falso(ruta, cuerpo, k, timeout=90, metodo="POST"):
        llamadas.append((ruta, cuerpo, k))
        props = cuerpo["response_format"]["json_schema"]["schema"]["properties"]
        import json as j
        texto = {c: "" for c in props}
        if "locucion" in props:
            texto["locucion"] = "¡En Jumbo! Hasta el 14 de octubre, TV a $779.900. ¡Te esperamos!"
        else:
            texto.update(ap_titular="¡Renueva tu hogar!", pr_titular="Lavadora LG", ci_texto="Visítanos", asunto="Ahorra en grande", hero_titular="Ahorra", cta="¡Visítanos!") \
                if "ap_titular" in props or "asunto" in props else None
            if "b1_texto" in props:
                texto["b2_titular"] = "Hasta 99% de descuento"                  # cifra inventada: debe avisar
        return {"choices": [{"message": {"content": j.dumps(texto)}}]}
    monkeypatch.setattr(IA, "_post", falso)
    c = _usuario(admin, "plan3", {"jumbo": ["plan_medios"]})
    pid = c.post("/api/plan", files={"archivo": ("p.xlsx", _libro(), "application/octet-stream")}, headers=H).json()["id"]
    c.post(f"/api/plan/{pid}/generar", json={}, headers=H)
    assert _esperar(c, pid)["estado"] == "listo"
    d = c.get(f"/api/plan/{pid}").json()
    assert all(p["origen"] == "ia" for p in d["piezas"])
    assert all(k.startswith("sk-test-") for _, _, k in llamadas) and all(c_["model"] == "gpt-4.1" for _, c_, _ in llamadas)
    # el prompt lleva los datos de la fila y la referencia, nunca filas de Metro
    prompts = " ".join(c_["messages"][1]["content"] for _, c_, _ in llamadas)
    assert "779.900" in prompts and "Nevera HACEB" not in prompts and "OSTER" not in prompts
    mail = next(p for p in d["piezas"] if p["tipo"] == "mail")
    assert any("99" in a for a in mail["avisos"])
    # un error de la IA se le explica a la persona
    def roto(*a, **k):
        raise IA.ErrorIA("OpenAI no aceptó la llave.")
    monkeypatch.setattr(IA, "_post", roto)
    z = d["piezas"][0]["id"]
    r = c.post(f"/api/plan/{pid}/piezas/{z}/regenerar", json={}, headers=H)
    assert r.status_code == 502 and "llave" in r.json()["detail"]
    # un intento fallido no esconde el copy que ya había
    d2 = c.get(f"/api/plan/{pid}").json()["piezas"][0]
    assert d2["estado"] == "listo" and d2["copy"] and d2["origen"] == "ia"
    admin.put("/api/ia", json={"clave": ""}, headers=H)


def test_versiones_anteriores(admin, monkeypatch):
    import json as j
    admin.put("/api/ia", json={"clave": "sk-test-" + "c" * 40}, headers=H)
    n = {"llamadas": 0}

    def falso(ruta, cuerpo, k, timeout=90, metodo="POST"):
        n["llamadas"] += 1
        props = cuerpo["response_format"]["json_schema"]["schema"]["properties"]
        texto = {c: "" for c in props}
        if "locucion" in props:
            texto["locucion"] = f"Propuesta número {n['llamadas']}: hasta el 14 de octubre, $779.900. Ven a Jumbo."
        elif "ap_titular" in props:
            texto.update(ap_titular=f"Titular {n['llamadas']}", pr_titular="Lavadora", ci_texto="Visítanos")
        else:
            texto.update(asunto=f"Asunto {n['llamadas']}", hero_titular="Ahorra", cta="¡Visítanos!")
        return {"choices": [{"message": {"content": j.dumps(texto)}}]}
    monkeypatch.setattr(IA, "_post", falso)
    c = _usuario(admin, "plan8", {"jumbo": ["plan_medios"]})
    pid = c.post("/api/plan", files={"archivo": ("p.xlsx", _libro(), "application/octet-stream")}, headers=H).json()["id"]
    c.post(f"/api/plan/{pid}/generar", json={}, headers=H)
    assert _esperar(c, pid)["estado"] == "listo"
    d = c.get(f"/api/plan/{pid}").json()
    spot = d["piezas"][1]
    primera = spot["copy"]["locucion"]
    assert spot["versiones"] == []                                               # la primera propuesta no tiene anteriores
    # pedir otra propuesta guarda la anterior
    r = c.post(f"/api/plan/{pid}/piezas/{spot['id']}/regenerar", json={}, headers=H).json()
    segunda = r["copy"]["locucion"]
    assert segunda != primera and len(r["versiones"]) == 1 and primera[:30] in r["versiones"][0]["resumen"] and r["versiones"][0]["origen"] == "ia"
    # un copy editado a mano también queda guardado cuando llega una propuesta nueva
    c.put(f"/api/plan/{pid}/piezas/{spot['id']}", json={"campos": {"locucion": "Texto que escribió una persona, hasta el 14 de octubre."}}, headers=H)
    r = c.post(f"/api/plan/{pid}/piezas/{spot['id']}/regenerar", json={}, headers=H).json()
    assert len(r["versiones"]) == 2 and r["versiones"][0]["origen"] == "editado" and "escribió una persona" in r["versiones"][0]["resumen"]
    # volver a la primera: lo actual pasa a ser versión anterior, así que se puede ir y volver
    v_primera = next(v for v in r["versiones"] if primera[:30] in v["resumen"])
    rr = c.post(f"/api/plan/{pid}/piezas/{spot['id']}/restaurar", json={"n": v_primera["n"]}, headers=H)
    assert rr.status_code == 200 and rr.json()["copy"]["locucion"] == primera and len(rr.json()["versiones"]) == 2
    assert not any(v["n"] == v_primera["n"] for v in rr.json()["versiones"])
    assert c.post(f"/api/plan/{pid}/piezas/{spot['id']}/restaurar", json={"n": 123}, headers=H).status_code == 404
    # el wireframe y el Excel usan siempre lo que está puesto
    # «volver a generar todo» redacta todas las piezas, también las editadas, y deja las anteriores
    assert c.post(f"/api/plan/{pid}/generar", json={"incluir_editadas": True}, headers=H).status_code == 200
    assert _esperar(c, pid)["estado"] == "listo"
    d2 = c.get(f"/api/plan/{pid}").json()
    assert all(len(p["versiones"]) >= 1 for p in d2["piezas"] if p["con_copy"])
    assert d2["piezas"][1]["copy"]["locucion"] != primera
    # solo se guardan las últimas
    for _ in range(10):
        r = c.post(f"/api/plan/{pid}/piezas/{spot['id']}/regenerar", json={}, headers=H).json()
    assert len(r["versiones"]) == 8
    assert c.post(f"/api/plan/{pid}/piezas/{spot['id']}/restaurar", json={"n": 1}, headers=H).status_code == 404
    admin.put("/api/ia", json={"clave": ""}, headers=H)


def test_catalogo_de_modelos(admin, monkeypatch):
    IA.olvidar_modelos()
    admin.put("/api/ia", json={"clave": ""}, headers=H)
    r = admin.get("/api/ia").json()
    ids = [m["id"] for m in r["modelos"]]
    assert ids == ["gpt-4.1-mini", "gpt-5.4-mini", "gpt-4.1", "gpt-5.4", "gpt-5.5"]
    assert all(m["disponible"] is None for m in r["modelos"])                       # sin llave no se puede saber
    assert sum(1 for m in r["modelos"] if m.get("recomendado")) == 1
    assert all(m["cuesta"] and m["sirve"] and m["nivel"] and m["costo"] > 0 for m in r["modelos"])
    assert r["modelo"] in ids                                                       # el de por defecto está en la lista
    # con llave: se marcan los que existen en la cuenta (una sola consulta cada 10 minutos)
    admin.put("/api/ia", json={"clave": "sk-test-" + "d" * 40}, headers=H)
    llamadas = []

    def lista(ruta, cuerpo, k, timeout=90, metodo="POST"):
        llamadas.append(ruta)
        return {"data": [{"id": "gpt-4.1"}, {"id": "gpt-5.5"}, {"id": "otro"}]}
    monkeypatch.setattr(IA, "_post", lista)
    r = admin.get("/api/ia").json()
    assert {m["id"]: m["disponible"] for m in r["modelos"]} == {"gpt-4.1-mini": False, "gpt-5.4-mini": False, "gpt-4.1": True, "gpt-5.4": False, "gpt-5.5": True}
    admin.get("/api/ia")
    assert llamadas == ["/v1/models"]
    # guardar la llave o el modelo no sale a la red
    admin.put("/api/ia", json={"modelo": "gpt-5.4"}, headers=H)
    assert llamadas == ["/v1/models"]
    # si OpenAI no responde, la pantalla sigue funcionando
    def roto(*a, **k):
        raise IA.ErrorIA("sin conexión")
    monkeypatch.setattr(IA, "_post", roto)
    IA.olvidar_modelos()
    r = admin.get("/api/ia")
    assert r.status_code == 200 and all(m["disponible"] is None for m in r.json()["modelos"]) and r.json()["modelo"] == "gpt-5.4"
    admin.put("/api/ia", json={"modelo": "gpt-4.1", "clave": ""}, headers=H)


def test_reinicio_en_medio_de_la_redaccion(admin):
    from backend.core import plan_servicio
    from backend.db.conexion import db
    c = _usuario(admin, "plan4", {"jumbo": ["plan_medios"]})
    pid = c.post("/api/plan", files={"archivo": ("p.xlsx", _libro(), "application/octet-stream")}, headers=H).json()["id"]
    with db() as k:
        k.execute("UPDATE plan SET estado='generando' WHERE id=?", (pid,))   # el servidor murió con el plan a medias
    with db() as k:
        plan_servicio.al_arrancar(k)
    e = c.get(f"/api/plan/{pid}/estado").json()
    assert e["estado"] == "error" and "reinici" in e["mensaje"]
    assert c.post(f"/api/plan/{pid}/generar", json={}, headers=H).status_code == 200      # se puede reintentar
    assert _esperar(c, pid)["estado"] == "listo"


def test_wireframes_con_textos_enormes():
    from backend.core import plan_wire as W
    din = [[{"llamado": False, "desc_folleto": "N" * 300, "desc_sistema": "", "marca": "M" * 80, "pvp_regular": 4459900, "pvp_oferta": 2199900, "pvp_tmc": 1979900,
             "unidades": "<img src=x onerror=1>", "garantia": "1 AÑO", "vigencia": "08 AL 14 DE OCTUBRE", "seccion": "40", "foto": "ADJUNTA",
             "caracteristicas": "//".join(["Característica muy larga " * 6] * 10), "dimensiones": "1 x 2", "obs_agencia": "NOTA " * 80, "no": "1", "agrupado": "x", "extras": {}}]]
    gigante = "palabra " * 120
    c = {"ap_titular": gigante, "ap_apoyo": gigante, "pr_titular": gigante, "pr_oferta": gigante, "pr_detalle": gigante, "pr_nota": gigante,
         "ci_texto": gigante, "ci_url": "u" * 300, "asunto": gigante, "preheader": gigante, "hero_titular": gigante, "hero_apoyo": gigante, "cta": gigante,
         "b1_titular": gigante, "b1_texto": gigante}
    assert W.digital_png(c, din[0], "T" * 400)[:4] == b"\x89PNG"
    assert W.mail_png(c, din, "T" * 400)[:4] == b"\x89PNG"


def test_word_del_spot(admin):
    import re
    import zipfile
    import xml.etree.ElementTree as ET
    c = _usuario(admin, "plan5", {"jumbo": ["plan_medios"]})
    pid = c.post("/api/plan", files={"archivo": ("p.xlsx", _libro(), "application/octet-stream")}, headers=H).json()["id"]
    assert c.put(f"/api/plan/{pid}/opciones", json={"duracion_spot": 10, "duracion_cuna": 20}, headers=H).status_code == 200
    d = c.get(f"/api/plan/{pid}").json()
    spot = d["piezas"][1]
    assert c.get(f"/api/plan/{pid}/piezas/{spot['id']}/word").status_code == 422          # todavía sin locución
    c.post(f"/api/plan/{pid}/generar", json={}, headers=H)
    assert _esperar(c, pid)["estado"] == "listo"
    c.put(f"/api/plan/{pid}/piezas/{spot['id']}", json={"campos": {"locucion": "¡Aniversario <Jumbo>! Hasta el 14 de octubre, TV a $779.900.\n¡Te esperamos!"}}, headers=H)
    r = c.get(f"/api/plan/{pid}/piezas/{spot['id']}/word")
    assert r.status_code == 200 and "wordprocessingml" in r.headers["content-type"] and "Spot%20Jumbo" in r.headers["content-disposition"]
    z = zipfile.ZipFile(io.BytesIO(r.content))
    assert {"[Content_Types].xml", "_rels/.rels", "word/document.xml", "word/styles.xml"} <= set(z.namelist())
    for n in z.namelist():
        ET.fromstring(z.read(n))                                  # todo el XML es válido, también con «<» en el texto
    texto = re.sub(r"<[^>]+>", "|", z.read("word/document.xml").decode())
    for esperado in ("CLIENTE:", "CENCOSUD", "MARCA:", "JUMBO", "MEDIO:", "SPOT TV", "REF.:", "DURACIÓN:", "10 SEG", "FECHA:", "LOCUCIÓN",
                     "¡Aniversario <Jumbo>! Hasta el 14 de octubre, TV a $779.900.", "¡Te esperamos!", "08 AL 14 DE OCTUBRE", "300 unidades"):
        assert esperado.replace("<", "&lt;").replace(">", "&gt;") in texto, esperado
    # la cuña lleva su propio medio y duración; digital y mail no tienen Word
    cuna = next(p for p in d["piezas"] if p["tipo"] == "cuna")
    rc = c.get(f"/api/plan/{pid}/piezas/{cuna['id']}/word")
    assert rc.status_code == 200 and b"CU\xc3\x91A RADIO" in zipfile.ZipFile(io.BytesIO(rc.content)).read("word/document.xml") and b"20 SEG" in zipfile.ZipFile(io.BytesIO(rc.content)).read("word/document.xml")
    mail = next(p for p in d["piezas"] if p["tipo"] == "mail")
    assert c.get(f"/api/plan/{pid}/piezas/{mail['id']}/word").status_code == 404
    sin = _usuario(admin, "sinplan5", {"tarjeta": ["generar"]})
    assert sin.get(f"/api/plan/{pid}/piezas/{spot['id']}/word").status_code == 403


def test_backup_de_los_excel(admin):
    from backend import config
    from backend.core import plan_servicio
    from backend.db.conexion import db
    c = _usuario(admin, "plan6", {"jumbo": ["plan_medios"]})
    nuevo = c.post("/api/plan", files={"archivo": ("reciente.xlsx", _libro(), "application/octet-stream")}, headers=H).json()["id"]
    viejo = c.post("/api/plan", files={"archivo": ("Medios viejo.xlsx", _libro(), "application/octet-stream")}, headers=H).json()["id"]
    colgado = c.post("/api/plan", files={"archivo": ("colgado.xlsx", _libro(), "application/octet-stream")}, headers=H).json()["id"]
    c.post(f"/api/plan/{viejo}/generar", json={}, headers=H)
    assert _esperar(c, viejo)["estado"] == "listo"
    assert c.post(f"/api/plan/{viejo}/exportar", headers=H).status_code == 200
    salida = config.EXPORTS / f"plan-{viejo}.xlsx"
    origen = next((config.UPLOADS / "plan").glob("*Medios viejo.xlsx"))
    assert salida.exists() and origen.exists()
    # volver a armar reemplaza el archivo, no acumula copias
    assert c.post(f"/api/plan/{viejo}/exportar", headers=H).status_code == 200
    assert len(list(config.EXPORTS.glob(f"plan-{viejo}*.xlsx"))) == 1
    hace_40 = time.time() - 40 * 86400
    with db() as k:
        k.execute("UPDATE plan SET creado_en=? WHERE id IN (?,?)", (hace_40, viejo, colgado))
        k.execute("UPDATE plan SET estado='generando' WHERE id=?", (colgado,))      # a este no se le toca nada mientras se redacta
    # permisos y ajuste
    assert c.get("/api/plan-backup").status_code == 403 and c.post("/api/plan-backup/ejecutar", headers=H).status_code == 403
    assert admin.get("/api/plan-backup").json()["dias"] == 30 and admin.get("/api/plan-backup").json()["pendientes"] == 1
    assert admin.put("/api/plan-backup", json={"dias": -1}, headers=H).status_code == 422
    assert admin.put("/api/plan-backup", json={"dias": 0}, headers=H).status_code == 200
    assert admin.post("/api/plan-backup/ejecutar", headers=H).status_code == 422            # apagado
    assert plan_servicio.mover_a_backup(0) == {"planes": 0, "archivos": 0}
    assert admin.put("/api/plan-backup", json={"dias": 30}, headers=H).status_code == 200
    r = admin.post("/api/plan-backup/ejecutar", headers=H)
    assert r.status_code == 200 and r.json()["planes"] == 1 and r.json()["archivos"] == 2 and r.json()["pendientes"] == 0
    # los archivos se movieron (no se borraron) y el plan nuevo no se tocó
    assert not salida.exists() and not origen.exists()
    carpeta = config.DATA / "backup" / "plan" / time.strftime("%Y-%m", time.localtime(hace_40)) / f"plan-{viejo}"
    assert sorted(f.name.split("-", 1)[-1] if f.name[0].isdigit() else f.name for f in carpeta.iterdir()) == sorted(["Medios viejo.xlsx", f"plan-{viejo}.xlsx"])
    assert (config.UPLOADS / "plan").exists() and any((config.UPLOADS / "plan").glob("*reciente.xlsx"))
    d = c.get(f"/api/plan/{viejo}").json()
    assert d["archivado_en"] and not d["archivo_export"] and c.get(f"/api/plan/{nuevo}").json()["archivado_en"] is None
    assert c.get(f"/api/plan/{colgado}").json()["archivado_en"] is None
    # el plan archivado sigue funcionando: pedir el Excel lo vuelve a armar solo
    assert c.get(f"/api/plan/{viejo}/excel").status_code == 200 and salida.exists()
    # el Excel rearmado de un plan ya archivado vuelve a ser pendiente y se mueve sin pisar el anterior; el original no se toca otra vez
    assert admin.get("/api/plan-backup").json()["pendientes"] == 1
    assert plan_servicio.mover_a_backup(30) == {"planes": 1, "archivos": 1}
    assert len(list(carpeta.iterdir())) == 3 and not salida.exists()
    # y repetirlo no mueve nada más
    assert plan_servicio.mover_a_backup(30) == {"planes": 0, "archivos": 0}
    assert admin.get("/api/plan-backup").json()["archivados"] == 1


# ----------------------------------------------------------------------------- con el archivo real, si está
REAL = Path(__file__).resolve().parent.parent / "samples" / "jumbo-plan-medios" / "Medios electro 08 Octubre.xlsx"


@pytest.mark.skipif(not REAL.exists(), reason="no está el Excel real del cliente en samples/")
def test_excel_real():
    r = X.limpiar(REAL)
    por = {h["nombre"]: (h["jumbo"], len(h["dinamicas"])) for h in r["hojas"]}
    assert por == {"Comercial": (3, 2), "Cuña": (1, 1), "Digital": (2, 2), "Mail FDS": (5, 5), "SMS": (0, 0)}
    assert len(r["descartadas"]) == 13
    assert any("Whatssapp" in a and "oculta" in a for a in r["avisos"]) and any("Radio Digital" in a for a in r["avisos"])


def test_el_boceto_no_repite_unidades():
    from backend.core import plan_wire as W
    b = {"unidades": 90, "garantia": "1 AÑO"}
    assert W._pie_producto("90 unidades disponibles", b) == "90 unidades disponibles · 1 año de garantía"
    assert W._pie_producto("Combínalos como quieras", b) == "Combínalos como quieras · 90 unidades · 1 año de garantía"
    assert W._pie_producto("", b) == "90 unidades · 1 año de garantía"
    assert W._pie_producto("Con 2 años de garantía", {"unidades": 300, "garantia": "2 AÑOS"}) == "Con 2 años de garantía · 300 unidades"


# ----------------------------------------------------------------------------- tono, instrucciones y branding
def _docx_con(texto: str) -> bytes:
    import zipfile
    b = io.BytesIO()
    with zipfile.ZipFile(b, "w") as z:
        z.writestr("word/document.xml", f'<?xml version="1.0"?><w:document xmlns:w="x"><w:body><w:p><w:r><w:t>{texto}</w:t></w:r></w:p></w:body></w:document>')
    return b.getvalue()


def _pdf_con(texto: str) -> bytes:
    import pymupdf
    doc = pymupdf.open()
    doc.new_page().insert_text((72, 72), texto)
    return doc.tobytes()


def test_lectura_de_documentos_de_branding():
    from backend.core import plan_branding as B
    t, rec = B.extraer("guia.txt", "Jumbo habla con calidez y dice siempre «Tarjeta Cencosud».".encode())
    assert "calidez" in t and not rec
    assert "Palabras de marca" in B.extraer("m.docx", _docx_con("Palabras de marca: cercanía &amp; alegría"))[0]
    assert "cercanía" in B.extraer("m.docx", _docx_con("Palabras de marca: cercanía &amp; alegría"))[0].lower()
    assert "Voz de Jumbo cercana" in B.extraer("m.pdf", _pdf_con("Voz de Jumbo cercana y clara en todos los medios"))[0]
    largo, rec = B.extraer("largo.txt", ("palabra " * 3000).encode())
    assert len(largo) == B.MAX_CARACTERES and rec
    for nombre, datos in (("foto.png", b"\x89PNG"), ("vacio.txt", b"  "), ("roto.docx", b"no soy un zip"), ("roto.pdf", b"%PDF-1.4 roto"),
                          ("grande.txt", b"a" * (B.MAX_BYTES + 1))):
        with pytest.raises(B.ErrorBranding):
            B.extraer(nombre, datos)
    import zipfile
    bomba = io.BytesIO()
    with zipfile.ZipFile(bomba, "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr("word/document.xml", b"0" * (B.MAX_DESCOMPRIMIDO + 10))
    with pytest.raises(B.ErrorBranding):
        B.extraer("bomba.docx", bomba.getvalue())


def test_tono_instrucciones_y_branding_llegan_a_la_ia(admin, monkeypatch):
    import json as j
    admin.put("/api/ia", json={"clave": "sk-test-" + "d" * 40}, headers=H)
    prompts = []

    def falso(ruta, cuerpo, k, timeout=90, metodo="POST"):
        prompts.append(cuerpo["messages"][1]["content"])
        props = cuerpo["response_format"]["json_schema"]["schema"]["properties"]
        texto = {c: "" for c in props}
        if "locucion" in props:
            texto["locucion"] = "¡En Jumbo! Hasta el 14 de octubre, TV a $779.900. ¡Te esperamos!"
            if "3 cuotas" in prompts[-1]:
                texto["locucion"] += " Hasta en 3 cuotas sin interés."
        elif "ap_titular" in props:
            texto.update(ap_titular="¡Renueva tu hogar!", pr_titular="Lavadora", ci_texto="Visítanos")
        else:
            texto.update(asunto="Ahorra en grande", hero_titular="Ahorra", cta="¡Visítanos!")
        return {"choices": [{"message": {"content": j.dumps(texto)}}]}
    monkeypatch.setattr(IA, "_post", falso)
    c = _usuario(admin, "plan9", {"jumbo": ["plan_medios"]})
    pid = c.post("/api/plan", files={"archivo": ("p.xlsx", _libro(), "application/octet-stream")}, headers=H).json()["id"]
    d = c.get(f"/api/plan/{pid}").json()
    assert d["opciones"]["tono"] == "defecto" and d["branding"] is None and d["ia_activa"] is True
    assert {t["clave"] for t in d["tonos"]} >= {"defecto", "festivo", "ofertas", "otro"}
    op = f"/api/plan/{pid}/opciones"
    base = {"duracion_spot": 10, "duracion_cuna": 20}
    # validaciones: tono que no existe, «otro» sin decir cuál, y textos demasiado largos
    assert c.put(op, json={**base, "tono": "gritón"}, headers=H).status_code == 422
    r = c.put(op, json={**base, "tono": "otro"}, headers=H)
    assert r.status_code == 422 and "cómo quieres" in r.json()["detail"]
    assert c.put(op, json={**base, "instrucciones": "x" * (IA.LIMITE_INSTRUCCIONES + 1)}, headers=H).status_code == 422
    assert c.put(op, json={**base, "tono": "otro", "tono_texto": "y" * (IA.LIMITE_TONO_TEXTO + 1)}, headers=H).status_code == 422
    assert c.get(f"/api/plan/{pid}").json()["opciones"]["tono"] == "defecto"          # lo rechazado no se guardó
    # lo bueno se guarda, y cambiar solo la duración no borra el tono
    assert c.put(op, json={**base, "tono": "festivo", "instrucciones": "Nunca uses la palabra imperdible."}, headers=H).status_code == 200
    assert c.put(op, json={"duracion_spot": 12, "duracion_cuna": 20}, headers=H).status_code == 200
    o = c.get(f"/api/plan/{pid}").json()["opciones"]
    assert (o["tono"], o["duracion_spot"], o["instrucciones"]) == ("festivo", 12, "Nunca uses la palabra imperdible.")
    # branding: un documento de la marca
    r = c.post(f"/api/plan/{pid}/branding", files={"archivo": ("marca.txt", "Jumbo habla con calidez y cercanía.".encode(), "text/plain")}, headers=H)
    assert r.status_code == 200 and r.json()["branding"] == {"nombre": "marca.txt", "caracteres": 35, "recortado": False}
    assert "calidez" not in j.dumps(r.json()["branding"])                              # a la pantalla solo llega el resumen, no el texto
    r = c.post(f"/api/plan/{pid}/branding", files={"archivo": ("foto.png", b"\x89PNG", "image/png")}, headers=H)
    assert r.status_code == 422 and "PDF" in r.json()["detail"]
    assert c.post(f"/api/plan/{pid}/branding", files={"archivo": ("marca.txt", b"x", "text/plain")}).status_code == 403          # sin la cabecera anti-CSRF
    # corregir el tipo de una hoja no pierde el branding
    assert c.put(f"/api/plan/{pid}/hojas", json={"hoja": "Digital", "tipo": "digital"}, headers=H).json()["branding"]["nombre"] == "marca.txt"
    # al generar, el prompt lleva el tono, las instrucciones y el branding, y deja claro que los datos mandan
    c.post(f"/api/plan/{pid}/generar", json={}, headers=H)
    assert _esperar(c, pid)["estado"] == "listo"
    assert prompts and all("Alegre y festivo" in p and "imperdible" in p and "calidez y cercanía" in p and "NUNCA sobre los datos" in p for p in prompts)
    # sin tono ni instrucciones el prompt no trae el bloque (nada cambia para quien no lo usa)
    assert c.put(op, json={**base, "tono": "defecto", "instrucciones": ""}, headers=H).status_code == 200
    assert c.delete(f"/api/plan/{pid}/branding", headers=H).json()["branding"] is None
    prompts.clear()
    spot = c.get(f"/api/plan/{pid}").json()["piezas"][1]
    c.post(f"/api/plan/{pid}/piezas/{spot['id']}/regenerar", json={}, headers=H)
    assert prompts and "ESTILO DE ESTE PLAN" not in prompts[-1]
    # un cambio concreto en una pieza: parte del texto actual y no marca como inventada la cifra que la persona pidió
    prompts.clear()
    r = c.post(f"/api/plan/{pid}/piezas/{spot['id']}/regenerar", json={"indicacion": "Menciona hasta 3 cuotas sin interés"}, headers=H)
    assert r.status_code == 200 and "3 cuotas" in r.json()["copy"]["locucion"]
    assert "Texto actual de esta pieza" in prompts[-1] and "Menciona hasta 3 cuotas sin interés" in prompts[-1]
    assert not any("3" in a and "cuotas" not in a and "no está en el Excel" in a for a in r.json()["avisos"])
    assert c.post(f"/api/plan/{pid}/piezas/{spot['id']}/regenerar", json={"indicacion": "y" * (IA.LIMITE_INDICACION + 1)}, headers=H).status_code == 422
    admin.put("/api/ia", json={"clave": ""}, headers=H)


# ----------------------------------------------------------------------------- opciones de copy, ajuste por campo, diagramaciones y aprendizaje
def _ia_falsa(monkeypatch):
    """Una IA que escribe un texto distinto en cada llamada (sin cifras, para no mezclar con los avisos) y registra los prompts."""
    import json as j
    palabras = ["alfa", "bravo", "cobre", "delta", "eco", "fuego", "gala", "hielo", "isla", "jade", "kilo", "lima"]
    estado = {"n": 0, "prompts": []}

    def falso(ruta, cuerpo, k, timeout=90, metodo="POST"):
        estado["prompts"].append(cuerpo["messages"][1]["content"])
        props = cuerpo["response_format"]["json_schema"]["schema"]["properties"]
        w = palabras[estado["n"] % len(palabras)]
        estado["n"] += 1
        if "Vas a reescribir SOLO" in cuerpo["messages"][1]["content"]:       # ajuste de un solo campo
            texto = {next(iter(props)): f"Ajustado con {w}"}
        else:
            texto = {c: "" for c in props}
            if "locucion" in props:
                texto["locucion"] = f"¡En Jumbo, {w}! Ven por tu oferta."
            elif "ap_titular" in props:
                texto.update(ap_titular=f"Titular {w}", pr_titular=f"Producto {w}", ci_texto="Visítanos")
            elif "oferta" in props and "cierre" in props:
                texto.update(titular=f"Arte {w}", oferta="40% con Tarjeta Cencosud o 30% con otro medio de pago", cierre="¡Te esperamos en Jumbo!")
            else:
                texto.update(asunto=f"Asunto {w}", hero_titular=f"Portada {w}", cta="¡Visítanos!")
        return {"choices": [{"message": {"content": j.dumps(texto)}}]}
    monkeypatch.setattr(IA, "_post", falso)
    return estado


def test_opciones_de_copy_por_categoria_y_el_excel_usa_la_elegida(admin, monkeypatch):
    admin.delete("/api/plan-aprendizaje", headers=H)
    admin.put("/api/ia", json={"clave": "sk-test-" + "e" * 40}, headers=H)
    ia = _ia_falsa(monkeypatch)
    c = _usuario(admin, "plan10", {"jumbo": ["plan_medios"]})
    pid = c.post("/api/plan", files={"archivo": ("p.xlsx", _libro(), "application/octet-stream")}, headers=H).json()["id"]
    d = c.get(f"/api/plan/{pid}").json()
    # el cuadro de materiales suma sus categorías (cm_*): las de Jumbo y la radio, la valla y el mailing de Easy
    assert d["opciones"]["n_copys"] == {"spot": 1, "cuna": 1, "digital": 1, "social": 1, "whatsapp": 1, "mail": 1,
                                        "cm_coleccion": 1, "cm_imagen": 1, "cm_spot": 1, "cm_video": 1,
                                        "cm_radio": 1, "cm_ooh": 1, "cm_mail": 1} and d["max_copys"] == 5
    op = f"/api/plan/{pid}/opciones"
    base = {"duracion_spot": 10, "duracion_cuna": 20}
    for malo in (0, 6, "tres"):
        assert c.put(op, json={**base, "n_copys": {"spot": malo}}, headers=H).status_code == 422
    assert c.put(op, json={**base, "n_copys": {"spot": 3, "cuna": 1, "digital": 2, "mail": 1}, "campana": "Día del padre"}, headers=H).status_code == 200
    o = c.get(f"/api/plan/{pid}").json()["opciones"]
    assert o["n_copys"]["spot"] == 3 and o["campana"] == "Día del padre"
    # cambiar otra cosa no borra lo que se pidió
    assert c.put(op, json={"duracion_spot": 12, "duracion_cuna": 20}, headers=H).status_code == 200
    assert c.get(f"/api/plan/{pid}").json()["opciones"]["n_copys"]["spot"] == 3
    c.post(f"/api/plan/{pid}/generar", json={}, headers=H)
    assert _esperar(c, pid)["estado"] == "listo"
    d = c.get(f"/api/plan/{pid}").json()
    spots = [p for p in d["piezas"] if p["tipo"] == "spot"]
    assert all(len(p["alternativas"]) == 3 and p["slot"] == 0 for p in spots)
    assert len({a["resumen"] for a in spots[0]["alternativas"]}) == 3                # tres opciones distintas, no la misma tres veces
    digital = next(p for p in d["piezas"] if p["tipo"] == "digital")
    cuna = next(p for p in d["piezas"] if p["tipo"] == "cuna")
    assert len(digital["alternativas"]) == 2 and cuna["alternativas"] == []          # con una sola opción no hay selector
    # las opciones nuevas se escriben sabiendo cuáles ya existen
    assert any("Opciones que ya escribiste" in p for p in ia["prompts"])
    # elegir otra opción cambia el copy de la pieza; elegir una que no existe no
    z = spots[0]["id"]
    elegida = spots[0]["alternativas"][2]["resumen"]
    r = c.post(f"/api/plan/{pid}/piezas/{z}/opcion", json={"slot": 2}, headers=H)
    assert r.status_code == 200 and r.json()["slot"] == 2 and r.json()["copy"]["locucion"][:20] == elegida[:20]
    assert c.post(f"/api/plan/{pid}/piezas/{z}/opcion", json={"slot": 3}, headers=H).status_code == 404
    # editar a mano toca la opción elegida, no las demás
    r = c.put(f"/api/plan/{pid}/piezas/{z}", json={"campos": {"locucion": "Texto de una persona."}}, headers=H).json()
    assert r["alternativas"][2]["resumen"] == "Texto de una persona." and r["alternativas"][0]["resumen"] == spots[0]["alternativas"][0]["resumen"]
    # «otra versión» reescribe solo la opción elegida y la hace distinta de las otras
    r = c.post(f"/api/plan/{pid}/piezas/{z}/regenerar", json={}, headers=H).json()
    assert r["slot"] == 2 and len(r["alternativas"]) == 3 and r["alternativas"][2]["resumen"] != "Texto de una persona."
    assert r["alternativas"][0]["resumen"] == spots[0]["alternativas"][0]["resumen"]
    # el Excel lleva la opción elegida en el plan y todas en su hoja
    assert c.post(f"/api/plan/{pid}/exportar", headers=H).status_code == 200
    wb = openpyxl.load_workbook(io.BytesIO(c.get(f"/api/plan/{pid}/excel").content))
    assert "Opciones de copy" in wb.sheetnames
    filas = list(wb["Opciones de copy"].iter_rows(min_row=2, values_only=True))
    assert sum(1 for f in filas if f[4] == "Elegida") == 3                           # spot 1, spot 2 y digital
    assert sum(1 for f in filas if f[2] and f[2].startswith("Opción")) == 3 + 3 + 2
    # un plan donde todo es una sola opción no trae esa hoja
    admin.put("/api/ia", json={"clave": ""}, headers=H)


def test_ajustar_un_campo_con_ia_solo_toca_ese_campo(admin, monkeypatch):
    admin.put("/api/ia", json={"clave": "sk-test-" + "f" * 40}, headers=H)
    ia = _ia_falsa(monkeypatch)
    c = _usuario(admin, "plan11", {"jumbo": ["plan_medios"]})
    pid = c.post("/api/plan", files={"archivo": ("p.xlsx", _libro(), "application/octet-stream")}, headers=H).json()["id"]
    c.post(f"/api/plan/{pid}/generar", json={}, headers=H)
    assert _esperar(c, pid)["estado"] == "listo"
    dig = next(p for p in c.get(f"/api/plan/{pid}").json()["piezas"] if p["tipo"] == "digital")
    url = f"/api/plan/{pid}/piezas/{dig['id']}/ajustar"
    assert c.post(url, json={"campo": "ap_titular", "indicacion": "  "}, headers=H).status_code == 422
    assert c.post(url, json={"campo": "no_existe", "indicacion": "más corto"}, headers=H).status_code == 502
    antes = dig["copy"]
    r = c.post(url, json={"campo": "pr_titular", "indicacion": "más corto"}, headers=H)
    assert r.status_code == 200, r.text
    r = r.json()
    assert r["copy"]["pr_titular"].startswith("Ajustado con") and r["origen"] == "ia"
    assert all(r["copy"][k] == antes[k] for k in antes if k != "pr_titular")         # los demás campos quedan igual
    assert len(r["versiones"]) == 1 and "Producto" in r["versiones"][0]["resumen"] + antes["pr_titular"]
    assert "Texto actual de la pieza" in ia["prompts"][-1] and "más corto" in ia["prompts"][-1]
    # el Excel que se baja ya trae el ajuste, sin que nadie lo vuelva a armar
    assert c.post(f"/api/plan/{pid}/exportar", headers=H).status_code == 200
    time.sleep(0.05)
    r2 = c.post(url, json={"campo": "ap_titular", "indicacion": "más alegre"}, headers=H).json()
    wb = openpyxl.load_workbook(io.BytesIO(c.get(f"/api/plan/{pid}/excel").content))
    ws = wb["Plan Jumbo"]
    col = [x.value for x in ws[1]].index("Propuesta copy") + 1
    textos = " ".join(str(ws.cell(row=i, column=col).value or "") for i in range(2, ws.max_row + 1))
    assert r2["copy"]["ap_titular"] in textos
    # sin llave no se puede ajustar con IA y se explica
    admin.put("/api/ia", json={"clave": ""}, headers=H)
    r = c.post(url, json={"campo": "pr_titular", "indicacion": "más corto"}, headers=H)
    assert r.status_code == 502 and "llave" in r.json()["detail"]


def test_diagramaciones_y_lo_que_aprende(admin, monkeypatch):
    admin.delete("/api/plan-aprendizaje", headers=H)
    admin.put("/api/ia", json={"clave": "sk-test-" + "g" * 40}, headers=H)
    _ia_falsa(monkeypatch)
    c = _usuario(admin, "plan12", {"jumbo": ["plan_medios"]})
    sin_admin = c.get("/api/plan-aprendizaje")
    assert sin_admin.status_code == 403 and c.delete("/api/plan-aprendizaje", headers=H).status_code == 403

    def nuevo(campana):
        pid = c.post("/api/plan", files={"archivo": ("p.xlsx", _libro(), "application/octet-stream")}, headers=H).json()["id"]
        c.put(f"/api/plan/{pid}/opciones", json={"duracion_spot": 10, "duracion_cuna": 20, "campana": campana}, headers=H)
        c.post(f"/api/plan/{pid}/generar", json={}, headers=H)
        assert _esperar(c, pid)["estado"] == "listo"
        return pid, {p["tipo"]: p for p in c.get(f"/api/plan/{pid}").json()["piezas"] if p["tipo"] in ("digital", "mail")}

    pid, ps = nuevo("Día del padre")
    dig, mail = ps["digital"], ps["mail"]
    assert len(dig["diagramaciones"]) == 3 and len(mail["diagramaciones"]) == 3 and dig["diag_elegida"] is False
    # la misma campaña arranca siempre con la misma disposición; otra campaña puede arrancar con otra
    assert nuevo("Día del padre")[1]["digital"]["diag"] == dig["diag"]
    # pasar a la siguiente cambia el wireframe (otra imagen, otra versión) y da la vuelta
    png0 = c.get(f"/api/plan/{pid}/piezas/{dig['id']}/wireframe.png?v={dig['version']}").content
    r = c.post(f"/api/plan/{pid}/piezas/{dig['id']}/diagramacion", json={}, headers=H).json()
    assert r["diag"] == (dig["diag"] + 1) % 3 and r["diag_elegida"] is True and r["version"] > dig["version"]
    png1 = c.get(f"/api/plan/{pid}/piezas/{dig['id']}/wireframe.png?v={r['version']}").content
    assert png1[:8] == b"\x89PNG\r\n\x1a\n" and png1 != png0
    for _ in range(2):
        r = c.post(f"/api/plan/{pid}/piezas/{dig['id']}/diagramacion", json={}, headers=H).json()
    assert r["diag"] == dig["diag"]
    assert c.post(f"/api/plan/{pid}/piezas/{dig['id']}/diagramacion", json={"diag": 3}, headers=H).status_code == 404
    assert c.post(f"/api/plan/{pid}/piezas/{dig['id']}/diagramacion", json={"diag": 2}, headers=H).json()["diag"] == 2
    spot = next(p for p in c.get(f"/api/plan/{pid}").json()["piezas"] if p["tipo"] == "spot")
    assert c.post(f"/api/plan/{pid}/piezas/{spot['id']}/diagramacion", json={}, headers=H).status_code == 422
    # el mail también tiene sus disposiciones
    m1 = c.post(f"/api/plan/{pid}/piezas/{mail['id']}/diagramacion", json={"diag": 1}, headers=H).json()
    assert m1["diag"] == 1
    # al descargar el Excel, la campaña queda aprendida
    assert c.post(f"/api/plan/{pid}/exportar", headers=H).status_code == 200
    ap = admin.get("/api/plan-aprendizaje").json()
    assert {(x["tipo"], x["campana"], x["diag"], x["veces"]) for x in ap["diagramaciones"]} == {("digital", "día del padre", 2, 1), ("mail", "día del padre", 1, 1)}
    assert ap["copys_aprobados"]["spot"] >= 1
    # volver a descargar no suma dos veces, y si cambió la disposición se corrige el conteo
    assert c.post(f"/api/plan/{pid}/exportar", headers=H).status_code == 200
    c.post(f"/api/plan/{pid}/piezas/{dig['id']}/diagramacion", json={"diag": 0}, headers=H)
    c.get(f"/api/plan/{pid}/excel")                                                # desactualizado: se arma solo con la disposición nueva
    ap = admin.get("/api/plan-aprendizaje").json()
    assert {(x["tipo"], x["diag"], x["veces"]) for x in ap["diagramaciones"]} == {("digital", 0, 1), ("mail", 1, 1)}
    # un plan nuevo de la misma campaña arranca con lo que se dejó
    pid2, ps2 = nuevo("Día del padre")
    assert ps2["digital"]["diag"] == 0 and ps2["mail"]["diag"] == 1
    # lo aprendido se lo muestran a la IA como ejemplo (sin datos de otro plan en los campos)
    # y la administración puede borrarlo
    assert admin.delete("/api/plan-aprendizaje", headers=H).json() == {"diagramaciones": [], "copys_aprobados": {"spot": 0, "cuna": 0, "digital": 0, "social": 0, "whatsapp": 0, "mail": 0}}
    admin.put("/api/ia", json={"clave": ""}, headers=H)


def test_el_excel_se_arma_de_nuevo_si_algo_cambio(admin, monkeypatch):
    admin.put("/api/ia", json={"clave": "sk-test-" + "h" * 40}, headers=H)
    _ia_falsa(monkeypatch)
    c = _usuario(admin, "plan13", {"jumbo": ["plan_medios"]})
    pid = c.post("/api/plan", files={"archivo": ("p.xlsx", _libro(), "application/octet-stream")}, headers=H).json()["id"]
    c.post(f"/api/plan/{pid}/generar", json={}, headers=H)
    assert _esperar(c, pid)["estado"] == "listo"
    c.post(f"/api/plan/{pid}/exportar", headers=H)
    spot = next(p for p in c.get(f"/api/plan/{pid}").json()["piezas"] if p["tipo"] == "spot")
    time.sleep(0.05)
    c.put(f"/api/plan/{pid}/piezas/{spot['id']}", json={"campos": {"locucion": "Locución de última hora, cambiada después de armar."}}, headers=H)
    wb = openpyxl.load_workbook(io.BytesIO(c.get(f"/api/plan/{pid}/excel").content))
    ws = wb["Plan Jumbo"]
    col = [x.value for x in ws[1]].index("Propuesta copy") + 1
    assert any("última hora" in str(ws.cell(row=i, column=col).value or "") for i in range(2, ws.max_row + 1))
    admin.put("/api/ia", json={"clave": ""}, headers=H)


# ----------------------------------------------------------------------------- biblia de Food
LEGAL = "2.000 Unidades nacionales. Aplica en línea de cajas. No acumulable con otros descuentos."


def _libro_food() -> bytes:
    """Una biblia de Food como la del cliente: plan de dinámicas por descuento, con los medios de cada una (armada aquí, sin datos reales)."""
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = "Propuesta Dinamica FDS  "
    ws["G1"] = "Valor"
    enc = ["SECTOR", "SECCION", "BANDERA", "TIPO", "Descripción", "Fecha vigencia", "Vta Estimada Dinamica", "MASIVOS", "DIGITAL", "DIRIGIDAS",
           "Propuesta Planificación", "Legales", "Ubicación de foto"]
    for j, t in enumerate(enc, 1):
        ws.cell(row=3, column=j, value=t)
    filas = [
        [2, 24, "JUMBO // METRO", "OCTAVILLA", "40% TMC - 30% OMP EN POLLO REFRIGERADO BUCANERO", "09 AL 12 OCT", 101464712, "TV SOLO JUMBO", None, "WHATSAPP JUMBO", "TV JUMBO // WHATSAPP JUMBO", LEGAL, "Cuartilla Jumbo del 02 al 04 Oct"],
        [6, 6, "JUMBO", "OCTAVILLA", "40% DTO TMC O GRUPO AVAL O 30% DTO EN LACTEOS", "09 AL 12 OCT", 151043432, None, "DIGITAL JUMBO", None, "TV JUMBO // CUÑA METRO", LEGAL, "Cuartilla Jumbo del 02 al 04 Oct"],
        [2, 24, "METRO", "OCTAVILLA", "CARNE DE RES PARA ASAR X500G PRECIO AHORA", "09 AL 12 OCT", 62823743, None, "DIGITAL METRO", None, "DIGITAL METRO", LEGAL, "Cuartilla Metro"],
        [1, 14, "JUMBO", "OCTAVILLA", "25% TMC O 20% OMP EN CAFE", "09 AL 12 OCT", 52188329, None, None, None, None, LEGAL, "Cuartilla Jumbo"],
        [6, 61, "JUMBO // METRO", "OCTAVILLA", "40% DTO CLIENTES PUNTOS O 30% DTO EN ROPA INTERIOR", "10 AL 11 OCT", 133028470, "CUÑA SOLO JUMBO", None, None, "CUÑA JUMBO", LEGAL, "Cuartilla Jumbo y/o Metro"],
    ]
    for i, f in enumerate(filas, 4):
        for j, v in enumerate(f, 1):
            ws.cell(row=i, column=j, value=v)
    viejo = wb.create_sheet("Propuesta Dinamica FDS  (3)")      # una hoja vieja de otro formato: no se lee
    for j, t in enumerate(["SECTOR", "SECCION", "BANDERA", "TIPO", "Familia", "Descripción", "Fecha vigencia"], 1):
        viejo.cell(row=3, column=j, value=t)
    viejo.cell(row=5, column=3, value="JUMBO")
    viejo.cell(row=5, column=6, value="Pague 2 lleve 4")
    b = io.BytesIO()
    wb.save(b)
    return b.getvalue()


def test_la_biblia_de_food_se_lee_por_medio(admin):
    c = _usuario(admin, "plan20", {"jumbo": ["plan_medios"]})
    r = c.post("/api/plan", files={"archivo": ("Biblia Medios del 09 al 12 Oct.xlsx", _libro_food(), "application/octet-stream")}, data={"biblia": "food"}, headers=H)
    assert r.status_code == 200, r.text
    d = r.json()
    assert d["biblia"] == "food" and d["estado"] == "limpio"
    # una pieza por dinámica y por medio de Jumbo: los medios de Metro quedan fuera
    assert [(p["tipo"], p["hoja"]) for p in d["piezas"]] == [
        ("spot", "Food · TV"), ("spot", "Food · TV"), ("cuna", "Food · Cuña"), ("digital", "Food · Digital"), ("whatsapp", "Food · WhatsApp")]
    assert [p["con_copy"] for p in d["piezas"]] == [True, True, True, True, True]      # WhatsApp también lleva copy
    assert any("no dicen en qué medio" in a for a in d["avisos"]) and d["ignoradas"] == ["Propuesta Dinamica FDS  (3)"]
    assert {x["agrupado"] for x in d["descartadas_detalle"]} == {"METRO"}
    pollo = d["piezas"][0]["dinamicas"][0]
    assert pollo["llamado"] and "POLLO" in pollo["texto"] and pollo["vigencia"] == "09 AL 12 OCTUBRE"      # el mes completo, para la locución
    # sin llave se arma el flujo igual y el Excel de salida lleva solo lo que esta biblia llena
    assert c.post(f"/api/plan/{d['id']}/generar", json={}, headers=H).status_code == 200
    assert _esperar(c, d["id"])["estado"] == "listo"
    assert c.post(f"/api/plan/{d['id']}/exportar", headers=H).status_code == 200
    ws = openpyxl.load_workbook(io.BytesIO(c.get(f"/api/plan/{d['id']}/excel").content))["Plan Jumbo"]
    enc = [x.value for x in ws[1]]
    assert "Bandera" in enc and "Descripción de la dinámica" in enc and "Legales" in enc and "Propuesta Planificación" in enc
    assert "PVP TMC" not in enc and "Código EAN/SAP" not in enc
    assert {ws.cell(row=i, column=1).value for i in range(2, ws.max_row + 1)} == {"Food · TV", "Food · Cuña", "Food · Digital", "Food · WhatsApp"}


def test_elegir_la_biblia_equivocada_se_explica(admin):
    c = _usuario(admin, "plan21", {"jumbo": ["plan_medios"]})
    mal = c.post("/api/plan", files={"archivo": ("p.xlsx", _libro_food(), "application/octet-stream")}, data={"biblia": "electro"}, headers=H)
    assert mal.status_code == 422 and "parece la biblia de Food" in mal.json()["detail"]
    mal = c.post("/api/plan", files={"archivo": ("p.xlsx", _libro(), "application/octet-stream")}, data={"biblia": "food"}, headers=H)
    assert mal.status_code == 422 and "parece la biblia de Electro" in mal.json()["detail"]
    assert c.post("/api/plan", files={"archivo": ("p.xlsx", _libro(), "application/octet-stream")}, data={"biblia": "otra"}, headers=H).status_code == 422
    # sin decir cuál sigue siendo Electro (así lo usaban antes)
    ok = c.post("/api/plan", files={"archivo": ("p.xlsx", _libro(), "application/octet-stream")}, headers=H)
    assert ok.status_code == 200 and ok.json()["biblia"] == "electro"
    assert {p["biblia"] for p in c.get("/api/plan").json() if p["id"] == ok.json()["id"]} == {"electro"}


def test_food_con_ia_dice_los_medios_de_pago_y_la_campana(admin, monkeypatch):
    admin.put("/api/ia", json={"clave": "sk-test-" + "i" * 40}, headers=H)
    ia = _ia_falsa(monkeypatch)
    c = _usuario(admin, "plan22", {"jumbo": ["plan_medios"]})
    pid = c.post("/api/plan", files={"archivo": ("f.xlsx", _libro_food(), "application/octet-stream")}, data={"biblia": "food"}, headers=H).json()["id"]
    c.put(f"/api/plan/{pid}/opciones", json={"duracion_spot": 10, "duracion_cuna": 10, "campana": "Aniversario Jumbo"}, headers=H)
    c.post(f"/api/plan/{pid}/generar", json={}, headers=H)
    assert _esperar(c, pid)["estado"] == "listo"
    todos = " ".join(ia["prompts"])
    assert "dinámica de descuento de Food" in todos and "OMP es otro medio de pago" in todos
    assert "La campaña de este plan se llama «Aniversario Jumbo»" in todos
    spots = [p for p in ia["prompts"] if "Escribe la locución de un spot de TV" in p]
    cunas = [p for p in ia["prompts"] if "Escribe la locución de un cuña de radio" in p or "Escribe la locución de un cuña" in p]
    assert spots and all("¡Te esperamos!" in p for p in spots)
    assert cunas and all("vigilada superintendencia financiera de Colombia" in p for p in cunas)
    admin.put("/api/ia", json={"clave": ""}, headers=H)


# ----------------------------------------------------------------------------- el check y la PPT
def _textos_pptx(datos: bytes):
    from pptx import Presentation
    prs = Presentation(io.BytesIO(datos))
    out, notas = [], []
    for sl in prs.slides:
        out.append(" ".join(sh.text_frame.text for sh in sl.shapes if sh.has_text_frame))
        notas.append(sl.notes_slide.notes_text_frame.text if sl.has_notes_slide else "")
    return out, notas


def test_el_check_y_la_ppt_llevan_lo_ultimo(admin, monkeypatch):
    admin.delete("/api/plan-aprendizaje", headers=H)
    admin.put("/api/ia", json={"clave": "sk-test-" + "j" * 40}, headers=H)
    _ia_falsa(monkeypatch)
    c = _usuario(admin, "plan23", {"jumbo": ["plan_medios"]})
    pid = c.post("/api/plan", files={"archivo": ("Medios electro.xlsx", _libro(), "application/octet-stream")}, headers=H).json()["id"]
    c.put(f"/api/plan/{pid}/opciones", json={"duracion_spot": 10, "duracion_cuna": 20, "n_copys": {"spot": 2, "cuna": 1, "digital": 1, "mail": 1}, "campana": "Día del padre"}, headers=H)
    # sin propuestas todavía no hay check, y sin check no hay PPT
    assert c.post(f"/api/plan/{pid}/aprobar", headers=H).status_code == 409
    assert c.get(f"/api/plan/{pid}/ppt").status_code == 409
    c.post(f"/api/plan/{pid}/generar", json={}, headers=H)
    assert _esperar(c, pid)["estado"] == "listo"
    d = c.get(f"/api/plan/{pid}").json()
    assert d["aprobado"] is None and c.get(f"/api/plan/{pid}/ppt").status_code == 409
    assert c.post(f"/api/plan/{pid}/aprobar", json={}).status_code == 403                      # sin la cabecera anti-CSRF
    ok = c.post(f"/api/plan/{pid}/aprobar", headers=H)
    assert ok.status_code == 200 and ok.json()["aprobado"]["vigente"] is True and ok.json()["aprobado"]["por"] == "Plan23"
    r = c.get(f"/api/plan/{pid}/ppt")
    assert r.status_code == 200 and "presentationml" in r.headers["content-type"] and ".pptx" in r.headers["content-disposition"]
    textos, notas = _textos_pptx(r.content)
    todo = " ".join(textos)
    assert "Propuesta de textos" in textos[0] and "Día del padre" in textos[0] and "Plan23" in textos[0]
    assert "Spots de TV" not in todo and "TV" in todo and "CUÑAS" in todo and "DIGITAL" in todo and "MAIL" in todo
    assert any("Bloque 1 y 2" in t and "Mail" in t for t in textos)                           # el mail se reparte: nada se corta
    spot = next(p for p in d["piezas"] if p["tipo"] == "spot")
    assert spot["copy"]["locucion"] in todo                                                    # la opción elegida va en la lámina
    otras = [a["resumen"] for a in spot["alternativas"] if a["slot"] != spot["slot"]]
    assert any("Otras opciones de copy" in n and otras[0][:25] in n for n in notas)            # las demás, en las notas
    # un cambio después del check lo quita: la PPT no sale con algo que nadie aprobó
    time.sleep(0.05)
    nuevo = "Locución cambiada después del check, hasta el 14 de octubre."
    assert c.put(f"/api/plan/{pid}/piezas/{spot['id']}", json={"campos": {"locucion": nuevo}}, headers=H).status_code == 200
    d2 = c.get(f"/api/plan/{pid}").json()
    assert d2["aprobado"]["vigente"] is False
    mal = c.get(f"/api/plan/{pid}/ppt")
    assert mal.status_code == 409 and "Cambiaste algo después del check" in mal.json()["detail"]
    assert c.post(f"/api/plan/{pid}/aprobar", headers=H).status_code == 200
    assert nuevo in " ".join(_textos_pptx(c.get(f"/api/plan/{pid}/ppt").content)[0])         # a la segunda sí lleva el ajuste
    # otra diagramación también cuenta como cambio
    dig = next(p for p in d2["piezas"] if p["tipo"] == "digital")
    time.sleep(0.05)
    c.post(f"/api/plan/{pid}/piezas/{dig['id']}/diagramacion", json={"diag": 2}, headers=H)
    assert c.get(f"/api/plan/{pid}/ppt").status_code == 409
    # quitar el check
    assert c.delete(f"/api/plan/{pid}/aprobar", headers=H).json()["aprobado"] is None
    assert c.get(f"/api/plan/{pid}/ppt").status_code == 409
    # dar el check deja lo aprendido
    c.post(f"/api/plan/{pid}/aprobar", headers=H)
    ap = admin.get("/api/plan-aprendizaje").json()
    assert ap["copys_aprobados"]["spot"] >= 1 and any(x["diag"] == 2 for x in ap["diagramaciones"])
    # un usuario sin acceso a Jumbo no baja la PPT
    sin = _usuario(admin, "sinplan2", {"tarjeta": ["generar"]})
    assert sin.get(f"/api/plan/{pid}/ppt").status_code == 403
    admin.put("/api/ia", json={"clave": ""}, headers=H)


def test_la_ppt_de_food(admin, monkeypatch):
    admin.put("/api/ia", json={"clave": "sk-test-" + "k" * 40}, headers=H)
    _ia_falsa(monkeypatch)
    c = _usuario(admin, "plan24", {"jumbo": ["plan_medios"]})
    pid = c.post("/api/plan", files={"archivo": ("Biblia Food.xlsx", _libro_food(), "application/octet-stream")}, data={"biblia": "food"}, headers=H).json()["id"]
    c.post(f"/api/plan/{pid}/generar", json={}, headers=H)
    assert _esperar(c, pid)["estado"] == "listo"
    assert c.post(f"/api/plan/{pid}/aprobar", headers=H).status_code == 200
    r = c.get(f"/api/plan/{pid}/ppt")
    assert r.status_code == 200 and "Food" in r.headers["content-disposition"]
    textos, _ = _textos_pptx(r.content)
    todo = " ".join(textos)
    assert "BIBLIA FOOD" in textos[0] and "Biblia Food" in todo
    assert "en pollo refrigerado bucanero" in todo                   # el título de la dinámica en frase, no en mayúsculas sostenidas
    assert "2.000 Unidades nacionales" in todo                    # los legales del cliente van con su dinámica
    assert "WHATSAPP" in todo and "Textos del arte".upper() in todo    # WhatsApp es una pieza más, con los textos del arte
    # el Excel de apoyo se arma solo la primera vez
    assert c.get(f"/api/plan/{pid}/excel").status_code == 200
    admin.put("/api/ia", json={"clave": ""}, headers=H)


# ----------------------------------------------------------------------------- referencias y material extra
def _pdf_con_texto(texto: str) -> bytes:
    import pymupdf
    doc = pymupdf.open()
    doc.new_page().insert_text((72, 72), texto)
    return doc.tobytes()


def _pptx_con_texto(texto: str) -> bytes:
    from pptx import Presentation
    prs = Presentation()
    sl = prs.slides.add_slide(prs.slide_layouts[5])
    sl.shapes.title.text = texto
    b = io.BytesIO()
    prs.save(b)
    return b.getvalue()


def _png() -> bytes:
    from PIL import Image
    b = io.BytesIO()
    Image.new("RGB", (400, 300), (0, 166, 81)).save(b, "PNG")
    return b.getvalue()


def test_referencias_y_material_extra(admin, monkeypatch):
    admin.put("/api/ia", json={"clave": "sk-test-" + "m" * 40}, headers=H)
    ia = _ia_falsa(monkeypatch)
    c = _usuario(admin, "plan25", {"jumbo": ["plan_medios"]})
    pid = c.post("/api/plan", files={"archivo": ("p.xlsx", _libro(), "application/octet-stream")}, headers=H).json()["id"]
    url = f"/api/plan/{pid}/referencias"
    assert c.get(f"/api/plan/{pid}").json()["referencias"] == []
    arch = lambda *fs: [("archivos", f) for f in fs]      # noqa: E731
    pdf = ("guia.pdf", _pdf_con_texto("Siempre decimos Jumbo, donde si rinde y cerramos con una invitacion."), "application/pdf")
    ppt = ("Semana anterior.pptx", _pptx_con_texto("Aniversario Jumbo con la tarjeta de siempre"), "application/octet-stream")
    img = ("foto referencia.png", _png(), "image/png")
    xl = ("datos.xlsx", _libro(), "application/octet-stream")
    # sin la cabecera anti-CSRF, un tipo que no sirve o un archivo que no es lo que dice: no se guarda nada
    assert c.post(url, files=arch(pdf)).status_code == 403
    mal = c.post(url, files=arch(("virus.exe", b"MZ....", "application/octet-stream")), headers=H)
    assert mal.status_code == 422 and "no se puede adjuntar" in mal.json()["detail"]
    mal = c.post(url, files=arch(("falso.pdf", b"esto no es un pdf", "application/pdf")), headers=H)
    assert mal.status_code == 422 and "no es un PDF válido" in mal.json()["detail"]
    mal = c.post(url, files=arch(("falsa.png", b"no es imagen", "image/png")), headers=H)
    assert mal.status_code == 422 and "no es una imagen válida" in mal.json()["detail"]
    mal = c.post(url, files=arch(pdf, ("falso.docx", b"nada", "application/octet-stream")), headers=H)       # uno malo: ninguno entra
    assert mal.status_code == 422 and c.get(f"/api/plan/{pid}").json()["referencias"] == []
    # varios a la vez
    r = c.post(url, files=arch(pdf, ppt, img, xl, ("notas.txt", "Nunca prometer entregas el mismo dia.".encode(), "text/plain")), headers=H)
    assert r.status_code == 200, r.text
    refs = r.json()["referencias"]
    assert [x["nombre"] for x in refs] == ["guia.pdf", "Semana anterior.pptx", "foto referencia.png", "datos.xlsx", "notas.txt"]
    assert [x["tipo"] for x in refs] == ["texto", "texto", "imagen", "archivo", "texto"]
    assert refs[0]["lee"] > 20 and refs[1]["lee"] > 20 and refs[2]["lee"] == 0 and refs[3]["lee"] == 0
    assert "texto" not in refs[0]                                         # a la pantalla llega el resumen, no el texto
    # se bajan tal cual, siempre como descarga
    d = c.get(f"{url}/{refs[2]['id']}")
    assert d.status_code == 200 and d.content == _png() and "attachment" in d.headers["content-disposition"]
    assert d.headers["x-content-type-options"] == "nosniff"
    assert c.get(f"{url}/noexiste").status_code == 404
    # la IA ve el texto de los documentos como ejemplo, no el de las imágenes ni los datos de las pieza
    c.post(f"/api/plan/{pid}/generar", json={}, headers=H)
    assert _esperar(c, pid)["estado"] == "listo"
    todos = " ".join(ia["prompts"])
    assert "Material de referencia que subió quien arma el plan" in todos and "donde si rinde" in todos
    assert "Aniversario Jumbo con la tarjeta de siempre" in todos and "Nunca prometer entregas" in todos
    assert "NO son de esta pieza" in todos
    # corregir el tipo de una hoja (antes de generar) no pierde las referencias: se prueba con otro plan
    otro = c.post("/api/plan", files={"archivo": ("o.xlsx", _libro(), "application/octet-stream")}, headers=H).json()["id"]
    c.post(f"/api/plan/{otro}/referencias", files=arch(pdf), headers=H)
    assert c.put(f"/api/plan/{otro}/hojas", json={"hoja": "Digital", "tipo": "digital"}, headers=H).json()["referencias"][0]["nombre"] == "guia.pdf"
    # en la PPT va una lámina final con lo adjuntado
    assert c.post(f"/api/plan/{pid}/aprobar", headers=H).status_code == 200
    textos, _ = _textos_pptx(c.get(f"/api/plan/{pid}/ppt").content)
    assert "Material de referencia" in textos[-1] and "foto referencia.png" in textos[-1] and "guia.pdf" in textos[-1]
    # quitar
    q = c.delete(f"{url}/{refs[0]['id']}", headers=H)
    assert q.status_code == 200 and [x["nombre"] for x in q.json()["referencias"]][0] == "Semana anterior.pptx"
    assert c.get(f"{url}/{refs[0]['id']}").status_code == 404
    # sin referencias la PPT no lleva esa lámina
    for x in q.json()["referencias"]:
        c.delete(f"{url}/{x['id']}", headers=H)
    c.post(f"/api/plan/{pid}/aprobar", headers=H)
    assert "Material de referencia" not in " ".join(_textos_pptx(c.get(f"/api/plan/{pid}/ppt").content)[0])
    # límites y permisos
    muchos = [("archivos", (f"n{i}.txt", f"Texto de prueba numero {i} con suficiente largo.".encode(), "text/plain")) for i in range(13)]
    lim = c.post(url, files=muchos, headers=H)
    assert lim.status_code == 422 and "hasta 12" in lim.json()["detail"]
    sin = _usuario(admin, "sinplan3", {"tarjeta": ["generar"]})
    assert sin.post(url, files=arch(pdf), headers=H).status_code == 403 and sin.get(f"{url}/x").status_code == 403
    admin.put("/api/ia", json={"clave": ""}, headers=H)


def test_el_boceto_del_mail_dice_donde_esta_cada_bloque(admin, monkeypatch):
    admin.put("/api/ia", json={"clave": "sk-test-" + "n" * 40}, headers=H)
    _ia_falsa(monkeypatch)
    c = _usuario(admin, "plan26", {"jumbo": ["plan_medios"]})
    pid = c.post("/api/plan", files={"archivo": ("p.xlsx", _libro(), "application/octet-stream")}, headers=H).json()["id"]
    c.post(f"/api/plan/{pid}/generar", json={}, headers=H)
    assert _esperar(c, pid)["estado"] == "listo"
    d = c.get(f"/api/plan/{pid}").json()
    mail = next(p for p in d["piezas"] if p["tipo"] == "mail")
    m = c.get(f"/api/plan/{pid}/piezas/{mail['id']}/wireframe-mapa?v={mail['version']}")
    assert m.status_code == 200
    m = m.json()
    assert len(m["bloques"]) == len(mail["dinamicas"])
    tramos = [m["portada"]] + m["bloques"] + [m["cierre"]]
    assert all(0 <= a < b <= 1.0001 for a, b in tramos)
    assert all(tramos[i][1] <= tramos[i + 1][0] + 0.001 for i in range(len(tramos) - 1))     # en orden y sin pisarse
    # cambiar la diagramación mueve los bloques
    otra = c.post(f"/api/plan/{pid}/piezas/{mail['id']}/diagramacion", json={"diag": 2}, headers=H).json()
    m2 = c.get(f"/api/plan/{pid}/piezas/{mail['id']}/wireframe-mapa?v={otra['version']}").json()
    assert m2["bloques"] != m["bloques"]
    spot = next(p for p in d["piezas"] if p["tipo"] == "spot")
    assert c.get(f"/api/plan/{pid}/piezas/{spot['id']}/wireframe-mapa").status_code == 404
    sin = _usuario(admin, "sinplan4", {"tarjeta": ["generar"]})
    assert sin.get(f"/api/plan/{pid}/piezas/{mail['id']}/wireframe-mapa").status_code == 403
    admin.put("/api/ia", json={"clave": ""}, headers=H)


def test_whatsapp_es_una_pieza_con_copy_despues_de_digital(admin, monkeypatch):
    admin.put("/api/ia", json={"clave": "sk-test-" + "o" * 40}, headers=H)
    ia = _ia_falsa(monkeypatch)
    c = _usuario(admin, "plan27", {"jumbo": ["plan_medios"]})
    pid = c.post("/api/plan", files={"archivo": ("Food.xlsx", _libro_food(), "application/octet-stream")}, data={"biblia": "food"}, headers=H).json()["id"]
    d = c.get(f"/api/plan/{pid}").json()
    wa = next(p for p in d["piezas"] if p["tipo"] == "whatsapp")
    assert wa["con_copy"] and wa["wireframe"] and wa["estado"] == "pendiente"
    assert [x["clave"] for x in wa["campos"]] == ["titular", "oferta", "cierre"]
    assert c.put(f"/api/plan/{pid}/opciones", json={"duracion_spot": 10, "duracion_cuna": 10, "n_copys": {"whatsapp": 2}}, headers=H).status_code == 200
    c.post(f"/api/plan/{pid}/generar", json={}, headers=H)
    assert _esperar(c, pid)["estado"] == "listo"
    d = c.get(f"/api/plan/{pid}").json()
    wa = next(p for p in d["piezas"] if p["tipo"] == "whatsapp")
    assert wa["estado"] == "listo" and wa["copy"]["titular"].startswith("Arte ") and len(wa["alternativas"]) == 2
    prompt = next(p for p in ia["prompts"] if "arte de WhatsApp" in p)
    assert "no es un mensaje de chat" in prompt and "dinámica de descuento de Food" in prompt
    # el boceto es el arte cuadrado con los textos
    w = c.get(f"/api/plan/{pid}/piezas/{wa['id']}/wireframe.png?v={wa['version']}")
    assert w.status_code == 200 and w.content[:8] == b"\x89PNG\r\n\x1a\n"
    # ajustar un texto del arte con IA
    r = c.post(f"/api/plan/{pid}/piezas/{wa['id']}/ajustar", json={"campo": "oferta", "indicacion": "más corto"}, headers=H)
    assert r.status_code == 200 and r.json()["copy"]["oferta"].startswith("Ajustado con") and r.json()["copy"]["titular"] == wa["copy"]["titular"]
    # en la PPT va después de digital y antes del mail, con sus textos
    assert c.post(f"/api/plan/{pid}/aprobar", headers=H).status_code == 200
    textos, _ = _textos_pptx(c.get(f"/api/plan/{pid}/ppt").content)
    separadores = [t.split()[0] for t in textos if "pieza" in t and t.split()[0] in ("TV", "CUÑAS", "DIGITAL", "WHATSAPP", "MAIL")]
    assert separadores.index("DIGITAL") < separadores.index("WHATSAPP")
    assert any("Titular del arte" in t and "Arte " in t for t in textos)
    # el Excel lleva su boceto y su copy
    wb = openpyxl.load_workbook(io.BytesIO(c.get(f"/api/plan/{pid}/excel").content))
    assert len(wb["Plan Jumbo"]._images) >= 2
    admin.put("/api/ia", json={"clave": ""}, headers=H)


def test_planes_de_antes_esperan_la_propuesta_de_whatsapp(admin, monkeypatch):
    from backend.core import plan_servicio
    from backend.db.conexion import db
    admin.put("/api/ia", json={"clave": "sk-test-" + "p" * 40}, headers=H)
    _ia_falsa(monkeypatch)
    c = _usuario(admin, "plan28", {"jumbo": ["plan_medios"]})
    pid = c.post("/api/plan", files={"archivo": ("Food.xlsx", _libro_food(), "application/octet-stream")}, data={"biblia": "food"}, headers=H).json()["id"]
    c.post(f"/api/plan/{pid}/generar", json={}, headers=H)
    assert _esperar(c, pid)["estado"] == "listo"
    wa = next(p for p in c.get(f"/api/plan/{pid}").json()["piezas"] if p["tipo"] == "whatsapp")
    # así quedaba una pieza de WhatsApp antes de que llevara copy: sin copy y «sin_copy»
    with db() as cx:
        cx.execute("UPDATE plan_pieza SET copy=NULL, origen=NULL, alternativas='[]', estado='sin_copy' WHERE id=?", (wa["id"],))
        plan_servicio.al_arrancar(cx)
    wa = next(p for p in c.get(f"/api/plan/{pid}").json()["piezas"] if p["tipo"] == "whatsapp")
    assert wa["estado"] == "pendiente" and wa["copy"] is None
    assert c.post(f"/api/plan/{pid}/aprobar", headers=H).status_code == 409                    # no se aprueba con una pieza sin texto
    r = c.post(f"/api/plan/{pid}/piezas/{wa['id']}/regenerar", json={}, headers=H)
    assert r.status_code == 200 and r.json()["copy"]["titular"].startswith("Arte ")
    assert c.post(f"/api/plan/{pid}/aprobar", headers=H).status_code == 200
    admin.put("/api/ia", json={"clave": ""}, headers=H)


# ---------------------------------------------------------------------------- Metro: Word de la plantilla, redes sociales y PPT de «Dinámicas»
def test_ayudas_del_word_de_metro():
    from datetime import date
    from backend.core import plan_word as WD
    assert WD.fechas_de("16 AL 18 OCTUBRE", 2026) == (date(2026, 10, 16), date(2026, 10, 18))
    assert WD.fechas_de("30 OCT AL 02 NOV", 2026) == (date(2026, 10, 30), date(2026, 11, 2))
    assert WD.fechas_de("sin fecha", 2026) == (None, None)
    assert WD.vigencia_larga(date(2026, 10, 16), date(2026, 10, 18)) == "16 AL 18 DE OCTUBRE DE 2026"
    assert WD.titular_frame("Hasta 25% de descuento con TMC y 15% con OMP en neveras") == "Hasta 25% TMC 15% OMP"
    assert WD.referencia_corta("25% TMC EN ASEO HOGAR DE LAS MARCAS SELECCIONADAS Y MUCHO MÁS", 24) == "ASEO HOGAR DE LAS MARCAS"
    assert WD.referencia_corta("25% TMC EN ASEO HOGAR DE LAS MARCAS SELECCIONADAS Y MUCHO MÁS", 20) == "ASEO HOGAR"      # un corte no puede terminar en «DE LAS»
    assert WD.salida_al_aire("CUÑA DIGITAL", date(2026, 10, 16), date(2026, 10, 18)).endswith("A PARTIR DEL VIERNES HASTA EL DOMINGO")


def test_el_word_de_metro_sigue_su_plantilla(admin):
    import re
    import zipfile
    import xml.etree.ElementTree as ET
    c = _usuario(admin, "plan31", {"metro": ["plan_medios"]})
    r = c.post("/api/plan?cliente=metro", files={"archivo": ("p.xlsx", _libro(), "application/octet-stream")}, data={"biblia": "electro"}, headers=H)
    assert r.status_code == 200, r.text
    pid = r.json()["id"]
    c.post(f"/api/plan/{pid}/generar", json={}, headers=H)
    assert _esperar(c, pid)["estado"] == "listo"
    d = c.get(f"/api/plan/{pid}").json()
    spot = next(p for p in d["piezas"] if p["tipo"] == "spot")
    cuna = next(p for p in d["piezas"] if p["tipo"] == "cuna")
    for pieza, medio in ((spot, "SPOT"), (cuna, "CUÑA")):
        rw = c.get(f"/api/plan/{pid}/piezas/{pieza['id']}/word")
        assert rw.status_code == 200 and f"METRO_{medio}".replace("Ñ", "%C3%91") in rw.headers["content-disposition"], rw.headers["content-disposition"]
        z = zipfile.ZipFile(io.BytesIO(rw.content))
        for n in z.namelist():
            ET.fromstring(z.read(n))
        texto = re.sub(r"<[^>]+>", "|", z.read("word/document.xml").decode())
        for esperado in ("CLIENTE", "REFERENCIA", "LAYOUT", "LOCUCIÓN", "METRO"):
            assert esperado in texto, (medio, esperado)
        assert "JUMBO" not in texto.upper()                                                      # la marca del Word es Metro, no la de Jumbo
    assert c.get(f"/api/plan/{pid}/piezas/{spot['id']}/word").content != c.get(f"/api/plan/{pid}/piezas/{cuna['id']}/word").content


def test_lo_digital_de_metro_son_redes_sociales(tmp_path):
    ruta = tmp_path / "f.xlsx"
    ruta.write_bytes(_libro_food())
    r = X.limpiar_biblia(ruta, "food", "metro")
    assert [(h["tipo"], h["tipo_detectado"]) for h in r["hojas"]] == [("social", "social")]
    assert [p["tipo"] for p in X.armar_piezas(r["hojas"])] == ["social"] and "social" in X.CON_COPY and X.TIPOS["social"] == "Redes sociales"
    rj = X.limpiar_biblia(ruta, "food", "jumbo")                      # en Jumbo lo digital sigue siendo lo digital de siempre
    assert {h["tipo"] for h in rj["hojas"]} == {h["tipo"] for h in rj["hojas"]} - {"social"}


def test_los_textos_de_redes_sociales(tmp_path):
    ruta = tmp_path / "f.xlsx"
    ruta.write_bytes(_libro_food())
    pz = X.armar_piezas(X.limpiar_biblia(ruta, "food", "metro")["hojas"])[0]
    campos = IA.campos_de("social")
    assert len(campos) == 22 and {c["grupo"] for c in campos} == {"Video post", "Story / Reel", "In feed"} and len({c["clave"] for c in campos}) == 22
    m = IA.muestra("social", pz["dinamicas"], {"marca": "metro"})
    assert set(m) == {c["clave"] for c in campos} and all(m[k] for k in m if k != "if_3_pantalla")
    assert IA.validar("social", m, pz["dinamicas"], {"marca": "metro"}) == []
    assert "Metro" in m["vp_titulo"] and "Jumbo" not in " ".join(m.values())
    # sin locución, sin título y con una cifra que no está en el Excel: avisa
    m2 = {**m, "vp_locucion": "", "vp_titulo": "", "sr_1_pantalla": "Ahorra 77% hoy"}
    av = " ".join(IA.validar("social", m2, pz["dinamicas"], {"marca": "metro"}))
    assert "Video post · Locución" in av and "Video post · Título" in av and "77" in av
    assert IA.validar("social", {**m, "sr_locucion": "palabra " * 90}, pz["dinamicas"], {"marca": "metro"})[0].startswith("La locución de «Story / Reel»")
    texto = IA.resumen_texto("social", m)
    assert texto.index("VIDEO POST") < texto.index("STORY / REEL") < texto.index("IN FEED")
    p, claves = IA._prompt("social", pz["dinamicas"], {"marca": "metro"}, "")
    assert claves == [c["clave"] for c in campos] and "Metrito" in p and "Navidad" in p


def test_el_boceto_de_redes_sociales(tmp_path):
    from PIL import Image
    from backend.core import plan_wire as W
    ruta = tmp_path / "f.xlsx"
    ruta.write_bytes(_libro_food())
    pz = X.armar_piezas(X.limpiar_biblia(ruta, "food", "metro")["hojas"])[0]
    m = IA.muestra("social", pz["dinamicas"], {"marca": "metro"})
    tamanos = {}
    for f in ("todo", "video", "story", "feed"):
        png = W.social_png(m, pz["dinamicas"][0], "Navidad", f)
        assert png[:8] == b"\x89PNG\r\n\x1a\n"
        tamanos[f] = Image.open(io.BytesIO(png)).size
    assert tamanos["todo"][1] > max(tamanos["video"][1], tamanos["story"][1], tamanos["feed"][1])      # «todo» apila los tres formatos
    assert len({t[0] for t in tamanos.values()}) == 1                                                  # y los tres comparten ancho
    assert W.social_png({}, pz["dinamicas"][0], "", "video")[:4] == b"\x89PNG"                       # sin textos tampoco falla
    assert W.social_png(m, pz["dinamicas"][0], "", "otro")[:4] == b"\x89PNG"                          # formato desconocido: el primero


def test_la_ppt_de_metro_sigue_la_estructura_de_dinamicas(admin):
    c = _usuario(admin, "plan32", {"metro": ["plan_medios"]})
    r = c.post("/api/plan?cliente=metro", files={"archivo": ("Biblia Food.xlsx", _libro_food(), "application/octet-stream")}, data={"biblia": "food"}, headers=H)
    assert r.status_code == 200, r.text
    pid = r.json()["id"]
    assert [p["tipo"] for p in r.json()["piezas"]] == ["social"]
    c.post(f"/api/plan/{pid}/generar", json={}, headers=H)
    assert _esperar(c, pid)["estado"] == "listo"
    d = c.get(f"/api/plan/{pid}").json()
    soc = d["piezas"][0]
    assert soc["wireframe"] and soc["tipo_nombre"] == "Redes sociales" and len(soc["campos"]) == 22 and "diag" not in soc
    assert c.get(f"/api/plan/{pid}/piezas/{soc['id']}/wireframe.png").content[:4] == b"\x89PNG"
    assert c.get(f"/api/plan/{pid}/piezas/{soc['id']}/wireframe.png?formato=story").content[:4] == b"\x89PNG"
    assert c.get(f"/api/plan/{pid}/ppt").status_code == 409                                      # antes del check no hay PPT
    c.put(f"/api/plan/{pid}/piezas/{soc['id']}", json={"campos": {"vp_titulo": "¡Vive una Navidad Bien Pensada en Metro!", "sr_4_visual": ""}}, headers=H)
    assert c.post(f"/api/plan/{pid}/aprobar", headers=H).status_code == 200
    rp = c.get(f"/api/plan/{pid}/ppt")
    assert rp.status_code == 200 and "Metro" in rp.headers["content-disposition"]
    from pptx import Presentation
    prs = Presentation(io.BytesIO(rp.content))
    textos = [" ".join(sh.text_frame.text for sh in sl.shapes if sh.has_text_frame) for sl in prs.slides]
    tablas = [[[cel.text for cel in fila.cells] for fila in sh.table.rows] for sl in prs.slides for sh in sl.shapes if sh.has_table]
    assert len(prs.slides) == 1 + 6 + 1                                                           # portada + 6 láminas por dinámica + gracias
    assert "META" in textos[2] and "VIDEO POST" in textos[3] and "STORY/REEL" in textos[4] and "TIK TOK" in textos[5] and "IN FEED" in textos[6]
    assert "Gracias" in textos[-1] and "Dinámicas" in textos[0]
    assert ["Título", "¡Vive una Navidad Bien Pensada en Metro!"] in tablas[0]                         # el texto editado llega a la tabla
    assert [len(t) for t in tablas[:3]] == [4, 1, 1] and tablas[1][0][0] == "Locución"             # video: 4 filas; story e in feed: solo la locución
    # lo que no tiene dato no se pone: sin descripción, esa fila no existe
    c.put(f"/api/plan/{pid}/piezas/{soc['id']}", json={"campos": {"vp_descripcion": ""}}, headers=H)
    assert c.post(f"/api/plan/{pid}/aprobar", headers=H).status_code == 200
    prs2 = Presentation(io.BytesIO(c.get(f"/api/plan/{pid}/ppt").content))
    video = next(sh.table for sh in prs2.slides[3].shapes if sh.has_table)
    assert [f.cells[0].text for f in video.rows] == ["Título", "Texto principal", "Locución"]
    # el Excel de apoyo también entiende las redes
    assert c.post(f"/api/plan/{pid}/exportar", headers=H).status_code == 200
    assert c.get(f"/api/plan/{pid}/excel").status_code == 200


# ---------------------------------------------------------------------------- calendario del mes de Metro
def _calendario(extra_hoja: bool = True) -> bytes:
    """El calendario que manda Metro: una hoja por mes, una fila por pieza y la columna MEDIO que dice qué es y de qué marca (armado aquí, sin datos reales)."""
    wb = openpyxl.Workbook()
    enc = ["DIA", "FECHA", "MEDIO", "Descripción", "DURACIÓN", "Fecha vigencia", "Precio Regular", "Directo", "TMC", "PRECIO PUNTOS",
           "Unidades disponibles / Kgs", "Legales", "Ubicación de foto", "REFERENCIA COMERCIAL"]
    sale = " SALE A PARTIR DEL JUEVES EN LA NOCHE (HASTA EL PROXIMO MIERCOLES EN METRO) PAGA POR METRO"

    def hoja(titulo, filas):
        ws = wb.create_sheet(titulo)
        for j, t in enumerate(enc, 1):
            ws.cell(row=1, column=j, value=t)
        for i, f in enumerate(filas, 3):
            for j, v in enumerate(f, 1):
                ws.cell(row=i, column=j, value=v)
    wb.remove(wb.active)
    hoja("AGOSTO 2026", [["JUEVES", "6", "TV NACIONAL METRO" + sale, "25% TMC O 20% OMP EN CERDO", "10 segundos", "6 al 12 de agosto de 2026", None, None, None, None, 2000, "L", "x", "LOOK GENERICO"]])
    hoja("OCTUBRE 2026", [
        ["JUEVES", "8", "TV NACIONAL METRO" + sale, "25% TMC O 20% OMP EN POLLO", "10 segundos", "08 al 14 de octubre de 2026", None, None, None, None, 2000, "L1", "x", "LOOK GENERICO"],
        ["JUEVES", "15", "TV NACIONALMETRO" + sale, "40% TMC O 30% OMP EN ACEITES", "10 segundos", "15 al 21 de octubre de 2026", None, None, None, None, 2000, "L2", "x", "LOOK TODO A"],
        ["VIERNES", 16, "TV DIGITAL METRO SALE A PARTIR DEL VIERNES DURANTE EL DIA PAGA POR METRO", "Smart Tv Led FHD 43 CHALLENGER", "10 segundos", "16 al 22 de octubre de 2026", "$ 2.099.900", "N/A", 799.9, None, 300, "L3", "x", "LOOK GENERICO"],
        ["JUEVES", "22", "CUÑA DIGITAL METRO" + sale, "Freidora de aire 4.2 lt", "10 segundos", "22 al 28 de octubre de 2026", 309900, 199900, 179900, None, 250, "L4", "x", "LOOK GENERICO"],
        ["JUEVES", "22", "TV NACIONAL JUMBO" + sale.replace("METRO", "JUMBO"), "30% TMC EN ASEO", "10 segundos", "22 al 28 de octubre de 2026", None, None, None, None, 2000, "L5", "x", "LOOK GENERICO"],
    ])
    hoja("NOVIEMBRE 2026", [["JUEVES", "5", "TV DIGITAL METRO SALE A PARTIR DEL JUEVES EN LA MAÑANA PAGA POR METRO", "50% DTO EN JUGUETES", "10 segundos", "5 al 8 de noviembre de 2026", None, None, None, None, 2000, "L6", "x", "LOOK GENERICO"]])
    if extra_hoja:
        ws = wb.create_sheet("Control dinamicas")
        ws["B2"], ws["C2"], ws["D2"] = "DIA", "FECHA", "DESCRIPCION"
    b = io.BytesIO()
    wb.save(b)
    return b.getvalue()


def test_el_calendario_del_mes_toma_desde_el_dia(tmp_path):
    from datetime import date
    ruta = tmp_path / "c.xlsx"
    ruta.write_bytes(_calendario())
    r = X.limpiar_biblia(ruta, "mes", "metro", date(2026, 10, 15))
    assert r["biblia"] == "mes" and r["desde"] == "2026-10-15" and r["ignoradas"] == ["Control dinamicas"]
    # solo lo del 15 en adelante: agosto ya pasó, el 8 de octubre es anterior y la fila de Jumbo no es de Metro
    assert [(h["nombre"], h["tipo"], h["jumbo"]) for h in r["hojas"]] == [
        ("Octubre 2026 · TV nacional", "spot", 1), ("Octubre 2026 · TV digital", "social", 1), ("Octubre 2026 · Cuña digital", "cuna", 1),
        ("Noviembre 2026 · TV digital", "social", 1)]
    assert r["duraciones"] == {"spot": 10, "cuna": 10}
    av = " ".join(r["avisos"])
    assert "AGOSTO 2026" in av and "antes del 15 de octubre" in av and "879" not in av
    assert {d["agrupado"] for d in r["descartadas"]} == {"Antes del 15 de octubre", "Medios de Jumbo"}
    spot = r["hojas"][0]["dinamicas"][0][0]                      # «TV NACIONALMETRO» sin espacio también es de Metro
    assert spot["llamado"] and spot["texto_llamado"].startswith("40% TMC") and spot["extras"]["Franja"] == "NOCHE" and spot["extras"]["Paga por"] == "Metro"
    assert spot["extras"]["Referencia comercial"] == "LOOK TODO A" and spot["biblia"] == "mes" and spot["unidades"] == 2000
    tv = r["hojas"][1]["dinamicas"][0][0]                        # con precios es un producto; «N/A» no es un precio y 799.9 viene en miles
    assert not tv["llamado"] and (tv["pvp_regular"], tv["pvp_oferta"], tv["pvp_tmc"]) == (2099900, None, 799900) and tv["extras"]["Franja"] == "DÍA"
    assert r["hojas"][3]["dinamicas"][0][0]["extras"]["Franja"] == "MAÑANA"
    # en Jumbo lo digital sigue siendo lo digital y solo entra lo de Jumbo
    rj = X.limpiar_biblia(ruta, "mes", "jumbo", date(2026, 10, 15))
    assert [(h["nombre"], h["tipo"]) for h in rj["hojas"]] == [("Octubre 2026 · TV nacional", "spot")]
    # un día más adelante deja fuera el 15 y el 16
    r2 = X.limpiar_biblia(ruta, "mes", "metro", date(2026, 10, 17))
    assert [(h["tipo"], h["jumbo"]) for h in r2["hojas"]] == [("cuna", 1), ("social", 1)]
    # y si ya no queda nada, lo dice con las palabras de quien lo sube
    with pytest.raises(ValueError, match="no hay nada de Metro desde el 20 de noviembre"):
        X.limpiar_biblia(ruta, "mes", "metro", date(2026, 11, 20))


def test_el_calendario_se_toma_entre_dos_fechas_tambien_de_un_mes_pasado(tmp_path):
    from datetime import date
    ruta = tmp_path / "c.xlsx"
    ruta.write_bytes(_calendario())
    # del 1 al 15 de octubre: el 8 y el 15 de TV nacional; el 16 (digital) y el 22 (cuña) ya quedan después
    r = X.limpiar_biblia(ruta, "mes", "metro", date(2026, 10, 1), date(2026, 10, 15))
    assert r["desde"] == "2026-10-01" and r["hasta"] == "2026-10-15"
    assert [(h["nombre"], h["tipo"], len(h["dinamicas"])) for h in r["hojas"]] == [("Octubre 2026 · TV nacional", "spot", 2)]
    av = " ".join(r["avisos"])
    assert "AGOSTO 2026" in av and "anterior al 1 de octubre" in av and "NOVIEMBRE 2026" in av and "posterior al 15 de octubre" in av
    assert "después del 15 de octubre" in av
    assert {d["agrupado"] for d in r["descartadas"]} == {"Después del 15 de octubre", "Medios de Jumbo"}
    # un mes pasado completo (agosto), sin importar el día de hoy
    ra = X.limpiar_biblia(ruta, "mes", "metro", date(2026, 8, 1), date(2026, 8, 31))
    assert [(h["nombre"], h["tipo"]) for h in ra["hojas"]] == [("Agosto 2026 · TV nacional", "spot")]
    # sin «hasta» sigue tomando hasta el final, como antes
    assert X.limpiar_biblia(ruta, "mes", "metro", date(2026, 10, 15))["hasta"] is None
    # el rango se cuenta de punta a punta: el último día entra
    assert len(X.limpiar_biblia(ruta, "mes", "metro", date(2026, 10, 8), date(2026, 10, 8))["hojas"][0]["dinamicas"]) == 1
    with pytest.raises(ValueError, match="entre el 1 de diciembre y el 31 de diciembre"):
        X.limpiar_biblia(ruta, "mes", "metro", date(2026, 12, 1), date(2026, 12, 31))
    with pytest.raises(ValueError, match="no puede ser antes"):
        X.limpiar_biblia(ruta, "mes", "metro", date(2026, 10, 15), date(2026, 10, 1))


def test_cambiar_las_fechas_de_un_plan_ya_creado_solo_antes_de_generar(admin):
    c = _usuario(admin, "plan43", {"metro": ["plan_medios"]})
    sub = lambda **d: c.post("/api/plan?cliente=metro", files={"archivo": ("c.xlsx", _calendario(), "application/octet-stream")}, data={"biblia": "mes", **d}, headers=H)  # noqa: E731
    d = sub(desde="2026-10-15").json()
    pid = d["id"]
    assert [p["hoja"] for p in d["piezas"]] == ["Octubre 2026 · TV nacional", "Octubre 2026 · TV digital", "Octubre 2026 · Cuña digital", "Noviembre 2026 · TV digital"]
    # lo que la persona ya había ajustado del plan (duración del spot) y el tipo de una hoja se conservan
    assert c.put(f"/api/plan/{pid}/opciones", json={"duracion_spot": 20, "duracion_cuna": 10}, headers=H).status_code == 200
    assert c.put(f"/api/plan/{pid}/hojas", json={"hoja": "Octubre 2026 · TV digital", "tipo": "cuna"}, headers=H).status_code == 200
    cambio = lambda **b: c.put(f"/api/plan/{pid}/fechas", json=b, headers=H)  # noqa: E731
    r = cambio(desde="2026-10-01", hasta="2026-10-15")
    assert r.status_code == 200, r.text
    n = r.json()
    assert n["desde"] == "2026-10-01" and n["hasta"] == "2026-10-15" and n["estado"] == "limpio"
    assert {(p["tipo"], p["hoja"]) for p in n["piezas"]} == {("spot", "Octubre 2026 · TV nacional")} and len(n["piezas"]) == 2
    assert n["opciones"]["duracion_spot"] == 20 and n["descartadas_despues"] == 2
    # el rango también se puede abrir hacia otro mes pasado y volver a «desde hoy sin tope»
    assert {p["hoja"] for p in cambio(desde="2026-08-01", hasta="2026-08-31").json()["piezas"]} == {"Agosto 2026 · TV nacional"}
    assert cambio(desde="2026-10-15").json()["hasta"] is None
    # los errores dejan el plan como estaba
    assert "no puede ser antes" in cambio(desde="2026-10-15", hasta="2026-10-01").json()["detail"]
    assert "hasta el que se toma" in cambio(desde="2026-10-01", hasta="pronto").json()["detail"]
    vacio = cambio(desde="2026-12-01", hasta="2026-12-31")
    assert vacio.status_code == 422 and "no hay nada de Metro entre el 1 de diciembre y el 31 de diciembre" in vacio.json()["detail"]
    assert c.get(f"/api/plan/{pid}").json()["desde"] == "2026-10-15"
    # una vez generado ya no: se perderían los textos
    assert c.post(f"/api/plan/{pid}/generar", json={}, headers=H).status_code == 200
    _esperar(c, pid)
    tarde = cambio(desde="2026-10-01", hasta="2026-10-15")
    assert tarde.status_code == 409 and "antes de generar" in tarde.json()["detail"]
    # otro plan del mismo cliente se cambia por separado
    otro = c.post("/api/plan?cliente=metro", files={"archivo": ("c.xlsx", _calendario(), "application/octet-stream")}, data={"biblia": "mes", "desde": "2026-10-15"}, headers=H).json()["id"]
    assert c.put(f"/api/plan/{otro}/fechas", json={"desde": "2026-10-01"}, headers=H).status_code == 200
    # solo quien tiene el módulo del cliente entra
    ajeno = _usuario(admin, "plan44", {"jumbo": ["plan_medios"]})
    assert ajeno.put(f"/api/plan/{otro}/fechas", json={"desde": "2026-10-01"}, headers=H).status_code in (403, 404)


def _inflar_estilos(contenido: bytes, n: int = 30000) -> bytes:
    """Un .xlsx como el que manda Metro: los «estilos con nombre» de styles.xml multiplicados (decenas de MB), con las mismas celdas."""
    import re
    import zipfile
    src = zipfile.ZipFile(io.BytesIO(contenido))
    out = io.BytesIO()
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as z:
        for i in src.infolist():
            datos = src.read(i.filename)
            if i.filename == "xl/styles.xml":
                t = datos.decode("utf-8")
                xfs = "".join(f'<xf numFmtId="0" fontId="0" fillId="0" borderId="0" applyFont="1" applyFill="1" applyBorder="1" xfId="{k}"/>' for k in range(n))
                nombres = "".join(f'<cellStyle name="Estilo {k}" xfId="{k}" builtinId="{k}"/>' for k in range(n))
                t = re.sub(r"<cellStyleXfs\b.*?</cellStyleXfs>", f'<cellStyleXfs count="{n}">{xfs}</cellStyleXfs>', t, flags=re.S)
                t = re.sub(r"<cellStyles\b.*?</cellStyles>", f'<cellStyles count="{n}">{nombres}</cellStyles>', t, flags=re.S)
                t = re.sub(r"(<cellXfs\b.*?</cellXfs>)", lambda m: re.sub(r'xfId="\d+"', f'xfId="{n - 1}"', m.group(1)), t, flags=re.S)
                datos = t.encode("utf-8")
            z.writestr(i, datos)
    return out.getvalue()


def test_un_excel_con_estilos_inflados_se_lee_igual_y_sin_cargar_los_estilos(tmp_path):
    import zipfile
    from backend.core import excel_ligero as L
    normal = _calendario()
    pesado = _inflar_estilos(normal)
    assert zipfile.ZipFile(io.BytesIO(pesado)).getinfo("xl/styles.xml").file_size > L.LIMITE_ESTILOS > zipfile.ZipFile(io.BytesIO(normal)).getinfo("xl/styles.xml").file_size
    valores = lambda wb: {ws.title: [[(type(c).__name__, c) for c in fila] for fila in ws.iter_rows(values_only=True)] for ws in wb.worksheets}  # noqa: E731
    base = valores(openpyxl.load_workbook(io.BytesIO(normal), data_only=True))
    assert valores(L.abrir(pesado)) == base                                 # por bytes
    ruta = tmp_path / "pesado.xlsx"
    ruta.write_bytes(pesado)
    ligero = L.abrir(ruta)                                                  # por ruta
    assert valores(ligero) == base
    assert len(ligero._named_styles) <= 2                                   # los 30.000 estilos con nombre no se cargaron
    # uno normal no se toca y uno que no es un .xlsx falla como siempre
    assert valores(L.abrir(normal)) == base
    with pytest.raises(Exception, match="zip|File is not"):
        L.abrir(b"esto no es un excel")


def test_las_lecturas_de_excel_se_hacen_de_a_una(monkeypatch):
    import threading
    from backend.core import excel_ligero as L
    adentro, maximo, lock = [0], [0], threading.Lock()

    def lenta(*a, **k):
        with lock:
            adentro[0] += 1
            maximo[0] = max(maximo[0], adentro[0])
        time.sleep(0.05)
        with lock:
            adentro[0] -= 1
        return openpyxl.Workbook()
    monkeypatch.setattr(L.openpyxl, "load_workbook", lenta)
    hilos = [threading.Thread(target=L.abrir, args=(_calendario(),)) for _ in range(5)]
    [h.start() for h in hilos]
    [h.join() for h in hilos]
    assert maximo[0] == 1                                                   # dos personas subiendo a la vez no suman sus picos de memoria


def test_subir_un_calendario_con_estilos_inflados_da_el_mismo_plan(admin):
    c = _usuario(admin, "plan45", {"metro": ["plan_medios"]})
    sub = lambda datos: c.post("/api/plan?cliente=metro", files={"archivo": ("c.xlsx", datos, "application/octet-stream")}, data={"biblia": "mes", "desde": "2026-10-15"}, headers=H)  # noqa: E731
    normal, pesado = sub(_calendario()), sub(_inflar_estilos(_calendario()))
    assert normal.status_code == 200 and pesado.status_code == 200, pesado.text
    forma = lambda r: [(p["tipo"], p["hoja"]) for p in r.json()["piezas"]]  # noqa: E731
    assert forma(pesado) == forma(normal) and len(forma(pesado)) == 4


def _ocultar(contenido: bytes, hoja: str, filas: list[int]) -> bytes:
    """El mismo libro con filas ocultas en el Excel (a mano o por un filtro: es lo que hace el cliente con lo que no debe tomarse)."""
    wb = openpyxl.load_workbook(io.BytesIO(contenido))
    for f in filas:
        wb[hoja].row_dimensions[f].hidden = True
    b = io.BytesIO()
    wb.save(b)
    return b.getvalue()


def _origenes(r, hoja: str) -> set:
    """Las filas del Excel que entraron de una hoja (los números de fila se repiten entre hojas)."""
    return {d["fila_origen"] for h in r["hojas"] if h["nombre"].lower().startswith(hoja.lower()) for g in h["dinamicas"] for d in g}


def test_las_filas_ocultas_del_excel_no_se_toman_en_electro(tmp_path):
    ruta, oculto = tmp_path / "a.xlsx", tmp_path / "b.xlsx"
    ruta.write_bytes(_libro())
    oculto.write_bytes(_ocultar(_libro(), "Comercial", [9, 10]))           # el televisor y la barra de sonido de Jumbo
    todas, visibles = X.limpiar(ruta, "jumbo"), X.limpiar(oculto, "jumbo")
    assert {9, 10} <= _origenes(todas, "Comercial")                          # antes de ocultarlas sí entraban
    assert not ({9, 10} & _origenes(visibles, "Comercial")) and _origenes(visibles, "Comercial") == _origenes(todas, "Comercial") - {9, 10}
    assert "«Comercial»: no tomé 2 filas porque están ocultas en el Excel del cliente." in visibles["avisos"]
    assert not any("ocultas en el Excel" in a for a in todas["avisos"])
    # una sola fila oculta se dice en singular
    una = tmp_path / "c.xlsx"
    una.write_bytes(_ocultar(_libro(), "Comercial", [10]))
    assert "«Comercial»: no tomé 1 fila porque está oculta en el Excel del cliente." in X.limpiar(una, "jumbo")["avisos"]


def test_las_filas_ocultas_del_excel_no_se_toman_en_food(tmp_path):
    ruta, oculto = tmp_path / "a.xlsx", tmp_path / "b.xlsx"
    ruta.write_bytes(_libro_food())
    oculto.write_bytes(_ocultar(_libro_food(), "Propuesta Dinamica FDS  ", [5]))   # «40% DTO TMC O GRUPO AVAL… LACTEOS»
    todas, visibles = X.limpiar_food(ruta, "jumbo"), X.limpiar_food(oculto, "jumbo")
    textos = lambda r: {d["desc_sistema"] for h in r["hojas"] for g in h["dinamicas"] for d in g}  # noqa: E731
    assert any("LACTEOS" in t for t in textos(todas)) and not any("LACTEOS" in t for t in textos(visibles))
    assert textos(visibles) == {t for t in textos(todas) if "LACTEOS" not in t}
    assert "«Propuesta Dinamica FDS  »: no tomé 1 fila porque está oculta en el Excel del cliente." in visibles["avisos"]
    # lo oculto tampoco cuenta en los totales de cada medio
    assert sum(h["total"] for h in visibles["hojas"]) < sum(h["total"] for h in todas["hojas"])


def test_las_filas_ocultas_del_calendario_no_se_toman(tmp_path):
    from datetime import date
    ruta, oculto = tmp_path / "a.xlsx", tmp_path / "b.xlsx"
    ruta.write_bytes(_calendario())
    oculto.write_bytes(_ocultar(_calendario(), "OCTUBRE 2026", [4]))               # la del 15 de octubre (TV nacional)
    todas, visibles = X.limpiar_mes(ruta, "metro", date(2026, 10, 1)), X.limpiar_mes(oculto, "metro", date(2026, 10, 1))
    assert _origenes(todas, "Octubre") - _origenes(visibles, "Octubre") == {4}
    assert "«OCTUBRE 2026»: no tomé 1 fila porque está oculta en el Excel del cliente." in visibles["avisos"]
    # si la oculta es la única de un medio, ese medio ni aparece
    solo = _ocultar(_calendario(), "OCTUBRE 2026", [5])                          # la única TV digital de octubre
    p2 = tmp_path / "c.xlsx"
    p2.write_bytes(solo)
    assert ("Octubre 2026 · TV digital" in [h["nombre"] for h in X.limpiar_mes(ruta, "metro", date(2026, 10, 1))["hojas"]]
            and "Octubre 2026 · TV digital" not in [h["nombre"] for h in X.limpiar_mes(p2, "metro", date(2026, 10, 1))["hojas"]])


def test_subir_un_excel_con_filas_ocultas_solo_arma_las_visibles(admin):
    c = _usuario(admin, "plan46", {"jumbo": ["plan_medios"]})
    sub = lambda datos: c.post("/api/plan", files={"archivo": ("b.xlsx", datos, "application/octet-stream")}, data={"biblia": "food"}, headers=H)  # noqa: E731
    todas, visibles = sub(_libro_food()).json(), sub(_ocultar(_libro_food(), "Propuesta Dinamica FDS  ", [4, 5])).json()
    assert len(visibles["piezas"]) < len(todas["piezas"])
    assert not any("LACTEOS" in str(p["filas"]) for p in visibles.get("piezas", []) if "filas" in p)
    assert any("ocultas en el Excel" in a for a in visibles["avisos"])


def test_el_calendario_se_lee_aunque_elijan_otra_biblia(tmp_path):
    from datetime import date
    ruta = tmp_path / "c.xlsx"
    ruta.write_bytes(_calendario())
    for elegida in ("electro", "food"):
        r = X.limpiar_biblia(ruta, elegida, "metro", date(2026, 10, 15))
        assert r["biblia"] == "mes" and "es el calendario del mes" in r["avisos"][0]
    # al revés, un Excel de Food no se lee como calendario
    f = tmp_path / "f.xlsx"
    f.write_bytes(_libro_food())
    with pytest.raises(ValueError, match="parece la biblia de Food, y elegiste Calendario del mes"):
        X.limpiar_biblia(f, "mes", "jumbo")
    assert X.limpiar_biblia(f, "food", "jumbo")["biblia"] == "food"


def test_subir_el_calendario_con_desde_y_hasta_los_guarda_y_los_conserva(admin):
    c = _usuario(admin, "plan42", {"metro": ["plan_medios"]})
    sub = lambda **d: c.post("/api/plan?cliente=metro", files={"archivo": ("c.xlsx", _calendario(), "application/octet-stream")}, data={"biblia": "mes", **d}, headers=H)  # noqa: E731
    assert sub(desde="2026-10-01", hasta="pronto").status_code == 422
    assert "hasta el que se toma" in sub(desde="2026-10-01", hasta="pronto").json()["detail"]
    assert "no puede ser antes" in sub(desde="2026-10-15", hasta="2026-10-01").json()["detail"]
    r = sub(desde="2026-10-01", hasta="2026-10-15")
    assert r.status_code == 200, r.text
    d = r.json()
    assert d["desde"] == "2026-10-01" and d["hasta"] == "2026-10-15" and d["descartadas_despues"] == 2 and d["descartadas_antes"] == 0
    assert {(p["tipo"], p["hoja"]) for p in d["piezas"]} == {("spot", "Octubre 2026 · TV nacional")} and len(d["piezas"]) == 2   # el 8 y el 15
    # al releer (cambiar el tipo de una hoja) el rango no se pierde
    d2 = c.put(f"/api/plan/{d['id']}/hojas", json={"hoja": "Octubre 2026 · TV nacional", "tipo": "cuna"}, headers=H)
    assert d2.status_code == 200, d2.text
    assert d2.json()["desde"] == "2026-10-01" and d2.json()["hasta"] == "2026-10-15"
    # sin «hasta» el plan queda abierto por el final, como antes
    assert sub(desde="2026-10-15").json()["hasta"] is None


def test_subir_el_calendario_guarda_el_dia_y_las_duraciones(admin):
    c = _usuario(admin, "plan41", {"metro": ["plan_medios"]})
    mal = c.post("/api/plan?cliente=metro", files={"archivo": ("c.xlsx", _calendario(), "application/octet-stream")}, data={"biblia": "mes", "desde": "mañana"}, headers=H)
    assert mal.status_code == 422 and "no es una fecha válida" in mal.json()["detail"]
    vacio = c.post("/api/plan?cliente=metro", files={"archivo": ("c.xlsx", _calendario(), "application/octet-stream")}, data={"biblia": "mes", "desde": "2026-12-01"}, headers=H)
    assert vacio.status_code == 422 and "no hay nada de Metro desde el 1 de diciembre" in vacio.json()["detail"]
    r = c.post("/api/plan?cliente=metro", files={"archivo": ("c.xlsx", _calendario(), "application/octet-stream")}, data={"biblia": "electro", "desde": "2026-10-15"}, headers=H)
    assert r.status_code == 200, r.text
    d = r.json()
    assert d["biblia"] == "mes" and d["desde"] == "2026-10-15" and d["opciones"]["duracion_spot"] == 10 and d["opciones"]["duracion_cuna"] == 10
    assert [(p["tipo"], p["hoja"]) for p in d["piezas"]] == [("spot", "Octubre 2026 · TV nacional"), ("social", "Octubre 2026 · TV digital"),
                                                            ("cuna", "Octubre 2026 · Cuña digital"), ("social", "Noviembre 2026 · TV digital")]
    # corregir el tipo de una hoja vuelve a leer el archivo con el mismo día, no con el de hoy
    assert c.put(f"/api/plan/{d['id']}/hojas", json={"hoja": "Octubre 2026 · TV nacional", "tipo": "cuna"}, headers=H).status_code == 200
    assert c.put(f"/api/plan/{d['id']}/hojas", json={"hoja": "Octubre 2026 · TV nacional", "tipo": "spot"}, headers=H).status_code == 200
    d2 = c.get(f"/api/plan/{d['id']}").json()
    assert d2["desde"] == "2026-10-15" and len(d2["piezas"]) == 4
    # se redacta y el Word de la TV nacional lleva la salida al aire del calendario y su layout
    assert c.post(f"/api/plan/{d['id']}/generar", json={}, headers=H).status_code == 200
    assert _esperar(c, d["id"])["estado"] == "listo"
    import re
    import zipfile
    spot = next(p for p in c.get(f"/api/plan/{d['id']}").json()["piezas"] if p["tipo"] == "spot")
    rw = c.get(f"/api/plan/{d['id']}/piezas/{spot['id']}/word")
    assert rw.status_code == 200
    texto = re.sub(r"\|+", "|", re.sub(r"<[^>]+>", "|", zipfile.ZipFile(io.BytesIO(rw.content)).read("word/document.xml").decode()))
    assert "EN LA NOCHE" in texto and "TODO A" in texto and "10 SEGUNDOS" in texto
    # la salida al aire es la que dice el calendario (sin «PAGA POR…»), no una calculada; y el día es el de la columna FECHA
    assert "TV NACIONAL METRO SALE A PARTIR DEL JUEVES EN LA NOCHE (HASTA EL PRÓXIMO MIÉRCOLES)" in texto and "PAGA POR" not in texto
    assert "FECHA: |15 DE OCTUBRE" in texto


def test_la_salida_al_aire_dice_si_es_durante_el_dia():
    from datetime import date
    from backend.core import plan_word as WD
    assert "DURANTE EL DÍA" in WD.salida_al_aire("TV DIGITAL", date(2026, 10, 30), date(2026, 11, 2), "DÍA")
    assert "EN LA NOCHE" in WD.salida_al_aire("TV NACIONAL", date(2026, 10, 29), date(2026, 11, 2), "NOCHE")


def test_directos_es_la_columna_de_medios_dirigidos(tmp_path):
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = "Propuesta"
    for j, t in enumerate(["SECTOR", "SECCION", "BANDERA", "TIPO", "Descripción", "Fecha vigencia", "MASIVOS", "DIGITAL", "DIRECTOS", "Propuesta Planificación"], 1):
        ws.cell(row=3, column=j, value=t)
    ws.append(["PGC", "RANCHO", "METRO", "CUARTILLA", "30% TMC en aceites", "30 DE OCT AL 02 DE NOV", None, None, "WHATSAPP METRO", "WHATSAPP"])
    ruta = tmp_path / "d.xlsx"
    b = io.BytesIO()
    wb.save(b)
    ruta.write_bytes(b.getvalue())
    assert [(h["tipo"], h["jumbo"]) for h in X.limpiar_biblia(ruta, "food", "metro")["hojas"]] == [("whatsapp", 1)]


def test_en_metro_los_medios_los_dicen_las_tres_columnas_del_cliente(tmp_path):
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = "Propuesta"
    for j, t in enumerate(["SECTOR", "SECCION", "BANDERA", "TIPO", "Descripción", "Fecha vigencia", "MASIVOS", "DIGITAL", "DIRECTOS", "Propuesta Planificación"], 1):
        ws.cell(row=3, column=j, value=t)
    ws.append(["PFT", "PLS", "JUMBO // METRO", "CUARTILLA", "50% dto afiliados a caja", "30 AL 31 DE OCT", None, None, None, "TV"])       # solo la propuesta dice TV
    ws.append(["PFT", "PLS", "METRO", "CUARTILLA", "25% TMC o 20% OMP en pollo", "30 DE OCT AL 02 DE NOV", "TV SOLO METRO", None, None, None])
    ws.append(["PGC", "DPH", "METRO", "CUARTILLA", "25% TMC o 20% OMP en lácteos", "30 DE OCT AL 02 DE NOV", None, "TV DIGITAL METRO", None, "DIGITAL"])
    ruta = tmp_path / "m.xlsx"
    b = io.BytesIO()
    wb.save(b)
    ruta.write_bytes(b.getvalue())
    r = X.limpiar_biblia(ruta, "food", "metro")
    assert [(h["tipo"], h["jumbo"]) for h in r["hojas"]] == [("spot", 1), ("social", 1)]
    assert any("fila 4 (solo en Propuesta Planificación)" in a for a in r["avisos"])
    rj = X.limpiar_biblia(ruta, "food", "jumbo")                       # en Jumbo la propuesta sigue contando
    assert {h["tipo"]: h["jumbo"] for h in rj["hojas"]}["spot"] == 1


def test_del_pantallazo_del_producto_queda_solo_la_foto():
    """Easy pega en el Word el pantallazo de la página del producto: el mailing se queda con la foto, sin el sello, la flecha ni la ficha."""
    from PIL import Image, ImageDraw
    from backend.core import plan_mailing as ML
    im = Image.new("RGB", (1000, 380), "white")
    d = ImageDraw.Draw(im)
    d.rectangle((60, 30, 170, 330), fill=(90, 110, 100))                    # el producto
    d.rectangle((240, 8, 265, 22), fill=(200, 20, 20))                      # el sello «1/4»
    d.polygon([(250, 180), (262, 190), (250, 200)], fill=(40, 40, 40))      # la flecha de la galería
    d.line((500, 0, 500, 380), fill=(180, 180, 180), width=2)               # la raya que separa la ficha
    d.rectangle((520, 30, 900, 60), fill=(30, 30, 30))                      # el nombre y el precio
    f = ML.solo_foto(im)
    assert 115 <= f.width <= 130 and 305 <= f.height <= 320, f.size
    assert ML.solo_foto(Image.new("RGB", (400, 300), "white")).size == (400, 300)      # una foto que no es pantallazo queda igual
