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

## 15. Stage 5 — GitHub Actions CI

### Objective

Run the Django system check, migration check, and full test suite automatically on
every push and on pull requests that target `main`.

### Prompt (reconstructed summary)

> Add a GitHub Actions workflow for the project. Use Python 3.12, install the
> dependencies from `requirements.txt`, and run the Django system check, the missing
> migrations check, and the test suite with SQLite and no real secrets. Document how to
> view the results.

### Implementation changes

- Added `.github/workflows/tests.yml` with the workflow name `Tests`.
- Triggers: every push to any branch and every pull request that targets `main`.
- Set workflow permission `contents: read`.
- Added one job, `test`, on `ubuntu-latest`.
- Added test-only environment values: `DJANGO_ENV=development`,
  `DJANGO_SECRET_KEY=ci-only-not-a-real-secret-key`, `DJANGO_DEBUG=0`, and
  `DJANGO_ALLOWED_HOSTS=localhost,127.0.0.1`.
- Added steps to check out the repository, set up Python 3.12 with pip caching for
  `requirements.txt`, upgrade pip, install dependencies, run
  `python manage.py check`, run `python manage.py makemigrations --check --dry-run`,
  and run `python manage.py test`.
- Added a CI section to `README.md` with steps to view results in the Actions tab.

### Corrections and review

- The workflow uses SQLite and test values only; it contains no real secret and does not
  run `collectstatic`.
- No application code or migration changes were needed for CI.

### Verification and result

- Commit: `704d8da`, "Add GitHub Actions CI workflow".
- The workflow runs for this commit completed with success.
- Pull request #6 merged the CI change into `main` at `05512f8`.

## 16. Stage 6 — Jalali calendar support

### Objective

Show and accept dates in the Jalali calendar in the event forms and Django Admin while
keeping standard Gregorian datetimes in the database and keeping rules R1-R7 in the
service layer.

### Prompt (reconstructed summary)

> Add Jalali calendar support to the event forms and admin panel. Use
> `django-jalali-suite` and keep the existing form fields and Persian validation
> messages. Display event dates in Jalali in the pages. Add tests and do not change the
> service-layer business rules or the data model without need.

### Implementation changes

- Added `django-jalali-suite==4.2.0` to `requirements.txt`.
- Added `jalali_suite` to `INSTALLED_APPS` and kept `TIME_ZONE = "Asia/Tehran"` and
  `USE_TZ = True`.
- Added `INVALID_JALALI_DATE` and `PersianSplitJalaliDateTimeField` in
  `events/forms.py` for the date and time fields of `EventForm`.
- Added `{{ form.media }}` to `templates/events/event_form.html` so the Jalali date
  picker CSS and JavaScript load.
- Updated `EventAdmin` and `RegistrationAdmin` to extend `JalaliDateModelAdmin` with
  `jalali_widgets_for_gregorian_fields = True`. The event admin also applies the
  Persian invalid-date message to split Jalali fields.
- Updated event templates to load `jalali_suite` and display stored datetimes with the
  `|jalali` filter, including the event list, event detail, dashboard, My Events, and
  participants pages.
- Added `JalaliDateSupportTests` in `events/tests.py` for conversion, digit
  normalization, form input, invalid dates, widget types, create/edit with Jalali
  inputs, admin field type, and public Jalali display.

### Corrections and review

- The database and services continue to use Gregorian datetimes; no model or migration
  change was needed.
- The date input keeps the package's Jalali date picker. A later stage changed only the
  time part to the native HTML time input.
- In the later validation stage, the fixed test date was moved to 2030 so the test data
  remains in the future.

### Verification and result

- Commit: `0e77c52`, "Implement Jalali calendar support".
- The GitHub Actions run for this commit completed with success.
- The change was merged into `main` through pull request #7 at `d0e001f`.

## 17. Stage 7 — Server-side datetime validation and native time input

### Objective

Validate event date and time on the server using Iran time, reject invalid schedules
with Persian field errors, protect started events from schedule changes, and use the
browser's native `type="time"` input in organizer create and edit forms.

### Prompt (reconstructed summary)

