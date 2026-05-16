"""
╔══════════════════════════════════════════════════════════════════╗
║       🧠  Analizador IA — Groq/Llama3 Flight Analyst  🧠       ║
╚══════════════════════════════════════════════════════════════════╝

Usa Groq (Llama3) para analizar vuelos y generar recomendaciones
estratégicas: comprar ahora vs esperar, tendencias de precios,
y comparación con aeropuertos alternativos.
"""

import json
import re
import logging
from groq import Groq
from config import GROQ_API_KEY, GROQ_MODEL

logger = logging.getLogger("FlightBot.AI")


def _escape_md(text: str) -> str:
    """Escapa caracteres especiales de Telegram Markdown v1."""
    if not text:
        return ""
    # Escapar _ * ` [ que rompen el Markdown de Telegram
    return re.sub(r'([_*`\[\]])', r'\\\1', str(text))

# ──────────────────────────────────────────────────────────────────
# SYSTEM PROMPT para el Analista de Vuelos
# ──────────────────────────────────────────────────────────────────

SYSTEM_PROMPT = """Eres un analista de vuelos experto y estratega de ahorro.
Tu misión es analizar datos de vuelos y dar recomendaciones accionables.

REGLAS:
- Analiza el precio actual vs historial para detectar tendencias.
- Si el historial muestra bajada de precios, recomienda esperar.
- Si los precios están subiendo o en mínimo histórico, recomienda comprar.
- Evalúa si un aeropuerto alternativo merece la pena (ahorro real vs tiempo extra).
- Sé conciso y directo. Usa datos, no opiniones vagas.
- Responde SIEMPRE en español.
- Responde ÚNICAMENTE con un JSON válido con esta estructura exacta:

{
    "veredicto": "Compra ya" o "Espera X días",
    "razon": "Explicación breve de por qué",
    "tendencia": "bajando" o "subiendo" o "estable" o "sin_datos",
    "consejo_dia": "Sugerencia sobre el mejor día/momento para comprar",
    "analisis_alternativo": "Análisis del aeropuerto alternativo si existe, o null"
}"""


# ──────────────────────────────────────────────────────────────────
# ANÁLISIS CON GROQ
# ──────────────────────────────────────────────────────────────────

def analizar_vuelo(
    vuelo_principal: dict,
    alternativas: list[dict],
    historial: list[dict],
    origen: str = "",
    destino: str = "",
) -> dict | None:
    """
    Envía los datos del vuelo a Groq para obtener un análisis estratégico.

    Args:
        vuelo_principal: Dict con los datos del vuelo más barato
        alternativas: Lista de alternativas (aeropuerto alt + vuelos)
        historial: Historial de precios anteriores del seguimiento

    Returns:
        Dict con veredicto, razón, tendencia, consejo_dia, analisis_alternativo
    """
    if not GROQ_API_KEY:
        logger.error("❌ GROQ_API_KEY no configurada.")
        return None

    # Construir el prompt con los datos
    user_prompt = _construir_prompt_analisis(
        vuelo_principal, alternativas, historial, origen, destino,
    )

    logger.debug("🧠 Enviando análisis a Groq (modelo: %s)...", GROQ_MODEL)

    try:
        client = Groq(api_key=GROQ_API_KEY)

        chat = client.chat.completions.create(
            model=GROQ_MODEL,
            messages=[
                {"role": "system", "content": SYSTEM_PROMPT},
                {"role": "user", "content": user_prompt},
            ],
            response_format={"type": "json_object"},
            temperature=0.3,
            max_tokens=512,
        )

        raw = chat.choices[0].message.content
        logger.debug("🧠 Respuesta Groq: %s", raw)

        resultado = json.loads(raw)

        # Validar campos
        required = {"veredicto", "razon", "tendencia"}
        if not required.issubset(resultado.keys()):
            missing = required - resultado.keys()
            logger.warning("⚠️ Respuesta incompleta de Groq. Faltan: %s", missing)
            return _analisis_fallback(historial)

        return resultado

    except json.JSONDecodeError as e:
        logger.error("❌ Error parseando JSON de Groq: %s", e)
        return _analisis_fallback(historial)
    except Exception as e:
        logger.error("❌ Error contactando Groq: %s", e)
        return _analisis_fallback(historial)


