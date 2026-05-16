"""
╔══════════════════════════════════════════════════════════════════╗
║      ✈️  Bot Telegram — Rastreador de Vuelos Baratos  ✈️        ║
║   Ryanair · EasyJet · Vueling · Iberia Express · Wizz Air       ║
╚══════════════════════════════════════════════════════════════════╝

Bot que rastrea precios de vuelos low-cost diariamente,
analiza aeropuertos alternativos y recomienda cuándo comprar.

Autor: David Rico Chica
Stack: Python 3.10+ | python-telegram-bot | SerpApi | Groq/Llama3 | SQLite3
"""

import re
import io
import matplotlib.pyplot as plt
import pandas as pd
import logging
import unicodedata
from datetime import datetime, time as dtime, timezone

from telegram import Update, InlineKeyboardButton, InlineKeyboardMarkup
from telegram.ext import (
    ApplicationBuilder,
    CommandHandler,
    CallbackQueryHandler,
    MessageHandler,
    filters,
    ContextTypes,
)

from config import (
    TELEGRAM_BOT_TOKEN,
    DAILY_REPORT_HOUR,
    DAILY_REPORT_MINUTE,
    CITY_TO_IATA,
    AIRPORT_NAMES,
)
from database import (
    db_init,
    crear_seguimiento,
    obtener_seguimientos_activos,
    obtener_seguimientos_por_chat,
    obtener_seguimiento_por_id,
    desactivar_seguimiento,
    limpiar_expirados,
    guardar_precio,
    obtener_historial_precios,
)
from flight_api import buscar_con_alternativas, explorar_destinos, filtrar_por_horario, get_usage_info, get_remaining_searches
from ai_analyzer import analizar_vuelo, generar_resumen_telegram, parsear_peticion_natural
from extras import recalcular_precio_total, formatear_extras_texto

# ──────────────────────────────────────────────────────────────────
# LOGGING
# ──────────────────────────────────────────────────────────────────
logging.basicConfig(
    format="%(asctime)s │ %(levelname)-8s │ %(name)s │ %(message)s",
    datefmt="%Y-%m-%d %H:%M:%S",
    level=logging.INFO,
)
logger = logging.getLogger("FlightBot")

# ──────────────────────────────────────────────────────────────────
# HELPERS
# ──────────────────────────────────────────────────────────────────

def resolver_iata(texto: str) -> str | None:
    """Convierte nombre de ciudad o código IATA a código IATA, ignorando tildes."""
    # Eliminar tildes y acentos
    t = unicodedata.normalize('NFD', texto).encode('ascii', 'ignore').decode('utf-8')
    t = t.strip().lower()
    if t.upper() in AIRPORT_NAMES:
        return t.upper()
    return CITY_TO_IATA.get(t)


def parsear_fecha(texto: str) -> str | None:
    """Parsea fecha flexible: DD-MM, DD/MM, DD-MM-YYYY → YYYY-MM-DD."""
    t = texto.strip().replace("/", "-")
    hoy = datetime.now()
    try:
        if len(t.split("-")) == 2:
            dia, mes = t.split("-")
            anio = hoy.year
            fecha = datetime(anio, int(mes), int(dia))
            if fecha < hoy:
                fecha = datetime(anio + 1, int(mes), int(dia))
            return fecha.strftime("%Y-%m-%d")
        elif len(t.split("-")) == 3:
            dia, mes, anio = t.split("-")
            if len(anio) == 2:
                anio = "20" + anio
            return datetime(int(anio), int(mes), int(dia)).strftime("%Y-%m-%d")
    except (ValueError, IndexError):
        pass
    return None


def parsear_horario(texto: str) -> tuple[str | None, str | None]:
    """Parsea rango horario: '18:00-22:00' → ('18:00', '22:00')."""
    match = re.match(r"(\d{1,2}:\d{2})\s*-\s*(\d{1,2}:\d{2})", texto)
    if match:
        return match.group(1), match.group(2)
    return None, None


