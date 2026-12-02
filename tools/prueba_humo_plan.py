"""Prueba de humo del plan de medios de Jumbo y de Metro y de los cuadros de materiales de Jumbo y de Easy, para verificar un despliegue.

Levanta una instancia TEMPORAL de la plataforma con una base vacía en una carpeta aparte (no toca datos reales ni cuentas reales),
entra con el administrador que ella misma crea, sube un Excel armado aquí (sin datos del cliente) y recorre el flujo completo:
limpieza, copys de muestra, wireframes, Word, Excel de salida, configuración de la IA y backup. Después hace lo mismo con Metro
(el mismo Excel trae filas de las dos marcas) y revisa que cada marca vea solo lo suyo. Al terminar la apaga y borra todo.

    python -m tools.prueba_humo_plan            # desde la carpeta de la plataforma, con su entorno virtual

Nunca usa la llave de OpenAI: la variable OPENAI_API_KEY se quita del entorno de la instancia temporal."""
from __future__ import annotations
import io
import json
import os
import secrets
import shutil
import socket
import subprocess
import sys
import tempfile
import time
import urllib.error
import urllib.request
import zipfile
from pathlib import Path

import openpyxl

RAIZ = Path(__file__).resolve().parent.parent
ENC = ["Agrupado", "No.", "Sección", "Código EAN/SAP", "Descripción EAN/SAP Sistema", "Descripción Folleto", "Logo Marca", "Dimensiones (Alto, Ancho, Prof.) / Bullets",
       "Observaciones/ Caracteristicas", "Observaciones para agencia", "Foto", "Unid\nDisp.", "Vigencia", "PVP Regular", "PVP OFERTA", "PVP TMC", "Garantía"]


def libro() -> bytes:
    wb = openpyxl.Workbook()
    wb.remove(wb.active)

    def hoja(nombre, filas):
        ws = wb.create_sheet(nombre)
        for j, t in enumerate(ENC, 2):
            ws.cell(row=7, column=j, value=t)
        for i, f in enumerate(filas, 8):
            for j, v in enumerate(f, 2):
                ws.cell(row=i, column=j, value=v)
    hoja("Comercial", [[1, "Spot Jumbo", 42, "7700000000001", "Smart TV 43 MARCA + BARRA", "Smart TV 43", "MARCA", '43"', "Ref: X1", None, "ADJUNTA", 300, "08 AL 14 DE OCTUBRE", "$ 2.099.900", 849.9, 779.9, "2 AÑOS"],
                       [1, "Tv Metro", 40, "7700000000002", "Nevera de Metro", "Nevera", "OTRA", None, None, None, "ADJUNTA", 10, "08 AL 14 DE OCTUBRE", 1000000, 900000, 800000, "1 AÑO"]])
    hoja("Digital", [[1, "Digital Jumbo", 40, "7700000000003", "Lavadora 23kg", "Lavadora carga superior", "LG", "65 x 106 cm", "Capacidad:23kg", "PRECIO SOLO VALIDO EN TIENDAS", "ADJUNTA", 90, "08 AL 14 DE OCTUBRE", 4459900, 2199899.9999999995, 1979900, "1 AÑO"],
                     [2, "Digital Metro", 40, "7700000000005", "Freidora de aire 5 lt", "Freidora de aire", "OSTER", "30 x 35 cm", "Capacidad:5 lt", None, "ADJUNTA", 120, "08 AL 14 DE OCTUBRE", 499900, 329900, 299900, "1 AÑO"]])
    hoja("Mail FDS", [[1, "Mail Jumbo", 40, "7700000000004", "Nevecon 480 lt", "Nevecon Side by Side", "MABE", "91 x 177 cm", "Capacidad:480 lt", None, "ADJUNTA", 90, "08 AL 14 DE OCTUBRE", 4402900, 2469900, 2199900, "1 AÑO"],
                      [2, "Mail Jumbo", 41, "LLAMADO", "¡RENUEVA TU HOGAR! Hasta 50% con TMC.", None, None, None, None, None, "ADJUNTA", 250, "08 AL 14 DE OCTUBRE", None, None, None, "1 AÑO"],
                      [3, "Mail Metro", 41, "LLAMADO", "Hasta 40% en pequeños electrodomésticos con TMC.", None, None, None, None, None, "ADJUNTA", 200, "08 AL 14 DE OCTUBRE", None, None, None, "1 AÑO"]])
    b = io.BytesIO()
    wb.save(b)
    return b.getvalue()


class Cliente:
    def __init__(self, base: str):
        self.base, self.token = base, ""

    def pedir(self, metodo, ruta, cuerpo=None, archivo=None, crudo=False, campos=None):
        cab = {"X-PP": "1"}
        if self.token:
            cab["Authorization"] = "Bearer " + self.token
        datos = None
        if archivo:
            limite = "----humo" + secrets.token_hex(8)
            nombre, contenido = archivo
            extra = "".join(f"--{limite}\r\nContent-Disposition: form-data; name=\"{k}\"\r\n\r\n{v}\r\n" for k, v in (campos or {}).items()).encode()
            datos = extra + (f"--{limite}\r\nContent-Disposition: form-data; name=\"archivo\"; filename=\"{nombre}\"\r\nContent-Type: application/octet-stream\r\n\r\n").encode() \
                + contenido + f"\r\n--{limite}--\r\n".encode()
            cab["Content-Type"] = f"multipart/form-data; boundary={limite}"
        elif cuerpo is not None:
            datos = json.dumps(cuerpo).encode()
            cab["Content-Type"] = "application/json"
        req = urllib.request.Request(self.base + ruta, data=datos, headers=cab, method=metodo)
        try:
            with urllib.request.urlopen(req, timeout=60) as r:
                cuerpo_r = r.read()
                return (r.status, cuerpo_r) if crudo else (r.status, json.loads(cuerpo_r or b"{}"))
        except urllib.error.HTTPError as e:
            cuerpo_r = e.read()
            return (e.code, cuerpo_r) if crudo else (e.code, json.loads(cuerpo_r or b"{}"))


def paso(nombre, ok, detalle=""):
    print(("  ok   " if ok else "  FALLA") + f" {nombre}" + (f" ({detalle})" if detalle else ""))
    if not ok:
        raise SystemExit(f"Falló: {nombre} {detalle}")


def migracion():
    """Una base de antes de Metro (plan_pref sin la columna cliente) queda con lo aprendido como de Jumbo."""
    import sqlite3
    tmp = Path(tempfile.mkdtemp(prefix="humo-migra-"))
    try:
        con = sqlite3.connect(tmp / "tarjeta.sqlite")
        con.executescript("""CREATE TABLE plan_pref(tipo TEXT NOT NULL, campana TEXT NOT NULL, diag INTEGER NOT NULL, n INTEGER NOT NULL DEFAULT 0,
                             actualizado REAL, PRIMARY KEY(tipo, campana, diag));
                             INSERT INTO plan_pref VALUES('digital', 'aniversario', 1, 4, 0), ('mail', '', 2, 3, 0);""")
        con.close()
        env = {**os.environ, "TARJETA_DATA": str(tmp)}
        r = subprocess.run([sys.executable, "-c", "from backend.db import conexion; conexion.iniciar(); conexion.iniciar()"], cwd=RAIZ, env=env, capture_output=True, text=True)
        paso("Migración de lo aprendido (dos arranques seguidos)", r.returncode == 0, r.stderr[-300:])
        con = sqlite3.connect(tmp / "tarjeta.sqlite")
        filas = con.execute("SELECT cliente, tipo, campana, diag, n FROM plan_pref ORDER BY tipo").fetchall()
        metro_ = con.execute("SELECT modulos FROM cliente WHERE slug='metro'").fetchone()
        con.close()
        paso("Lo aprendido antes queda como de Jumbo", filas == [("jumbo", "digital", "aniversario", 1, 4), ("jumbo", "mail", "", 2, 3)], str(filas))
        paso("Metro queda creado con el plan de medios y las plantillas", metro_ == ('["plan_medios", "plantillas"]',), str(metro_))
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


