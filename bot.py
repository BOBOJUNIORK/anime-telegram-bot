#!/usr/bin/env python3
# -*- coding: utf-8 -*-

import os
import logging
import sqlite3
import json
import requests
import asyncio
from datetime import datetime, timedelta
from telegram import (
    Update,
    InlineKeyboardButton,
    InlineKeyboardMarkup,
    KeyboardButton,
    ReplyKeyboardMarkup,
    WebAppInfo
)
from telegram.ext import (
    Application,
    CommandHandler,
    MessageHandler,
    CallbackQueryHandler,
    filters,
    ContextTypes,
    ConversationHandler
)
from openai import AsyncOpenAI

# Configuration des tokens (à définir dans les variables d'environnement)
TELEGRAM_TOKEN = os.getenv("TELEGRAM_TOKEN", "VOTRE_TOKEN_TELEGRAM")
OPENAI_API_KEY = os.getenv("OPENAI_API_KEY", "VOTRE_CLE_OPENAI")
ANILIST_CLIENT_ID = os.getenv("ANILIST_CLIENT_ID", "anime-telegram-bot")

# Configuration des logs
logging.basicConfig(
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s',
    level=logging.INFO
)
logger = logging.getLogger(__name__)

# Base de données SQLite pour le cache et les préférences
DB_PATH = "anime_bot.db"

# Langues supportées
LANGUAGES = {
    'fr': {
        'start': "✨ *Bonjour !* Je suis votre assistant d'exploration d'anime.\n\n"
                 "Utilisez /help pour découvrir mes fonctionnalités ou commencez directement avec :\n"
                 "• /search [nom] - Rechercher un anime\n"
                 "• /random - Anime aléatoire\n"
                 "• /top - Top des animes",
        'help': "*Commandes disponibles :*\n\n"
                "🔍 *Recherche & Découverte*\n"
                "/search [nom] - Rechercher un anime\n"
                "/random - Anime aléatoire\n"
                "/season [saison] [année] - Animes de la saison\n"
                "/schedule - Planning des sorties\n\n"
                "📚 *Gestion personnelle*\n"
                "/favorites - Vos favoris\n"
                "/watchlist - Liste de visionnage\n"
                "/stats - Statistiques personnelles\n\n"
                "🤖 *IA & Recommandations*\n"
                "/ai [question] - Assistant IA sur les animes\n"
                "/recommend - Recommandations personnalisées\n\n"
                "🌍 *Paramètres*\n"
                "/lang [fr/en] - Changer de langue\n"
                "/settings - Personnaliser l'expérience",
        'error': "❌ Une erreur est survenue. Veuillez réessayer plus tard.",
        'no_results': "Aucun résultat trouvé. Essayez un autre terme.",
        'added_favorite': "✅ Ajouté à vos favoris !",
        'removed_favorite': "🗑️ Supprimé des favoris.",
        'ai_waiting': "⏳ L'IA réfléchit à votre question...",
        'achievements_title': "🏆 Vos réalisations",
        'stats_title': "📊 Vos statistiques",
        'streaming_links': "📺 *Où regarder :*"
    },
    'en': {
        'start': "✨ *Hello!* I'm your anime discovery assistant.\n\n"
                 "Use /help to see features or start with:\n"
                 "• /search [name] - Search anime\n"
                 "• /random - Random anime\n"
                 "• /top - Top animes",
        'help': "*Available commands :*\n\n"
                "🔍 *Search & Discovery*\n"
                "/search [name] - Search anime\n"
                "/random - Random anime\n"
                "/season [season] [year] - Seasonal anime\n"
                "/schedule - Release schedule\n\n"
                "📚 *Personal Management*\n"
                "/favorites - Your favorites\n"
                "/watchlist - Watchlist\n"
                "/stats - Personal stats\n\n"
                "🤖 *AI & Recommendations*\n"
                "/ai [question] - Anime AI assistant\n"
                "/recommend - Personalized recommendations\n\n"
                "🌍 *Settings*\n"
                "/lang [fr/en] - Change language\n"
                "/settings - Customize experience",
        'error': "❌ An error occurred. Please try again later.",
        'no_results': "No results found. Try another term.",
        'added_favorite': "✅ Added to favorites!",
        'removed_favorite': "🗑️ Removed from favorites.",
        'ai_waiting': "⏳ The AI is thinking about your question...",
        'achievements_title': "🏆 Your achievements",
        'stats_title': "📊 Your statistics",
        'streaming_links': "📺 *Where to watch:*"
    }
}

