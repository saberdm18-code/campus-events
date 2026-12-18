# Architecture — Campus Events

## 1. Pattern

The professor prefers MVC. Django uses MVT. The professor's document allows a
framework's own architecture when it is documented, so this project uses MVT and
records the exact mapping.

| MVC | Django | File | Job |
| --- | --- | --- | --- |
| Model | Model | `accounts/models.py`, `events/models.py` | Data, fields, database constraints |
| Controller | View (Django) | `*/views.py` | Take the request, call a service, choose a template |
| View | Template (Django) | `templates/` | Display only |
| Routing | URLconf | `config/urls.py`, `*/urls.py` | Map URL to view; no MVC counterpart |

The names cross over. Django's **View** does the job of MVC's **Controller**, and
Django's **Template** does the job of MVC's **View**. The Model is the same in both.

## 2. Layers

```
request → urls.py → views.py → services.py → models.py → database
                                       ↓
                           templates/ (display only)
```

- `events/services.py` is the only place for rules R1-R7. It also owns the
  server-side event schedule validation and the Iran-time calculation.
- Views authenticate the user, check ownership through services, call a service,
  and render a template.
- Forms collect input. They use Jalali date widgets and a native time input, and
  call services from the views. Business rules stay out of forms and models.
- Templates never compute seats, waiting positions, or permissions. Services
  prepare the values they display.
- The model layer has data, fields, and database constraints only. No migration
  is needed for the Jalali calendar or the datetime validation changes.

## 3. Applications

| App or area | Content |
| --- | --- |
| `accounts` | Custom `User` (three roles), sign up, login, logout, user admin, tests |
| `events` | `Event`, `Registration`, forms, views, `services.py`, URLs, admin, tests |
| `config` | Environment-based settings, root URLs, WSGI, ASGI |
| `jalali_suite` | Third-party `django-jalali-suite` app for Jalali forms, widgets, admin, templates, and static files |
| `templates` | Persian RTL templates for accounts, events, and the home page |
| `static` | Project CSS in `static/css/base.css` and `static/css/admin.css`; JavaScript in `static/js/` |
| `tests` | Model, service, and concurrency tests |

The admin panel is Django's built-in admin. The project customizes the user admin
and adds Jalali widgets to the event and registration admin. No separate custom
admin panel is needed.

## 4. Data model

| Model | Fields | Constraints |
| --- | --- | --- |
| `User` | username, email, password, `role` | email unique; `role="admin"` implies `is_staff` and `is_superuser`; role in the three allowed values |
| `Event` | title, description, category, start_at, end_at, location, capacity, `confirmed_count`, status, organizer | `end_at > start_at`; capacity at least 1; category and status valid; confirmed count not negative |
| `Registration` | event, student, status, created_at, cancelled_at | partial unique on (event, student) for active statuses; status valid; cancelled time only when cancelled |

`Event.category`: workshop (کارگاه), seminar (سخنرانی), competition (مسابقه),
trip (بازدید), other (سایر).
`Event.status`: published (منتشرشده), cancelled (لغوشده).
`Registration.status`: confirmed (تأییدشده), waitlisted (لیست انتظار),
cancelled (لغوشده).

`start_at`, `end_at`, `created_at`, and `cancelled_at` are standard Django aware
datetimes. `USE_TZ = True`, so the database stores UTC and Django renders values in
the configured time zone, `Asia/Tehran`. The model constraint `event_end_after_start`
also protects the data, but the organizer forms get earlier validation and Persian
messages from the service layer.

`confirmed_count` is a cache of the number of confirmed registrations. Only services
write it. A test asserts it always equals the real count.

## 5. Roles and admin access

- Every user has exactly one role. Default is `student`. Signup always creates a
  student, even if the request sends another role.
- `User.save()` sets `is_staff` and `is_superuser` from `role == "admin"`.
  Django Admin requires only `is_staff`, so the admin role opens `/admin/` by itself.
- Organizers do not need staff access; they use the public pages.
- An admin gives the organizer role in the user list (`list_editable = ("role",)`) or
  with the bulk action "Give organizer role". The action skips the current admin.
