"""Enregistrement de tous les handlers."""
from telegram.ext import CallbackQueryHandler, CommandHandler, MessageHandler, filters

from .callbacks import ROUTES
from .callbacks.navigation import on_noop
from .commands import anime_command, character_command, help_command, planning_command, profile_command, random_command, search_command, season_command, start, top_command
from .errors import error_handler
from .messages import handle_message


def register_handlers(app):
    # Commandes
    app.add_handler(CommandHandler("start", start))
    app.add_handler(CommandHandler("aide", help_command))
    app.add_handler(CommandHandler("help", help_command))
    app.add_handler(CommandHandler("recherche", search_command))
    app.add_handler(CommandHandler("anime", anime_command))
    app.add_handler(CommandHandler("saison", season_command))
    app.add_handler(CommandHandler("personnage", character_command))
    app.add_handler(CommandHandler("character", character_command))  # alias
    app.add_handler(CommandHandler("top", top_command))
    app.add_handler(CommandHandler("random", random_command))
    app.add_handler(CommandHandler("planning", planning_command))
    app.add_handler(CommandHandler("profil", profile_command))

    # Inline & messages
    for pattern, handler in ROUTES:
        app.add_handler(CallbackQueryHandler(handler, pattern=pattern))
    # Bouton inconnu : on répond quand même pour arrêter le chargement
    app.add_handler(CallbackQueryHandler(on_noop))
    app.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, handle_message))

    # Erreurs
    app.add_error_handler(error_handler)
