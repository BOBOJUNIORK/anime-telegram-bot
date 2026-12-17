"""Recommandations personnalisées."""
from ..database import db
from .anilist import get_anime_by_id, get_top_anime, search_anime_by_genre


def get_personal_recommendations(user_id, limit=5):
    """Génère des recommandations personnalisées basées sur les préférences de l'utilisateur"""
    favorites = db.get_favorites(user_id)
    watchlist = db.get_watchlist(user_id)
    
    if not favorites and not watchlist:
        return get_top_anime(limit=limit)[0]
    
    # Analyser les genres préférés
    genre_counter = {}
    all_anime_ids = set(favorites)
    
    for item in watchlist:
        all_anime_ids.add(item['anime_id'])
    
    for anime_id in all_anime_ids:
        anime = db.get_cached_anime(anime_id) or get_anime_by_id(anime_id)
        if anime and 'genres' in anime:
            for genre in anime['genres']:
                genre_name = genre['name']
                genre_counter[genre_name] = genre_counter.get(genre_name, 0) + 1
    
    # Obtenir les genres les plus populaires
    top_genres = sorted(genre_counter.items(), key=lambda x: x[1], reverse=True)[:3]
    
    # Rechercher des animes similaires
    recommendations = []
    for genre, _ in top_genres:
        genre_recommendations = search_anime_by_genre(genre, limit=limit)
        for rec in genre_recommendations:
            if rec['mal_id'] not in all_anime_ids and rec['mal_id'] not in [r['mal_id'] for r in recommendations]:
                recommendations.append(rec)
                if len(recommendations) >= limit:
                    break
        if len(recommendations) >= limit:
            break
    
    # Compléter avec des animes populaires si nécessaire
    if len(recommendations) < limit:
        top_anime, _ = get_top_anime(limit=limit * 2)
        for anime in top_anime:
            if anime['mal_id'] not in all_anime_ids and anime['mal_id'] not in [r['mal_id'] for r in recommendations]:
                recommendations.append(anime)
                if len(recommendations) >= limit:
                    break
    
    return recommendations[:limit]
