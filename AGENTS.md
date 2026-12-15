# AGENTS.md

Instructions for coding agents that work on this repository.

## Project

Campus Events: a university event registration system. Students browse events and
register. Organizers publish events. Admins give users the Organizer role.

## Implemented scope

- Stage 4a: authentication, base navigation, admin access.
- Stage 4b: organizer dashboard, event create/edit/cancel, participants.
- Stage 4c: public event list, search, category filter, details, remaining seats.
- Stage 4d: student registration, cancellation, waitlist promotion, messages.
- Stage 4e: student My Events page.

## Architecture

- Pattern: **MVT** (Django default), documented as the MVC equivalent.
- Mapping, exact:
  - **Model** → `models.py`: data, fields, database constraints only. No business rules.
  - **Controller (Django View)** → `views.py`: read the request, call a service, pick a
    template. Never query the database directly.
  - **View (Django Template)** → `templates/`: display only. No business logic, no
    calculations of seats or positions.
  - `urls.py`: routing. Has no direct MVC counterpart.
- Business rules **R1–R7 live only in `events/services.py`**. This is the only layer
  allowed to decide capacity, waiting list, promotion, duplicates and past events.
- Views and forms call services. A service returns data or raises a domain error.
- Templates receive prepared values. They must not compute them.

## Layers

| Layer | Path | Allowed | Not allowed |
| --- | --- | --- | --- |
| Model | `accounts/models.py`, `events/models.py` | fields, constraints, small helpers | business rules, queries on other models |
| Service | `events/services.py` | R1–R7, transactions, locking | request or response objects, template rendering |
| View | `*/views.py` | auth checks, calling services | direct ORM queries for business decisions |
| Template | `templates/` | display, loops, simple `if` | capacity, waiting position, permission logic |
| Tests | `tests/`, `*/tests.py` | one automated test per rule | tests that skip rules |

## Business rules

| ID | Rule |
| --- | --- |
| R1 | Confirmed registrations never exceed event capacity. |
| R2 | When an event is full, a new registration goes to the end of the waiting list. |
| R3 | When a confirmed registration is cancelled, the first waiting person is confirmed. |
| R4 | A student has at most one active registration (confirmed or waiting) per event. |
| R5 | After an event starts, registering and cancelling are impossible. |
| R6 | An organizer cannot set capacity below the confirmed registration count. |
| R7 | A cancelled event leaves the public list but stays in students' My Events, labelled "Cancelled". |

Every rule has at least one automated test.

## Roles

- Three roles, exactly one per user: `student`, `organizer`, `admin` (`accounts.User.role`).
- Role `admin` implies `is_staff` and `is_superuser`. The `User.save()` method keeps this in sync.
- Only admins use `/admin/`. Organizers use the normal site pages.
- Organizers create, edit and cancel **their own** events only. Check ownership in the service.
- Change a role with `user.set_role()` or `save(update_fields=["role"])`. A plain
  `update(role=...)` raises `ValueError`, because it would skip the flag sync.
  Raw SQL and `bulk_update()` bypass the guard; do not use them for the role.

## Data and concurrency

- SQLite in development. It does not support `SELECT ... FOR UPDATE`; Django's
  `select_for_update()` has no effect there. Do not rely on it for correctness.
- Seat allocation uses one conditional `UPDATE` with `F("confirmed_count")` and a
  `confirmed_count__lt=F("capacity")` filter. It is atomic on SQLite and on PostgreSQL.
- Waiting-list promotion uses a conditional update on a specific row id and retries the
  next row when the update affects zero rows.
- Cancelling a registration sets `status="cancelled"` and keeps the row. History is never deleted.
- Uniqueness of active registrations is a partial unique constraint:
  `UniqueConstraint(fields=["event", "student"], condition=Q(status__in=["confirmed", "waitlisted"]))`.

## Code style

- Python 3.12, Django 5.2 LTS, no extra dependency without a reason.
- Type hints on service functions. Short docstrings. Persian UI text, English code.
- Accessibility: every form field has a label. The layout must work on mobile and desktop.
- Always run migrations for model changes. Never hand-edit a migration.

## Tests

- Run with `.venv/bin/python manage.py test`.
- Test business rules through the service layer, not through the views.
- A change to a rule requires a test change in the same commit.

## Git

- Small commits, one per completed stage, with a clear message.
- Never commit `.env`, `db.sqlite3`, `staticfiles/`, `media/`, secrets or temporary files.
- Do not push without explicit approval from the project owner.
