"""Boutons du profil."""
import asyncio

from telegram import InlineKeyboardButton, InlineKeyboardMarkup

from ...database import db
from ...services.anilist import get_anime_by_id
from ...services.recommendations import get_personal_recommendations
from ...text_utils import decode_html_entities, escape_html
from ...ui.formatting import format_user_stats
from ...ui.keyboards import create_profile_keyboard, create_watchlist_keyboard
from ..common import callback


@callback()
async def on_profile_menu(query, context):
    keyboard = create_profile_keyboard()
    await query.message.edit_text(
        "👤 <b>Votre Profil Anime</b>\n\nSélectionnez une option:",
        parse_mode="HTML",
        reply_markup=keyboard
    )


@callback()
async def on_profile_favorites(query, context):
    user_id = query.from_user.id
    favorites = db.get_favorites(user_id)
    if not favorites:
        await query.message.edit_text(
            "❤️ <b>Vos Favoris</b>\n\nVous n'avez aucun anime dans vos favoris.",
            parse_mode="HTML",
            reply_markup=InlineKeyboardMarkup([[InlineKeyboardButton("🔙 Retour", callback_data="profile_main")]])
        )
        return

    text = "❤️ <b>Vos Favoris</b>\n\n"
    for i, anime_id in enumerate(favorites[:10], 1):  # Limiter à 10
        anime = await asyncio.to_thread(get_anime_by_id, anime_id)
        if anime:
            title = escape_html(decode_html_entities(anime.get("title", "Titre inconnu")))
            text += f"{i}. {title}\n"

    if len(favorites) > 10:
        text += f"\n... et {len(favorites) - 10} autres"

    keyboard = InlineKeyboardMarkup([[InlineKeyboardButton("🔙 Retour", callback_data="profile_main")]])
    await query.message.edit_text(text, parse_mode="HTML", reply_markup=keyboard)


@callback()
async def on_profile_watchlist(query, context):
    keyboard = create_watchlist_keyboard()
    await query.message.edit_text(
        "📋 <b>Votre Liste de Visionnage</b>\n\nSélectionnez une catégorie:",
        parse_mode="HTML",
        reply_markup=keyboard
    )


@callback()
async def on_watchlist_category(query, context):
    data = query.data
    user_id = query.from_user.id
    status = data.split("_")[1]
    status_map = {
        "plan": "plan_to_watch",
        "watch": "watching",
        "comp": "completed",
        "drop": "dropped"
    }

    watchlist = db.get_watchlist(user_id, status_map[status])
    if not watchlist:
        status_names = {
            "plan_to_watch": "📥 À regarder",
            "watching": "👁️ En cours",
            "completed": "✅ Terminés",
            "dropped": "❌ Abandonnés"
        }

        await query.message.edit_text(
            f"{status_names[status_map[status]]}\n\nAucun anime dans cette catégorie.",
            parse_mode="HTML",
            reply_markup=InlineKeyboardMarkup([[InlineKeyboardButton("🔙 Retour", callback_data="profile_watchlist")]])
        )
        return

    status_names = {
        "plan": "📥 À regarder",
        "watch": "👁️ En cours",
        "comp": "✅ Terminés",
        "drop": "❌ Abandonnés"
    }

    text = f"{status_names[status]}\n\n"
    for i, item in enumerate(watchlist[:10], 1):  # Limiter à 10
        anime = await asyncio.to_thread(get_anime_by_id, item['anime_id'])
        if anime:
            title = escape_html(decode_html_entities(anime.get("title", "Titre inconnu")))
            text += f"{i}. {title}"
            if item.get('progress'):
                text += f" ({item['progress']}/{anime.get('episodes') or '?'})"
            if item.get('score'):
                text += f" ⭐ {item['score']}"
            text += "\n"

    if len(watchlist) > 10:
        text += f"\n... et {len(watchlist) - 10} autres"

    keyboard = InlineKeyboardMarkup([[InlineKeyboardButton("🔙 Retour", callback_data="profile_watchlist")]])
    await query.message.edit_text(text, parse_mode="HTML", reply_markup=keyboard)


@callback()
async def on_profile_stats(query, context):
    user_id = query.from_user.id
    stats_text = format_user_stats(user_id)
    keyboard = InlineKeyboardMarkup([[InlineKeyboardButton("🔙 Retour", callback_data="profile_main")]])
    await query.message.edit_text(stats_text, parse_mode="HTML", reply_markup=keyboard)


@callback()
async def on_profile_achievements(query, context):
    user_id = query.from_user.id
    achievements = db.get_achievements(user_id)
    if not achievements:
        await query.message.edit_text(
            "🏆 <b>Vos Achievements</b>\n\nVous n'avez pas encore débloqué d'achievements.",
            parse_mode="HTML",
            reply_markup=InlineKeyboardMarkup([[InlineKeyboardButton("🔙 Retour", callback_data="profile_main")]])
        )
        return

    text = "🏆 <b>Vos Achievements</b>\n\n"
    for i, achievement in enumerate(achievements, 1):
        text += f"{i}. {achievement['name']}\n"
        text += f"   <i>Débloqué le {achievement['achieved_at'][:10]}</i>\n\n"

    keyboard = InlineKeyboardMarkup([[InlineKeyboardButton("🔙 Retour", callback_data="profile_main")]])
    await query.message.edit_text(text, parse_mode="HTML", reply_markup=keyboard)


@callback()
async def on_profile_recommendations(query, context):
    user_id = query.from_user.id
    await query.message.edit_text(
        "🎯 <b>Chargement de vos recommandations personnalisées...</b>",
        parse_mode="HTML"
    )

    recommendations = await asyncio.to_thread(get_personal_recommendations, user_id, 5)
    if not recommendations:
        await query.message.edit_text(
            "🎯 <b>Recommandations Personnalisées</b>\n\nImpossible de générer des recommandations pour le moment.",
            parse_mode="HTML",
            reply_markup=InlineKeyboardMarkup([[InlineKeyboardButton("🔙 Retour", callback_data="profile_main")]])
        )
        return

    text = "🎯 <b>Recommandations Personnalisées</b>\n\n"
    text += "Basé sur vos préférences, nous vous recommandons:\n\n"

    for i, anime in enumerate(recommendations, 1):
        title = escape_html(decode_html_entities(anime.get("title", "Titre inconnu")))
        score = escape_html(str(anime.get("score") or "N/A"))
        text += f"{i}. {title} ⭐ {score}\n"

    # Créer un clavier avec les recommandations
    keyboard = []
    for anime in recommendations:
        title = decode_html_entities(anime.get("title", "Sans titre"))
        if len(title) > 30:
            title = title[:27] + "..."
        keyboard.append([InlineKeyboardButton(title, callback_data=f"anime_{anime['mal_id']}")])

    keyboard.append([InlineKeyboardButton("🔙 Retour", callback_data="profile_main")])

    await query.message.edit_text(
        text,
        parse_mode="HTML",
        reply_markup=InlineKeyboardMarkup(keyboard)
    )
