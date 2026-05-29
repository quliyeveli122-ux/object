# Bina.az Estate Scraper

A small Django project that, every 3 hours, scrapes one page of
[bina.az](https://bina.az), keeps only the listings posted in the **last 3 hours**
that we haven't reported before, writes them to an Excel file sorted by
**price ascending**, and emails the file to a list of recipients via
Gmail SMTP.

The page is rendered with JavaScript, so we use **Playwright (headless
Chromium)** which works on a headless Linux server without a monitor.

## Default scrape URL

```
https://bina.az/baki/kiraye/obyektler?area_to=25&paid_daily=false
```

Baku rentals, area ≤ 25 m², excluding daily rentals. Override via the
`BINA_URL` env var.

## Stack

- Django 5
- Celery + Celery Beat (3-hour periodic task)
- Redis (broker / result backend)
- Playwright (headless Chromium)
- openpyxl (Excel)
- Gmail SMTP (via `smtplib`, using an App Password)
- SQLite (for the `SeenListing` dedup table only)

## Project layout

```
estate-scraper/
├── manage.py
├── requirements.txt
├── .env.example
├── estate_scraper/        # Django project (settings, celery)
└── scraper/               # Django app
    ├── scraper.py         # Playwright scraping + datetime parsing
    ├── exporter.py        # Excel export (single sheet, price asc)
    ├── mailer.py          # Gmail SMTP send
    ├── models.py          # SeenListing dedup table
    ├── pipeline.py        # Orchestration: scrape → filter → excel → email
    ├── tasks.py           # Celery task wrapper
    └── management/commands/run_scrape.py  # Manual trigger
```

## How a single run works

1. **Scrape**: Playwright opens `BINA_URL`, scrolls, parses every card on page 1.
2. **Filter**: keep only listings whose `posted_at` is within the last `WINDOW_HOURS` (default 3).
3. **Dedup**: drop any URL already present in the `SeenListing` SQLite table.
4. **Sort**: ascending by price (rows missing price sink to the bottom).
5. **Excel**: write `output/bina_<timestamp>.xlsx` with one sheet `New (3h)`
   and a `Meta` sheet (source URL, scrape time, counts).
6. **Email**: send the .xlsx to every address in `EMAIL_RECIPIENTS` via Gmail SMTP.
7. **Mark seen**: insert each reported listing into `SeenListing` so the next run skips them.

If the window has **0 new listings**, the run does nothing — no Excel
file, no email — and waits for the next 3h tick. Set `SEND_ON_EMPTY=true`
in `.env` if you'd rather receive an "all quiet" heartbeat email instead.

## Quick start (Docker — recommended)

The whole stack (Redis + Celery worker + Celery beat) runs from one command:

```bash
cp .env.example .env          # then edit GMAIL_USER, GMAIL_APP_PASSWORD, EMAIL_RECIPIENTS
docker compose up -d --build  # builds the image once, starts all 3 services
```

That's it. Within a few seconds of `worker` booting, an immediate scrape
runs (`worker_ready` signal), and from then on `beat` fires the scrape
every 3 hours.

Useful commands:

```bash
docker compose logs -f worker            # tail the scrape pipeline
docker compose logs -f beat              # tail the scheduler
docker compose down                      # stop everything
docker compose down -v                   # stop + wipe SQLite + outputs (full reset)

# Trigger a one-off scrape manually:
docker compose exec worker python manage.py run_scrape
docker compose exec worker python manage.py run_scrape --no-email

# Reset the dedup table:
docker compose exec worker python manage.py shell -c \
    "from scraper.models import SeenListing; SeenListing.objects.all().delete()"
```

Persistent state lives in named Docker volumes (`db_data`, `output_data`,
`redis_data`) so container restarts and rebuilds preserve everything.

## Manual setup (without Docker)

```bash
# 1. Create & activate a virtualenv
python3 -m venv .venv
source .venv/bin/activate

# 2. Install Python deps
pip install -r requirements.txt

# 3. Install the Playwright browser (one-time, ~150 MB)
playwright install chromium
# On a fresh Linux server, also install OS deps:
#   playwright install --with-deps chromium

# 4. Copy and edit env
cp .env.example .env
# then edit .env -> set GMAIL_USER, GMAIL_APP_PASSWORD, EMAIL_RECIPIENTS, etc.

# 5. (Redis must be running locally OR point CELERY_BROKER_URL at your Redis)
#    macOS:   brew install redis && brew services start redis
#    Linux:   sudo apt install redis-server && sudo systemctl start redis

# 6. Create the SQLite DB + tables
python manage.py migrate
```

## Gmail App Password

Gmail does **not** allow your normal account password for SMTP. You must:

1. Enable 2-Step Verification on your Google account.
2. Go to <https://myaccount.google.com/apppasswords>.
3. Create an app password labeled e.g. `bina-scraper`.
4. Put the 16-character password into `GMAIL_APP_PASSWORD` in `.env` (spaces are fine).

## Run once (manual test)

```bash
python manage.py run_scrape              # full pipeline
python manage.py run_scrape --no-email   # scrape + write xlsx, skip SMTP
python manage.py run_scrape --url "<other bina.az URL>"
```

Output goes to `output/bina_<YYYY-MM-DD_HH-MM>.xlsx`.

## Run the scheduled pipeline (every 3 hours)

In separate terminals (or as systemd / supervisor units):

```bash
# Celery worker (runs the scraping task)
celery -A estate_scraper worker -l info --concurrency=1

# Celery beat (fires the task every 3 hours)
celery -A estate_scraper beat -l info

# Redis must be running
```

The schedule is `timedelta(hours=3)` in `estate_scraper/celery.py`.
Additionally, a `worker_ready` signal handler fires **one immediate
scrape** the moment the worker boots, so a restart doesn't make you
wait up to 3 hours for the first email. Disable with
`RUN_ON_STARTUP=false` in `.env`.

## Deploying to a server

The recommended path is **Docker on any small VM** (Oracle Cloud free
tier, Fly.io, Hetzner, DigitalOcean, etc.). The steps are identical to
the local quick-start above:

```bash
# On a fresh Ubuntu server:
sudo apt update
curl -fsSL https://get.docker.com | sh
git clone <your-repo> && cd estate-scraper
cp .env.example .env  # edit it
docker compose up -d --build
```

That's the whole deploy. To update later:

```bash
git pull && docker compose up -d --build
```

### Bare-metal alternative (no Docker)

```bash
sudo apt install -y python3-venv redis-server
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
playwright install --with-deps chromium
cp .env.example .env  # edit it
python manage.py migrate
```

Then run `celery worker` + `celery beat` under a process manager
(systemd, supervisor, …).

## Fields collected per listing

Stored in the Excel (left → right):

- Title
- Price (AZN)
- Area (m²)
- Price per m²
- Location / district
- Posted at (parsed datetime)
- Listing URL

Internally the scraper also extracts rooms and floor — they're available
on the `Listing` dataclass if you ever want to add them as columns.

## Resetting the dedup table

If you want to "re-receive" listings you've already seen:

```bash
python manage.py shell -c "from scraper.models import SeenListing; SeenListing.objects.all().delete()"
```
