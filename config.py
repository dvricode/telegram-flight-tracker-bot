"""
╔══════════════════════════════════════════════════════════════════╗
║          ✈️  Configuración Central — Bot de Vuelos  ✈️          ║
╚══════════════════════════════════════════════════════════════════╝

Constantes, códigos IATA, aeropuertos alternativos,
precios de extras por aerolínea low-cost y carga de entorno.
"""

import os
from dotenv import load_dotenv

load_dotenv()

# ──────────────────────────────────────────────────────────────────
# CREDENCIALES
# ──────────────────────────────────────────────────────────────────
TELEGRAM_BOT_TOKEN = os.getenv("TELEGRAM_BOT_TOKEN", "")
SERPAPI_KEY = os.getenv("SERPAPI_KEY", "")
GROQ_API_KEY = os.getenv("GROQ_API_KEY", "")

# ──────────────────────────────────────────────────────────────────
# PARÁMETROS GENERALES
# ──────────────────────────────────────────────────────────────────
GROQ_MODEL = "llama-3.1-8b-instant"
DAILY_REPORT_HOUR = int(os.getenv("DAILY_REPORT_HOUR", "9"))
DAILY_REPORT_MINUTE = int(os.getenv("DAILY_REPORT_MINUTE", "0"))
DB_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "vuelos.db")

# SerpApi free tier: 250 búsquedas/mes
MONTHLY_SEARCH_LIMIT = int(os.getenv("MONTHLY_SEARCH_LIMIT", "250"))

# ──────────────────────────────────────────────────────────────────
# CÓDIGOS IATA — Ciudades → Aeropuertos
# Se usa para resolver nombres de ciudades a códigos IATA.
# ──────────────────────────────────────────────────────────────────
CITY_TO_IATA = {
    # España
    "madrid":       "MAD",
    "barcelona":    "BCN",
    "malaga":       "AGP",
    "sevilla":      "SVQ",
    "valencia":     "VLC",
    "alicante":     "ALC",
    "bilbao":       "BIO",
    "palma":        "PMI",
    "mallorca":     "PMI",
    "tenerife":     "TFS",
    "gran canaria": "LPA",
    "ibiza":        "IBZ",
    "santiago":     "SCQ",
    "zaragoza":     "ZAZ",
    "murcia":       "RMU",
    "asturias":     "OVD",
    "santander":    "SDR",
    "granada":      "GRX",
    "jerez":        "XRY",
    "jaen":         "GRX",  # Jaén → Granada (aeropuerto más cercano)

    # Europa — Principales
    "paris":        "CDG",
    "londres":      "STN",  # Stansted por defecto (low-cost hub)
    "london":       "STN",
    "roma":         "FCO",
    "rome":         "FCO",
    "milan":        "MXP",
    "milan bergamo":"BGY",
    "bergamo":      "BGY",
    "berlin":       "BER",
    "amsterdam":    "AMS",
    "bruselas":     "BRU",
    "brussels":     "BRU",
    "lisboa":       "LIS",
    "lisbon":       "LIS",
    "oporto":       "OPO",
    "porto":        "OPO",
    "dublin":       "DUB",
    "atenas":       "ATH",
    "athens":       "ATH",
    "viena":        "VIE",
    "vienna":       "VIE",
    "praga":        "PRG",
    "prague":       "PRG",
    "budapest":     "BUD",
    "varsovia":     "WAW",
    "warsaw":       "WAW",
    "cracovia":     "KRK",
    "krakow":       "KRK",
    "estocolmo":    "ARN",
    "stockholm":    "ARN",
    "copenhague":   "CPH",
    "copenhagen":   "CPH",
    "oslo":         "OSL",
    "helsinki":     "HEL",
    "zurich":       "ZRH",
    "ginebra":      "GVA",
    "geneva":       "GVA",
    "niza":         "NCE",
    "nice":         "NCE",
    "marsella":     "MRS",
    "marseille":    "MRS",
    "lyon":         "LYS",
    "napoles":      "NAP",
    "naples":       "NAP",
    "venecia":      "VCE",
    "venice":       "VCE",
    "pisa":         "PSA",
    "bolonia":      "BLQ",
    "bologna":      "BLQ",
    "edimburgo":    "EDI",
    "edinburgh":    "EDI",
    "manchester":   "MAN",
    "marrakech":    "RAK",
    "fez":          "FEZ",
    "tanger":       "TNG",
    "tangier":      "TNG",
}