> Add server-side event date and time validation using `Asia/Tehran`. Reject a past
> start on create and edit with the exact Persian message «زمان شروع رویداد گذشته است؛
> لطفاً تاریخ و ساعت معتبر و آینده‌ای انتخاب کنید.» and require the end to be after the
> start. A started event must not move to a past or invalid schedule by editing. Keep
> all rules R1-R7 and show errors next to the related field. Use a standard HTML time
> input for start and end, keep the Jalali date calendar, add tests for the required
> scenarios, and run all tests.

### Implementation changes

- In `events/services.py`:
  - Added the new `PAST_START` message constant and used it with the existing `END_BEFORE_START` constant.
  - Added `IRAN_TIME_ZONE = ZoneInfo("Asia/Tehran")` and `_iran_now(now=None)`, which
    uses the server clock (`timezone.now()`) and converts it with `timezone.localtime`.
  - Added `_check_future_start` for `start_at <= now` and `_check_end_after_start` for
    `end_at <= start_at`. They raise field-keyed errors for `start_at` and `end_at`.
  - Added the optional `now` parameter to `create_event` and `update_event` for
    deterministic tests.
  - Updated `create_event` to reject a start that is not in the future, an end not after
    the start, and capacity below 1.
  - Updated `update_event` to detect schedule changes. A started event rejects any
    start or end change with `EVENT_STARTED` on `start_at`. A future event must keep a
    future start in Iran time and an end after the start. Non-schedule edits remain
    allowed.
- In `events/views.py`:
  - Added `_add_service_errors(form, exc)` to map `ValidationError.message_dict` keys to
    the same form field, or to form-level errors when the key is not a field.
  - Used this helper in `create_event` and `edit_event` so Persian errors appear next to
    the start or end field.
- In `events/forms.py`:
  - Added `NativeTimeInput(JalaliTimeWidget)` with `input_type = "time"`, removal of
    `data-digits`, and `HH:MM` ASCII formatting.
  - Added `JalaliDateNativeTimeWidget` with `time_widget_class = NativeTimeInput`.
  - Changed `PersianSplitJalaliDateTimeField` to use that widget and keep the Jalali
    date picker.
- In `events/tests.py`:
  - Added `EventScheduleValidationTests` with 12 tests: yesterday, today with a past
    hour, today with a future hour, future date, end before start, edit to past start,
    edit to end before start, started-event schedule rejection, started-event
    non-schedule edit, Tehran midnight, and field-level error display on create and
    edit.
  - Added checks for Jalali form inputs, the `type="time"` input, ASCII time values,
    and creating/editing an event through the view with time input.
  - Updated two older tests that prepared a started event through
    `create_event`/`update_event` with past dates; they now prepare the started event
    directly in the database, since creating a past event is rejected.

### Corrections and review

- Kept business rules R1-R7 in `events/services.py` and did not change models or add a
  migration.
- Kept the Jalali calendar for dates and used the native browser time input only for
  the time part. The time picker has no custom JavaScript.
- Removed `data-digits` from the time input so the browser receives valid ASCII time
  values. The date input keeps its Jalali attributes.
- Moved the fixed Jalali test date from 2024 to 2030 after adding the future-start rule.
- Verified that existing registration, cancellation, capacity, and waitlist rules and
  their tests still pass.

### Verification and result

- Commit: `7a41149`, "Add server-side event datetime validation and native time input".
- Local verification: `python manage.py check` found no issues;
  `python manage.py makemigrations --check --dry-run` found no changes; the full suite
  ran 171 tests and all passed.
- The GitHub Actions run for this commit completed with success.

## 18. Final integration on main

- Pull request #7 merged the Jalali calendar and datetime validation work into `main`
  at merge commit `d0e001f`.
- The `main` branch contains the CI workflow, Jalali calendar support, native time
  input, server-side schedule validation, and all earlier stages.
- Final local verification on this code: 171 tests passed, `manage.py check` passed, and
  `makemigrations --check --dry-run` reported no changes.
- GitHub Actions run #7 for `d0e001f` completed with success.
- Documentation was updated after the merge to match the actual implementation.

