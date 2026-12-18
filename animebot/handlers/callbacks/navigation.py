"""Pagination, classement et planning."""
import asyncio

from telegram.error import BadRequest

from ...services.anilist import get_anime_by_id, get_top_anime
from ...services.schedule import parse_day, resolve_mal_id
from ...ui.formatting import format_top_anime_list
from ...ui.keyboards import create_search_pagination_keyboard, create_top_anime_keyboard
from ...ui.schedule_view import render_schedule
from ...ui.views import display_anime_with_navigation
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
    """schedule_<jour|today|week>[_<page>]"""
    parts = query.data.split("_")
    day = parse_day(parts[1])        # None = semaine entière
    page = int(parts[2]) if len(parts) > 2 else 1
    text, keyboard = await asyncio.to_thread(render_schedule, day, page)
    try:
        await query.edit_message_text(text, parse_mode="HTML", reply_markup=keyboard)
    except BadRequest as error:
        if "not modified" not in str(error).lower():   # même jour recliqué : rien à changer
            raise


@callback()
async def on_schedule_anime(query, context):
    """sch_<identifiant court> : fiche d'un anime du planning AnimeSchedule."""
    key = int(query.data.split("_")[1])
    mal_id = await asyncio.to_thread(resolve_mal_id, key)
    anime = await asyncio.to_thread(get_anime_by_id, mal_id) if mal_id else None
    if anime:
        await display_anime_with_navigation(query, anime)
    else:
        await query.message.reply_text("❌ Fiche introuvable pour cet anime.", parse_mode="HTML")


@callback()
async def on_noop(query, context):
    pass
