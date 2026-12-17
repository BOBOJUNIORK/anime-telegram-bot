"""Liens de la liste de sites d'origine."""
from urllib.parse import quote

import requests

from ..config import STREAMING_SITES
from ..text_utils import create_slug


async def check_streaming_availability(anime_title):
    """Vérifie la disponibilité sur les sites de streaming"""
    results = {}
    slug = create_slug(anime_title)
    
    for site in STREAMING_SITES:
        try:
            # Essayer d'abord avec l'URL directe
            if "anime_url" in site:
                if "{slug}" in site["anime_url"]:
                    test_url = site["anime_url"].format(slug=slug)
                else:
                    # Pour Anime-Ultime qui utilise un ID, on utilise la recherche
                    test_url = site["search_url"].format(query=quote(anime_title))
                
                # Faire une requête HEAD pour vérifier si la page existe
                response = requests.head(test_url, timeout=5, allow_redirects=True)
                
                if response.status_code == 200:
                    results[site["name"]] = test_url
                    continue
            
            # Fallback sur la recherche
            search_url = site["search_url"].format(query=quote(anime_title))
            results[site["name"]] = search_url
                
        except requests.exceptions.RequestException:
            # En cas d'erreur, utiliser l'URL de recherche
            search_url = site["search_url"].format(query=quote(anime_title))
            results[site["name"]] = search_url
    
    return results
