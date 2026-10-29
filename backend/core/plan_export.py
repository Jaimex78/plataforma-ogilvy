"""Excel de entrega del plan de medios (Jumbo o Metro: el nombre y el color son los de la marca del plan).

Hoja «Plan <marca>»: todas las hojas del cliente, solo la marca, una debajo de otra, con la columna Hoja al inicio y al final
Propuesta copy, Origen del copy y Wireframe (la imagen va dentro del Excel).
Hoja «Textos del mail»: asunto, preheader, portada y botón.
Hoja «Limpieza»: qué se quitó y qué se corrigió, para que nadie dude de lo que no está."""
from __future__ import annotations
import io
import math
import re
from pathlib import Path

from openpyxl import Workbook
from openpyxl.comments import Comment
from openpyxl.drawing.image import Image as XLImage
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter

from . import plan_excel as X, plan_ia as IA, plan_marca as PM, plan_wire as W

FONDO_COPY, FONDO_AVISO = "F1FAF4", "FFF1D6"
FINO = Side(style="thin", color="D5D8DD")
ANCHOS = {"legales": 50, "no": 5, "agrupado": 15, "seccion": 9, "codigo": 17, "desc_sistema": 36, "desc_folleto": 30, "marca": 14, "dimensiones": 26,
          "caracteristicas": 40, "obs_agencia": 30, "foto": 10, "unidades": 9, "vigencia": 17, "pvp_regular": 14, "pvp_oferta": 14,
          "pvp_tmc": 14, "garantia": 10}
ANCHO_COPY, ANCHO_WIRE = 58, 70


def norm_clave(t: str) -> str:
    return re.sub(r"\s+", "_", str(t).strip().lower())


def _poner(ws, fila: int, col: int, valor, **estilo):
    """Escribe una celda. Un texto que empiece por «=» se guarda como texto, nunca como fórmula."""
    c = ws.cell(row=fila, column=col)
    c.value = valor
    if isinstance(valor, str) and valor[:1] == "=":
        c.data_type = "s"
    for k, v in estilo.items():
        setattr(c, k, v)
    return c


def _lineas(texto, ancho_chars: float) -> int:
    if texto in (None, ""):
        return 1
    return sum(max(1, math.ceil(len(p) / max(1.0, ancho_chars * 1.05))) for p in str(texto).split("\n"))


def _titulo_pieza(p: dict) -> str:
    return W._nombre(p["dinamicas"][0]) or p["hoja"]


