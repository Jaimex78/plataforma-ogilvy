"""Renderiza cada lámina de docs/presentacion-plan/index.html a PNG (para revisarla o exportarla)."""
import sys
import time
from pathlib import Path
from playwright.sync_api import sync_playwright

raiz = Path(__file__).resolve().parent.parent
salida = Path(sys.argv[1]) if len(sys.argv) > 1 else raiz / "docs" / "presentacion-plan" / "laminas"
salida.mkdir(parents=True, exist_ok=True)
with sync_playwright() as p:
    b = p.chromium.launch(channel="chrome", headless=True)
    pg = b.new_page(viewport={"width": 1280, "height": 720})
    pg.goto((raiz / "docs" / "presentacion-plan" / "index.html").as_uri())
    pg.add_style_tag(content=".slide{transition:none!important}.rise{animation:none!important}#hint{display:none}")
    n = pg.evaluate("slides.length")
    for i in range(n):
        pg.evaluate(f"go({i})"); time.sleep(0.35)
        pg.screenshot(path=str(salida / f"{i+1:02d}.png"))
    b.close()
print(n, "láminas ->", salida)
