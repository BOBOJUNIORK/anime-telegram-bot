"""Données AniList et AnimeSchedule simulées, partagées par les tests (aucun import de telegram)."""
import datetime as _dt

MEDIA = {
    "idMal": 1, "id": 11, "title": {"romaji": "Naruto", "english": "Naruto", "native": "ナルト"},
    "genres": ["Action"], "status": "FINISHED", "averageScore": 80, "episodes": 12,
    "seasonYear": 2002, "season": "FALL", "source": "MANGA", "duration": 23,
    "description": "Tom & Jerry <3 l'ami « fort ». " * 200, "coverImage": {"large": "https://example.org/cover.jpg"},
    "studios": {"nodes": [{"name": "Studio", "isAnimationStudio": True},
                          {"name": "Producteur", "isAnimationStudio": False}]},
    "trailer": {"site": "youtube", "id": "abc"},
    "characters": {"edges": [
        {"role": "MAIN", "voiceActors": [],
         "node": {"id": n, "name": {"full": f"Héros {n}"}, "image": {}, "description": "x"}}
        for n in range(1, 16)]},
    "externalLinks": [
        {"site": "Crunchyroll", "url": "https://example.org/en", "type": "STREAMING", "language": "English"},
        {"site": "ADN", "url": "https://example.org/fr", "type": "STREAMING", "language": "French"},
        {"site": "Twitter", "url": "https://example.org/social", "type": "SOCIAL", "language": None},
        {"site": "Fermé", "url": "https://example.org/old", "type": "STREAMING", "isDisabled": True},
    ],
}
CHARACTER = {"id": 5, "name": {"full": "Héros 5 & <Cie>"}, "description": "Il l'a dit & <fait>. 😀 " * 120, "favourites": 1,
             "image": {}, "media": {"edges": []}}


def _airing(day, hour, minute, mal_id, title, episode, adult=False):
    """Un épisode AniList ; day 0 = lundi 14 décembre 2026 (heure UTC)."""
    when = _dt.datetime(2026, 12, 14 + day, hour, minute, tzinfo=_dt.timezone.utc)
    return {"episode": episode, "airingAt": int(when.timestamp()),
            "media": {"idMal": mal_id, "isAdult": adult, "title": {"romaji": title, "english": None, "native": "日本"}}}


# 20 sorties le jeudi (de quoi tester la pagination), quelques-unes les autres jours, et deux cas à ignorer
SCHEDULE_ITEMS = (
    [_airing(3, 1 + n // 2, 30 * (n % 2), 100 + n, f"Titre {n} & <Cie>" if n % 3 == 0 else f"Titre {n}", n + 1)
     for n in range(20)]
    + [_airing(3, 22, 0, 200, "Un titre vraiment très long " * 6, 1)]
    + [_airing(d, 9, 0, 300 + d, f"Jour {d}", 5) for d in (0, 1, 2, 4, 5, 6)]
    + [_airing(3, 12, 0, None, "Sans fiche MAL", 1), _airing(3, 13, 0, 400, "Adulte", 1, adult=True)]
)


def fake_anilist(query, variables=None):
    return {"Media": MEDIA, "Character": CHARACTER,
            "Page": {"media": [MEDIA], "characters": [CHARACTER, dict(CHARACTER, id=6)],
                     "airingSchedules": SCHEDULE_ITEMS,
                     "pageInfo": {"lastPage": 3, "hasNextPage": False}}}


# AnimeSchedule : les clés sont volontairement écrites de deux façons (camelCase / PascalCase)
ANIMESCHEDULE_TIMETABLE = [
    {"title": "Sword & Sorcery <2>", "route": "sword-sorcery-2", "romaji": "Kenmajutsu 2", "episodeDate": "2026-12-17T15:30:00Z",
     "episodeNumber": 11, "subtractedEpisodeNumber": 0, "airingStatus": "aired", "airType": "raw"},
    {"Title": "Double épisode", "Route": "double-episode", "EpisodeDate": "2026-12-17T16:00:00.1234567Z",
     "EpisodeNumber": 12, "SubtractedEpisodeNumber": 11, "AiringStatus": "unaired"},
    {"title": "Reporté", "route": "reporte", "episodeDate": "2026-12-17T17:00:00+00:00", "episodeNumber": 3,
     "airingStatus": "delayed-air", "delayedText": "Reporté d'une semaine"},
    {"title": "Date nulle", "route": "date-nulle", "episodeDate": "0001-01-01T00:00:00Z", "episodeNumber": 1},
    {"title": "Sans route", "episodeDate": "2026-12-17T18:00:00Z", "episodeNumber": 1},
    {"title": "Lundi", "route": "lundi", "episodeDate": "2026-12-14T09:00:00Z", "episodeNumber": 7},
] + [{"title": f"Série {n}", "route": f"serie-{n}", "episodeDate": f"2026-12-17T{8 + n // 2:02d}:{30 * (n % 2):02d}:00Z",
      "episodeNumber": n} for n in range(1, 13)]

# Pour /anime/<route> : routes dont la fiche AnimeSchedule donne l'adresse MyAnimeList
ANIMESCHEDULE_MAL = {"sword-sorcery-2": "https://myanimelist.net/anime/777/Sword", "lundi": "https://myanimelist.net/anime/778"}


class FakeResponse:
    def __init__(self, status=200, payload=None):
        self.status_code, self._payload = status, payload

    def json(self):
        return self._payload

    def raise_for_status(self):
        if self.status_code >= 400:
            import requests
            raise requests.exceptions.HTTPError(f"HTTP {self.status_code}")


def fake_animeschedule_get(url, params=None, headers=None, timeout=None):
    """Remplace requests.get pour l'API AnimeSchedule (jeton exigé, comme en vrai)."""
    if not headers or not str(headers.get("Authorization", "")).startswith("Bearer "):
        return FakeResponse(401, {})
    if "/timetables" in url:
        return FakeResponse(200, ANIMESCHEDULE_TIMETABLE)
    route = url.rsplit("/", 1)[-1]
    if route in ANIMESCHEDULE_MAL:
        return FakeResponse(200, {"route": route, "websites": {"mal": ANIMESCHEDULE_MAL[route], "aniList": None}})
    return FakeResponse(404, {})
