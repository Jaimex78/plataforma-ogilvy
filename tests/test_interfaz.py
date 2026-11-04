"""Entrega de la interfaz: las URLs de los JS y el CSS llevan una versión, para que ninguna caché (la del navegador ni la de
Cloudflare, que guarda los .js 4 horas) sirva una publicación vieja. Pasó el 2026-10-08: el app.js viejo se quedó pegado y el
módulo nuevo no se podía abrir."""
import os
import re
import shutil
import tempfile
from pathlib import Path

TMP = tempfile.mkdtemp()
os.environ["TARJETA_DATA"] = TMP

from fastapi.testclient import TestClient  # noqa: E402
from backend import config, main  # noqa: E402

JS = Path(__file__).resolve().parent.parent / "frontend" / "assets" / "js"


def test_el_index_trae_la_version():
    with TestClient(main.app) as c:
        r = c.get("/")
        assert r.status_code == 200 and r.headers["cache-control"] == "no-cache"
        js = re.search(r'/assets/js/app\.js\?v=([0-9a-f]{10})"', r.text)
        css = re.search(r'/assets/styles\.css\?v=([0-9a-f]{10})"', r.text)
        assert js and css and js.group(1) == css.group(1)
        # la dirección con versión sirve el mismo archivo
        assert c.get(f"/assets/js/app.js?v={js.group(1)}").status_code == 200
        # cualquier ruta de la aplicación entrega el mismo index versionado
        assert js.group(1) in c.get("/algo/que/no/existe").text


def test_la_version_cambia_cuando_cambia_un_archivo(tmp_path, monkeypatch):
    copia = tmp_path / "frontend"
    shutil.copytree(config.FRONTEND, copia)
    monkeypatch.setattr(config, "FRONTEND", copia)
    main._version_interfaz.cache_clear()
    v1 = main._version_interfaz()
    assert v1 == main._version_interfaz() and re.fullmatch(r"[0-9a-f]{10}", v1)
    with open(copia / "assets" / "js" / "plan.js", "a") as f:     # un módulo que se carga aparte también cuenta
        f.write("\n// cambio\n")
    main._version_interfaz.cache_clear()
    assert main._version_interfaz() != v1
    main._version_interfaz.cache_clear()


def test_ningun_import_dinamico_sin_version():
    """Todo import() de un módulo propio lleva la versión (+ V); si no, la caché puede dejarlo viejo."""
    for archivo in JS.glob("*.js"):
        texto = archivo.read_text(encoding="utf-8")
        sueltos = re.findall(r"import\(\s*'\./[\w-]+\.js'\s*\)", texto)
        assert not sueltos, f"{archivo.name}: import() sin versión: {sueltos}"
        if re.search(r"import\(\s*'\./[\w-]+\.js'\s*\+\s*V", texto):
            assert "const V = new URL(import.meta.url).search" in texto, f"{archivo.name} usa V sin definirla"


def test_los_clientes_con_ajustes_coinciden():
    """El menú de app.js y los apartados de config.js hablan de los mismos clientes."""
    app = (JS / "app.js").read_text(encoding="utf-8")
    cfg = (JS / "config.js").read_text(encoding="utf-8")
    en_menu = set(re.findall(r"'([\w-]+)'", re.search(r"CLIENTES_CON_AJUSTES = \[(.*?)\]", app).group(1)))
    bloque = cfg[cfg.index("const DE_CLIENTE = {"):cfg.index("// ---------------------------------------------------------------- pantallas")]
    en_registro = set(re.findall(r"^  (\w+): (?:\[|dePlanDeMedios\()", bloque, re.M))      # Jumbo y Metro comparten el generador de apartados del plan de medios
    assert en_menu == en_registro == {"tarjeta", "jumbo", "metro"}


def test_los_plurales_de_los_textos_no_se_arman_a_pedazos():
    """«matriz» + «ces» daba «matrizces». Los plurales irregulares se escriben completos, no pegando sufijos."""
    for archivo in JS.glob("*.js"):
        texto = archivo.read_text(encoding="utf-8")
        assert "'ces'" not in texto and "matrizces" not in texto, f"{archivo.name}: plural armado con un sufijo"


def test_no_se_llama_a_funciones_que_no_existen():
    """Sin navegador en las pruebas, una función borrada por error no avisa hasta que alguien la usa."""
    from tests.revision_js import sin_definir
    assert sin_definir([f.read_text(encoding="utf-8") for f in sorted(JS.glob("*.js"))]) == []


def test_el_detector_de_funciones_inexistentes_funciona():
    from tests.revision_js import sin_definir
    ok = "function a(x){ return x; } const t = `texto (con paréntesis) ${a(1)}`; const s = \"llama noExiste()\"; a(2);"
    assert sin_definir([ok]) == [] and sin_definir([ok + " funcionFantasma(3);"]) == ["funcionFantasma"]


def test_en_celular_la_plataforma_pide_abrirla_en_un_computador():
    """La plataforma es solo para computador (decisión de Jaime, 2026-11-04): en pantallas angostas un aviso tapa todo; en las anchas no se ve."""
    with TestClient(main.app) as c:
        html = c.get("/").text
    assert 'id="solo-pc"' in html and "Ábrela en un computador" in html and 'id="app"' in html
    css = (JS.parent / "styles.css").read_text(encoding="utf-8")
    assert "#solo-pc{display:none}" in css                                                       # por defecto (pantalla ancha) el aviso no se ve
    bloque = re.search(r"@media \(max-width:900px\),\(max-height:500px\) and \(pointer:coarse\)\{(.*?)\n\}", css, re.S)
    assert bloque and "#app{display:none}" in bloque.group(1) and "#solo-pc{position:fixed;inset:0" in bloque.group(1)
