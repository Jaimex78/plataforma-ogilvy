"""Lectura y limpieza del Excel de plan de medios que manda el cliente (Jumbo o Metro).

El archivo trae una hoja por canal (Comercial, Cuña, Digital, Mail FDS, SMS...) con la misma estructura de
columnas y mezcla filas de Jumbo, Metro y otras marcas. Aquí se hace lo primero del proceso:
  1. detectar la fila de encabezados de cada hoja y sus columnas por el texto (no por la letra);
  2. quedarse solo con las filas de la marca del plan (Jumbo o Metro, ver plan_marca);
  3. pegar las filas de apoyo (la barra de sonido de un TV, los colores de un celular) a su dinámica;
  4. normalizar precios y fechas;
  5. agrupar en piezas: lo que se redacta y se dibuja (un spot, una cuña, una dinámica digital, un mail).
No toca el copy: eso lo hace plan_ia."""
from __future__ import annotations
import re
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

import openpyxl

from . import plan_cm as CM, plan_marca as PM
from .excel_ligero import abrir as abrir_libro
from .texto import norm

# Campos de una fila, en el orden en que salen en el Excel de entrega: (clave, encabezado de salida).
CAMPOS = [
    ("no", "No."), ("agrupado", "Agrupado"), ("seccion", "Sección"), ("codigo", "Código EAN/SAP"),
    ("desc_sistema", "Descripción EAN/SAP Sistema"), ("desc_folleto", "Descripción Folleto"), ("marca", "Logo Marca"),
    ("dimensiones", "Dimensiones del producto (Alto, Ancho, Profundidad) / Bullets"),
    ("caracteristicas", "Observaciones / Características"), ("obs_agencia", "Observaciones para agencia"),
    ("foto", "Foto"), ("unidades", "Unid. Disp."), ("vigencia", "Vigencia"),
    ("pvp_regular", "PVP Regular"), ("pvp_oferta", "PVP Oferta"), ("pvp_tmc", "PVP TMC"), ("garantia", "Garantía"),
]
PRECIOS = ("pvp_regular", "pvp_oferta", "pvp_tmc")

# Cómo se reconoce cada columna por su encabezado (ya sin tildes ni mayúsculas). El orden importa:
# lo más específico primero.
_ENCABEZADOS = [
    ("obs_agencia", r"observaciones? para agencia"),
    ("caracteristicas", r"observaciones?\s*/|caracteristicas"),
    ("desc_folleto", r"descripcion folleto"),
    ("desc_sistema", r"descripcion (ean|sistema)|descripcion$"),
    ("dimensiones", r"dimensiones|bullets"),
    ("marca", r"logo|^marca"),
    ("codigo", r"codigo|ean"),
    ("seccion", r"seccion"),
    ("agrupado", r"agrupado"),
    ("no", r"^no\.?$|^n[o°º]\.?$|^numero"),
    ("foto", r"^foto"),
    ("unidades", r"unid"),
    ("vigencia", r"vigencia"),
    ("pvp_regular", r"pvp regular"),
    ("pvp_oferta", r"pvp oferta"),
    ("pvp_tmc", r"pvp tmc"),
    ("garantia", r"garantia"),
]

TIPOS = {
    "spot": "Spot de TV", "cuna": "Cuña de radio", "digital": "Digital", "mail": "Mail",
    "sms": "SMS", "whatsapp": "WhatsApp", "radio_digital": "Radio digital", "otro": "Otro (solo limpiar)",
    # las dinámicas digitales de Metro: Video post, Story/Reel e In feed con su storyboard (ver plan_ppt_metro)
    "social": "Redes sociales",
    # las piezas de Tarjeta Cencosud (plan_tarjeta): no son hojas de un Excel, salen de las generaciones
    "tarjeta": "Dinámica", "tarjeta_portada": "Portada",
    # los formatos del cuadro de materiales (plan_cm): cada fila de su Excel es una pieza
    **CM.TIPOS,
}
# Los tipos para los que la plataforma propone copy.
CON_COPY = ("spot", "cuna", "digital", "social", "whatsapp", "mail", "tarjeta", "tarjeta_portada", *CM.TIPOS)


def _t(v) -> str:
    """Texto limpio de una celda: sin saltos raros ni espacios dobles."""
    if v is None:
        return ""
    if isinstance(v, float) and v.is_integer():
        v = int(v)
    s = str(v).replace("\xa0", " ").replace("\r", "")
    s = re.sub(r"[ \t]+", " ", s)
    s = re.sub(r"\n\s*\n+", "\n", s)
    return s.strip()


def detectar_tipo(nombre_hoja: str, etiquetas: list[str] | None = None) -> str:
    """Tipo de canal por el nombre de la hoja; si no dice nada, por las etiquetas de sus filas ('Spot Jumbo')."""
    for texto in [nombre_hoja] + list(etiquetas or [])[:3]:
        n = norm(texto)
        if "radio" in n and "digital" in n:
            return "radio_digital"
        if re.search(r"\bcu[nñ]a|\bcuna", n):
            return "cuna"
        if "whats" in n or "wapp" in n:
            return "whatsapp"
        if re.search(r"\bsms\b", n):
            return "sms"
        if re.search(r"mail|correo|emailing|\bfds\b", n):
            return "mail"
        if "digital" in n:
            return "digital"
        if re.search(r"comercial|spot|\btv\b|televis", n):
            return "spot"
    return "otro"


