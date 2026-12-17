"""Tests hors ligne : Telegram, AniList et la traduction sont simulés.

Lancement, depuis le dossier du projet :  python tests/test_bot.py
La vraie base de données n'est jamais touchée.
"""
import asyncio
import contextlib
import html
import os
import re
import sqlite3
import sys
import tempfile
import time
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE / "stubs"), str(HERE.parent)]

TMP = tempfile.mkdtemp()
_previous = os.getcwd()
os.chdir(TMP)  # la base créée à l'import va dans un dossier temporaire
from telegram import CallbackQuery, Update  # noqa: E402
from telegram.ext import CallbackQueryHandler, CommandHandler, MessageHandler  # noqa: E402

import requests  # noqa: E402

from animebot.database import db  # noqa: E402
from animebot.handlers import register_handlers  # noqa: E402
from animebot.handlers.callbacks import characters as characters_buttons  # noqa: E402
from animebot.handlers.errors import error_handler  # noqa: E402
from animebot.services import anilist  # noqa: E402
from animebot.services.recommendations import get_personal_recommendations  # noqa: E402
from animebot.services.similarity import franchise_key, get_similar_anime  # noqa: E402
from animebot.text_utils import cut_at_sentence, search_key, split_message, visible_length  # noqa: E402
from animebot.ui import formatting, keyboards, views  # noqa: E402

os.chdir(_previous)
db.db_path = os.path.join(TMP, "test.db")
db.init_db()


class FakeApp:
    def __init__(self):
        self.handlers = []

    def add_handler(self, handler):
        self.handlers.append(handler)

    def add_error_handler(self, handler):
        pass


APP = FakeApp()
register_handlers(APP)

MEDIA = {
    "idMal": 1, "id": 11, "title": {"romaji": "Naruto", "english": "Naruto", "native": "ナルト"},
    "genres": ["Action"], "status": "FINISHED", "averageScore": 80, "episodes": 12,
    "seasonYear": 2002, "season": "FALL", "source": "MANGA", "duration": 23,
    "description": "A ninja.", "coverImage": {"large": "https://example.org/cover.jpg"},
    "studios": {"nodes": [{"name": "Studio", "isAnimationStudio": True},
                          {"name": "Producteur", "isAnimationStudio": False}]},
    "trailer": {"site": "youtube", "id": "abc"},
    "characters": {"edges": [
        {"role": "MAIN", "voiceActors": [],
         "node": {"id": n, "name": {"full": f"Héros {n}"}, "image": {}, "description": "x"}}
        for n in range(1, 16)]},
    "externalLinks": [
        {"site": "Crunchyroll", "url": "https://example.org/en", "type": "STREAMING", "language": "English"},
        {"site": "ADN", "url": "https://example.org/fr", "type": "STREAMING", "language": "French"},
        {"site": "Twitter", "url": "https://example.org/social", "type": "SOCIAL", "language": None},
        {"site": "Fermé", "url": "https://example.org/old", "type": "STREAMING", "isDisabled": True},
    ],
}
CHARACTER = {"id": 5, "name": {"full": "Héros 5"}, "description": "x", "favourites": 1,
             "image": {}, "media": {"edges": []}}


def fake_anilist(query, variables=None):
    return {"Media": MEDIA, "Character": CHARACTER,
            "Page": {"media": [MEDIA], "characters": [CHARACTER, dict(CHARACTER, id=6)],
                     "pageInfo": {"lastPage": 3}}}


class Recorder:
    """Note chaque envoi fait par le bot."""

    def __init__(self):
        self.calls = []

    def method(self, name):
        async def call(*args, **kwargs):
            self.calls.append((name, args, kwargs))
        return call

    def named(self, name):
        return [c for c in self.calls if c[0] == name]

    def message(self, **extra):
        names = ("reply_text", "reply_photo", "reply_chat_action", "edit_text", "edit_reply_markup")
        return SimpleNamespace(**{n: self.method(n) for n in names}, **extra)


def user(user_id=42):
    return SimpleNamespace(id=user_id, username="u", first_name="f", last_name="l", language_code="fr")


def make_click(data, log):
    query = CallbackQuery(
        data=data, from_user=user(), message=log.message(from_user=user(999)),
        answer=log.method("answer"), edit_message_text=log.method("edit_message_text"),
        edit_message_caption=log.method("edit_message_caption"),
        edit_message_reply_markup=log.method("edit_message_reply_markup"))
    return Update(callback_query=query)


def route(data):
    return next(h for h in APP.handlers if isinstance(h, CallbackQueryHandler)
                and (h.pattern is None or re.match(h.pattern, data)))