## 19. Event detail availability and cancellation display fixes

- User request: fix two event detail display bugs on top of `main` at `83176fa`,
  without a UI redesign. A missing `SeatState.is_open` field caused an incorrect
  started message for available future events. The cancellation form was shown from
  registration status alone, even when cancellation was no longer allowed.
- In `events/services.py`:
  - Added `is_open: bool` to the `SeatState` dataclass.
  - Returned the existing `is_open` value computed in `event_seat_state`. The
    `can_register` and `can_cancel` rules did not change.
- In `templates/events/event_detail.html`:
  - Kept the confirmed and waitlisted status messages.
  - Moved the cancellation form under `{% if seat_state.can_cancel %}` so it appears
    only when cancellation is allowed. The form action, POST method, CSRF token, and
    button text did not change.
- Tests:
  - In `tests/test_services.py`, added `is_open` assertions for future and started
    events and a test that a started confirmed registration has `can_cancel=False`.
  - In `events/tests.py`, added view tests for the future-event registration action,
    the started-event message, and cancellation button visibility for future
    confirmed, started confirmed, and started waitlisted registrations.
- Verification: `python manage.py check` found no issues;
  `python manage.py makemigrations --check --dry-run` found no changes; all 177 tests
  passed. No model, migration, URL, or business-rule change was made.

## 20. Phase 1: Global design system and responsive layout

- User request: implement Phase 1 on `main` at `497d14a` with a premium, clean,
  modern Persian RTL direction inspired by Linear, Apple, and Eventbrite. Build a
  global design system, load Vazirmatn globally, redesign the shared header and
  navigation with a working mobile menu, refactor `base.html` into partials, keep
  existing pages and functionality intact, and avoid horizontal overflow and small
  mobile touch targets. No page-level redesigns, dependencies, or business-rule
  changes.
- In `static/css/base.css`:
  - Added design tokens for the deep navy and blue palette, light backgrounds,
    typography, spacing, radii, shadows, and responsive container widths.
  - Added reusable styles for buttons, inputs, selects, textareas, cards, badges,
    alerts/messages, tables, forms, focus states, and empty/helper text.
  - Styled existing page classes without changing page templates or layout
    structure. Tables scroll inside their own container on narrow screens.
  - Added a 920px navigation breakpoint with a stacked mobile menu, a no-JS
    fallback, 44px navigation targets, and a mobile Jalali picker that stays inside
    the viewport while keeping its package JavaScript and behavior unchanged.
  - Added reduced-motion support and a visible skip link.
- In `templates/base.html` and `templates/partials/`:
  - Loaded Vazirmatn from the existing `jalali_suite` package stylesheet on every
    project page.
  - Extracted `header.html`, `messages.html`, and `footer.html` partials.
  - Preserved all navigation links, role-based visibility, logout POST form,
    CSRF token, messages, footer text, and URL names.
  - Added a mobile menu toggle with `aria-controls`, `aria-expanded`, dynamic
    Persian label, and a skip link to the main content.
- In `static/js/navigation.js`:
  - Added a small dependency-free menu controller: opens/closes the menu, updates
    ARIA state, closes on Escape, outside click, link click, and desktop resize.
- In `PROMPTS.md`: documented this Phase 1 request and implementation.
- Browser verification in Chromium at 320, 360, 390, 414, 768, 1024, 1280, and
  1440 pixels across public, student, and organizer pages:
  - Zero page-level horizontal overflow and zero console or failed-request errors.
  - Mobile navigation opens and closes correctly at all tested mobile/tablet widths;
    desktop navigation is visible at 1024px and above. No-JS mobile fallback works.
  - Zero interactive targets below the tested touch threshold at 390px.
  - Jalali picker works and fits horizontally at every tested width; at up to 480px
    it is centered inside the viewport. Existing ASCII `HH:MM` time inputs remain
    `type="time"` with names preserved.
- Automated verification: `python manage.py check` found no issues; all 177 tests
  passed; `git diff --check` found no whitespace errors. No model, migration,
  service, URL, form, or database change was made.

