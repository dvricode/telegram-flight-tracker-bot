"""
╔══════════════════════════════════════════════════════════════════╗
║     ✈️  API de Vuelos — SerpApi Google Flights Wrapper  ✈️      ║
╚══════════════════════════════════════════════════════════════════╝

Busca vuelos baratos usando SerpApi (Google Flights).
Free tier: 250 búsquedas/mes. Incluye control de cuota.
Enfocado en aerolíneas low-cost: Ryanair, EasyJet, Vueling, etc.
"""

import logging
import json
from datetime import datetime, timezone
import urllib.parse

from serpapi import Client
from database import guardar_en_cache, obtener_de_cache

from config import (
    SERPAPI_KEY,
    AIRPORT_NAMES,
    GROUND_TRANSPORT,
    EXPLORE_DESTINATIONS,
    MONTHLY_SEARCH_LIMIT,
    ALTERNATIVE_AIRPORTS,
)

logger = logging.getLogger("FlightBot.API")

# ──────────────────────────────────────────────────────────────────
# CONTROL DE CUOTA MENSUAL
# ──────────────────────────────────────────────────────────────────
_usage = {"count": 0, "month": datetime.now().month}


def _get_usage_count() -> int:
    """Devuelve búsquedas usadas este mes."""
    if _usage["month"] != datetime.now().month:
        _usage["count"] = 0
        _usage["month"] = datetime.now().month
    return _usage["count"]


def _increment_usage():
    """Incrementa el contador de búsquedas."""
    if _usage["month"] != datetime.now().month:
        _usage["count"] = 0
        _usage["month"] = datetime.now().month
    _usage["count"] += 1


def get_remaining_searches() -> int:
    """Búsquedas restantes este mes."""
    return max(0, MONTHLY_SEARCH_LIMIT - _get_usage_count())


def get_usage_info() -> str:
    """Resumen de uso para mostrar al usuario."""
    used = _get_usage_count()
    remaining = MONTHLY_SEARCH_LIMIT - used
    return f"{used}/{MONTHLY_SEARCH_LIMIT} usadas ({remaining} restantes)"


# ──────────────────────────────────────────────────────────────────
# BÚSQUEDA DE VUELOS CON SERPAPI
# ──────────────────────────────────────────────────────────────────

def _search_flights(origen: str, destino: str, fecha: str) -> dict:
    """
    Realiza una búsqueda en Google Flights vía SerpApi.
    Usa caché local de 1 hora para ahorrar cuota.
    """
    cached = obtener_de_cache(origen, destino, fecha)
    if cached:
        logger.info("🔍 SerpApi (CACHÉ): %s → %s (%s)", origen, destino, fecha)
        return json.loads(cached)

    if get_remaining_searches() <= 0:
        logger.warning("⚠️ Cuota mensual agotada (%d/%d)", _get_usage_count(), MONTHLY_SEARCH_LIMIT)
        return {}

    logger.info("🔍 SerpApi: %s → %s (%s) [Cuota: %s]", origen, destino, fecha, get_usage_info())

    try:
        client = Client(api_key=SERPAPI_KEY)
        results = client.search({
            "engine": "google_flights",
            "departure_id": origen,
            "arrival_id": destino,
            "outbound_date": fecha,
            "type": "2",          # Solo ida (one-way)
            "currency": "EUR",
            "hl": "es",           # Español
            "gl": "es",           # España
        })

        results_dict = results.as_dict() if hasattr(results, 'as_dict') else dict(results)
        
        # Guardar en caché y contar uso
        guardar_en_cache(origen, destino, fecha, json.dumps(results_dict))
        _increment_usage()
        return results_dict

    except Exception as e:
        logger.error("❌ Error SerpApi: %s", e)
        return {}


