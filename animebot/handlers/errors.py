"""Gestion centralisée des erreurs."""
import logging

from telegram import Update
from telegram.ext import ContextTypes

logger = logging.getLogger(__name__)


async def error_handler(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if "Message is not modified" in str(context.error):
        return
    logger.error(f"Erreur lors du traitement de la mise à jour {update}: {context.error}")
    try:
        if update and getattr(update, "effective_message", None):
            await update.effective_message.reply_text("❌ Une erreur s'est produite. Veuillez réessayer plus tard.", parse_mode="HTML")
    except Exception:
        pass
