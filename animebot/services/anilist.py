"""Requêtes GraphQL vers AniList."""
import logging
import random
from datetime import datetime
from urllib.parse import quote

import requests

from ..config import ANILIST_API_URL
from ..database import db
from ..text_utils import clean_source_description

logger = logging.getLogger(__name__)


ANILIST_MEDIA_FIELDS = """
    id idMal title { romaji english native }
    description averageScore episodes status seasonYear season
    genres format source duration siteUrl
    coverImage { large }
    studios { nodes { name isAnimationStudio } }
    trailer { site id }
    nextAiringEpisode { airingAt episode }
"""


def _anilist_request(query, variables=None):
    """Exécute une requête GraphQL AniList et retourne ses données."""
    try:
        response = requests.post(
            ANILIST_API_URL,
            json={"query": query, "variables": variables or {}},
            timeout=15,
        )
        response.raise_for_status()
        payload = response.json()
        if payload.get("errors"):
            logger.error("Erreur GraphQL AniList: %s", payload["errors"])
            return None
        return payload.get("data")
    except requests.exceptions.RequestException as error:
        logger.error("Erreur de connexion AniList: %s", error)
    except ValueError as error:
        logger.error("Réponse AniList invalide: %s", error)
    return None


def _normalize_anilist_media(media):
    """Convertit un anime AniList au format interne historiquement utilisé par le bot."""
    if not media or not media.get("idMal"):
        return None

    titles = media.get("title") or {}
    studios = (media.get("studios") or {}).get("nodes") or []
    trailer = media.get("trailer") or {}
    trailer_url = None
    if trailer.get("site") == "youtube" and trailer.get("id"):
        trailer_url = f"https://www.youtube.com/watch?v={trailer['id']}"

    status_names = {
        "FINISHED": "Terminée",
        "RELEASING": "En cours",
        "NOT_YET_RELEASED": "À venir",
        "CANCELLED": "Annulée",
        "HIATUS": "En pause",
    }
    average_score = media.get("averageScore")
    next_airing = media.get("nextAiringEpisode") or {}
    airing_day = None
    if next_airing.get("airingAt"):
        airing_day = datetime.utcfromtimestamp(next_airing["airingAt"]).weekday()

    description = clean_source_description(media.get("description") or "")

    normalized = {
        "mal_id": media["idMal"],
        "anilist_id": media.get("id"),
        "title": titles.get("english") or titles.get("romaji") or titles.get("native") or "Titre inconnu",
        "title_english": titles.get("english"),
        "title_japanese": titles.get("native"),
        "images": {"jpg": {"image_url": (media.get("coverImage") or {}).get("large"),
                             "large_image_url": (media.get("coverImage") or {}).get("large")}},
        "synopsis": description,
        "score": average_score / 10 if average_score is not None else None,
        "episodes": media.get("episodes"),
        "status": status_names.get(media.get("status"), media.get("status")),
        "year": media.get("seasonYear"),
        "season": (media.get("season") or "").lower(),
        "genres": [{"name": name} for name in media.get("genres", [])],
        "studios": [{"name": studio["name"]} for studio in studios if studio.get("isAnimationStudio")],
        "producers": [{"name": studio["name"]} for studio in studios if not studio.get("isAnimationStudio")],
        "duration": f"{media['duration']} min per ep" if media.get("duration") else None,
        "rating": None,
        "source": media.get("source"),
        "trailer": {"url": trailer_url, "site": trailer.get("site")} if trailer_url else None,
        "site_url": media.get("siteUrl"),
        "airing_day": airing_day,
    }
    return normalized


def _normalize_anilist_media_list(media_list):
    return [anime for item in media_list or [] if (anime := _normalize_anilist_media(item))]


def _cache_anime_list(anime_list):
    for anime in anime_list:
        db.cache_anime(anime)


def search_anime(query, limit=10):
    graphql_query = f"""
    query ($search: String!, $limit: Int!) {{
      Page(perPage: $limit) {{
        media(search: $search, type: ANIME, sort: SEARCH_MATCH) {{
          {ANILIST_MEDIA_FIELDS}
        }}
      }}
    }}
    """
    data = _anilist_request(graphql_query, {"search": query, "limit": limit})
    anime_list = _normalize_anilist_media_list((data or {}).get("Page", {}).get("media"))
    _cache_anime_list(anime_list)
    return anime_list


def search_anime_by_genre(genre, limit=10):
    """Recherche des animes par nom de genre dans AniList."""
    query = f"""
    query ($genre: String!, $limit: Int!) {{
      Page(perPage: $limit) {{
        media(type: ANIME, genre_in: [$genre], sort: POPULARITY_DESC) {{
          {ANILIST_MEDIA_FIELDS}
        }}
      }}
    }}
    """
    data = _anilist_request(query, {"genre": genre, "limit": limit})
    return _normalize_anilist_media_list((data or {}).get("Page", {}).get("media"))