def parsear_mes(texto: str) -> str | None:
    """Convierte nombre de mes a fecha del día 1: 'mayo' → '2026-05-01'."""
    meses = {
        "enero": 1, "febrero": 2, "marzo": 3, "abril": 4,
        "mayo": 5, "junio": 6, "julio": 7, "agosto": 8,
        "septiembre": 9, "octubre": 10, "noviembre": 11, "diciembre": 12,
        "january": 1, "february": 2, "march": 3, "april": 4,
        "may": 5, "june": 6, "july": 7, "august": 8,
        "september": 9, "october": 10, "november": 11, "december": 12,
    }
    t = texto.strip().lower()
    mes_num = meses.get(t)
    if mes_num:
        anio = datetime.now().year
        if mes_num < datetime.now().month:
            anio += 1
        return f"{anio}-{mes_num:02d}-15"
    return None


# ──────────────────────────────────────────────────────────────────
# COMANDOS DEL BOT
# ──────────────────────────────────────────────────────────────────

async def cmd_start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Mensaje de bienvenida."""
    await update.message.reply_text(
        "✈️ *¡Bienvenido al Rastreador de Vuelos Baratos!*\n\n"
        "Soy tu asistente para encontrar los vuelos más baratos "
        "en aerolíneas low-cost como Ryanair, EasyJet, Vueling, "
        "Iberia Express, Wizz Air y más.\n\n"
        "Puedo rastrear precios diariamente, comparar aeropuertos "
        "alternativos y decirte cuándo es el mejor momento para comprar.\n\n"
        "Escribe /help para ver todos los comandos disponibles.",
        parse_mode="Markdown",
    )


async def cmd_help(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Lista de comandos disponibles."""
    await update.message.reply_text(
        "🤖 *GUÍA DEL RASTREADOR DE VUELOS*\n\n"
        "💬 *LENGUAJE NATURAL*\n"
        "Simplemente dime lo que quieres, por ejemplo:\n"
        "_«Quiero ir de Madrid a Roma el 25 de noviembre por la mañana»_\n"
        "_«Vuelo de Málaga a Londres el 10-12-2026 con maleta»_\n\n"
        "🖱️ *MENÚ INTERACTIVO*\n"
        "`/menu` — Abre botones fáciles de usar\n\n"
        "⚙️ *COMANDOS MANUALES*\n"
        "`/vuelo [Origen] [Destino] [Fecha] [Horario]`\n"
        "Rastrea un vuelo diariamente. La fecha debe ser **DD-MM-YYYY** (ej: 15-10-2026) o un mes (ej: octubre).\n"
        "_Ej 1:_ `/vuelo Madrid Paris 15-05-2026 18:00-22:00`\n"
        "_Ej 2:_ `/vuelo AGP Londres 20-11-2026 con maleta`\n\n"
        "`/explorar [Presupuesto] [Fecha]`\n"
        "Descubre destinos baratos para tu presupuesto.\n"
        "_Ej:_ `/explorar 100 15-08-2026`\n\n"
        "📊 *GESTIÓN DE SEGUIMIENTOS*\n"
        "`/status` — Lista de tus rastreos activos y cuota\n"
        "`/parar [id]` — Detiene un rastreo (ej: `/parar 1`)\n"
        "`/grafico [id]` — Gráfica visual de tendencia del precio\n"
        "`/csv [id]` — Descarga historial de precios a Excel\n"
        "`/extras [id] [maleta/seguro]` — Añade extras al precio",
        parse_mode="Markdown",
    )


