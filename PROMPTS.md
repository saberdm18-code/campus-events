# PROMPTS.md

The main prompts given to the coding agent, in order. This file is required as a
record of how the project was built with an agent.

## 1. Inspect the repository

> Inspect the current repository. Show me its files, branch, and GitHub connection
> status. Do not modify anything yet.

Result: repository had only `README.md`. Branch and GitHub remote confirmed.

## 2. Git workflow requirement

> Git version control must be respected from start to end: commit after each approved
> stage with a clear message, check for secrets and temporary files before each commit,
> keep all commits traceable on `main` in the connected GitHub repository, and do not
> start the next stage without approval.

## 3. Architecture proposal

> Present the proposed Django project architecture, app structure, custom User model,
> database design and development phases. Compare them with the professor's
> requirements. Do not modify any files yet.

## 4. Align with the professor's document

> Read the professor's requirements file and align the proposal with it exactly.

Result: added waiting list, automatic promotion and the service layer. Removed the
separate Category and Venue models. Added AGENTS.md and PROMPTS.md.

## 5. Four corrections

> 1. Document the MVT and MVC mapping correctly: Model with Model, Django View with
>    Controller, Template with View.
> 2. Show how the admin role connects to Django Admin access, and how an admin gives
>    the organizer role.
> 3. Design registration cancellation so re-registration is possible, history is kept
>    and R4 is not broken.
> 4. Document the SQLite row-lock limitation and choose a current workaround.

## 6. Stage 1

> Approved. Start stage 1: project skeleton, .gitignore, AGENTS.md, PROMPTS.md and
> docs/ARCHITECTURE.md. No commit until approval.

## 7. Stage 2 — User, event and registration models

The text below is a reconstructed summary of the prompts and follow-up
instructions used for this stage. It is not a verbatim copy of the original
messages.

### Reconstructed objective

Implement the data layer only: a custom User model with three roles, Event and
Registration models, database constraints, migrations, and automated tests.
Business rules R1-R7 stay out of this stage and belong to `events/services.py`.

### Reconstructed implementation prompt

> Implement Stage 2: the User, Event and Registration models with their
> relations and database constraints. Add migrations and tests. Keep business
> rules out of the models. Do not start the next stage without approval.

### Important technical decisions

- `accounts.User` extends `AbstractUser` and adds a `role` field with the three
  fixed values `student`, `organizer` and `admin`. The default is `student`.
- `save()` keeps `is_staff` and `is_superuser` equal to `role == "admin"`.
- `set_role(role)` changes the role and rewrites both flags.
- `User.objects.filter(...).update(role=...)` raises `ValueError`, so the flags
  cannot fall out of sync. Raw SQL and `bulk_update()` bypass this guard.
- Email is unique; an empty email is stored as NULL, so many users can leave it
  blank.
- `Event` has title, description, category, start and end time, location,
  capacity, `confirmed_count`, status and organizer.
- `Registration` has event, student, status, `created_at` and `cancelled_at`.
  Cancellation is soft: the row stays, so history is kept.
- Organizer uses `on_delete=PROTECT`. Registrations use `on_delete=CASCADE`.
- Nine database constraints are enforced, including the partial unique index
  `unique_active_registration` for one active row per student and event.
- Tests cover role defaults and flag sync, email uniqueness, organizer choices,
  event ordering, waiting order by `created_at`, cascade and protect behaviour.
- Each of the nine constraints has a direct test with a plain SQL `INSERT` that
  skips the models.

### Corrections and follow-up instructions

- Rule safety was reviewed: role changes must go through `set_role()` or
  `save(update_fields=["role"])`.
- The SQLite row-lock limitation was documented. Seat allocation was deferred
  to Stage 3 and must use conditional `UPDATE` statements.
- Business rules R1-R7 were kept out of the models and out of views.

### Testing and review

- Tests run with `.venv/bin/python manage.py test`.
- Result recorded for this stage: 51 tests passed in 17.794s.
- `manage.py check` passed.
- `makemigrations --check` reported no changes.

### Result
- Commits: `46c44bc` and `823f20a`.
- Pull request #2, "Stage 2: User, event and registration models", merged into
  `main` on 2026-12-15 at 00:34:53 UTC.
- `main` contained the model layer only. Service rules were still missing.

## 8. Stage 3 — Service layer and business rules R1-R7

The text below is a reconstructed summary of the prompts and follow-up
instructions used for this stage. It is not a verbatim copy of the original
messages.

### Reconstructed objective

Implement `events/services.py` with business rules R1-R7, transactional
registration and cancellation, waitlist promotion, organizer actions, and
automated service and concurrency tests. Update `docs/ARCHITECTURE.md`.

### Reconstructed implementation prompt

