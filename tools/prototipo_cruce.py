"""Prototipo: ubica cada captura en el PDF, lee su texto y propone filas de la matriz.
Uso: .venv/bin/python tools/prototipo_cruce.py samples/caso-01-octavilla-18-20-sept"""
import sys, glob, tempfile, time, json
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from backend.core import matriz, pdfs, ubicar, ocr, cruce

caso = Path(sys.argv[1])
tmp = Path(tempfile.mkdtemp())
paginas = []
for z in sorted((caso / "pdf").glob("*.zip")):
    ch = pdfs.cadena_de_nombre(z.name)
    paginas += pdfs.cargar_paginas(pdfs.descomprimir(z, tmp / ch), ch)
print("páginas:", len(paginas))
mats = {}
for x in sorted((caso / "matrices").glob("*.xlsx")):
    m = matriz.leer(x)
    mats[m["cadena"]] = m
    print("matriz", m["cadena"], m["meta"]["total_filas"], "filas, hoja", m["hoja"])

out = []
for f in sorted((caso / "capturas").glob("*.png")):
    t0 = time.time()
    img = ubicar.cargar_captura(f)
    ubic = ubicar.ubicar(img, paginas)
    lineas = ocr.leer(f)
    mejor = ubic[0]
    pg = next(p for p in paginas if p["cadena"] == mejor["cadena"] and p["pagina"] == mejor["pagina"])
    zona = pdfs.texto_en_zona(pg, mejor["bbox_pts"])
    lect = cruce.lectura_de(" ".join(lineas), zona)
    cadena_cap = f.name.split("-")[0]
    filas = mats[cadena_cap]["filas"]
    cands = cruce.candidatas(filas, lect, mejor["pagina"] if mejor["cadena"] == cadena_cap else None)
    por_nom = {r["nomenclatura"]: r for r in filas}
    print(f"\n=== {f.name}  ubic={mejor['cadena']} p{mejor['pagina']} ({mejor['puntaje']})  {time.time()-t0:.1f}s")
    print("  OCR:", " | ".join(lineas)[:160])
    print("  PDF:", zona[:120])
    for c in cands:
        r = por_nom[c["nomenclatura"]]
        print(f"  {c['puntaje']:.2f} {c['nomenclatura'][-3:]} p{r.get('pagina')} {str(r.get('producto'))[:60]} | {r.get('omp_dto')}/{r.get('tmc_dto')}/{r.get('puntos_dto')} | {', '.join(c['motivos'])}")
    print("  confianza:", cruce.confianza(cands))
