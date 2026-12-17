"""Boutons de la fiche anime."""
import asyncio

from telegram import InlineKeyboardButton, InlineKeyboardMarkup

from ...services.anilist import get_anime_by_id, get_anime_trailer, get_official_streaming
from ...services.similarity import get_similar_anime
from ...services.streaming import check_streaming_availability
from ...text_utils import escape_html
from ...ui.formatting import format_details, format_similar_list, format_streaming_links, format_studio_info, format_synopsis
from ...ui.keyboards import create_back_button_keyboard, create_similar_animes_keyboard
from ...ui.views import display_anime_with_navigation
from ..common import callback


@callback()
async def on_anime(query, context):
    data = query.data
    anime_id = data.split("_")[1]
    anime = await asyncio.to_thread(get_anime_by_id, anime_id)
    if anime:
        await display_anime_with_navigation(query, anime)
    else:
        await query.message.reply_text("❌ Erreur lors du chargement des détails de l'anime.", parse_mode="HTML")


@callback()
async def on_synopsis(query, context):
    data = query.data
    anime_id = data.split("_")[1]
    anime = await asyncio.to_thread(get_anime_by_id, anime_id)
    if anime:
        synopsis_text = await asyncio.to_thread(format_synopsis, anime)
        reply_markup = create_back_button_keyboard(anime_id)
        await query.message.reply_text(synopsis_text, parse_mode="HTML", reply_markup=reply_markup)
    else:
        await query.message.reply_text("❌ Impossible de charger le synopsis.", parse_mode="HTML")


@callback()
async def on_details(query, context):
    data = query.data
    anime_id = data.split("_")[1]
    anime = await asyncio.to_thread(get_anime_by_id, anime_id)
    if anime:
        details_text = format_details(anime)
        reply_markup = create_back_button_keyboard(anime_id)
        await query.message.reply_text(details_text, parse_mode="HTML", reply_markup=reply_markup)
    else:
        await query.message.reply_text("❌ Impossible de charger les détails.", parse_mode="HTML")


@callback()
async def on_studio(query, context):
    data = query.data
    anime_id = data.split("_")[1]
    anime = await asyncio.to_thread(get_anime_by_id, anime_id)
    if anime:
        studio_text = format_studio_info(anime)
        reply_markup = create_back_button_keyboard(anime_id)
        await query.message.reply_text(studio_text, parse_mode="HTML", reply_markup=reply_markup)
    else:
        await query.message.reply_text("❌ Impossible de charger les infos studio.", parse_mode="HTML")


@callback()
async def on_trailer(query, context):
    data = query.data
    anime_id = data.split("_")[1]
    anime = await asyncio.to_thread(get_anime_by_id, anime_id)
    if anime:
        titre = anime.get("title", "Cet anime")
        trailer = await asyncio.to_thread(get_anime_trailer, anime_id, titre)
        button_text = "▶️ Voir le trailer" if not trailer["is_search"] else "🔎 Rechercher le trailer sur YouTube"
        keyboard = InlineKeyboardMarkup([
            [InlineKeyboardButton(button_text, url=trailer["url"])],
            [InlineKeyboardButton("🔙 Retour", callback_data=f"anime_{anime_id}")],
        ])
        if trailer["is_search"]:
            message = f"🎬 Aucun trailer officiel n’est référencé pour <b>{escape_html(titre)}</b>. Voici une recherche YouTube :"
        else:
            message = f"🎬 <b>Trailer de {escape_html(titre)}</b>"
        await query.message.reply_text(message, parse_mode="HTML", reply_markup=keyboard)
    else:
        await query.message.reply_text("❌ Impossible de charger le trailer.", parse_mode="HTML")


@callback()
async def on_similar(query, context):
    data = query.data
    anime_id = int(data.split("_")[1])
    anime = await asyncio.to_thread(get_anime_by_id, anime_id)
    recs = await asyncio.to_thread(get_similar_anime, anime_id) if anime else None
    if recs is None:
        await query.message.reply_text("❌ Impossible de charger les recommandations.", parse_mode="HTML")
    elif recs:
        await query.message.reply_text(
            format_similar_list(anime, recs),
            parse_mode="HTML",
            reply_markup=create_similar_animes_keyboard(recs, anime_id),
        )
    else:
        await query.message.reply_text(
            "❌ Aucun anime assez proche trouvé.",
            parse_mode="HTML",
            reply_markup=create_back_button_keyboard(anime_id),
        )


@callback()
async def on_streaming(query, context):
    data = query.data
    anime_id = data.split("_")[1]
    anime = await asyncio.to_thread(get_anime_by_id, anime_id)
    if anime:
        # Vérifier la disponibilité sur les sites de streaming
        official = await asyncio.to_thread(get_official_streaming, anime_id)
        streaming_links = await check_streaming_availability(anime.get("title", ""))
        streaming_text = format_streaming_links(anime, streaming_links, official)

        # Créer un clavier avec des boutons de liens
        keyboard = [[InlineKeyboardButton(f"✅ {p['name']}", url=p["url"])] for p in official or []]
        for site_name, url in streaming_links.items():
            keyboard.append([InlineKeyboardButton(site_name, url=url)])

        # Ajouter un bouton retour
        keyboard.append([InlineKeyboardButton("🔙 Retour", callback_data=f"anime_{anime_id}")])

        reply_markup = InlineKeyboardMarkup(keyboard)
        await query.message.reply_text(streaming_text, parse_mode="HTML", reply_markup=reply_markup)
    else:
        await query.message.reply_text("❌ Impossible de charger les liens de streaming.", parse_mode="HTML")