# États pour les conversations
(ADDING_FAVORITE, AI_CHAT) = range(2)

class AnimeBot:
    def __init__(self):
        self.db = self.init_db()
        self.openai_client = AsyncOpenAI(api_key=OPENAI_API_KEY)
        self.user_context = {}
        self.achievements_config = {
            'anime_explorer': {'threshold': 50, 'badge': '🏆', 'desc': '50 animes consultés'},
            'genre_master': {'threshold': 10, 'badge': '🎭', 'desc': '10 genres différents'},
            'season_watcher': {'threshold': 4, 'badge': '📅', 'desc': '4 saisons complètes'}
        }

    def init_db(self):
        """Initialise la base de données SQLite"""
        conn = sqlite3.connect(DB_PATH)
        cursor = conn.cursor()
        
        # Table des utilisateurs
        cursor.execute('''
        CREATE TABLE IF NOT EXISTS users (
            user_id INTEGER PRIMARY KEY,
            lang TEXT DEFAULT 'fr',
            favorites TEXT DEFAULT '[]',
            watchlist TEXT DEFAULT '[]',
            viewed_count INTEGER DEFAULT 0,
            genres TEXT DEFAULT '[]',
            last_active TIMESTAMP,
            achievements TEXT DEFAULT '{}'
        )
        ''')
        
        # Table de cache des animes
        cursor.execute('''
        CREATE TABLE IF NOT EXISTS anime_cache (
            id INTEGER PRIMARY KEY,
            data TEXT NOT NULL,
            last_updated TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        )
        ''')
        
        conn.commit()
        return conn

    def get_user_data(self, user_id):
        """Récupère les données utilisateur"""
        cursor = self.db.cursor()
        cursor.execute("SELECT * FROM users WHERE user_id = ?", (user_id,))
        user = cursor.fetchone()
        
        if not user:
            cursor.execute(
                "INSERT INTO users (user_id) VALUES (?)",
                (user_id,)
            )
            self.db.commit()
            return self.get_user_data(user_id)
        
        return {
            'user_id': user[0],
            'lang': user[1],
            'favorites': json.loads(user[2]),
            'watchlist': json.loads(user[3]),
            'viewed_count': user[4],
            'genres': json.loads(user[5]),
            'last_active': user[6],
            'achievements': json.loads(user[7])
        }

    def update_user_data(self, user_id, **kwargs):
        """Met à jour les données utilisateur"""
        cursor = self.db.cursor()
        
        # Préparer les champs à mettre à jour
        fields = []
        values = []
        for key, value in kwargs.items():
            if key in ['favorites', 'watchlist', 'genres', 'achievements']:
                value = json.dumps(value)
            fields.append(f"{key} = ?")
            values.append(value)
        
        values.append(user_id)
        query = f"UPDATE users SET {', '.join(fields)} WHERE user_id = ?"
        
        cursor.execute(query, tuple(values))
        self.db.commit()

    async def start(self, update: Update, context: ContextTypes.DEFAULT_TYPE):
        """Commande /start"""
        user_id = update.effective_user.id
        user_data = self.get_user_data(user_id)
        lang = user_data['lang']
        
        await update.message.reply_markdown(
            LANGUAGES[lang]['start'],
            reply_markup=self.get_main_menu(lang)
        )

    async def help_command(self, update: Update, context: ContextTypes.DEFAULT_TYPE):
        """Commande /help"""
        user_id = update.effective_user.id
        user_data = self.get_user_data(user_id)
        lang = user_data['lang']
        
        await update.message.reply_markdown(
            LANGUAGES[lang]['help'],
            reply_markup=self.get_main_menu(lang)
        )

    def get_main_menu(self, lang):
        """Génère le clavier principal"""
        buttons = [
            [KeyboardButton("🔍 Rechercher un anime"), KeyboardButton("🎲 Anime aléatoire")],
            [KeyboardButton("🏆 Top animes"), KeyboardButton("📅 Planning")],
            [KeyboardButton("📚 Mes listes"), KeyboardButton("🤖 Assistant IA")]
        ]
        return ReplyKeyboardMarkup(buttons, resize_keyboard=True)

    async def search(self, update: Update, context: ContextTypes.DEFAULT_TYPE):
        """Commande /search"""
        query = ' '.join(context.args)
        if not query:
            await update.message.reply_text("Veuillez spécifier un terme de recherche.")
            return
        
        user_id = update.effective_user.id
        user_data = self.get_user_data(user_id)
        lang = user_data['lang']
        
        # Recherche via AniList API
        try:
            results = await self.search_anilist(query)
            if not results:
                await update.message.reply_text(LANGUAGES[lang]['no_results'])
                return
            
            # Affichage des résultats
            keyboard = []
            for anime in results[:5]:
                keyboard.append([InlineKeyboardButton(
                    f"{anime['title']} ({anime['year']})",
                    callback_data=f"anime_detail_{anime['id']}"
                )])
            
            reply_markup = InlineKeyboardMarkup(keyboard)
            await update.message.reply_text(
                "Voici ce que j'ai trouvé :",
                reply_markup=reply_markup
            )
            
        except Exception as e:
            logger.error(f"Search error: {e}")
            await update.message.reply_text(LANGUAGES[lang]['error'])

    async def search_anilist(self, query):
        """Recherche d'anime via AniList API"""
        query = '''
        query ($search: String) {
            Page {
                media(search: $search, type: ANIME, isAdult: false) {
                    id
                    title {
                        romaji
                        english
                    }
                    startDate {
                        year
                    }
                    coverImage {
                        large
                    }
                    description
                    genres
                    averageScore
                    episodes
                    trailer {
                        id
                        site
                    }
                }
            }
        }
        '''
        
        variables = {'search': query}
        response = requests.post(
            'https://graphql.anilist.co',
            json={'query': query, 'variables': variables}
        )
        
        if response.status_code == 200:
            data = response.json()
            results = []
            for media in data['data']['Page']['media']:
                results.append({
                    'id': media['id'],
                    'title': media['title']['romaji'] or media['title']['english'],
                    'year': media['startDate']['year'] or 'N/A',
                    'genres': media['genres'][:3],
                    'score': media['averageScore'],
                    'episodes': media['episodes'] or 'N/A',
                    'description': media['description'].replace('<br>', '\n').replace('<i>', '*').replace('</i>', '*'),
                    'trailer_id': media['trailer']['id'] if media['trailer'] else None
                })
            return results
        return []

    async def anime_detail(self, update: Update, context: ContextTypes.DEFAULT_TYPE):
        """Affiche les détails d'un anime"""
        query = update.callback_query
        await query.answer()
        
        anime_id = int(query.data.split('_')[2])
        user_id = update.effective_user.id
        user_data = self.get_user_data(user_id)
        lang = user_data['lang']
        
        # Récupération des données
        anime = await self.get_anime_from_cache(anime_id)
        if not anime:
            anime = await self.fetch_anime_detail(anime_id)
            if anime:
                self.cache_anime(anime_id, anime)
        
        if not anime:
            await query.edit_message_text(LANGUAGES[lang]['error'])
            return
        
        # Mise à jour des statistiques utilisateur
        self.update_user_data(
            user_id,
            viewed_count=user_data['viewed_count'] + 1,
            genres=list(set(user_data['genres'] + anime['genres']))
        )
        
        # Vérification des réalisations
        await self.check_achievements(update, context, user_id)
        
        # Génération du message
        message = (
            f"🎬 *{anime['title']}* ({anime['year']})\n"
            f"⭐ Note: {anime['score']/10 if anime['score'] else 'N/A'}\n"
            f"📺 Épisodes: {anime['episodes']}\n"
            f"🎭 Genres: {', '.join(anime['genres'])}\n\n"
            f"{anime['description'][:500]}..."
        )
        
        # Boutons d'action
        keyboard = [
            [InlineKeyboardButton("📝 Synopsis complet", callback_data=f"synopsis_{anime_id}")],
            [InlineKeyboardButton("🎬 Trailer", callback_data=f"trailer_{anime_id}")],
            [InlineKeyboardButton("🎯 Recommandations", callback_data=f"recommend_{anime_id}")]
        ]
        
        # Bouton favoris
        if anime_id in user_data['favorites']:
            keyboard.append([InlineKeyboardButton("❤️ Retirer des favoris", callback_data=f"unfav_{anime_id}")])
        else:
            keyboard.append([InlineKeyboardButton("🤍 Ajouter aux favoris", callback_data=f"fav_{anime_id}")])
        
        reply_markup = InlineKeyboardMarkup(keyboard)
        await query.edit_message_text(message, reply_markup=reply_markup, parse_mode='Markdown')

    async def fetch_anime_detail(self, anime_id):
        """Récupère les détails complets d'un anime"""
        query = '''
        query ($id: Int) {
            Media(id: $id, type: ANIME) {
                id
                title {
                    romaji
                    english
                }
                startDate {
                    year
                }
                coverImage {
                    large
                }
                description
                genres
                averageScore
                episodes
                trailer {
                    id
                    site
                }
                streamingEpisodes {
                    site
                    url
                }
            }
        }
        '''
        
        variables = {'id': anime_id}
        response = requests.post(
            'https://graphql.anilist.co',
            json={'query': query, 'variables': variables}
        )
        
        if response.status_code == 200:
            data = response.json()['data']['Media']
            return {
                'id': data['id'],
                'title': data['title']['romaji'] or data['title']['english'],
                'year': data['startDate']['year'] or 'N/A',
                'genres': data['genres'][:3],
                'score': data['averageScore'],
                'episodes': data['episodes'] or 'N/A',
                'description': data['description'].replace('<br>', '\n').replace('<i>', '*').replace('</i>', '*'),
                'trailer_id': data['trailer']['id'] if data['trailer'] else None,
                'streaming_links': data['streamingEpisodes']
            }
        return None

    def cache_anime(self, anime_id, data):
        """Met en cache les données d'un anime"""
        cursor = self.db.cursor()
        cursor.execute(
            "INSERT OR REPLACE INTO anime_cache (id, data) VALUES (?, ?)",
            (anime_id, json.dumps(data))
        )
        self.db.commit()

    async def get_anime_from_cache(self, anime_id):
        """Récupère un anime depuis le cache"""
        cursor = self.db.cursor()
        cursor.execute(
            "SELECT data FROM anime_cache WHERE id = ? AND last_updated > ?",
            (anime_id, datetime.now() - timedelta(days=7))
        )
        result = cursor.fetchone()
        return json.loads(result[0]) if result else None

    async def favorite_handler(self, update: Update, context: ContextTypes.DEFAULT_TYPE):
        """Gère l'ajout/suppression des favoris"""
        query = update.callback_query
        anime_id = int(query.data.split('_')[1])
        user_id = update.effective_user.id
        user_data = self.get_user_data(user_id)
        
        if 'fav' in query.data:
            # Ajout aux favoris
            if anime_id not in user_data['favorites']:
                user_data['favorites'].append(anime_id)
                self.update_user_data(user_id, favorites=user_data['favorites'])
                await query.answer(LANGUAGES[user_data['lang']]['added_favorite'])
            else:
                await query.answer("Déjà dans les favoris")
        else:
            # Suppression des favoris
            if anime_id in user_data['favorites']:
                user_data['favorites'].remove(anime_id)
                self.update_user_data(user_id, favorites=user_data['favorites'])
                await query.answer(LANGUAGES[user_data['lang']]['removed_favorite'])
        
        # Rafraîchir l'affichage
        await self.anime_detail(update, context)

    async def check_achievements(self, update: Update, context: ContextTypes.DEFAULT_TYPE, user_id):
        """Vérifie et attribue les réalisations"""
        user_data = self.get_user_data(user_id)
        new_achievements = []
        
        # Vérification des réalisations
        if user_data['viewed_count'] >= self.achievements_config['anime_explorer']['threshold']:
            if 'anime_explorer' not in user_data['achievements']:
                user_data['achievements']['anime_explorer'] = True
                new_achievements.append('anime_explorer')
        
        if len(user_data['genres']) >= self.achievements_config['genre_master']['threshold']:
            if 'genre_master' not in user_data['achievements']:
                user_data['achievements']['genre_master'] = True
                new_achievements.append('genre_master')
        
        # Sauvegarde des mises à jour
        if new_achievements:
            self.update_user_data(user_id, achievements=user_data['achievements'])
            
            # Notification des nouvelles réalisations
            for achievement in new_achievements:
                badge = self.achievements_config[achievement]['badge']
                desc = self.achievements_config[achievement]['desc']
                await update.effective_message.reply_text(
                    f"{badge} *Nouvelle réalisation débloquée !*\n"
                    f"{desc}",
                    parse_mode='Markdown'
                )

    async def ai_chat_start(self, update: Update, context: ContextTypes.DEFAULT_TYPE):
        """Démarre une conversation avec l'IA"""
        user_id = update.effective_user.id
        user_data = self.get_user_data(user_id)
        lang = user_data['lang']
        
        await update.message.reply_text(
            LANGUAGES[lang]['ai_waiting'],
            reply_markup=ReplyKeyboardMarkup(
                [[KeyboardButton("🔙 Retour au menu")]],
                resize_keyboard=True
            )
        )
        return AI_CHAT

    async def ai_chat_message(self, update: Update, context: ContextTypes.DEFAULT_TYPE):
        """Traite les messages pour l'assistant IA"""
        user_id = update.effective_user.id
        user_data = self.get_user_data(user_id)
        lang = user_data['lang']
        
        # Initialiser le contexte si nécessaire
        if user_id not in self.user_context:
            self.user_context[user_id] = []
        
        # Ajouter le message utilisateur
        self.user_context[user_id].append({
            "role": "user",
            "content": update.message.text
        })
        
        # Limiter l'historique
        if len(self.user_context[user_id]) > 10:
            self.user_context[user_id] = self.user_context[user_id][-10:]
        
        try:
            # Appel à l'API OpenAI
            response = await self.openai_client.chat.completions.create(
                model="gpt-3.5-turbo",
                messages=[
                    {
                        "role": "system",
                        "content": "Tu es un expert en anime japonais. Réponds de manière concise et informative en français."
                    }
                ] + self.user_context[user_id],
                max_tokens=300
            )
            
            # Récupérer la réponse
            ai_response = response.choices[0].message.content.strip()
            self.user_context[user_id].append({
                "role": "assistant",
                "content": ai_response
            })
            
            await update.message.reply_text(ai_response)
            
        except Exception as e:
            logger.error(f"OpenAI error: {e}")
            await update.message.reply_text(LANGUAGES[lang]['error'])
        
        return AI_CHAT

    async def ai_chat_end(self, update: Update, context: ContextTypes.DEFAULT_TYPE):
        """Termine la conversation avec l'IA"""
        user_id = update.effective_user.id
        if user_id in self.user_context:
            del self.user_context[user_id]
        
        user_data = self.get_user_data(user_id)
        lang = user_data['lang']
        
        await update.message.reply_text(
            "Fin de la conversation avec l'assistant IA.",
            reply_markup=self.get_main_menu(lang)
        )
        return ConversationHandler.END

    async def show_stats(self, update: Update, context: ContextTypes.DEFAULT_TYPE):
        """Affiche les statistiques utilisateur"""
        user_id = update.effective_user.id
        user_data = self.get_user_data(user_id)
        lang = user_data['lang']
        
        # Calcul des statistiques
        stats = (
            f"{LANGUAGES[lang]['stats_title']}\n\n"
            f"👁️ Animes consultés: {user_data['viewed_count']}\n"
            f"❤️ Favoris: {len(user_data['favorites'])}\n"
            f"📚 Genres explorés: {len(user_data['genres'])}\n\n"
            f"{LANGUAGES[lang]['achievements_title']}:\n"
        )
        
        # Affichage des réalisations
        for key, config in self.achievements_config.items():
            status = "✅" if user_data['achievements'].get(key, False) else "◻️"
            stats += f"{status} {config['badge']} {config['desc']}\n"
        
        await update.message.reply_text(stats)

    async def error_handler(self, update: object, context: ContextTypes.DEFAULT_TYPE):
        """Gestion globale des erreurs"""
        logger.error("Exception while handling an update:", exc_info=context.error)
        if update and hasattr(update, 'effective_message'):
            await update.effective_message.reply_text(
                "❌ Une erreur critique est survenue. Le développeur a été notifié."
            )

    def run(self):
        """Démarre le bot"""
        application = Application.builder().token(TELEGRAM_TOKEN).build()
        
        # Gestion des commandes
        application.add_handler(CommandHandler("start", self.start))
        application.add_handler(CommandHandler("help", self.help_command))
        application.add_handler(CommandHandler("search", self.search))
        application.add_handler(CommandHandler("stats", self.show_stats))
        
        # Gestion des callbacks
        application.add_handler(CallbackQueryHandler(
            self.anime_detail, pattern=r'^anime_detail_\d+$'
        ))
        application.add_handler(CallbackQueryHandler(
            self.favorite_handler, pattern=r'^(fav|unfav)_\d+$'
        ))
        
        # Conversation IA
        conv_handler = ConversationHandler(
            entry_points=[CommandHandler('ai', self.ai_chat_start)],
            states={
                AI_CHAT: [MessageHandler(filters.TEXT & ~filters.COMMAND, self.ai_chat_message)]
            },
            fallbacks=[CommandHandler('cancel', self.ai_chat_end)],
            allow_reentry=True
        )
        application.add_handler(conv_handler)
        
        # Gestion des erreurs
        application.add_error_handler(self.error_handler)
        
        # Démarrage du bot
        logger.info("Bot démarré. En attente de mises à jour...")
        application.run_polling()

if __name__ == '__main__':
    bot = AnimeBot()
    bot.run()
