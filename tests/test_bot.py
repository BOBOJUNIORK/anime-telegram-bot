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
from datetime import datetime, timedelta, timezone
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE / "stubs"), str(HERE), str(HERE.parent)]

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
from animebot.services import schedule  # noqa: E402
from animebot.services.schedule import Release  # noqa: E402
from animebot.ui import formatting, keyboards, schedule_view, views  # noqa: E402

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

from fakes import CHARACTER, MEDIA, fake_anilist, fake_animeschedule_get  # noqa: E402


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
            schedule_view.create_schedule_keyboard(
                [Release(title="T", air_at=datetime.now(timezone.utc), mal_id=5, episode=1, callback="anime_5"),
                 Release(title="U", air_at=datetime.now(timezone.utc), route="r", callback="sch_9")],
                "thursday", 2, 3, "animeschedule"),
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
                     "streaming_1", "top_all_1", "schedule_week", "schedule_thursday_2", "schedule_today", "sch_1", "anime_chars_1", "character_-5", "bio_-5",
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
                + schedule_view.format_schedule_page(
                    [Release(title="T", air_at=datetime.now(timezone.utc))], None, 1, 1, 1, "anilist",
                    schedule.week_bounds()[0], datetime.now(timezone.utc)))
        self.assertNotIn("None", text)

    def test_long_description_keeps_valid_html(self):
        text, was_cut = formatting.format_character_info({"name": "N", "about": "l'a " * 400})
        self.assertTrue(was_cut)
        self.assertIsNone(re.search(r"&(?!(amp|lt|gt|quot|#x27);)", text))
        self.assertLessEqual(len(html.unescape(re.sub("<[^>]+>", "", text))), 1024)

    def test_long_search_fits_in_button_data(self):
        self.assertLessEqual(len(f"page_character_{search_key('é' * 100)}_99".encode()), 64)