## 21. Phase 2: Home, event list, and event detail redesign

- User request: continue the redesign for the home page, the event list page,
  and the event detail page on a new branch from the latest `origin/main` after
  Phase 1 was merged. Keep all existing search, filter, capacity, registration,
  cancellation, waitlist, URL, form, CSRF, and message behavior. Do not modify
  models, migrations, services, or business rules. Use real event data only and
  keep the Jalali calendar and date/time inputs intact.
- In `static/css/base.css`:
  - Added Phase 2 styles that reuse the Phase 1 tokens and components: badges,
    home hero layout, category tiles, filter fields, event cards with
    category-based visual covers, seat statistics, breadcrumbs, event detail
    hero, detail grid, registration card, and empty state.
  - Added responsive rules for the new layouts. The detail layout becomes a
    single column below 900px with the registration card first, and the home
    hero becomes a single column below 860px.
- Added reusable templates:
  - `templates/events/_category_icon.html`: inline SVG icon per event category.
  - `templates/events/_category_cover.html`: category-based gradient cover with
    pattern and icon, used in cards and the detail hero.
  - `templates/events/_event_card.html`: shared event card with title, Jalali
    start time, location, category, capacity/confirmed/remaining counts, and
    capacity status badge. Used on the home page and event list.
- Updated `templates/home.html`, `templates/events/event_list.html`, and
  `templates/events/event_detail.html` with the new layout while keeping the
  existing Persian status texts, form methods and actions, CSRF tokens, and
  registration/cancellation conditions.
- In `events/views.py`: added a `home` view that calls the existing
  `services.public_events()` service for the first three events and passes the
  model category choices. In `config/urls.py`: pointed the home route to this
  view instead of `TemplateView`. No URL pattern changed.
- Verification: `python manage.py check` found no issues;
  `makemigrations --check --dry-run` reported no changes; all 177 tests passed;
  `git diff --check` found no whitespace errors. Chromium checks at 320, 360,
  390, 414, 768, 1024, 1280, and 1440 pixels found zero page-level horizontal
  overflow, zero console errors, and zero failed requests. Search, category
  filter, home category links, anonymous login prompt, and student registration
  and cancellation flows worked; the started event detail showed no register
  action.

## 22. Phase 3: Authentication and student dashboard redesign

- User request: redesign the login page, signup page, and student "My Events"
  dashboard on a new branch from the latest `origin/main` after Phase 2 was
  merged. Keep Persian RTL, the Phase 1 design system, and the Phase 2 visual
  language. Preserve authentication behavior, URLs, form methods, field names,
  CSRF protection, validation rules and messages, student registration and
  waitlist data, cancellation restrictions, and all existing views, services,
  and permissions.
- In `templates/accounts/login.html` and `templates/accounts/signup.html`:
  - Added a responsive two-column authentication layout with a brand panel on
    desktop and a single centered form card below 760 pixels.
  - Rendered each form field with its label, required marker, help text,
    field errors, and non-field errors in Persian.
  - Preserved the POST forms, CSRF tokens, field names and widgets, password
    fields, `novalidate`, the optional `next` value on login, and the existing
    login/signup switch links.
- Added `templates/accounts/_field.html`: shared field partial for labels,
  required markers, errors, and help text.
- In `accounts/forms.py`: set the signup email field label to «ایمیل» (it
  showed the English label "Email"). No field name, validation rule, or save
  behavior changed.
- In `templates/events/my_events.html`:
  - Replaced the table with status cards that show the event title, category
    icon and label, Jalali start time, location, organizer, event status, and
    registration status.
  - Showed the waiting-list position from existing data with a short
    explanation, and a clear cancelled style and note for events cancelled by
    the organizer. Cancelled events do not link to the public detail page,
    because that page excludes cancelled events.
  - Linked published events to their existing detail page, where cancellation
    and its conditions remain unchanged.
  - Kept the existing empty-state text and added a link to the event list.
- In `events/views.py`: added confirmed and waitlisted counts from the existing
  `items` list for the dashboard summary chips. `services.py` was not changed.