def _parsear_vuelo(flight_group: dict) -> dict:
    """Parsea un grupo de vuelos de la respuesta de SerpApi."""
    try:
        segments = flight_group.get("flights", [])
        if not segments:
            return {}

        precio = flight_group.get("price", 0)
        primer_seg = segments[0]
        ultimo_seg = segments[-1]

        # Datos de salida
        departure = primer_seg.get("departure_airport", {})
        arrival = ultimo_seg.get("arrival_airport", {})

        hora_salida = departure.get("time", "?")
        hora_llegada = arrival.get("time", "?")
        origen_iata = departure.get("id", "?")
        destino_iata = arrival.get("id", "?")

        # Aerolínea
        aerolinea = primer_seg.get("airline", "?")

        # Duración total
        duracion_min = flight_group.get("total_duration", 0)
        horas = duracion_min // 60
        mins = duracion_min % 60
        duracion_fmt = f"{horas}h {mins}m" if horas else f"{mins}m"

        # Escalas
        escalas = len(segments) - 1
        layovers = flight_group.get("layovers", [])

        return {
            "precio": precio,
            "moneda": "EUR",
            "aerolinea": aerolinea.upper(),
            "hora_salida": hora_salida,
            "hora_llegada": hora_llegada,
            "origen": origen_iata,
            "destino": destino_iata,
            "escalas": escalas,
            "duracion": duracion_fmt,
            "duracion_min": duracion_min,
            "layovers": layovers,
        }
    except Exception as e:
        logger.warning("⚠️ Error parseando vuelo: %s", e)
        return {}

def generar_enlace_google_flights(origen: str, destino: str, fecha: str) -> str:
    """Genera un enlace directo a Google Flights."""
    q = f"Flights to {destino} from {origen} on {fecha}"
    return f"https://www.google.com/travel/flights?q={urllib.parse.quote(q)}"


# ──────────────────────────────────────────────────────────────────
# FUNCIONES PÚBLICAS
# ──────────────────────────────────────────────────────────────────

def buscar_vuelos(origen: str, destino: str, fecha: str) -> list[dict]:
    """
    Busca vuelos de ida entre dos aeropuertos.
    Consume 1 búsqueda de SerpApi.

    Returns:
        Lista de vuelos ordenados por precio.
    """
    results = _search_flights(origen, destino, fecha)
    if not results:
        return []

    vuelos = []

    # best_flights = los "mejores" según Google
    for fg in results.get("best_flights", []):
        v = _parsear_vuelo(fg)
        if v and v.get("precio"):
            vuelos.append(v)

    # other_flights = el resto de opciones
    for fg in results.get("other_flights", []):
        v = _parsear_vuelo(fg)
        if v and v.get("precio"):
            vuelos.append(v)

    vuelos.sort(key=lambda v: v["precio"])

    logger.info(
        "✅ %d vuelos encontrados %s→%s (mas barato: %s)",
        len(vuelos), origen, destino,
        f"{vuelos[0]['precio']}EUR" if vuelos else "N/A",
    )
    return vuelos


def filtrar_por_horario(
    vuelos: list[dict],
    hora_min: str | None,
    hora_max: str | None,
) -> list[dict]:
    """Filtra vuelos por rango horario de salida (HH:MM o HH:MM AM/PM)."""
    if not hora_min and not hora_max:
        return vuelos

    def _to_dec(h: str) -> float | None:
        """
        Convierte una hora a decimal (ej: '14:30' → 14.5, '2:30 PM' → 14.5).
        Devuelve None si no se puede parsear (vuelo se excluye del filtro).
        """
        if not h or h == "?":
            return None
        h = h.strip()
        # Formato 12h con AM/PM: "10:20 PM", "6:05 AM", "10:20PM"
        for fmt in ("%I:%M %p", "%I:%M%p"):
            try:
                t = datetime.strptime(h.upper(), fmt)
                return t.hour + t.minute / 60.0
            except ValueError:
                pass
        # Formato 24h: "22:20", "06:05"
        try:
            parts = h.split(":")
            return int(parts[0]) + int(parts[1][:2]) / 60.0
        except (ValueError, IndexError):
            pass
        return None

    min_d = _to_dec(hora_min) if hora_min else 0.0
    max_d = _to_dec(hora_max) if hora_max else 24.0

    filtrados = []
    for v in vuelos:
        dec = _to_dec(v.get("hora_salida", ""))
        if dec is None:
            logger.warning("⚠️ No se pudo parsear hora_salida='%s', vuelo excluido del filtro", v.get("hora_salida"))
            continue
        logger.debug("🕐 hora_salida=%s → %.2f | rango [%.2f, %.2f] → %s",
                     v.get("hora_salida"), dec, min_d, max_d,
                     "✅" if min_d <= dec <= max_d else "❌")
        if min_d <= dec <= max_d:
            filtrados.append(v)

    logger.info("🕐 Filtro horario %s–%s: %d/%d vuelos pasan", hora_min, hora_max, len(filtrados), len(vuelos))
    return filtrados