class ScheduleTests(BotTestCase):
    NOW = datetime(2026, 12, 17, 12, 0, tzinfo=timezone.utc)   # un jeudi

    def setUp(self):
        super().setUp()
        conn = sqlite3.connect(db.db_path)
        conn.execute("DELETE FROM schedule_routes")
        conn.commit()
        conn.close()
        schedule.reset_cache()
        self.addCleanup(schedule.reset_cache)
        self.token = None

    def use_animeschedule(self, getter=fake_animeschedule_get):
        for target, name, value in ((schedule, "ANIMESCHEDULE_TOKEN", "jeton"), (requests, "get", getter)):
            patcher = patch.object(target, name, value)
            patcher.start()
            self.addCleanup(patcher.stop)

    def render(self, day=None, page=1):
        text, markup = schedule_view.render_schedule(day, page, now=self.NOW)
        return text, [b for b in buttons(markup) if b.callback_data]

    def test_day_shows_episode_number_and_gmt_time(self):
        text, _ = self.render("thursday")
        self.assertIn("GMT", text)
        self.assertIn("<b>01:00</b> · Titre 0 &amp; &lt;Cie&gt; · Ép. 1", text)
        self.assertIn("Jeudi 17 décembre", text)

    def test_titles_are_buttons_to_the_card(self):
        _, found = self.render("thursday")
        self.assertEqual([b.callback_data for b in found[:2]], ["anime_100", "anime_101"])
        self.assertIn("Ép. 1", found[0].text)

    def test_entries_without_mal_id_or_adult_are_skipped(self):
        text, _ = self.render("thursday", 3)
        self.assertNotIn("Sans fiche", text)
        self.assertNotIn("Adulte", text)

    def test_whole_week_is_reachable_page_by_page(self):
        seen, page, pages = [], 1, 1
        while page <= pages:
            text, found = self.render(None, page)
            seen += [b.callback_data for b in found if b.callback_data.startswith("anime_")]
            pages = int(re.search(r"page \d+/(\d+)", text).group(1))
            page += 1
        self.assertEqual(len(seen), 27)          # 21 le jeudi + 6 les autres jours
        self.assertGreater(pages, 1)

    def test_page_number_is_clamped(self):
        text, _ = self.render("thursday", 99)
        self.assertIn("page 3/3", text)

    def test_buttons_fit_telegram_limit(self):
        for day in (None, "thursday", "monday"):
            for page in (1, 2, 3):
                for button in self.render(day, page)[1]:
                    self.assertLessEqual(len(button.callback_data.encode()), 64)
                    self.assertLessEqual(len(button.text), 64)

    def test_text_fits_telegram_limit(self):
        for day in (None, "thursday"):
            for page in (1, 2, 3):
                self.assertLessEqual(visible_length(html.unescape(re.sub("<[^>]+>", "", self.render(day, page)[0]))), 4096)

    def test_empty_day(self):
        text, _ = self.render("saturday", 1)
        self.assertIn("Jour 5", text)           # le samedi a bien une sortie
        with patch.object(anilist, "_anilist_request", lambda q, v=None: {"Page": {"airingSchedules": [], "pageInfo": {}}}):
            schedule.reset_cache()
            text, _ = self.render("saturday", 1)
        self.assertIn("Aucune sortie", text)

    def test_parse_day(self):
        for word, expected in (("monday", "monday"), ("Lundi", "monday"), ("today", "thursday"),
                               ("aujourd'hui", "thursday"), ("week", None), ("blabla", None), (None, None)):
            self.assertEqual(schedule.parse_day(word, self.NOW), expected, word)

    # ---- AnimeSchedule

    def test_parse_item_accepts_any_key_case_and_long_fractions(self):
        camel = schedule.parse_animeschedule_item(
            {"title": "A", "route": "a", "episodeDate": "2026-12-17T15:30:00Z", "episodeNumber": 11})
        pascal = schedule.parse_animeschedule_item(
            {"Title": "A", "Route": "a", "EpisodeDate": "2026-12-17T15:30:00.1234567Z", "EpisodeNumber": 11})
        for release in (camel, pascal):
            self.assertEqual((release.episode, release.air_at.hour, release.air_at.minute), (11, 15, 30))

    def test_parse_item_rejects_unusable_data(self):
        for item in ({"title": "A", "route": "a", "episodeDate": "0001-01-01T00:00:00Z"},
                     {"title": "A", "episodeDate": "2026-12-17T15:30:00Z"}, "texte", None, {}):
            self.assertIsNone(schedule.parse_animeschedule_item(item))

    def test_parse_item_multiple_episodes_and_delay(self):
        double = schedule.parse_animeschedule_item({"title": "A", "route": "a", "episodeDate": "2026-12-17T15:30:00Z",
                                                    "episodeNumber": 12, "subtractedEpisodeNumber": 11})
        self.assertEqual((double.episode_start, double.episode), (11, 12))
        same = schedule.parse_animeschedule_item({"title": "A", "route": "a", "episodeDate": "2026-12-17T15:30:00Z",
                                                  "episodeNumber": 5, "subtractedEpisodeNumber": 5})
        self.assertIsNone(same.episode_start)        # valeur incohérente : on affiche « Ép. 5 » seul
        late = schedule.parse_animeschedule_item({"title": "A", "route": "a", "episodeDate": "2026-12-17T15:30:00Z",
                                                  "episodeNumber": 3, "airingStatus": "delayed-air"})
        self.assertTrue(late.delayed)

    def test_uses_animeschedule_when_token_is_set(self):
        self.use_animeschedule()
        text, found = self.render("thursday", 2)
        self.assertIn("Source : AnimeSchedule.net", text)
        self.assertIn("Ép. 11-12", text)
        self.assertIn("reporté", text)
        self.assertTrue(all(b.callback_data.startswith(("sch_", "schedule_", "noop")) for b in found))
        links = [b.url for b in buttons(schedule_view.render_schedule("thursday", 1, self.NOW)[1]) if b.url]
        self.assertEqual(links, ["https://animeschedule.net"])      # crédit exigé par les conditions de l'API

    def test_falls_back_to_anilist_when_animeschedule_fails(self):
        import itertools
        failures = (lambda *a, **k: fake_animeschedule_get(*a, **dict(k, headers={})),         # jeton refusé (401)
                    lambda *a, **k: (_ for _ in ()).throw(requests.exceptions.ConnectionError()),
                    lambda *a, **k: type(fake_animeschedule_get(*a, **k))(200, {"erreur": "format inattendu"}))
        for failure in failures:
            with self.subTest():
                schedule.reset_cache()
                with patch.object(schedule, "ANIMESCHEDULE_TOKEN", "jeton"), patch.object(requests, "get", failure):
                    text, _ = self.render("thursday")
                self.assertIn("Source : AniList", text)

    def test_card_found_through_animeschedule_page(self):
        self.use_animeschedule()
        text, found = self.render("thursday", 2)
        key = next(b.callback_data for b in found if "Sword" in b.text)
        log = press(key)
        self.assertEqual(len(log.named("answer")), 1)
        photo = log.named("reply_photo")[0]
        self.assertIn("Naruto", photo[2]["caption"])     # fiche renvoyée par la fausse AniList

    def test_mal_id_comes_from_animeschedule_page_then_is_remembered(self):
        calls = []

        def counting(url, **kwargs):
            calls.append(url)
            return fake_animeschedule_get(url, **kwargs)
        self.use_animeschedule(counting)
        key = db.schedule_route_key("sword-sorcery-2", "Sword")
        self.assertEqual(schedule.resolve_mal_id(key), 777)
        self.assertEqual(schedule.resolve_mal_id(key), 777)
        self.assertEqual(len([c for c in calls if "/anime/" in c]), 1)

    def test_mal_id_falls_back_to_title_search(self):
        self.use_animeschedule()
        key = db.schedule_route_key("route-inconnue", "Naruto")
        self.assertEqual(schedule.resolve_mal_id(key), 1)       # la fausse recherche AniList renvoie Naruto (id 1)

    def test_unknown_button_key_does_not_crash(self):
        log = press("sch_424242")
        self.assertEqual(len(log.named("reply_text")), 1)

    # ---- cache

    def test_week_is_cached_then_refreshed(self):
        calls = []

        def counting(query, variables=None):
            calls.append(1)
            return fake_anilist(query, variables)
        with patch.object(anilist, "_anilist_request", counting):
            schedule.get_week_releases(self.NOW)
            schedule.get_week_releases(self.NOW)
            self.assertEqual(len(calls), 1)
            schedule._cache["at"] -= schedule.CACHE_SECONDS + 1
            schedule.get_week_releases(self.NOW)
            self.assertEqual(len(calls), 2)
            schedule.get_week_releases(self.NOW + timedelta(days=7))   # semaine suivante
            self.assertEqual(len(calls), 3)

    def test_stale_data_is_kept_when_sources_fail(self):
        schedule.get_week_releases(self.NOW)
        schedule._cache["at"] -= schedule.CACHE_SECONDS + 1
        with patch.object(anilist, "_anilist_request", lambda q, v=None: None):
            releases, source = schedule.get_week_releases(self.NOW)
        self.assertEqual(len(releases), 27)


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