- In `static/css/base.css`: added Phase 3 styles using existing tokens for the
  authentication layout, form fields, errors, dashboard summary chips, and
  event cards, with responsive rules for mobile, tablet, laptop, and desktop.
- Verification: `python manage.py check` found no issues;
  `makemigrations --check --dry-run` reported no changes; all 177 tests passed;
  `git diff --check` found no whitespace errors. Chromium checks at 320, 360,
  390, 414, 768, 1024, 1280, and 1440 pixels found zero page-level horizontal
  overflow, zero console errors, and zero failed requests on login, signup,
  and My Events. Login validation and success, signup validation and success,
  mobile and desktop navigation, real dashboard data (confirmed, waitlisted
  position, cancelled event, and counts), cancellation from event detail, and
  the empty dashboard state all worked.

## 23. Phase 4: Organizer dashboard and event management redesign

- User request: on a new branch from the latest `origin/main` after Phase 3 was
  merged, redesign only the organizer dashboard, create event page, edit event
  page, and participants/waitlist page. Keep Persian RTL, the Phase 1 design
  tokens, and the Phase 2/3 visual language. Preserve permissions, URLs, form
  methods and field names, CSRF protection, Jalali date and time inputs,
  validation messages, cancellation behavior, and service-layer rules. Do not
  redesign student pages or Django Admin and do not add the planned new
  features.
- In `templates/events/dashboard.html`:
  - Replaced the table with event cards that show title, category icon and
    label, status badge, Jalali start time, location, capacity, confirmed
    registrations, remaining seats, and waiting-list count from real data.
  - Added badges for published, cancelled, and started events, summary chips
    for published/cancelled/confirmed/waitlisted totals, and clear actions for
    viewing (published events), editing, participants, and cancelling
    (existing POST form with CSRF token, shown for published events).
  - Kept the existing empty-state text and added a primary create button.
- In `templates/events/event_form.html` and the new partial
  `templates/events/_form_field.html`:
  - Reorganized the form into three sections: event information, schedule,
    and registration capacity.
  - Added Persian labels, required markers, hints for the Jalali date and time
    fields, field errors, and non-field errors while preserving all field
    names, widgets, the Jalali date picker, `type="time"` inputs, and
    `novalidate`.
  - Kept the POST form, CSRF token, success messages, and redirect to the
    dashboard after saving.
- In `templates/events/participants.html`:
  - Added summary chips and separate sections for confirmed participants,
    the waiting list with numbered positions, and cancelled registrations
    when any exist.
  - Kept student usernames, statuses, registration times, and cancellation
    times, with clear status badges and empty-state notes.
- In `events/views.py`:
  - `dashboard` now computes each event's remaining seats and started state
    from existing fields, plus summary counts for display. `events` keeps the
    same Event objects.
  - `participants` groups the existing registrations into confirmed,
    waitlisted (with order-based positions), and cancelled lists for display.
    `registrations` is still passed unchanged. No service-layer change.
- In `static/css/base.css`:
  - Added Phase 4 styles using existing tokens for organizer summary chips,
    organizer event cards, sectioned forms, and participant sections, with
    responsive rules for mobile, tablet, laptop, and desktop. Existing rules
    for other pages were kept intact.
- Verification: `python manage.py check` found no issues;
  `makemigrations --check --dry-run` reported no changes; all 177 tests passed;
  `git diff --check` found no whitespace errors. Chromium checks at 320, 360,
  390, 414, 768, 1024, 1280, and 1440 pixels found zero page-level horizontal
  overflow, zero console errors, and zero failed requests on the organizer
  dashboard, create page, edit page, and participants page. Organizer
  permissions (anonymous redirect, student 403, other organizer 403 on edit
  and participants) were enforced. Event creation, edit, cancellation, empty
  dashboard and empty participants states, validation errors, Jalali date
  picker, native time inputs, confirmed and waitlisted participants with
  positions, cancelled registration history, and mobile/desktop navigation all
  worked. Temporary test data was removed and the development database was
  restored.

## 24. Phase 5: Jalali calendar and responsive forms improvement

