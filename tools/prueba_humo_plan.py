"""Prueba de humo del plan de medios de Jumbo y de Metro, para verificar un despliegue.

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


def cuadro(c, pid_plan: int):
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
    paso("El cuadro no arma Excel: se entrega en PPT", c.pedir("POST", f"/api/plan/{cid}/exportar", {})[0] == 404)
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
        cuadro(c, pid)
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
