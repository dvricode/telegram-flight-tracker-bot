"""
╔══════════════════════════════════════════════════════════════════╗
║        💼  Estimación de Extras — Aerolíneas Low-Cost  💼        ║
╚══════════════════════════════════════════════════════════════════╝

Calcula suplementos estimados de equipaje, seguro, asiento, etc.
basándose en los precios medios online de cada aerolínea.

Aerolíneas soportadas:
  Ryanair, EasyJet, Vueling, Iberia, Iberia Express,
  Wizz Air, Norwegian, Transavia, Volotea.
"""

import logging
from config import AIRLINE_EXTRAS, AIRLINE_NAME_MAP

logger = logging.getLogger("FlightBot.Extras")


def normalizar_aerolinea(nombre: str) -> str:
    """
    Normaliza el nombre de la aerolínea para buscar en la tabla de extras.
    Acepta tanto código IATA (FR) como nombre (Ryanair).
    """
    nombre_upper = nombre.upper().strip()

    # Primero intentar como código IATA
    if nombre_upper in AIRLINE_NAME_MAP:
        return AIRLINE_NAME_MAP[nombre_upper]

    # Luego buscar directamente en la tabla
    if nombre_upper in AIRLINE_EXTRAS:
        return nombre_upper

    # Buscar parcialmente
    for key in AIRLINE_EXTRAS:
        if key in nombre_upper or nombre_upper in key:
            return key

    return "DEFAULT"


def obtener_extras_aerolinea(aerolinea: str) -> dict:
    """
    Retorna la tabla de extras disponibles para una aerolínea.

    Returns:
        {
            "aerolinea": "RYANAIR",
            "extras": {
                "maleta_cabina_10kg": 12,
                "maleta_facturada_20kg": 25,
                "seguro": 18,
                ...
            }
        }
    """
    nombre = normalizar_aerolinea(aerolinea)
    extras = AIRLINE_EXTRAS.get(nombre, AIRLINE_EXTRAS["DEFAULT"])

    return {
        "aerolinea": nombre,
        "extras": extras,
    }


def calcular_extras(aerolinea: str, extras_solicitados: list[str]) -> dict:
    """
    Calcula el coste estimado de los extras solicitados.

    Args:
        aerolinea: Nombre o código de la aerolínea
        extras_solicitados: Lista de extras ("maleta", "seguro", "asiento")

    Returns:
        {
            "aerolinea": "RYANAIR",
            "desglose": [
                {"concepto": "Maleta cabina 10kg", "precio": 12},
                {"concepto": "Seguro de viaje", "precio": 18},
            ],
            "total_extras": 30,
        }
    """
    info = obtener_extras_aerolinea(aerolinea)
    nombre = info["aerolinea"]
    tabla = info["extras"]

    desglose = []

    for extra in extras_solicitados:
        extra_lower = extra.lower().strip()

        if "maleta" in extra_lower or "equipaje" in extra_lower or "bag" in extra_lower:
            if "facturada" in extra_lower or "bodega" in extra_lower or "20" in extra_lower or "23" in extra_lower or "25" in extra_lower:
                # Maleta facturada
                for key in tabla:
                    if "facturada" in key:
                        precio = tabla[key]
                        peso = key.split("_")[-1] if "_" in key else ""
                        desglose.append({
                            "concepto": f"Maleta facturada ({peso})",
                            "precio": precio,
                        })
                        break
            else:
                # Maleta de cabina por defecto
                for key in tabla:
                    if "cabina" in key:
                        precio = tabla[key]
                        peso = key.split("_")[-1] if "_" in key else ""
                        desglose.append({
                            "concepto": f"Maleta cabina ({peso})",
                            "precio": precio,
                        })
                        break

        elif "seguro" in extra_lower or "insurance" in extra_lower:
            precio = tabla.get("seguro", 0)
            desglose.append({
                "concepto": "Seguro de viaje",
                "precio": precio,
            })

        elif "asiento" in extra_lower or "seat" in extra_lower:
            precio = tabla.get("asiento", 0)
            desglose.append({
                "concepto": "Selección de asiento",
                "precio": precio,
            })

        elif "priority" in extra_lower or "prioridad" in extra_lower:
            precio = tabla.get("priority", 0)
            if precio:
                desglose.append({
                    "concepto": "Embarque prioritario",
                    "precio": precio,
                })

    total = sum(item["precio"] for item in desglose)

    logger.info(
        "💼 Extras para %s: %s → Total: %.2f€",
        nombre, [d["concepto"] for d in desglose], total,
    )

    return {
        "aerolinea": nombre,
        "desglose": desglose,
        "total_extras": total,
    }


def recalcular_precio_total(
    precio_base: float,
    aerolinea: str,
    extras_solicitados: list[str],
) -> dict:
    """
    Recalcula el precio total del vuelo incluyendo extras.

    Returns:
        {
            "precio_base": 45.0,
            "aerolinea": "RYANAIR",
            "desglose": [...],
            "total_extras": 30.0,
            "precio_total": 75.0,
        }
    """
    extras = calcular_extras(aerolinea, extras_solicitados)

    return {
        "precio_base": precio_base,
        "aerolinea": extras["aerolinea"],
        "desglose": extras["desglose"],
        "total_extras": extras["total_extras"],
        "precio_total": round(precio_base + extras["total_extras"], 2),
    }


def formatear_extras_texto(resultado: dict) -> str:
    """
    Formatea el resultado de recalcular_precio_total como texto para Telegram.
    """
    lineas = [f"💼 *Desglose de precio ({resultado['aerolinea']})*\n"]
    lineas.append(f"   ✈️ Vuelo base: `{resultado['precio_base']:.0f}€`")

    for item in resultado["desglose"]:
        if item["precio"] > 0:
            lineas.append(f"   ➕ {item['concepto']}: `{item['precio']:.0f}€`")
        else:
            lineas.append(f"   ✅ {item['concepto']}: *Incluido*")

    lineas.append(f"\n   🏷️ *TOTAL: `{resultado['precio_total']:.0f}€`*")

    return "\n".join(lineas)