- User request: on a new branch from the latest `origin/main` after Phase 4
  PR #13 was merged, improve the existing Jalali date picker and form
  experience across the application. Keep the existing Jalali calendar package,
  all field names and types, POST methods, CSRF protection, validation rules
  and messages, authentication and authorization behavior, Jalali date
  presentation, and Gregorian database storage. Do not redesign Django Admin,
  add a new date picker library, or add the planned new features.
- In the new `static/js/forms.js`:
  - Enhanced each existing package date picker after the package script
    attaches it. The picker is positioned as a fixed popover clamped within
    the viewport, flips above the input when needed, and repositions on scroll
    and resize. On small screens it uses the centered layout without clipping.
  - Added a guard for the click that opens the centered mobile picker so that
    same click does not close the picker immediately.
  - Added dialog and date labels, `aria-pressed` for the selected day, and
    `aria-current="date"` for today.
  - Added keyboard navigation in the picker: arrow keys move between days,
    PageUp/PageDown change the month, Home/End go to the first/last day of the
    month, Escape closes the picker and returns focus to the input, and
    ArrowDown on the input moves focus into the day grid.
  - Linked field help text and error lists to their controls with
    `aria-describedby` and set `aria-invalid="true"` on invalid fields.
  - Added a loading state and disabled state on submit for the login, signup,
    organizer event form, registration/cancel, and event filter forms, and
    reset the state on `pageshow`. No request or field behavior was changed.
- In `templates/base.html`: loaded `static/js/forms.js` with `defer`.
- In `templates/accounts/_field.html`, `templates/events/_form_field.html`,
  and `templates/events/event_form.html`: added ids to error lists and help
  text so they can be linked to controls. Field names, widget output, form
  methods, CSRF tokens, and Persian messages were not changed.
- In `static/css/base.css`: appended a Phase 5 block using the existing design
  tokens for form label and required marker spacing, consistent control sizes
  and borders, custom select arrow, checkbox and radio styles, focus, hover,
  disabled, and invalid states, help text and error presentation, submit
  loading spinner, and a narrower desktop form width. Restyled the existing
  Jalali picker (header controls, weekdays, day grid, selected and today
  states, footer actions) with responsive touch sizes at small widths. Existing
  Phase 1–4 rules were not removed. The `django-jalali-suite` package and its
  JavaScript and CSS files were not modified.
- In `events/tests.py`: fixed the `event_payload(..., as_form=True)` helper to
  use Tehran local time (`timezone.localtime`) for the Jalali time inputs. The
  helper previously paired the Tehran Jalali date with the UTC time, so five
  tests failed after Tehran midnight. No assertion or business rule was
  changed.
- No models, migrations, views, services, forms, URLs, or business rules were
  changed. No new dependency or calendar library was added.
- Verification: `python manage.py check` found no issues;
  `makemigrations --check --dry-run` reported no changes; all 177 tests passed;
  `git diff --check` found no whitespace errors. Chromium checks at 320, 360,
  390, 414, 768, 1024, 1280, and 1440 pixels found zero page-level horizontal
  overflow, zero console errors, and zero failed requests on home, event list,
  event detail, login, signup, my events, organizer dashboard, create, edit,
  and participants pages. Jalali picker open/position, month and year
  navigation, keyboard navigation, day selection, selected-day styling, clear,
  and today actions worked at 320, 390, and 1280 pixels. Login, signup, and
  event form validation errors and success messages, organizer create and edit,
  event filter, student registration and cancellation, and mobile and desktop
  interactions all worked. Temporary test data was removed and the development
  database was restored.

## 25. Phase 6: Django Admin redesign

- User request: on a new branch from the latest `origin/main` after Phase 5
  PR #14 was merged, redesign the existing Django Admin interface to match the
  Campus Events identity: Persian RTL layout, Vazirmatn typography, the navy,
  blue, and white palette, improved sidebar and dashboard, modern tables,
  search, filters, pagination, actions, forms, messages, validation errors,
  login page, and responsive behavior. Keep Django's built-in Admin and all
  model registrations, permissions, role restrictions, search, filters,
  ordering, pagination, bulk actions, and admin workflows. Do not modify
  business logic, models, or public pages, and do not add frontend frameworks
  or planned new features.