def _construir_prompt_analisis(
    vuelo: dict,
    alternativas: list,
    historial: list,
    origen: str,
    destino: str,
) -> str:
    """Construye el prompt de usuario con todos los datos relevantes."""

    partes = [f"📊 ANÁLISIS DE VUELO: {origen} → {destino}\n"]

    # Vuelo principal
    if vuelo:
        partes.append(
            f"MEJOR VUELO ACTUAL:\n"
            f"- Aerolínea: {vuelo.get('aerolinea', '?')}\n"
            f"- Precio: {vuelo.get('precio', 0):.2f}€\n"
            f"- Horario: {vuelo.get('hora_salida', '?')} → {vuelo.get('hora_llegada', '?')}\n"
            f"- Escalas: {vuelo.get('escalas', 0)}\n"
            f"- Duración: {vuelo.get('duracion', '?')}\n"
        )

    # Alternativas
    if alternativas:
        partes.append("\nAEROPUERTOS ALTERNATIVOS:")
        for alt in alternativas[:2]:
            aero = alt.get("aeropuerto", {})
            mejor = alt.get("mejor_vuelo", {})
            partes.append(
                f"- {aero.get('nombre', '?')} ({aero.get('iata', '?')}): "
                f"{mejor.get('precio', 0):.2f}€ con {mejor.get('aerolinea', '?')}\n"
                f"  Transporte al centro: {aero.get('coste_transporte', '?')}€, "
                f"{aero.get('tiempo_transporte_min', '?')} min\n"
                f"  Ahorro real vs principal: {alt.get('ahorro_real', 0):.2f}€"
            )

    # Historial de precios
    if historial:
        partes.append(f"\nHISTORIAL DE PRECIOS (últimos {len(historial)} días):")
        for h in historial[:10]:
            partes.append(
                f"- {h.get('fecha_consulta', '?')[:10]}: "
                f"{h.get('precio', 0):.2f}€ ({h.get('aerolinea', '?')})"
            )
    else:
        partes.append("\nHISTORIAL: Sin datos anteriores (primera búsqueda).")

    partes.append(
        "\nAnaliza estos datos y dame tu veredicto: ¿comprar ahora o esperar?"
    )

    return "\n".join(partes)


def _analisis_fallback(historial: list) -> dict:
    """
    Análisis básico de fallback cuando Groq no está disponible.
    Usa solo el historial de precios.
    """
    if len(historial) < 2:
        return {
            "veredicto": "Sin datos suficientes",
            "razon": "Es la primera búsqueda, no hay historial para comparar.",
            "tendencia": "sin_datos",
            "consejo_dia": "Los martes y miércoles suelen tener precios más bajos en aerolíneas low-cost.",
            "analisis_alternativo": None,
        }

    # Comparar último precio con el anterior
    ultimo = historial[0].get("precio", 0)
    anterior = historial[1].get("precio", 0)

    if ultimo < anterior:
        tendencia = "bajando"
        veredicto = "Espera 2-3 días"
        razon = f"El precio bajó de {anterior:.0f}€ a {ultimo:.0f}€. Podría seguir bajando."
    elif ultimo > anterior:
        tendencia = "subiendo"
        veredicto = "Compra ya"
        razon = f"El precio subió de {anterior:.0f}€ a {ultimo:.0f}€. Mejor no esperar más."
    else:
        tendencia = "estable"
        veredicto = "Espera 1-2 días"
        razon = "El precio se mantiene estable. Observa otro día."

    return {
        "veredicto": veredicto,
        "razon": razon,
        "tendencia": tendencia,
        "consejo_dia": "Los martes y miércoles suelen tener precios más bajos.",
        "analisis_alternativo": None,
    }


# ──────────────────────────────────────────────────────────────────
# PROCESAMIENTO DE LENGUAJE NATURAL (NLP)
# ──────────────────────────────────────────────────────────────────

