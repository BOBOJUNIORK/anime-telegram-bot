"""Claviers de boutons Telegram."""
import math

from telegram import InlineKeyboardButton, InlineKeyboardMarkup

from ..database import db
from ..text_utils import decode_html_entities


def create_anime_navigation_keyboard(anime_id, user_id=None):
    keyboard = [
        [
            InlineKeyboardButton("📝 Synopsis", callback_data=f"synopsis_{anime_id}"),
            InlineKeyboardButton("🔍 Détails", callback_data=f"details_{anime_id}"),
        ],
        [
            InlineKeyboardButton("🏢 Studio", callback_data=f"studio_{anime_id}"),
            InlineKeyboardButton("🎬 Trailer", callback_data=f"trailer_{anime_id}"),
        ],
        [
            InlineKeyboardButton("👥 Personnages", callback_data=f"anime_chars_{anime_id}"),
            InlineKeyboardButton("🎯 Similaires", callback_data=f"similar_{anime_id}"),
        ],
        [
            InlineKeyboardButton("📺 Streaming", callback_data=f"streaming_{anime_id}"),
        ],
    ]
    
    # Ajouter les boutons de liste personnelle si user_id est fourni
    if user_id:
        is_fav = db.is_favorite(user_id, anime_id)
        fav_text = "❤️ Retirer des Favoris" if is_fav else "🤍 Ajouter aux Favoris"
        
        keyboard.append([
            InlineKeyboardButton(fav_text, callback_data=f"fav_{anime_id}"),
            InlineKeyboardButton("📋 Listes", callback_data=f"lists_{anime_id}")
        ])
    
    return InlineKeyboardMarkup(keyboard)


def create_lists_keyboard(anime_id, user_id):
    """Crée un clavier pour gérer les listes personnelles"""
    watch_status = db.get_watch_status(user_id, anime_id)
    
    keyboard = [
        [
            InlineKeyboardButton("📥 À regarder", callback_data=f"watch_plan_{anime_id}"),
            InlineKeyboardButton("👁️ En cours", callback_data=f"watch_watch_{anime_id}"),
        ],
        [
            InlineKeyboardButton("✅ Terminé", callback_data=f"watch_comp_{anime_id}"),
            InlineKeyboardButton("❌ Abandonné", callback_data=f"watch_drop_{anime_id}"),
        ]
    ]
    
    if watch_status:
        keyboard.append([
            InlineKeyboardButton("📊 Modifier progression", callback_data=f"progress_{anime_id}")
        ])
    
    keyboard.append([
        InlineKeyboardButton("🔙 Retour", callback_data=f"anime_{anime_id}")
    ])
    
    return InlineKeyboardMarkup(keyboard)


def create_progress_keyboard(anime_id, current_progress=0, episodes=None):
    """Crée un clavier pour modifier la progression"""
    keyboard = []
    
    # Boutons pour augmenter/réduire la progression
    if not episodes or current_progress < episodes:
        keyboard.append([
            InlineKeyboardButton("➖", callback_data=f"progress_{anime_id}_down"),
            InlineKeyboardButton(f"{current_progress}", callback_data="noop"),
            InlineKeyboardButton("➕", callback_data=f"progress_{anime_id}_up")
        ])
    
    # Bouton pour terminer tous les épisodes
    if episodes:
        keyboard.append([
            InlineKeyboardButton(f"✅ Terminer ({episodes})", callback_data=f"progress_{anime_id}_{episodes}")
        ])
    
    keyboard.append([
        InlineKeyboardButton("🔙 Retour", callback_data=f"lists_{anime_id}")
    ])
    
    return InlineKeyboardMarkup(keyboard)