- A role change applies on the user's next request; no re-login needed.
- An admin cannot change their own role, to avoid losing panel access.

### How a role change stays in sync with the flags

`User.save()` sets `is_staff` and `is_superuser` from `role`. Three rules keep
the columns together:

1. `User.set_role(role)` is the normal way to change a role. It saves `role`
   and rewrites both flags in the same statement set.
2. `save(update_fields=["role"])` also works: `save()` adds `is_staff` and
   `is_superuser` to the field list before it writes.
3. `User.objects.filter(...).update(role=...)` raises `ValueError`, because that
   path writes the role without the flags. Other fields can still be updated
   this way.

Known limits: raw SQL and `bulk_update()` bypass all three rules. Use the admin
panel, `set_role()` or `save()` instead. The database check constraint
`user_role_valid` rejects a role outside the three values. `create_superuser()`
sets the role to `admin` by default.

## 6. Cancelling a registration, history, and rule R4

- Cancel means `status="cancelled"`, plus `cancelled_at`. The row is kept, never deleted.
- Active statuses are `confirmed` and `waitlisted`.
- The partial unique constraint counts only active rows, so:
  - a student has at most one active registration per event (R4), and
  - after cancelling, the student can register again; a new active row is created while
    the cancelled row stays as history.
- Waiting position comes from `created_at` of active waiting rows only, with primary key
  as a tie-breaker. Cancelled rows never take a position.
- Students cancel only before the event starts and only if the event is not cancelled (R5, R7).
- "My Events" shows active rows plus rows whose event was cancelled by the organizer.
  Rows the student cancelled stay in the database for history and are not shown by default.

## 7. Database and concurrency

SQLite has no `SELECT ... FOR UPDATE`. Django's documentation states that
`select_for_update()` has **no effect** on SQLite and raises no error:
<https://docs.djangoproject.com/en/5.2/ref/databases/#queryset-select-for-update-not-supported>

Therefore row locks cannot make a read-check-write safe on SQLite. The project uses
statement-level correctness instead:

1. **Take a seat** — one conditional statement inside `transaction.atomic()`:

   ```python
   updated = Event.objects.filter(
       pk=event.pk, confirmed_count__lt=F("capacity")
   ).update(confirmed_count=F("confirmed_count") + 1)
   ```

   `updated == 0` means the event is full, so the student goes to the waiting list (R1, R2).

2. **Prevent duplicates** — the partial unique constraint rejects a second active row (R4).
   An `IntegrityError` becomes a domain error.

3. **Promote the first waiting person after a cancel (R3)** — take one free seat with a
   conditional `UPDATE`, then promote one specific row with a conditional `UPDATE`:

   ```python
   took = Event.objects.filter(
       pk=event.pk, confirmed_count__lt=F("capacity")
   ).update(confirmed_count=F("confirmed_count") + 1) == 1
   promoted = Registration.objects.filter(
       pk=first_waiting.pk, status=Registration.WAITLISTED
   ).update(status=Registration.CONFIRMED) == 1
   ```

   If `took` is false, there is no free seat, so nobody is promoted. If `promoted == 0`,
   another request took that row; the seat goes back and the loop tries the next waiting
   row. The count can never pass capacity, even if the counter was already wrong.

4. **Reduce capacity (R6)** — the new capacity is written with a conditional `UPDATE`:

   ```python
   Event.objects.filter(
       pk=event.pk, confirmed_count__lte=new_capacity
   ).update(capacity=new_capacity)
   ```

   Zero rows means a registration took a seat at the same time, so the service raises
   `CAPACITY_TOO_SMALL` and rolls the edit back.

5. **Check the counter before a cancel** — when a confirmed registration is cancelled,
   the decrement only matches when `confirmed_count > 0`. Zero rows means the counter and
   the rows disagree. The service then raises an error and rolls the cancel back,
   instead of hiding the mismatch.

