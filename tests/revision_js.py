"""Revisión estática del JavaScript de la interfaz: ¿alguna llamada a una función que no existe?

La interfaz son archivos grandes y no hay un navegador en las pruebas: una función borrada por error no avisa hasta que
alguien la usa (pasó con pintarMemoria al reordenar un formulario en Matrices). Esto lee el código, quita comentarios, cadenas, regex
y el texto de las plantillas, y compara las llamadas con lo que está declarado."""
import re


def limpiar(js: str) -> str:
    """Deja solo el código: sin comentarios, sin el texto de cadenas ni plantillas (sí las expresiones ${...}) y sin regex."""
    out, i, n = [], 0, len(js)
    pila = [["codigo", 0]]          # ["codigo", llaves abiertas] o ["plantilla"]
    ultimo = ""                     # último carácter significativo: decide si «/» abre una regex o es una división
    while i < n:
        modo = pila[-1]
        c = js[i]
        if modo[0] == "plantilla":
            if c == "\\": i += 2
            elif c == "`": pila.pop(); out.append(" "); i += 1; ultimo = ")"
            elif js.startswith("${", i): pila.append(["codigo", 0]); out.append(" ( "); i += 2; ultimo = "("
            else: i += 1
            continue
        if js.startswith("//", i):
            while i < n and js[i] != "\n": i += 1
        elif js.startswith("/*", i):
            j = js.find("*/", i + 2); i = n if j < 0 else j + 2
        elif c in "\"'":
            j = i + 1
            while j < n and js[j] != c and js[j] != "\n":
                j += 2 if js[j] == "\\" else 1
            out.append(" "); i = j + 1; ultimo = ")"
        elif c == "`":
            pila.append(["plantilla"]); i += 1
        elif c == "/" and (ultimo in "(,=:[!&|?{};+-*%<>~^" or ultimo == "" or re.search(r"(?:return|typeof|case)$", "".join(out)[-8:])):
            j, clase = i + 1, False
            while j < n and js[j] != "\n":
                if js[j] == "\\": j += 2; continue
                if js[j] == "[": clase = True
                elif js[j] == "]": clase = False
                elif js[j] == "/" and not clase: break
                j += 1
            j += 1
            while j < n and js[j] in "gimsuy": j += 1
            out.append(" "); i = j; ultimo = ")"
        elif c == "{":
            modo[1] += 1; out.append(c); i += 1; ultimo = c
        elif c == "}":
            if modo[1] == 0 and len(pila) > 1:
                pila.pop(); out.append(" ) "); ultimo = ")"
            else:
                modo[1] -= 1; out.append(c); ultimo = c
            i += 1
        else:
            out.append(c); i += 1
            if not c.isspace(): ultimo = c
    return "".join(out)

PROPIAS_DE_JS = {"if", "for", "while", "switch", "catch", "function", "return", "async", "await", "get", "set", "typeof",
                 "Date", "Error", "FormData", "Map", "Set", "Number", "String", "Array", "Object", "JSON", "Math", "Intl",
                 "URLSearchParams", "MutationObserver", "Promise", "Blob", "RegExp", "isFinite", "parseFloat", "parseInt",
                 "fetch", "alert", "confirm", "prompt", "setTimeout", "setInterval", "clearTimeout", "clearInterval",
                 "requestAnimationFrame", "matchMedia", "encodeURIComponent", "decodeURIComponent", "structuredClone",
                 "URL", "import", "isNaN", "addEventListener", "removeEventListener", "scrollTo", "cancelAnimationFrame", "Float32Array"}   # globales del navegador y del módulo

def sin_definir(textos):
    codigo = limpiar("\n".join(textos))
    d = set(re.findall(r"function\s*\*?\s*([A-Za-z_$][\w$]*)", codigo))
    d |= set(re.findall(r"(?:const|let|var)\s+([A-Za-z_$][\w$]*)", codigo))
    for m in re.finditer(r"(?:const|let|var)\s*[\{\[]([^}\]]*)[\}\]]", codigo):
        d |= {x.strip().split(":")[-1].split("=")[0].strip() for x in m.group(1).split(",")}
    d |= set(re.findall(r"window\.([A-Za-z_$][\w$]*)\s*=", codigo))
    for m in re.finditer(r"function\s*[\w$]*\s*\(([^)]*)\)", codigo):
        d |= {x.strip().split("=")[0].strip() for x in m.group(1).split(",")}
    for m in re.finditer(r"\(([^()]*)\)\s*=>", codigo):
        d |= {x.strip().split("=")[0].strip() for x in m.group(1).split(",")}
    d |= set(re.findall(r"([A-Za-z_$][\w$]*)\s*=>", codigo))
    d |= set(re.findall(r"catch\s*\(\s*([\w$]+)", codigo))
    d |= set(re.findall(r"\bclass\s+([A-Za-z_$][\w$]*)", codigo))                                                    # clases (new Clase(...))
    d |= set(re.findall(r"(?m)^\s*(?:static\s+|async\s+)*([A-Za-z_$][\w$]*)\s*\([^)]*\)\s*\{", codigo))        # métodos de una clase: jugar() {...}
    llamadas = set(re.findall(r"(?<![\w$.])([A-Za-z_$][\w$]*)\s*\(", codigo))
    return sorted(llamadas - d - PROPIAS_DE_JS)
