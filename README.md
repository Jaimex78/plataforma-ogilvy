# Plataforma Ogilvy

Plataforma interna de Ogilvy Colombia en **https://plataformas.colombiaogilvy.com**. Un solo ingreso y, por
cliente, su logo, sus colores y sus módulos: Tarjeta Cencosud (cruce de capturas con la matriz aprobada),
Puntos (cuadro de materiales y KV), Jumbo y Metro (Dinámicas FDS, plan de medios, cuadro de materiales),
Creativo, Reportes, Historial y Administración.

FastAPI + SQLite en el servidor, HTML y JavaScript sin compilar en el navegador.

## Cómo se trabaja

**Todo cambio pasa por este repositorio.** Nadie sube archivos directo al servidor: lo que se suba a mano
se pierde en el siguiente despliegue.

1. Crea una rama desde `main` (`git switch -c mi-cambio`), haz tus commits y pruébalo en tu equipo.
2. Abre un pull request hacia `main` y pide revisión.
3. Al unir a `main`, GitHub Actions corre las pruebas y, si pasan, **publica solo** en el servidor con ese
   commit. El avance se ve en la pestaña **Actions**; la versión publicada queda en `VERSION` en el servidor.

Detalle del despliegue, cómo volver atrás y qué hacer si falla: [docs/DESPLIEGUE.md](docs/DESPLIEGUE.md).

## Estructura

```
backend/
  api/        rutas FastAPI por módulo (campañas, plan de medios, Puntos, dashboard)
  auth/       ingreso, sesiones, roles y auditoría
  core/       lógica de cada módulo (cruce, plan de medios, cuadros, PPT y Excel)
  db/         esquema SQLite y migraciones
  clientes.py clientes, colores y catálogo de módulos
frontend/
  index.html  una sola página
  assets/     js/ (un archivo por módulo), css/, logos por cliente
config/       plantillas de salida y reglas editables (YAML)
deploy/       script de despliegue que corre en el servidor
tests/        pruebas (pytest)
tools/        scripts de apoyo (prueba de humo, demo, capturas, plantillas)
docs/         notas técnicas y guía de despliegue
data/         base, cargas y exportaciones locales (no se versiona)
samples/      casos reales de clientes (no se versionan)
```

## Cómo arrancar en tu equipo

```bash
python3 -m venv .venv && .venv/bin/pip install -r requirements.txt
.venv/bin/python -m backend.main        # abre http://127.0.0.1:8770
```

El primer arranque crea el usuario `admin` y deja su contraseña temporal en `data/ADMIN-INICIAL.txt`.
La plataforma pide cambiarla al entrar; borra ese archivo después.

Los logos e ilustraciones de Ogilvy (`frontend/assets/ogilvy/`) no van en git: son material de la empresa.

## Pruebas

Cada archivo por separado (comparten la variable `TARJETA_DATA`):

```bash
TARJETA_DATA=$(mktemp -d) .venv/bin/python -m pytest -q tests/test_plan.py
TARJETA_DATA=$(mktemp -d) .venv/bin/python -m pytest -q tests/test_clientes.py
```

Las mismas que corre GitHub Actions están en `.github/workflows/desplegar.yml`. Algunas usan casos de
`samples/`, que no están en el repositorio: esas se saltan o se corren solo en el equipo que tiene los datos.

## Reglas de la casa

- Textos de la interfaz en español, sin guiones largos.
- Datos de clientes, bases, claves y material de Ogilvy fuera del repositorio (ver `.gitignore`).
- Una plataforma, varios clientes: un cliente nuevo se agrega en Administración > Clientes; un módulo nuevo,
  en `MODULOS` de `backend/clientes.py` más su vista en `frontend/assets/js/`.
