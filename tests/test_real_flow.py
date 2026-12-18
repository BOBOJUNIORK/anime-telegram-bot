"""Parcours complets avec la VRAIE bibliothèque python-telegram-bot, sans réseau.

Les requêtes vers Telegram sont interceptées (aucun jeton réel), AniList et la
traduction sont simulés. Chaque commande et chaque bouton est joué à travers
Application.process_update, puis on contrôle que :
  - aucun handler ne lève d'exception ;
  - chaque message est du HTML accepté par Telegram (balises fermées, entités valides) ;
  - les limites de longueur de Telegram sont respectées (4096 pour un message, 1024 pour une légende).

Lancement :  python tests/test_real_flow.py   (dans un processus à part de test_bot.py)
"""
import asyncio
import html
import json
import os
import re
import sys
import tempfile
from html.parser import HTMLParser
from pathlib import Path
from unittest.mock import patch

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE), str(HERE.parent)]
os.chdir(tempfile.mkdtemp())  # la base créée à l'import va dans un dossier temporaire
os.environ["TOKEN"] = "123456:TEST-TOKEN-not-real"

import requests  # noqa: E402
import telegram  # noqa: E402
from telegram import Update  # noqa: E402
from telegram.ext import Application  # noqa: E402
from telegram.request import BaseRequest  # noqa: E402

assert "stubs" not in telegram.__file__, "ce test doit utiliser la vraie bibliothèque"

from fakes import fake_anilist, fake_animeschedule_get  # noqa: E402
from animebot.database import db  # noqa: E402
from animebot.handlers import register_handlers  # noqa: E402
from animebot.handlers.callbacks import characters as characters_buttons  # noqa: E402
from animebot.services import anilist, schedule  # noqa: E402
from animebot.ui import formatting, views  # noqa: E402

PHOTO = {"large": "https://example.org/personnage.jpg"}


def fake_anilist_with_photos(query, variables=None):
    """Comme fake_anilist, mais les personnages ont une photo : leur fiche part alors en légende (limite 1024)."""
    data = dict(fake_anilist(query, variables))
    data["Character"] = dict(data["Character"], image=PHOTO)
    page = dict(data["Page"])
    page["characters"] = [dict(c, image=PHOTO) for c in page["characters"]]
    data["Page"] = page
    return data


ALLOWED_TAGS = {"b", "i", "u", "s", "a", "code", "pre", "tg-spoiler"}
BOT = {"id": 1, "is_bot": True, "first_name": "Bot", "username": "bot"}
USER = {"id": 42, "is_bot": False, "first_name": "f", "username": "u", "language_code": "fr"}
CHAT = {"id": 42, "type": "private"}


class FakeRequest(BaseRequest):
    """Remplace le réseau : note chaque appel et renvoie une réponse plausible."""

    def __init__(self):
        self.calls = []

    @property
    def read_timeout(self):
        return 5

    async def initialize(self):
        pass

    async def shutdown(self):
        pass

    async def do_request(self, url, method, request_data=None, **kwargs):
        name = url.rsplit("/", 1)[-1]
        params = dict(request_data.parameters) if request_data else {}
        self.calls.append((name, params))
        if name == "getMe":
            result = BOT
        elif name in ("sendMessage", "sendPhoto", "editMessageText", "editMessageCaption", "editMessageReplyMarkup"):
            result = {"message_id": 99, "date": 0, "chat": CHAT, "from": BOT, "text": params.get("text", "x")}
        else:
            result = True
        return 200, json.dumps({"ok": True, "result": result}).encode()


class HtmlChecker(HTMLParser):
    """Refuse ce que Telegram refuserait : balise inconnue ou non fermée, & ou < isolés."""

    def __init__(self):
        super().__init__(convert_charrefs=False)
        self.stack, self.problems, self.visible = [], [], []

    def handle_starttag(self, tag, attrs):
        if tag not in ALLOWED_TAGS:
            self.problems.append(f"balise non supportée <{tag}>")
        self.stack.append(tag)

    def handle_endtag(self, tag):
        if not self.stack or self.stack.pop() != tag:
            self.problems.append(f"balise </{tag}> mal fermée")

    def handle_data(self, data):
        self.visible.append(data)

    def handle_entityref(self, name):
        if name not in ("amp", "lt", "gt", "quot"):
            self.problems.append(f"entité inconnue &{name};")
        self.visible.append(html.unescape(f"&{name};"))

    def handle_charref(self, name):
        self.visible.append(html.unescape(f"&#{name};"))


def check_html(text):
    # Un '&' ou un '<' bruts (hors balise et entité valides) font échouer l'envoi
    problems = []
    if re.search(r"&(?!(?:amp|lt|gt|quot|#\d+|#x[0-9a-fA-F]+);)", text):
        problems.append("'&' non échappé")
    checker = HtmlChecker()
    checker.feed(text)
    checker.close()
    problems += checker.problems
    if checker.stack:
        problems.append(f"balise non fermée : {checker.stack}")
    visible = "".join(checker.visible)
    return problems, len(visible.encode("utf-16-le")) // 2


