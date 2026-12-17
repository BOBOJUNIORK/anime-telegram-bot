FROM python:3.13-slim

ENV PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1 \
    DB_PATH=/data/anime_bot.db

WORKDIR /app

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY bot.py .
COPY animebot ./animebot

# Utilisateur sans privilèges ; /data accueille la base SQLite (à monter en volume)
RUN useradd --create-home --uid 1000 bot \
    && mkdir /data && chown bot:bot /data
USER bot
VOLUME /data

CMD ["python", "bot.py"]
