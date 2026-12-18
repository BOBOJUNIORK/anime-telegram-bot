"""Planning des sorties : AnimeSchedule.net (si un jeton est configuré), sinon AniList.

Chaque source fournit la même chose : une liste de `Release` (un épisode, une heure UTC).
Les heures sont toutes converties en UTC, c'est-à-dire en GMT.
"""
import logging
import re
import threading
import time
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from typing import Optional

import requests

from ..config import ANIMESCHEDULE_API_URL, ANIMESCHEDULE_AIR_TYPE, ANIMESCHEDULE_TOKEN
from ..database import db
from . import anilist

logger = logging.getLogger(__name__)

SOURCE_ANIMESCHEDULE = "animeschedule"
SOURCE_ANILIST = "anilist"

CACHE_SECONDS = 20 * 60   # le planning change peu : on évite de solliciter les API à chaque clic
ANILIST_MAX_PAGES = 12    # 12 x 50 = 600 épisodes par semaine au maximum
NULL_DATE_YEAR = 1        # AnimeSchedule code « pas de date » par 0001-01-01

DAYS = ["monday", "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday"]


@dataclass
class Release:
    """Un épisode annoncé."""
    title: str
    air_at: datetime                       # toujours en UTC, avec fuseau
    episode: Optional[int] = None
    episode_start: Optional[int] = None    # si plusieurs épisodes sortent en même temps (« 11-12 »)
    mal_id: Optional[int] = None           # connu avec AniList
    route: Optional[str] = None            # identifiant AnimeSchedule
    alt_titles: tuple = ()                 # autres titres, pour retrouver la fiche
    delayed: bool = False
    source: str = SOURCE_ANILIST
    callback: Optional[str] = None         # donnée du bouton, renseignée par attach_callbacks

    @property
    def weekday(self):
        return DAYS[self.air_at.weekday()]


# --------------------------------------------------------------------------- semaine

def week_bounds(now=None):
    """Début (lundi 00:00 UTC) et fin (lundi suivant) de la semaine courante."""
    now = (now or datetime.now(timezone.utc)).astimezone(timezone.utc)
    start = (now - timedelta(days=now.weekday())).replace(hour=0, minute=0, second=0, microsecond=0)
    return start, start + timedelta(days=7)


# --------------------------------------------------------------------------- AniList

def fetch_anilist_week(start, end):
    """Tous les épisodes diffusés entre start et end (sans jeton, sans clé)."""
    query = """
    query ($start: Int, $end: Int, $page: Int) {
      Page(page: $page, perPage: 50) {
        pageInfo { hasNextPage }
        airingSchedules(airingAt_greater: $start, airingAt_lesser: $end, sort: TIME) {
          episode airingAt
          media { idMal isAdult title { romaji english native } }
        }
      }
    }
    """
    releases = []
    for page in range(1, ANILIST_MAX_PAGES + 1):
        data = anilist._anilist_request(
            query, {"start": int(start.timestamp()) - 1, "end": int(end.timestamp()), "page": page})
        if data is None:
            if page == 1:
                return None   # échec total : l'appelant décide quoi faire
            break
        block = (data.get("Page") or {})
        for item in block.get("airingSchedules") or []:
            media = item.get("media") or {}
            if not media.get("idMal") or media.get("isAdult") or not item.get("airingAt"):
                continue
            titles = media.get("title") or {}
            title = titles.get("english") or titles.get("romaji") or titles.get("native")
            if not title:
                continue
            releases.append(Release(
                title=title,
                air_at=datetime.fromtimestamp(item["airingAt"], timezone.utc),
                episode=item.get("episode"),
                mal_id=int(media["idMal"]),
                alt_titles=tuple(t for t in (titles.get("romaji"), titles.get("native")) if t),
                source=SOURCE_ANILIST,
            ))
        if not (block.get("pageInfo") or {}).get("hasNextPage"):
            break
    return releases


# --------------------------------------------------------------------------- AnimeSchedule

_FRACTION = re.compile(r"(\.\d{6})\d+")


