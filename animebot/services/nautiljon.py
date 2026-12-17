"""Informations complémentaires depuis Nautiljon."""
import logging
import re
from urllib.parse import urlencode

import requests

from ..config import NAUTILJON_BASE_URL, NAUTILJON_SEARCH_URL
from ..text_utils import decode_html_entities

logger = logging.getLogger(__name__)


# Cache pour les recherches Nautiljon
nautiljon_cache = {}


def search_nautiljon(query, search_type="anime"):
    """Recherche sur Nautiljon et retourne les résultats"""
    if query in nautiljon_cache:
        return nautiljon_cache[query]
    
    params = {
        'mot': query,
        'type': search_type
    }
    
    try:
        url = f"{NAUTILJON_SEARCH_URL}?{urlencode(params)}"
        response = requests.get(url, timeout=10, headers={
            'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36'
        })
        
        if response.status_code == 200:
            # Extraction basique des résultats (simplifié)
            results = []
            pattern = r'<a href="(/[\w/-]+)" title="([^"]+)">'
            matches = re.findall(pattern, response.text)
            
            for href, title in matches[:5]:  # Limiter à 5 résultats
                if "/mangas/" in href or "/anime/" in href or "/personnages/" in href:
                    results.append({
                        'title': decode_html_entities(title),
                        'url': f"{NAUTILJON_BASE_URL}{href}"
                    })
            
            nautiljon_cache[query] = results
            return results
    except Exception as e:
        logger.error(f"Erreur recherche Nautiljon: {e}")
    
    return []


def get_nautiljon_character_info(character_name):
    """Récupère les informations détaillées d'un personnage sur Nautiljon"""
    results = search_nautiljon(character_name, "personnages")
    if results:
        # Prendre le premier résultat
        character_url = results[0]['url']
        
        try:
            response = requests.get(character_url, timeout=10, headers={
                'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36'
            })
            
            if response.status_code == 200:
                # Extraction des informations de base (simplifié)
                html_content = response.text
                
                # Extraction de la description
                description_match = re.search(r'<div class="description[^>]*>(.*?)</div>', html_content, re.DOTALL)
                description = description_match.group(1).strip() if description_match else ""
                
                # Nettoyage du HTML
                description = re.sub(r'<[^>]+>', '', description)
                description = re.sub(r'\s+', ' ', description).strip()
                
                return {
                    'name': results[0]['title'],
                    'url': character_url,
                    'description': description
                }
        except Exception as e:
            logger.error(f"Erreur chargement personnage Nautiljon: {e}")
    
    return None