class Runner:
    def __init__(self):
        self.request = FakeRequest()
        self.errors = []
        self.update_id = 0
        self.app = (Application.builder().token(os.environ["TOKEN"]).request(self.request)
                    .get_updates_request(FakeRequest()).build())
        register_handlers(self.app)

        async def record(update, context):
            self.errors.append(repr(context.error))

        self.app.add_error_handler(record)

    async def start(self):
        await self.app.initialize()

    async def stop(self):
        await self.app.shutdown()

    async def play(self, kind, value):
        """Joue une commande/un message texte ou un clic de bouton. Retourne les appels Telegram faits."""
        self.update_id += 1
        before = len(self.request.calls)
        if kind == "text":
            entities = [{"type": "bot_command", "offset": 0, "length": len(value.split()[0])}] if value.startswith("/") else []
            data = {"update_id": self.update_id, "message": {
                "message_id": self.update_id, "date": 0, "chat": CHAT, "from": USER, "text": value, "entities": entities}}
        else:
            data = {"update_id": self.update_id, "callback_query": {
                "id": str(self.update_id), "from": USER, "chat_instance": "x", "data": value,
                "message": {"message_id": 5, "date": 0, "chat": CHAT, "from": BOT, "text": "x"}}}
        await self.app.process_update(Update.de_json(data, self.app.bot))
        return self.request.calls[before:]


def buttons_of(calls):
    """callback_data de tous les boutons des messages envoyés (hors boutons-liens)."""
    found = []
    for _, params in calls:
        markup = params.get("reply_markup")
        markup = json.loads(markup) if isinstance(markup, str) else markup
        for row in (markup or {}).get("inline_keyboard", []):
            found += [(b["callback_data"]) for b in row if b.get("callback_data") and b["callback_data"] != "noop"]
    return found


SCENARIOS = (
    [("text", t) for t in ("/start", "/help", "/aide", "/top", "/random", "/planning", "/planning monday", "/planning jeudi", "/planning today", "/planning n'importe quoi",
                           "/saison 2023 fall", "/personnage naruto", "/character naruto", "/recherche naruto",
                           "/anime naruto", "/profil", "naruto")]
    + [("click", d) for d in (
        "anime_1", "synopsis_1", "details_1", "studio_1", "trailer_1", "similar_1", "streaming_1",
        "top_all_1", "top_tv_2", "top_favorite_1", "schedule_week", "schedule_week_2", "schedule_today",
        "schedule_monday", "schedule_thursday", "schedule_thursday_2", "schedule_thursday_3", "schedule_thursday_99",
        "schedule_sunday",
        "anime_chars_1", "chars_page_1_1", "character_-5_1", "character_-5", "bio_-5",
        "fav_1", "fav_1", "lists_1", "watch_plan_1", "watch_drop_1", "progress_1", "progress_1_up",
        "progress_1_down", "progress_1_12", "profile_main", "profile_favorites", "profile_watchlist",
        "watchlist_plan", "profile_stats", "profile_achievements", "profile_recommendations",
        "page_anime_naruto_0", "noop", "inconnu")]
)


async def main(label):
    runner = Runner()
    await runner.start()
    problems = []
    sent = 0
    scenarios = list(SCENARIOS)
    # clique sur chaque bouton affiché par les messages du planning (titres, pagination, jours)
    for command in ("/planning thursday", "/planning"):
        for button in buttons_of(await runner.play("text", command)):
            scenarios.append(("click", button))
    scenarios = list(dict.fromkeys(scenarios))
    for kind, value in scenarios:
        calls = await runner.play(kind, value)
        if not calls:
            problems.append(f"{value} : aucune réponse envoyée")
        for name, params in calls:
            text = params.get("text") or params.get("caption")
            if text is None or params.get("parse_mode") != "HTML":
                continue
            sent += 1
            errors, visible = check_html(text)
            limit = 1024 if "caption" in params or name == "sendPhoto" else 4096
            if visible > limit:
                errors.append(f"{visible} caractères pour une limite de {limit}")
            for error in errors:
                problems.append(f"{value} → {name} : {error}")
    problems += [f"exception dans un handler : {e}" for e in runner.errors]
    await runner.stop()
    print(f"[{label}] python-telegram-bot {telegram.__version__} : {len(scenarios)} parcours joués, {sent} messages HTML contrôlés")
    if problems:
        sys.exit("\n".join(dict.fromkeys(problems)))


def run_pass(label, token=None):
    """Une passe complète ; avec token, le planning vient d'AnimeSchedule (simulé), sinon d'AniList."""
    schedule.reset_cache()
    db.db_path = os.path.join(tempfile.mkdtemp(), "test.db")
    db.init_db()
    with patch.object(anilist, "_anilist_request", fake_anilist_with_photos), \
            patch.object(schedule, "ANIMESCHEDULE_TOKEN", token), \
            patch.object(requests, "get", fake_animeschedule_get), \
            patch.object(views, "get_nautiljon_character_info", lambda name: None), \
            patch.object(characters_buttons, "get_nautiljon_character_info", lambda name: None), \
            patch.object(formatting, "translate_to_french", lambda text: text), \
            patch.object(requests, "head", side_effect=requests.exceptions.ConnectionError):
        asyncio.run(main(label))


if __name__ == "__main__":
    run_pass("planning AniList")
    run_pass("planning AnimeSchedule", token="jeton-de-test")
