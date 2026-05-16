# ✈️ Telegram Flight Tracker Bot (V2.0)

Un bot de Telegram avanzado diseñado para encontrar y monitorizar los precios de vuelos más baratos en aerolíneas low-cost (Ryanair, EasyJet, Vueling, Iberia Express, Wizz Air).

Desarrollado en Python, utiliza **SerpApi** (Google Flights) para extraer datos de vuelos y **Groq (Llama3)** para procesar lenguaje natural, analizar tendencias de precios y generar recomendaciones estratégicas.

## ✨ Funcionalidades Principales

*   **Procesamiento de Lenguaje Natural (NLP):** Pide vuelos hablando de forma natural (ej: _"vuelo de málaga a roma el 15 de octubre por la mañana"_).
*   **Seguimiento de Precios Diario:** El bot ejecuta un reporte cada mañana para verificar si el precio de tu vuelo ha subido o bajado.
*   **Análisis de Aeropuertos Alternativos:** Compara automáticamente los precios con aeropuertos cercanos, calculando el coste y tiempo de transporte terrestre para determinar si el ahorro es real.
*   **Sistema de Caché Inteligente (SQLite):** Las búsquedas se guardan durante 1 hora para no consumir cuota de API en búsquedas repetidas.
*   **Alertas de Caída de Precio:** Te notifica automáticamente si detecta una bajada mayor al 10% en el precio de tu vuelo de un día para otro.
*   **Gráficos y Exportación:** Genera gráficas de tendencia (`/grafico`) y exporta el historial en Excel (`/csv`).
*   **Menú Interactivo:** Usa `/menu` para utilizar botones en lugar de comandos.
*   **Enlaces de Compra Directa:** Cada vuelo reportado incluye un enlace directo a Google Flights con tu ruta y fecha precargadas.

## 🛠️ Tecnologías

*   **Python 3.10+**
*   `python-telegram-bot` (Telegram Bot API wrapper + JobQueue)
*   `serpapi` (Motor de búsqueda de Google Flights)
*   `groq` (Motor de IA ultra-rápido Llama3)
*   `sqlite3` (Base de datos local y sistema de caché)
*   `matplotlib` & `pandas` (Análisis de datos y gráficos)
*   `flask` (Servidor web para keep-alive en hosting gratuito)

## 🚀 Despliegue en Render (Gratis 24/7)

El bot está preparado para desplegarse gratuitamente en [Render](https://render.com) usando su servicio web.

1.  Haz un Fork o clona el repositorio.
2.  Crea un nuevo **Web Service** en Render conectado a tu repo de GitHub.
3.  **Build Command:** `pip install -r requirements.txt`
4.  **Start Command:** `python bot.py`
5.  Configura las siguientes **Environment Variables** en Render:

    | Variable | Descripción |
    | :--- | :--- |
    | `TELEGRAM_BOT_TOKEN` | Token de tu bot proporcionado por BotFather |
    | `SERPAPI_KEY` | API Key de SerpApi (plan gratuito: 250 req/mes) |
    | `GROQ_API_KEY` | API Key de Groq |
    | `DAILY_REPORT_HOUR` | Hora del reporte diario en UTC (ej: `7`) |
    | `DAILY_REPORT_MINUTE` | Minuto del reporte diario (ej: `0`) |

6.  Para evitar que Render duerma la aplicación tras 15 minutos de inactividad, configura un monitor gratuito en [UptimeRobot](https://uptimerobot.com) que haga ping cada 5 minutos a la URL que te asigna Render (ej: `https://tu-bot.onrender.com`).

## ⚙️ Uso

Puedes interactuar con el bot mediante lenguaje natural, o usando los comandos manuales:

*   `/menu` — Abre el menú interactivo básico.
*   `/vuelo [Origen] [Destino] [Fecha] [Horario]` — Rastrea un vuelo. La fecha debe estar en formato **DD-MM-YYYY** (ej: 15-10-2026).
*   `/explorar [Presupuesto] [Fecha]` — Descubre destinos baratos para tu presupuesto y fecha.
*   `/status` — Muestra la lista de tus rastreos activos y el consumo de la cuota de SerpApi.
*   `/grafico [id]` — Envía una imagen con la gráfica de tendencias del precio a lo largo del tiempo.
*   `/csv [id]` — Descarga todo tu historial en un archivo CSV exportable.
*   `/parar [id]` — Detiene un rastreo específico.

---
_Desarrollado para optimizar ahorros y combatir precios dinámicos._
