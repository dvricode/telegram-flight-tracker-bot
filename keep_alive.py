"""
Servidor Flask mínimo para mantener el bot vivo en Render/Railway.
"""

from flask import Flask
from threading import Thread

app = Flask(__name__)


@app.route("/")
def home():
    return "✈️ Bot de Vuelos Baratos — Online"


def keep_alive():
    """Arranca el servidor Flask en un hilo separado."""
    Thread(target=lambda: app.run(host="0.0.0.0", port=8080)).start()