SQLite runs one write statement at a time and serialises writers, so these single
statements are safe. On PostgreSQL the same code is safe, and `select_for_update()` can
be added later for stronger locking without changing the rules.

SQLite can answer a second writer with "database is locked". That is a lock, not a
broken rule: the transaction rolls back and the caller can retry. The concurrency tests
in `tests/test_concurrency.py` retry on that error and check the invariant at the end.

Known limit: this is test-safe for one process and correct at statement level. A load
test with many parallel writers is out of scope for the course.

A higher capacity does not promote waiting students by itself.
R3 promotes only when a confirmed registration is cancelled. When an organizer raises
the capacity, the new seats go to the next students who register.

## 8. Services

All business rules live in `events/services.py`. Views call these functions and never
touch these decisions themselves.

| Function | Rules | Raises |
| --- | --- | --- |
| `register_for_event(student, event, *, now=None)` | role check, R1, R2, R4, R5 | not a student, event started, event cancelled, duplicate registration |
| `cancel_registration(student, event, *, now=None)` | R3, R5 | event cancelled, event started, no active registration, state changed, counter mismatch |
| `create_event(organizer, *, title, start_at, end_at, location, capacity, category=..., description=..., now=None)` | future start, end after start, capacity check | start not in the future (field `start_at`), end not after start (field `end_at`), capacity below 1 |
| `update_event(organizer, event, *, title=None, description=None, category=None, start_at=None, end_at=None, location=None, capacity=None, now=None)` | R6, ownership, schedule validation | not the owner, started event schedule change (field `start_at`), start not in the future (field `start_at`), end not after start (field `end_at`), capacity below 1, capacity below confirmed |
| `cancel_event(organizer, event, *, now=None)` | R7, ownership | not the owner, event started, already cancelled |
| `public_events(*, search="", category=None)` | R7 | returns published events, with title/description/location search and category filter, ordered by start time |
| `public_event(event_id)` | R7 | returns one published event or raises `DoesNotExist` |
| `student_events(student)` | R7 | returns rows for "My Events": active registrations plus rows whose event was cancelled |
| `organizer_events(organizer)` | — | returns the organizer's events with waitlisted counts |
| `organizer_event(organizer, event_id)` | ownership | returns one owned event or raises a domain error |
| `event_participants(organizer, event)` | ownership | returns registrations for an owned event |
| `event_seat_state(event, student, *, now=None)` | display data | returns a `SeatState` dataclass |

`SeatState` fields: `event`, `capacity`, `confirmed`, `remaining`, `is_full`,
`registration_status`, `waiting_position`, `can_register`, `can_cancel`.
Templates only display these values.

The optional `now` argument is for tests and for one consistent time inside a call.

The role check sits at the top of `register_for_event`: only users with role
`student` can register. Organizers and admins get a `ValidationError`.

### Service errors and form fields

Domain errors are raised as `django.core.exceptions.ValidationError` with a Persian
message. The message texts are module constants (for example `PAST_START`,
`END_BEFORE_START`, `CAPACITY_TOO_SMALL`) so tests can check the exact text.

Schedule errors use a dictionary keyed by the form field:

- `{"start_at": PAST_START}` when a start time is not in the future.
- `{"end_at": END_BEFORE_START}` when the end time is not after the start time.
- `{"start_at": EVENT_STARTED}` when the schedule of a started event is changed.

In `events/views.py`, `_add_service_errors(form, exc)` reads `exc.message_dict`.
For each key, if the key is a field in the form, the message is added to that field
with `form.add_error(field, message)`. Otherwise it is added as a form-level error.
Simple `ValidationError` messages without a dictionary also become form-level errors.
This is why the create and edit pages show date and time errors next to the related
input.

For registration and cancellation endpoints, views catch `ValidationError`, put each
message in Django's messages framework, and redirect. They do not attach those errors
to a form.

## 9. Server-side date and time validation

Time handling uses the server clock, not an external service. `time.ir` has no stable
official documented API, so the project does not depend on it. The service module sets
`IRAN_TIME_ZONE = ZoneInfo("Asia/Tehran")` and `_iran_now(now=None)` converts
`now or timezone.now()` to that zone with `timezone.localtime`. Deployments must keep
the server clock accurate with NTP.