def buscar_con_alternativas(
    origen: str,
    destino: str,
    fecha: str,
    hora_min: str | None = None,
    hora_max: str | None = None,
) -> dict:
    """
    Búsqueda principal + aeropuertos alternativos.
    Consume 1 búsqueda para principal + 1 por cada alternativo (max 2).
    Total máximo: 3 búsquedas por llamada.
    """
    resultado = {"principal": [], "principal_filtrados": [], "alternativas": []}

    # 1. Destino principal (1 búsqueda)
    vuelos_principal = buscar_vuelos(origen, destino, fecha)
    resultado["principal"] = vuelos_principal
    resultado["principal_filtrados"] = filtrar_por_horario(vuelos_principal, hora_min, hora_max)

    precio_ref = vuelos_principal[0]["precio"] if vuelos_principal else 0

    # 2. Aeropuertos alternativos (máximo 2 búsquedas extra)
    alternativas_iata = ALTERNATIVE_AIRPORTS.get(destino, [])

    for alt_iata in alternativas_iata[:2]:
        if get_remaining_searches() <= 10:  # Reservar cuota
            logger.info("⚠️ Cuota baja, saltando alternativos")
            break

        vuelos_alt = buscar_vuelos(origen, alt_iata, fecha)
        if not vuelos_alt:
            continue

        mejor_alt = vuelos_alt[0]
        ahorro_bruto = precio_ref - mejor_alt["precio"] if precio_ref else 0

        # Info transporte terrestre
        transporte = GROUND_TRANSPORT.get(alt_iata, {}).get("centro")
        coste_transp = transporte[0] if transporte else 0
        tiempo_transp = transporte[1] if transporte else 0
        ahorro_real = ahorro_bruto - coste_transp

        resultado["alternativas"].append({
            "aeropuerto": {
                "iata": alt_iata,
                "nombre": AIRPORT_NAMES.get(alt_iata, alt_iata),
                "coste_transporte": coste_transp,
                "tiempo_transporte_min": tiempo_transp,
            },
            "vuelos": vuelos_alt,
            "mejor_vuelo": mejor_alt,
            "ahorro_vs_principal": round(ahorro_bruto, 2),
            "ahorro_real": round(ahorro_real, 2),
        })

    resultado["alternativas"].sort(key=lambda a: a["ahorro_real"], reverse=True)
    return resultado


def explorar_destinos(
    origen: str,
    presupuesto: float,
    fecha: str,
    max_destinos: int = 3,
) -> list[dict]:
    """
    Busca destinos baratos dentro del presupuesto.
    Limita búsquedas para no agotar cuota: máximo 8 destinos probados.
    """
    logger.info("🌍 Explorar: %s con %.0fEUR (%s)", origen, presupuesto, fecha)

    destinos_encontrados = []
    buscados = 0
    max_busquedas = min(8, get_remaining_searches() - 10)  # Reservar 10

    for destino_iata in EXPLORE_DESTINATIONS:
        if destino_iata == origen or buscados >= max_busquedas:
            continue

        vuelos = buscar_vuelos(origen, destino_iata, fecha)
        buscados += 1

        if not vuelos:
            continue

        mejor = vuelos[0]
        if mejor["precio"] <= presupuesto:
            destinos_encontrados.append({
                "destino": destino_iata,
                "nombre_destino": AIRPORT_NAMES.get(destino_iata, destino_iata),
                "mejor_vuelo": mejor,
                "precio": mejor["precio"],
                "aerolinea": mejor["aerolinea"],
                "todos_vuelos": vuelos[:3],
            })

    destinos_encontrados.sort(key=lambda d: d["precio"])
    logger.info("🌍 Explorar: %d destinos en presupuesto (%d buscados)", len(destinos_encontrados), buscados)
    return destinos_encontrados[:max_destinos]
