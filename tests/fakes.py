"""Données AniList simulées, partagées par les tests (aucun import de telegram)."""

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


def fake_anilist(query, variables=None):
    return {"Media": MEDIA, "Character": CHARACTER,
            "Page": {"media": [MEDIA], "characters": [CHARACTER, dict(CHARACTER, id=6)],
                     "pageInfo": {"lastPage": 3}}}