Helper functions:

- `_check_future_start(start_at, now)` raises `{"start_at": PAST_START}` when
  `start_at <= now`. A start exactly at the current time is rejected.
- `_check_end_after_start(start_at, end_at)` raises `{"end_at": END_BEFORE_START}`
  when `end_at <= start_at`. Equal start and end times are rejected.
- `_check_capacity(capacity)` raises `CAPACITY_BELOW_ONE` when capacity is less than 1.

`PAST_START` is this exact Persian message:

> زمان شروع رویداد گذشته است؛ لطفاً تاریخ و ساعت معتبر و آینده‌ای انتخاب کنید.

`END_BEFORE_START` is «زمان پایان باید بعد از زمان شروع باشد.»

### `create_event`

1. Check that `start_at` is after the current time in Iran.
2. Check that `end_at` is after `start_at`.
3. Check that capacity is at least 1.
4. Create and return the event with status `published`.

### `update_event`

1. Load the event and check ownership.
2. Build the new start and end values. A value passed as `None` keeps the existing value.
3. Treat the schedule as changed when a passed `start_at` differs from the stored
   `start_at`, or a passed `end_at` differs from the stored `end_at`.
4. If the schedule changed:
   - If the event has already started, raise `{"start_at": EVENT_STARTED}`. A started
     event cannot move to another schedule or to the past.
   - Otherwise check that the new start is in the future in Iran time.
   - Check that the new end is after the new start.
5. If capacity is passed, check that it is at least 1, then write it with the
   conditional update for R6. If confirmed registrations already exceed the new
   capacity, raise `CAPACITY_TOO_SMALL` and roll back.
6. Save the other changed fields.

A started event can still receive non-schedule edits such as title, description,
category, location, or capacity (capacity is still subject to R6). The service checks
the schedule only when the posted start or end value differs from the stored value.

The organizer form always posts both split date/time fields. The HTML time input
submits `HH:MM` without seconds, so each posted time has zero seconds. This matches
events created through the form. If an event was created outside the form with a
non-zero second value (for example in Django Admin or through a direct service call),
the posted time differs from the stored time even when the user changes only another
field. The service then treats the edit as a schedule change. A future event accepts
the edit and clears the seconds; a started event rejects the edit with `EVENT_STARTED`.
Create events through the organizer form, or with zero seconds in direct service calls,
to avoid this difference.

Django Admin uses its own model form and does not call `create_event` or
`update_event`. Service validation applies to the organizer website views, the
service functions themselves, and their automated tests.

## 10. Jalali calendar integration

The project uses `django-jalali-suite==4.2.0`. It is listed in `INSTALLED_APPS` as
`jalali_suite`.

### Event form widgets

`events/forms.py` defines:

- `NativeTimeInput(JalaliTimeWidget)`: sets `input_type = "time"`, removes the
  `data-digits` attribute so the browser receives ASCII digits, and formats time values
  as `HH:MM`.
- `JalaliDateNativeTimeWidget(JalaliSplitDateTimeWidget)`: keeps the Jalali date picker
  and sets `time_widget_class = NativeTimeInput`.
- `PersianSplitJalaliDateTimeField(SplitJalaliDateTimeField)`: uses
  `JalaliDateNativeTimeWidget` and sets the date subfield's invalid-date message to
  `INVALID_JALALI_DATE` in Persian.
- `EventForm`: uses `PersianSplitJalaliDateTimeField` for `start_at` and `end_at`.

The rendered date input has `data-jalali-datepicker="true"`. The rendered time input is
`<input type="time">` with no `data-digits` attribute. The form is a split field with
one label for the combined date and time field. The label appears before the two inputs
and has no `for` attribute that links it to either input. The template includes
`{{ form.media }}` in `extra_head`, which loads the date picker CSS and JavaScript.