async def cmd_vuelo(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """
    /vuelo Madrid Paris 15-05 18:00-22:00 [con maleta] [con seguro]
    """
    if not context.args or len(context.args) < 3:
        await update.message.reply_text(
            "❌ Uso: `/vuelo [Origen] [Destino] [Fecha] [Horario]`\n"
            "_Ej:_ `/vuelo Madrid Paris 15-05 18:00-22:00`",
            parse_mode="Markdown",
        )
        return

    args_text = " ".join(context.args)
    args_lower = args_text.lower()

    # Detectar extras
    con_maleta = "maleta" in args_lower or "equipaje" in args_lower or "bag" in args_lower
    con_seguro = "seguro" in args_lower or "insurance" in args_lower

    # Limpiar args de extras
    clean_args = []
    skip_next = False
    for a in context.args:
        al = a.lower()
        if al in ("con", "y"):
            skip_next = True
            continue
        if skip_next or al in ("maleta", "equipaje", "seguro", "insurance", "bag"):
            skip_next = False
            continue
        clean_args.append(a)
        skip_next = False

    if len(clean_args) < 3:
        await update.message.reply_text("❌ Necesito al menos: Origen, Destino y Fecha.")
        return

    # Parsear argumentos
    origen_txt = clean_args[0]
    destino_txt = clean_args[1]
    fecha_txt = clean_args[2]

    hora_min, hora_max = None, None
    if len(clean_args) >= 4:
        hora_min, hora_max = parsear_horario(clean_args[3])

    # Resolver IATA
    origen = resolver_iata(origen_txt)
    destino = resolver_iata(destino_txt)

    if not origen:
        await update.message.reply_text(f"❌ No reconozco el origen: *{origen_txt}*", parse_mode="Markdown")
        return
    if not destino:
        await update.message.reply_text(f"❌ No reconozco el destino: *{destino_txt}*", parse_mode="Markdown")
        return

    fecha = parsear_fecha(fecha_txt) or parsear_mes(fecha_txt)
    if not fecha:
        await update.message.reply_text(
            f"❌ Fecha no válida: *{fecha_txt}*\n"
            "Usa: `15-06`, `15/06/2026` o el nombre del mes (`junio`, `agosto`)",
            parse_mode="Markdown",
        )
        return

    # Comprobar cuota
    if get_remaining_searches() < 3:
        await update.message.reply_text(
            f"⚠️ Cuota de búsquedas casi agotada este mes ({get_usage_info()}).\n"
            "Espera al próximo mes o usa `/status` para ver tus seguimientos.",
            parse_mode="Markdown",
        )
        return

    # Enviar mensaje de espera
    msg = await update.message.reply_text("🔍 Buscando vuelos baratos... Esto puede tardar unos segundos.")

    try:
        # Buscar vuelos + alternativas
        resultado = buscar_con_alternativas(origen, destino, fecha, hora_min, hora_max)

        vuelos_totales = resultado.get("principal", [])
        vuelos_principales = resultado.get("principal_filtrados", vuelos_totales)
        alternativas = resultado.get("alternativas", [])

        # Sin vuelos en absoluto
        if not vuelos_totales:
            await msg.edit_text("😕 No encontré vuelos para esa ruta y fecha. Prueba con otra fecha.")
            return

        # Hay vuelos pero ninguno en el horario pedido
        if hora_min and hora_max and not vuelos_principales:
            horario_txt = f"{hora_min}–{hora_max}"
            await msg.edit_text(
                f"⏰ No encontré vuelos entre las {horario_txt} para esa ruta y fecha.\n"
                f"Hay {len(vuelos_totales)} vuelo(s) disponibles en otros horarios. "
                "Prueba a ampliar el rango horario o quítalo para ver todos."
            )
            return

        mejor = vuelos_principales[0]

        # Crear seguimiento en BD
        chat_id = update.effective_chat.id
        seg_id = crear_seguimiento(
            chat_id=chat_id, origen=origen, destino=destino,
            fecha_vuelo=fecha, hora_min=hora_min, hora_max=hora_max,
            con_maleta=con_maleta, con_seguro=con_seguro,
        )

        seguimiento = {
            "id": seg_id, "origen": origen, "destino": destino,
            "fecha_vuelo": fecha, "hora_min": hora_min, "hora_max": hora_max,
            "con_maleta": con_maleta, "con_seguro": con_seguro,
        }

        # Calcular extras si aplica
        precio_con_extras = None
        extras_list = []
        if con_maleta:
            extras_list.append("maleta")
        if con_seguro:
            extras_list.append("seguro")
        if extras_list:
            precio_con_extras = recalcular_precio_total(
                mejor["precio"], mejor.get("aerolinea", ""), extras_list,
            )

        # Guardar precio en historial
        guardar_precio(
            seguimiento_id=seg_id, precio=mejor["precio"],
            aerolinea=mejor.get("aerolinea", ""),
            codigo_aerolinea=mejor.get("codigo_aerolinea", ""),
            hora_salida=mejor.get("hora_salida", ""),
            hora_llegada=mejor.get("hora_llegada", ""),
            escalas=mejor.get("escalas", 0),
            duracion=mejor.get("duracion", ""),
            precio_con_extras=precio_con_extras["precio_total"] if precio_con_extras else None,
            precio_alt=alternativas[0]["mejor_vuelo"]["precio"] if alternativas else None,
            aeropuerto_alt=alternativas[0]["aeropuerto"]["iata"] if alternativas else None,
        )

        # Analizar con IA
        historial = obtener_historial_precios(seg_id)
        analisis = analizar_vuelo(mejor, alternativas, historial, origen, destino)

        # Generar mensaje
        texto = generar_resumen_telegram(
            seguimiento, mejor, alternativas, analisis, precio_con_extras, es_nuevo=True,
        )

        # Botón de detener
        keyboard = [[InlineKeyboardButton(
            "🛑 Detener seguimiento",
            callback_data=f"stop_{seg_id}",
        )]]
        reply_markup = InlineKeyboardMarkup(keyboard)

        try:
            await msg.edit_text(texto, parse_mode="Markdown", reply_markup=reply_markup)
        except Exception:
            # Fallback: enviar sin Markdown si el formato falla
            await msg.edit_text(texto, reply_markup=reply_markup)

    except Exception as e:
        logger.error("❌ Error en /vuelo: %s", e, exc_info=True)
        try:
            await msg.edit_text(f"❌ Error al buscar vuelos: {e}")
        except Exception:
            pass


async def cmd_extras(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """/extras [id] [maleta/seguro/asiento]"""
    if not context.args or len(context.args) < 2:
        await update.message.reply_text(
            "❌ Uso: `/extras [id] [maleta/seguro/asiento]`\n_Ej:_ `/extras 1 maleta`",
            parse_mode="Markdown",
        )
        return

    try:
        seg_id = int(context.args[0])
    except ValueError:
        await update.message.reply_text("❌ El ID debe ser un número.")
        return

    extras_solicitados = context.args[1:]
    seg = obtener_seguimiento_por_id(seg_id)

    if not seg:
        await update.message.reply_text(f"❌ No encontré el seguimiento #{seg_id}.")
        return

    historial = obtener_historial_precios(seg_id, limite=1)
    if not historial:
        await update.message.reply_text("❌ No hay datos de precio aún para este seguimiento.")
        return

    ultimo = historial[0]
    resultado = recalcular_precio_total(
        ultimo["precio"], ultimo.get("aerolinea", ""), extras_solicitados,
    )
    texto = formatear_extras_texto(resultado)

    await update.message.reply_text(texto, parse_mode="Markdown")


async def cmd_explorar(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """/explorar [presupuesto] [mes/fecha] [origen_opcional]"""
    if not context.args or len(context.args) < 2:
        await update.message.reply_text(
            "❌ Uso: `/explorar [Presupuesto€] [Mes]`\n_Ej:_ `/explorar 150 agosto`",
            parse_mode="Markdown",
        )
        return

    # Parsear presupuesto
    pres_txt = context.args[0].replace("€", "").replace(",", ".")
    try:
        presupuesto = float(pres_txt)
    except ValueError:
        await update.message.reply_text("❌ Presupuesto no válido. Usa un número.")
        return

    # Parsear fecha/mes
    fecha_txt = context.args[1]
    fecha = parsear_mes(fecha_txt) or parsear_fecha(fecha_txt)
    if not fecha:
        await update.message.reply_text(f"❌ No entiendo la fecha/mes: *{fecha_txt}*", parse_mode="Markdown")
        return

    # Origen (opcional, default MAD)
    origen = "MAD"
    if len(context.args) >= 3:
        o = resolver_iata(context.args[2])
        if o:
            origen = o

    msg = await update.message.reply_text(
        f"🌍 Explorando destinos desde {AIRPORT_NAMES.get(origen, origen)} "
        f"con presupuesto de {presupuesto:.0f}€... Esto puede tardar un minuto."
    )

    try:
        destinos = explorar_destinos(origen, presupuesto, fecha)

        if not destinos:
            await msg.edit_text(
                f"😕 No encontré destinos por debajo de {presupuesto:.0f}€ "
                f"desde {AIRPORT_NAMES.get(origen, origen)} para esa fecha.\n"
                "Prueba con un presupuesto mayor o fechas más flexibles."
            )
            return

        lineas = [
            f"🌍 *Destinos baratos desde {AIRPORT_NAMES.get(origen, origen)}*",
            f"💰 Presupuesto: {presupuesto:.0f}€ | 📅 Fecha: {fecha}\n",
        ]

        for i, d in enumerate(destinos, 1):
            medallas = ["🥇", "🥈", "🥉"]
            medalla = medallas[i-1] if i <= 3 else f"{i}."
            v = d["mejor_vuelo"]
            escalas = "Directo ✨" if v.get("escalas", 0) == 0 else f"{v['escalas']} escala(s)"
            lineas.extend([
                f"{medalla} *{d['nombre_destino']}*",
                f"   💰 `{d['precio']:.0f}€` con {d['aerolinea']}",
                f"   🕐 {v.get('hora_salida', '?')} → {v.get('hora_llegada', '?')} ({v.get('duracion', '?')})",
                f"   🔄 {escalas}\n",
            ])

        lineas.append("_Usa_ `/vuelo` _para rastrear cualquiera de estos destinos._")
        await msg.edit_text("\n".join(lineas), parse_mode="Markdown")

    except Exception as e:
        logger.error("❌ Error en /explorar: %s", e, exc_info=True)
        await msg.edit_text(f"❌ Error explorando destinos: {e}")


async def cmd_parar(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """/parar [id]"""
    if not context.args:
        await update.message.reply_text("❌ Uso: `/parar [id]`", parse_mode="Markdown")
        return

    try:
        seg_id = int(context.args[0])
    except ValueError:
        await update.message.reply_text("❌ El ID debe ser un número.")
        return

    seg = obtener_seguimiento_por_id(seg_id)
    if not seg:
        await update.message.reply_text(f"❌ No encontré el seguimiento #{seg_id}.")
        return

    destino_nombre = AIRPORT_NAMES.get(seg["destino"], seg["destino"])
    desactivar_seguimiento(seg_id)

    await update.message.reply_text(
        f"🛑 Entendido. He dejado de rastrear los precios para tu viaje a *{destino_nombre}*.",
        parse_mode="Markdown",
    )


async def cmd_status(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """/status — Muestra seguimientos activos."""
    chat_id = update.effective_chat.id
    seguimientos = obtener_seguimientos_por_chat(chat_id)

    if not seguimientos:
        await update.effective_message.reply_text(
            "📭 No tienes vuelos en seguimiento.\n"
            "Usa `/vuelo` para empezar a rastrear uno.",
            parse_mode="Markdown",
        )
        return

    lineas = [
        f"📊 *Tus vuelos en seguimiento ({len(seguimientos)}):*",
        f"🔎 _Cuota API: {get_usage_info()}_\n",
    ]

    for s in seguimientos:
        origen_n = AIRPORT_NAMES.get(s["origen"], s["origen"])
        destino_n = AIRPORT_NAMES.get(s["destino"], s["destino"])
        extras = []
        if s.get("con_maleta"):
            extras.append("🧳")
        if s.get("con_seguro"):
            extras.append("🛡️")
        extras_str = " ".join(extras) if extras else ""

        hist = obtener_historial_precios(s["id"], limite=1)
        precio_str = f"`{hist[0]['precio']:.0f}€`" if hist else "_sin datos_"

        lineas.append(
            f"  `#{s['id']}` {origen_n} → {destino_n}\n"
            f"      📅 {s['fecha_vuelo']} | 💰 Último: {precio_str} {extras_str}"
        )

    lineas.append("\n_Usa_ `/parar [id]` _para detener un seguimiento._")
    await update.effective_message.reply_text("\n".join(lineas), parse_mode="Markdown")


async def cmd_grafico(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """/grafico [id] — Genera gráfico de tendencia de precios."""
    if not context.args:
        await update.message.reply_text("❌ Uso: `/grafico [id]`", parse_mode="Markdown")
        return
    try:
        seg_id = int(context.args[0])
    except ValueError:
        await update.message.reply_text("❌ El ID debe ser un número.")
        return

    historial = obtener_historial_precios(seg_id)
    if not historial or len(historial) < 2:
        await update.message.reply_text("❌ No hay suficientes datos en el historial para graficar.")
        return

    # Crear gráfico
    fechas = [h["fecha_consulta"][:10] for h in reversed(historial)]
    precios = [h["precio"] for h in reversed(historial)]

    plt.figure(figsize=(8, 4))
    plt.plot(fechas, precios, marker='o', linestyle='-', color='b')
    plt.title(f'Tendencia de Precios - Seguimiento #{seg_id}')
    plt.xlabel('Fecha de Consulta')
    plt.ylabel('Precio (€)')
    plt.grid(True)
    plt.xticks(rotation=45)
    plt.tight_layout()

    # Guardar en buffer
    buf = io.BytesIO()
    plt.savefig(buf, format='png')
    buf.seek(0)
    plt.close()

    await update.message.reply_photo(photo=buf, caption="📈 Evolución de precios")


async def cmd_csv(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """/csv [id] — Exporta el historial a CSV."""
    if not context.args:
        await update.message.reply_text("❌ Uso: `/csv [id]`", parse_mode="Markdown")
        return
    try:
        seg_id = int(context.args[0])
    except ValueError:
        await update.message.reply_text("❌ El ID debe ser un número.")
        return

    historial = obtener_historial_precios(seg_id)
    if not historial:
        await update.message.reply_text("❌ No hay datos en el historial.")
        return

    df = pd.DataFrame(historial)
    csv_str = df.to_csv(index=False)
    
    buf = io.BytesIO(csv_str.encode('utf-8'))
    buf.name = f"historial_vuelo_{seg_id}.csv"
    
    await update.message.reply_document(document=buf, caption="📊 Historial exportado")


# ──────────────────────────────────────────────────────────────────

async def handle_text_message(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Maneja mensajes de texto normal usando NLP."""
    texto = update.message.text
    if not texto or texto.startswith("/"):
        return

    msg = await update.message.reply_text("🤔 Analizando tu mensaje...")
    datos = parsear_peticion_natural(texto)

    if datos and datos.get("es_vuelo") and datos.get("origen") and datos.get("destino"):
        # Construir argumentos para cmd_vuelo
        args = [datos["origen"], datos["destino"]]
        if datos.get("fecha"):
            args.append(datos["fecha"])
        else:
            args.append(datetime.now().strftime("%d-%m"))  # Fallback a hoy/mañana

        if datos.get("hora_min") and datos.get("hora_max"):
            args.append(f"{datos['hora_min']}-{datos['hora_max']}")

        if datos.get("con_maleta"):
            args.append("con maleta")
        if datos.get("con_seguro"):
            args.append("con seguro")

        context.args = args
        await msg.delete()
        await cmd_vuelo(update, context)
    else:
        await msg.edit_text("😕 No he entendido tu mensaje como una búsqueda de vuelo. Prueba a usar `/help`.", parse_mode="Markdown")

async def cmd_menu(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """/menu — Muestra un menú interactivo básico."""
    keyboard = [
        [InlineKeyboardButton("🛫 Buscar Vuelo", callback_data="menu_buscar")],
        [InlineKeyboardButton("📊 Mis Seguimientos", callback_data="menu_status")]
    ]
    reply_markup = InlineKeyboardMarkup(keyboard)
    await update.message.reply_text("👋 ¡Hola! ¿Qué quieres hacer?", reply_markup=reply_markup)


# ──────────────────────────────────────────────────────────────────
# CALLBACK — Botones
# ──────────────────────────────────────────────────────────────────

async def boton_callback(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Maneja los clicks en botones inline."""
    query = update.callback_query
    await query.answer()

    data = query.data
    if data == "menu_buscar":
        await context.bot.send_message(
            chat_id=query.message.chat_id,
            text="Para buscar un vuelo, escríbeme algo como:\n_Quiero ir de Madrid a Roma el 15 de octubre por la mañana_",
            parse_mode="Markdown"
        )
    elif data == "menu_status":
        await cmd_status(update, context)
    elif data.startswith("stop_"):
        try:
            seg_id = int(data.split("_")[1])
            seg = obtener_seguimiento_por_id(seg_id)

            if seg:
                destino_nombre = AIRPORT_NAMES.get(seg["destino"], seg["destino"])
                desactivar_seguimiento(seg_id)
                await query.edit_message_reply_markup(reply_markup=None)
                await context.bot.send_message(
                    chat_id=query.message.chat_id,
                    text=f"🛑 Entendido. He dejado de rastrear los precios para tu viaje a *{destino_nombre}*.",
                    parse_mode="Markdown",
                )
            else:
                await query.edit_message_reply_markup(reply_markup=None)
                await context.bot.send_message(
                    chat_id=query.message.chat_id,
                    text="⚠️ Este seguimiento ya no existe.",
                )
        except Exception as e:
            logger.error("❌ Error en callback botón: %s", e)


# ──────────────────────────────────────────────────────────────────
# REPORTE DIARIO (JobQueue — se ejecuta cada día a las 9:00 AM)
# ──────────────────────────────────────────────────────────────────

async def reporte_diario(context: ContextTypes.DEFAULT_TYPE):
    """Tarea programada: actualiza precios y envía reportes diarios."""
    logger.info("⏰ ═══ REPORTE DIARIO INICIADO ═══")

    # 1. Limpiar expirados
    expirados = limpiar_expirados()
    if expirados:
        logger.info("🧹 %d seguimientos expirados limpiados.", expirados)

    # 2. Procesar seguimientos activos
    seguimientos = obtener_seguimientos_activos()
    logger.info("📊 Procesando %d seguimientos activos.", len(seguimientos))

    for seg in seguimientos:
        try:
            import time
            time.sleep(2)  # Rate limiting entre seguimientos

            resultado = buscar_con_alternativas(
                seg["origen"], seg["destino"], seg["fecha_vuelo"],
                seg.get("hora_min"), seg.get("hora_max"),
            )

            vuelos = resultado.get("principal_filtrados") or resultado.get("principal", [])
            alternativas = resultado.get("alternativas", [])

            if not vuelos:
                logger.warning("⚠️ Sin vuelos para seguimiento #%d", seg["id"])
                continue

            mejor = vuelos[0]

            # Calcular extras
            precio_con_extras = None
            extras_list = []
            if seg.get("con_maleta"):
                extras_list.append("maleta")
            if seg.get("con_seguro"):
                extras_list.append("seguro")
            if extras_list:
                precio_con_extras = recalcular_precio_total(
                    mejor["precio"], mejor.get("aerolinea", ""), extras_list,
                )

            # Guardar en historial
            guardar_precio(
                seguimiento_id=seg["id"], precio=mejor["precio"],
                aerolinea=mejor.get("aerolinea", ""),
                codigo_aerolinea=mejor.get("codigo_aerolinea", ""),
                hora_salida=mejor.get("hora_salida", ""),
                hora_llegada=mejor.get("hora_llegada", ""),
                escalas=mejor.get("escalas", 0),
                duracion=mejor.get("duracion", ""),
                precio_con_extras=precio_con_extras["precio_total"] if precio_con_extras else None,
                precio_alt=alternativas[0]["mejor_vuelo"]["precio"] if alternativas else None,
                aeropuerto_alt=alternativas[0]["aeropuerto"]["iata"] if alternativas else None,
            )

            # Análisis IA
            historial = obtener_historial_precios(seg["id"])
            analisis = analizar_vuelo(mejor, alternativas, historial, seg["origen"], seg["destino"])

            # Generar mensaje
            texto = generar_resumen_telegram(seg, mejor, alternativas, analisis, precio_con_extras)
            
            # Alerta de gran bajada
            if len(historial) >= 2:
                precio_actual = historial[0]["precio"]
                precio_anterior = historial[1]["precio"]
                if precio_actual < precio_anterior:
                    porcentaje = ((precio_anterior - precio_actual) / precio_anterior) * 100
                    if porcentaje >= 10:
                        texto = f"🚨 *¡ATENCIÓN! El precio ha bajado un {porcentaje:.0f}%*\n" + texto

            keyboard = [[InlineKeyboardButton(
                "🛑 Detener seguimiento",
                callback_data=f"stop_{seg['id']}",
            )]]

            await context.bot.send_message(
                chat_id=seg["chat_id"],
                text=texto,
                parse_mode="Markdown",
                reply_markup=InlineKeyboardMarkup(keyboard),
            )

            logger.info("✅ Reporte enviado para #%d (%s→%s)", seg["id"], seg["origen"], seg["destino"])

        except Exception as e:
            logger.error("❌ Error procesando #%d: %s", seg["id"], e, exc_info=True)

    logger.info("⏰ ═══ REPORTE DIARIO COMPLETADO ═══")


# ──────────────────────────────────────────────────────────────────
# MAIN — Arranque del bot
# ──────────────────────────────────────────────────────────────────

def main():
    """Punto de entrada principal."""
    if not TELEGRAM_BOT_TOKEN:
        print("❌ TELEGRAM_BOT_TOKEN no configurado en .env")
        return

    # Inicializar BD
    db_init()

    # Crear aplicación
    app = ApplicationBuilder().token(TELEGRAM_BOT_TOKEN).build()

    # Registrar comandos
    app.add_handler(CommandHandler("start", cmd_start))
    app.add_handler(CommandHandler("help", cmd_help))
    app.add_handler(CommandHandler("vuelo", cmd_vuelo))
    app.add_handler(CommandHandler("extras", cmd_extras))
    app.add_handler(CommandHandler("explorar", cmd_explorar))
    app.add_handler(CommandHandler("parar", cmd_parar))
    app.add_handler(CommandHandler("status", cmd_status))
    app.add_handler(CommandHandler("grafico", cmd_grafico))
    app.add_handler(CommandHandler("csv", cmd_csv))
    app.add_handler(CommandHandler("menu", cmd_menu))
    app.add_handler(CallbackQueryHandler(boton_callback))
    app.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, handle_text_message))

    # Programar reporte diario
    job_queue = app.job_queue
    if job_queue:
        hora_reporte = dtime(
            hour=DAILY_REPORT_HOUR,
            minute=DAILY_REPORT_MINUTE,
            tzinfo=timezone.utc,
        )
        job_queue.run_daily(reporte_diario, time=hora_reporte, name="reporte_diario")
        logger.info("⏰ Reporte diario programado a las %02d:%02d UTC.", DAILY_REPORT_HOUR, DAILY_REPORT_MINUTE)

    logger.info("═" * 60)
    logger.info("✈️  BOT DE VUELOS BARATOS INICIADO")
    logger.info("   API: SerpApi (Google Flights) — %s", get_usage_info())
    logger.info("   Aerolineas: Ryanair, EasyJet, Vueling, Iberia Express...")
    logger.info("   Reporte diario: %02d:%02d UTC", DAILY_REPORT_HOUR, DAILY_REPORT_MINUTE)
    logger.info("═" * 60)

    # Servidor web para mantener vivo en Render
    from keep_alive import keep_alive
    keep_alive()

    # Arrancar (polling)
    app.run_polling(drop_pending_updates=True)


if __name__ == "__main__":
    main()
