"""Pagination, classement et planning."""
import asyncio
from datetime import datetime

from ...services.anilist import get_schedule, get_top_anime
from ...ui.formatting import format_schedule, format_top_anime_list
from ...ui.keyboards import create_schedule_keyboard, create_search_pagination_keyboard, create_top_anime_keyboard
from ..common import callback


@callback()
async def on_search_page(query, context):
    data = query.data
    parts = data.split("_")
    if len(parts) >= 4:
        search_type = parts[1]
        search_query = "_".join(parts[2:-1])
        page = int(parts[-1])

        if search_type == "anime":
            stored_key = f"search_results_{search_query}"
            if f"season_results_{search_query}" in context.user_data:
                stored_key = f"season_results_{search_query}"
            results = context.user_data.get(stored_key, [])
            if results:
                keyboard = create_search_pagination_keyboard(results, page, search_query, "anime")
                await query.edit_message_reply_markup(reply_markup=keyboard)
        elif search_type == "character":
            stored_key = f"character_results_{search_query}"
            results = context.user_data.get(stored_key, [])
            if results:
                keyboard = create_search_pagination_keyboard(results, page, search_query, "character")
                await query.edit_message_reply_markup(reply_markup=keyboard)


@callback(auto_answer=False)
async def on_top(query, context):
    data = query.data
    # Gestion des top animes
    parts = data.split("_")
    if len(parts) >= 3:
        filter_type = parts[1]
        page = int(parts[2])

        anime_list, total_pages = await asyncio.to_thread(get_top_anime, filter_type, page)

        if anime_list:
            text = format_top_anime_list(anime_list, filter_type, page, total_pages)
            keyboard = create_top_anime_keyboard(filter_type, page, total_pages)
            await query.edit_message_text(text, parse_mode="HTML", reply_markup=keyboard)
            await query.answer()
        else:
            await query.answer("❌ Impossible de charger les top animes.")


@callback()
async def on_schedule(query, context):
    data = query.data
    # Gestion du planning
    day = data.split("_")[1]

    if day == "today":
        today = datetime.now().strftime("%A").lower()
        day = today
    elif day == "week":
        day = None

    schedule = await asyncio.to_thread(get_schedule, day)
    text = format_schedule(schedule, day)
    keyboard = create_schedule_keyboard()

    await query.edit_message_text(text, parse_mode="HTML", reply_markup=keyboard)


@callback()
async def on_noop(query, context):
    pass