def metro(c, pid_jumbo: int):
    print("Metro")
    yo = c.pedir("GET", "/api/yo")[1]
    m = next((k for k in yo["clientes"] if k["slug"] == "metro"), None)
    paso("Metro tiene el plan de medios y las plantillas", bool(m) and [x["id"] for x in m["modulos"]] == ["plan_medios", "plantillas"])
    st, r = c.pedir("POST", "/api/plan?cliente=metro", archivo=("humo.xlsx", libro()))
    paso("Sube el mismo Excel para Metro y deja solo lo de Metro", st == 200 and r["cliente"] == "metro" and r["marca"] == "Metro"
         and [p["tipo"] for p in r["piezas"]] == ["spot", "social", "mail"] and r["descartadas"] == 4, f"{st} {r.get('descartadas')}")
    pid = r["id"]
    paso("En Metro, el spot es la fila de Metro", "Nevera" in json.dumps(r["piezas"][0], ensure_ascii=False))
    paso("El tono por defecto dice Metro", r["tonos"][0]["nombre"] == "La voz de siempre de Metro", r["tonos"][0]["nombre"])
    lj, lm = c.pedir("GET", "/api/plan?cliente=jumbo")[1], c.pedir("GET", "/api/plan?cliente=metro")[1]
    paso("Cada marca lista solo sus planes", [p["id"] for p in lj] == [pid_jumbo] and [p["id"] for p in lm] == [pid])
    paso("Un cliente que no tiene plan de medios: 422", c.pedir("POST", "/api/plan?cliente=easy", archivo=("humo.xlsx", libro()))[0] == 422)
    c.pedir("POST", f"/api/plan/{pid}/generar", {})
    for _ in range(60):
        e = c.pedir("GET", f"/api/plan/{pid}/estado")[1]
        if e["estado"] in ("listo", "error"):
            break
        time.sleep(0.5)
    paso("La redacción de Metro termina bien", e["estado"] == "listo", e["estado"])
    d = c.pedir("GET", f"/api/plan/{pid}")[1]
    texto = json.dumps([p["copy"] for p in d["piezas"]], ensure_ascii=False)
    soc = next(p for p in d["piezas"] if p["tipo"] == "social")
    paso("Los textos de muestra dicen Metro y no Jumbo", "Metro" in texto and "Jumbo" not in texto and "jumbocolombia" not in texto)
    paso("Lo digital de Metro es «redes sociales»: Video post, Story/Reel e In feed", len(soc["campos"]) == 22 and soc["copy"]["vp_titulo"] and soc["copy"]["sr_1_pantalla"] and soc["copy"]["if_1_pantalla"])
    for p in d["piezas"]:
        if p["wireframe"]:
            st, png = c.pedir("GET", f"/api/plan/{pid}/piezas/{p['id']}/wireframe.png", crudo=True)
            paso(f"Wireframe {p['tipo']} de Metro", st == 200 and png[:8] == b"\x89PNG\r\n\x1a\n")
    paso("Arma el Excel de Metro", c.pedir("POST", f"/api/plan/{pid}/exportar", {})[0] == 200)
    st, x = c.pedir("GET", f"/api/plan/{pid}/excel", crudo=True)
    wb = openpyxl.load_workbook(io.BytesIO(x))
    paso("Excel de Metro: hoja «Plan Metro» con el rojo de Metro", st == 200 and wb.sheetnames[0] == "Plan Metro"
         and str(wb["Plan Metro"]["A1"].fill.fgColor.rgb).endswith("EE3124"), ", ".join(wb.sheetnames))
    paso("Da el check en Metro", c.pedir("POST", f"/api/plan/{pid}/aprobar", {})[0] == 200)
    st, datos = c.pedir("GET", f"/api/plan/{pid}/ppt", crudo=True)
    from pptx import Presentation
    prs = Presentation(io.BytesIO(datos))
    portada = prs.slides[0]
    textos = [" ".join(sh.text_frame.text for sh in sl.shapes if sh.has_text_frame) for sl in prs.slides]
    paso("PPT de Metro: la estructura de «Dinámicas» (portada, META, formatos, TIK TOK y gracias)", "Dinámicas" in textos[0] and "META" in textos[2] and "VIDEO POST" in textos[3]
         and "STORY/REEL" in textos[4] and "TIK TOK" in textos[5] and "IN FEED" in textos[6] and "Gracias" in textos[-1] and "JUMBO" not in " ".join(textos).upper(), textos[0][:60])
    # cada marca aprende lo suyo
    aj, am = c.pedir("GET", "/api/plan-aprendizaje?cliente=jumbo")[1], c.pedir("GET", "/api/plan-aprendizaje?cliente=metro")[1]
    paso("Lo aprendido se separa por marca", len(aj["diagramaciones"]) == 2 and len(am["diagramaciones"]) == 1)
    paso("Borrar lo aprendido de Metro no toca lo de Jumbo",
         c.pedir("DELETE", "/api/plan-aprendizaje?cliente=metro")[1]["diagramaciones"] == [] and len(c.pedir("GET", "/api/plan-aprendizaje?cliente=jumbo")[1]["diagramaciones"]) == 2)
    # guía de voz propia
    ia = c.pedir("GET", "/api/ia?consultar=false&cliente=metro")[1]
    paso("La guía de voz de Metro es la suya", ia["marca"] == "Metro" and "En Metro SÍ te alcanza para más" in ia["guia_defecto"] and ia["guia"] == "")
    c.pedir("PUT", "/api/ia", {"guia": "Guía de prueba de Metro", "cliente": "metro"})
    paso("Guardar la guía de Metro no cambia la de Jumbo", c.pedir("GET", "/api/ia?consultar=false&cliente=metro")[1]["guia"] == "Guía de prueba de Metro"
         and c.pedir("GET", "/api/ia?consultar=false&cliente=jumbo")[1]["guia"] == "")
    paso("Guía de un cliente sin plan de medios: 422", c.pedir("PUT", "/api/ia", {"guia": "x", "cliente": "tarjeta"})[0] == 422)
    # permisos: quien solo tiene Jumbo no entra a Metro
    clave = secrets.token_urlsafe(12) + "Aa1"
    st, r = c.pedir("POST", "/api/usuarios", {"usuario": "solo.jumbo", "nombre": "Solo Jumbo", "correo": "solo.jumbo@example.com", "clave": clave,
                                              "rol": "usuario", "acceso": {"jumbo": ["plan_medios"]}})
    paso("Crea una persona con acceso solo a Jumbo", st == 200, str(r))
    u = Cliente(c.base)
    u.token = u.pedir("POST", "/api/login", {"usuario": "solo.jumbo", "clave": clave})[1]["token"]
    nueva = secrets.token_urlsafe(12) + "Bb2"
    u.token = u.pedir("POST", "/api/cambiar-clave", {"actual": clave, "nueva": nueva})[1]["token"]
    paso("Ve los planes de Jumbo", u.pedir("GET", "/api/plan?cliente=jumbo")[0] == 200)
    paso("No ve la lista de Metro", u.pedir("GET", "/api/plan?cliente=metro")[0] == 403)
    paso("No abre un plan de Metro", u.pedir("GET", f"/api/plan/{pid}")[0] == 403)
    paso("No sube un Excel a Metro", u.pedir("POST", "/api/plan?cliente=metro", archivo=("humo.xlsx", libro()))[0] == 403)
    paso("No baja la PPT de Metro", u.pedir("GET", f"/api/plan/{pid}/ppt", crudo=True)[0] == 403)
    paso("Quien no administra no oculta planes", u.pedir("POST", f"/api/plan/{pid}/ocultar", {"oculto": True})[0] == 403)
    c.pedir("POST", f"/api/plan/{pid}/ocultar", {"oculto": True})
    paso("Un plan oculto sale de la lista pero se sigue abriendo", c.pedir("GET", "/api/plan?cliente=metro")[1] == [] and c.pedir("GET", f"/api/plan/{pid}")[0] == 200)
    c.pedir("POST", f"/api/plan/{pid}/ocultar", {"oculto": False})
    paso("Y vuelve a la lista al mostrarlo", [p["id"] for p in c.pedir("GET", "/api/plan?cliente=metro")[1]] == [pid])


