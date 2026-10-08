"""Pone a cada matriz de la biblioteca el nombre de su hoja (antes la plataforma armaba uno: «FAJ · 03 al 20 diciembre 2026»).

    python -m tools.renombrar_matrices             # solo muestra qué cambiaría
    python -m tools.renombrar_matrices --aplicar   # lo hace

Solo cambia las matrices que todavía tienen el nombre armado por la plataforma. Las que alguien renombró a mano se dejan igual.
Usa la base de TARJETA_DATA (o la de data/). Haz un respaldo antes de aplicar en un servidor."""
import sys

from backend.core import biblioteca
from backend.db.conexion import iniciar

iniciar()
aplicar = "--aplicar" in sys.argv
r = biblioteca.renombrar_a_hoja(aplicar=aplicar)
print(("APLICADO" if aplicar else "VISTA PREVIA (no se cambió nada)") + f": {len(r['renombradas'])} por renombrar, {len(r['ya_estaban'])} ya tenían el nombre de su hoja, "
      f"{len(r['editadas_a_mano'])} editadas a mano (no se tocan), {len(r['sin_hoja'])} sin hoja de libro.")
for x in r["renombradas"]:
    print(f"  [{x['cadena']}] #{x['id']}: {x['antes']}  ->  {x['despues']}")
for x in r["editadas_a_mano"]:
    print(f"  (se deja) #{x['id']}: {x['nombre']}   [su hoja se llama {x['hoja']}]")
for x in r["sin_hoja"]:
    print(f"  (sin hoja de libro) #{x['id']}: {x['nombre']}")
if not aplicar and r["renombradas"]:
    print("\nPara aplicarlo: python -m tools.renombrar_matrices --aplicar")
