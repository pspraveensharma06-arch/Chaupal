# Chaupaal: Chai Pe Charcha

(The code and repo still use the working name `raay`.)

Ek public opinion platform: koi bhi poll ke saath sawaal pooch sakta hai, log vote aur charcha karte hain, aur sabko live public results dikhte hain. Hinglish mein, mobile ke liye pehle banaya gaya.

**Stack:** Django 5.2 (server-rendered templates) · HTMX + Alpine.js · Tailwind CSS v4 (django-tailwind) · PostgreSQL · Redis · Django Channels · Celery + Beat · django-allauth (Google) · phone OTP (MSG91 / 2Factor) · Pillow · pywebpush

## Quick start (Docker)

```bash
cp .env.example .env          # set SECRET_KEY
docker compose up --build     # web, postgres, redis, celery-worker, celery-beat
docker compose exec web python manage.py seed
docker compose exec web python manage.py createsuperuser
```

Open http://localhost:8000. The admin is at http://localhost:8000/admin/.

## Quick start without Docker (local dev)

If `DATABASE_URL` and `REDIS_URL` are left empty, the app falls back to SQLite, an in-memory cache and channel layer, and Celery tasks run inline. Vote counts are then written straight to the DB. You need Python 3.12+ and Node 18+ (Node is only used to build Tailwind).

```bash
python -m venv .venv
.venv\Scripts\activate            # Windows  (Linux/Mac: source .venv/bin/activate)
pip install -r requirements.txt
cp .env.example .env              # set SECRET_KEY, keep DEBUG=1
python manage.py tailwind install # npm install inside theme/static_src
python manage.py tailwind build   # creates theme/static/css/dist/styles.css
python manage.py migrate
python manage.py seed             # 9 topics, 12 users, 10 polls + 1 Aaj Ka Sawaal
python manage.py createsuperuser
python manage.py runserver        # Daphne: HTTP + WebSockets
```

While you edit templates, run `python manage.py tailwind start` in a second terminal so the CSS rebuilds itself.

**Demo login:** the login page has a "Demo login, bina OTP ke" button that logs into a shared demo account (`demo`). It is on only when `DEMO_LOGIN=1`, which defaults to the value of `DEBUG`. Always set `DEMO_LOGIN=0` in production.

**Phone OTP in dev:** with `SMS_PROVIDER=console` the OTP is printed in the server log as `OTP for +91...: 123456`.

**Tests:** `pytest`

## Folder structure

```
raay/            settings, urls, asgi (Channels), celery (Beat schedule)
accounts/        custom User, Follow, PushSubscription, phone OTP, SMS providers, onboarding, profile
polls/           Topic, Poll, Option, Vote, Translation
  services.py    voting rules, results, breakdown, Aaj Ka Sawaal, streaks
  counters.py    Redis INCR vote counters + flush
  consumers.py   WebSocket live results
  tasks.py       Celery: sync counters, publish daily poll, web push, translation
  og.py          Open Graph share image (Pillow)
  bhashini.py    Bhashini translation/transliteration client (phase 2)
  management/commands/seed.py, vapid_keys.py
comments/        threaded comments (2 levels), likes
moderation/      Report, SiteConfig (election switch), profanity filter, admin review
theme/           django-tailwind app (src/styles.css -> static/css/dist/styles.css)
templates/       all pages and HTMX partials
static/js/       app.js (live results, share, push), sw.js (service worker)
tests/           pytest
```

## How the core rules are enforced

| Rule | Where |
|---|---|
| One vote per user per poll | `UniqueConstraint(user, poll)` on `Vote` + `select_for_update` in `polls/services.cast_vote` |
| Change vote only within 5 minutes | `cast_vote` compares against `Vote.created_at` (`RAAY_VOTE_CHANGE_MINUTES`) |
| No write contention on viral polls | With Redis, each vote does `INCR vc:<option_id>`. `sync_vote_counts` folds the deltas into `Option.vote_count` every minute. Displayed count = DB + pending delta. `reconcile_vote_counts` recounts from the `Vote` table every night |
| Live results | After commit, `broadcast_results` sends to the Channels group `poll_<id>`. `app.js` keeps one socket per page and subscribes to the polls on screen |
| 10 questions per day | DB count over the last 24h in the `ask` view, plus django-ratelimit as an abuse guard |
| Logged-out users | Can see the question. Voting and full results require login, and the WebSocket refuses anonymous connections |
| Auto-hide after 5 reports | `moderation/services.report` |
| Profanity filter | `moderation/profanity.py` (English, Hinglish, Devanagari; leetspeak and stretched letters too) on questions, options, comments and names |
| Election switch | Admin → Site settings → "Election period". It blocks new polls in topics marked `is_election` (Rajneeti) |

