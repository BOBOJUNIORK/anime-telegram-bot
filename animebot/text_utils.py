"""Nettoyage et mise en forme de texte, sans dépendance au bot."""
import html
import re


def decode_html_entities(text: str) -> str:
    """Décoder &amp;, &#x27;, etc."""
    if not text:
        return ""
    return html.unescape(text)


def escape_html(text: str) -> str:
    """Échapper pour parse_mode=HTML ( &, <, >, " )"""
    if text is None:
        return ""
    return html.escape(text, quote=True)


def clean_source_description(text):
    """Retire le Markdown/HTML des descriptions avant traduction et affichage Telegram."""
    text = html.unescape(text or "")
    text = re.sub(r"<br\s*/?>", "\n", text, flags=re.IGNORECASE)
    text = re.sub(r"</(?:p|div|li)>\s*", "\n", text, flags=re.IGNORECASE)
    text = re.sub(r"<[^>]+>", "", text)
    text = re.sub(r"\[([^\]]+)\]\((?:https?://)?[^)]+\)", r"\1", text)
    text = re.sub(r"~!|!~|\*\*|__|~~", "", text)
    text = re.sub(r"(?m)^\s{0,3}#{1,6}\s*", "", text)
    text = re.sub(r"(?m)^\s*[-*+]\s+", "• ", text)
    text = re.sub(r"(?<!\w)[*_](.+?)[*_](?!\w)", r"\1", text)
    text = re.sub(r"[ \t]+", " ", text)
    text = re.sub(r"\n\s*\n\s*\n+", "\n\n", text)
    return text.strip()


def truncate(s: str, limit: int) -> str:
    s = s or ""
    return (s[: limit - 3] + "...") if len(s) > limit else s


def visible_length(text):
    """Longueur comptée par Telegram (unités UTF-16 : un emoji en vaut souvent deux)."""
    return len(text.encode("utf-16-le")) // 2


# Fin de phrase (avec guillemet ou parenthèse fermante) ou fin de ligne
_SENTENCE_END = re.compile(r"""[.!?…]+(?: ?[»”"')\]])*(?=\s|$)|(?=\n)""")
# Points qui ne terminent pas une phrase : initiales (U.A.) et abréviations
_ABBREVIATION = re.compile(r"(?:^|[\s.(])(?:[A-ZÀ-Ý]|Mr|Mrs|Mme|Mlle|Dr|St|Jr)\.$")


def cut_at_sentence(text, limit, marker=" […]"):
    """Coupe après la dernière phrase complète qui tient. Retourne (texte, coupé ?)."""
    text = (text or "").strip()
    if visible_length(text) <= limit:
        return text, False
    room = limit - visible_length(marker)
    size = min(len(text), room)
    while visible_length(text[:size]) > room:
        size -= 1
    end = 0
    for match in _SENTENCE_END.finditer(text):
        if match.end() > size:
            break
        if not _ABBREVIATION.search(text[:match.end()]):
            end = match.end()
    if not end:  # une phrase plus longue que la limite : on coupe entre deux mots
        end = text.rfind(" ", 0, size)
        end = end if end > 0 else size
    return text[:end].rstrip() + marker, True


def split_message(text, limit=3800):
    """Découpe un long texte en messages, de préférence entre deux phrases."""
    parts, rest = [], (text or "").strip()
    while rest:
        part, was_cut = cut_at_sentence(rest, limit, marker="")
        parts.append(part)
        rest = rest[len(part):].strip() if was_cut else ""
    return parts


def create_slug(title: str) -> str:
    """Crée un slug à partir d'un titre d'anime"""
    # Convertir en minuscules
    slug = title.lower()
    # Remplacer les espaces par des tirets
    slug = re.sub(r'\s+', '-', slug)
    # Supprimer les caractères non alphanumériques (sauf les tirets)
    slug = re.sub(r'[^a-z0-9\-]', '', slug)
    # Supprimer les tirets multiples
    slug = re.sub(r'\-+', '-', slug)
    # Supprimer les tirets en début et fin
    slug = slug.strip('-')
    return slug


def search_key(query):
    """Raccourcit une recherche pour tenir dans les 64 octets d'un callback_data."""
    return query.encode("utf-8")[:40].decode("utf-8", errors="ignore")
