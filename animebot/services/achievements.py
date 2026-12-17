"""Succès débloqués par les utilisateurs."""
from ..database import db
from .anilist import get_anime_by_id


ACHIEVEMENTS = {
    'anime_explorer': {
        'name': '🏆 Explorateur d\'Animes',
        'description': 'Consulter 50 animes différents',
        'condition': lambda user_id: len(db.get_favorites(user_id)) + len(db.get_watchlist(user_id)) >= 50
    },
    'genre_master': {
        'name': '🎭 Maître des Genres',
        'description': 'Explorer 10 genres différents',
        'condition': lambda user_id: check_genre_variety(user_id) >= 10
    },
    'season_watcher': {
        'name': '📅 Observateur de Saisons',
        'description': 'Consulter des animes de 4 saisons différentes',
        'condition': lambda user_id: check_season_variety(user_id) >= 4
    },
    'anime_lover': {
        'name': '❤️ Amoureux d\'Animes',
        'description': 'Ajouter 20 animes aux favoris',
        'condition': lambda user_id: len(db.get_favorites(user_id)) >= 20
    },
    'completionist': {
        'name': '✅ Completionniste',
        'description': 'Marquer 10 animes comme complétés',
        'condition': lambda user_id: len([item for item in db.get_watchlist(user_id) if item['status'] == 'completed']) >= 10
    }
}


def check_genre_variety(user_id):
    """Vérifie la variété des genres explorés par l'utilisateur"""
    favorites = db.get_favorites(user_id)
    watchlist = db.get_watchlist(user_id)
    
    all_anime_ids = set(favorites)
    for item in watchlist:
        all_anime_ids.add(item['anime_id'])
    
    genres = set()
    for anime_id in all_anime_ids:
        anime = db.get_cached_anime(anime_id) or get_anime_by_id(anime_id)
        if anime and 'genres' in anime:
            for genre in anime['genres']:
                genres.add(genre['name'])
    
    return len(genres)


def check_season_variety(user_id):
    """Vérifie la variété des saisons explorées par l'utilisateur"""
    favorites = db.get_favorites(user_id)
    watchlist = db.get_watchlist(user_id)
    
    all_anime_ids = set(favorites)
    for item in watchlist:
        all_anime_ids.add(item['anime_id'])
    
    seasons = set()
    for anime_id in all_anime_ids:
        anime = db.get_cached_anime(anime_id) or get_anime_by_id(anime_id)
        if anime and 'year' in anime and 'season' in anime:
            seasons.add(f"{anime['year']}-{anime.get('season', '')}")
    
    return len(seasons)


def check_achievements(user_id):
    """Vérifie et attribue les achievements à un utilisateur"""
    new_achievements = []
    
    for achievement_id, achievement in ACHIEVEMENTS.items():
        if achievement['condition'](user_id):
            if db.add_achievement(user_id, achievement_id, achievement['name']):
                new_achievements.append(achievement['name'])
    
    return new_achievements