def press(data, user_data=None):
    log = Recorder()
    context = SimpleNamespace(user_data=user_data if user_data is not None else {})
    asyncio.run(route(data).callback(make_click(data, log), context))
    return log


def buttons(markup):
    return [button for row in markup.inline_keyboard for button in row]


class BotTestCase(unittest.TestCase):
    def setUp(self):
        with sqlite3.connect(db.db_path) as conn:
            for table in ("users", "favorites", "watchlists", "achievements", "anime_cache", "character_cache"):
                conn.execute(f"DELETE FROM {table}")
        conn.close()
        for target, name, value in (
                (anilist, "_anilist_request", fake_anilist),
                (views, "get_nautiljon_character_info", lambda name: None),
                (characters_buttons, "get_nautiljon_character_info", lambda name: None)):
            patcher = patch.object(target, name, value)
            patcher.start()
            self.addCleanup(patcher.stop)
        head = patch.object(requests, "head", side_effect=requests.exceptions.ConnectionError)
        head.start()
        self.addCleanup(head.stop)


class ConfigTests(BotTestCase):
    def test_database_folder_is_created(self):
        from animebot.database import AnimeDatabase
        path = os.path.join(TMP, "nouveau", "dossier", "bot.db")
        AnimeDatabase(path).add_user(1, "u", "f", "l", "fr")
        self.assertTrue(os.path.exists(path))


class RoutingTests(BotTestCase):
    def test_every_button_has_exactly_one_route(self):
        chars = anilist.get_anime_characters(1)
        results = [{"mal_id": n, "title": "T", "name": "N"} for n in range(1, 12)]
        db.update_watchlist(42, 1, "watching")
        markups = [
            keyboards.create_anime_navigation_keyboard(1, 42),
            keyboards.create_lists_keyboard(1, 42),
            keyboards.create_progress_keyboard(1, 2, 12),
            keyboards.create_characters_list_keyboard(chars, 1, 0),
            keyboards.create_search_pagination_keyboard(results, 1, "naruto", "anime"),
            keyboards.create_search_pagination_keyboard(results, 1, "naruto", "character"),
            keyboards.create_top_anime_keyboard("all", 2, 3),
            keyboards.create_schedule_keyboard(),
            keyboards.create_profile_keyboard(),
            keyboards.create_watchlist_keyboard(),
            keyboards.create_back_button_keyboard(1),
            keyboards.create_character_keyboard(-5, 1, True),
        ]
        specific = [h for h in APP.handlers if isinstance(h, CallbackQueryHandler) and h.pattern]
        for button in (b for m in markups for b in buttons(m) if b.callback_data):
            matches = [h for h in specific if re.match(h.pattern, button.callback_data)]
            self.assertEqual(len(matches), 1, button.callback_data)

    def test_every_button_runs_and_is_answered_once(self):
        for data in ["anime_1", "synopsis_1", "details_1", "studio_1", "trailer_1", "similar_1",
                     "streaming_1", "top_all_1", "schedule_week", "anime_chars_1", "character_-5", "bio_-5",
                     "fav_1", "lists_1", "watch_plan_1", "progress_1", "progress_1_up",
                     "profile_main", "profile_favorites", "profile_watchlist", "watchlist_plan",
                     "profile_stats", "profile_achievements", "profile_recommendations",
                     "page_anime_naruto_0", "chars_page_1_1", "noop", "inconnu"]:
            with self.subTest(data):
                self.assertEqual(len(press(data).named("answer")), 1)

    def test_every_command_runs(self):
        arguments = {"saison": ["2023", "fall"], "personnage": ["naruto"], "character": ["naruto"],
                     "recherche": ["naruto"], "anime": ["naruto"]}
        for handler in APP.handlers:
            if isinstance(handler, CallbackQueryHandler):
                continue
            name = handler.command if isinstance(handler, CommandHandler) else "texte"
            with self.subTest(name):
                log = Recorder()
                message = log.message(from_user=user(), text="naruto", chat=SimpleNamespace(type="private"))
                context = SimpleNamespace(user_data={}, args=arguments.get(name, []),
                                          bot=SimpleNamespace(username="bot"))
                asyncio.run(handler.callback(Update(message=message), context))
                self.assertTrue(log.named("reply_text") or log.named("reply_photo"))
        self.assertTrue(any(isinstance(h, MessageHandler) for h in APP.handlers))


