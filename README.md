# Campus Events

Campus Events is a university event registration system built with Django. Students browse events and register. Organizers publish and manage their own events. Admins manage users and data in Django Admin.

The user interface is in Persian and right-to-left. Business rules R1-R7 live only in `events/services.py`.

## Features

- **Accounts:** sign up, log in, and log out. A new account is always a student. Username is always unique. Email is unique when provided; multiple users can leave email blank.
- **Roles:** each user has one role: student, organizer, or admin. The admin role gives access to `/admin/`.
- **Public event pages:** published events only, with search in title, description, and location, a category filter, event details, and remaining seats.
- **Student registration:** register for an event, join the waiting list when it is full, and cancel before the event starts. The first waiting student is promoted when a confirmed registration is cancelled.
- **My Events:** a student sees active registrations and events that were cancelled by the organizer, with registration status and waiting-list position.
- **Organizer tools:** dashboard with own events, create and edit events, cancel an event before it starts, and view participants and waitlist counts.
- **Admin panel:** Django Admin for users, events, and registrations. Admins can change roles in the user list or with the "Give organizer role" action.
- **Jalali calendar:** event forms and admin date fields use the Jalali calendar. Dates shown in pages are Jalali.
- **Native time picker:** event create and edit forms use an HTML `type="time"` input for start and end time.
- **Server-side date/time validation:** start must be in the future in Iran time, end must be after start, and a started event cannot have its schedule changed.

## UI design

The interface uses a forest green and warm gold palette on a warm off-white background:

- Forest green: `#173F35`
- Warm gold: `#D5A85B`
- Warm off-white background: `#F7F5EF`
- White cards: `#FFFFFF`

The interface is in Persian and right-to-left, and it is responsive on mobile and desktop.

## Requirements

- Python 3.12
- The packages in `requirements.txt`:
  - `Django==5.2.20`
  - `django-jalali-suite==4.2.0`
- SQLite (included with Python; no separate database server is needed)
- No Node.js or front-end build step is needed

## Local installation

Run these commands from the project root.

### 1. Create and activate a virtual environment

Linux or macOS:

```bash
python3.12 -m venv .venv
source .venv/bin/activate
```

Windows (Command Prompt):

```cmd
py -3.12 -m venv .venv
.venv\Scripts\activate.bat
```

Windows (PowerShell):

```powershell
py -3.12 -m venv .venv
.venv\Scripts\Activate.ps1
```

### 2. Install dependencies

```bash
python -m pip install --upgrade pip
pip install -r requirements.txt
```

### 3. Create the database

```bash
python manage.py migrate
```

This creates the SQLite database `db.sqlite3`. The file is ignored by Git.

### 4. Collect static files

```bash
python manage.py collectstatic
```

This copies `static/css/base.css` and the Jalali calendar CSS and JavaScript files from `django-jalali-suite` into `staticfiles/`. The `staticfiles/` directory is generated and ignored by Git.

### 5. Run the development server

```bash
python manage.py runserver
```

Open `http://127.0.0.1:8000/` in a browser.

### 6. Optional: create an admin account

```bash
python manage.py createsuperuser
```

A superuser created this way gets the `admin` role and can open `/admin/`.

### 7. Create demo data and accounts

```bash
python manage.py seed_demo_data
```

This command creates demo accounts and sample events so the application can be
tested immediately. It is idempotent: running it again does not create
duplicate users, events, or registrations, and it does not change existing
passwords or roles.

Demo credentials (for demonstration and testing only):

| Username | Role | Password |
| --- | --- | --- |
| `demo_student` | Student | `DemoPass123!` |
| `demo_organizer` | Organizer | `DemoPass123!` |
| `demo_admin` | Admin (superuser) | `DemoPass123!` |

How to log in and test the main workflows:

1. Run `python manage.py migrate` and `python manage.py seed_demo_data`.
2. Start the server with `python manage.py runserver` and open `http://127.0.0.1:8000/`.
3. Log in as `demo_student` to browse events, register, join a waiting list,
cancel a registration, and view "My Events".
4. Log in as `demo_organizer` to open the dashboard, create or edit events,
view participants, and cancel an event before it starts.
5. Log in as `demo_admin` to open `/admin/`, manage users, events, and
registrations, and grant the organizer role.