def libro_cuadro() -> bytes:
    """Un cuadro de materiales como el que manda Jumbo: una hoja por medio, el encabezado de la campaña arriba y una fila por formato."""
    wb = openpyxl.Workbook()
    wb.remove(wb.active)

    def hoja(nombre, medio, titulos, filas):
        ws = wb.create_sheet(nombre)
        for r, (k, v) in enumerate((("MARCA", "JUMBO"), ("CAMPAÑA", "NAVIDAD PRUEBA"), ("MEDIO", medio)), 2):
            ws.cell(row=r, column=2, value=k)
            ws.cell(row=r, column=3, value=v)
        for j, t in enumerate(titulos, 2):
            ws.cell(row=5, column=j, value=t)
        for i, f in enumerate(filas, 6):
            for j, v in enumerate(f, 2):
                ws.cell(row=i, column=j, value=v)
        return ws
    hoja("TV SPOT", "TELEVISIÓN", ["PROGRAMA", "CIUDAD", "FORMATO", "DURACIÓN", "ESPECIFICACIONES", "OBSERVACIONES", "FECHA ENTREGA"],
         [["NACIONAL", "CANAL", "SPOT COMERCIAL", '10"', "MP4", None, "LUNES 19 OCTUBRE"]])
    ws = hoja("DIGITAL ", "DIGITAL", ["MEDIO", "FORMATO", "DESCRIPCIÓN", "OBSERVACION", "FECHA ENTREGA"],
              [["META", "STORY", "Tipo de archivo: MP4. Relación de aspecto: 9:16. Subtítulos del video: opcionales.\nTexto principal: 125 caracteres.\nTítulo: 40 caracteres.", "https://example.com/guia"],
               [None, "LINK AD", "Tipo de archivo: JPG o PNG.\nTexto principal: 125 caracteres.\nTítulo: 40 caracteres.\nDescripción: 30 caracteres."],
               [None, "OCULTO", "Esta fila está oculta en el Excel"],
               ["TIK TOK", "DISPLAY CARD", "Relación de aspecto: Ancho 750 * Alto 421"],
               ["YOUTUBE", "BUMPER AD", "Link de video, maximo de 6 Seg\n- CTA (Max 10 caracteres)\n- Headline (max 15 caracteres)\n- Long headline (max 90 caracteres)\n- Descrption (max 70 caracteres)"]])
    ws.row_dimensions[8].hidden = True
    b = io.BytesIO()
    wb.save(b)
    return b.getvalue()


def cuadro(c, pid_plan: int) -> int:
    """El cuadro de materiales de Jumbo: el motor del plan de medios con su propio módulo, su lista y su PPT."""
    print("Cuadro de materiales de Jumbo")
    jumbo = next(k for k in c.pedir("GET", "/api/yo")[1]["clientes"] if k["slug"] == "jumbo")
    paso("Jumbo tiene el cuadro de materiales listo", any(m["id"] == "cuadro_jumbo" and m["listo"] and m["vista"] == "#/cm" for m in jumbo["modulos"]))
    paso("El cuadro no se sube por el plan de medios: 422", c.pedir("POST", "/api/plan?cliente=jumbo", archivo=("cm.xlsx", libro_cuadro()), campos={"biblia": "cuadro"})[0] == 422)
    paso("Ni un Excel de Electro por el módulo del cuadro: 422", c.pedir("POST", "/api/plan?cliente=jumbo&modulo=cuadro", archivo=("humo.xlsx", libro()))[0] == 422)
    st, r = c.pedir("POST", "/api/plan?cliente=jumbo&modulo=cuadro", archivo=("cm.xlsx", libro_cuadro()), campos={"biblia": "cuadro"})
    paso("Sube el cuadro: una pieza por formato, sin la fila oculta", st == 200 and r["biblia"] == "cuadro" and r["campana_excel"] == "NAVIDAD PRUEBA"
         and [p["tipo"] for p in r["piezas"]] == ["cm_spot", "cm_video", "cm_imagen", "cm_imagen", "cm_video"] and any("oculta" in a for a in r["avisos"]), f"{st} {[p.get('tipo') for p in r.get('piezas', [])]}")
    cid = r["id"]
    lim = {p["dinamicas"][0]["formato"]: {f["clave"]: f["max"] for f in p["campos"] if f.get("limite")} for p in r["piezas"]}
    paso("Los límites salen de las especificaciones del Excel", lim["STORY"] == {"p_texto": 125, "p_titulo": 40} and lim["LINK AD"] == {"p_texto": 125, "p_titulo": 40, "p_descripcion": 30}
         and lim["DISPLAY CARD"] == {} and lim["BUMPER AD"] == {"p_descripcion": 70, "p_headline": 15, "p_long_headline": 90, "p_cta": 10}, json.dumps(lim))
    paso("Nomenclatura y proporción del formato", r["piezas"][1]["dinamicas"][0]["nomenclatura"] == "CM-NAVIDAD_PRUEBA_META_STORY_9-16"
         and r["piezas"][3]["dinamicas"][0]["ratio"] == "750x421" and r["piezas"][0]["dinamicas"][0]["duracion"] == 10)
    paso("El cuadro tiene su lista y no se mezcla con Dinámicas FDS", [p["id"] for p in c.pedir("GET", "/api/plan?cliente=jumbo&modulo=cuadro")[1]] == [cid]
         and [p["id"] for p in c.pedir("GET", "/api/plan?cliente=jumbo")[1]] == [pid_plan])
    paso("En el cuadro no se cambia el tipo de hoja: 409", c.pedir("PUT", f"/api/plan/{cid}/hojas", {"hoja": "TV SPOT", "tipo": "spot"})[0] == 409)
    c.pedir("PUT", f"/api/plan/{cid}/opciones", {"duracion_spot": 10, "duracion_cuna": 20, "n_copys": {"cm_video": 2}, "campana": "La sede de la Navidad"})
    c.pedir("POST", f"/api/plan/{cid}/generar", {})
    for _ in range(60):
        e = c.pedir("GET", f"/api/plan/{cid}/estado")[1]
        if e["estado"] in ("listo", "error"):
            break
        time.sleep(0.5)
    d = c.pedir("GET", f"/api/plan/{cid}")[1]
    paso("La redacción del cuadro termina con textos de muestra", e["estado"] == "listo" and all(p["origen"] == "muestra" and p["copy"] for p in d["piezas"]), e["estado"])
    paso("Los textos de muestra caben en los límites del Excel", all(len(p["copy"].get(f["clave"], "")) <= f["max"] for p in d["piezas"] for f in p["campos"] if f.get("limite")))
    story = d["piezas"][1]
    st, z = c.pedir("PUT", f"/api/plan/{cid}/piezas/{story['id']}", {"campos": {"p_titulo": "x" * 45}})
    paso("Un título más largo de lo que admite el formato queda marcado", st == 200 and any("admite 40" in a for a in z["avisos"]), str(z.get("avisos")))
    st, x = c.pedir("GET", f"/api/plan/{cid}/excel", crudo=True)
    wb = openpyxl.load_workbook(io.BytesIO(x)) if st == 200 else None
    paso("El cuadro arma el Excel de los copys: una fila por texto", bool(wb) and wb.sheetnames[:2] == ["Copys", "Otras opciones"]
         and wb["Copys"].max_row - 1 == sum(len(p["campos"]) for p in d["piezas"]), ", ".join(wb.sheetnames) if wb else str(st))
    paso("Sin llamados, el Excel del cuadro de Jumbo no trae esa hoja", bool(wb) and "Llamados" not in wb.sheetnames)
    paso("El cuadro de Jumbo sigue sin bocetos en pantalla", not any(p["wireframe"] for p in d["piezas"]))
    paso("El cuadro ya no suma mailings: los de Easy tienen su módulo", c.pedir("POST", f"/api/plan/{cid}/mailing", {})[0] in (404, 405))
    paso("Da el check en el cuadro", c.pedir("POST", f"/api/plan/{cid}/aprobar", {})[0] == 200)
    st, datos = c.pedir("GET", f"/api/plan/{cid}/ppt", crudo=True)
    from pptx import Presentation
    prs = Presentation(io.BytesIO(datos)) if st == 200 else None
    textos = [" ".join(sh.text_frame.text for sh in sl.shapes if sh.has_text_frame) for sl in prs.slides] if prs else []
    tablas = sum(1 for sl in prs.slides for sh in sl.shapes if sh.has_table) if prs else 0
    paso("PPT del cuadro: portada, una tabla por plataforma, una lámina por formato y gracias", len(textos) == 11 and tablas == 4 and "La sede de la Navidad" in textos[0]
         and any("CM-NAVIDAD_PRUEBA_META_STORY_9-16" in t for t in textos) and "Gracias" in textos[-1], f"{len(textos)} láminas, {tablas} tablas")
    formatos = [sl for sl, t in zip(prs.slides, textos) if "CM-NAVIDAD_PRUEBA_" in t]
    paso("Cada formato está armado con formas de PowerPoint (marco, espacio de la imagen y textos)", len(formatos) == 5
         and all(sum(1 for sh in sl.shapes if sh.shape_type == 1) >= 3 for sl in formatos))
    # permisos: el cuadro tiene su propio módulo
    for usuario, acceso in (("solo.fds", {"jumbo": ["plan_medios"]}), ("solo.cuadro", {"jumbo": ["cuadro_jumbo"]})):
        clave = secrets.token_urlsafe(12) + "Aa1"
        c.pedir("POST", "/api/usuarios", {"usuario": usuario, "nombre": usuario, "correo": f"{usuario}@example.com", "clave": clave, "rol": "usuario", "acceso": acceso})
        u = Cliente(c.base)
        u.token = u.pedir("POST", "/api/login", {"usuario": usuario, "clave": clave})[1]["token"]
        u.token = u.pedir("POST", "/api/cambiar-clave", {"actual": clave, "nueva": secrets.token_urlsafe(12) + "Bb2"})[1]["token"]
        cuadro_ok = usuario == "solo.cuadro"
        paso(f"{usuario}: {'entra' if cuadro_ok else 'no entra'} al cuadro", (u.pedir("GET", "/api/plan?cliente=jumbo&modulo=cuadro")[0] == 200) == cuadro_ok
             and (u.pedir("GET", f"/api/plan/{cid}")[0] == 200) == cuadro_ok)
        paso(f"{usuario}: {'no entra' if cuadro_ok else 'entra'} a Dinámicas FDS", (u.pedir("GET", "/api/plan?cliente=jumbo")[0] == 200) != cuadro_ok
             and (u.pedir("GET", f"/api/plan/{pid_plan}")[0] == 200) != cuadro_ok)
    return cid


