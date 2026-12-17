"""Commandes /start, /top, /planning, etc."""
import asyncio
from datetime import datetime

from telegram import InlineKeyboardButton, InlineKeyboardMarkup, Update
from telegram.ext import ContextTypes

from ..database import db
from ..services.achievements import check_achievements
from ..services.anilist import get_anime_by_season, get_random_anime, get_schedule, get_top_anime, search_character
from ..text_utils import escape_html, search_key
from ..ui.formatting import format_schedule, format_top_anime_list
from ..ui.keyboards import create_profile_keyboard, create_schedule_keyboard, create_search_pagination_keyboard, create_top_anime_keyboard
from ..ui.views import display_anime_with_navigation, display_character_info
from .search import perform_search


async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user = update.message.from_user
    db.add_user(user.id, user.username, user.first_name, user.last_name, user.language_code)
    
    keyboard = [
        [InlineKeyboardButton("🔍 Rechercher un anime", switch_inline_query_current_chat="")],
        [InlineKeyboardButton("👤 Mon Profil", callback_data="profile_main")]
    ]
    reply_markup = InlineKeyboardMarkup(keyboard)

    welcome_text = (
        "👋 Bonjour ! Je suis votre assistant pour découvrir des animes.\n\n"
        "✨ <b>Fonctionnalités :</b>\n"
        "• 🔍 Recherche d'animes avec navigation interactive\n"
        "• 📝 Synopsis détaillés et traduits\n"
        "• 🎬 Liens vers les trailers officiels\n"
        "• 🎯 Recommandations d'animes similaires\n"
        "• 📅 Recherche par saison\n"
        "• 👤 Recherche de personnages\n"
        "• 🏆 Top animes\n"
        "• 🎲 Anime aléatoire\n"
        "• 📅 Planning des sorties\n"
        "• 👥 Fonctionne dans les groupes et en privé\n\n"
        "💡 <b>Nouvelles fonctionnalités :</b>\n"
        "• ❤️ Système de favoris et listes personnalisées\n"
        "• 📊 Statistiques personnelles\n"
        "• 🏆 Système d'achievements\n"
        "• 🎯 Recommandations personnalisées\n\n"
        "💡 <b>Commandes disponibles :</b>\n"
        "• Tapez le nom d'un anime pour le rechercher\n"
        "• <code>/saison &lt;année&gt; &lt;saison&gt;</code> (ex : <code>/saison 2023 fall</code>)\n"
        "• <code>/personnage &lt;nom&gt;</code> (ex : <code>/personnage Naruto</code>)\n"
        "• <code>/top</code> - Liste des meilleurs animes\n"
        "• <code>/random</code> - Anime aléatoire\n"
        "• <code>/planning</code> - Planning des sorties\n"
        "• <code>/profil</code> - Votre profil utilisateur\n"
        "• <code>/anime &lt;nom&gt;</code> ou <code>/recherche &lt;nom&gt;</code>"
    )
    await update.message.reply_text(welcome_text, parse_mode="HTML", reply_markup=reply_markup)


async def help_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    help_text = (
        "🤖 <b>Aide - Bot Anime</b>\n\n"
        "🔍 <b>Recherche d'animes :</b>\n"
        "• Tapez le nom d'un anime\n"
        "• <code>/recherche &lt;nom&gt;</code> ou <code>/anime &lt;nom&gt;</code>\n\n"
        "📅 <b>Recherche par saison :</b>\n"
        "• <code>/saison &lt;année&gt; &lt;saison&gt;</code> (spring, summer, fall, winter)\n"
        "• ex : <code>/saison 2023 fall</code>\n\n"
        "👤 <b>Recherche de personnages :</b>\n"
        "• <code>/personnage &lt;nom&gt;</code>\n"
        "• ex : <code>/personnage Naruto</code>\n\n"
        "🏆 <b>Top animes :</b>\n"
        "• <code>/top</code> - Liste des meilleurs animes\n\n"
        "🎲 <b>Anime aléatoire :</b>\n"
        "• <code>/random</code> - Découvrir un anime au hasard\n\n"
        "📅 <b>Planning des sorties :</b>\n"
        "• <code>/planning</code> - Voir les sorties de la semaine\n\n"
        "👤 <b>Profil utilisateur :</b>\n"
        "• <code>/profil</code> - Gérer vos listes et voir vos stats\n\n"
        "🎯 <b>Navigation interactive :</b>\n"
        "• Boutons : Synopsis, Détails, Studio, Trailer, Personnages, Similaires, Streaming\n"
        "• Nouveau : Favoris, Listes de visionnage, Progression\n\n"
        "👥 <b>Groupes :</b>\n"
        "• Mentionne-moi puis écris le nom de l'anime"
    )
    await update.message.reply_text(help_text, parse_mode="HTML")


async def profile_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Affiche le profil de l'utilisateur"""
    user_id = update.message.from_user.id
    keyboard = create_profile_keyboard()
    
    # Vérifier les achievements
    new_achievements = await asyncio.to_thread(check_achievements, user_id)
    
    text = "👤 <b>Votre Profil Anime</b>\n\n"
    text += "Gérez vos listes personnelles, consultez vos statistiques et découvrez vos achievements!\n\n"
    
    if new_achievements:
        text += "🎉 <b>Nouveaux achievements débloqués!</b>\n"
        for achievement in new_achievements:
            text += f"• {achievement}\n"
        text += "\n"
    
    await update.message.reply_text(text, parse_mode="HTML", reply_markup=keyboard)


