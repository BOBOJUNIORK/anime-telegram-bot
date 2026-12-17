"""Construction des textes envoyés par le bot."""
import html
import re

from ..database import db
from ..services.translation import translate_to_french
from ..text_utils import clean_source_description, cut_at_sentence, decode_html_entities, escape_html, split_message, truncate, visible_length


ANILIST_SOURCE_NAMES = {
    "ORIGINAL": "Œuvre originale",
    "MANGA": "Manga",
    "LIGHT_NOVEL": "Roman léger",
    "NOVEL": "Roman",
    "VISUAL_NOVEL": "Roman visuel",
    "VIDEO_GAME": "Jeu vidéo",
    "GAME": "Jeu vidéo",
    "OTHER": "Autre",
    "UNKNOWN": "Inconnue",
}


ANILIST_GENRE_NAMES = {
    "Action": "Action",
    "Adventure": "Aventure",
    "Comedy": "Comédie",
    "Drama": "Drame",
    "Ecchi": "Ecchi",
    "Fantasy": "Fantaisie",
    "Hentai": "Hentai",
    "Horror": "Horreur",
    "Mahou Shoujo": "Magical girl",
    "Mecha": "Mecha",
    "Music": "Musique",
    "Mystery": "Mystère",
    "Psychological": "Psychologique",
    "Romance": "Romance",
    "Sci-Fi": "Science-fiction",
    "Slice of Life": "Tranche de vie",
    "Sports": "Sport",
    "Supernatural": "Surnaturel",
    "Thriller": "Thriller",
}


def format_anime_basic_info(anime, user_id=None):
    titre = escape_html(decode_html_entities(anime.get("title", "Titre inconnu")))
    titre_jp = escape_html(decode_html_entities(anime.get("title_japanese", ""))) or "N/A"
    score = escape_html(str(anime.get("score") or "N/A"))
    episodes = escape_html(str(anime.get("episodes") or "Inconnu"))
    status_value = anime.get("status") or "Inconnu"
    status_value = {
        "Finished Airing": "Terminée",
        "Currently Airing": "En cours",
        "Not yet aired": "À venir",
        "On Hiatus": "En pause",
        "Cancelled": "Annulée",
    }.get(status_value, status_value)
    status = escape_html(decode_html_entities(status_value))
    year = escape_html(str(anime.get("year") or "N/A"))

    # Vérifier si l'anime est dans les favoris
    is_fav = db.is_favorite(user_id, anime["mal_id"]) if user_id else False
    fav_status = "❤️" if is_fav else "🤍"

    caption = (
        f"🎌 <b>{titre}</b>{f' ({titre_jp})' if titre_jp != 'N/A' else ''}\n\n"
        f"⭐ <b>Note</b> : {score}{'/10' if score != 'N/A' else ''}\n"
        f"📺 <b>Épisodes</b> : {episodes}\n"
        f"📊 <b>Statut</b> : {status}\n"
        f"📅 <b>Année</b> : {year}\n\n"
        f"👇 <b>Utilisez les boutons pour plus d'infos</b>"
    )
    # Limite caption Telegram: 1024
    return truncate(caption, 1024)


def format_synopsis(anime):
    titre = escape_html(decode_html_entities(anime.get("title", "Titre inconnu")))
    synopsis = clean_source_description(anime.get("synopsis", "Pas de synopsis disponible"))
    synopsis_fr = translate_to_french(synopsis) if synopsis else "Pas de synopsis disponible"
    synopsis_fr = escape_html(cut_at_sentence(synopsis_fr, 3800)[0])
    return f"📝 <b>Synopsis de {titre}</b> :\n\n{synopsis_fr}"


def format_details(anime):
    titre = escape_html(decode_html_entities(anime.get("title", "Titre inconnu")))
    rating = escape_html(decode_html_entities(anime.get("rating") or "N/A"))
    duration = escape_html(anime.get("duration") or "N/A")
    source_value = anime.get("source") or "N/A"
    source = escape_html(ANILIST_SOURCE_NAMES.get(source_value, source_value.replace("_", " ").title()))
    genres = ", ".join(
        escape_html(ANILIST_GENRE_NAMES.get(g["name"], g["name"]))
        for g in anime.get("genres", [])
    )

    return (
        f"🔍 <b>Détails de {titre}</b> :\n\n"
        f"🎭 <b>Genres</b> : {genres or 'N/A'}\n"
        f"⏱️ <b>Durée par épisode</b> : {duration}\n"
        f"📚 <b>Source</b> : {source}\n"
        f"🔞 <b>Classification</b> : {rating}"
    )


def format_studio_info(anime):
    titre = escape_html(decode_html_entities(anime.get("title", "Titre inconnu")))
    studios = [escape_html(decode_html_entities(s["name"])) for s in anime.get("studios", [])]
    producers = [escape_html(decode_html_entities(p["name"])) for p in anime.get("producers", [])]

    studio_text = ", ".join(studios) if studios else "Inconnu"
    producer_text = ", ".join(producers[:3]) if producers else "Inconnu"

    return (
        f"🏢 <b>Infos production de {titre}</b> :\n\n"
        f"🎬 <b>Studio(s)</b> : {studio_text}\n"
        f"👔 <b>Producteur(s)</b> : {producer_text}"
    )


