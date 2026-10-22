"""Lectura de los PDF de páginas (uno por página, empaquetados en .zip por cadena)."""
from __future__ import annotations
import re
import zipfile
from pathlib import Path
import cv2
import numpy as np
import pymupdf

DPI_BUSQUEDA = 72  # 1 px = 1 pt: suficiente para ubicar capturas de ~300 px


def cadena_de_nombre(nombre: str) -> str:
    n = nombre.lower()
    if "jumbo" in n:
        return "jumbo"
    if "metro" in n:
        return "metro"
    return ""


def numero_de_pagina(nombre: str) -> int | None:
    m = re.search(r"(?:^|[_\s/])P0*(\d{1,2})(?=[_\s.])", nombre, re.I)
    if m:
        return int(m.group(1))
    # Metro entrega a veces la hoja en dos PDF, «Tiro» (el frente, página 1) y «Retiro» (el reverso, página 2): sin número en el nombre
    n = nombre.lower()
    if re.search(r"\bretiro\b", n):
        return 2
    if re.search(r"\btiro\b", n):
        return 1
    return None


def descomprimir(zip_path: Path, destino: Path) -> list[Path]:
    destino.mkdir(parents=True, exist_ok=True)
    pdfs = []
    with zipfile.ZipFile(zip_path) as z:
        for info in z.infolist():
            nombre = info.filename
            if info.is_dir() or "__MACOSX" in nombre or Path(nombre).name.startswith("."):
                continue
            datos = z.read(info)
            # un PDF sin extensión dentro del zip también cuenta: se reconoce por su contenido
            if not (nombre.lower().endswith(".pdf") or datos[:5] == b"%PDF-"):
                continue
            nom = Path(nombre).name
            out = destino / (nom if nom.lower().endswith(".pdf") else nom + ".pdf")
            out.write_bytes(datos)
            pdfs.append(out)
    return pdfs


def cargar_paginas(pdfs: list[Path], cadena: str) -> list[dict]:
    """Por cada PDF: número de página, texto, palabras con posición e imagen en escala de grises."""
    paginas = []
    docs = [(pdf, pymupdf.open(pdf)) for pdf in pdfs]
    # Cada PDF de una sola página lleva su número (del nombre) y dos PDF nunca comparten número: sin él, la captura se buscaba y se leía
    # en el PDF equivocado. Los que no traen número o lo repiten reciben el primero libre, por orden de nombre.
    numeros: dict = {}
    usados = set()
    for pdf, doc in docs:
        n = numero_de_pagina(pdf.name) if len(doc) == 1 else None
        if n is not None and n not in usados:
            numeros[pdf] = n
            usados.add(n)
    for pdf, doc in docs:
        if len(doc) == 1 and pdf not in numeros:
            n = next(i for i in range(1, 100) if i not in usados)
            numeros[pdf] = n
            usados.add(n)
    for pdf, doc in docs:
        n = numeros.get(pdf)
        for k, page in enumerate(doc):
            num = n if n is not None and len(doc) == 1 else (k + 1)
            pix = page.get_pixmap(dpi=DPI_BUSQUEDA)
            a = np.frombuffer(pix.samples, np.uint8).reshape(pix.h, pix.w, pix.n)[:, :, :3]
            paginas.append({
                "cadena": cadena,
                "pagina": num,
                "archivo": pdf.name,
                "texto": page.get_text(),
                "gris": cv2.cvtColor(a, cv2.COLOR_RGB2GRAY),
                "_page": page,
            })
    return sorted(paginas, key=lambda p: p["pagina"])


def texto_en_zona(pagina: dict, bbox: tuple[float, float, float, float]) -> str:
    """Texto de la capa de texto del PDF dentro de una zona (en puntos)."""
    x0, y0, x1, y1 = bbox
    rect = pymupdf.Rect(x0, y0, x1, y1)
    words = pagina["_page"].get_text("words", clip=rect)
    words.sort(key=lambda w: (round(w[1] / 6), w[0]))
    return " ".join(w[4] for w in words)
