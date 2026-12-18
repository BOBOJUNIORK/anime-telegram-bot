"""Accès à la base SQLite (utilisateurs, favoris, listes, cache)."""
import json
import os
import sqlite3

from .config import DB_PATH


class AnimeDatabase:
    def __init__(self, db_path="anime_bot.db"):
        self.db_path = db_path
        folder = os.path.dirname(os.path.abspath(db_path))
        os.makedirs(folder, exist_ok=True)
        self.init_db()
    
    def init_db(self):
        """Initialise la base de données avec les tables nécessaires"""
        conn = sqlite3.connect(self.db_path)
        cursor = conn.cursor()
        
        # Table des utilisateurs
        cursor.execute('''
            CREATE TABLE IF NOT EXISTS users (
                user_id INTEGER PRIMARY KEY,
                username TEXT,
                first_name TEXT,
                last_name TEXT,
                language_code TEXT,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            )
        ''')
        
        # Table des favoris
        cursor.execute('''
            CREATE TABLE IF NOT EXISTS favorites (
                user_id INTEGER,
                anime_id INTEGER,
                added_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                PRIMARY KEY (user_id, anime_id),
                FOREIGN KEY (user_id) REFERENCES users (user_id)
            )
        ''')
        
        # Table des listes de visionnage
        cursor.execute('''
            CREATE TABLE IF NOT EXISTS watchlists (
                user_id INTEGER,
                anime_id INTEGER,
                status TEXT CHECK(status IN ('plan_to_watch', 'watching', 'completed', 'dropped')),
                score INTEGER CHECK(score >= 0 AND score <= 10),
                progress INTEGER DEFAULT 0,
                added_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                PRIMARY KEY (user_id, anime_id),
                FOREIGN KEY (user_id) REFERENCES users (user_id)
            )
        ''')
        
        # Table des listes personnalisées
        cursor.execute('''
            CREATE TABLE IF NOT EXISTS custom_lists (
                list_id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id INTEGER,
                list_name TEXT,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                FOREIGN KEY (user_id) REFERENCES users (user_id)
            )
        ''')
        
        # Table des animes dans les listes personnalisées
        cursor.execute('''
            CREATE TABLE IF NOT EXISTS custom_list_items (
                list_id INTEGER,
                anime_id INTEGER,
                added_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                PRIMARY KEY (list_id, anime_id),
                FOREIGN KEY (list_id) REFERENCES custom_lists (list_id)
            )
        ''')
        
        # Table des achievements
        cursor.execute('''
            CREATE TABLE IF NOT EXISTS achievements (
                achievement_id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id INTEGER,
                achievement_type TEXT,
                achievement_name TEXT,
                achieved_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                FOREIGN KEY (user_id) REFERENCES users (user_id)
            )
        ''')
        
        # Table du cache des animes
        cursor.execute('''
            CREATE TABLE IF NOT EXISTS anime_cache (
                anime_id INTEGER PRIMARY KEY,
                title TEXT,
                title_japanese TEXT,
                title_english TEXT,
                image_url TEXT,
                synopsis TEXT,
                score REAL,
                episodes INTEGER,
                status TEXT,
                year INTEGER,
                genres TEXT,
                studios TEXT,
                producers TEXT,
                duration TEXT,
                rating TEXT,
                source TEXT,
                cached_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            )
        ''')
        
        # Table du cache des personnages
        cursor.execute('''
            CREATE TABLE IF NOT EXISTS character_cache (
                character_id INTEGER PRIMARY KEY,
                name TEXT,
                name_kanji TEXT,
                about TEXT,
                image_url TEXT,
                favorites INTEGER,
                animeography TEXT,
                voice_actors TEXT,
                cached_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            )
        ''')
        
        # Liens du planning AnimeSchedule : un identifiant court par anime (callback_data <= 64 octets)
        cursor.execute('''
            CREATE TABLE IF NOT EXISTS schedule_routes (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                route TEXT UNIQUE NOT NULL,
                title TEXT,
                mal_id INTEGER
            )
        ''')
        
        conn.commit()
        conn.close()
    
    def schedule_route_key(self, route, title=None):
        """Identifiant court d'un anime AnimeSchedule (le crée si besoin)."""
        conn = sqlite3.connect(self.db_path)
        conn.execute("INSERT OR IGNORE INTO schedule_routes (route, title) VALUES (?, ?)", (route, title))
        key = conn.execute("SELECT id FROM schedule_routes WHERE route = ?", (route,)).fetchone()[0]
        conn.commit()
        conn.close()
        return key

    def get_schedule_route(self, key):
        """Retourne {'route', 'title', 'mal_id'} pour un identifiant court, ou None."""
        conn = sqlite3.connect(self.db_path)
        row = conn.execute("SELECT route, title, mal_id FROM schedule_routes WHERE id = ?", (key,)).fetchone()
        conn.close()
        return {"route": row[0], "title": row[1], "mal_id": row[2]} if row else None

    def set_schedule_mal_id(self, key, mal_id):
        conn = sqlite3.connect(self.db_path)
        conn.execute("UPDATE schedule_routes SET mal_id = ? WHERE id = ?", (mal_id, key))
        conn.commit()
        conn.close()
    
    def add_user(self, user_id, username, first_name, last_name, language_code):
        """Ajoute un utilisateur à la base de données"""
        conn = sqlite3.connect(self.db_path)
        cursor = conn.cursor()
        
        cursor.execute('''
            INSERT OR IGNORE INTO users (user_id, username, first_name, last_name, language_code)
            VALUES (?, ?, ?, ?, ?)
        ''', (user_id, username, first_name, last_name, language_code))
        
        conn.commit()
        conn.close()
    
    def add_to_favorites(self, user_id, anime_id):
        """Ajoute un anime aux favoris de l'utilisateur"""
        conn = sqlite3.connect(self.db_path)
        cursor = conn.cursor()
        
        cursor.execute('''
            INSERT OR REPLACE INTO favorites (user_id, anime_id)
            VALUES (?, ?)
        ''', (user_id, anime_id))
        
        conn.commit()
        conn.close()
    
    def remove_from_favorites(self, user_id, anime_id):
        """Retire un anime des favoris de l'utilisateur"""
        conn = sqlite3.connect(self.db_path)
        cursor = conn.cursor()
        
        cursor.execute('''
            DELETE FROM favorites 
            WHERE user_id = ? AND anime_id = ?
        ''', (user_id, anime_id))
        
        conn.commit()
        conn.close()
    
    def get_favorites(self, user_id):
        """Récupère les favoris de l'utilisateur"""
        conn = sqlite3.connect(self.db_path)
        cursor = conn.cursor()
        
        cursor.execute('''
            SELECT anime_id FROM favorites 
            WHERE user_id = ?
            ORDER BY added_at DESC
        ''', (user_id,))
        
        results = [row[0] for row in cursor.fetchall()]
        conn.close()
        
        return results
    
    def is_favorite(self, user_id, anime_id):
        """Vérifie si un anime est dans les favoris de l'utilisateur"""
        conn = sqlite3.connect(self.db_path)
        cursor = conn.cursor()
        
        cursor.execute('''
            SELECT COUNT(*) FROM favorites 
            WHERE user_id = ? AND anime_id = ?
        ''', (user_id, anime_id))
        
        result = cursor.fetchone()[0] > 0
        conn.close()
        
        return result
    
    def update_watchlist(self, user_id, anime_id, status, score=None, progress=None):
        """Change le statut sans effacer la note ni la progression existantes."""
        conn = sqlite3.connect(self.db_path)
        cursor = conn.cursor()
        
        cursor.execute('''
            INSERT INTO watchlists (user_id, anime_id, status, score, progress, updated_at)
            VALUES (?, ?, ?, ?, COALESCE(?, 0), CURRENT_TIMESTAMP)
            ON CONFLICT(user_id, anime_id) DO UPDATE SET
                status = excluded.status,
                score = COALESCE(?, watchlists.score),
                progress = COALESCE(?, watchlists.progress),
                updated_at = CURRENT_TIMESTAMP
        ''', (user_id, anime_id, status, score, progress, score, progress))
        
        conn.commit()
        conn.close()
    
    def get_watchlist(self, user_id, status=None):
        """Récupère la liste de visionnage de l'utilisateur"""
        conn = sqlite3.connect(self.db_path)
        cursor = conn.cursor()
        
        if status:
            cursor.execute('''
                SELECT anime_id, status, score, progress FROM watchlists 
                WHERE user_id = ? AND status = ?
                ORDER BY updated_at DESC
            ''', (user_id, status))
        else:
            cursor.execute('''
                SELECT anime_id, status, score, progress FROM watchlists 
                WHERE user_id = ?
                ORDER BY updated_at DESC
            ''', (user_id,))
        
        results = []
        for row in cursor.fetchall():
            results.append({
                'anime_id': row[0],
                'status': row[1],
                'score': row[2],
                'progress': row[3]
            })
        
        conn.close()
        return results
    
    def get_watch_status(self, user_id, anime_id):
        """Récupère le statut de visionnage d'un anime pour un utilisateur"""
        conn = sqlite3.connect(self.db_path)
        cursor = conn.cursor()
        
        cursor.execute('''
            SELECT status, score, progress FROM watchlists 
            WHERE user_id = ? AND anime_id = ?
        ''', (user_id, anime_id))
        
        result = cursor.fetchone()
        conn.close()
        
        if result:
            return {
                'status': result[0],
                'score': result[1],
                'progress': result[2]
            }
        return None
    
    def create_custom_list(self, user_id, list_name):
        """Crée une liste personnalisée pour l'utilisateur"""
        conn = sqlite3.connect(self.db_path)
        cursor = conn.cursor()
        
        cursor.execute('''
            INSERT INTO custom_lists (user_id, list_name)
            VALUES (?, ?)
        ''', (user_id, list_name))
        
        list_id = cursor.lastrowid
        conn.commit()
        conn.close()
        
        return list_id
    
    def add_to_custom_list(self, list_id, anime_id):
        """Ajoute un anime à une liste personnalisée"""
        conn = sqlite3.connect(self.db_path)
        cursor = conn.cursor()
        
        cursor.execute('''
            INSERT OR IGNORE INTO custom_list_items (list_id, anime_id)
            VALUES (?, ?)
        ''', (list_id, anime_id))
        
        conn.commit()
        conn.close()
    
    def remove_from_custom_list(self, list_id, anime_id):
        """Retire un anime d'une liste personnalisée"""
        conn = sqlite3.connect(self.db_path)
        cursor = conn.cursor()
        
        cursor.execute('''
            DELETE FROM custom_list_items 
            WHERE list_id = ? AND anime_id = ?
        ''', (list_id, anime_id))
        
        conn.commit()
        conn.close()
    
    def get_custom_lists(self, user_id):
        """Récupère les listes personnalisées de l'utilisateur"""
        conn = sqlite3.connect(self.db_path)
        cursor = conn.cursor()
        
        cursor.execute('''
            SELECT list_id, list_name FROM custom_lists 
            WHERE user_id = ?
            ORDER BY created_at DESC
        ''', (user_id,))
        
        results = []
        for row in cursor.fetchall():
            results.append({
                'list_id': row[0],
                'list_name': row[1]
            })
        
        conn.close()
        return results
    
    def get_custom_list_items(self, list_id):
        """Récupère les animes d'une liste personnalisée"""
        conn = sqlite3.connect(self.db_path)
        cursor = conn.cursor()
        
        cursor.execute('''
            SELECT anime_id FROM custom_list_items 
            WHERE list_id = ?
            ORDER BY added_at DESC
        ''', (list_id,))
        
        results = [row[0] for row in cursor.fetchall()]
        conn.close()
        
        return results
    
    def add_achievement(self, user_id, achievement_type, achievement_name):
        """Ajoute un achievement à l'utilisateur"""
        conn = sqlite3.connect(self.db_path)
        cursor = conn.cursor()
        
        # Vérifie si l'achievement existe déjà
        cursor.execute('''
            SELECT COUNT(*) FROM achievements 
            WHERE user_id = ? AND achievement_type = ?
        ''', (user_id, achievement_type))
        
        if cursor.fetchone()[0] == 0:
            cursor.execute('''
                INSERT INTO achievements (user_id, achievement_type, achievement_name)
                VALUES (?, ?, ?)
            ''', (user_id, achievement_type, achievement_name))
            
            conn.commit()
            conn.close()
            return True
        
        conn.close()
        return False
    
    def get_achievements(self, user_id):
        """Récupère les achievements de l'utilisateur"""
        conn = sqlite3.connect(self.db_path)
        cursor = conn.cursor()
        
        cursor.execute('''
            SELECT achievement_type, achievement_name, achieved_at 
            FROM achievements 
            WHERE user_id = ?
            ORDER BY achieved_at DESC
        ''', (user_id,))
        
        results = []
        for row in cursor.fetchall():
            results.append({
                'type': row[0],
                'name': row[1],
                'achieved_at': row[2]
            })
        
        conn.close()
        return results
    
    def cache_anime(self, anime_data):
        """Met en cache les données d'un anime"""
        conn = sqlite3.connect(self.db_path)
        cursor = conn.cursor()
        
        # Convertir les listes en JSON pour le stockage
        genres_json = json.dumps([g['name'] for g in anime_data.get('genres', [])])
        studios_json = json.dumps([s['name'] for s in anime_data.get('studios', [])])
        producers_json = json.dumps([p['name'] for p in anime_data.get('producers', [])])
        
        # Gérer les images correctement
        images = anime_data.get('images', {})
        image_url = None
        if images.get('jpg'):
            image_url = images['jpg'].get('large_image_url') or images['jpg'].get('image_url')
        
        cursor.execute('''
            INSERT OR REPLACE INTO anime_cache 
            (anime_id, title, title_japanese, title_english, image_url, synopsis, 
             score, episodes, status, year, genres, studios, producers, duration, rating, source)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        ''', (
            anime_data.get('mal_id'),
            anime_data.get('title'),
            anime_data.get('title_japanese'),
            anime_data.get('title_english'),
            image_url,
            anime_data.get('synopsis'),
            anime_data.get('score'),
            anime_data.get('episodes'),
            anime_data.get('status'),
            anime_data.get('year'),
            genres_json,
            studios_json,
            producers_json,
            anime_data.get('duration'),
            anime_data.get('rating'),
            anime_data.get('source')
        ))
        
        conn.commit()
        conn.close()
    
    def get_cached_anime(self, anime_id):
        """Récupère un anime depuis le cache"""
        conn = sqlite3.connect(self.db_path)
        cursor = conn.cursor()
        
        cursor.execute('''
            SELECT * FROM anime_cache WHERE anime_id = ?
        ''', (anime_id,))
        
        row = cursor.fetchone()
        conn.close()
        
        if row:
            # Reconstruire l'objet anime à partir des données en cache
            return {
                'mal_id': row[0],
                'title': row[1],
                'title_japanese': row[2],
                'title_english': row[3],
                'images': {'jpg': {'image_url': row[4], 'large_image_url': row[4]}},
                'synopsis': row[5],
                'score': row[6],
                'episodes': row[7],
                'status': row[8],
                'year': row[9],
                'genres': [{'name': name} for name in json.loads(row[10])],
                'studios': [{'name': name} for name in json.loads(row[11])],
                'producers': [{'name': name} for name in json.loads(row[12])],
                'duration': row[13],
                'rating': row[14],
                'source': row[15]
            }
        return None
    
    def is_anime_cache_fresh(self, anime_id):
        """6 h pour un anime qui peut encore changer, 7 jours pour les autres."""
        conn = sqlite3.connect(self.db_path)
        row = conn.execute(
            "SELECT status, (julianday('now') - julianday(cached_at)) * 24 "
            "FROM anime_cache WHERE anime_id = ?", (anime_id,)
        ).fetchone()
        conn.close()
        if not row or row[1] is None:
            return False
        changing = ("En cours", "À venir", "En pause", "Currently Airing", "Not yet aired")
        return row[1] < (6 if row[0] in changing else 168)
    
    def cache_character(self, character_data):
        """Met en cache les données d'un personnage"""
        conn = sqlite3.connect(self.db_path)
        cursor = conn.cursor()
        
        # Convertir les listes en JSON pour le stockage
        animeography_json = json.dumps(character_data.get('animeography', []))
        voice_actors_json = json.dumps(character_data.get('voices', []))
        
        # Gérer les images correctement
        images = character_data.get('images', {})
        image_url = None
        if images.get('jpg'):
            image_url = images['jpg'].get('image_url')
        
        cursor.execute('''
            INSERT OR REPLACE INTO character_cache 
            (character_id, name, name_kanji, about, image_url, favorites, animeography, voice_actors)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?)
        ''', (
            character_data.get('mal_id'),
            character_data.get('name'),
            character_data.get('name_kanji'),
            character_data.get('about'),
            image_url,
            character_data.get('favorites'),
            animeography_json,
            voice_actors_json
        ))
        
        conn.commit()
        conn.close()
    
    def get_cached_character(self, character_id):
        """Récupère un personnage depuis le cache"""
        conn = sqlite3.connect(self.db_path)
        cursor = conn.cursor()
        
        cursor.execute('''
            SELECT * FROM character_cache WHERE character_id = ?
        ''', (character_id,))
        
        row = cursor.fetchone()
        conn.close()
        
        if row:
            # Reconstruire l'objet character à partir des données en cache
            return {
                'mal_id': row[0],
                'name': row[1],
                'name_kanji': row[2],
                'about': row[3],
                'images': {'jpg': {'image_url': row[4]}},
                'favorites': row[5],
                'animeography': json.loads(row[6]),
                'voices': json.loads(row[7])
            }
        return None


# Initialisation de la base de données
db = AnimeDatabase(DB_PATH)