- Added `templates/admin/base_site.html` with custom Persian branding, a custom
  header account area, and the Vazirmatn font, which loads `static/css/admin.css`
  after the built-in admin styles and loads `static/js/forms.js` and
  `static/js/admin.js`. All links, the password-change link, the view-site
  link, the logout form, and CSRF tokens match the built-in admin header.
- Added `templates/admin/login.html` with a centered card on the brand gradient,
  preserving the form action, field names, hidden `next`, error rendering,
  password-reset link condition, and CSRF token.
- Added `templates/admin/index.html` with a custom dashboard header, app cards
  built from the existing `app_list` links, and the existing recent-actions
  block. Added `templates/admin/search_form.html` with the same GET fields,
  hidden parameters, result count, help text, and translated labels.
- Added `static/css/admin.css` using the Phase 1 design tokens for the admin
  header, sidebar, breadcrumbs, dashboard cards, tables, search bar, action
  bar, filters, pagination, forms, fieldsets, field errors, submit
  row, messages, selector widget, delete and history pages, login card, and
  Jalali date picker. Rules are scoped to admin pages and loaded after the
  built-in styles so the public site is unchanged.
- Added `static/js/admin.js` for the mobile navigation drawer with a backdrop,
  close button, Escape key, and close-on-navigation behavior. The existing
  Django `nav_sidebar.js` toggle still stores and restores the desktop sidebar
  state.
- Updated `accounts/admin.py` and `accounts/apps.py` / `events/apps.py` for
  Persian app names, the role fieldset title, and the organizer-role action
  description. Permissions, action behavior, model registration, list display,
  filters, read-only fields, and admin rules were not changed.
- Updated `static/js/forms.js` so the stray-click guard only applies on small
  screens, where the centered picker can receive the opening click. This keeps
  the Phase 5 picker behavior and prevents blocking clicks on admin forms.
- No models, migrations, views, services, URLs, or business rules were changed.
  No new dependency or frontend framework was added.
- Verification: `python manage.py check` found no issues;
  `makemigrations --check --dry-run` reported no changes; all 177 tests passed;
  `git diff --check` found no whitespace errors. Chromium checks at 320, 360,
  390, 414, 768, 1024, 1280, and 1440 pixels found zero page-level horizontal
  overflow and zero failed requests on the admin login, dashboard, user list,
  user change, user add, event list, event change, registration list,
  registration change, delete confirmation, group list, history, and password
  change pages. Login (valid and invalid), logout, dashboard and sidebar
  navigation, desktop sidebar toggle, mobile drawer (button, backdrop, Escape,
  link), search, role and status filters, pagination (tested with 100+ rows),
  add/edit/delete user, event edit and validation errors, Jalali picker open,
  selection and positioning, bulk organizer-role action, and student/organizer
  access denial were verified. Temporary test data was removed and the
  development database was restored. Django Admin's built-in
  `RelatedObjectLookups.js` still logs its own `unload` permission-policy notice
  in Chromium; no application or redesign script errors were seen.