# ---------------------------------------------------------------------------- precios
def precio(v) -> tuple[int | None, str]:
    """Convierte lo que venga en una celda de precio a pesos enteros.
    Devuelve (valor, aviso). El cliente mezcla '$ 2.099.900', 849.9 (en miles) y 2199899.9999999995."""
    if v is None or (isinstance(v, str) and not v.strip()):
        return None, ""
    if isinstance(v, str):
        s = v.replace("$", "").replace(" ", "").replace("'", "")
        if re.fullmatch(r"\d{1,3}(\.\d{3})+(,\d+)?", s):          # 2.099.900 o 2.099.900,50
            s = s.replace(".", "").replace(",", ".")
        elif re.fullmatch(r"\d{1,3}(,\d{3})+(\.\d+)?", s):        # 2,099,900
            s = s.replace(",", "")
        else:
            s = s.replace(",", ".")
        try:
            v = float(s)
        except ValueError:
            return None, f"No pude leer el precio «{_t(v)}»."
    if isinstance(v, bool) or not isinstance(v, (int, float)):
        return None, ""
    if v <= 0:
        return None, ""
    if v < 10000:   # 849.9 quiere decir $849.900: el cliente lo escribe en miles
        return round(v * 1000), f"El precio {v:g} lo leí como ${round(v * 1000):,} (venía en miles).".replace(",", ".")
    return round(v), ""


def pesos(v: int | None, apostrofe=True) -> str:
    """$2'079.900 (como lo escribe Jumbo en sus piezas) o $779.900."""
    if not v:
        return ""
    v = int(v)
    if apostrofe and v >= 1_000_000:
        return f"${v // 1_000_000}'{(v % 1_000_000) // 1000:03d}.{v % 1000:03d}"
    return "$" + f"{v:,}".replace(",", ".")


def vigencia_corta(v: str) -> str:
    """'08 AL 14 DE OCTUBRE ' -> 'del 8 al 14 de octubre' (para locución y texto corrido)."""
    s = _t(v).lower()
    if not s:
        return ""
    s = re.sub(r"\b0(\d)\b", r"\1", s)
    return s if re.match(r"(del|desde|hasta)\b", s) else "del " + s


def vigencia_franja(v: str) -> str:
    """'08 AL 14 DE OCTUBRE' -> 'VÁLIDO DEL 08 AL 14 DE OCTUBRE' (franja de las piezas)."""
    s = _t(v).upper()
    if not s:
        return ""
    return "VÁLIDO " + (s if re.match(r"(DEL|DESDE|HASTA)\b", s) else "DEL " + s)


# ---------------------------------------------------------------------------- lectura de hojas
def _columnas(fila) -> dict[str, int]:
    """Encabezado -> {campo: índice}. Vacío si la fila no parece encabezado."""
    cols: dict[str, int] = {}
    for i, c in enumerate(fila):
        n = re.sub(r"\s+", " ", norm(c)).strip()
        if not n:
            continue
        for campo, pat in _ENCABEZADOS:
            if campo not in cols and re.search(pat, n):
                cols[campo] = i
                break
    return cols


def _es_instrucciones(ws) -> bool:
    """La hoja «Instrucciones» de las plantillas de la plataforma explica cómo llenarlas: no es parte del plan y no se avisa de ella."""
    return norm(ws.title).strip() == "instrucciones"


def _oculta(ws, r_idx: int) -> bool:
    """La fila está oculta en el Excel (a mano o por un filtro). Quien arma el archivo oculta lo que no debe tomarse: no se lee ni se muestra."""
    d = ws.row_dimensions.get(r_idx)
    return bool(d and d.hidden)


def _aviso_ocultas(ws, n: int) -> str:
    return f"«{ws.title}»: no tomé {n} fila{'s' if n != 1 else ''} porque {'están ocultas' if n != 1 else 'está oculta'} en el Excel del cliente."


def _buscar_encabezado(ws) -> tuple[int, dict[str, int], list] | None:
    for r_idx, fila in enumerate(ws.iter_rows(min_row=1, max_row=40, values_only=True), 1):
        cols = _columnas(fila)
        if len(cols) >= 8 and "codigo" in cols and "vigencia" in cols:
            return r_idx, cols, list(fila)
    return None


def _es_numero_de_orden(v) -> bool:
    return v is not None and re.fullmatch(r"\d{1,3}(\.0)?", _t(v)) is not None


def _tiene_letras(v) -> bool:
    return re.search(r"[A-Za-zÁÉÍÓÚáéíóúñÑ]", _t(v)) is not None


def leer_hoja(ws) -> dict | None:
    """Filas de una hoja como dicts, con su etiqueta de marca. None si no es una hoja de plan."""
    enc = _buscar_encabezado(ws)
    if not enc:
        return None
    h_idx, cols, fila_enc = enc
    conocidas = set(cols.values())
    extras = {i: _t(c) for i, c in enumerate(fila_enc) if i not in conocidas and _t(c)}
    filas, ocultas = [], 0
    for r_idx, fila in enumerate(ws.iter_rows(min_row=h_idx + 1, values_only=True), h_idx + 1):
        get = lambda k: fila[cols[k]] if k in cols and cols[k] < len(fila) else None  # noqa: E731
        d = {k: get(k) for k, _ in CAMPOS}
        d["extras"] = {extras[i]: fila[i] for i in extras if i < len(fila) and fila[i] not in (None, "")}
        # Los rótulos "Agrupado" y "No." vienen cruzados en algunos archivos: se decide por el contenido
        # (la etiqueta es lo que tiene letras; el número de orden, lo que es un entero corto).
        vals = [_t(d["agrupado"]), _t(d["no"])]
        d["agrupado"] = next((v for v in vals if _tiene_letras(v)), "")
        d["no"] = next((v for v in vals if _es_numero_de_orden(v)), "").removesuffix(".0")
        # Una fila sin ningún dato de producto ni de precio es relleno del formato.
        util = any(_t(d[k]) for k in ("codigo", "desc_sistema", "desc_folleto", "marca", "dimensiones", "caracteristicas")) \
            or any(d[k] not in (None, "") for k in PRECIOS)
        if not util:
            continue
        if _oculta(ws, r_idx):
            ocultas += 1
            continue
        d["fila_origen"] = r_idx
        filas.append(d)
    return {"filas": filas, "ocultas": ocultas}