class FeatureTests(BotTestCase):
    def test_characters_from_anime_page(self):
        user_data = {}
        listing = press("anime_chars_1", user_data)
        keyboard = listing.named("reply_text")[0][2]["reply_markup"]
        self.assertEqual(press("chars_page_1_1", user_data).named("edit_message_text")[0][0], "edit_message_text")
        detail = press(buttons(keyboard)[0].callback_data, user_data)
        sent = detail.named("reply_text")[0]
        self.assertIn("Héros", sent[1][0])
        self.assertEqual(buttons(sent[2]["reply_markup"])[0].callback_data, "anime_chars_1")

    def test_favorite_updates_the_card(self):
        edit = press("fav_1").named("edit_message_caption")[0]
        self.assertTrue(any("Retirer" in b.text for b in buttons(edit[2]["reply_markup"])))

    def test_status_change_keeps_progress(self):
        db.update_watchlist(7, 1, "watching", score=8, progress=5)
        db.update_watchlist(7, 1, "dropped")
        self.assertEqual(db.get_watch_status(7, 1), {"status": "dropped", "score": 8, "progress": 5})

    def test_progress_buttons_when_episode_count_unknown(self):
        keyboard = keyboards.create_progress_keyboard(1, 3, None)
        self.assertIn("progress_1_up", [b.callback_data for b in buttons(keyboard)])

    def test_cache_expires_and_survives_outage(self):
        calls = []

        def counting(query, variables=None):
            calls.append(1)
            return fake_anilist(query, variables)

        with patch.object(anilist, "_anilist_request", counting):
            anilist.get_anime_by_id(1)
            anilist.get_anime_by_id(1)
            self.assertEqual(len(calls), 1)
            with sqlite3.connect(db.db_path) as conn:
                conn.execute("UPDATE anime_cache SET cached_at = datetime('now', '-8 days')")
            conn.close()
            anilist.get_anime_by_id(1)
            self.assertEqual(len(calls), 2)
        with sqlite3.connect(db.db_path) as conn:
            conn.execute("UPDATE anime_cache SET cached_at = datetime('now', '-8 days')")
        conn.close()
        with patch.object(anilist, "_anilist_request", lambda *a, **k: None):
            self.assertEqual(anilist.get_anime_by_id(1)["title"], "Naruto")

    def test_official_streaming_platforms(self):
        names = [p["name"] for p in anilist.get_official_streaming(1)]
        self.assertEqual(names, ["ADN (French)", "Crunchyroll (English)"])
        with patch.object(anilist, "_anilist_request", lambda *a, **k: None):
            self.assertIsNone(anilist.get_official_streaming(1))

    def test_recommendations(self):
        self.assertEqual(get_personal_recommendations(7)[0]["mal_id"], 1)
        db.add_to_favorites(7, 2)
        self.assertTrue(all("mal_id" in a for a in get_personal_recommendations(7)))

    def test_top_filters(self):
        for name, expected in [("tv", "format: TV"), ("movie", "format: MOVIE"),
                               ("ova", "format: OVA"), ("favorite", "FAVOURITES_DESC")]:
            queries = []
            with patch.object(anilist, "_anilist_request", lambda q, v=None: queries.append(q)):
                anilist.get_top_anime(name)
            self.assertIn(expected, queries[0])

    def test_missing_values_are_not_printed_as_none(self):
        anime = {"mal_id": 1, "title": "T", "score": None, "episodes": None, "year": None}
        text = (formatting.format_anime_basic_info(anime)
                + formatting.format_top_anime_list([anime], "all", 1, 1)
                + formatting.format_schedule([anime]))
        self.assertNotIn("None", text)

    def test_long_description_keeps_valid_html(self):
        text, was_cut = formatting.format_character_info({"name": "N", "about": "l'a " * 400})
        self.assertTrue(was_cut)
        self.assertIsNone(re.search(r"&(?!(amp|lt|gt|quot|#x27);)", text))
        self.assertLessEqual(len(html.unescape(re.sub("<[^>]+>", "", text))), 1024)

    def test_long_search_fits_in_button_data(self):
        self.assertLessEqual(len(f"page_character_{search_key('é' * 100)}_99".encode()), 64)