def libro_compaginada() -> bytes:
    """Una compaginada como la del folleto de Jumbo: una grilla de páginas con sus dinámicas y productos, y una página con solo el título de su sección."""
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = "Compaginada"
    for celda, v in {"B5": "Pagina No. 1", "G5": "Pagina No. 2", "L5": "Pagina No. 3", "B6": "Dinosaurio con sonido Jurassic World", "D6": "Carro Hot Wheels",
                     "B9": "Diversión que cuesta menos 30% dto en referencias seleccionadas de juguetería", "G6": "40% dto en juguetería play and joy",
                     "G9": "Hasta 70% dto en peluches Disney", "G12": "Lanzador x-shot", "L6": "MUEBLES",
                     "B22": "Pagina No. 4", "B23": "Muñeca Barbie fashion", "D23": "Set de belleza Rodeo"}.items():
        ws[celda] = v
    oculta = wb.create_sheet("Tablas")
    oculta["B3"], oculta.sheet_state = "Pagina No. 99", "hidden"
    b = io.BytesIO()
    wb.save(b)
    return b.getvalue()


def compaginada(c):
    """La compaginada del folleto en el cuadro de Jumbo: cada dinámica se baja a todos los formatos."""
    print("Compaginada del folleto (Jumbo)")
    st, r = c.pedir("POST", "/api/plan?cliente=jumbo&modulo=cuadro", archivo=("cm.xlsx", libro_cuadro()), campos={"biblia": "cuadro"})
    cid, n_formatos = r["id"], len(r["piezas"])
    paso("El cuadro de Jumbo ofrece la compaginada", r["con_compaginada"] is True and r["compaginada"] is None)
    st, d = c.pedir("POST", f"/api/plan/{cid}/compaginada", archivo=("01 Biblia Bazar.xlsx", libro_compaginada()))
    grupos = (d.get("compaginada") or {}).get("grupos", [])
    paso("Lee la compaginada: 4 dinámicas y la página de solo productos, sin la sección vacía ni la hoja oculta",
         st == 200 and [(g["pagina"], g["texto"][:12]) for g in grupos] == [(1, "Diversión qu"), (2, "40% dto en j"), (2, "Hasta 70% dt"), (4, "")]
         and any("MUEBLES" in a for a in d["compaginada"]["avisos"]), json.dumps(grupos)[:300])
    paso("Cada dinámica en todos los formatos", len(d["piezas"]) == len(grupos) * n_formatos and d["piezas"][0]["hoja"].startswith("Pág. 1 · ")
         and d["piezas"][0]["dinamicas"][0]["nomenclatura"].endswith("_D01") and d["piezas"][-1]["dinamicas"][0]["dinamica"]["id"] == "D04", f"{len(d['piezas'])} piezas")
    paso("Los productos de la página van con su dinámica", d["piezas"][0]["dinamicas"][0]["dinamica"]["productos"] == ["Dinosaurio con sonido Jurassic World", "Carro Hot Wheels"])
    st, d = c.pedir("DELETE", f"/api/plan/{cid}/compaginada", {})
    paso("Quitar la compaginada vuelve a los formatos", st == 200 and len(d["piezas"]) == n_formatos and d["compaginada"] is None)
    d = c.pedir("POST", f"/api/plan/{cid}/compaginada", archivo=("01 Biblia Bazar.xlsx", libro_compaginada()))[1]
    c.pedir("POST", f"/api/plan/{cid}/generar", {})
    for _ in range(120):
        e = c.pedir("GET", f"/api/plan/{cid}/estado")[1]
        if e["estado"] in ("listo", "error"):
            break
        time.sleep(0.5)
    d = c.pedir("GET", f"/api/plan/{cid}")[1]
    con_pct = [z for z in d["piezas"] if "%" in (z["dinamicas"][0]["dinamica"]["texto"] or "")]
    paso("Los textos de muestra dicen el porcentaje de su dinámica", e["estado"] == "listo"
         and not any("ningún texto del formato lo menciona" in a for z in con_pct for a in z["avisos"]), e["estado"])
    paso("Con textos escritos, la compaginada ya no se cambia: 409", c.pedir("DELETE", f"/api/plan/{cid}/compaginada", {})[0] == 409
         and c.pedir("POST", f"/api/plan/{cid}/compaginada", archivo=("x.xlsx", libro_compaginada()))[0] == 409)
    st, x = c.pedir("GET", f"/api/plan/{cid}/excel", crudo=True)
    wb = openpyxl.load_workbook(io.BytesIO(x)) if st == 200 else None
    paso("El Excel de los copys dice la dinámica de cada fila", bool(wb) and (wb["Copys"]["M2"].value or "").startswith("Pág. 1 · "))
    c.pedir("POST", f"/api/plan/{cid}/aprobar", {})
    st, datos = c.pedir("GET", f"/api/plan/{cid}/ppt", crudo=True)
    from pptx import Presentation
    n = len(Presentation(io.BytesIO(datos)).slides) if st == 200 else 0
    paso("PPT: portada, las tablas una vez, un separador por dinámica con sus formatos y gracias", n == 1 + 4 + len(grupos) * (1 + n_formatos) + 1, f"{n} láminas")
    paso("Compaginada a un plan que no existe: no entra", c.pedir("POST", "/api/plan/999999/compaginada", archivo=("x.xlsx", libro_compaginada()))[0] in (404, 422))