def _es_llamado(d: dict) -> bool:
    return norm(_t(d["codigo"])).strip() == "llamado"


def _normalizar_fila(d: dict, avisos: list[str], hoja: str):
    """Precios a pesos enteros, textos limpios y el tipo de dinámica (llamado o producto)."""
    for k, _ in CAMPOS:
        if k in PRECIOS:
            v, av = precio(d[k])
            d[k] = v
            if av:
                avisos.append(f"{hoja}, fila {d['fila_origen']}: {av}")
        elif k in ("no", "agrupado"):
            continue
        elif k == "unidades":
            t = _t(d[k])
            d[k] = int(float(t)) if re.fullmatch(r"\d+(\.0+)?", t) else t
        else:
            d[k] = _t(d[k])
    d["llamado"] = _es_llamado(d)
    if d["llamado"]:
        # En un llamado el texto de la dinámica viene en «Descripción sistema» y los EAN en «Descripción folleto».
        d["texto_llamado"] = d["desc_sistema"]
        d["eans"] = [e for e in re.split(r"[\s/;,]+", d["desc_folleto"]) if re.fullmatch(r"\d{6,}", e)]
    d["extras"] = {k: (_t(v) if isinstance(v, str) else v) for k, v in d["extras"].items()}


def agrupar_dinamicas(filas: list[dict]) -> list[list[dict]]:
    """Cada dinámica = una fila con número + las filas de apoyo que le siguen sin número."""
    grupos: list[list[dict]] = []
    for d in filas:
        if d["no"] or not grupos:
            grupos.append([d])
        else:
            d["agrupado"] = d["agrupado"] or grupos[-1][0]["agrupado"]
            d["apoyo"] = True
            grupos[-1].append(d)
    return grupos


def _es_de(marca: str, etiqueta: str) -> bool:
    return re.search(rf"\b{marca}\b", norm(etiqueta)) is not None


def limpiar(ruta: Path, marca: str = PM.DEFECTO) -> dict:
    """Lee el libro y devuelve las hojas ya filtradas a la marca (la clave «jumbo» de cada hoja es cuántas filas son de la marca,
    se llama así desde que solo había Jumbo y así quedó guardada en los planes):
    {hojas: [{nombre, tipo, tipo_detectado, total, jumbo, dinamicas: [[fila, ...], ...]}],
     descartadas: [{hoja, agrupado, detalle}], avisos: [...], ignoradas: [nombres de hojas sin tabla]}"""
    try:
        wb = abrir_libro(ruta)
    except Exception as e:  # archivo dañado, protegido o no es xlsx
        raise ValueError("No pude abrir el Excel. Guárdalo como .xlsx (Libro de Excel) y vuelve a subirlo.") from e
    hojas, descartadas, avisos, ignoradas = [], [], [], []
    for ws in wb.worksheets:
        if ws.sheet_state != "visible":
            avisos.append(f"La hoja «{ws.title}» está oculta en el Excel del cliente: no la incluí.")
            continue
        if _es_instrucciones(ws):
            continue
        leida = leer_hoja(ws)
        if leida is None:
            ignoradas.append(ws.title)
            continue
        filas = leida["filas"]
        if leida["ocultas"]:
            avisos.append(_aviso_ocultas(ws, leida["ocultas"]))
        etiquetas = [d["agrupado"] for d in filas if d["agrupado"]]
        # Encabezado de la hoja sin ninguna fila útil: se muestra vacía, no se pierde.
        # Filas de apoyo heredan la marca de la fila anterior antes de filtrar.
        previa = ""
        for d in filas:
            if not d["agrupado"] and not d["no"]:
                d["agrupado"] = previa
            previa = d["agrupado"] or previa
        for d in filas:
            _normalizar_fila(d, avisos, ws.title)
        sin_marca = not etiquetas
        if sin_marca and filas:
            avisos.append(f"{ws.title}: las filas no dicen de qué marca son; las conservé todas.")
        propias = [d for d in filas if sin_marca or _es_de(marca, d["agrupado"])]
        for d in filas:
            if d not in propias:
                descartadas.append({"hoja": ws.title, "agrupado": d["agrupado"],
                                    "detalle": (d["desc_sistema"] or d["desc_folleto"])[:90]})
        tipo = detectar_tipo(ws.title, etiquetas)
        hojas.append({"nombre": ws.title, "tipo": tipo, "tipo_detectado": tipo, "total": len(filas), "jumbo": len(propias),
                      "dinamicas": agrupar_dinamicas(propias)})
    if not hojas:
        raise ValueError("No encontré ninguna hoja con la tabla del plan (columnas Código, Vigencia, PVP...). ¿Es el archivo correcto?")
    return {"hojas": hojas, "descartadas": descartadas, "avisos": avisos, "ignoradas": ignoradas}


# ---------------------------------------------------------------------------- biblia de Food
# La biblia de Food no es una lista de productos: es el plan de dinámicas por descuento («40% TMC o 30% OMP en pollo»).
# Cada fila dice en qué medios va (MASIVOS, DIGITAL, DIRIGIDAS y «Propuesta Planificación», p. ej. «TV JUMBO // CUÑA METRO»).
BIBLIAS = {"electro": "Electro", "food": "Food", "mes": "Calendario del mes"}
_ENCABEZADOS_FOOD = [
    ("propuesta", r"propuesta planificacion"), ("foto_ubic", r"ubicacion de foto"), ("legales", r"^legales"),
    ("bandera", r"^bandera"), ("seccion", r"^seccion"), ("sector", r"^sector"), ("tipo", r"^tipo$"),
    ("desc", r"^descripcion$"), ("vigencia", r"vigencia"), ("masivos", r"^masivos"), ("digital", r"^digital$"), ("dirigidas", r"^(dirigidas|directos)"),
]
_CANALES_FOOD = ("spot", "cuna", "digital", "mail", "whatsapp", "sms", "radio_digital")
_MESES = {"ene": "enero", "feb": "febrero", "mar": "marzo", "abr": "abril", "may": "mayo", "jun": "junio", "jul": "julio",
          "ago": "agosto", "sep": "septiembre", "sept": "septiembre", "oct": "octubre", "nov": "noviembre", "dic": "diciembre"}