def construir(plan: dict, piezas: list[dict], destino: Path) -> Path:
    """piezas: [{hoja, tipo, dinamicas, copy, origen, avisos, diag, alternativas}] en el orden del archivo."""
    M = PM.de(plan.get("marca"))
    VERDE = M["color"]       # el color de la marca (se llama así desde que solo había Jumbo)
    GRUESO = Side(style="medium", color=VERDE)
    wb = Workbook()
    ws = wb.active
    ws.title = f"Plan {M['nombre']}"
    extras = list(dict.fromkeys(k for p in piezas for g in p["dinamicas"] for f in g for k in f.get("extras", {})))
    CAMPOS = list(X.CAMPOS)
    if plan.get("meta", {}).get("biblia") == "food":
        # La biblia de Food no trae productos ni precios: solo van las columnas que la biblia llena, con sus nombres.
        rotulos = {"agrupado": "Bandera", "desc_sistema": "Descripción de la dinámica", "no": "No."}
        CAMPOS = [(k, rotulos.get(k, lab)) for k, lab in X.CAMPOS
                  if any(f.get(k) not in (None, "") for p in piezas for g in p["dinamicas"] for f in g)]
    cols = [("Hoja", 13)] + [(lab, ANCHOS.get(k, 14)) for k, lab in CAMPOS] + [(e, ANCHOS.get(norm_clave(e), 20)) for e in extras] \
        + [("Propuesta copy", ANCHO_COPY), ("Origen del copy", 15), ("Wireframe", ANCHO_WIRE)]
    n_orig = 1 + len(CAMPOS) + len(extras)
    c_copy, c_orig, c_wire = n_orig + 1, n_orig + 2, n_orig + 3
    for j, (t, w) in enumerate(cols, 1):
        _poner(ws, 1, j, t, font=Font(bold=True, color="FFFFFF", name="Calibri"), fill=PatternFill("solid", fgColor=VERDE),
               alignment=Alignment(wrap_text=True, vertical="center"))
        ws.column_dimensions[get_column_letter(j)].width = w
    ws.row_dimensions[1].height = 34
    ws.freeze_panes = "D2"

    fila = 2
    hoja_previa = None
    for p in piezas:
        tipo = p["tipo"]
        copy = p.get("copy") or {}
        n_bl = len(p["dinamicas"]) if tipo == "mail" else 0
        # imagen de la pieza
        img_bytes, img_w, img_h = None, 0, 0
        if tipo == "digital" and copy:
            img_bytes = W.digital_png(copy, p["dinamicas"][0], _titulo_pieza(p), p.get("diag", 0))
            vista_w = 640
        elif tipo == "social" and copy:
            img_bytes = W.social_png(copy, p["dinamicas"][0], _titulo_pieza(p))
            vista_w = 330            # los tres formatos en una imagen alta: en una sola fila de Excel (máx. 409 pt) cabe a este ancho
        elif tipo == "whatsapp" and copy:
            img_bytes = W.whatsapp_png(copy, p["dinamicas"][0], _titulo_pieza(p))
            vista_w = 560
        elif tipo == "mail" and copy:
            img_bytes = W.mail_png(copy, p["dinamicas"], f"Mail · {p['hoja']}", p.get("diag", 0))
            vista_w = 470
        if img_bytes:
            from PIL import Image
            with Image.open(io.BytesIO(img_bytes)) as im:
                iw, ih = im.size
            img_w, img_h = vista_w, round(vista_w * ih / iw)       # píxeles en pantalla
        primera_fila_pieza = fila
        filas_pieza = []
        for gi, g in enumerate(p["dinamicas"], 1):
            ini = fila
            for f in g:
                _poner(ws, fila, 1, p["hoja"], font=Font(bold=True))
                for j, (k, _) in enumerate(CAMPOS, 2):
                    v = f.get(k)
                    if k in X.PRECIOS and v:
                        _poner(ws, fila, j, v, number_format='"$"#,##0')
                    else:
                        _poner(ws, fila, j, v if v not in (None, "") else None)
                for e_i, e in enumerate(extras):
                    _poner(ws, fila, 2 + len(CAMPOS) + e_i, f.get("extras", {}).get(e))
                fila += 1
            fin = fila - 1
            filas_pieza.append((ini, fin, g))
            # copy de esta dinámica (spot, cuña, digital: una por pieza; mail: una por bloque)
            if tipo in ("spot", "cuna", "digital", "social", "whatsapp"):
                txt = IA.resumen_texto(tipo, copy)
            elif tipo == "mail":
                txt = IA.resumen_bloque(copy, gi)
                if not txt and copy and not g[0]["llamado"]:
                    txt = "Sin gancho propuesto: el bloque usa la ficha del Excel (precios, características, unidades y garantía)."
            else:
                txt = ""
            if txt or tipo in X.CON_COPY:
                _poner(ws, ini, c_copy, txt or None, fill=PatternFill("solid", fgColor=FONDO_COPY))
                for r in range(ini + 1, fin + 1):
                    ws.cell(row=r, column=c_copy).fill = PatternFill("solid", fgColor=FONDO_COPY)
                if fin > ini:
                    ws.merge_cells(start_row=ini, start_column=c_copy, end_row=fin, end_column=c_copy)
                    ws.merge_cells(start_row=ini, start_column=c_orig, end_row=fin, end_column=c_orig)
            if tipo in X.CON_COPY:
                etiqueta = {"ia": "IA", "muestra": "Muestra (sin IA)", "editado": "Editado a mano"}.get(p.get("origen"), "")
                _poner(ws, ini, c_orig, etiqueta or None)
                if p.get("origen") == "muestra":
                    ws.cell(row=ini, column=c_orig).comment = Comment("Copy de muestra armado con plantillas, sin IA. Hay que redactarlo o regenerarlo con la llave de OpenAI.", "Plataforma")
                if p.get("avisos") and txt:
                    ws.cell(row=ini, column=c_copy).fill = PatternFill("solid", fgColor=FONDO_AVISO)
                    ws.cell(row=ini, column=c_copy).comment = Comment("Revisar:\n" + "\n".join(p["avisos"]), "Plataforma")
        ultima_fila_pieza = fila - 1
        # alturas de fila
        for ini, fin, g in filas_pieza:
            for r in range(ini, fin + 1):
                altura = 18
                for j in range(2, 2 + len(CAMPOS) + len(extras)):
                    v = ws.cell(row=r, column=j).value
                    if isinstance(v, str):
                        altura = max(altura, _lineas(v, ws.column_dimensions[get_column_letter(j)].width) * 14.5 + 4)
                ws.row_dimensions[r].height = min(altura, 300)
            txt = ws.cell(row=ini, column=c_copy).value
            if txt:
                necesaria = _lineas(txt, ANCHO_COPY) * 14.5 + 6
                actual = sum(ws.row_dimensions[r].height for r in range(ini, fin + 1))
                if necesaria > actual:
                    extra = (necesaria - actual) / (fin - ini + 1)
                    for r in range(ini, fin + 1):
                        ws.row_dimensions[r].height += extra
        for r in range(primera_fila_pieza, ultima_fila_pieza + 1):
            ws.row_dimensions[r].height = min(ws.row_dimensions[r].height or 18, 409)      # Excel no admite filas más altas
        # imagen
        if img_bytes:
            alto_pt = img_h * 0.75
            filas_img = range(primera_fila_pieza, ultima_fila_pieza + 1)
            actual = sum(ws.row_dimensions[r].height for r in filas_img)
            if actual < alto_pt + 8:
                extra = (alto_pt + 8 - actual) / len(filas_img)
                for r in filas_img:
                    ws.row_dimensions[r].height = min(ws.row_dimensions[r].height + extra, 409)
            if ultima_fila_pieza > primera_fila_pieza:
                ws.merge_cells(start_row=primera_fila_pieza, start_column=c_wire, end_row=ultima_fila_pieza, end_column=c_wire)
            xl = XLImage(io.BytesIO(img_bytes))
            xl.width, xl.height = img_w, img_h
            ws.add_image(xl, f"{get_column_letter(c_wire)}{primera_fila_pieza}")
        elif tipo in X.CON_COPY:
            pass
        # separación entre hojas
        if hoja_previa is not None and p["hoja"] != hoja_previa:
            for j in range(1, len(cols) + 1):
                ws.cell(row=primera_fila_pieza, column=j).border = Border(top=GRUESO)
        hoja_previa = p["hoja"]
    # estilo común
    for row in ws.iter_rows(min_row=2, max_row=max(fila - 1, 2)):
        for c in row:
            c.alignment = Alignment(wrap_text=True, vertical="top")
    ws.auto_filter.ref = f"A1:{get_column_letter(len(cols))}{max(fila - 1, 1)}"

    # ---- textos del mail
    for p in piezas:
        if p["tipo"] == "mail" and p.get("copy"):
            w2 = wb.create_sheet("Textos del mail")
            for j, t in enumerate(("Campo", "Texto"), 1):
                _poner(w2, 1, j, t, font=Font(bold=True, color="FFFFFF"), fill=PatternFill("solid", fgColor=VERDE))
            for i, (k, lab) in enumerate((("asunto", "Asunto"), ("preheader", "Preheader"), ("hero_titular", "Titular de portada"),
                                          ("hero_apoyo", "Apoyo de portada"), ("cta", "Texto del botón")), 2):
                _poner(w2, i, 1, lab, font=Font(bold=True), alignment=Alignment(vertical="top"))
                _poner(w2, i, 2, p["copy"].get(k) or None, alignment=Alignment(wrap_text=True, vertical="top"))
            w2.column_dimensions["A"].width, w2.column_dimensions["B"].width = 22, 90
            break

    # ---- opciones de copy (solo si alguna pieza tiene más de una)
    con_opciones = [p for p in piezas if len(p.get("alternativas") or []) > 1]
    if con_opciones:
        w4 = wb.create_sheet("Opciones de copy")
        for j, t in enumerate(("Hoja", "Pieza", "Opción", "Texto", "En el plan"), 1):
            _poner(w4, 1, j, t, font=Font(bold=True, color="FFFFFF"), fill=PatternFill("solid", fgColor=VERDE))
        f4 = 2
        for p in con_opciones:
            n_bl = len(p["dinamicas"]) if p["tipo"] == "mail" else 0
            for i, a in enumerate(p["alternativas"]):
                txt = "\n\n".join(f"{c['etiqueta']}: {a['copy'].get(c['clave'], '')}" for c in IA.campos_de(p["tipo"], n_bl) if a["copy"].get(c["clave"]))
                _poner(w4, f4, 1, p["hoja"], font=Font(bold=True), alignment=Alignment(vertical="top"))
                _poner(w4, f4, 2, f"{X.TIPOS.get(p['tipo'], p['tipo'])} · {_titulo_pieza(p)}", alignment=Alignment(wrap_text=True, vertical="top"))
                _poner(w4, f4, 3, f"Opción {i + 1}", alignment=Alignment(vertical="top"))
                _poner(w4, f4, 4, txt, alignment=Alignment(wrap_text=True, vertical="top"))
                _poner(w4, f4, 5, "Elegida" if i == p.get("slot", 0) else None, font=Font(bold=True, color=VERDE), alignment=Alignment(vertical="top"))
                w4.row_dimensions[f4].height = min(max(18, _lineas(txt, 80) * 14.5 + 6), 400)
                f4 += 1
        for col, w in zip("ABCDE", (14, 36, 11, 80, 11)):
            w4.column_dimensions[col].width = w
        w4.freeze_panes = "A2"

    # ---- limpieza
    w3 = wb.create_sheet("Limpieza")
    meta = plan.get("meta", {})
    r = 1
    _poner(w3, r, 1, "Resumen por hoja", font=Font(bold=True, size=13))
    r += 1
    for j, t in enumerate(("Hoja", "Tipo", "Filas en el archivo", f"Filas de {M['nombre']}", "Quitadas"), 1):
        _poner(w3, r, j, t, font=Font(bold=True, color="FFFFFF"), fill=PatternFill("solid", fgColor=VERDE))
    for h in meta.get("hojas", []):
        r += 1
        for j, v in enumerate((h["nombre"], X.TIPOS.get(h["tipo"], h["tipo"]), h["total"], h["jumbo"], h["total"] - h["jumbo"]), 1):
            _poner(w3, r, j, v)
    if meta.get("ignoradas"):
        r += 2
        _poner(w3, r, 1, "Hojas sin la tabla del plan (no se leyeron): " + ", ".join(meta["ignoradas"]))
    if meta.get("avisos"):
        r += 2
        _poner(w3, r, 1, "Avisos", font=Font(bold=True, size=13))
        for a in meta["avisos"]:
            r += 1
            _poner(w3, r, 1, a)
    if meta.get("descartadas"):
        r += 2
        _poner(w3, r, 1, f"Filas que no son de {M['nombre']} (no están en la hoja Plan {M['nombre']})", font=Font(bold=True, size=13))
        r += 1
        for j, t in enumerate(("Hoja", "Agrupado", "Detalle"), 1):
            _poner(w3, r, j, t, font=Font(bold=True, color="FFFFFF"), fill=PatternFill("solid", fgColor=VERDE))
        for d in meta["descartadas"]:
            r += 1
            for j, v in enumerate((d["hoja"], d["agrupado"], d["detalle"]), 1):
                _poner(w3, r, j, v)
    for col, w in zip("ABCDE", (22, 26, 52, 16, 12)):
        w3.column_dimensions[col].width = w

    destino.parent.mkdir(parents=True, exist_ok=True)
    wb.save(destino)
    return destino


def nombre_descarga(nombre_origen: str, marca: str = PM.DEFECTO) -> str:
    base = re.sub(r"\.xlsx?m?$", "", nombre_origen, flags=re.I)
    base = re.sub(r"[^\w\- ]+", "", base, flags=re.U).strip() or "plan"
    return f"Plan {PM.de(marca)['nombre']} - {base[:60]}.xlsx"