def parsear_peticion_natural(texto: str) -> dict | None:
    """
    Usa Groq para extraer origen, destino y fecha de una frase en lenguaje natural.
    Retorna un dict con las claves 'origen', 'destino', 'fecha', 'hora_min', 'hora_max', 'con_maleta', 'con_seguro'.
    """
    if not GROQ_API_KEY:
        return None

    prompt = f"""Extrae los parámetros de búsqueda de vuelos de esta frase: "{texto}"
Responde ÚNICAMENTE con un JSON válido con estas claves:
- "origen": nombre de la ciudad origen (ej. "Málaga")
- "destino": nombre de la ciudad destino (ej. "Roma")
- "fecha": fecha o mes mencionado (ej. "15-10", "octubre"). Si no hay, pon null.
- "hora_min": hora mínima de salida si se menciona (ej. "04:00"). Si no, null.
- "hora_max": hora máxima de salida si se menciona (ej. "10:00"). Si no, null.
- "con_maleta": true si menciona equipaje/maleta, false si no.
- "con_seguro": true si menciona seguro, false si no.
- "es_vuelo": true si parece una petición de vuelo, false si es un saludo o algo irrelevante.
"""
    try:
        client = Groq(api_key=GROQ_API_KEY)
        chat = client.chat.completions.create(
            model=GROQ_MODEL,
            messages=[
                {"role": "system", "content": "Eres un asistente estricto que extrae entidades y devuelve solo JSON."},
                {"role": "user", "content": prompt},
            ],
            response_format={"type": "json_object"},
            temperature=0.1,
            max_tokens=200,
        )
        raw = chat.choices[0].message.content
        return json.loads(raw)
    except Exception as e:
        logger.error("❌ Error en NLP Groq: %s", e)
        return None


# ──────────────────────────────────────────────────────────────────
# GENERADOR DE RESUMEN (Texto formateado para Telegram)
# ──────────────────────────────────────────────────────────────────