# ──────────────────────────────────────────────────────────────────
# AEROPUERTOS ALTERNATIVOS (Low-cost)
# Mapa estático: destino principal → alternativos cercanos.
# Evita gastar búsquedas API en descubrimiento dinámico.
# ──────────────────────────────────────────────────────────────────
ALTERNATIVE_AIRPORTS = {
    # Londres
    "STN": ["LTN", "LGW"],
    "LHR": ["STN", "LGW"],
    "LGW": ["STN", "LTN"],
    "LTN": ["STN", "LGW"],
    # París
    "CDG": ["ORY", "BVA"],
    "ORY": ["CDG", "BVA"],
    "BVA": ["ORY", "CDG"],
    # Roma
    "FCO": ["CIA"],
    "CIA": ["FCO"],
    # Milán
    "MXP": ["BGY"],
    "BGY": ["MXP"],
    # Bruselas
    "BRU": ["CRL"],
    "CRL": ["BRU"],
    # Ámsterdam
    "AMS": ["EIN"],
    "EIN": ["AMS"],
    # Varsovia
    "WAW": ["WMI"],
    "WMI": ["WAW"],
    # Estocolmo
    "ARN": ["NYO"],
    "NYO": ["ARN"],
    # Oslo
    "OSL": ["TRF"],
    "TRF": ["OSL"],
}

# ──────────────────────────────────────────────────────────────────
# DESTINOS POPULARES PARA MODO EXPLORAR
# Ciudades baratas frecuentes desde España con low-cost.
# ──────────────────────────────────────────────────────────────────
EXPLORE_DESTINATIONS = [
    "STN", "BGY", "CIA", "BVA", "CRL",  # Hubs low-cost
    "LIS", "OPO", "NAP", "PSA", "BLQ",  # Sur Europa barato
    "RAK", "FEZ", "TNG",                 # Marruecos
    "ATH", "BUD", "PRG", "KRK", "WAW",  # Este Europa
    "BER", "DUB", "EDI", "MRS", "NCE",  # Resto Europa
    "PMI", "IBZ", "TFS", "LPA",          # Islas españolas
]

# ──────────────────────────────────────────────────────────────────
# NOMBRES LEGIBLES DE AEROPUERTOS
# ──────────────────────────────────────────────────────────────────
AIRPORT_NAMES = {
    "MAD": "Madrid Barajas",
    "BCN": "Barcelona El Prat",
    "AGP": "Málaga Costa del Sol",
    "SVQ": "Sevilla San Pablo",
    "VLC": "Valencia",
    "ALC": "Alicante-Elche",
    "BIO": "Bilbao",
    "PMI": "Palma de Mallorca",
    "TFS": "Tenerife Sur",
    "LPA": "Gran Canaria",
    "IBZ": "Ibiza",
    "CDG": "París Charles de Gaulle",
    "ORY": "París Orly",
    "BVA": "París Beauvais (Low-cost)",
    "STN": "Londres Stansted (Low-cost)",
    "LHR": "Londres Heathrow",
    "LGW": "Londres Gatwick",
    "LTN": "Londres Luton (Low-cost)",
    "FCO": "Roma Fiumicino",
    "CIA": "Roma Ciampino (Low-cost)",
    "MXP": "Milán Malpensa",
    "BGY": "Milán Bergamo (Low-cost)",
    "BER": "Berlín Brandenburg",
    "AMS": "Ámsterdam Schiphol",
    "EIN": "Eindhoven (Low-cost)",
    "BRU": "Bruselas Zaventem",
    "CRL": "Bruselas Charleroi (Low-cost)",
    "LIS": "Lisboa",
    "OPO": "Oporto",
    "DUB": "Dublín",
    "ATH": "Atenas",
    "VIE": "Viena",
    "PRG": "Praga",
    "BUD": "Budapest",
    "WAW": "Varsovia Chopin",
    "WMI": "Varsovia Modlin (Low-cost)",
    "KRK": "Cracovia",
    "ARN": "Estocolmo Arlanda",
    "NYO": "Estocolmo Skavsta (Low-cost)",
    "CPH": "Copenhague",
    "OSL": "Oslo Gardermoen",
    "TRF": "Oslo Torp (Low-cost)",
    "HEL": "Helsinki",
    "ZRH": "Zúrich",
    "GVA": "Ginebra",
    "NCE": "Niza",
    "MRS": "Marsella",
    "LYS": "Lyon",
    "NAP": "Nápoles",
    "PSA": "Pisa",
    "BLQ": "Bolonia",
    "VCE": "Venecia Marco Polo",
    "EDI": "Edimburgo",
    "MAN": "Mánchester",
    "RAK": "Marrakech",
    "FEZ": "Fez",
    "TNG": "Tánger",
    "GRX": "Granada",
    "SCQ": "Santiago de Compostela",
    "RMU": "Murcia",
    "OVD": "Asturias",
    "SDR": "Santander",
    "XRY": "Jerez de la Frontera",
    "ZAZ": "Zaragoza",
}