def get_anime_by_id(anime_id):
    cached_anime = db.get_cached_anime(anime_id)
    if cached_anime and db.is_anime_cache_fresh(anime_id):
        return cached_anime

    graphql_query = f"""
    query ($id: Int!) {{
      Media(idMal: $id, type: ANIME) {{ {ANILIST_MEDIA_FIELDS} }}
    }}
    """
    data = _anilist_request(graphql_query, {"id": int(anime_id)})
    anime = _normalize_anilist_media((data or {}).get("Media"))
    if anime:
        db.cache_anime(anime)
        return anime
    # AniList indisponible : des données anciennes valent mieux qu'une erreur
    return cached_anime


def get_anime_trailer(anime_id, anime_title=""):
        graphql_query = """
        query ($id: Int!) {
            Media(idMal: $id, type: ANIME) {
                title { romaji english }
                trailer { site id }
            }
        }
        """
        data = _anilist_request(graphql_query, {"id": int(anime_id)})
        media = (data or {}).get("Media") or {}
        trailer = media.get("trailer") or {}
        trailer_id = trailer.get("id")
        trailer_site = (trailer.get("site") or "").lower()

        if trailer_id and trailer_site == "youtube":
                return {"url": f"https://www.youtube.com/watch?v={trailer_id}", "is_search": False}
        if trailer_id and trailer_site == "dailymotion":
                return {"url": f"https://www.dailymotion.com/video/{trailer_id}", "is_search": False}

        titles = media.get("title") or {}
        title = titles.get("english") or titles.get("romaji") or anime_title or "anime"
        search_url = "https://www.youtube.com/results?search_query=" + quote(f"{title} official trailer")
        return {"url": search_url, "is_search": True}


def get_official_streaming(anime_id):
    """Plateformes officielles selon AniList. None si AniList ne répond pas."""
    graphql_query = """
    query ($id: Int!) {
      Media(idMal: $id, type: ANIME) {
        externalLinks { site url type language isDisabled }
      }
    }
    """
    data = _anilist_request(graphql_query, {"id": int(anime_id)})
    if data is None:
        return None
    links = (data.get("Media") or {}).get("externalLinks") or []
    # Français d'abord, puis sans langue précisée, puis les autres
    links = sorted(links, key=lambda link: {"French": 0, None: 1}.get(link.get("language"), 2))
    platforms, seen = [], set()
    for link in links:
        url = link.get("url") or ""
        if (link.get("type") != "STREAMING" or link.get("isDisabled")
                or not url.startswith("http") or url in seen):
            continue
        seen.add(url)
        language = link.get("language")
        name = f"{link['site']} ({language})" if language else link["site"]
        platforms.append({"name": name, "url": url})
    return platforms[:8]


def get_anime_by_season(year, season):
    graphql_query = f"""
    query ($year: Int!, $season: MediaSeason!) {{
      Page(perPage: 20) {{
        media(type: ANIME, seasonYear: $year, season: $season, sort: POPULARITY_DESC) {{
          {ANILIST_MEDIA_FIELDS}
        }}
      }}
    }}
    """
    data = _anilist_request(graphql_query, {"year": int(year), "season": season.upper()})
    anime_list = _normalize_anilist_media_list((data or {}).get("Page", {}).get("media"))
    _cache_anime_list(anime_list)
    return anime_list


def get_top_anime(filter_type="all", page=1, limit=10):
    filters = {
        "airing": ("RELEASING", "TRENDING_DESC"),
        "upcoming": ("NOT_YET_RELEASED", "POPULARITY_DESC"),
        "bypopularity": (None, "POPULARITY_DESC"),
        "all": (None, "SCORE_DESC"),
        "favorite": (None, "FAVOURITES_DESC"),
        "tv": (None, "SCORE_DESC"),
        "movie": (None, "SCORE_DESC"),
        "ova": (None, "SCORE_DESC"),
    }
    status, sort = filters.get(filter_type, filters["all"])
    status_clause = ", status: $status" if status else ""
    if filter_type in ("tv", "movie", "ova"):
        status_clause += f", format: {filter_type.upper()}"
    graphql_query = f"""
    query ($page: Int!, $limit: Int!) {{
      Page(page: $page, perPage: $limit) {{
        pageInfo {{ lastPage }}
        media(type: ANIME{status_clause}, sort: {sort}) {{ {ANILIST_MEDIA_FIELDS} }}
      }}
    }}
    """
    variables = {"page": int(page), "limit": limit}
    if status:
        graphql_query = graphql_query.replace("query ($page: Int!, $limit: Int!)", "query ($page: Int!, $limit: Int!, $status: MediaStatus!)")
        variables["status"] = status
    data = _anilist_request(graphql_query, variables)
    page_data = (data or {}).get("Page") or {}
    anime_list = _normalize_anilist_media_list(page_data.get("media"))
    _cache_anime_list(anime_list)
    return anime_list, (page_data.get("pageInfo") or {}).get("lastPage", 1)