async def season_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if len(context.args) < 2:
        await update.message.reply_text(
            "❌ Format incorrect. Utilisez : <code>/saison &lt;année&gt; &lt;saison&gt;</code>\n"
            "Saisons : <code>spring</code>, <code>summer</code>, <code>fall</code>, <code>winter</code>\n"
            "Exemple : <code>/saison 2023 fall</code>",
            parse_mode="HTML",
        )
        return

    year = context.args[0]
    season = context.args[1].lower()
    valid_seasons = ["spring", "summer", "fall", "winter"]
    if season not in valid_seasons:
        await update.message.reply_text(
            f"❌ Saison invalide. Utilisez : {', '.join(valid_seasons)}", parse_mode="HTML"
        )
        return

    await update.message.reply_chat_action(action="typing")
    results = await asyncio.to_thread(get_anime_by_season, year, season)
    if not results:
        await update.message.reply_text(f"❌ Aucun anime trouvé pour {season} {year}.", parse_mode="HTML")
        return

    context.user_data[f"season_results_{year}_{season}"] = results

    season_names = {"spring": "Printemps", "summer": "Été", "fall": "Automne", "winter": "Hiver"}
    keyboard = create_search_pagination_keyboard(results, 0, f"{year}_{season}", "anime")

    await update.message.reply_text(
        f"📅 <b>Animes de {season_names[season]} {escape_html(str(year))}</b>\n"
        f"Trouvé {len(results)} anime(s). Sélectionnez celui qui vous intéresse :",
        parse_mode="HTML",
        reply_markup=keyboard,
    )


async def character_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not context.args:
        await update.message.reply_text(
            "❌ Veuillez spécifier un nom de personnage. Exemple : <code>/personnage Naruto</code>",
            parse_mode="HTML",
        )
        return

    query = " ".join(context.args)
    await update.message.reply_chat_action(action="typing")
    results = await asyncio.to_thread(search_character, query)
    if not results:
        await update.message.reply_text(f"❌ Aucun personnage trouvé pour « {escape_html(query)} ».", parse_mode="HTML")
        return

    context.user_data[f"character_results_{search_key(query)}"] = results
    if len(results) == 1:
        await display_character_info(update, results[0])
    else:
        keyboard = create_search_pagination_keyboard(results, 0, search_key(query), "character")
        await update.message.reply_text(
            f"👤 Personnages trouvés pour « {escape_html(query)} » :\nSélectionnez celui qui vous intéresse :",
            parse_mode="HTML",
            reply_markup=keyboard,
        )


async def top_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Affiche les top animes avec filtres"""
    await update.message.reply_chat_action(action="typing")
    
    # Récupérer les top animes (par défault: tous)
    anime_list, total_pages = await asyncio.to_thread(get_top_anime, "all", 1)
    
    if not anime_list:
        await update.message.reply_text("❌ Impossible de charger les top animes.", parse_mode="HTML")
        return
    
    text = format_top_anime_list(anime_list, "all", 1, total_pages)
    keyboard = create_top_anime_keyboard("all", 1, total_pages)
    
    await update.message.reply_text(text, parse_mode="HTML", reply_markup=keyboard)


async def random_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Affiche un anime aléatoire"""
    await update.message.reply_chat_action(action="typing")
    
    anime = await asyncio.to_thread(get_random_anime)
    if not anime:
        await update.message.reply_text("❌ Impossible de charger un anime aléatoire.", parse_mode="HTML")
        return
    
    await display_anime_with_navigation(update, anime)


async def planning_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Affiche le planning des sorties"""
    await update.message.reply_chat_action(action="typing")
    
    # Déterminer le jour actuel si non spécifié
    day = context.args[0].lower() if context.args else None
    day_names = {
        "monday": "lundi", "tuesday": "mardi", "wednesday": "mercredi",
        "thursday": "jeudi", "friday": "vendredi", "saturday": "samedi",
        "sunday": "dimanche"
    }
    
    # Si "today" est demandé, déterminer le jour actuel
    if day == "today":
        today = datetime.now().strftime("%A").lower()
        day = today
    
    schedule = await asyncio.to_thread(get_schedule, day)
    text = format_schedule(schedule, day)
    keyboard = create_schedule_keyboard()
    
    await update.message.reply_text(text, parse_mode="HTML", reply_markup=keyboard)


async def search_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not context.args:
        await update.message.reply_text(
            "❌ Veuillez spécifier un anime. Exemple : <code>/recherche One Piece</code>", parse_mode="HTML"
        )
        return
    query = " ".join(context.args)
    await perform_search(update, query, context)


async def anime_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not context.args:
        await update.message.reply_text(
            "❌ Veuillez spécifier un anime. Exemple : <code>/anime Attack on Titan</code>", parse_mode="HTML"
        )
        return
    query = " ".join(context.args)
    await perform_search(update, query, context)