> Warning: these are demonstration credentials. Change or disable them before
> any public or production use. Do not use them in production.

## Environment variables

Local development works without a `.env` file. Settings are read from environment variables. A `.env` file in the project root is loaded if it exists; see `.env.example`. Do not commit `.env`.

| Variable | Purpose | Default in development |
| --- | --- | --- |
| `DJANGO_ENV` | `development` or `production` | `development` |
| `DJANGO_SECRET_KEY` | Django secret key | A throw-away development key |
| `DJANGO_DEBUG` | `1` for debug on, `0` for off | `1` in development, `0` in production |
| `DJANGO_ALLOWED_HOSTS` | Comma-separated host names | `*` in development |
| `DJANGO_CSRF_TRUSTED_ORIGINS` | Comma-separated full origins with `http://` or `https://` | Empty |
| `DATABASE_URL` | PostgreSQL connection string (production) | Empty (uses SQLite) |

In production, Django refuses to start if `DJANGO_SECRET_KEY` is missing, insecure, or shorter than 50 characters, or if `DJANGO_ALLOWED_HOSTS` is empty or contains `*`. CSRF trusted origins must use `https://` in production.

## Deployment on Render

The repository includes a Render Blueprint (`render.yaml`) and a build script
(`build.sh`). The build script installs dependencies, runs
`collectstatic`, and runs migrations. It does not create demo accounts or seed
demo data.

### Create the service

1. Push this branch to GitHub (or use the Render dashboard to connect the repository).
2. In Render, create a new **Blueprint** from `render.yaml`, or create a
   **Web Service** manually with:
   - Build command: `./build.sh`
   - Start command: `gunicorn config.wsgi:application --bind 0.0.0.0:$PORT`
   - Python version: 3.12
3. Create a PostgreSQL database (the Blueprint creates one automatically) and
   make sure `DATABASE_URL` points to it.

### Required environment variables

Set these in the Render dashboard (or let the Blueprint generate them):

| Variable | Purpose | Notes |
| --- | --- | --- |
| `DJANGO_ENV` | Must be `production` | Enables production checks |
| `DJANGO_SECRET_KEY` | Django secret key | At least 50 random characters; generate a new one, never reuse the demo value |
| `DJANGO_DEBUG` | Must be `0` | Debug is off in production |
| `DJANGO_ALLOWED_HOSTS` | Comma-separated host names | Your Render hostname, for example `campus-events.onrender.com` |
| `DJANGO_CSRF_TRUSTED_ORIGINS` | Comma-separated full origins | `https://campus-events.onrender.com` |
| `DATABASE_URL` | PostgreSQL connection string | Provided by Render for the managed database |

`DATABASE_URL` selects PostgreSQL; when it is absent the project uses the
local SQLite file, so local development keeps working unchanged.

### Static files

WhiteNoise serves the collected static files in production. `collectstatic`
runs during the build, so the Jalali calendar CSS and JavaScript are included.

### Demo data after deployment

Demo accounts are not created during deployment. To load them manually on a
running instance, open a Render shell and run:

```bash
python manage.py seed_demo_data
```

This command is idempotent and does not overwrite existing users, passwords,
or roles.

> Warning: the demo credentials (`demo_student`, `demo_organizer`,
> `demo_admin`, password `DemoPass123!`) are for demonstration and testing
> only. Never use them as production credentials. Change or remove them before
> any public use, and do not expose the demo admin account in production.

## Jalali calendar and time picker

