"""Affichage du planning : texte, boutons cliquables vers les fiches, pagination."""
from datetime import datetime, timedelta, timezone

from telegram import InlineKeyboardButton, InlineKeyboardMarkup

from ..services import schedule
from ..services.schedule import DAYS, SOURCE_ANIMESCHEDULE
from ..text_utils import escape_html, truncate

DAY_NAMES = {
    "monday": "Lundi", "tuesday": "Mardi", "wednesday": "Mercredi", "thursday": "Jeudi",
    "friday": "Vendredi", "saturday": "Samedi", "sunday": "Dimanche",
}
DAY_SHORT = {
    "monday": "Lun", "tuesday": "Mar", "wednesday": "Mer", "thursday": "Jeu",
    "friday": "Ven", "saturday": "Sam", "sunday": "Dim",
}
MONTHS = ["janvier", "février", "mars", "avril", "mai", "juin", "juillet",
          "août", "septembre", "octobre", "novembre", "décembre"]

ANIMESCHEDULE_URL = "https://animeschedule.net"


def _day_label(week_start, day):
    date = week_start + timedelta(days=DAYS.index(day))
    return f"{DAY_NAMES[day]} {date.day} {MONTHS[date.month - 1]}"


def _episode_text(release):
    if not release.episode:
        return ""
    if release.episode_start:
        return f"Ép. {release.episode_start}-{release.episode}"
    return f"Ép. {release.episode}"


def _line(release, now):
    mark = "⏸" if release.delayed else ("✅" if release.air_at <= now else "🕒")
    parts = [f"{mark} <b>{release.air_at:%H:%M}</b>", escape_html(truncate(release.title, 70))]
    episode = _episode_text(release)
    if episode:
        parts.append(episode)
    if release.delayed:
        parts.append("reporté")
    return " · ".join(parts)


def format_schedule_page(items, day, page, pages, total, source, week_start, now):
    if day:
        title = f"📅 <b>Sorties du {_day_label(week_start, day)}</b>"
    else:
        title = "📅 <b>Sorties de la semaine</b>"
    lines = [title, "🌍 Heures en GMT (UTC)", ""]
    if not total:
        lines.append("Aucune sortie annoncée pour cette période.")
    else:
        count = f"{total} épisode{'s' if total > 1 else ''}"
        lines.append(f"{count} · page {page}/{pages}" if pages > 1 else count)
        lines.append("")
        last_day = None
        for release in items:
            if day is None and release.weekday != last_day:
                last_day = release.weekday
                header = f"<b>— {_day_label(week_start, last_day)} —</b>"
                lines.append(header if not lines[-1] else "\n" + header)
            lines.append(_line(release, now))
        lines.append("\n👇 Touchez un titre pour ouvrir sa fiche.")
    lines.append("")
    lines.append("Source : AnimeSchedule.net" if source == SOURCE_ANIMESCHEDULE else "Source : AniList")
    return "\n".join(lines)


def _button_label(release):
    episode = _episode_text(release)
    label = truncate(release.title, 34)
    return f"▶ {label} · {episode}" if episode else f"▶ {label}"


def create_schedule_keyboard(items=(), day=None, page=1, pages=1, source=None, today=None):
    """Boutons : un par épisode de la page, pagination, choix du jour, crédit de la source."""
    rows = [[InlineKeyboardButton(_button_label(r), callback_data=r.callback)] for r in items if r.callback]

    key = day or "week"
    if pages > 1:
        nav = []
        if page > 1:
            nav.append(InlineKeyboardButton("⬅️", callback_data=f"schedule_{key}_{page - 1}"))
        nav.append(InlineKeyboardButton(f"{page}/{pages}", callback_data="noop"))
        if page < pages:
            nav.append(InlineKeyboardButton("➡️", callback_data=f"schedule_{key}_{page + 1}"))
        rows.append(nav)

    rows.append([
        InlineKeyboardButton("📅 Aujourd'hui", callback_data="schedule_today"),
        InlineKeyboardButton("📅 Semaine", callback_data="schedule_week"),
    ])
    rows.append([
        InlineKeyboardButton(f"🔹{DAY_SHORT[d]}" if d == day else DAY_SHORT[d], callback_data=f"schedule_{d}")
        for d in DAYS
    ])
    if source == SOURCE_ANIMESCHEDULE:
        rows.append([InlineKeyboardButton("Powered by AnimeSchedule.net", url=ANIMESCHEDULE_URL)])
    return InlineKeyboardMarkup(rows)


def render_schedule(day=None, page=1, now=None):
    """(texte, clavier) du planning. Fonction bloquante (réseau, SQLite) : à lancer via asyncio.to_thread."""
    now = now or datetime.now(timezone.utc)
    releases, source = schedule.get_week_releases(now)
    week_start, _ = schedule.week_bounds(now)
    selected = schedule.releases_for_day(releases, day)
    items, page, pages = schedule.paginate(selected, page)
    schedule.attach_callbacks(items)
    text = format_schedule_page(items, day, page, pages, len(selected), source, week_start, now)
    return text, create_schedule_keyboard(items, day, page, pages, source)