def parse_date(value):
    """Date ISO 8601 -> datetime UTC, ou None (absente, ou valeur « nulle » 0001-01-01)."""
    if not value or not isinstance(value, str):
        return None
    text = _FRACTION.sub(r"\1", value.strip().replace("Z", "+00:00"))
    try:
        parsed = datetime.fromisoformat(text)
    except ValueError:
        return None
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=timezone.utc)
    if parsed.year <= NULL_DATE_YEAR:
        return None
    return parsed.astimezone(timezone.utc)


def _lower_keys(item):
    return {str(key).lower(): value for key, value in item.items()}


def _int_or_none(value):
    try:
        number = int(value)
    except (TypeError, ValueError):
        return None
    return number if number > 0 else None


def parse_animeschedule_item(item):
    """Un élément de /timetables -> Release (ou None s'il est inutilisable).

    Les clés sont lues sans tenir compte de la casse : la documentation officielle ne fournit
    pas d'exemple de réponse, mieux vaut ne pas dépendre de « episodeDate » ou « EpisodeDate ».
    """
    if not isinstance(item, dict):
        return None
    data = _lower_keys(item)
    air_at = parse_date(data.get("episodedate"))
    route = data.get("route")
    title = data.get("title") or data.get("english") or data.get("romaji") or data.get("native")
    if not air_at or not route or not title:
        return None
    episode = _int_or_none(data.get("episodenumber"))
    first = _int_or_none(data.get("subtractedepisodenumber"))
    if first and episode and first >= episode:
        first = None
    status = str(data.get("airingstatus") or "").lower()
    return Release(
        title=str(title),
        air_at=air_at,
        episode=episode,
        episode_start=first,
        route=str(route),
        alt_titles=tuple(str(data[key]) for key in ("romaji", "english", "native") if data.get(key)),
        delayed=status.startswith("delayed") or bool(data.get("delayedtext")),
        source=SOURCE_ANIMESCHEDULE,
    )


def _animeschedule_headers():
    return {"Authorization": f"Bearer {ANIMESCHEDULE_TOKEN}", "Accept": "application/json"}


def _list_from_payload(payload):
    if isinstance(payload, list):
        return payload
    if isinstance(payload, dict):
        for value in payload.values():
            if isinstance(value, list):
                return value
    return []


def fetch_animeschedule_week():
    """Planning de la semaine courante (heures converties en UTC). None en cas d'échec."""
    air_type = ANIMESCHEDULE_AIR_TYPE if ANIMESCHEDULE_AIR_TYPE in ("raw", "sub", "dub", "all") else "raw"
    url = f"{ANIMESCHEDULE_API_URL}/timetables/{air_type}"
    try:
        response = requests.get(url, params={"tz": "UTC"}, headers=_animeschedule_headers(), timeout=15)
        if response.status_code in (401, 403):
            logger.error("AnimeSchedule refuse le jeton (HTTP %s) : vérifier ANIMESCHEDULE_TOKEN", response.status_code)
            return None
        if response.status_code == 429:
            logger.warning("AnimeSchedule : limite de requêtes atteinte (120 par minute)")
            return None
        response.raise_for_status()
        items = _list_from_payload(response.json())
    except requests.exceptions.RequestException as error:
        logger.error("Erreur de connexion AnimeSchedule: %s", error)
        return None
    except ValueError as error:
        logger.error("Réponse AnimeSchedule invalide: %s", error)
        return None
    releases = [r for r in (parse_animeschedule_item(item) for item in items) if r]
    if items and not releases:
        logger.error("AnimeSchedule : %d éléments reçus mais aucun exploitable (format inattendu ?)", len(items))
    return releases


# --------------------------------------------------------------------------- choix de la source + cache

_cache = {"week": None, "at": 0.0, "source": None, "releases": []}
_lock = threading.Lock()


