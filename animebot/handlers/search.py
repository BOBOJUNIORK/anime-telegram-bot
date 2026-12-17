"""Recherche d'anime, commune aux commandes et aux messages."""
import asyncio

from telegram import Update
from telegram.ext import ContextTypes

from ..services.anilist import search_anime
from ..text_utils import escape_html, search_key
from ..ui.keyboards import create_search_pagination_keyboard
from ..ui.views import display_anime_with_navigation


async def perform_search(update: Update, query: str, context: ContextTypes.DEFAULT_TYPE):
    await update.message.reply_chat_action(action="typing")
    results = await asyncio.to_thread(search_anime, query)
    if not results:
        await update.message.reply_text("❌ Aucun anime trouvé. Essayez avec un autre nom.", parse_mode="HTML")
        return

    context.user_data[f"search_results_{search_key(query)}"] = results
    if len(results) == 1:
        await display_anime_with_navigation(update, results[0])
    else:
        keyboard = create_search_pagination_keyboard(results, 0, search_key(query), "anime")
        await update.message.reply_text(
            f"🔍 {len(results)} animes trouvés pour « {escape_html(query)} » :\nSélectionnez celui qui vous intéresse :",
            parse_mode="HTML",
            reply_markup=keyboard,
        )