## Aaj Ka Sawaal

1. Admin → Polls → create the poll with options (author = you).
2. Select it → action **"Aaj Ka Sawaal banao"**. It is scheduled for the next 8 PM IST slot (status `scheduled`).
3. Celery Beat runs `publish_daily_poll` at 20:00 Asia/Kolkata. The poll goes live and web push goes to every subscriber. The `/aaj/` page also publishes it as a safety net if Beat is down.
4. After voting you see "X% log aapke saath hain" and how many people you follow chose the same. The first vote on each daily poll updates the streak.

**Web push setup:** `python manage.py vapid_keys`, then paste the output into `.env`. Push needs HTTPS (localhost is fine).

## Chitthi (notifications) and replies

- `accounts.Chitthi` holds in-app notifications. They are created in `accounts/chitthi.py` for:
  - a vote on your question (grouped: "Kabir aur 3 log ne aapke sawaal pe raay di")
  - 10/50/100/500 vote milestones
  - a comment on your question
  - a reply to your comment, including a 🎙️ voice reply
  - an emoji reaction
  - ☕ chai in Charcha
  - a new follower
  - a Trending inaam
- 🔔 The bell refreshes every 30s through HTMX polling. `/chitthi/` groups chitthiyan into Aaj / Kal / Pehle and marks them read.
- Replies, inaam and milestones also go out as web push if the user subscribed and VAPID keys are set.
- **Replies:** `Comment.reply_to` stores the exact comment being answered and shows a quote of it. The thread itself stays 2 levels deep.
- **🎙️ Awaaz mein jawab:** a voice reply up to 60s / 2 MB, stored in `MEDIA_ROOT/comments/audio/`.
- **Poll extras:** a photo (resized to 1200px JPEG), a duration of 24h / 7d / 30d / open (`ends_at`), a comments on/off switch, and Save (🔖, listed on your own profile).

## Charcha / Chaupal (live rooms)

The `chaupal` app is the online chai-ki-dukaan / nukkad / chaupal: live rooms where people sit together and talk.

- **Rooms:** every city has one (`/chaupal/shehar/<city>/`), every topic has an adda, and every question has a baithak (`/chaupal/sawaal/<poll id>/`). Rooms are created on first visit.
- **Live:** messages, "Haath uthao" results and chai counts update over the WebSocket `ws/chaupal/<room id>/`. The "N log baithe hain" presence list lives in the cache (30s heartbeat, 90s timeout). With more than one server process this needs Redis.
- **Aaj ka mudda:** set it per room in Admin → Chaupal → Rooms. If it is empty, today's Aaj Ka Sawaal is shown instead.
- **Haath uthao:** a quick in-chat poll with 2-4 options, one hand per person.
- **Bolkar baat:** voice notes up to 1 minute / 2 MB, stored in `MEDIA_ROOT/chaupal/voice/`. In production, serve media through Nginx or object storage.
- **Chai pila do:** one chai per person per message, and you can't give yourself chai. Each chai received is worth +2 Raay Points. Whoever gets the most chai in a room this week is shown as 👑 Sarpanch.
- Messages go through the profanity filter and can be reported. Five reports hide a message.
- To add sample talk without touching other data: `python manage.py seed_chaupal`

## Trending inaam (rewards)

- Every day at 23:55 IST, Celery Beat runs `accounts.tasks.award_trending_rewards`. The 3 questions that received the most new votes that day earn their authors 🥇 +100, 🥈 +50 or 🥉 +25 Raay Points, plus the ⭐ Trending Star badge.
- A question needs at least 5 votes that day to win. Aaj Ka Sawaal is not part of the race.
- The live race ("Abhi aage") appears on the Trending page and in the sidebar. Winning questions get a "🥇 #1 Trending" tag, and the winner sees a "Badhai ho!" banner on home for 2 days.
- To award manually: `python manage.py award_trending --day yesterday` (or `today`, or `YYYY-MM-DD`). Running it twice for the same day does nothing extra.
- Prize amounts are in `accounts/gamification.py` (`PRIZES`, `PRIZE_MIN_VOTES`).

## Google login

Google Cloud Console → OAuth client (Web). Authorised redirect URI: `<SITE_URL>/accounts/google/login/callback/`. Put `GOOGLE_CLIENT_ID` and `GOOGLE_CLIENT_SECRET` in `.env`. The Google button appears only when the client ID is set.