def get_week_releases(now=None):
    """(releases triées par heure, source) pour la semaine courante.

    AnimeSchedule d'abord s'il est configuré, AniList sinon (ou en cas d'échec).
    En cas d'échec des deux, on garde les dernières données connues de la semaine.
    """
    start, end = week_bounds(now)
    with _lock:
        fresh = _cache["week"] == start and time.time() - _cache["at"] < CACHE_SECONDS
        if fresh:
            return _cache["releases"], _cache["source"]

        releases, source = None, None
        if ANIMESCHEDULE_TOKEN:
            releases = fetch_animeschedule_week()
            source = SOURCE_ANIMESCHEDULE
        if not releases:
            releases = fetch_anilist_week(start, end)
            source = SOURCE_ANILIST
        if releases:
            releases.sort(key=lambda r: (r.air_at, r.title.lower()))
            _cache.update(week=start, at=time.time(), source=source, releases=releases)
            return releases, source
        if _cache["week"] == start and _cache["releases"]:
            return _cache["releases"], _cache["source"]   # données périmées mais utiles
        return [], source


def reset_cache():
    with _lock:
        _cache.update(week=None, at=0.0, source=None, releases=[])


# --------------------------------------------------------------------------- sélection / pagination

def releases_for_day(releases, day):
    """day = nom anglais du jour (monday…) ; None = toute la semaine."""
    if day is None:
        return list(releases)
    return [r for r in releases if r.weekday == day]


PAGE_SIZE = 8


def paginate(items, page, size=PAGE_SIZE):
    """(éléments de la page, page corrigée, nombre de pages)."""
    pages = max(1, -(-len(items) // size))
    page = min(max(1, page), pages)
    return items[(page - 1) * size: page * size], page, pages


def attach_callbacks(releases):
    """Donne à chaque épisode de la page un bouton : anime_<id MAL> ou sch_<identifiant court>."""
    for release in releases:
        if release.mal_id:
            release.callback = f"anime_{release.mal_id}"
        elif release.route:
            release.callback = f"sch_{db.schedule_route_key(release.route, release.title)}"
        else:
            release.callback = None
    return releases


# --------------------------------------------------------------------------- retrouver la fiche (AnimeSchedule)

_MAL_URL = re.compile(r"myanimelist\.net/anime/(\d+)")


def _mal_id_from_animeschedule(route):
    """Interroge /anime/<route> : le champ websites.mal contient l'adresse MyAnimeList."""
    try:
        response = requests.get(f"{ANIMESCHEDULE_API_URL}/anime/{route}", headers=_animeschedule_headers(), timeout=15)
        if response.status_code != 200:
            return None
        payload = response.json()
    except (requests.exceptions.RequestException, ValueError):
        return None
    if not isinstance(payload, dict):
        return None
    websites = _lower_keys(payload).get("websites")
    mal_url = _lower_keys(websites).get("mal") if isinstance(websites, dict) else None
    match = _MAL_URL.search(mal_url) if isinstance(mal_url, str) else None
    return int(match.group(1)) if match else None


def resolve_mal_id(key):
    """Identifiant MyAnimeList d'un anime du planning AnimeSchedule, ou None.

    1) valeur déjà trouvée (base) ; 2) fiche AnimeSchedule ; 3) recherche AniList par titre.
    """
    entry = db.get_schedule_route(key)
    if not entry:
        return None
    if entry["mal_id"]:
        return entry["mal_id"]
    mal_id = _mal_id_from_animeschedule(entry["route"])
    if not mal_id and entry["title"]:
        found = anilist.search_anime(entry["title"], limit=1)
        mal_id = found[0]["mal_id"] if found else None
    if mal_id:
        db.set_schedule_mal_id(key, mal_id)
    return mal_id


# --------------------------------------------------------------------------- lecture des arguments

FRENCH_DAYS = {"lundi": "monday", "mardi": "tuesday", "mercredi": "wednesday", "jeudi": "thursday",
               "vendredi": "friday", "samedi": "saturday", "dimanche": "sunday"}


def parse_day(argument, now=None):
    """Mot saisi (monday, lundi, today, aujourd'hui, week…) -> nom anglais du jour, ou None pour la semaine."""
    word = (argument or "").strip().lower().replace("’", "'")
    if word in ("today", "aujourd'hui", "aujourdhui"):
        return DAYS[(now or datetime.now(timezone.utc)).astimezone(timezone.utc).weekday()]
    word = FRENCH_DAYS.get(word, word)
    return word if word in DAYS else None