def word_mailing() -> bytes:
    """Un Word como la solicitud de mailing de Easy: los datos, la información, una nota y dos productos (uno con foto y enlace)."""
    from PIL import Image
    foto = io.BytesIO()
    Image.new("RGB", (120, 90), (200, 30, 30)).save(foto, "PNG")
    def p(*lineas):
        return "<w:p>" + "<w:r><w:br/></w:r>".join(f"<w:r><w:t xml:space=\"preserve\">{l}</w:t></w:r>" for l in lineas) + "</w:p>"
    cuerpo = (p("Nombre del Mail/WhatsApp: Mail Navidad") + p("Fecha de entrega: 3 de dic") + p("Vigencia de la pieza: 7 de dic") + p("Look: Navidad")
              + p("Información:") + p("La idea es generar urgencia porque ya casi se acaban las promos")
              + '<w:p><w:hyperlink r:id="rId9"><w:r><w:t>https://www.easy.com.co/arbol-navidad/p</w:t></w:r></w:hyperlink></w:p>'
              + '<w:p><w:r><w:drawing><a:blip r:embed="rId8"/></w:drawing></w:r></w:p>'
              + p("Árbol de navidad 230 cm", "1336734", "Precio Antes: $919.990", "Ahora: $299.900")
              + p("Hacer una minisección de esferas navideñas")
              + p("Esfera Navidad 6 cm Dorado x 50 Und", "1279480", "Precio Antes: $59.990", "Ahora: $29.900") + p("Gracias.") + p("Mandatorios:"))
    doc = ('<?xml version="1.0" encoding="UTF-8"?><w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main" '
           'xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships" xmlns:a="http://schemas.openxmlformats.org/drawingml/2006/main">'
           f"<w:body>{cuerpo}</w:body></w:document>")
    rels = ('<?xml version="1.0" encoding="UTF-8"?><Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
            '<Relationship Id="rId8" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/image" Target="media/image1.png"/>'
            '<Relationship Id="rId9" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/hyperlink" Target="https://www.easy.com.co/arbol-navidad/p" TargetMode="External"/>'
            "</Relationships>")
    b = io.BytesIO()
    with zipfile.ZipFile(b, "w") as z:
        z.writestr("[Content_Types].xml", '<?xml version="1.0"?><Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types"/>')
        z.writestr("word/document.xml", doc)
        z.writestr("word/_rels/document.xml.rels", rels)
        z.writestr("word/media/image1.png", foto.getvalue())
    return b.getvalue()


def mailing(c):
    """Los mailings de Easy: su módulo aparte, el Word de la solicitud, una sola pieza con los productos y su foto, el boceto, la PPT y el Excel."""
    print("Mailings de Easy")
    easy_ = next(k for k in c.pedir("GET", "/api/yo")[1]["clientes"] if k["slug"] == "easy")
    paso("Easy tiene Mailings debajo del cuadro de materiales", [m["id"] for m in easy_["modulos"]] == ["cuadro_easy", "mailing_easy"]
         and easy_["modulos"][1]["vista"] == "#/ml" and easy_["modulos"][1]["nombre"] == "Mailings")
    paso("El Word no se sube por el cuadro: 422", c.pedir("POST", "/api/plan?cliente=easy&modulo=cuadro", archivo=("Solicitud.docx", word_mailing()), campos={"biblia": "mailing"})[0] == 422)
    paso("Jumbo no tiene mailings", c.pedir("POST", "/api/plan?cliente=jumbo&modulo=mailing", archivo=("Solicitud.docx", word_mailing()), campos={"biblia": "mailing"})[0] in (403, 422))
    paso("Un Excel no es una solicitud de mailing: 422", c.pedir("POST", "/api/plan?cliente=easy&modulo=mailing", archivo=("x.xlsx", libro_easy()), campos={"biblia": "mailing"})[0] == 422)
    st, r = c.pedir("POST", "/api/plan?cliente=easy&modulo=mailing", archivo=("Solicitud.docx", word_mailing()), campos={"biblia": "mailing"})
    z = (r.get("piezas") or [{}])[0]
    d0 = (z.get("dinamicas") or [{}])[0]
    prods = (d0.get("llamados") or {}).get("productos", [])
    paso("Lee el Word: una sola pieza, el mailing, con sus productos, precios, foto y enlace", st == 200 and len(r["piezas"]) == 1 and z["tipo"] == "cm_mail"
         and [(x["sku"], x["antes"], x["ahora_omp"]) for x in prods] == [("1336734", 919990, 299900), ("1279480", 59990, 29900)]
         and bool(prods[0].get("imagen")) and not prods[1].get("imagen") and prods[0]["url"].startswith("https://www.easy.com.co/"), json.dumps(prods)[:300])
    s = d0.get("solicitud", {})
    paso("La solicitud: nombre, vigencia, información y la nota en su lugar", s.get("nombre") == "Mail Navidad" and s.get("vigencia") == "7 de dic"
         and "urgencia" in s.get("informacion", "") and s.get("notas") == [{"texto": "Hacer una minisección de esferas navideñas", "antes": 1}], json.dumps(s)[:300])
    mid = r["id"]
    paso("Los mailings tienen su lista, aparte del cuadro", [p["id"] for p in c.pedir("GET", "/api/plan?cliente=easy&modulo=mailing")[1]] == [mid]
         and mid not in [p["id"] for p in c.pedir("GET", "/api/plan?cliente=easy&modulo=cuadro")[1]])
    c.pedir("POST", f"/api/plan/{mid}/generar", {})
    for _ in range(60):
        e = c.pedir("GET", f"/api/plan/{mid}/estado")[1]
        if e["estado"] in ("listo", "error"):
            break
        time.sleep(0.5)
    z = c.pedir("GET", f"/api/plan/{mid}")[1]["piezas"][0]
    paso("Escribe los textos del mail (sin bloques: los productos van tal cual)", e["estado"] == "listo" and z["copy"] and "m_asunto" in z["copy"]
         and not any(k.startswith("m_b") for k in z["copy"]) and z["wireframe"], e["estado"])
    paso("El mail lleva la portada como la arma Easy y el nombre corto de cada producto", all(k in z["copy"] for k in
         ("m_remate", "m_destacado", "m_cierre_destacado", "m_p1", "m_p2")) and "m_p3" not in z["copy"], ", ".join(z["copy"]))
    st, mp = c.pedir("GET", f"/api/plan/{mid}/piezas/{z['id']}/wireframe-mapa")
    cs = mp.get("campos", {}) if st == 200 else {}
    paso("El boceto sigue al copy: dónde queda cada texto del mail, de arriba abajo", all(k in cs for k in ("m_titular", "m_p1", "m_p2", "m_cta"))
         and 0 < cs["m_titular"][0] < cs["m_p1"][0] < cs["m_p2"][0] < cs["m_cta"][0] < 1, json.dumps(cs)[:300])
    st, png = c.pedir("GET", f"/api/plan/{mid}/piezas/{z['id']}/wireframe.png", crudo=True)
    paso("El boceto del mail se dibuja con la foto del producto", st == 200 and png[:8] == b"\x89PNG\r\n\x1a\n", f"{len(png) // 1024} KB")
    st, x = c.pedir("GET", f"/api/plan/{mid}/excel", crudo=True)
    wb = openpyxl.load_workbook(io.BytesIO(x)) if st == 200 else None
    paso("Excel de los copys del mailing, con sus productos", bool(wb) and "Llamados" in wb.sheetnames and wb["Llamados"]["B2"].value == "Árbol de navidad 230 cm")
    paso("Da el check en el mailing", c.pedir("POST", f"/api/plan/{mid}/aprobar", {})[0] == 200)
    st, datos = c.pedir("GET", f"/api/plan/{mid}/ppt", crudo=True)
    from pptx import Presentation
    textos = [" ".join(sh.text_frame.text for sh in sl.shapes if sh.has_text_frame) for sl in Presentation(io.BytesIO(datos)).slides] if st == 200 else []
    paso("PPT del mailing: portada MAILING, productos, separador, el mail y gracias", len(textos) == 5 and textos[0].startswith("MAILING")
         and "PRODUCTOS DEL MAILING" in textos[1] and textos[2].strip() == "MAILING" and "GRACIAS" in textos[-1], f"{len(textos)} láminas")
    clave = secrets.token_urlsafe(12) + "Aa1"
    c.pedir("POST", "/api/usuarios", {"usuario": "solo.cuadro.easy", "nombre": "solo.cuadro.easy", "correo": "solo.cuadro.easy@example.com", "clave": clave,
                                      "rol": "usuario", "acceso": {"easy": ["cuadro_easy"]}})
    u = Cliente(c.base)
    u.token = u.pedir("POST", "/api/login", {"usuario": "solo.cuadro.easy", "clave": clave})[1]["token"]
    u.token = u.pedir("POST", "/api/cambiar-clave", {"actual": clave, "nueva": secrets.token_urlsafe(12) + "Bb2"})[1]["token"]
    paso("Quien solo tiene el cuadro de Easy no entra a los mailings", u.pedir("GET", "/api/plan?cliente=easy&modulo=mailing")[0] == 403
         and u.pedir("GET", f"/api/plan/{mid}")[0] == 403)


