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

3. **Promote the first waiting person after a cancel (R3)** — update one specific row:

   ```python
   promoted = Registration.objects.filter(
       pk=first_waiting.pk, status=Registration.WAITLISTED
   ).update(status=Registration.CONFIRMED)
   ```

   If `promoted == 0`, another request took that row; try the next waiting row.

4. **Reduce capacity (R6)** — reject a new capacity below `confirmed_count`.

SQLite runs one write statement at a time and serialises writers, so these single
statements are safe. On PostgreSQL the same code is safe, and `select_for_update()` can
be added later for stronger locking without changing the rules.

Known limit: this is test-safe for one process and correct at statement level. A load
test with many parallel writers is out of scope for the course.

## 8. Services

| Function | Rules | Raises |
| --- | --- | --- |
| `register_for_event(student, event)` | R1, R2, R4, R5 | event started, event cancelled, duplicate |
| `cancel_registration(student, event)` | R3, R5 | no active registration, event started |
| `create_event(organizer, ...)` | — | end before start |
| `update_event(organizer, event, ...)` | R6 | capacity below confirmed, not the owner |
| `cancel_event(organizer, event)` | R7 | not the owner, event started |
| `event_seat_state(event, student)` | — | returns seat count and the user's status with waiting position |

Domain errors are raised as `django.core.exceptions.ValidationError` with a Persian
message, so forms can show them and views can redirect safely.

## 9. Technology

| Item | Choice | Reason |
| --- | --- | --- |
| Python | 3.12 | Available in the workspace |
| Django | 5.2 LTS | Long support, stable |
| Database | SQLite | Allowed by the professor's document |
| UI | Django templates, custom CSS, responsive, RTL | No build step |
| Tests | Django test runner | Built in, no extra dependency |