- `jalali_suite` is in `INSTALLED_APPS`.
- `EventForm` uses `PersianSplitJalaliDateTimeField` for `start_at` and `end_at`. The date part uses the Jalali date picker from `django-jalali-suite`.
- The form template includes `{{ form.media }}`. This loads the Jalali date picker CSS and JavaScript, so run `collectstatic` before deployment or when static files are not served from source directories.
- The time part uses `NativeTimeInput`, which renders `<input type="time">`. It keeps ASCII digits and formats values as `HH:MM` so the browser's native time picker works.
- The time picker is the browser's native control. Its exact look and icon depend on the browser.
- In Django Admin, `EventAdmin` and `RegistrationAdmin` use `JalaliDateModelAdmin` with `jalali_widgets_for_gregorian_fields = True`. Admin date and time fields show Jalali dates.
- An invalid Jalali date shows a Persian error message. The database still stores standard Gregorian datetimes.

Server-side event date and time validation is separate from the browser picker:

- The current time comes from the server clock converted to `Asia/Tehran`. The project does not call `time.ir` or another external time service.
- Creating an event requires a start time after the current Iran time and an end time after the start.
- Editing a future event requires the same rules.
- After an event starts, its start or end time cannot be changed. Other fields can still be edited.
- A past or invalid start uses this Persian message: «زمان شروع رویداد گذشته است؛ لطفاً تاریخ و ساعت معتبر و آینده‌ای انتخاب کنید.»
- Errors appear next to the related field in the form.

## Automated tests

Run all tests with:

```bash
python manage.py test
```

The suite has 183 tests:

| Test file | Tests | Coverage |
| --- | ---: | --- |
| `accounts/tests.py` | 8 | Signup, login, logout, duplicate email, admin link visibility |
| `events/tests.py` | 65 | Admin access, organizer pages, public pages, registration, My Events, Jalali widgets, server-side schedule validation |
| `tests/test_models.py` | 51 | User, Event, Registration models and database constraints |
| `tests/test_services.py` | 47 | Business rules R1-R7, waiting list, promotion, capacity, seat state |
| `tests/test_concurrency.py` | 6 | Concurrent registration, cancellation, and promotion |
| `tests/test_demo_data.py` | 6 | Demo data command, roles, sample data, idempotency, password safety |
| **Total** | **183** | |

Other checks:

```bash
python manage.py check
python manage.py makemigrations --check --dry-run
```

## GitHub Actions

The workflow is in `.github/workflows/tests.yml`.

- It runs on every push to any branch and on every pull request that targets `main`.
- It has one job, `test`, on `ubuntu-latest`.
- It uses Python 3.12 and installs `requirements.txt`.
- It runs:
  - `python manage.py check`
  - `python manage.py makemigrations --check --dry-run`
  - `python manage.py test`
- It uses SQLite and test-only environment values: `DJANGO_ENV=development`, `DJANGO_DEBUG=0`, `DJANGO_ALLOWED_HOSTS=localhost,127.0.0.1`, and a CI-only secret key.

To view results, open the repository on GitHub, go to the **Actions** tab, and select a workflow run. A failed check or test marks the run with a red cross. GitHub also shows the result on pull requests that target `main`.

## AI assistance

Freebuff was used as the AI coding agent for parts of this project. With its
assistance, the project was developed and improved in areas such as the Django
project skeleton, MVT architecture and service layer, authentication and role
management, organizer dashboard and event management, public event pages and
search, student registration and waiting-list promotion, the My Events page,
Jalali calendar support, server-side date and time validation, the green and
gold responsive design system, the Django Admin redesign and Persian
localization, automated tests, and documentation.

All code generated with the agent's assistance was reviewed by the project
owner and verified through automated tests (`python manage.py test`), Django
checks (`python manage.py check`), migration checks
(`python manage.py makemigrations --check --dry-run`), and manual checks.

## Project layout

- `accounts/`: custom user model, authentication views, forms, admin, and tests.
- `events/`: event and registration models, forms, views, services, URLs, admin, and tests.
- `config/`: settings, root URLs, WSGI, and ASGI entry points.
- `templates/`: Persian RTL templates.
- `static/`: project CSS.
- `tests/`: model, service, and concurrency tests.
- `docs/ARCHITECTURE.md`: architecture and design details.
- `PROMPTS.md`: record of the main prompts and stages used to build the project.