def _mes_largo(v: str) -> str:
    """'09 AL 12 OCT' -> '09 AL 12 OCTUBRE' (la locución dice el mes completo)."""
    return re.sub(r"\b(ene|feb|mar|abr|may|jun|jul|ago|sept?|oct|nov|dic)\b\.?", lambda m: _MESES[m.group(1).lower()].upper(), v, flags=re.I)


def _canal_de(token: str) -> str | None:
    n = norm(token)
    if not n.strip():
        return None
    if "radio" in n and "digital" in n:
        return "radio_digital"
    if re.search(r"cu[nñ]a|\bcuna|radio", n):
        return "cuna"
    if "whats" in n or "wapp" in n:
        return "whatsapp"
    if re.search(r"\bsms\b", n):
        return "sms"
    if re.search(r"mail|correo", n):
        return "mail"
    if "digital" in n:
        return "digital"
    if re.search(r"\btv\b|spot|comercial|televis", n):
        return "spot"
    return None


def _canales_de_fila(textos: list[str], marca: str = PM.DEFECTO) -> tuple[set, set]:
    """(canales de la marca, canales solo de la otra bandera) según lo que dicen las columnas de medios."""
    otra = PM.de(marca)["otra"]
    propias, otros = set(), set()
    for t in textos:
        for tok in re.split(r"//|\n|;", _t(t)):
            c = _canal_de(tok)
            if not c:
                continue
            n = norm(tok)
            (otros if (otra in n and marca not in n) else propias).add(c)
    return propias, otros


def _buscar_encabezado_food(ws):
    for r_idx, fila in enumerate(ws.iter_rows(min_row=1, max_row=40, values_only=True), 1):
        cols: dict[str, int] = {}
        for i, c in enumerate(fila):
            n = re.sub(r"\s+", " ", norm(c)).strip()
            for campo, pat in _ENCABEZADOS_FOOD:
                if n and campo not in cols and re.search(pat, n):
                    cols[campo] = i
                    break
        if {"bandera", "desc", "vigencia", "propuesta"} <= set(cols):
            return r_idx, cols
    return None


def limpiar_food(ruta: Path, marca: str = PM.DEFECTO) -> dict:
    """Misma salida que `limpiar`, para la biblia de Food. Una «hoja» por medio de la marca (TV, cuña, digital...), con una
    dinámica por fila. Cada dinámica se guarda como un llamado: su texto es la descripción del descuento."""
    try:
        wb = abrir_libro(ruta)
    except Exception as e:
        raise ValueError("No pude abrir el Excel. Guárdalo como .xlsx (Libro de Excel) y vuelve a subirlo.") from e
    nom, nom_otra = PM.de(marca)["nombre"], PM.MARCAS[PM.de(marca)["otra"]]["nombre"]
    por_canal: dict[str, list[list[dict]]] = {c: [] for c in _CANALES_FOOD}
    totales = {c: 0 for c in _CANALES_FOOD}
    descartadas, avisos, ignoradas, sin_medio = [], [], [], []
    leidas = False
    for ws in wb.worksheets:
        if ws.sheet_state != "visible":
            avisos.append(f"La hoja «{ws.title}» está oculta en el Excel del cliente: no la incluí.")
            continue
        if _es_instrucciones(ws):
            continue
        enc = _buscar_encabezado_food(ws)
        if not enc:
            ignoradas.append(ws.title)
            continue
        leidas = True
        h_idx, cols = enc
        ocultas = 0
        for r_idx, fila in enumerate(ws.iter_rows(min_row=h_idx + 1, values_only=True), h_idx + 1):
            get = lambda k: _t(fila[cols[k]]) if k in cols and cols[k] < len(fila) else ""  # noqa: E731
            desc = get("desc")
            if not desc:
                continue
            if _oculta(ws, r_idx):
                ocultas += 1
                continue
            bandera = get("bandera")
            # En Metro los medios los dicen las tres columnas del cliente (MASIVOS, DIGITAL y DIRECTOS); la «Propuesta Planificación» no cuenta.
            # En Jumbo sigue valiendo como antes.
            medios = [get(k) for k in ("masivos", "digital", "dirigidas")] + ([] if marca == "metro" else [get("propuesta")])
            propias, otros = _canales_de_fila(medios, marca)
            for c in otros | propias:
                totales[c] += 1
            if not _es_de(marca, bandera):
                descartadas.append({"hoja": ws.title, "agrupado": bandera, "detalle": desc[:90]})
                continue
            if not propias:
                solo_propuesta = marca == "metro" and not otros and _canales_de_fila([get("propuesta")], marca)[0]
                sin_medio.append(f"fila {r_idx} (solo en Propuesta Planificación)" if solo_propuesta else f"fila {r_idx}" if not otros else f"fila {r_idx} (solo {nom_otra})")
                if otros:
                    descartadas.append({"hoja": ws.title, "agrupado": f"Medios de {nom_otra}", "detalle": desc[:90]})
                continue
            extras = {"Sector": get("sector"), "Tipo": get("tipo"), "Propuesta Planificación": get("propuesta"),
                      "Legales": get("legales"), "Ubicación de foto": get("foto_ubic")}
            base = {k: "" for k, _ in CAMPOS}
            base.update({p: None for p in PRECIOS})
            base.update({"agrupado": bandera, "seccion": get("seccion"), "desc_sistema": desc, "vigencia": _mes_largo(get("vigencia")),
                         "llamado": True, "texto_llamado": desc, "eans": [], "fila_origen": r_idx, "biblia": "food",
                         "extras": {k: v for k, v in extras.items() if v}})
            for c in propias:
                d = dict(base)
                d["extras"] = dict(base["extras"])
                d["no"] = str(len(por_canal[c]) + 1)
                por_canal[c].append([d])
        if ocultas:
            avisos.append(_aviso_ocultas(ws, ocultas))
    if not leidas:
        raise ValueError("No encontré la tabla de la biblia de Food (columnas Bandera, Descripción, Fecha vigencia y Propuesta Planificación). ¿Es el archivo correcto?")
    if sin_medio:
        avisos.append(f"{len(sin_medio)} dinámica(s) no dicen en qué medio de {nom} van (columnas de medios vacías o solo de {nom_otra}): no generé piezas para ellas ({', '.join(sin_medio[:6])}{'…' if len(sin_medio) > 6 else ''}).")
    nombres = {"spot": "Food · TV", "cuna": "Food · Cuña", "digital": "Food · Digital", "mail": "Food · Mail", "whatsapp": "Food · WhatsApp",
               "sms": "Food · SMS", "radio_digital": "Food · Radio digital"}
    hojas = [{"nombre": nombres[c], "tipo": c, "tipo_detectado": c, "total": totales[c], "jumbo": len(por_canal[c]), "dinamicas": por_canal[c]}
             for c in _CANALES_FOOD if por_canal[c]]
    if not hojas:
        raise ValueError(f"En esta biblia de Food no hay dinámicas de {nom} con medio asignado (TV, cuña, digital...). Revisa las columnas de medios.")
    return {"hojas": hojas, "descartadas": descartadas, "avisos": avisos, "ignoradas": ignoradas}