def libro_easy() -> bytes:
    """Un cuadro de materiales como el que manda Easy: PROVEEDOR es la plataforma, el objetivo va dentro del formato, la radio va en
    hojas aparte (señales horarias por palabras, cuña por segundos), una valla y la hoja LLAMADOS con los productos y precios."""
    wb = openpyxl.Workbook()
    wb.remove(wb.active)

    def hoja(nombre, medio, titulos, filas, campana=True):
        ws = wb.create_sheet(nombre)
        cab = [("MARCA", "EASY")] + ([("CAMPAÑA", "NAVIDAD PRUEBA")] if campana else []) + [("CONTACTOS ENTREGA MATERIAL", "x@example.com"), ("MEDIO", medio)]
        for r, (k, v) in enumerate(cab, 3):
            ws.cell(row=r, column=2, value=k)
            ws.cell(row=r, column=3, value=v)
        r0 = 3 + len(cab)
        for j, tt in enumerate(titulos, 2):
            ws.cell(row=r0, column=j, value=tt)
        for i, fila in enumerate(filas, r0 + 1):
            for j, v in enumerate(fila, 2):
                ws.cell(row=i, column=j, value=v)
        return ws
    hoja("RADIO SEÑALES", "RADIO", ["PROVEEDOR", "FORMATO", "DURACIÓN", "ESPECIFICACIONES", "FECHA ENTREGA", "FECHA PAUTA"],
         [["EMISORA PRUEBA", "SEÑALES HORARIAS", '10"', "Presentación de 10 seg (Texto de 30 palabras) + Mención (Texto de 150 palabras o cuña de 50 seg)", "2/10/2026", "5/10/2026"]])
    hoja("RADIO CUÑA", "RADIO", ["PROVEEDOR", "FORMATO", "DURACIÓN", "ESPECIFICACIONES", "FECHA ENTREGA", "FECHA PAUTA"], [["VARIOS", "CUÑA", '10"', ".MP3", "1/10/2026", "2/10/2026"]])
    hoja("DIGITAL", "DIGITAL", ["PROVEEDOR", "MEDIO", "FORMATO", "DESCRIPCIÓN", "FECHA ENTREGA"],
         [["META", "DIGITAL", "VIDEO POST\n\nAWARENESS", "Tipo de archivo: MP4. Relación de aspecto: 1:1\nTexto principal: 125 caracteres. \nTítulo: 27 caracteres. \nDescripción: 27 caracteres."],
          [None, "DIGITAL", "CARRUSEL \n\nCONSIDERATION", "Mínimo 2 tarjetas (por favor enviar 5 tarjetas)\nTexto Principal (Primary Text): 125 caracteres recomendados.\nTítulo de Tarjeta (Headline): 40 caracteres\nDescripción de Tarjeta: 20 caracteres"],
          ["GOOGLE", "DIGITAL", "DEMAND GEN\n\nCONSIDERATION", "TITULOS Y DESCRIPCIONES\nTitulos 40 caracteres, 5 titulos en total\nDescripciones 90 caracteres, 5 Descripciones en total"],
          ["YOUTUBE", "DIGITAL", "NON-SKIPPABLE\n\nAWARENESS", "Relación de aspecto: 16:9\nTítulo (Headline):\t15 caracteres\nTítulo Largo (Long Headline): 90 caracteres\nDescripción:\t90 caracteres"]])
    hoja("OOH", "OOH", ["PROVEEDOR", "MEDIO", "FORMATO", "DESCRIPCIÓN", "FECHA ENTREGA"], [["SOMOS", "OOH", "VALLA", "Valla fija 12 x 4 m"], ["OPE", "OOH", "DOOH", "Pantalla digital, 3 frames de 5 seg"]])
    ws = wb.create_sheet("LLAMADOS")
    ws["E2"], ws["F2"], ws["H2"] = "REGULAR / ANTES", "OMP · Otros medios de pago", "TCM · Tarjeta Cencosud"
    for j, tt in enumerate(["ORDEN", "Cód. Artículo (SKU)", "Nombre producto (SAP)", "Llamado", "Precio Regular / ANTES ($)", "PRECIO AHORA OMP ($)", "% Dto OMP", "PRECIO AHORA TCM ($)", "% Dto TCM"], 1):
        ws.cell(row=3, column=j, value=tt)
    for i, fila in enumerate([[1, 1519774, "FREIDORA AIRE 8L", "50% DTO", 499900, 249900, 0.5], [2, 1410323, "COMEDOR 4 PUESTOS", "45% DTO OMP - 52% TMC", 1449990, 799900, 0.448, 699900, 0.517]], 4):
        for j, v in enumerate(fila, 1):
            ws.cell(row=i, column=j, value=v)
    ws["A7"], ws["A8"] = "LLAMADO GENERAL", "HASTA 50% DE DESCUENTO EN ELECTRO Y MUEBLES"
    b = io.BytesIO()
    wb.save(b)
    return b.getvalue()


