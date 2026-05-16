"""
╔══════════════════════════════════════════════════════════════════╗
║         🗄️  Base de Datos — Seguimientos y Precios  🗄️          ║
╚══════════════════════════════════════════════════════════════════╝

SQLite3 para almacenar seguimientos de vuelos activos y un
historial de precios diarios para analizar tendencias.
"""

import sqlite3
import logging
from datetime import datetime, timezone
from config import DB_PATH

logger = logging.getLogger("FlightBot.DB")

# ──────────────────────────────────────────────────────────────────
# INICIALIZACIÓN
# ──────────────────────────────────────────────────────────────────

def _get_conn() -> sqlite3.Connection:
    """Crea una conexión a la BD con row_factory para acceso por nombre."""
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn


def db_init() -> None:
    """Inicializa la base de datos y crea las tablas si no existen."""
    logger.info("🗄️  Inicializando base de datos en: %s", DB_PATH)
    try:
        conn = _get_conn()
        cursor = conn.cursor()

        # Tabla de seguimientos activos
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS seguimientos (
                id               INTEGER PRIMARY KEY AUTOINCREMENT,
                chat_id          INTEGER NOT NULL,
                origen           TEXT    NOT NULL,
                destino          TEXT    NOT NULL,
                fecha_vuelo      TEXT    NOT NULL,
                hora_min         TEXT    DEFAULT NULL,
                hora_max         TEXT    DEFAULT NULL,
                con_maleta       INTEGER DEFAULT 0,
                con_seguro       INTEGER DEFAULT 0,
                fecha_creacion   TEXT    NOT NULL,
                fecha_expiracion TEXT    NOT NULL,
                activo           INTEGER DEFAULT 1
            )
        """)

        # Tabla de historial de precios (un registro por día por seguimiento)
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS historial_precios (
                id                INTEGER PRIMARY KEY AUTOINCREMENT,
                seguimiento_id    INTEGER NOT NULL,
                precio            REAL    NOT NULL,
                aerolinea         TEXT,
                codigo_aerolinea  TEXT,
                hora_salida       TEXT,
                hora_llegada      TEXT,
                escalas           INTEGER DEFAULT 0,
                duracion          TEXT,
                precio_con_extras REAL    DEFAULT NULL,
                precio_alt        REAL    DEFAULT NULL,
                aeropuerto_alt    TEXT    DEFAULT NULL,
                fecha_consulta    TEXT    NOT NULL,
                FOREIGN KEY (seguimiento_id) REFERENCES seguimientos(id)
                    ON DELETE CASCADE
            )
        """)

        # Tabla de caché de búsquedas para no gastar cuota de SerpApi
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS cache_busquedas (
                origen           TEXT    NOT NULL,
                destino          TEXT    NOT NULL,
                fecha_vuelo      TEXT    NOT NULL,
                resultado_json   TEXT    NOT NULL,
                timestamp        TEXT    NOT NULL,
                PRIMARY KEY (origen, destino, fecha_vuelo)
            )
        """)

        conn.commit()
        conn.close()
        logger.info("🗄️  Base de datos inicializada correctamente.")
    except sqlite3.Error as e:
        logger.error("❌ Error al inicializar la base de datos: %s", e)


# ──────────────────────────────────────────────────────────────────
# CACHÉ DE BÚSQUEDAS
# ──────────────────────────────────────────────────────────────────

def guardar_en_cache(origen: str, destino: str, fecha_vuelo: str, resultado_json: str) -> None:
    """Guarda el resultado de una búsqueda en caché."""
    try:
        conn = _get_conn()
        cursor = conn.cursor()
        ahora = datetime.now(timezone.utc).isoformat()
        cursor.execute("""
            INSERT OR REPLACE INTO cache_busquedas
            (origen, destino, fecha_vuelo, resultado_json, timestamp)
            VALUES (?, ?, ?, ?, ?)
        """, (origen, destino, fecha_vuelo, resultado_json, ahora))
        conn.commit()
        conn.close()
    except sqlite3.Error as e:
        logger.error("❌ Error al guardar en caché: %s", e)

def obtener_de_cache(origen: str, destino: str, fecha_vuelo: str, horas_validez: float = 1.0) -> str | None:
    """Retorna el resultado en caché si no es muy antiguo."""
    try:
        conn = _get_conn()
        cursor = conn.cursor()
        cursor.execute("""
            SELECT resultado_json, timestamp FROM cache_busquedas
            WHERE origen = ? AND destino = ? AND fecha_vuelo = ?
        """, (origen, destino, fecha_vuelo))
        row = cursor.fetchone()
        conn.close()

        if row:
            ts = datetime.fromisoformat(row["timestamp"])
            ahora = datetime.now(timezone.utc)
            diferencia = (ahora - ts).total_seconds() / 3600
            if diferencia <= horas_validez:
                return row["resultado_json"]
        return None
    except sqlite3.Error as e:
        logger.error("❌ Error al leer de caché: %s", e)
        return None


# ──────────────────────────────────────────────────────────────────
# CRUD — SEGUIMIENTOS
# ──────────────────────────────────────────────────────────────────

def crear_seguimiento(
    chat_id: int,
    origen: str,
    destino: str,
    fecha_vuelo: str,
    hora_min: str | None = None,
    hora_max: str | None = None,
    con_maleta: bool = False,
    con_seguro: bool = False,
) -> int:
    """
    Crea un nuevo seguimiento de vuelo.
    Retorna el ID del seguimiento creado.
    """
    try:
        conn = _get_conn()
        cursor = conn.cursor()
        ahora = datetime.now(timezone.utc).isoformat()

        cursor.execute("""
            INSERT INTO seguimientos
                (chat_id, origen, destino, fecha_vuelo, hora_min, hora_max,
                 con_maleta, con_seguro, fecha_creacion, fecha_expiracion, activo)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 1)
        """, (
            chat_id, origen, destino, fecha_vuelo,
            hora_min, hora_max,
            1 if con_maleta else 0,
            1 if con_seguro else 0,
            ahora, fecha_vuelo,
        ))

        seguimiento_id = cursor.lastrowid
        conn.commit()
        conn.close()

        logger.info(
            "✅ Seguimiento #%d creado: %s → %s (%s) para chat %d",
            seguimiento_id, origen, destino, fecha_vuelo, chat_id,
        )
        return seguimiento_id

    except sqlite3.Error as e:
        logger.error("❌ Error al crear seguimiento: %s", e)
        return -1


def obtener_seguimientos_activos() -> list[dict]:
    """Retorna todos los seguimientos activos de todos los usuarios."""
    try:
        conn = _get_conn()
        cursor = conn.cursor()
        cursor.execute("SELECT * FROM seguimientos WHERE activo = 1")
        rows = cursor.fetchall()
        conn.close()
        return [dict(row) for row in rows]
    except sqlite3.Error as e:
        logger.error("❌ Error al obtener seguimientos activos: %s", e)
        return []


def obtener_seguimientos_por_chat(chat_id: int) -> list[dict]:
    """Retorna los seguimientos activos de un chat específico."""
    try:
        conn = _get_conn()
        cursor = conn.cursor()
        cursor.execute(
            "SELECT * FROM seguimientos WHERE chat_id = ? AND activo = 1",
            (chat_id,),
        )
        rows = cursor.fetchall()
        conn.close()
        return [dict(row) for row in rows]
    except sqlite3.Error as e:
        logger.error("❌ Error al obtener seguimientos del chat %d: %s", chat_id, e)
        return []


def obtener_seguimiento_por_id(seguimiento_id: int) -> dict | None:
    """Retorna un seguimiento específico por ID."""
    try:
        conn = _get_conn()
        cursor = conn.cursor()
        cursor.execute("SELECT * FROM seguimientos WHERE id = ?", (seguimiento_id,))
        row = cursor.fetchone()
        conn.close()
        return dict(row) if row else None
    except sqlite3.Error as e:
        logger.error("❌ Error al obtener seguimiento #%d: %s", seguimiento_id, e)
        return None


def desactivar_seguimiento(seguimiento_id: int) -> bool:
    """Desactiva (soft delete) un seguimiento. Retorna True si exitoso."""
    try:
        conn = _get_conn()
        cursor = conn.cursor()
        cursor.execute(
            "UPDATE seguimientos SET activo = 0 WHERE id = ?",
            (seguimiento_id,),
        )
        afectados = cursor.rowcount
        conn.commit()
        conn.close()
        if afectados > 0:
            logger.info("🛑 Seguimiento #%d desactivado.", seguimiento_id)
        return afectados > 0
    except sqlite3.Error as e:
        logger.error("❌ Error al desactivar seguimiento #%d: %s", seguimiento_id, e)
        return False


def limpiar_expirados() -> int:
    """
    Desactiva seguimientos cuya fecha de vuelo ya ha pasado.
    Se ejecuta diariamente antes de los reportes.
    Retorna la cantidad de seguimientos expirados.
    """
    try:
        conn = _get_conn()
        cursor = conn.cursor()
        hoy = datetime.now().strftime("%Y-%m-%d")
        cursor.execute(
            "UPDATE seguimientos SET activo = 0 WHERE fecha_vuelo < ? AND activo = 1",
            (hoy,),
        )
        expirados = cursor.rowcount
        conn.commit()
        conn.close()
        if expirados > 0:
            logger.info("🧹 %d seguimiento(s) expirado(s) desactivado(s).", expirados)
        return expirados
    except sqlite3.Error as e:
        logger.error("❌ Error al limpiar expirados: %s", e)
        return 0


# ──────────────────────────────────────────────────────────────────
# CRUD — HISTORIAL DE PRECIOS
# ──────────────────────────────────────────────────────────────────

def guardar_precio(
    seguimiento_id: int,
    precio: float,
    aerolinea: str = "",
    codigo_aerolinea: str = "",
    hora_salida: str = "",
    hora_llegada: str = "",
    escalas: int = 0,
    duracion: str = "",
    precio_con_extras: float | None = None,
    precio_alt: float | None = None,
    aeropuerto_alt: str | None = None,
) -> None:
    """Guarda un registro de precio en el historial."""
    try:
        conn = _get_conn()
        cursor = conn.cursor()
        ahora = datetime.now(timezone.utc).isoformat()

        cursor.execute("""
            INSERT INTO historial_precios
                (seguimiento_id, precio, aerolinea, codigo_aerolinea,
                 hora_salida, hora_llegada, escalas, duracion,
                 precio_con_extras, precio_alt, aeropuerto_alt, fecha_consulta)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """, (
            seguimiento_id, precio, aerolinea, codigo_aerolinea,
            hora_salida, hora_llegada, escalas, duracion,
            precio_con_extras, precio_alt, aeropuerto_alt, ahora,
        ))

        conn.commit()
        conn.close()
        logger.debug(
            "💾 Precio guardado: %s %.2f€ para seguimiento #%d",
            aerolinea, precio, seguimiento_id,
        )
    except sqlite3.Error as e:
        logger.error("❌ Error al guardar precio: %s", e)


def obtener_historial_precios(seguimiento_id: int, limite: int = 30) -> list[dict]:
    """
    Retorna el historial de precios de un seguimiento,
    ordenado de más reciente a más antiguo.
    """
    try:
        conn = _get_conn()
        cursor = conn.cursor()
        cursor.execute(
            """SELECT * FROM historial_precios
               WHERE seguimiento_id = ?
               ORDER BY fecha_consulta DESC
               LIMIT ?""",
            (seguimiento_id, limite),
        )
        rows = cursor.fetchall()
        conn.close()
        return [dict(row) for row in rows]
    except sqlite3.Error as e:
        logger.error("❌ Error al obtener historial de precios: %s", e)
        return []