# ---------------------------------------------------------------------------- calendario del mes (Metro)
# Metro manda un calendario con todo lo del mes: una hoja por mes y una fila por pieza. La columna MEDIO dice qué es y de qué marca
# («TV DIGITAL METRO SALE A PARTIR DEL JUEVES EN LA NOCHE (HASTA EL PROXIMO MIERCOLES EN METRO) PAGA POR METRO») y FECHA, el día que sale.
# Se toma lo que sale entre el día «desde» (por defecto, hoy) y el día «hasta» (si no se pone, hasta el final): quien sube el archivo
# elige las fechas, también las de un mes que ya pasó.
_ENCABEZADOS_MES = [
    ("fecha", r"^fecha$"), ("dia", r"^dia$"), ("medio", r"^medio"), ("desc", r"^descripcion"), ("duracion", r"^duracion"),
    ("vigencia", r"vigencia"), ("regular", r"precio regular"), ("directo", r"^directo"), ("tmc", r"^tmc"), ("puntos", r"precio puntos"),
    ("unidades", r"unidades"), ("legales", r"^legales"), ("foto_ubic", r"ubicacion de foto"), ("referencia", r"referencia comercial"),
]
_MES_NUM = {"enero": 1, "febrero": 2, "marzo": 3, "abril": 4, "mayo": 5, "junio": 6, "julio": 7, "agosto": 8,
            "septiembre": 9, "setiembre": 9, "octubre": 10, "noviembre": 11, "diciembre": 12}
_NOMBRE_MES = ["", "enero", "febrero", "marzo", "abril", "mayo", "junio", "julio", "agosto", "septiembre", "octubre", "noviembre", "diciembre"]
_CANAL_MES = {"spot": "TV nacional", "digital": "TV digital", "cuna": "Cuña digital", "whatsapp": "WhatsApp", "mail": "Mail", "sms": "SMS"}


class NoEsCalendario(ValueError):
    """El libro no tiene la tabla del calendario del mes (para distinguirlo de un calendario sin nada desde el día elegido)."""


def hoy_bogota() -> date:
    return datetime.now(timezone(timedelta(hours=-5))).date()       # Colombia no tiene horario de verano


def _fecha_larga(d: date) -> str:
    return f"{d.day} de {_NOMBRE_MES[d.month]}"


def _buscar_encabezado_mes(ws):
    for r_idx, fila in enumerate(ws.iter_rows(min_row=1, max_row=40, values_only=True), 1):
        cols: dict[str, int] = {}
        for i, c in enumerate(fila):
            n = re.sub(r"\s+", " ", norm(c)).strip()
            for campo, pat in _ENCABEZADOS_MES:
                if n and campo not in cols and re.search(pat, n):
                    cols[campo] = i
                    break
        if {"medio", "desc", "fecha"} <= set(cols):
            return r_idx, cols
    return None


def _mes_de_hoja(titulo: str, anio_defecto: int) -> tuple[int, int] | None:
    """'OCTUBRE 2026' -> (2026, 10). None si el nombre de la hoja no dice el mes."""
    n = norm(titulo)
    for nombre, num in _MES_NUM.items():
        if re.search(rf"\b{nombre}\b", n):
            a = re.search(r"\b(20\d\d)\b", n)
            return (int(a.group(1)) if a else anio_defecto), num
    return None


def _fecha_de_fila(v, anio: int, mes: int | None) -> date | None:
    """La columna FECHA trae el día (2, '2') o una fecha completa."""
    if isinstance(v, datetime):
        return v.date()
    if isinstance(v, date):
        return v
    m = re.fullmatch(r"(\d{1,2})(\.0+)?", _t(v))
    if not m or not mes:
        return None
    try:
        return date(anio, mes, int(m.group(1)))
    except ValueError:
        return None