def get_random_anime():
    graphql_query = f"""
    query ($page: Int!) {{
      Page(page: $page, perPage: 1) {{ media(type: ANIME, sort: POPULARITY_DESC) {{
        {ANILIST_MEDIA_FIELDS}
      }} }}
    }}
    """
    data = _anilist_request(graphql_query, {"page": random.randint(1, 100)})
    anime_list = _normalize_anilist_media_list((data or {}).get("Page", {}).get("media"))
    anime = anime_list[0] if anime_list else None
    if anime:
        db.cache_anime(anime)
    return anime


def get_schedule(day=None):
    graphql_query = f"""
    query {{
      Page(perPage: 50) {{ media(type: ANIME, status: RELEASING, sort: POPULARITY_DESC) {{
        {ANILIST_MEDIA_FIELDS}
      }} }}
    }}
    """
    data = _anilist_request(graphql_query)
    anime_list = _normalize_anilist_media_list((data or {}).get("Page", {}).get("media"))
    if day:
        weekday = ["monday", "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday"]
        target_day = weekday.index(day.lower()) if day.lower() in weekday else None
        anime_list = [anime for anime in anime_list
                      if (anime.get("airing_day") == target_day)]
    _cache_anime_list(anime_list)
    return anime_list


ANILIST_CHARACTER_FIELDS = """
    id name { full native } description favourites
    image { large }
        media(sort: POPULARITY_DESC) {
            edges { characterRole node { type title { romaji english } } }
    }
"""


def _normalize_anilist_character(character):
    if not character:
        return None
    names = character.get("name") or {}
    media_edges = [edge for edge in ((character.get("media") or {}).get("edges")) or []
                   if (edge.get("node") or {}).get("type") == "ANIME"]
    image_url = (character.get("image") or {}).get("large")
    voice_actors = character.get("voiceActors") or []
    return {
        "mal_id": -int(character["id"]),
        "name": names.get("full") or "Nom inconnu",
        "name_kanji": names.get("native"),
        "about": character.get("description") or "",
        "images": {"jpg": {"image_url": image_url}},
        "favorites": character.get("favourites", 0),
        "animeography": [
            {"name": ((edge.get("node") or {}).get("title") or {}).get("romaji") or
                      ((edge.get("node") or {}).get("title") or {}).get("english"),
             "role": "Main" if edge.get("characterRole") == "MAIN" else "Supporting"}
            for edge in media_edges
        ],
        "voices": [{"language": "Japanese", "person": {"name": (voice.get("name") or {}).get("full")}}
                   for voice in voice_actors],
    }


def search_character(query, limit=10):
    graphql_query = f"""
    query ($search: String!, $limit: Int!) {{
      Page(perPage: $limit) {{ characters(search: $search, sort: FAVOURITES_DESC) {{
        {ANILIST_CHARACTER_FIELDS}
      }} }}
    }}
    """
    data = _anilist_request(graphql_query, {"search": query, "limit": limit})
    characters = [character for item in ((data or {}).get("Page", {}).get("characters") or [])
                   if (character := _normalize_anilist_character(item))]
    for character in characters:
        db.cache_character(character)
    return characters


def get_character_by_id(character_id):
    cached_character = db.get_cached_character(character_id)
    if cached_character:
        return cached_character

    graphql_query = f"""
    query ($id: Int!) {{ Character(id: $id) {{ {ANILIST_CHARACTER_FIELDS} }} }}
    """
    data = _anilist_request(graphql_query, {"id": abs(int(character_id))})
    character = _normalize_anilist_character((data or {}).get("Character"))
    if character:
        db.cache_character(character)
    return character


def get_anime_characters(anime_id):
    graphql_query = """
    query ($id: Int!) {
      Media(idMal: $id, type: ANIME) {
        characters(sort: ROLE, perPage: 25) {
          edges {
            role
            voiceActors(language: JAPANESE) { id name { full } }
            node { id name { full native } image { large } description favourites }
          }
        }
      }
    }
    """
    data = _anilist_request(graphql_query, {"id": int(anime_id)})
    edges = ((((data or {}).get("Media") or {}).get("characters") or {}).get("edges")) or []
    characters = []
    for edge in edges:
        character = _normalize_anilist_character(edge.get("node"))
        if not character:
            continue
        character["animeography"] = []
        character["voices"] = [
            {"language": "Japanese", "person": {"name": (voice.get("name") or {}).get("full")}}
            for voice in edge.get("voiceActors", [])
        ]
        character["role"] = "Main" if edge.get("role") == "MAIN" else "Supporting"
        characters.append({"character": character, "role": character["role"]})
        db.cache_character(character)
    return characters
