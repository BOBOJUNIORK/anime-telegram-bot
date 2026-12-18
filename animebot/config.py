"""Configuration : variables d'environnement, URL et liste des sites."""
import os

from dotenv import load_dotenv

load_dotenv()

TOKEN = os.getenv("TOKEN")
# Emplacement de la base SQLite. En hébergement, le pointer vers un volume persistant (ex. /data/anime_bot.db)
DB_PATH = os.getenv("DB_PATH", "anime_bot.db")

# Planning des sorties : AnimeSchedule.net (facultatif, nécessite un jeton d'application).
# Sans jeton, ou si le service ne répond pas, le bot utilise AniList.
ANIMESCHEDULE_TOKEN = os.getenv("ANIMESCHEDULE_TOKEN") or None
# raw = diffusion japonaise, sub = sortie sous-titrée anglaise, dub = doublage anglais
ANIMESCHEDULE_AIR_TYPE = os.getenv("ANIMESCHEDULE_AIR_TYPE", "raw")
ANIMESCHEDULE_API_URL = "https://animeschedule.net/api/v3"

STREAMING_SITES = [
    {
        "name": "VoirAnime",
        "base_url": "https://voiranime.cx",
        "search_url": "https://voiranime.cx/?s={query}",
        "anime_url": "https://voiranime.cx/anime/{slug}"
    },
    {
        "name": "Anime-Sama",
        "base_url": "https://www.anime-sama.to",
        "search_url": "https://www.anime-sama.to/search/?q={query}",
        "anime_url": "https://www.anime-sama.to/anime/{slug}"
    },
    {
        "name": "French-Anime",
        "base_url": "https://french-anime.com",
        "search_url": "https://french-anime.com/search?q={query}",
        "anime_url": "https://french-anime.com/anime/{slug}"
    },
    {
        "name": "Franime",
        "base_url": "https://franime.fr",
        "search_url": "https://franime.fr/?s={query}",
        "anime_url": "https://franime.fr/anime/{slug}"
    },
    {
        "name": "Anime-Ultime",
        "base_url": "https://www.anime-ultime.net",
        "search_url": "https://www.anime-ultime.net/search-0-0-{query}.html",
        "anime_url": "https://www.anime-ultime.net/anime-{id}-0/infos.html"
    }
]

# Configuration Nautiljon
NAUTILJON_BASE_URL = "https://www.nautiljon.com"

NAUTILJON_SEARCH_URL = f"{NAUTILJON_BASE_URL}/recherche/"

ANILIST_API_URL = "https://graphql.anilist.co"
