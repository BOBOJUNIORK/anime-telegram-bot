"""Assemblage et lancement du bot."""
import asyncio
import logging

from telegram.ext import Application

from .config import TOKEN
from .handlers import register_handlers

logging.basicConfig(
    format="%(asctime)s - %(name)s - %(levelname)s - %(message)s", 
    level=logging.INFO
)
logging.getLogger("httpx").setLevel(logging.WARNING)


def main():
    if not TOKEN:
        raise RuntimeError("La variable d'environnement TOKEN est manquante.")
    # Sans concurrent_updates, les mises à jour resteraient traitées une par une
    app = Application.builder().token(TOKEN).concurrent_updates(True).build()

    register_handlers(app)

    print("✅ Bot anime lancé…")
    try:
        asyncio.get_event_loop()
    except RuntimeError:
        asyncio.set_event_loop(asyncio.new_event_loop())
    app.run_polling()
