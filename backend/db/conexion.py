import sqlite3
from contextlib import contextmanager
from ..config import DB_PATH

ESQUEMA = """
CREATE TABLE IF NOT EXISTS usuario(
  id INTEGER PRIMARY KEY, usuario TEXT UNIQUE NOT NULL, nombre TEXT NOT NULL, clave_hash TEXT NOT NULL,
  rol TEXT NOT NULL, activo INTEGER NOT NULL DEFAULT 1,
  debe_cambiar INTEGER NOT NULL DEFAULT 1, intentos INTEGER NOT NULL DEFAULT 0, bloqueado_hasta REAL,
  ultimo_ingreso REAL, creado_en REAL NOT NULL, acceso TEXT, cargo TEXT, correo TEXT);
CREATE TABLE IF NOT EXISTS auditoria(
  id INTEGER PRIMARY KEY, ts REAL NOT NULL, usuario_id INTEGER, usuario TEXT, accion TEXT NOT NULL, objeto TEXT, detalle TEXT);
CREATE TABLE IF NOT EXISTS campana(
  id INTEGER PRIMARY KEY, nombre TEXT NOT NULL, tipo TEXT NOT NULL DEFAULT 'general', creada_por INTEGER NOT NULL,
  creada_en REAL NOT NULL, estado TEXT NOT NULL DEFAULT 'borrador', progreso REAL NOT NULL DEFAULT 0, mensaje TEXT DEFAULT '');
CREATE TABLE IF NOT EXISTS enlace_datos(
  campana_id INTEGER PRIMARY KEY REFERENCES campana(id) ON DELETE CASCADE, token TEXT UNIQUE NOT NULL, creado_por INTEGER, creado_en REAL NOT NULL);
CREATE TABLE IF NOT EXISTS campana_grupo(
  id INTEGER PRIMARY KEY, nombre TEXT NOT NULL, creada_por INTEGER NOT NULL, creada_en REAL NOT NULL,
  jumbo_id INTEGER REFERENCES campana(id) ON DELETE SET NULL, metro_id INTEGER REFERENCES campana(id) ON DELETE SET NULL);
CREATE TABLE IF NOT EXISTS archivo(
  id INTEGER PRIMARY KEY, campana_id INTEGER NOT NULL REFERENCES campana(id) ON DELETE CASCADE,
  tipo TEXT NOT NULL, cadena TEXT, nombre TEXT NOT NULL, ruta TEXT NOT NULL, meta TEXT, subido_por INTEGER, subido_en REAL);
CREATE TABLE IF NOT EXISTS matriz(
  campana_id INTEGER NOT NULL REFERENCES campana(id) ON DELETE CASCADE, cadena TEXT NOT NULL,
  archivo_id INTEGER, filas TEXT NOT NULL, meta TEXT NOT NULL, aprobada_confirmada INTEGER NOT NULL DEFAULT 0,
  PRIMARY KEY(campana_id, cadena));
CREATE TABLE IF NOT EXISTS captura(
  id INTEGER PRIMARY KEY, campana_id INTEGER NOT NULL REFERENCES campana(id) ON DELETE CASCADE,
  archivo_id INTEGER, nombre TEXT NOT NULL, cadena TEXT, hash TEXT, duplicada_de INTEGER,
  ubicacion TEXT, lectura TEXT, candidatas TEXT, confianza TEXT, diferencias TEXT,
  estado TEXT NOT NULL DEFAULT 'pendiente', decision TEXT, decidido_por INTEGER, decidido_en REAL);
CREATE TABLE IF NOT EXISTS ajuste(clave TEXT PRIMARY KEY, valor TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS biblioteca(
  id INTEGER PRIMARY KEY, cadena TEXT NOT NULL, anio INTEGER NOT NULL, mes INTEGER NOT NULL, nombre TEXT NOT NULL,
  archivo TEXT NOT NULL, ruta TEXT NOT NULL, filas TEXT NOT NULL, meta TEXT NOT NULL,
  subido_por INTEGER NOT NULL, subido_en REAL NOT NULL, activa INTEGER NOT NULL DEFAULT 1);
CREATE INDEX IF NOT EXISTS ix_biblioteca ON biblioteca(cadena, anio, mes);
CREATE INDEX IF NOT EXISTS ix_captura_campana ON captura(campana_id);
CREATE INDEX IF NOT EXISTS ix_archivo_campana ON archivo(campana_id);
"""


# Enlaces para que cada persona cree su propia contraseña. Solo se guarda la huella del enlace (como una contraseña), nunca el enlace.
ESQUEMA_INVITACION = """
CREATE TABLE IF NOT EXISTS invitacion(
  id INTEGER PRIMARY KEY, usuario_id INTEGER NOT NULL REFERENCES usuario(id) ON DELETE CASCADE,
  token_hash TEXT NOT NULL UNIQUE, creada_en REAL NOT NULL, vence_en REAL NOT NULL, usada_en REAL, creada_por INTEGER);
CREATE INDEX IF NOT EXISTS ix_invitacion_usuario ON invitacion(usuario_id);
"""