def _character_description(character, nautiljon_data=None):
    """Description complète, nettoyée et traduite."""
    about = character.get("about") or ""
    if nautiljon_data:
        about = nautiljon_data.get("description") or about
    about = clean_source_description(about)
    return translate_to_french(about) if about else ""


def format_character_info(character, nautiljon_data=None):
    """Fiche d'un personnage. Retourne (légende HTML, description raccourcie ?)."""
    name = escape_html(decode_html_entities(character.get("name", "Nom inconnu")))
    name_kanji = escape_html(decode_html_entities(character.get("name_kanji", "")))
    nicknames = character.get("nicknames", [])
    favorites = character.get("favorites", 0)
    animeography = character.get("animeography", [])
    voice_actors = character.get("voices", []) if isinstance(character.get("voices"), list) else []

    header = f"👤 <b>{name}</b>"
    if name_kanji:
        header += f" ({name_kanji})"
    if nicknames:
        header += f"\n🎭 <b>Surnoms</b>: {', '.join([escape_html(n) for n in nicknames])}"
    header += f"\n❤️ <b>Favoris</b>: {favorites}"

    footer = ""
    main_anime = [a for a in animeography if a.get("role") == "Main"]
    if main_anime:
        footer += f"\n\n📺 <b>Anime principal</b>: {escape_html(main_anime[0].get('name', 'Inconnu'))}"
    japanese_va = [va for va in voice_actors if va.get("language") == "Japanese"]
    if japanese_va:
        va_name = japanese_va[0].get("person", {}).get("name", "Inconnu")
        footer += f"\n🎙️ <b>Seiyuu</b>: {escape_html(va_name)}"
    if nautiljon_data:
        footer += f"\n\n🔗 <a href='{nautiljon_data['url']}'>Voir plus sur Nautiljon</a>"

    about_fr = _character_description(character, nautiljon_data)
    if not about_fr:
        return header + footer, False

    # Légende limitée à 1024 caractères visibles : la description prend la place restante
    label = "\n\n📝 <b>Description</b>:\n"
    used = visible_length(html.unescape(re.sub(r"<[^>]+>", "", header + label + footer)))
    short, was_cut = cut_at_sentence(about_fr, 1024 - used)
    return header + label + escape_html(short) + footer, was_cut


def format_character_bio(character, nautiljon_data=None):
    """Description complète, découpée en messages Telegram."""
    name = escape_html(decode_html_entities(character.get("name", "Nom inconnu")))
    parts = split_message(_character_description(character, nautiljon_data))
    if not parts:
        return ["Aucune description disponible."]
    messages = [escape_html(part) for part in parts]
    messages[0] = f"📖 <b>{name}</b> : description complète\n\n{messages[0]}"
    return messages


def format_similar_list(anime, recommendations):
    """Explique pourquoi chaque anime est proposé."""
    titre = escape_html(decode_html_entities(anime.get("title", "Cet anime")))
    text = f"🎯 <b>Animes similaires à {titre}</b> :\n\n"
    for i, rec in enumerate(recommendations, 1):
        genres = ", ".join(ANILIST_GENRE_NAMES.get(g, g) for g in rec["shared_genres"])
        mark = " 👥" if rec["by_community"] else ""
        text += f"{i}. <b>{escape_html(rec['title'])}</b>{mark}\n    {escape_html(genres)}\n"
    if any(rec["by_community"] for rec in recommendations):
        text += "\n👥 <i>Recommandé par des utilisateurs d'AniList</i>"
    return text


def format_anime_characters_list(anime_title, characters):
    """Formate la liste des personnages d'un anime"""
    title = escape_html(decode_html_entities(anime_title))
    text = f"👥 <b>Personnages de {title}</b>\n\n"
    
    # Séparer les personnages principaux et secondaires
    main_characters = [c for c in characters if c.get("role") == "Main"]
    supporting_characters = [c for c in characters if c.get("role") == "Supporting"]
    
    if main_characters:
        text += "🎯 <b>Personnages Principaux</b>:\n"
        for i, character in enumerate(main_characters[:10], 1):  # Limiter à 10
            name = escape_html(decode_html_entities(character.get("character", {}).get("name", "Inconnu")))
            text += f"{i}. {name}\n"
    
    if supporting_characters:
        text += "\n👥 <b>Personnages Secondaires</b>:\n"
        for i, character in enumerate(supporting_characters[:10], 1):  # Limiter à 10
            name = escape_html(decode_html_entities(character.get("character", {}).get("name", "Inconnu")))
            text += f"{i}. {name}\n"
    
    if len(main_characters) > 10 or len(supporting_characters) > 10:
        text += f"\n... et {max(0, len(main_characters) - 10) + max(0, len(supporting_characters) - 10)} autres personnages"
    
    return text