> Implement Stage 3: the service layer in `events/services.py` with rules
> R1-R7. Add service tests and concurrency tests. Update the architecture
> documentation. Do not commit or push until the work is reviewed and
> approved.

### Important technical decisions

- All business rules live only in `events/services.py`.
- `register_for_event` takes a seat with one conditional `UPDATE` using
  `confirmed_count__lt=F("capacity")`. If no seat is available, the student
  joins the waitlist.
- Duplicate active registrations are stopped by the partial unique constraint;
  an `IntegrityError` becomes a domain `ValidationError`.
- `cancel_registration` marks the row as cancelled, keeps history, reduces
  `confirmed_count` when the registration was confirmed, and promotes the
  first waiting student with a conditional `UPDATE`.
- `update_event` checks ownership and prevents capacity below the confirmed
  count with a conditional `UPDATE`.
- `cancel_event` checks ownership and uses a conditional `UPDATE` on status
  and start time.
- Service functions accept an optional `now` argument for tests.
- `event_seat_state` prepares display data, including waiting position.
- `public_events` returns published events. `student_events` returns active
  registrations plus rows whose event was cancelled.

### Corrections and follow-up instructions

- Add a role check at the top of `register_for_event`: only users with role
  `student` can register.
- Fix `update_event` to prevent a race condition in R6 with a conditional
  `UPDATE`.
- Fix `cancel_event` with a conditional `UPDATE`.
- Add concurrency tests for registration, capacity and waitlist promotion.
  Consider SQLite lock limits and report the result honestly.
- Update section 8 of `docs/ARCHITECTURE.md` to match the real service
  functions and structure.
- Check possible `confirmed_count` inconsistency and handle the error.
- Raising capacity does not need to promote the waitlist automatically. Keep
  the current behaviour and document it.
- Do not delete or weaken tests to make them pass.

### Testing and review

- Review steps included reading `git diff` and `git status`, checking the
  branch and PR state, and running the full test suite.
- Concurrency tests used `TransactionTestCase` and real threads. SQLite
  returned `database is locked` in some runs; the helper retried those calls.
- Result recorded for this stage: 103 tests passed in 48.179s.
- `manage.py check` passed.
- `makemigrations --check` reported no changes.
- A concurrency review reported no violation of R1-R7. One defensive gap was
  noted: `_promote_first_waiting` should check the result of its seat rollback
  `UPDATE`.

### Result
- Commit: `0ca15a6`, "Implement event service layer with rules R1-R7 and
  tests".
- Pull request #3, "Implement event service layer with rules R1-R7 and tests",
  merged into `main` on 2026-12-15 at 14:13:15 UTC.
- At the end of this stage, the service layer and its tests were complete, but
  views, templates, forms and URL routes were still not implemented.

## 9. Stage 4a — Authentication and base navigation

> Implement authentication, signup, login, logout, base navigation and role-based
> links. Add tests. Commit and push after approval.

Result: added custom user authentication views, signup form, login/logout routes,
base template navigation, admin link for staff users, and tests. Commits:
`9acf910` (pushed, not merged).

## 10. Stage 4b — Organizer event management and admin

> Implement organizer dashboard, event create/edit/cancel, participants page,
> ownership checks, and admin access. Add tests.

Result: added organizer views, `EventForm`, dashboard, event form, participants
template, URL routes, ownership checks through services, and tests. Commit:
`0c3d2e4` (pushed, not merged).

## 11. Stage 4c — Public event pages and search

> Implement public event list, search, category filter, event details and
> remaining capacity. Keep logic in the service layer. Add tests.

Result: added `public_events`, `public_event`, anonymous-safe `event_seat_state`,
`event_list` and `event_detail` views, templates, URL routes, navigation link,
and tests. Commit: `d00cd95`.

## 12. Stage 4d — Student event registration and cancellation

> Implement student registration and cancellation buttons, status display,
> waitlist position, automatic promotion, error messages, and tests.

Result: added `register_event` and `cancel_registration` views, POST endpoints,
detail page forms and status display, permission checks, and tests. Commit:
`ea0e02b`.

## 13. Stage 4e — Student My Events page

> Implement the student's My Events page with confirmed, waitlisted and
> cancelled registrations, waitlist positions, ownership checks, and tests.

Result: added `my_events` view, `my-events/` route, template, navigation link,
and tests. Commit: `e03916c`.

## 14. Stage 4f — Final integration and verification

> Review the complete implementation, fix genuine integration issues, update
> documentation, run all checks and tests. Do not commit or push yet.

Result: fixed home page stale text, clarified event detail status messages,
corrected admin role management, cleaned views imports, and updated
`AGENTS.md`, `PROMPTS.md`, and `docs/ARCHITECTURE.md`.