The time control is the browser's native time picker. There is no custom JavaScript
time widget. Its icon and appearance vary by browser. The form also has `novalidate`,
so browser validation does not replace server-side validation.

### Admin widgets

`EventAdmin` and `RegistrationAdmin` extend `JalaliDateModelAdmin` and set
`jalali_widgets_for_gregorian_fields = True`. Their date and datetime fields use the
package's Jalali split widgets. `EventAdmin.formfield_for_dbfield` also applies
`INVALID_JALALI_DATE` to the date part of each split field. This covers event start/end
and registration created/cancelled times. The admin time field is the package's widget,
not `NativeTimeInput`.

### Template display

Templates load `jalali_suite` and use the `|jalali` filter for display. This is used on
the event list, event detail, organizer dashboard, My Events, and participants pages.
The data in the database and service layer stays Gregorian.

## 11. Static files and dependencies

`config/settings.py` sets:

- `STATIC_URL = "static/"`
- `STATICFILES_DIRS = [BASE_DIR / "static"]`
- `STATIC_ROOT = BASE_DIR / "staticfiles"`
- `LANGUAGE_CODE = "fa-ir"`
- `TIME_ZONE = "Asia/Tehran"`
- `USE_I18N = True`
- `USE_TZ = True`

Project CSS lives in `static/css/base.css` and `static/css/admin.css`. JavaScript lives in
`static/js/`. `django-jalali-suite` supplies its own
Vazirmatn font CSS, date picker CSS, and date picker JavaScript. `collectstatic` copies
both project and package assets to `staticfiles/`. That directory and `db.sqlite3` are
ignored by Git and must be generated in each environment.

Dependencies in `requirements.txt`:

| Package | Version | Use |
| --- | --- | --- |
| Django | 5.2.20 | Web framework, ORM, forms, templates, admin, test runner |
| django-jalali-suite | 4.2.0 | Jalali date fields, widgets, admin integration, template filter, static assets |

No other Python packages are required.

## 12. Implemented user-facing features and routes

| Area | Route | Access | Behaviour |
| --- | --- | --- | --- |
| Home | `/` | Public | Persian landing page with a link to the event list |
| Signup | `/accounts/signup/` | Public | Creates a student account and logs the user in |
| Login | `/accounts/login/` | Public | Django login view; redirects to home by default |
| Logout | `/accounts/logout/` | Authenticated | Django logout view; redirects to home |
| Event list | `/events/` | Public | Published events, search in title/description/location, category filter, remaining seats, Jalali start time |
| Event detail | `/events/<pk>/` | Public | Event information, Jalali start and end, seat counts, status messages, registration or cancellation controls for students |
| Register | `/events/<pk>/register/` | Student, POST | Creates a confirmed registration or a waiting-list entry |
| Cancel registration | `/events/<pk>/cancel/` | Student, POST | Cancels the student's active registration and promotes the first waiting student when a seat opens |
| My Events | `/my-events/` | Student | Active registrations plus events cancelled by the organizer, with status and waiting-list position |
| Organizer dashboard | `/organizer/dashboard/` | Organizer | Own events, start time, status, capacity, confirmed count, waiting count, actions |
| Create event | `/organizer/events/create/` | Organizer | Event form with Jalali date and native time inputs |
| Edit event | `/organizer/events/<pk>/edit/` | Organizer, owner | Edits own event with the schedule validation |
| Cancel event | `/organizer/events/<pk>/cancel/` | Organizer, owner, POST | Cancels an event before it starts |
| Participants | `/organizer/events/<pk>/participants/` | Organizer, owner | Registrations for the event with student, status, and Jalali registration time |
| Admin | `/admin/` | Staff/admin | Manage users, roles, events, and registrations with Jalali date fields |

Access control in views:

- `organizer_required` requires login and the organizer role; otherwise it redirects or
  returns 403.
- `student_required` requires login and the student role; otherwise it redirects or
  returns 403.
- Ownership errors from services return 403 on organizer pages. Missing events return
  404. Non-owner access to edit, cancel, participants, or event management is blocked.
- State-changing student and organizer actions accept POST only where required.

