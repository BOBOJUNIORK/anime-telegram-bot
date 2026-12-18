# Bot Telegram Anime

[![CI](https://github.com/BOBOJUNIORK/anime-telegram-bot/actions/workflows/ci.yml/badge.svg)](https://github.com/BOBOJUNIORK/anime-telegram-bot/actions/workflows/ci.yml)

Bot Telegram en Python pour rechercher des anime et des personnages (données [AniList](https://anilist.co)) :
fiches, synopsis traduits en français, trailers, plateformes de streaming officielles, animes similaires,
planning, classements, favoris, listes de visionnage, statistiques et succès.

## Démarrage rapide (local)

```bash
git clone https://github.com/BOBOJUNIORK/anime-telegram-bot.git
cd anime-telegram-bot
python -m venv venv
source venv/bin/activate          # Windows : venv\Scripts\activate
pip install -r requirements.txt
cp .env.example .env              # Windows : copy .env.example .env
```

Renseigner `TOKEN` dans `.env` (jeton obtenu auprès de [@BotFather](https://t.me/BotFather)), puis :

```bash
python bot.py
```

## Configuration

Variables d'environnement, lues depuis `.env` ou depuis l'hébergeur :

| Variable   | Obligatoire | Rôle                                                                 |
|------------|-------------|----------------------------------------------------------------------|
| `TOKEN`    | oui         | Jeton du bot (@BotFather). Ne jamais le mettre dans le code ni sur GitHub. |
| `DB_PATH`  | non         | Fichier SQLite (défaut : `anime_bot.db`). En hébergement : un volume persistant, ex. `/data/anime_bot.db`. |
| `ANIMESCHEDULE_TOKEN` | non | Jeton d'application [AnimeSchedule.net](https://animeschedule.net) pour le planning (voir ci-dessous). Sans lui, le planning vient d'AniList. |
| `ANIMESCHEDULE_AIR_TYPE` | non | `raw` (défaut : diffusion japonaise), `sub` (sortie sous-titrée anglaise), `dub` ou `all`. |

## Planning des sorties (`/planning`)

- `/planning`, `/planning jeudi`, `/planning monday`, `/planning aujourd'hui` ; mêmes choix avec les boutons.
- Chaque épisode affiche **son heure en GMT (UTC)** et **son numéro** ; chaque titre est un bouton qui ouvre sa fiche. La liste est paginée : toute la semaine est accessible.
- Les jours sont ceux du GMT : un épisode diffusé le soir au Japon peut tomber le matin du jour précédent.
- **Sources** : AnimeSchedule.net si `ANIMESCHEDULE_TOKEN` est renseigné, sinon (ou si le service ne répond pas, ou refuse le jeton) AniList, qui n'exige aucune clé. Le message indique la source utilisée.
- **Obtenir un jeton AnimeSchedule** : créer un compte, puis une application dans `https://animeschedule.net/users/<votre_nom>/settings/api`. Le jeton va dans `.env` ou dans les variables de l'hébergeur, jamais dans le code ni sur GitHub.
- **Conditions de l'API AnimeSchedule** : usage non commercial uniquement (autorisation écrite sinon), crédit visible « Powered by AnimeSchedule.net » avec lien (le bot l'affiche), 120 requêtes par minute (le planning est mis en cache 20 minutes), pas d'entraînement d'IA ni de copie systématique des données.

## Docker

```bash
cp .env.example .env              # renseigner TOKEN
docker compose up -d --build
docker compose logs -f
```

La base est conservée dans le volume `bot-data`. Sans volume persistant, favoris et listes disparaissent à chaque redéploiement.

## Hébergement

Le bot fonctionne en *polling* : il n'a besoin d'aucun port ni d'aucune adresse publique, seulement d'un processus qui reste actif.

- Un `Dockerfile` et un `Procfile` (`worker: python bot.py`) sont fournis ; la plupart des hébergeurs (VPS, Railway, Render, Koyeb, Fly.io…) en acceptent un des deux.
- Définir `TOKEN` dans les variables d'environnement de l'hébergeur, et `DB_PATH` vers un volume persistant.
- **Une seule instance à la fois** par jeton. Si le bot tourne aussi sur votre PC, arrêtez-le avant, sinon Telegram renvoie l'erreur `Conflict: terminated by other getUpdates request`.

## Versions

- Testé en intégration continue avec Python 3.12, 3.13 et 3.14, et `python-telegram-bot==22.8`.
- Ne pas revenir à `python-telegram-bot` 20.x : la 20.3 ne s'importe pas sur Python 3.14.6 (`httpcore 0.17.3`) et la 20.8 plante au démarrage dès Python 3.13 (`Updater`).

## Tests

```bash
python tests/test_bot.py     # Telegram, AniList et traduction simulés : aucun réseau
python tests/smoke_real.py   # contrôle avec la vraie bibliothèque python-telegram-bot
python tests/test_real_flow.py   # chaque commande et bouton joués avec la vraie bibliothèque, Telegram intercepté
```

Ils tournent automatiquement sur chaque *push* et *pull request* (`.github/workflows/ci.yml`),
qui vérifie aussi qu'aucun jeton Telegram n'est présent dans les fichiers. Ils ne remplacent pas un essai réel sur Telegram.

## Organisation

```
bot.py                   point d'entrée
animebot/
  app.py                 assemblage et lancement
  config.py              variables d'environnement, URL
  database.py            SQLite
  text_utils.py          nettoyage de texte, coupe aux fins de phrase
  services/              AniList, planning (AnimeSchedule + AniList), similarité, traduction, Nautiljon, streaming, succès, recommandations
  ui/                    textes, claviers, fiches
  handlers/              commandes, messages, erreurs
    callbacks/           boutons : un module par thème et une table de routage
tests/
```

Les couches se suivent : `handlers` appelle `services` et `ui` ; les services ne connaissent pas Telegram.

## Ajouter un bouton

1. Le créer dans `animebot/ui/keyboards.py` avec son `callback_data` (64 octets maximum).
2. Écrire sa fonction dans `animebot/handlers/callbacks/`, avec `@callback()`.
3. Déclarer son motif dans `animebot/handlers/callbacks/__init__.py`.

Telegram n'accepte qu'une réponse par clic : pour afficher une notification, utiliser `@callback(auto_answer=False)`
et appeler `query.answer("...")` une seule fois.

## Sécurité

- `.env` et `*.db` sont dans `.gitignore`.
- Si un jeton a été publié (même dans un ancien commit), le révoquer avec @BotFather (`/revoke`) : l'effacer du code ne suffit pas.
- Activer *Secret scanning* et *Push protection* dans *Settings → Code security* du dépôt.