def conectar() -> sqlite3.Connection:
    c = sqlite3.connect(DB_PATH, timeout=30, check_same_thread=False)
    c.row_factory = sqlite3.Row
    c.execute("PRAGMA foreign_keys=ON")
    c.execute("PRAGMA journal_mode=WAL")
    return c


@contextmanager
def db():
    c = conectar()
    try:
        yield c
        c.commit()
    except Exception:
        c.rollback()
        raise
    finally:
        c.close()


def _columna(c, tabla, nombre, tipo):
    cols = [r["name"] for r in c.execute(f"PRAGMA table_info({tabla})")]
    if nombre not in cols:
        c.execute(f"ALTER TABLE {tabla} ADD COLUMN {nombre} {tipo}")


def _migrar_usuario(c):
    """Bases anteriores tenían el rol limitado a admin/tarjeta/catalogos (con 'puntos' aún antes). Ahora el rol es libre
    y el acceso por cliente y módulo vive en la columna acceso."""
    fila = c.execute("SELECT sql FROM sqlite_master WHERE type='table' AND name='usuario'").fetchone()
    if not fila or "CHECK" not in fila[0]:
        return
    tenia_acceso = "acceso" in fila[0]
    c.executescript("""
    ALTER TABLE usuario RENAME TO usuario_vieja;
    CREATE TABLE usuario(
      id INTEGER PRIMARY KEY, usuario TEXT UNIQUE NOT NULL, nombre TEXT NOT NULL, clave_hash TEXT NOT NULL,
      rol TEXT NOT NULL, activo INTEGER NOT NULL DEFAULT 1,
      debe_cambiar INTEGER NOT NULL DEFAULT 1, intentos INTEGER NOT NULL DEFAULT 0, bloqueado_hasta REAL,
      ultimo_ingreso REAL, creado_en REAL NOT NULL, acceso TEXT);
    INSERT INTO usuario(id,usuario,nombre,clave_hash,rol,activo,debe_cambiar,intentos,bloqueado_hasta,ultimo_ingreso,creado_en)
      SELECT id, usuario, nombre, clave_hash, CASE rol WHEN 'puntos' THEN 'tarjeta' ELSE rol END,
      activo, debe_cambiar, intentos, bloqueado_hasta, ultimo_ingreso, creado_en FROM usuario_vieja;
    DROP TABLE usuario_vieja;""")


def iniciar():
    from .. import clientes   # aquí y no arriba: clientes usa esta misma conexión
    from ..core import licencias, plan_aprendizaje, plan_servicio, puntos_servicio
    with db() as c:
        c.executescript(ESQUEMA)
        _migrar_usuario(c)
        _columna(c, "usuario", "acceso", "TEXT")
        _columna(c, "usuario", "cargo", "TEXT")
        _columna(c, "usuario", "correo", "TEXT")
        _columna(c, "usuario", "sesion_version", "INTEGER NOT NULL DEFAULT 0")   # sube al restablecer: las sesiones abiertas de antes dejan de servir
        c.executescript(ESQUEMA_INVITACION)       # después de migrar la tabla usuario: así su clave foránea nunca apunta a la tabla vieja
        c.executescript(licencias.ESQUEMA)        # igual: sus claves foráneas apuntan a usuario
        licencias.migrar(c)                       # correo y equipo (2026-12-02): rehace la tabla de la primera versión una vez
        c.executescript(clientes.ESQUEMA)
        c.executescript(plan_servicio.ESQUEMA)
        _columna(c, "plan", "archivado_en", "REAL")
        _columna(c, "plan", "oculto_en", "REAL")                                  # planes de prueba que no salen en las listas (no se borran)
        _columna(c, "plan_pieza", "versiones", "TEXT NOT NULL DEFAULT '[]'")
        _columna(c, "plan_pieza", "alternativas", "TEXT NOT NULL DEFAULT '[]'")   # las N opciones de copy de la pieza; `copy` es la elegida
        _columna(c, "plan_pieza", "slot", "INTEGER NOT NULL DEFAULT 0")
        _columna(c, "plan_pieza", "diag", "INTEGER")                              # NULL = la disposición que sugiere el plan
        plan_aprendizaje.migrar(c)                 # antes del esquema: plan_pref de antes no tenía la columna cliente
        c.executescript(plan_aprendizaje.ESQUEMA)
        plan_servicio.al_arrancar(c)
        c.executescript(puntos_servicio.ESQUEMA)
        puntos_servicio.al_arrancar(c)
        clientes.sembrar(c)
        # migraciones para bases creadas con versiones anteriores
        _columna(c, "campana", "cadena", "TEXT")
        _columna(c, "campana", "matriz_id", "INTEGER")
        _columna(c, "campana", "exportada_en", "REAL")
        _columna(c, "campana", "archivo_export", "TEXT")
        _columna(c, "campana", "iniciada_en", "REAL")
        _columna(c, "campana", "terminada_en", "REAL")
        _columna(c, "auditoria", "ip", "TEXT")
