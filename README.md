# Plataforma Tarjeta Cencosud · Ogilvy

Cruza las capturas que manda Cencosud con la matriz aprobada y entrega al equipo de Tarjeta Cencosud
una matriz nueva, solo con las columnas de TMC. Primero local, después servidor. Con login.

Plan completo en el vault: `30-Proyectos/Plataforma Puntos Cencosud/`.

## Estructura

```
backend/
  api/        rutas FastAPI (campañas, cargas, cruces, exportación)
  auth/       login, sesiones, roles, auditoría
  core/       ingesta de matriz, PDF, capturas; cruce; exportación
  db/         esquema SQLite y migraciones
frontend/     React + Vite con el Ogilvy Design System
config/       plantilla de salida y reglas editables (YAML)
samples/      casos reales para probar (no se versionan)
tests/        pruebas contra los casos de samples/
tools/        scripts de apoyo (viabilidad, calibración)
docs/         notas técnicas
data/         cargas, exportaciones, logs y base de datos locales (no se versionan)
```

## Cómo arrancar

Doble clic en `run.command` (o `.venv/bin/python -m backend.main`). Se abre `http://127.0.0.1:8770`.

Primer arranque: se crea el usuario `admin` y su contraseña temporal queda en `data/ADMIN-INICIAL.txt`.
La plataforma pide cambiarla al entrar. Bórralo después.

## Flujo y roles

- **Tarjeta**: elige Jumbo o Metro, sube capturas y .zip, escoge la matriz de la biblioteca, verifica solo lo dudoso y descarga.
- **Catalogos**: sube las matrices aprobadas a la biblioteca (por mes y año) y edita, reemplaza o quita las que subió.
- **Administrador**: crea usuarios, ve la actividad y configura seguridad, columnas, umbral de verificación y retención.

## Pruebas y herramientas

```bash
.venv/bin/python -m pytest tests/test_flujo.py -s            # punta a punta con samples/caso-01 (unos 90 s)
.venv/bin/python tools/prototipo_cruce.py samples/caso-01-octavilla-18-20-sept   # detalle del cruce por captura
.venv/bin/python tools/sembrar_demo.py /ruta/demo            # instancia de demo con usuarios, biblioteca y una generación
.venv/bin/pip install playwright                              # solo para las dos siguientes (usa tu Chrome)
.venv/bin/python tools/capturas_plataforma.py /ruta/demo docs/presentacion-plan/img/plataforma   # capturas reales para la presentación
.venv/bin/python tools/capturar_presentacion.py              # renderiza cada lámina a PNG
```

## Presentación del plan

`docs/presentacion-plan/index.html` (ábrela en Chrome; flechas para navegar, F para pantalla completa) y `Plataforma-Puntos-Plan.pdf`.
Usa capturas reales de la plataforma.

## Estado

Versión local funcionando con el caso 01 (Jumbo 10 de 10, Metro 11 de 11 en primera opción). Falta un segundo caso, medir contra
la PPT de Puntos y resolver el OCR para servidor Linux. Plan y decisiones en el vault.