def easy(c, cid_jumbo: int):
    """El cuadro de materiales de Easy: sus columnas, radio, vallas, Google, llamados, su PPT y su Excel (el mailing tiene su propio módulo)."""
    print("Cuadro de materiales de Easy")
    easy_ = next((k for k in c.pedir("GET", "/api/yo")[1]["clientes"] if k["slug"] == "easy"), None)
    paso("Easy existe con su cuadro de materiales y sus mailings", bool(easy_) and [m["id"] for m in easy_["modulos"]] == ["cuadro_easy", "mailing_easy"] and easy_["modulos"][0]["vista"] == "#/cm")
    paso("La guía de voz de Easy es la suya", "hogar" in c.pedir("GET", "/api/ia?consultar=false&cliente=easy")[1]["guia_defecto"])
    st, r = c.pedir("POST", "/api/plan?cliente=easy&modulo=cuadro", archivo=("01. CM EASY - Navidad.xlsx", libro_easy()), campos={"biblia": "cuadro"})
    tipos = [p["tipo"] for p in r.get("piezas", [])]
    paso("Sube el cuadro de Easy: radio, digital, vallas y los llamados", st == 200 and tipos == ["cm_radio", "cm_radio", "cm_video", "cm_coleccion", "cm_imagen", "cm_video", "cm_ooh", "cm_ooh"]
         and not r["ignoradas"], f"{st} {tipos} {r.get('ignoradas')}")
    eid = r["id"]
    din = [p["dinamicas"][0] for p in r["piezas"]]
    cam = {f"{d['medio']} {d['formato']}": {x["clave"]: x.get("palabras") or x["max"] for x in p["campos"]} for p, d in zip(r["piezas"], din)}
    paso("Señales horarias por palabras y cuña por segundos", cam["RADIO SEÑALES HORARIAS"] == {"r_presentacion": 30, "r_mencion": 150}
         and list(cam["RADIO CUÑA"]) == ["locucion"] and din[1]["duracion"] == 10 and din[0]["proveedor"] == "EMISORA PRUEBA", json.dumps(cam["RADIO SEÑALES HORARIAS"]))
    paso("La plataforma sale de PROVEEDOR y el objetivo del formato", din[2]["medio"] == "META" and din[2]["formato"] == "VIDEO POST" and din[2]["objetivo"] == "AWARENESS"
         and din[3]["medio"] == "META" and din[2]["nomenclatura"] == "CM-NAVIDAD_PRUEBA_META_VIDEO_POST_AWARENESS_1-1", din[2]["nomenclatura"])
    paso("Carrusel: 5 tarjetas sin portada, con título y descripción de tarjeta", [k for k in cam["META CARRUSEL"] if k.startswith("c")] == ["c1", "c2", "c3", "c4", "c5"]
         and cam["META CARRUSEL"]["p_titulo"] == 40 and cam["META CARRUSEL"]["p_descripcion"] == 20, json.dumps(cam["META CARRUSEL"]))
    paso("Google: 5 títulos de 40 y 5 descripciones de 90", sum(1 for k, v in cam["GOOGLE DEMAND GEN"].items() if k.startswith("p_titulos_") and v == 40) == 5
         and sum(1 for k, v in cam["GOOGLE DEMAND GEN"].items() if k.startswith("p_descs_") and v == 90) == 5)
    paso("YouTube: headline, long headline y descripción", {k: v for k, v in cam["YOUTUBE NON-SKIPPABLE"].items() if k.startswith("p_")} == {"p_descripcion": 90, "p_headline": 15, "p_long_headline": 90})
    paso("Valla fija con copy y pantalla digital con frames", list(cam["SOMOS VALLA"]) == ["o_titular", "o_cierre", "o_vigencia"] and list(cam["OPE DOOH"]) == ["o_f1", "o_f2", "o_f3", "o_vigencia"])
    ll = din[0].get("llamados") or {}
    paso("Los llamados del Excel van en cada formato", len(ll.get("productos", [])) == 2 and ll["productos"][1]["ahora_tcm"] == 699900 and ll["productos"][1]["dto_omp"] == 44
         and ll["general"].startswith("HASTA 50%") and all(d.get("llamados") == ll for d in din), json.dumps(ll)[:200])
    c.pedir("POST", f"/api/plan/{eid}/generar", {})
    for _ in range(60):
        e = c.pedir("GET", f"/api/plan/{eid}/estado")[1]
        if e["estado"] in ("listo", "error"):
            break
        time.sleep(0.5)
    d = c.pedir("GET", f"/api/plan/{eid}")[1]
    paso("Todos los textos de muestra caben en sus límites", all(len(p["copy"].get(f["clave"], "")) <= f["max"] for p in d["piezas"] for f in p["campos"] if f.get("limite")))
    con_boceto = [p for p in d["piezas"] if p["wireframe"]]
    paso("Cada formato de Easy tiene su boceto, menos la radio", {p["tipo"] for p in con_boceto} == {"cm_video", "cm_coleccion", "cm_imagen", "cm_ooh"}
         and not any(p["wireframe"] for p in d["piezas"] if p["tipo"] == "cm_radio"), str(sorted({p["tipo"] for p in con_boceto})))
    pngs = [c.pedir("GET", f"/api/plan/{eid}/piezas/{p['id']}/wireframe.png", crudo=True) for p in con_boceto]
    paso("Los bocetos de Easy se dibujan (video, carrusel, Google y valla)", all(st == 200 and png[:8] == b"\x89PNG\r\n\x1a\n" for st, png in pngs),
         ", ".join(f"{len(png) // 1024} KB" for _, png in pngs))
    radio = next(p for p in d["piezas"] if p["tipo"] == "cm_radio")
    paso("La radio no tiene boceto: 404", c.pedir("GET", f"/api/plan/{eid}/piezas/{radio['id']}/wireframe.png", crudo=True)[0] == 404)
    video = next(p for p in d["piezas"] if p["tipo"] == "cm_video")
    st, z = c.pedir("PUT", f"/api/plan/{eid}/piezas/{video['id']}", {"campos": {"v1": "Renueva tu hogar esta Navidad"}})
    paso("«Hogar» queda marcado: la guía de Easy lo prohíbe", st == 200 and any("hogar" in a for a in z["avisos"]), str(z.get("avisos")))
    st, x = c.pedir("GET", f"/api/plan/{eid}/excel", crudo=True)
    wb = openpyxl.load_workbook(io.BytesIO(x)) if st == 200 else None
    paso("Excel de los copys de Easy, con los llamados", bool(wb) and wb.sheetnames == ["Copys", "Otras opciones", "Llamados"] and wb["Llamados"]["B2"].value == "FREIDORA AIRE 8L",
         ", ".join(wb.sheetnames) if wb else str(st))
    paso("Da el check en el cuadro de Easy", c.pedir("POST", f"/api/plan/{eid}/aprobar", {})[0] == 200)
    st, datos = c.pedir("GET", f"/api/plan/{eid}/ppt", crudo=True)
    from pptx import Presentation
    prs = Presentation(io.BytesIO(datos)) if st == 200 else None
    textos = [" ".join(sh.text_frame.text for sh in sl.shapes if sh.has_text_frame) for sl in prs.slides] if prs else []
    separadores = [t.strip() for t in textos if t.strip() in ("RADIO", "OOH", "DIGITAL", "MAILING", "TV")]
    paso("PPT de Easy: portada, llamados, un separador por medio, una lámina por formato y gracias",
         len(textos) == 1 + 1 + 3 + 8 + 1 and textos[0].startswith("CM") and "LLAMADOS" in textos[1] and separadores == ["RADIO", "OOH", "DIGITAL"] and "GRACIAS" in textos[-1],
         f"{len(textos)} láminas, separadores {separadores}")
    paso("Cada lámina lleva su título en el formato del equipo", any("META | VIDEO POST AWARENESS" in t for t in textos) and any("VALLA | SOMOS" in t for t in textos)
         and any("GUION:" in t for t in textos) and any("FRAME 1:" in t for t in textos))
    # permisos: el cuadro de Easy no se cruza con el de Jumbo
    clave = secrets.token_urlsafe(12) + "Aa1"
    c.pedir("POST", "/api/usuarios", {"usuario": "solo.easy", "nombre": "solo.easy", "correo": "solo.easy@example.com", "clave": clave, "rol": "usuario", "acceso": {"easy": ["cuadro_easy"]}})
    u = Cliente(c.base)
    u.token = u.pedir("POST", "/api/login", {"usuario": "solo.easy", "clave": clave})[1]["token"]
    u.token = u.pedir("POST", "/api/cambiar-clave", {"actual": clave, "nueva": secrets.token_urlsafe(12) + "Bb2"})[1]["token"]
    paso("solo.easy entra al cuadro de Easy", u.pedir("GET", "/api/plan?cliente=easy&modulo=cuadro")[0] == 200 and u.pedir("GET", f"/api/plan/{eid}")[0] == 200)
    paso("solo.easy no entra al cuadro de Jumbo", u.pedir("GET", "/api/plan?cliente=jumbo&modulo=cuadro")[0] == 403 and u.pedir("GET", f"/api/plan/{cid_jumbo}")[0] == 403)