def create_characters_list_keyboard(characters, anime_id, page=0, items_per_page=10):
    """Crée un clavier pour la liste des personnages d'un anime"""
    keyboard = []
    start_idx = page * items_per_page
    end_idx = min(start_idx + items_per_page, len(characters))
    
    for i in range(start_idx, end_idx):
        character = characters[i]
        char_data = character.get("character", {})
        name = decode_html_entities(char_data.get("name", "Sans nom"))
        character_id = char_data.get("mal_id")
        
        if len(name) > 30:
            name = name[:27] + "..."
        
        role = character.get("role", "")
        if role == "Main":
            name = "🎯 " + name
        elif role == "Supporting":
            name = "👥 " + name
        
        keyboard.append([InlineKeyboardButton(name, callback_data=f"character_{character_id}_{anime_id}")])
    
    # Ajouter la pagination si nécessaire
    total_pages = math.ceil(len(characters) / items_per_page)
    if total_pages > 1:
        nav_buttons = []
        if page > 0:
            nav_buttons.append(InlineKeyboardButton("⬅️", callback_data=f"chars_page_{anime_id}_{page-1}"))
        nav_buttons.append(InlineKeyboardButton(f"{page+1}/{total_pages}", callback_data="noop"))
        if page < total_pages - 1:
            nav_buttons.append(InlineKeyboardButton("➡️", callback_data=f"chars_page_{anime_id}_{page+1}"))
        keyboard.append(nav_buttons)
    
    # Ajouter le bouton retour
    keyboard.append([InlineKeyboardButton("🔙 Retour à l'anime", callback_data=f"anime_{anime_id}")])
    
    return InlineKeyboardMarkup(keyboard)


def create_search_pagination_keyboard(results, current_page=0, query="", search_type="anime"):
    keyboard = []
    items_per_page = 5
    total_pages = max(1, math.ceil(len(results) / items_per_page))

    start_idx = current_page * items_per_page
    end_idx = min(start_idx + items_per_page, len(results))

    for i in range(start_idx, end_idx):
        item = results[i]
        if search_type == "anime":
            title = decode_html_entities(item.get("title", "Sans titre"))
            item_id = item.get("mal_id")
            callback_prefix = "anime"
        else:
            title = decode_html_entities(item.get("name", "Sans nom"))
            item_id = item.get("mal_id")
            callback_prefix = "character"
        if len(title) > 35:
            title = title[:32] + "..."
        # (Les labels de boutons n'ont pas besoin d'échappement HTML)
        keyboard.append([InlineKeyboardButton(title, callback_data=f"{callback_prefix}_{item_id}")])

    if total_pages > 1:
        nav_row = []
        if current_page > 0:
            nav_row.append(InlineKeyboardButton("⬅️", callback_data=f"page_{search_type}_{query}_{current_page-1}"))
        nav_row.append(InlineKeyboardButton(f"{current_page + 1}/{total_pages}", callback_data="noop"))
        if current_page < total_pages - 1:
            nav_row.append(InlineKeyboardButton("➡️", callback_data=f"page_{search_type}_{query}_{current_page+1}"))
        keyboard.append(nav_row)

    return InlineKeyboardMarkup(keyboard)


def create_top_anime_keyboard(current_filter="all", current_page=1, total_pages=1):
    """Crée un clavier pour la navigation des top animes"""
    filter_buttons = [
        [
            InlineKeyboardButton("🎯 Tous", callback_data="top_all_1"),
            InlineKeyboardButton("📡 En cours", callback_data="top_airing_1"),
            InlineKeyboardButton("🔮 À venir", callback_data="top_upcoming_1"),
        ],
        [
            InlineKeyboardButton("📺 Séries", callback_data="top_tv_1"),
            InlineKeyboardButton("🎬 Films", callback_data="top_movie_1"),
            InlineKeyboardButton("💎 OVA", callback_data="top_ova_1"),
        ],
        [
            InlineKeyboardButton("⭐ Populaires", callback_data="top_bypopularity_1"),
            InlineKeyboardButton("❤️ Favoris", callback_data="top_favorite_1"),
        ]
    ]
    
    # Navigation des pages
    navigation_buttons = []
    if current_page > 1:
        navigation_buttons.append(InlineKeyboardButton("⬅️", callback_data=f"top_{current_filter}_{current_page-1}"))
    
    navigation_buttons.append(InlineKeyboardButton(f"{current_page}/{total_pages}", callback_data="noop"))
    
    if current_page < total_pages:
        navigation_buttons.append(InlineKeyboardButton("➡️", callback_data=f"top_{current_filter}_{current_page+1}"))
    
    if navigation_buttons:
        filter_buttons.append(navigation_buttons)
    
    return InlineKeyboardMarkup(filter_buttons)


