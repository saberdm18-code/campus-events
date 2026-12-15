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

- `events/services.py` is the only place for rules R1–R7.
- Views authenticate the user, check ownership, call a service, and render a template.
- Templates never compute seats, waiting positions or permissions.

## 3. Applications

| App | Content |
| --- | --- |
| `accounts` | Custom `User` (three roles), sign up, login, logout, admin configuration |
| `events` | `Event`, `Registration`, forms, views, `services.py` |
| `config` | Settings, root URLs, WSGI |

The admin panel is Django's built-in admin. No custom panel is needed.

## 4. Data model

| Model | Fields | Constraints |
| --- | --- | --- |
| `User` | username, email, password, `role` | email unique; `role="admin"` implies `is_staff` and `is_superuser` |
| `Event` | title, description, category, start_at, end_at, location, capacity, `confirmed_count`, status, organizer | `end_at > start_at`; `capacity >= 1` |
| `Registration` | event, student, status, created_at, cancelled_at | partial unique on (event, student) for active statuses |

`Event.category`: Workshop, Seminar, Competition, Trip, Other (fixed choices).
`Event.status`: published, cancelled.
`Registration.status`: confirmed, waitlisted, cancelled.

`confirmed_count` is a cache of the number of confirmed registrations. Only services
write it. A test asserts it always equals the real count.

## 5. Roles and admin access

- Every user has exactly one role. Default is `student`.
- `User.save()` sets `is_staff` and `is_superuser` from `role == "admin"`.
  Django Admin requires only `is_staff`, so the admin role opens `/admin/` by itself.
- Organizers do not need staff access; they use the public pages.
- An admin gives the organizer role in the user list (`list_editable = ("role",)`) or
  with the bulk action "give organizer role".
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
`user_role_valid` rejects a role outside the three values.

## 6. Cancelling a registration, history, and rule R4

- Cancel means `status="cancelled"`, plus `cancelled_at`. The row is kept, never deleted.
- Active statuses are `confirmed` and `waitlisted`.
- The partial unique constraint counts only active rows, so:
  - a student has at most one active registration per event (R4), and
  - after cancelling, the student can register again; a new active row is created while
    the cancelled row stays as history.
- Waiting position comes from `created_at` of active waiting rows only. Cancelled rows
  never take a position.
- Students cancel only before the event starts and only if the event is not cancelled (R5, R7).
- "My Events" shows active rows by default. Cancelled rows remain in the database for history.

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
| `create_event(organizer, *, title, start_at, end_at, location, capacity, category=..., description=...)` | — | end before start, capacity below 1 |
| `update_event(organizer, event, *, title=None, description=None, category=None, start_at=None, end_at=None, location=None, capacity=None)` | R6, ownership | not the owner, end before start, capacity below 1, capacity below confirmed |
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

Domain errors are raised as `django.core.exceptions.ValidationError` with a Persian
message, so forms can show them and views can redirect safely. The message texts are
module constants (for example `CAPACITY_TOO_SMALL`) so tests can check the exact text.

## 9. Technology

| Item | Choice | Reason |
| --- | --- | --- |
| Python | 3.12 | Available in the workspace |
| Django | 5.2 LTS | Long support, stable |
| Database | SQLite | Allowed by the professor's document |
| UI | Django templates, custom CSS, responsive, RTL | No build step |
| Tests | Django test runner | Built in, no extra dependency |