class DescriptionTests(BotTestCase):
    LONG = "Saitama est un héros qui vit à Z-City et il s'ennuie beaucoup. " * 40

    def test_cut_ends_on_a_complete_sentence(self):
        text, was_cut = cut_at_sentence(self.LONG, 300)
        self.assertTrue(was_cut)
        self.assertTrue(text.endswith("beaucoup. […]"), text[-30:])
        self.assertLessEqual(visible_length(text), 300)

    def test_initials_are_not_sentence_ends(self):
        text, _ = cut_at_sentence("Il est fort. Il entre au lycée U.A. avec ses amis.", 40)
        self.assertEqual(text, "Il est fort. […]")

    def test_short_text_is_untouched_and_split_loses_nothing(self):
        self.assertEqual(cut_at_sentence("Court.", 300), ("Court.", False))
        parts = split_message(self.LONG, 500)
        self.assertEqual(" ".join(parts), self.LONG.strip())
        self.assertTrue(all(p.endswith(".") and len(p) <= 500 for p in parts))

    def test_read_more_button_sends_everything(self):
        long_character = dict(CHARACTER, description=self.LONG)
        with patch.object(anilist, "_anilist_request", lambda q, v=None: {"Character": long_character}):
            card = press("character_-5").named("reply_text")[0]
            self.assertLessEqual(visible_length(html.unescape(re.sub("<[^>]+>", "", card[1][0]))), 1024)
            self.assertEqual(buttons(card[2]["reply_markup"])[0].callback_data, "bio_-5")
            full = " ".join(c[1][0] for c in press("bio_-5").named("reply_text"))
        self.assertEqual(html.unescape(full).count("beaucoup."), 40)


def candidate(media_id, title, genres, tags):
    return {"id": media_id, "idMal": media_id, "title": {"romaji": title, "english": title},
            "genres": genres, "tags": [{"name": n, "rank": 80} for n in tags]}


class SimilarityTests(BotTestCase):
    SOURCE = candidate(1, "Konosuba", ["Adventure", "Comedy", "Fantasy"], ["Isekai", "Parody", "Magic"])

    def similar(self, recommended, pool):
        source = dict(self.SOURCE, relations={"edges": [{"node": {"id": 2}}]},
                      recommendations={"nodes": [{"rating": r, "mediaRecommendation": m} for r, m in recommended]})
        answer = lambda q, v=None: {"Media": source} if "relations" in q else {"Page": {"media": pool}}
        with patch.object(anilist, "_anilist_request", answer):
            return get_similar_anime(1)

    def test_strict_filtering_and_ordering(self):
        genres = ["Adventure", "Comedy", "Fantasy"]
        results = self.similar(
            recommended=[(90, candidate(10, "Proche", genres, ["Isekai", "Parody"])),
                         (80, candidate(11, "Hors sujet", ["Action"], ["Ninja"]))],
            pool=[candidate(20, "Populaire sans rapport", ["Action", "Comedy"], ["Shounen"]),
                  candidate(21, "Peu proche", genres, ["Isekai", "Magic"]),
                  candidate(22, "Très proche", genres, ["Isekai", "Parody", "Magic"]),
                  candidate(2, "Suite liée", genres, ["Isekai", "Parody", "Magic"]),
                  candidate(23, "Très proche Season 2", genres, ["Isekai", "Parody", "Magic"])])
        self.assertEqual([r["title"] for r in results], ["Proche", "Très proche", "Peu proche"])
        self.assertEqual([r["by_community"] for r in results], [True, False, False])

    def test_franchise_titles(self):
        self.assertEqual(franchise_key("My Hero Academia Season 2"), franchise_key("My Hero Academia"))
        self.assertEqual(franchise_key("Naruto: Shippuden"), franchise_key("Naruto"))
        self.assertEqual(franchise_key("Mob Psycho 100 II"), franchise_key("Mob Psycho 100"))
        self.assertEqual(franchise_key("Re:ZERO -Starting Life in Another World-"), "re:zero")

    def test_outage_is_not_reported_as_no_result(self):
        with patch.object(anilist, "_anilist_request", lambda *a, **k: None):
            self.assertIsNone(get_similar_anime(1))


class RobustnessTests(BotTestCase):
    def test_slow_network_does_not_block_the_bot(self):
        def slow(query, variables=None):
            time.sleep(0.5)
            return fake_anilist(query, variables)

        async def scenario():
            context = SimpleNamespace(user_data={})
            task = asyncio.create_task(route("details_1").callback(make_click("details_1", Recorder()), context))
            ticks = 0
            while not task.done():
                await asyncio.sleep(0.05)
                ticks += 1
            await task
            return ticks

        with patch.object(anilist, "_anilist_request", slow):
            self.assertGreaterEqual(asyncio.run(scenario()), 5)

    def test_identical_edit_is_not_reported_as_an_error(self):
        for error, replies in [("Message is not modified: same content", 0), ("panne", 1)]:
            log = Recorder()
            with self.assertLogs("animebot", "ERROR") if replies else contextlib.nullcontext():
                asyncio.run(error_handler(Update(message=log.message()), SimpleNamespace(error=Exception(error))))
            self.assertEqual(len(log.named("reply_text")), replies)


if __name__ == "__main__":
    unittest.main()
