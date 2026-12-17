"""Boutons liés aux personnages."""
import asyncio

from ...services.anilist import get_anime_by_id, get_anime_characters, get_character_by_id
from ...services.nautiljon import get_nautiljon_character_info
from ...ui.formatting import format_anime_characters_list, format_character_bio
from ...ui.keyboards import create_characters_list_keyboard
from ...ui.views import display_character_info
from ..common import callback


@callback()
async def on_anime_characters(query, context):
    data = query.data
    # Afficher les personnages d'un anime
    anime_id = data.split("_")[2]
    anime = await asyncio.to_thread(get_anime_by_id, anime_id)
    if anime:
        characters = await asyncio.to_thread(get_anime_characters, anime_id)
        if characters:
            # Stocker les personnages dans le contexte pour la pagination
            context.user_data[f"anime_chars_{anime_id}"] = characters
            anime_title = anime.get("title", "Cet anime")
            list_text = format_anime_characters_list(anime_title, characters)
            keyboard = create_characters_list_keyboard(characters, anime_id, 0)
            await query.message.reply_text(list_text, parse_mode="HTML", reply_markup=keyboard)
        else:
            await query.message.reply_text("❌ Aucun personnage trouvé pour cet anime.", parse_mode="HTML")
    else:
        await query.message.reply_text("❌ Impossible de charger les personnages.", parse_mode="HTML")


@callback(auto_answer=False)
async def on_characters_page(query, context):
    data = query.data
    # Pagination pour la liste des personnages
    parts = data.split("_")
    anime_id = parts[2]
    page = int(parts[3])

    characters = context.user_data.get(f"anime_chars_{anime_id}", [])
    if characters:
        anime = await asyncio.to_thread(get_anime_by_id, anime_id)
        anime_title = anime.get("title", "Cet anime") if anime else "Cet anime"
        list_text = format_anime_characters_list(anime_title, characters)
        keyboard = create_characters_list_keyboard(characters, anime_id, page)
        await query.edit_message_text(list_text, parse_mode="HTML", reply_markup=keyboard)
        await query.answer()
    else:
        await query.answer("❌ Données de personnages non disponibles.")


@callback()
async def on_character(query, context):
    data = query.data
    # Afficher les détails d'un personnage (version améliorée)
    # character_<id> (recherche) ou character_<id>_<anime_id> (fiche anime)
    parts = data.split("_")
    character_id = int(parts[1])
    anime_id = parts[2] if len(parts) > 2 else None
    character = None
    if not anime_id:
        for key, results in context.user_data.items():
            if key.startswith("character_results_"):
                character = next((c for c in results if c["mal_id"] == character_id), None)
                if character:
                    break
    character = character or await asyncio.to_thread(get_character_by_id, character_id)
    if character:
        await display_character_info(query, character, anime_id)
    else:
        await query.message.reply_text("❌ Erreur lors du chargement des détails du personnage.", parse_mode="HTML")


@callback()
async def on_character_bio(query, context):
    character_id = int(query.data.split("_")[1])
    character = await asyncio.to_thread(get_character_by_id, character_id)
    if not character:
        await query.message.reply_text("❌ Erreur lors du chargement des détails du personnage.", parse_mode="HTML")
        return
    nautiljon_data = await asyncio.to_thread(get_nautiljon_character_info, character.get("name", ""))
    for part in await asyncio.to_thread(format_character_bio, character, nautiljon_data):
        await query.message.reply_text(part, parse_mode="HTML")
