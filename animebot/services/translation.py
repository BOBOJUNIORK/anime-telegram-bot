"""Traduction en français (Google, puis MyMemory)."""
import html
import logging
from functools import lru_cache

import requests
from deep_translator import GoogleTranslator

from ..text_utils import clean_source_description

logger = logging.getLogger(__name__)


@lru_cache(maxsize=256)
def _translate_chunk_to_french(text):
    try:
        return GoogleTranslator(source="auto", target="fr").translate(text)
    except Exception as google_error:
        logger.warning("Google Translate indisponible, bascule vers MyMemory: %s", google_error)

    translated_chunks = []
    remaining = text
    while remaining:
        split_at = min(len(remaining), 450)
        if split_at < len(remaining):
            boundary = remaining.rfind(" ", 0, split_at)
            if boundary > 0:
                split_at = boundary
        chunk, remaining = remaining[:split_at], remaining[split_at:].lstrip()
        response = requests.get(
            "https://api.mymemory.translated.net/get",
            params={"q": chunk, "langpair": "en|fr"},
            timeout=15,
        )
        response.raise_for_status()
        payload = response.json()
        if payload.get("responseStatus") != 200:
            raise ValueError(f"MyMemory a renvoyé le statut {payload.get('responseStatus')}")
        translated_chunks.append(payload.get("responseData", {}).get("translatedText") or chunk)

    return html.unescape(" ".join(translated_chunks))


def translate_to_french(text):
    """Traduit un texte en français, en conservant les paragraphes et les échecs source."""
    text = clean_source_description(text)
    if not text:
        return ""

    translated_paragraphs = []
    for paragraph in text.splitlines():
        paragraph = paragraph.strip()
        if not paragraph:
            translated_paragraphs.append("")
            continue

        chunks = []
        while len(paragraph) > 4500:
            split_at = paragraph.rfind(" ", 0, 4500)
            split_at = split_at if split_at > 0 else 4500
            chunks.append(paragraph[:split_at])
            paragraph = paragraph[split_at:].lstrip()
        chunks.append(paragraph)

        for chunk in chunks:
            try:
                translated_paragraphs.append(_translate_chunk_to_french(chunk))
            except Exception as error:
                logger.warning("Traduction française indisponible: %s", error)
                translated_paragraphs.append(chunk)

    return "\n".join(translated_paragraphs).strip()
