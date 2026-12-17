"""Favoris, listes et progression."""
import asyncio

from ...database import db
from ...services.achievements import check_achievements
from ...services.anilist import get_anime_by_id
from ...ui.keyboards import create_lists_keyboard, create_progress_keyboard
from ...ui.views import display_anime_with_navigation
from ..common import callback


@callback(auto_answer=False)
async def on_favorite(query, context):
    data = query.data
    user_id = query.from_user.id
    anime_id = int(data.split("_")[1])
    if db.is_favorite(user_id, anime_id):
        db.remove_from_favorites(user_id, anime_id)
        await query.answer("❌ Retiré des favoris")
    else:
        db.add_to_favorites(user_id, anime_id)
        await query.answer("❤️ Ajouté aux favoris")

        # Vérifier les achievements
        new_achievements = await asyncio.to_thread(check_achievements, user_id)
        if new_achievements:
            achievement_text = "🎉 <b>Nouveaux achievements débloqués!</b>\n"
            for achievement in new_achievements:
                achievement_text += f"• {achievement}\n"
            await query.message.reply_text(achievement_text, parse_mode="HTML")

    # Mettre à jour le message
    anime = await asyncio.to_thread(get_anime_by_id, anime_id)
    if anime:
        await display_anime_with_navigation(query, anime, edit_message=True)


@callback()
async def on_lists(query, context):
    data = query.data
    user_id = query.from_user.id
    anime_id = int(data.split("_")[1])
    keyboard = create_lists_keyboard(anime_id, user_id)
    await query.message.reply_text(
        "📋 <b>Gérer les listes</b>\n\nSélectionnez une option:",
        parse_mode="HTML",
        reply_markup=keyboard
    )


@callback(auto_answer=False)
async def on_watch_status(query, context):
    data = query.data
    user_id = query.from_user.id
    parts = data.split("_")
    anime_id = int(parts[2])
    status = parts[1]

    status_map = {
        "plan": "plan_to_watch",
        "watch": "watching",
        "comp": "completed",
        "drop": "dropped"
    }

    db.update_watchlist(user_id, anime_id, status_map[status])

    status_names = {
        "plan_to_watch": "📥 À regarder",
        "watching": "👁️ En cours",
        "completed": "✅ Terminé",
        "dropped": "❌ Abandonné"
    }

    await query.answer(f"Ajouté à {status_names[status_map[status]]}")

    # Vérifier les achievements
    new_achievements = await asyncio.to_thread(check_achievements, user_id)
    if new_achievements:
        achievement_text = "🎉 <b>Nouveaux achievements débloqués!</b>\n"
        for achievement in new_achievements:
            achievement_text += f"• {achievement}\n"
        await query.message.reply_text(achievement_text, parse_mode="HTML")

    # Revenir à l'anime
    anime = await asyncio.to_thread(get_anime_by_id, anime_id)
    if anime:
        await display_anime_with_navigation(query, anime)


@callback(auto_answer=False)
async def on_progress(query, context):
    data = query.data
    user_id = query.from_user.id
    parts = data.split("_")
    anime_id = int(parts[1])

    if len(parts) == 2:
        await query.answer()
        # Afficher le clavier de progression
        anime = await asyncio.to_thread(get_anime_by_id, anime_id)
        watch_status = db.get_watch_status(user_id, anime_id)
        current_progress = watch_status['progress'] if watch_status else 0
        episodes = anime.get('episodes')

        keyboard = create_progress_keyboard(anime_id, current_progress, episodes)
        await query.message.reply_text(
            "📊 <b>Modifier la progression</b>\n\nUtilisez les boutons pour ajuster:",
            parse_mode="HTML",
            reply_markup=keyboard
        )
    else:
        # Modifier la progression
        action = parts[2]
        watch_status = db.get_watch_status(user_id, anime_id)
        current_status = watch_status['status'] if watch_status else 'watching'
        current_progress = watch_status['progress'] if watch_status else 0
        anime = await asyncio.to_thread(get_anime_by_id, anime_id)
        episodes = anime.get('episodes')

        if action == "up":
            new_progress = min(current_progress + 1, episodes if episodes else current_progress + 1)
        elif action == "down":
            new_progress = max(current_progress - 1, 0)
        else:
            new_progress = int(action)  # Valeur spécifique

        db.update_watchlist(user_id, anime_id, current_status, progress=new_progress)

        # Si on a atteint tous les épisodes, marquer comme complété
        if episodes and new_progress >= episodes:
            db.update_watchlist(user_id, anime_id, "completed", progress=episodes)
            await query.answer(f"✅ Progression mise à jour: {new_progress}/{episodes} (Terminé)")
        else:
            await query.answer(f"📊 Progression mise à jour: {new_progress}/{episodes if episodes else '?'}")

        # Vérifier les achievements
        new_achievements = await asyncio.to_thread(check_achievements, user_id)
        if new_achievements:
            achievement_text = "🎉 <b>Nouveaux achievements débloqués!</b>\n"
            for achievement in new_achievements:
                achievement_text += f"• {achievement}\n"
            await query.message.reply_text(achievement_text, parse_mode="HTML")

        # Mettre à jour le clavier
        keyboard = create_progress_keyboard(anime_id, new_progress, episodes)
        try:
            await query.message.edit_reply_markup(reply_markup=keyboard)
        except:
            pass  # Ignorer les erreurs d'édition
