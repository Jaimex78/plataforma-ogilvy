"""Publica en la biblioteca cada hoja de uno o más libros de matrices (cada hoja es una matriz). Acepta .ods (con los nombres
completos de las hojas, recomendado) y .xlsx.
Hace lo mismo que el panel "Subir matrices": agrega las hojas nuevas, actualiza las que cambiaron, pone el nombre completo a las que
estaban con el nombre cortado y deja igual las demás. Respeta TARJETA_DATA (base y carpeta de datos).

  .venv/bin/python -m tools.importar_libro "Copia de Jumbo Matrices 14.ods" "Copia de Metro Matrices 14.ods"
  .venv/bin/python -m tools.importar_libro --solo-ver libro.xlsx     # vista previa, no guarda nada
  .venv/bin/python -m tools.importar_libro --usuario admin libro.xlsx
"""
import argparse
from pathlib import Path

from backend.core import biblioteca as bib
from backend.db.conexion import db, iniciar


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("libros", nargs="+")
    ap.add_argument("--usuario", default="", help="quién queda como autor (por defecto, el primer administrador)")
    ap.add_argument("--solo-ver", action="store_true")
    a = ap.parse_args()
    iniciar()
    with db() as c:
        u = c.execute("SELECT id,usuario FROM usuario WHERE usuario=?" if a.usuario else
                      "SELECT id,usuario FROM usuario WHERE rol='admin' AND activo=1 ORDER BY id", (a.usuario,) if a.usuario else ()).fetchone()
    if not u:
        raise SystemExit("No encontré ese usuario.")
    for ruta in map(Path, a.libros):
        datos = ruta.read_bytes()
        if a.solo_ver:
            p = bib.analizar_libro(datos, ruta.name)
            print(f"{ruta.name}: {len(p['hojas'])} hojas")
            for h in p["hojas"]:
                antes = f"   (antes: {h['antes']})" if h.get("antes") else ""
                print(f"  [{h['accion']:9}] {h['cadena']:5} {h['anio']}-{h['mes']:02} {h['filas']:4} filas  {h['nombre']}{antes}")
            continue
        r = bib.guardar_libro(datos, ruta.name, u["id"])
        print(f"{ruta.name} (autor: {u['usuario']}): {len(r['nuevas'])} nuevas, {len(r['actualizadas'])} actualizadas, "
              f"{len(r['renombradas'])} con nombre completo, {len(r['sin_cambios'])} sin cambios, {len(r['omitidas'])} omitidas")
        for o in r["omitidas"]:
            print("  omitida:", o["hoja"], "-", o["motivo"])


if __name__ == "__main__":
    main()
