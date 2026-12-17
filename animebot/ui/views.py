"""Envoi des fiches anime et personnage."""
import asyncio
import logging

from telegram import Update

from ..services.nautiljon import get_nautiljon_character_info
from .formatting import format_anime_basic_info, format_character_info
from .keyboards import create_anime_navigation_keyboard, create_character_keyboard

logger = logging.getLogger(__name__)


async def display_character_info(update_or_query, character, anime_id=None):
    # Reçoit un Update (commande) ou un CallbackQuery (bouton)
    if isinstance(update_or_query, Update):
        message = update_or_query.effective_message
    else:
        message = update_or_query.message

    # Récupérer les données Nautiljon pour enrichir la description
    nautiljon_data = await asyncio.to_thread(get_nautiljon_character_info, character.get("name", ""))
    info_text, was_cut = await asyncio.to_thread(format_character_info, character, nautiljon_data)
    reply_markup = create_character_keyboard(character.get("mal_id"), anime_id, was_cut)

    image_url = ((character.get("images") or {}).get("jpg") or {}).get("image_url")
    if image_url:
        await message.reply_photo(photo=image_url, caption=info_text, parse_mode="HTML", reply_markup=reply_markup)
    else:
        await message.reply_text(info_text, parse_mode="HTML", reply_markup=reply_markup)


async def display_anime_with_navigation(update_or_query, anime, edit_message=False):
    # Reçoit un Update (commande) ou un CallbackQuery (bouton). Dans le second cas,
    # message.from_user est le bot : il faut prendre query.from_user.
    if isinstance(update_or_query, Update):
        query = update_or_query.callback_query
        message = query.message if query else update_or_query.message
        user = query.from_user if query else message.from_user
    else:
        query = update_or_query
        message = query.message
        user = query.from_user
    user_id = user.id if user else None
    
    # Gérer correctement l'URL de l'image
    images = anime.get("images", {})
    image_url = None
    if images.get('jpg'):
        image_url = images['jpg'].get('large_image_url') or images['jpg'].get('image_url')
    
    caption = format_anime_basic_info(anime, user_id)
    keyboard = create_anime_navigation_keyboard(anime["mal_id"], user_id)

    try:
        if edit_message and query:
            # En cas d'édition, on renvoie un nouveau message si l'API refuse l'edit
            await query.edit_message_caption(caption=caption, parse_mode="HTML", reply_markup=keyboard)
        else:
            if image_url:
                await message.reply_photo(photo=image_url, caption=caption, parse_mode="HTML", reply_markup=keyboard)
            else:
                await message.reply_text(caption, parse_mode="HTML", reply_markup=keyboard)
    except Exception as e:
        logger.error(f"Erreur lors de l'affichage de l'anime: {e}")
        if image_url:
            await message.reply_photo(photo=image_url, caption=caption, parse_mode="HTML", reply_markup=keyboard)
        else:
            await message.reply_text(caption, parse_mode="HTML", reply_markup=keyboard)