def main():
    migracion()
    tmp = Path(tempfile.mkdtemp(prefix="humo-plan-"))
    s = socket.socket()
    s.bind(("127.0.0.1", 0))
    puerto = s.getsockname()[1]
    s.close()
    env = {k: v for k, v in os.environ.items() if k != "OPENAI_API_KEY"}
    env.update(TARJETA_DATA=str(tmp), TARJETA_PUERTO=str(puerto))
    proc = subprocess.Popen([sys.executable, "-m", "backend.main"], cwd=RAIZ, env=env, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE)
    try:
        c = Cliente(f"http://127.0.0.1:{puerto}")
        for _ in range(60):
            try:
                if c.pedir("GET", "/api/yo")[0] == 401:
                    break
            except Exception:
                time.sleep(0.5)
        else:
            raise SystemExit("La instancia temporal no arrancó: " + proc.stderr.read().decode()[-800:])
        print(f"Instancia temporal en el puerto {puerto} (base vacía en {tmp})")
        temporal = next(l.split(":", 1)[1].strip() for l in (tmp / "ADMIN-INICIAL.txt").read_text().splitlines() if l.startswith("Contraseña"))
        st, r = c.pedir("POST", "/api/login", {"usuario": "admin", "clave": temporal})
        c.token = r["token"]
        nueva = secrets.token_urlsafe(12) + "Aa1"
        st, r = c.pedir("POST", "/api/cambiar-clave", {"actual": temporal, "nueva": nueva})
        c.token = r["token"]
        jumbo = next((k for k in c.pedir("GET", "/api/yo")[1]["clientes"] if k["slug"] == "jumbo"), None)
        paso("Jumbo tiene el módulo plan_medios", bool(jumbo) and [m["id"] for m in jumbo["modulos"]] == ["plan_medios", "cuadro_jumbo"], str([m["id"] for m in (jumbo or {}).get("modulos", [])]))
        paso("La configuración de la IA responde y no hay llave", c.pedir("GET", "/api/ia")[1].get("configurada") is False)
        paso("El backup está en 30 días", c.pedir("GET", "/api/plan-backup")[1]["dias"] == 30)
        st, r = c.pedir("POST", "/api/plan", archivo=("humo.xlsx", libro()))
        paso("Sube el Excel y lo limpia", st == 200 and [p["tipo"] for p in r["piezas"]] == ["spot", "digital", "mail"] and r["descartadas"] == 3, f"{st}")
        pid = r["id"]
        paso("El archivo no es un Excel: se rechaza", c.pedir("POST", "/api/plan", archivo=("falso.xlsx", b"hola"))[0] == 422)
        paso("Genera los copys (de muestra, sin llave)", c.pedir("POST", f"/api/plan/{pid}/generar", {})[0] == 200)
        for _ in range(60):
            e = c.pedir("GET", f"/api/plan/{pid}/estado")[1]
            if e["estado"] in ("listo", "error"):
                break
            time.sleep(0.5)
        paso("La redacción termina bien", e["estado"] == "listo", e["estado"])
        d = c.pedir("GET", f"/api/plan/{pid}")[1]
        paso("Todas las piezas con copy son de muestra", all(p["origen"] == "muestra" for p in d["piezas"]))
        for p in d["piezas"]:
            if p["wireframe"]:
                st, png = c.pedir("GET", f"/api/plan/{pid}/piezas/{p['id']}/wireframe.png", crudo=True)
                paso(f"Wireframe {p['tipo']}", st == 200 and png[:8] == b"\x89PNG\r\n\x1a\n", f"{len(png) // 1024} KB")
        spot = next(p for p in d["piezas"] if p["tipo"] == "spot")
        st, w = c.pedir("GET", f"/api/plan/{pid}/piezas/{spot['id']}/word", crudo=True)
        paso("Word del spot", st == 200 and "CLIENTE:" in zipfile.ZipFile(io.BytesIO(w)).read("word/document.xml").decode(), f"{len(w)} bytes")
        paso("Arma el Excel", c.pedir("POST", f"/api/plan/{pid}/exportar", {})[0] == 200)
        st, x = c.pedir("GET", f"/api/plan/{pid}/excel", crudo=True)
        wb = openpyxl.load_workbook(io.BytesIO(x))
        paso("Excel de salida", st == 200 and wb.sheetnames[0] == "Plan Jumbo" and "Limpieza" in wb.sheetnames and len(wb["Plan Jumbo"]._images) == 2, ", ".join(wb.sheetnames))
        paso("Sin check no hay PPT", c.pedir("GET", f"/api/plan/{pid}/ppt")[0] == 409)
        paso("Da el check", c.pedir("POST", f"/api/plan/{pid}/aprobar", {})[0] == 200)
        st, datos = c.pedir("GET", f"/api/plan/{pid}/ppt", crudo=True)
        from pptx import Presentation
        prs = Presentation(io.BytesIO(datos)) if st == 200 else None
        paso("PPT del plan", st == 200 and len(prs.slides) >= 8, f"{len(prs.slides) if prs else 0} láminas, {len(datos or b'')//1024} KB")
        st, lista = c.pedir("GET", "/api/plan?cliente=tarjeta")
        paso("La lista de PPT de Tarjeta responde y no mezcla los planes de Jumbo", st == 200 and lista == [], f"{st}")
        paso("Armar una PPT de Tarjeta con una generación que no existe: 404", c.pedir("POST", "/api/plan/tarjeta", {"campana_id": 99999})[0] == 404)
        paso("Backup: nada que mover en un plan nuevo", c.pedir("POST", "/api/plan-backup/ejecutar", {})[1].get("planes") == 0)
        easy(c, cuadro(c, pid))
        compaginada(c)
        mailing(c)
        metro(c, pid)
        print("\nTodo bien.")
    finally:
        proc.terminate()
        try:
            proc.wait(10)
        except subprocess.TimeoutExpired:
            proc.kill()
        shutil.rmtree(tmp, ignore_errors=True)


if __name__ == "__main__":
    main()