- Follow-up localization pass completed all remaining user-facing English
  text found in Django Admin:
  - Added Persian-only project catalogs `locale/fa/LC_MESSAGES/django.po` and
    `djangojs.po` (with compiled `.mo` files) and `LOCALE_PATHS` in
    `config/settings.py`. These fill missing or empty Django 5.2 Persian
    admin/auth strings (empty changelist and add forms, reset/set password
    labels, raw/usable password help and validation errors including the
    plural short-password message, LDAP-free login help, hold-down override)
    and admin JavaScript selector labels, buttons, footer text, plurals, and
    calendar strings. Two admin action confirmation messages that mixed
    English `OK`, `Save`, and `Go` into Persian text were also overridden. No
    English locale or language-switching infrastructure was added.
  - In `accounts/admin.py`, translated the permission labels in the user and
    group multi-select widgets, added a Persian admin password-change help
    text/warning variant that removes the English "If disabled..." warning,
    used list-display boolean status columns with the same icons and Persian
    alt text, and re-registered the built-in `Group` admin with translated
    permission labels. No model, stored permission, or authorization rule was
    changed.
  - In `events/admin.py`, empty registration date columns now show `-`
    instead of the English word `None`.
  - Added `templates/404.html`, a Persian RTL 404 page for unknown URLs when
    `DEBUG` is off. With `DEBUG=True`, Django's technical debug 404 page is
    still shown in English; that is a developer debug page, not production
    admin UI.
  - Browser and catalog audit covered login errors and non-staff redirect,
    dashboard and recent actions, all changelists and add/change forms,
    success messages and validation errors for users, groups, events, and
    registrations, password change (usable and unusable passwords), delete
    confirmations including protected objects, bulk actions with and without
    a selection, history, select-filter widgets, admin 404, JavaScript
    catalog strings, and server-side catalog strings. Remaining Latin text in
    rendered admin pages was limited to user data (usernames, emails, event
    titles, role values), masked password hashes, and technical
    identifiers/placeholders such as `pbkdf2_sha256` and format tokens; those
    are data or technical values, not translatable UI labels.
  - Rechecked all eight viewport widths after these changes: 320, 360, 390,
    414, 768, 1024, 1280, and 1440 pixels had zero page-level horizontal
    overflow, zero console errors, and zero failed requests on the admin
    login, dashboard, user list/change/add, event list/change, registration
    list, and delete confirmation pages.

## 26. Demo data and submission documentation

- User request: on a new branch from the latest `origin/main`, add a repeatable
  Django management command `seed_demo_data` that creates one demo Student,
  one demo Organizer, and one demo Admin/superuser, plus sample events covering
  different categories and registration states (confirmed registrations and a
  waiting list), respecting business rules R1-R7. Document demo credentials and
  workflows in README.md, add a Freebuff AI-assistance section, and append this
  entry to PROMPTS.md. Add automated tests for the command. Run checks and the
  full suite; commit and push without creating a PR.
- Added `events/management/__init__.py`, `events/management/commands/__init__.py`,
  and `events/management/commands/seed_demo_data.py`. The command uses the
  existing `User` role mechanisms and `events.services` functions, is
  idempotent, and does not overwrite passwords or modify existing users.
- Added `tests/test_demo_data.py` with 6 tests covering role assignment,
  password validity, sample data, waitlist, cancelled event, idempotency, and
  password safety.
- Updated `README.md` with the demo data command, credentials, login and test
  workflow steps, a production warning, an AI assistance section, and updated
  test counts (183 total).
- Verification: `python manage.py check` found no issues;
  `makemigrations --check --dry-run` reported no changes; all 183 tests passed.

## 27. Render deployment configuration

- User request: on a new branch from the latest `origin/main`, prepare the Campus
  Events Django project for production deployment on Render. Configure PostgreSQL
  via `DATABASE_URL`, WhiteNoise for static files, secure production settings,
  keep local SQLite development working, add a Render build script and
  `render.yaml` Blueprint, run migrations and collectstatic during build, use
  Gunicorn with the existing `config.wsgi` application, document manual
  `seed_demo_data` usage, and update README and PROMPTS. Do not create demo
  accounts during deployment and do not expose demo credentials as production
  credentials.

- Changes:
  - `requirements.txt`: added `dj-database-url`, `whitenoise`, `gunicorn`,
    and `psycopg2-binary`.
  - `config/settings.py`: database selected from `DATABASE_URL` (PostgreSQL in
    production, SQLite locally); WhiteNoise middleware and manifest static
    storage in production; secure HTTPS/HSTS/cookie settings for Render.
  - `build.sh`: installs dependencies, runs `collectstatic`, runs migrations.
  - `render.yaml`: web service and managed PostgreSQL Blueprint.
  - `.env.example` and `README.md`: documented `DATABASE_URL` and Render
    deployment steps, manual `seed_demo_data`, and the production warning.
  - `PROMPTS.md`: appended this entry.

- Verification: Django system check, migration check, and full test suite run
  before commit; local SQLite development confirmed working.