## Sharing

- `/p/<id>/` is server-rendered, with `og:title`, `og:description` and `og:image` (for WhatsApp/Twitter previews).
- `/p/<id>/og.png` is a 1200×630 Pillow image showing the question and current result bars. It is cached for 10 minutes and redrawn after every 25 new votes.
- Fonts for the image: put `SpaceGrotesk-Bold.ttf`, `Inter-Regular.ttf` and `NotoSansDevanagari-Bold.ttf` in `static/fonts/`. Otherwise DejaVu/Noto (Docker) or Segoe/Nirmala (Windows) are used. Correct Devanagari shaping needs `libraqm`, which the Dockerfile installs.

## Multi-language (phase 2, ready)

- Every `Poll`, `Option` (via its poll) and `Comment` stores the original text and a `lang` code.
- The user picks a display language in Settings (Hinglish is the default).
- In templates, `{% tr obj "field" as t %}` returns the cached `Translation`. If none exists, it queues the Celery task `translate_object` (Bhashini) and shows the original meanwhile.
- Hinglish ↔ Hindi uses transliteration; other languages use translation. The "Original dekhein" toggle is in the poll card and comments.
- To turn it on, set `BHASHINI_API_KEY` (and the service IDs, if different) in `.env`.

## Azure par deploy (CI/CD)

`azure-pipelines.yml` runs the tests on every push to `main` and then deploys to Azure App Service (Linux). `startup.sh` runs migrations, adds demo data and starts the server. The SQLite DB and uploads live in `/home/data`, so they survive restarts.

**One-time setup:**

1. **Azure portal → Create a resource → Web App**
   - Publish: Code. Runtime: **Python 3.12**. OS: **Linux**. Name: `chaupaal-praveen` (or change `webAppName` in the yml).
   - Plan: **Free F1** for a demo, or Basic B1 for more traffic.
2. **Web App → Settings → Environment variables (App settings)**:

   | Name | Value |
   |---|---|
   | `SCM_DO_BUILD_DURING_DEPLOYMENT` | `true` |
   | `DEBUG` | `0` |
   | `SECRET_KEY` | a long random string |
   | `DATABASE_URL` | `sqlite:////home/data/chaupaal.sqlite3` |
   | `MEDIA_ROOT` | `/home/data/media` |
   | `SERVE_MEDIA` | `1` |
   | `DEMO_LOGIN` | `1` (set to `0` before real users) |

   `ALLOWED_HOSTS`, `CSRF_TRUSTED_ORIGINS` and `SITE_URL` are filled in automatically from `WEBSITE_HOSTNAME`.
3. **Web App → Configuration → General settings**: turn **Web sockets On** (needed for live results and Charcha).
4. **Azure DevOps → Project settings → Service connections → New → Azure Resource Manager** (automatic). Choose your subscription and resource group, and name it **`chaupaal-azure`**.
5. **Pipelines → New pipeline → Azure Repos Git →** this repo **→ Existing Azure Pipelines YAML →** `/azure-pipelines.yml` → Run. The first run may ask you to "Permit" the service connection or environment.

After that, every `git push` (use `push_to_azure.ps1`) deploys automatically. Free F1 has limits (60 CPU minutes a day and the app sleeps when idle), which is fine for showing it to people.

## Deploy (Render / Railway / VPS)

- Start command: `gunicorn raay.asgi:application -k uvicorn.workers.UvicornWorker -b 0.0.0.0:$PORT -w 3`
- Worker: `celery -A raay worker -l info`. Beat: `celery -A raay beat -l info` (run only one Beat).
- Env: `DEBUG=0`, `SECRET_KEY`, `DATABASE_URL`, `REDIS_URL`, `ALLOWED_HOSTS`, `CSRF_TRUSTED_ORIGINS`, `SITE_URL`, `SECURE_SSL_REDIRECT=1`.
- Build: `pip install -r requirements.txt && python manage.py tailwind install && python manage.py tailwind build && python manage.py collectstatic --noinput && python manage.py migrate`
- Nginx (VPS): proxy `/` and `/ws/` to gunicorn. For `/ws/`, set `proxy_http_version 1.1`, `Upgrade` and `Connection "upgrade"`, and send `X-Forwarded-Proto`.

## Before launch (India)

- Fill in the real Grievance Officer name, email and address in `.env` (IT Rules 2021, Rule 3(2)).
- Have a lawyer review the draft Terms and Privacy Policy (DPDP Act 2023).
- Register the OTP SMS template on DLT (MSG91 / 2Factor both require this).