def format_streaming_links(anime, streaming_links, official=None):
    """Formate les liens de streaming pour l'anime"""
    titre = escape_html(decode_html_entities(anime.get("title", "Titre inconnu")))
    
    # Créer le texte avec les liens
    text = f"📺 <b>Regarder {titre}</b>:\n\n"
    text += "✅ <b>Plateformes officielles</b> :\n"
    if official:
        for platform in official:
            text += f"• <a href='{escape_html(platform['url'])}'>{escape_html(platform['name'])}</a>\n"
        text += "<i>La disponibilité dépend du pays.</i>\n"
    elif official is None:
        text += "AniList ne répond pas, réessayez plus tard.\n"
    else:
        text += "Aucune n'est référencée par AniList pour cet anime.\n"
    
    text += "\n⚠️ <b>Autres liens (non officiels)</b> :\n"
    for site_name, url in streaming_links.items():
        text += f"• <a href='{escape_html(url)}'>{escape_html(site_name)}</a>\n"
    
    text += "\n🔍 <i>Note: Ces liens mènent directement aux animes quand disponibles, sinon à des pages de recherche.</i>"
    
    return text


def format_top_anime_list(anime_list, filter_type, page, total_pages):
    """Formate la liste des top animes"""
    filter_names = {
        "all": "Tous les temps",
        "airing": "En cours de diffusion",
        "upcoming": "À venir",
        "tv": "Séries TV",
        "movie": "Films",
        "ova": "OVA",
        "special": "Spéciaux",
        "bypopularity": "Populaires",
        "favorite": "Favoris"
    }
    
    text = f"🏆 <b>Top Anime - {filter_names.get(filter_type, filter_type)}</b>\n\n"
    
    for i, anime in enumerate(anime_list, 1):
        title = escape_html(decode_html_entities(anime.get("title", "Titre inconnu")))
        score = escape_html(str(anime.get("score") or "N/A"))
        text += f"{i}. {title} ⭐ {score}\n"
    
    text += f"\n📄 Page {page}/{total_pages}"
    return text


def format_schedule(schedule_list, day=None):
    """Formate le planning des sorties"""
    day_names = {
        "monday": "Lundi",
        "tuesday": "Mardi",
        "wednesday": "Mercredi",
        "thursday": "Jeudi",
        "friday": "Vendredi",
        "saturday": "Samedi",
        "sunday": "Dimanche",
        "other": "Autre",
        "unknown": "Inconnu"
    }
    
    if day:
        title = f"📅 <b>Sorties du {day_names.get(day, day)}</b>\n\n"
    else:
        title = "📅 <b>Sorties de la semaine</b>\n\n"
    
    if not schedule_list:
        return title + "Aucune sortie prévue pour cette période."
    
    text = title
    for anime in schedule_list[:10]:  # Limiter à 10 résultats
        title = escape_html(decode_html_entities(anime.get("title", "Titre inconnu")))
        score = escape_html(str(anime.get("score") or "N/A"))
        text += f"• {title}"
        if score != "N/A":
            text += f" ⭐ {score}"
        text += "\n"
    
    if len(schedule_list) > 10:
        text += f"\n... et {len(schedule_list) - 10} autres"
    
    return text


def format_watchlist_status(status, score=None, progress=None, episodes=None):
    """Formate le statut de visionnage"""
    status_names = {
        "plan_to_watch": "📥 Prévoir de regarder",
        "watching": "👁️ En cours de visionnage",
        "completed": "✅ Terminé",
        "dropped": "❌ Abandonné"
    }
    
    text = status_names.get(status, status)
    
    if score is not None:
        text += f" ⭐ {score}/10"
    
    if progress is not None and episodes is not None:
        text += f" 📊 {progress}/{episodes} épisodes"
    elif progress is not None:
        text += f" 📊 {progress} épisodes"
    
    return text


def format_user_stats(user_id):
    """Formate les statistiques de l'utilisateur"""
    favorites = db.get_favorites(user_id)
    watchlist = db.get_watchlist(user_id)
    achievements = db.get_achievements(user_id)
    
    # Compter les animes par statut
    status_counts = {
        "plan_to_watch": 0,
        "watching": 0,
        "completed": 0,
        "dropped": 0
    }
    
    for item in watchlist:
        status_counts[item['status']] += 1
    
    total_animes = len(favorites) + sum(status_counts.values())
    
    text = f"📊 <b>Vos Statistiques Anime</b>\n\n"
    text += f"❤️ <b>Favoris</b>: {len(favorites)} animes\n"
    text += f"📥 <b>À regarder</b>: {status_counts['plan_to_watch']} animes\n"
    text += f"👁️ <b>En cours</b>: {status_counts['watching']} animes\n"
    text += f"✅ <b>Terminés</b>: {status_counts['completed']} animes\n"
    text += f"❌ <b>Abandonnés</b>: {status_counts['dropped']} animes\n"
    text += f"📈 <b>Total</b>: {total_animes} animes\n\n"
    text += f"🏆 <b>Achievements</b>: {len(achievements)} obtenus\n"
    
    # Afficher les 3 derniers achievements
    if achievements:
        text += "\n<b>Derniers achievements:</b>\n"
        for ach in achievements[:3]:
            text += f"• {ach['name']}\n"
    
    return text