The interface text is Persian and the base template sets `lang="fa"` and `dir="rtl"`.
The layout is responsive on mobile and desktop and uses a custom CSS file with a mobile
breakpoint for navigation and page width.

UI palette:

- Primary: `#173F35`
- Accent: `#D5A85B`
- Background: `#F7F5EF`
- Cards: `#FFFFFF`
- Text: `#252B29`

## 13. Automated tests

Tests use Django's built-in test runner and SQLite. Run them with:

```bash
python manage.py test
```

There are 177 tests:

| File | Tests | What it covers |
| --- | ---: | --- |
| `accounts/tests.py` | 8 | Signup, fixed student role, duplicate username/email, login, logout, admin link visibility |
| `events/tests.py` | 65 | Admin registration/access, organizer permissions and event management, public list/search/filter/detail, registration and cancellation, My Events, Jalali conversion and widgets, admin Jalali field, public Jalali display, server-side schedule validation, and field-level error display |
| `tests/test_models.py` | 51 | User role defaults and flag sync, email uniqueness, model ordering, cascade/protect behaviour, and raw SQL tests for the nine database constraints |
| `tests/test_services.py` | 47 | Rules R1-R7 through the service layer, role checks, capacity, waiting list, promotion, ownership, seat state, and schedule checks |
| `tests/test_concurrency.py` | 6 | Concurrent registration, cancellation, promotion, and capacity races using `TransactionTestCase` and threads, with retry on SQLite lock errors |

Business-rule tests call services, not views. View tests cover integration, permissions,
rendering, Jalali fields, and error placement.

The Jalali test class also checks that Arabic and Persian digits are normalized, invalid
Jalali dates are rejected with the Persian message, the time input has `type="time"`
and an ASCII value, and the admin event form uses the split Jalali field.

The schedule validation tests cover yesterday, today with a past hour, today with a
future hour, a future date, end before start, edit to a past start, edit to an end
before start, started-event schedule rejection, started-event non-schedule edit, Tehran
midnight behavior, and error display next to the start field on create and edit.

Other checks:

```bash
python manage.py check
python manage.py makemigrations --check --dry-run
```

No model change is expected from these features, so the migration check reports no
changes.

## 14. GitHub Actions

`.github/workflows/tests.yml` defines the `Tests` workflow.

- Triggers: every push to any branch (`**`) and every pull request that targets `main`.
- Permissions: `contents: read`.
- One job: `test`, on `ubuntu-latest`.
- Environment for the job:
  - `DJANGO_ENV=development`
  - `DJANGO_SECRET_KEY=ci-only-not-a-real-secret-key`
  - `DJANGO_DEBUG=0`
  - `DJANGO_ALLOWED_HOSTS=localhost,127.0.0.1`
- Steps:
  1. Check out the repository with `actions/checkout@v4`.
  2. Set up Python 3.12 with `actions/setup-python@v5` and pip caching based on
     `requirements.txt`.
  3. Upgrade pip and install `requirements.txt`.
  4. Run `python manage.py check`.
  5. Run `python manage.py makemigrations --check --dry-run`.
  6. Run `python manage.py test`.

The workflow does not run `collectstatic`; tests use the test database and Django test
client without a deployed static server. The final local verification ran 177 tests
successfully. The latest `main` merge commit is `d047c59` (pull request #15).

## 15. Technology

| Item | Choice | Reason |
| --- | --- | --- |
| Python | 3.12 | CI setup and local target |
| Django | 5.2.20 | Long-term support release |
| Database | SQLite | Allowed by the professor's document and sufficient for this project |
| Jalali calendar | `django-jalali-suite==4.2.0` | Jalali form fields, widgets, admin support, and template filter |
| UI | Django templates, custom CSS, responsive RTL Persian layout | No build step |
| Time basis | Server clock with `ZoneInfo("Asia/Tehran")` | No stable official `time.ir` API |
| Tests | Django test runner | Built in, no extra dependency |
| CI | GitHub Actions | Runs checks and tests on every push and pull request to `main` |