def _canal_de_medio(cabeza: str) -> str | None:
    """Qué es una pieza por lo que dice MEDIO antes de «SALE A PARTIR DEL…» (ya sin tildes ni mayúsculas)."""
    if re.search(r"cu[nñ]a|\bcuna|radio", cabeza):
        return "cuna"
    if "whats" in cabeza or "wapp" in cabeza:
        return "whatsapp"
    if re.search(r"\bsms\b", cabeza):
        return "sms"
    if re.search(r"mail|correo", cabeza):
        return "mail"
    if "digital" in cabeza:
        return "digital"
    if re.search(r"\btv\b|televis|nacional|spot|comercial", cabeza):
        return "spot"
    return None


def _franja_de_medio(medio_norm: str) -> str:
    m = re.search(r"\ben la (noche|manana|tarde)\b", medio_norm)
    if m:
        return {"noche": "NOCHE", "manana": "MAÑANA", "tarde": "TARDE"}[m.group(1)]
    return "DÍA" if re.search(r"durante el dia|en el dia", medio_norm) else ""


def _salida_de_medio(medio: str) -> str:
    """Lo que dice MEDIO como lo escribe el equipo en el Word: sin «PAGA POR…» y sin el «EN METRO» de dentro del paréntesis."""
    s = re.sub(r"\s+", " ", medio).strip().upper()
    s = re.sub(r"\s*PAGA POR\b.*$", "", s)
    s = re.sub(r"\s+EN\s+(?:JUMBO\s+Y\s+)?METRO\s*\)", ")", s)
    s = re.sub(r"\(\s+", "(", s)
    s = re.sub(r"\s+\)", ")", s)
    if s.count(")") > s.count("("):          # el cliente a veces cierra un paréntesis que no abrió
        s = s.rstrip(") ")
    s = s.replace("NACIONALMETRO", "NACIONAL METRO").replace("NACIONALJUMBO", "NACIONAL JUMBO")
    for sin, con in (("PROXIMO", "PRÓXIMO"), ("MIERCOLES", "MIÉRCOLES"), ("SABADO", "SÁBADO")):
        s = s.replace(sin, con)
    return re.sub(r"\bDIA\b", "DÍA", s)


def _vigencia_celda(v) -> str:
    if isinstance(v, (datetime, date)):
        d = v.date() if isinstance(v, datetime) else v
        return f"{d.day} DE {_NOMBRE_MES[d.month].upper()}"
    return _mes_largo(_t(v))


def _precio_mes(v, avisos: list[str], donde: str) -> int | None:
    if isinstance(v, str) and re.fullmatch(r"\s*(n/?a|-+|no aplica)?\s*", v, flags=re.I):
        return None
    val, av = precio(v)
    if av:
        avisos.append(f"{donde}: {av}")
    return val


