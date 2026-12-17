"""Anime similaires : recommandations des utilisateurs AniList, puis genres et thèmes."""
import math
import re

from . import anilist

TARGET_QUERY = f"""
query ($id: Int!) {{
  Media(idMal: $id, type: ANIME) {{
    id title {{ romaji english }} genres isAdult
    tags {{ name rank }}
    relations {{ edges {{ node {{ id }} }} }}
    recommendations(sort: RATING_DESC, perPage: 20) {{
      nodes {{ rating mediaRecommendation {{ {anilist.ANILIST_MEDIA_FIELDS} isAdult tags {{ name rank }} }} }}
    }}
  }}
}}
"""


def franchise_key(title):
    """Rapproche les saisons d'une même série : « X », « X Season 2 », « X: Suite »."""
    key = (title or "").lower().strip()
    key = re.split(r": | -| season \d| \d+(?:st|nd|rd|th) season| part \d| the movie", key)[0]
    return re.sub(r"\s+(?:ii|iii|iv|v|vi)$", "", key).strip()


def _tags(media):
    return {t["name"]: t["rank"] for t in media.get("tags") or [] if (t.get("rank") or 0) >= 40}


def _compare(source, candidate):
    """Retourne (score de 0 à 1, genres communs, nombre de tags communs)."""
    source_genres = set(source.get("genres") or [])
    genres = set(candidate.get("genres") or [])
    shared = source_genres & genres
    genre_score = len(shared) / len(source_genres | genres) if source_genres | genres else 0
    source_tags, tags = _tags(source), _tags(candidate)
    common = source_tags.keys() & tags.keys()
    total = sum(source_tags.values())
    tag_score = sum(min(source_tags[n], tags[n]) for n in common) / total if total else 0
    return 0.4 * genre_score + 0.6 * tag_score, shared, len(common)


def _required_genres(source):
    """Au moins la moitié des genres d'origine, et jamais un seul s'il y en a plusieurs."""
    count = len(set(source.get("genres") or []))
    return max(min(2, count), math.ceil(count / 2))


def get_similar_anime(anime_id, limit=5):
    """Liste d'anime proches, [] si aucun ne l'est assez, None si AniList ne répond pas."""
    data = anilist._anilist_request(TARGET_QUERY, {"id": int(anime_id)})
    if data is None or not data.get("Media"):
        return None
    source = data["Media"]
    needed = _required_genres(source)

    # Suites, préquelles et dérivés ne sont pas des « similaires »
    excluded = {source.get("id")}
    excluded |= {e["node"]["id"] for e in (source.get("relations") or {}).get("edges") or []}
    titles = source.get("title") or {}
    seen = {franchise_key(titles.get(k)) for k in ("english", "romaji")} - {""}

    results = []

    def keep(media, score, shared, by_community):
        anime = anilist._normalize_anilist_media(media)
        if not anime or media.get("id") in excluded:
            return
        if media.get("isAdult") and not source.get("isAdult"):
            return
        keys = {franchise_key(t) for t in (anime["title"], (media.get("title") or {}).get("romaji"))} - {""}
        if keys & seen:
            return
        seen.update(keys)
        excluded.add(media.get("id"))
        anime.update(shared_genres=sorted(shared), by_community=by_community, similarity=score)
        results.append(anime)

    # 1. Recommandations votées par les utilisateurs, filtrées sur les genres
    nodes = (source.get("recommendations") or {}).get("nodes") or []
    nodes = [n for n in nodes if n.get("mediaRecommendation") and (n.get("rating") or 0) > 0]
    best = max((n["rating"] for n in nodes), default=1)
    ranked = []
    for node in nodes:
        media = node["mediaRecommendation"]
        score, shared, _ = _compare(source, media)
        if len(shared) >= needed:
            ranked.append((0.5 * node["rating"] / best + 0.5 * score, media, shared))
    for score, media, shared in sorted(ranked, key=lambda r: r[0], reverse=True):
        if len(results) < limit:
            keep(media, score, shared, True)

    # 2. Complément : genres et thèmes communs (anime récents, peu de votes)
    if len(results) < limit and source.get("genres"):
        source_tags = _tags(source)
        top_tags = sorted(source_tags, key=source_tags.get, reverse=True)[:4]
        declarations = "$genres: [String]" + (", $tags: [String]" if top_tags else "")
        arguments = "genre_in: $genres" + (", tag_in: $tags, minimumTagRank: 50" if top_tags else "")
        query = f"""
        query ({declarations}) {{
          Page(perPage: 50) {{
            media(type: ANIME, isAdult: false, {arguments}, sort: POPULARITY_DESC) {{
              {anilist.ANILIST_MEDIA_FIELDS} tags {{ name rank }}
            }}
          }}
        }}
        """
        variables = {"genres": source["genres"]}
        if top_tags:
            variables["tags"] = top_tags
        page = (anilist._anilist_request(query, variables) or {}).get("Page") or {}
        ranked = []
        for media in page.get("media") or []:
            score, shared, common_tags = _compare(source, media)
            if len(shared) >= needed and common_tags >= min(2, len(source_tags)):
                ranked.append((score, media, shared))
        # Tri par proximité et non par popularité
        for score, media, shared in sorted(ranked, key=lambda r: r[0], reverse=True):
            if len(results) < limit:
                keep(media, score, shared, False)

    anilist._cache_anime_list(results)
    return results
