"""Toma capturas REALES de la plataforma (para la presentación y los manuales).
Levanta una instancia limpia con el caso 01, recorre cada pantalla con el rol que corresponde y guarda PNG en alta resolución.
Uso: .venv/bin/python tools/capturas_plataforma.py <carpeta_demo_temporal> <carpeta_salida>
Requiere Google Chrome y `pip install playwright` (usa el Chrome instalado; no descarga navegadores)."""
import os
import shutil
import subprocess
import sys
import time
import urllib.request
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
demo = Path(sys.argv[1]).resolve()
salida = Path(sys.argv[2]).resolve()
CASO = RAIZ / "samples" / "caso-01-octavilla-18-20-sept"
PUERTO = 8773
URL = f"http://127.0.0.1:{PUERTO}"
shutil.rmtree(demo, ignore_errors=True)
salida.mkdir(parents=True, exist_ok=True)
py = sys.executable

print("sembrando…")
subprocess.run([py, str(RAIZ / "tools" / "sembrar_demo.py"), str(demo)], check=True, cwd=RAIZ, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
cred = dict(l.split(": ", 1) for l in (demo / "DEMO-CREDENCIALES.txt").read_text().splitlines())

env = {**os.environ, "TARJETA_DATA": str(demo), "TARJETA_PUERTO": str(PUERTO)}
srv = subprocess.Popen([py, "-m", "backend.main"], cwd=RAIZ, env=env, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
try:
    for _ in range(60):
        try:
            urllib.request.urlopen(URL, timeout=1)
            break
        except Exception:
            time.sleep(0.5)
    from playwright.sync_api import sync_playwright

    with sync_playwright() as p:
        nav = p.chromium.launch(channel="chrome", headless=True)

        def contexto():
            return nav.new_context(viewport={"width": 1440, "height": 900}, device_scale_factor=2, accept_downloads=True, locale="es-CO")

        def entrar(pg, usuario):
            pg.goto(URL)
            pg.fill("#u", usuario)
            pg.fill("#c", cred[usuario])
            pg.click("#b")
            pg.wait_for_selector(".side")

        def foto(pg, nombre, completa=False):
            time.sleep(0.8)  # que terminen las animaciones
            pg.evaluate("document.querySelectorAll('.toast').forEach(t => t.remove())")
            if completa:
                alto = pg.evaluate("document.documentElement.scrollHeight")
                pg.set_viewport_size({"width": 1440, "height": max(900, alto)})
                time.sleep(0.4)
            pg.screenshot(path=str(salida / f"{nombre}.png"))
            if completa:
                pg.set_viewport_size({"width": 1440, "height": 900})
            print("  ", nombre)

        def excel_a_imagen(ruta_xlsx, nombre, filas=10):
            """Dibuja el archivo descargado (datos reales y capturas incrustadas) para fotografiarlo."""
            import base64
            import openpyxl
            wb = openpyxl.load_workbook(ruta_xlsx)
            ws = wb.worksheets[0]
            imgs = {im.anchor._from.row + 1: base64.b64encode(im._data()).decode() for im in ws._images}
            cols = [c.value for c in ws[1]]
            ancho = {"captura": 120, "producto": 280, "nomenclatura": 150, "descripcion_folleto": 330, "legales": 150, "nota_diferencia": 140}
            filas_html = ""
            for r in range(2, min(ws.max_row, filas + 1) + 1):
                tds = ""
                for j, col in enumerate(cols, 1):
                    v = ws.cell(row=r, column=j).value
                    if col == "captura":
                        tds += f'<td><img src="data:image/png;base64,{imgs.get(r, "")}" style="height:58px;display:block"></td>'
                    else:
                        tds += f'<td class="{"n" if isinstance(v, (int, float)) else ""}">{"" if v is None else v}</td>'
                filas_html += f"<tr>{tds}</tr>"
            ths = "".join(f'<th style="min-width:{ancho.get(c, 70)}px">{c}</th>' for c in cols)
            html = f"""<html><head><style>
              body{{margin:0;font-family:Arial,Helvetica,sans-serif;font-size:13px;background:#fff}}
              .bar{{background:#f3f3f3;border-bottom:1px solid #c7c7c7;padding:8px 14px;font-size:12px;color:#4d4d4d}}
              table{{border-collapse:collapse}} th{{background:#0A0A0A;color:#fff;text-align:left;padding:9px 10px;font-size:12px}}
              td{{border-bottom:1px solid #c7c7c7;border-right:1px solid #e4e4e4;padding:6px 10px;vertical-align:middle}} td.n{{text-align:right}}
            </style></head><body><div class="bar">{Path(ruta_xlsx).name} · hoja «{ws.title}»</div><table><tr>{ths}</tr>{filas_html}</table></body></html>"""
            c = contexto(); q = c.new_page(); q.set_viewport_size({"width": 1700 if len(cols) > 16 else 1500, "height": 700})
            q.set_content(html); time.sleep(0.5)
            alto = q.evaluate("document.documentElement.scrollHeight")
            q.set_viewport_size({"width": 1700 if len(cols) > 16 else 1500, "height": alto})
            q.screenshot(path=str(salida / f"{nombre}.png")); c.close()
            print("  ", nombre)

        def generar(pg, cadena, capturar):
            """Recorre el flujo completo de una cadena. Devuelve la ruta del Excel descargado."""
            pg.goto(URL); pg.wait_for_selector(".cadena")
            if capturar:
                foto(pg, "02-inicio")
            pg.click(f'.cadena[data-c="{cadena}"]'); pg.wait_for_selector("#z-cap")
            if capturar:
                foto(pg, "03-preparar-vacio")
            pg.set_input_files("#z-cap input", [str(f) for f in sorted((CASO / "capturas").glob(f"{cadena}-*.png"))])
            pg.wait_for_selector(".thumbs img")
            pg.set_input_files("#z-zip input", [str(next((CASO / "pdf").glob(f"{cadena.capitalize()}*.zip")))])
            pg.wait_for_selector(".bloque .tag.ok >> text=8 páginas", timeout=60000)
            pg.click(".item[data-m]"); pg.wait_for_selector(".sel-matriz")
            if capturar:
                foto(pg, "04-preparar-listo", completa=True)
            pg.click("#gen")
            if capturar:
                time.sleep(7); foto(pg, "05-progreso")
            pg.wait_for_selector("#si, #desc", timeout=180000)
            if pg.locator("#si").count():
                if capturar:
                    foto(pg, "06-verificar")
                    pg.click("#otra"); foto(pg, "07-verificar-otra", completa=True)
                for _ in range(14):
                    if pg.locator("#desc").count():
                        break
                    if pg.locator("#si").count():
                        pg.click("#si"); time.sleep(0.9)
            pg.wait_for_selector("#desc")
            if capturar:
                foto(pg, "08-listo")
            with pg.expect_download() as d:
                pg.click("#desc")
            x = salida / f"matriz-{cadena}.xlsx"
            d.value.save_as(str(x))
            return x

        # --- sin sesión
        c = contexto(); pg = c.new_page(); pg.goto(URL); pg.wait_for_selector("#u"); foto(pg, "01-login"); c.close()

        # --- Tarjeta
        c = contexto(); pg = c.new_page(); entrar(pg, "ana")
        xj = generar(pg, "jumbo", True)
        excel_a_imagen(xj, "16-excel-jumbo")
        xm = generar(pg, "metro", False)
        excel_a_imagen(xm, "17-excel-metro")
        pg.goto(URL); pg.wait_for_selector(".cadena"); foto(pg, "09-inicio-historial", completa=True)
        c.close()

        # --- Catalogos
        c = contexto(); pg = c.new_page(); entrar(pg, "carla")
        pg.wait_for_selector("#z-m"); foto(pg, "10-matrices", completa=True)
        pg.set_input_files("#z-m input", str(next((CASO / "matrices").glob("Metro*.xlsx"))))
        pg.wait_for_selector("#pub"); foto(pg, "11-matrices-subir", completa=True)
        pg.click("[data-ed]"); foto(pg, "12-matrices-editar")
        c.close()

        # --- Administrador
        c = contexto(); pg = c.new_page(); entrar(pg, "admin")
        pg.goto(URL + "/#/usuarios"); pg.wait_for_selector("#crear"); foto(pg, "13-usuarios", completa=True)
        pg.goto(URL + "/#/actividad"); pg.wait_for_selector("#tabla tr >> nth=3"); foto(pg, "14-actividad")
        pg.goto(URL + "/#/configuracion"); pg.wait_for_selector("#gcols"); foto(pg, "15-configuracion", completa=True)
        pg.goto(URL + "/#/reportes"); pg.wait_for_selector(".kpis5"); foto(pg, "18-reportes", completa=True)
        pg.goto(URL + "/#/historial"); pg.wait_for_selector("table.t"); foto(pg, "19-historial")
        c.close()
        nav.close()
finally:
    srv.terminate()
print("listo ->", salida)