def limpiar_mes(ruta: Path, marca: str = PM.DEFECTO, desde: date | None = None, hasta: date | None = None) -> dict:
    """Misma salida que `limpiar`, para el calendario del mes. Una «hoja» por mes y medio (TV nacional, TV digital, cuña...), con una pieza
    por fila. Solo entra lo de la marca y lo que sale desde `desde` (hoy por defecto) hasta `hasta` (sin tope si no se da): los meses y los
    días fuera de ese rango quedan fuera."""
    try:
        wb = abrir_libro(ruta)
    except Exception as e:
        raise ValueError("No pude abrir el Excel. Guárdalo como .xlsx (Libro de Excel) y vuelve a subirlo.") from e
    desde = desde or hoy_bogota()
    if hasta and hasta < desde:
        raise ValueError(f"El día «hasta» ({_fecha_larga(hasta)}) no puede ser antes del día «desde» ({_fecha_larga(desde)}).")
    nom, nom_otra = PM.de(marca)["nombre"], PM.MARCAS[PM.de(marca)["otra"]]["nombre"]
    otra = PM.de(marca)["otra"]
    avisos, descartadas, ignoradas = [], [], []
    hojas: dict[tuple, dict] = {}
    n_hoja = 0
    duraciones: dict[str, set] = {}
    leidas = False
    sin_marca = sin_fecha = 0
    for ws in wb.worksheets:
        if ws.sheet_state != "visible":
            avisos.append(f"La hoja «{ws.title}» está oculta en el Excel del cliente: no la incluí.")
            continue
        if _es_instrucciones(ws):
            continue
        enc = _buscar_encabezado_mes(ws)
        if not enc:
            ignoradas.append(ws.title)
            continue
        leidas = True
        n_hoja += 1
        h_idx, cols = enc
        mes_hoja = _mes_de_hoja(ws.title, desde.year)
        if mes_hoja and mes_hoja < (desde.year, desde.month):
            n = sum(1 for f in ws.iter_rows(min_row=h_idx + 1, values_only=True) if cols["desc"] < len(f) and _t(f[cols["desc"]]))
            avisos.append(f"«{ws.title}» es de un mes anterior al {_fecha_larga(desde)} ({n} fila{'s' if n != 1 else ''}): no la incluí.")
            continue
        if mes_hoja and hasta and mes_hoja > (hasta.year, hasta.month):
            n = sum(1 for f in ws.iter_rows(min_row=h_idx + 1, values_only=True) if cols["desc"] < len(f) and _t(f[cols["desc"]]))
            avisos.append(f"«{ws.title}» es de un mes posterior al {_fecha_larga(hasta)} ({n} fila{'s' if n != 1 else ''}): no la incluí.")
            continue
        if not mes_hoja:
            avisos.append(f"No pude saber de qué mes es la hoja «{ws.title}»: la conservé completa, sin filtrar por día.")
        anio, mes = mes_hoja or (desde.year, None)
        antes = despues = ocultas = 0
        for r_idx, fila in enumerate(ws.iter_rows(min_row=h_idx + 1, values_only=True), h_idx + 1):
            get = lambda k: fila[cols[k]] if k in cols and cols[k] < len(fila) else None  # noqa: E731
            desc = _t(get("desc"))
            medio = re.sub(r"\s+", " ", _t(get("medio"))).strip()
            if not desc and not medio:
                continue
            if _oculta(ws, r_idx):
                ocultas += 1
                continue
            medio_n = norm(medio)
            cabeza = re.split(r"\bsale\b", medio_n)[0]
            banderas = {b for b in ("jumbo", "metro") if b in cabeza}
            if banderas and marca not in banderas:
                descartadas.append({"hoja": ws.title, "agrupado": f"Medios de {nom_otra}", "detalle": (desc or medio)[:90]})
                continue
            fecha = fecha_col = _fecha_de_fila(get("fecha"), anio, mes)
            if fecha is None:
                a, _ = _fechas_vigencia(_vigencia_celda(get("vigencia")), anio)
                fecha = a
            if fecha is None:
                sin_fecha += 1
            elif fecha < desde:
                antes += 1
                descartadas.append({"hoja": ws.title, "agrupado": f"Antes del {_fecha_larga(desde)}", "detalle": f"Sale el {fecha.day}: " + (desc or medio)[:80]})
                continue
            elif hasta and fecha > hasta:
                despues += 1
                descartadas.append({"hoja": ws.title, "agrupado": f"Después del {_fecha_larga(hasta)}", "detalle": f"Sale el {fecha.day}: " + (desc or medio)[:80]})
                continue
            canal = _canal_de_medio(cabeza)
            if canal is None:
                avisos.append(f"{ws.title}, fila {r_idx}: no pude saber de qué medio es «{medio[:50]}». La dejé fuera.")
                continue
            if not banderas:
                sin_marca += 1
            donde = f"{ws.title}, fila {r_idx}"
            precios = [_precio_mes(get(k), avisos, donde) for k in ("regular", "directo", "tmc")]
            seg = re.search(r"(\d+)\s*seg", norm(_t(get("duracion"))))
            if seg:
                duraciones.setdefault(canal, set()).add(int(seg.group(1)))
            paga = re.search(r"paga por (\w+)", medio_n)
            unidades = _t(get("unidades"))
            extras = {"Medio": medio, "Duración": _t(get("duracion")), "Legales": _t(get("legales")), "Ubicación de foto": _t(get("foto_ubic")),
                      "Referencia comercial": _t(get("referencia")), "Precio Puntos": _t(get("puntos")),
                      "Franja": _franja_de_medio(medio_n), "Salida al aire": _salida_de_medio(medio), "Paga por": paga.group(1).capitalize() if paga else "",
                      "Sale el": fecha_col.isoformat() if fecha_col else ""}
            base = {k: "" for k, _ in CAMPOS}
            base.update({"agrupado": nom, "desc_sistema": desc, "vigencia": _vigencia_celda(get("vigencia")), "fila_origen": r_idx, "biblia": "mes",
                         "unidades": int(unidades) if re.fullmatch(r"\d+(\.0+)?", unidades) else unidades,
                         "pvp_regular": precios[0], "pvp_oferta": precios[1], "pvp_tmc": precios[2],
                         "llamado": not any(precios), "eans": [], "extras": {k: v for k, v in extras.items() if v}})
            if base["llamado"]:
                base["texto_llamado"] = desc
            clave = (n_hoja, canal)
            if clave not in hojas:
                hojas[clave] = {"nombre": f"{ws.title.strip().title()} · {_CANAL_MES[canal]}", "tipo": canal, "tipo_detectado": canal, "total": 0, "jumbo": 0, "dinamicas": []}
            h = hojas[clave]
            h["total"] += 1
            h["jumbo"] += 1
            base["no"] = str(len(h["dinamicas"]) + 1)
            h["dinamicas"].append([base])
        if ocultas:
            avisos.append(_aviso_ocultas(ws, ocultas))
        if antes:
            avisos.append(f"«{ws.title}»: dejé fuera {antes} fila{'s' if antes != 1 else ''} que salen antes del {_fecha_larga(desde)}.")
        if despues:
            avisos.append(f"«{ws.title}»: dejé fuera {despues} fila{'s' if despues != 1 else ''} que salen después del {_fecha_larga(hasta)}.")
    if not leidas:
        raise NoEsCalendario("No encontré la tabla del calendario del mes (columnas FECHA, MEDIO y Descripción). ¿Es el archivo correcto?")
    if sin_marca:
        avisos.append(f"{sin_marca} fila(s) no dicen de qué marca son en la columna MEDIO: las conservé.")
    if sin_fecha:
        avisos.append(f"{sin_fecha} fila(s) no tienen un día de salida que pueda leer: las conservé sin filtrar por día.")
    if not hojas:
        rango = f"entre el {_fecha_larga(desde)} y el {_fecha_larga(hasta)}" if hasta else f"desde el {_fecha_larga(desde)} en adelante"
        raise ValueError(f"En este calendario no hay nada de {nom} {rango}. "
                         "Cambia las fechas o revisa que sea el calendario del mes correcto.")
    orden = list(_CANAL_MES)
    lista = [hojas[k] for k in sorted(hojas, key=lambda k: (k[0], orden.index(k[1])))]
    # si todas las piezas de un medio dicen la misma duración («10 segundos»), esa es la del plan
    unicas = {c: next(iter(v)) for c, v in duraciones.items() if len(v) == 1 and c in ("spot", "cuna")}
    return {"hojas": lista, "descartadas": descartadas, "avisos": avisos, "ignoradas": ignoradas, "desde": desde.isoformat(),
            "hasta": hasta.isoformat() if hasta else None, "duraciones": unicas}