# ──────────────────────────────────────────────────────────────────
# TRANSPORTE TERRESTRE ESTIMADO DESDE AEROPUERTOS ALTERNATIVOS
# {aeropuerto_alternativo: {ciudad_destino: (coste_€, minutos)}}
# ──────────────────────────────────────────────────────────────────
GROUND_TRANSPORT = {
    # Londres
    "STN": {"centro": (12, 50)},   # Stansted Express ~12€, 47 min
    "LTN": {"centro": (15, 45)},   # Luton → centro ~15€, 40 min
    "LGW": {"centro": (12, 35)},   # Gatwick Express ~12€, 30 min
    "LHR": {"centro": (6, 50)},    # Tube ~6€, 50 min
    # París
    "BVA": {"centro": (17, 80)},   # Beauvais bus ~17€, 75 min
    "ORY": {"centro": (10, 35)},   # Orlybus ~10€, 30 min
    "CDG": {"centro": (11, 45)},   # RER B ~11€, 40 min
    # Roma
    "CIA": {"centro": (7, 40)},    # Bus ~7€, 40 min
    "FCO": {"centro": (14, 35)},   # Leonardo Express ~14€, 32 min
    # Milán
    "BGY": {"centro": (7, 60)},    # Bus Bergamo → Milano ~7€, 55 min
    "MXP": {"centro": (13, 50)},   # Malpensa Express ~13€, 50 min
    # Bruselas
    "CRL": {"centro": (17, 60)},   # Bus Charleroi → Bruxelles ~17€, 55 min
    "BRU": {"centro": (10, 20)},   # Tren ~10€, 17 min
    # Países Bajos
    "EIN": {"centro": (25, 90)},   # Tren Eindhoven → Amsterdam ~25€, 80 min
    "AMS": {"centro": (5, 20)},    # Tren ~5€, 15 min
    # Varsovia
    "WMI": {"centro": (5, 50)},    # Bus Modlin → Warsaw ~5€, 45 min
    "WAW": {"centro": (5, 25)},    # Bus/tren ~5€, 25 min
    # Estocolmo
    "NYO": {"centro": (20, 80)},   # Bus Skavsta → Stockholm ~20€, 80 min
    "ARN": {"centro": (12, 20)},   # Arlanda Express ~12€, 20 min
    # Oslo
    "TRF": {"centro": (22, 110)},  # Bus Torp → Oslo ~22€, 100 min
    "OSL": {"centro": (12, 20)},   # Flytoget ~12€, 19 min
}

# ──────────────────────────────────────────────────────────────────
# PRECIOS ESTIMADOS DE EXTRAS POR AEROLÍNEA (€, online, ida)
# Fuente: Webs oficiales aerolíneas, mayo 2026.
# Son estimaciones; los precios reales varían por ruta y fecha.
# ──────────────────────────────────────────────────────────────────
AIRLINE_EXTRAS = {
    "RYANAIR": {
        "maleta_cabina_10kg":  12,
        "maleta_facturada_20kg": 25,
        "seguro": 18,
        "asiento": 6,
        "priority": 8,
    },
    "EASYJET": {
        "maleta_cabina_15kg":  15,
        "maleta_facturada_23kg": 30,
        "seguro": 15,
        "asiento": 8,
    },
    "VUELING": {
        "maleta_cabina_10kg":  18,
        "maleta_facturada_25kg": 35,
        "seguro": 20,
        "asiento": 7,
    },
    "IBERIA": {
        "maleta_cabina_10kg":  0,   # Incluida en tarifa básica
        "maleta_facturada_23kg": 0,  # Incluida normalmente
        "seguro": 22,
        "asiento": 0,
    },
    "IBERIA EXPRESS": {
        "maleta_cabina_10kg":  0,
        "maleta_facturada_23kg": 25,
        "seguro": 20,
        "asiento": 5,
    },
    "WIZZ AIR": {
        "maleta_cabina_10kg":  14,
        "maleta_facturada_20kg": 25,
        "seguro": 16,
        "asiento": 5,
        "priority": 8,
    },
    "NORWEGIAN": {
        "maleta_cabina_10kg":  15,
        "maleta_facturada_20kg": 30,
        "seguro": 18,
        "asiento": 6,
    },
    "TRANSAVIA": {
        "maleta_cabina_10kg":  0,   # Incluida
        "maleta_facturada_20kg": 28,
        "seguro": 15,
        "asiento": 5,
    },
    "VOLOTEA": {
        "maleta_cabina_10kg":  15,
        "maleta_facturada_20kg": 28,
        "seguro": 18,
        "asiento": 5,
    },
    "DEFAULT": {
        "maleta_cabina_10kg":  15,
        "maleta_facturada_20kg": 28,
        "seguro": 18,
        "asiento": 6,
    },
}

# Mapa de nombres de aerolíneas (normalización)
AIRLINE_NAME_MAP = {
    "RYANAIR": "RYANAIR",
    "EASYJET": "EASYJET",
    "VUELING": "VUELING",
    "IBERIA": "IBERIA",
    "IBERIA EXPRESS": "IBERIA EXPRESS",
    "WIZZ AIR": "WIZZ AIR",
    "WIZZAIR": "WIZZ AIR",
    "NORWEGIAN": "NORWEGIAN",
    "TRANSAVIA": "TRANSAVIA",
    "VOLOTEA": "VOLOTEA",
    "AIR EUROPA": "AIR EUROPA",
}
