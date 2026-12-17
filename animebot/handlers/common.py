"""Outils partagés par les handlers de boutons."""
from functools import wraps

from telegram import Update
from telegram.ext import ContextTypes

from ..database import db


def callback(auto_answer=True):
    """Prépare un handler de bouton.

    Telegram n'accepte qu'une réponse par clic : avec auto_answer=False,
    le handler appelle lui-même query.answer(), avec son message.
    """
    def decorator(func):
        @wraps(func)
        async def wrapper(update: Update, context: ContextTypes.DEFAULT_TYPE):
            query = update.callback_query
            if auto_answer:
                await query.answer()
            user = query.from_user
            db.add_user(user.id, user.username, user.first_name, user.last_name, user.language_code)
            await func(query, context)
        return wrapper
    return decorator