def _fechas_vigencia(vigencia: str, anio: int) -> tuple[date | None, date | None]:
    """El mismo lector de vigencias que usa el Word («30 DE OCT AL 02 DE NOV» -> (30 oct, 2 nov)); import perezoso para no cruzar módulos al cargar."""
    from .plan_word import fechas_de
    return fechas_de(vigencia, anio)


def limpiar_biblia(ruta: Path, biblia: str = "electro", marca: str = PM.DEFECTO, desde: date | None = None, hasta: date | None = None) -> dict:
    """Lee el Excel que eligió la persona. Si es de otra biblia lo dice en vez de leerlo mal. El calendario del mes no se parece a las
    otras dos, así que si eligieron Electro o Food y el archivo es el calendario, se lee como lo que es. El resultado trae la `biblia` con la que se leyó."""
    if biblia not in BIBLIAS:
        raise ValueError("Elige si el Excel es de Electro, de Food o el calendario del mes.")
    lector = {"electro": lambda: limpiar(ruta, marca), "food": lambda: limpiar_food(ruta, marca), "mes": lambda: limpiar_mes(ruta, marca, desde, hasta)}
    usada, aviso = biblia, ""
    try:
        r = lector[biblia]()
    except ValueError as e:
        if biblia != "mes":
            try:
                r = lector["mes"]()
                usada, aviso = "mes", f"Elegiste {BIBLIAS[biblia]}, pero este Excel es el calendario del mes: lo leí así."
            except NoEsCalendario:
                r = None
            # un calendario sin nada desde el día elegido sale con su propio mensaje (no el de «no encontré la tabla»)
            if r is None:
                otra = "food" if biblia == "electro" else "electro"
                try:
                    lector[otra]()
                except Exception:
                    raise e
                raise ValueError(f"Este Excel parece la biblia de {BIBLIAS[otra]}, y elegiste {BIBLIAS[biblia]}. Elige la otra opción y vuelve a subirlo.") from e
        else:
            for otra in ("electro", "food"):
                try:
                    lector[otra]()
                except Exception:
                    continue
                raise ValueError(f"Este Excel parece la biblia de {BIBLIAS[otra]}, y elegiste {BIBLIAS[biblia]}. Elige la otra opción y vuelve a subirlo.") from e
            raise
    if aviso:
        r["avisos"].insert(0, aviso)
    if marca == "metro":      # lo digital de Metro se entrega como redes sociales (Video post, Story/Reel, In feed), no como las 3 pantallas de Jumbo
        for h in r["hojas"]:
            if h["tipo"] == "digital":
                h["tipo"] = h["tipo_detectado"] = "social"
    r["biblia"] = usada
    return r


# ---------------------------------------------------------------------------- piezas
def armar_piezas(hojas: list[dict]) -> list[dict]:
    """De las hojas limpias a las piezas que se redactan:
    spot, cuña y digital: una pieza por dinámica; mail: una sola con todas las dinámicas de la hoja;
    el resto (SMS, WhatsApp, radio digital, otro): una por dinámica, sin copy."""
    piezas = []
    for h in hojas:
        if not h["dinamicas"]:
            continue
        if h["tipo"] == "mail":
            piezas.append({"hoja": h["nombre"], "tipo": "mail", "dinamicas": h["dinamicas"]})
        else:
            for g in h["dinamicas"]:
                piezas.append({"hoja": h["nombre"], "tipo": h["tipo"], "dinamicas": [g]})
    for i, p in enumerate(piezas):
        p["orden"] = i
    return piezas


def datos_para_ia(grupo: list[dict]) -> dict:
    """Lo que la IA necesita saber de una dinámica, en limpio y sin campos vacíos. La IA no ve nada más."""
    base = grupo[0]
    out: dict = {}
    if base.get("biblia") == "food" or (base.get("biblia") == "mes" and base["llamado"]):
        out["tipo_de_dinamica"] = "dinámica de descuento de Food (la descripción trae el descuento según el medio de pago y las categorías o productos)"
        out["texto_del_cliente"] = base["texto_llamado"]
        out["nota_de_la_biblia"] = ("TMC es la Tarjeta Cencosud; OMP es otro medio de pago; «clientes Puntos» o Puntos son los clientes inscritos en Puntos Cencosud; "
                                    "AVAL son las tarjetas del Grupo Aval. Di cada porcentaje con su medio de pago tal como viene y con el nombre completo, nunca las siglas.")
    elif base["llamado"]:
        out["tipo_de_dinamica"] = "llamado (varios productos o marcas, el texto base lo escribió el cliente)"
        out["texto_del_cliente"] = base["texto_llamado"]
        if base["marca"]:
            out["marca"] = base["marca"]
    else:
        out["tipo_de_dinamica"] = "producto"
        out["productos"] = [
            {k: v for k, v in {
                "nombre_en_folleto": p["desc_folleto"], "nombre_en_sistema": p["desc_sistema"], "marca": p["marca"],
                "dimensiones": p["dimensiones"], "caracteristicas": p["caracteristicas"],
            }.items() if v} for p in grupo]
    for k, rot in (("pvp_regular", "precio_regular"), ("pvp_oferta", "precio_oferta"), ("pvp_tmc", "precio_con_tarjeta_cencosud")):
        if base[k]:
            out[rot] = pesos(base[k], apostrofe=False)
    for k, rot in (("unidades", "unidades_disponibles"), ("garantia", "garantia"), ("obs_agencia", "nota_para_la_agencia")):
        if base[k] not in ("", None):
            out[rot] = base[k]
    if base["vigencia"]:
        out["vigencia"] = base["vigencia"]
    return out
