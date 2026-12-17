"""Messages texte libres."""
from telegram import Update
from telegram.ext import ContextTypes

from ..database import db
from .search import perform_search


async def handle_message(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user = update.message.from_user
    db.add_user(user.id, user.username, user.first_name, user.last_name, user.language_code)
    
    if update.message.chat.type in ["group", "supergroup"]:
        if context.bot.username and f"@{context.bot.username}" in update.message.text:
            # Extraire le query après la mention du bot
            query = update.message.text.replace(f"@{context.bot.username}", "").strip()
            if query:
                await perform_search(update, query, context)
            else:
                await update.message.reply_text("❌ Veuillez spécifier un anime après la mention.", parse_mode="HTML")
        return

    query = (update.message.text or "").strip()
    if query:
        await perform_search(update, query, context)
