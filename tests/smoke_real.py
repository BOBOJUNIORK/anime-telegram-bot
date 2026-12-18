"""Contrôle avec la VRAIE bibliothèque python-telegram-bot, sans réseau ni vrai jeton.

À lancer dans un processus à part de test_bot.py (qui, lui, simule Telegram) :
    python tests/smoke_real.py
Vérifie que les handlers s'enregistrent, que chaque bouton est accepté par la
bibliothèque (64 octets maximum) et reconnu par un seul handler.
"""
import os
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
os.chdir(tempfile.mkdtemp())  # la base créée à l'import va dans un dossier temporaire
os.environ["TOKEN"] = "123456:TEST-TOKEN-not-real"

import telegram  # noqa: E402
from telegram.ext import Application, CallbackQueryHandler  # noqa: E402

assert "stubs" not in telegram.__file__, "ce test doit utiliser la vraie bibliothèque"

from animebot.handlers import register_handlers  # noqa: E402
from animebot.text_utils import search_key  # noqa: E402
from datetime import datetime, timezone  # noqa: E402

from animebot.services.schedule import Release  # noqa: E402
from animebot.ui import keyboards, schedule_view  # noqa: E402

app = Application.builder().token(os.environ["TOKEN"]).concurrent_updates(True).build()
register_handlers(app)
handlers = [h for group in app.handlers.values() for h in group]

characters = [{"character": {"mal_id": -n, "name": f"N{n}"}, "role": "Main"} for n in range(1, 14)]
results = [{"mal_id": n, "title": "T", "name": "N"} for n in range(1, 12)]
items = [Release(title="T" * 90, air_at=datetime.now(timezone.utc), episode=3, mal_id=5),
         Release(title="U", air_at=datetime.now(timezone.utc), route="r")]
items[0].callback, items[1].callback = "anime_5", "sch_123456"
markups = [
    keyboards.create_anime_navigation_keyboard(1, 42),
    keyboards.create_lists_keyboard(1, 42),
    keyboards.create_progress_keyboard(1, 2, 12),
    keyboards.create_characters_list_keyboard(characters, 1, 0),
    keyboards.create_search_pagination_keyboard(results, 11, search_key("é" * 100), "character"),
    keyboards.create_top_anime_keyboard("all", 2, 3),
    schedule_view.create_schedule_keyboard(items, "thursday", 2, 3, "animeschedule"),
    schedule_view.create_schedule_keyboard(items, None, 1, 3, "anilist"),
    keyboards.create_profile_keyboard(),
    keyboards.create_watchlist_keyboard(),
    keyboards.create_back_button_keyboard(1),
    keyboards.create_character_keyboard(-123456, 1, True),
]
patterns = [h.pattern for h in handlers if isinstance(h, CallbackQueryHandler) and h.pattern]
problems = []
checked = 0
for markup in markups:
    for row in markup.inline_keyboard:
        for button in row:
            data = button.callback_data
            if not data:
                continue
            checked += 1
            if len(data.encode()) > 64:
                problems.append(f"trop long : {data}")
            if sum(1 for p in patterns if p.match(data)) != 1:
                problems.append(f"pas exactement un handler : {data}")

print(f"python-telegram-bot {telegram.__version__} : {len(handlers)} handlers, {checked} boutons vérifiés")
if problems:
    sys.exit("\n".join(problems))