def create_schedule_keyboard():
    """Crée un clavier pour la navigation du planning"""
    days = [
        [
            InlineKeyboardButton("📅 Aujourd'hui", callback_data="schedule_today"),
            InlineKeyboardButton("📅 Semaine", callback_data="schedule_week"),
        ],
        [
            InlineKeyboardButton("🗓️ Lundi", callback_data="schedule_monday"),
            InlineKeyboardButton("🗓️ Mardi", callback_data="schedule_tuesday"),
            InlineKeyboardButton("🗓️ Mercredi", callback_data="schedule_wednesday"),
        ],
        [
            InlineKeyboardButton("🗓️ Jeudi", callback_data="schedule_thursday"),
            InlineKeyboardButton("🗓️ Vendredi", callback_data="schedule_friday"),
            InlineKeyboardButton("🗓️ Samedi", callback_data="schedule_saturday"),
        ],
        [
            InlineKeyboardButton("🗓️ Dimanche", callback_data="schedule_sunday"),
        ]
    ]
    return InlineKeyboardMarkup(days)


def create_profile_keyboard():
    """Crée un clavier pour le profil utilisateur"""
    keyboard = [
        [
            InlineKeyboardButton("❤️ Favoris", callback_data="profile_favorites"),
            InlineKeyboardButton("📋 Ma Liste", callback_data="profile_watchlist"),
        ],
        [
            InlineKeyboardButton("📊 Statistiques", callback_data="profile_stats"),
            InlineKeyboardButton("🏆 Achievements", callback_data="profile_achievements"),
        ],
        [
            InlineKeyboardButton("🎯 Recommandations", callback_data="profile_recommendations"),
        ]
    ]
    return InlineKeyboardMarkup(keyboard)


def create_watchlist_keyboard():
    """Crée un clavier pour naviguer dans la watchlist"""
    keyboard = [
        [
            InlineKeyboardButton("📥 À regarder", callback_data="watchlist_plan"),
            InlineKeyboardButton("👁️ En cours", callback_data="watchlist_watch"),
        ],
        [
            InlineKeyboardButton("✅ Terminés", callback_data="watchlist_comp"),
            InlineKeyboardButton("❌ Abandonnés", callback_data="watchlist_drop"),
        ],
        [
            InlineKeyboardButton("🔙 Retour", callback_data="profile_back"),
        ]
    ]
    return InlineKeyboardMarkup(keyboard)


def create_back_button_keyboard(anime_id):
    """Crée un clavier avec uniquement le bouton Retour"""
    keyboard = [
        [InlineKeyboardButton("🔙 Retour à l'anime", callback_data=f"anime_{anime_id}")]
    ]
    return InlineKeyboardMarkup(keyboard)


def create_similar_animes_keyboard(similar_animes, original_anime_id):
    """Crée un clavier pour les animes similaires avec bouton retour"""
    keyboard = []
    for anime in similar_animes:
        title = decode_html_entities(anime.get("title", "Sans titre"))
        if len(title) > 35:
            title = title[:32] + "..."
        keyboard.append([InlineKeyboardButton(title, callback_data=f"anime_{anime['mal_id']}")])
    
    # Ajouter le bouton retour
    keyboard.append([InlineKeyboardButton("🔙 Retour", callback_data=f"anime_{original_anime_id}")])
    
    return InlineKeyboardMarkup(keyboard)


def create_character_keyboard(character_id, anime_id=None, has_more=False):
    """Boutons sous la fiche d'un personnage ; None s'il n'y en a aucun."""
    keyboard = []
    if has_more:
        keyboard.append([InlineKeyboardButton("📖 Lire la suite", callback_data=f"bio_{character_id}")])
    if anime_id:
        keyboard.append([InlineKeyboardButton("🔙 Retour aux personnages", callback_data=f"anime_chars_{anime_id}")])
    return InlineKeyboardMarkup(keyboard) if keyboard else None