def generar_resumen_telegram(
    seguimiento: dict,
    mejor_vuelo: dict,
    alternativas: list[dict],
    analisis: dict,
    precio_con_extras: dict | None = None,
    es_nuevo: bool = False,
) -> str:
    """
    Genera el mensaje formateado con emojis para enviar por Telegram.

    Args:
        seguimiento: Dict del seguimiento activo
        mejor_vuelo: Dict del vuelo más barato encontrado
        alternativas: Lista de alternativas con ahorro real
        analisis: Dict con veredicto de la IA
        precio_con_extras: Dict con desglose de extras (si aplica)
        es_nuevo: True si es la primera búsqueda (rastreo nuevo)

    Returns:
        Texto formateado en Markdown para Telegram.
    """
    from config import AIRPORT_NAMES
    from flight_api import generar_enlace_google_flights

    origen = seguimiento.get("origen", "?")
    destino = seguimiento.get("destino", "?")
    fecha = seguimiento.get("fecha_vuelo", "?")
    nombre_origen = AIRPORT_NAMES.get(origen, origen)
    nombre_destino = AIRPORT_NAMES.get(destino, destino)
    seg_id = seguimiento.get("id", 0)

    # Cabecera
    estado = "🆕 Nuevo rastreo" if es_nuevo else "📊 Actualización diaria"
    lineas = [
        f"✈️ *Rastreo {'Activado' if es_nuevo else 'Activo'}:* {nombre_origen} → {nombre_destino} ({fecha})\n",
        f"📌 *Estado:* {estado}",
        f"🔢 *ID Seguimiento:* `#{seg_id}`\n",
    ]

    # Extras incluidos
    extras_labels = []
    if seguimiento.get("con_maleta"):
        extras_labels.append("maleta")
    if seguimiento.get("con_seguro"):
        extras_labels.append("seguro")
    if extras_labels:
        lineas.append(f"💼 *Extras:* {', '.join(extras_labels)} incluidos en el cálculo\n")

    # Mejor opción
    if mejor_vuelo:
        lineas.append("━━━━━━━━━━━━━━━━━━━━━━━")
        lineas.append("🏆 *La Mejor Opción*\n")

        escalas_txt = "Directo ✨" if mejor_vuelo.get("escalas", 0) == 0 else f"{mejor_vuelo['escalas']} escala(s)"

        if precio_con_extras and precio_con_extras.get("total_extras", 0) > 0:
            lineas.append(
                f"   💰 *Precio Total:* `{precio_con_extras['precio_total']:.0f}€` "
                f"(Vuelo {precio_con_extras['precio_base']:.0f}€ + Extras {precio_con_extras['total_extras']:.0f}€)"
            )
            for item in precio_con_extras.get("desglose", []):
                if item["precio"] > 0:
                    lineas.append(f"      ➕ {item['concepto']}: {item['precio']:.0f}€")
                else:
                    lineas.append(f"      ✅ {item['concepto']}: Incluido")
        else:
            lineas.append(f"   💰 *Precio:* `{mejor_vuelo.get('precio', 0):.0f}€`")

        lineas.extend([
            f"   🛫 *Aerolínea:* {mejor_vuelo.get('aerolinea', '?')}",
            f"   🕐 *Horario:* {mejor_vuelo.get('hora_salida', '?')} → {mejor_vuelo.get('hora_llegada', '?')}",
            f"   ⏱️ *Duración:* {mejor_vuelo.get('duracion', '?')}",
            f"   🔄 *Escalas:* {escalas_txt}",
            f"   🔗 [Ver en Google Flights]({generar_enlace_google_flights(origen, destino, fecha)})",
        ])

    # Alternativa
    if alternativas:
        mejor_alt = alternativas[0]
        aero = mejor_alt.get("aeropuerto", {})
        vuelo_alt = mejor_alt.get("mejor_vuelo", {})
        ahorro_real = mejor_alt.get("ahorro_real", 0)

        if ahorro_real > 0:
            lineas.append("\n━━━━━━━━━━━━━━━━━━━━━━━")
            lineas.append("📍 *Opción Alternativa (Aeropuerto cercano)*\n")
            lineas.append(
                f"   Volar a *{aero.get('nombre', '?')}* sale por "
                f"`{vuelo_alt.get('precio', 0):.0f}€` con {vuelo_alt.get('aerolinea', '?')}"
            )
            transporte_coste = aero.get("coste_transporte")
            transporte_tiempo = aero.get("tiempo_transporte_min")
            if transporte_coste is not None:
                lineas.append(
                    f"   🚌 Transporte al centro: ~{transporte_coste}€, "
                    f"~{transporte_tiempo} min extra"
                )
            lineas.append(f"   💸 *Ahorro real:* `{ahorro_real:.0f}€`")
            lineas.append(f"   🔗 [Ver en Google Flights]({generar_enlace_google_flights(origen, aero.get('iata', '?'), fecha)})")
        elif ahorro_real <= 0:
            lineas.append(
                f"\n📍 _Aeropuerto alternativo ({aero.get('nombre', '?')}) "
                f"no ofrece ahorro real._"
            )

    # Veredicto IA
    if analisis:
        lineas.append("\n━━━━━━━━━━━━━━━━━━━━━━━")

        tendencia = analisis.get("tendencia", "sin_datos")
        tendencia_emoji = {
            "bajando": "📉",
            "subiendo": "📈",
            "estable": "➡️",
            "sin_datos": "❓",
        }.get(tendencia, "❓")

        lineas.extend([
            f"💡 *Veredicto:* {_escape_md(analisis.get('veredicto', '?'))}",
            f"   {tendencia_emoji} Tendencia: {tendencia}",
            f"   📝 {_escape_md(analisis.get('razon', ''))}",
        ])

        consejo = analisis.get("consejo_dia")
        if consejo:
            lineas.append(f"   💡 {_escape_md(consejo)}")

        alt_analisis = analisis.get("analisis_alternativo")
        if alt_analisis:
            lineas.append(f"   📍 {_escape_md(alt_analisis)}")

    # Footer
    lineas.extend([
        "\n━━━━━━━━━━━━━━━━━━━━━━━",
        f"⏰ _Este seguimiento expirará automáticamente el {fecha}._",
        f"📡 _Fuentes: SerpApi (Google Flights), Groq AI_",
    ])

    return "\n".join(lineas)
