# Administrator simplification and public registration

## Changes

- Administrator navigation is now Dashboard, All Tickets, Categories, Reports, Activity Logs, Settings, and Help & Support. There is no expandable ticket menu or administrator Submit Ticket link. Create Ticket remains on All Tickets.
- Normal users have Dashboard, Submit Ticket, My Tickets, Ticket History, Notifications, and Help & Support. Technician account records and assigned-ticket permissions remain intact.
- Removed `/admin/users`, `/admin/users/new`, and `/admin/users/<id>/edit` and their templates. They return 404. No accounts, tickets or assignments were deleted.
- Existing local data inspection found exactly one administrator and one technician. Additional administrators are rejected transactionally, including when the existing administrator is inactive. The initializer reports multiple administrators if legacy data contains them, without deleting accounts.
- Added public Student/Staff registration. Both types are always active `requester` accounts, regardless of submitted role/activation values. Registration validates required fields, email, ID format, password strength and confirmation. Names and safe non-password input survive errors; password values are never rendered back.
- Email and normalized identification uniqueness use deterministic index documents inside the same transaction as the account. Existing user-field queries also detect matching legacy records without an index. `identification_index` is the only new collection; no destructive migration is required.
- Registration is CSRF-protected and limited to five POST attempts per hour per worker/IP. Successful registration redirects to sign-in and requires no approval. `REGISTRATION_EMAIL_DOMAINS` optionally restricts exact email domains; it does not verify institutional identity.
- All ticket statuses remain available. A separate visible Active/Archived selector replaces the tucked-away archive checkbox. Cursor pagination continues to preserve filters.

## Ticket action menu diagnosis and fix

Source inspection found the dropdown nested inside Bootstrap's `.table-responsive` scrolling wrapper. That overflow boundary can clip the menu; increasing its z-index inside the table cannot escape it. The application already loads exactly one Bootstrap 5.3.3 bundle, including Popper. The previous button lacked an explicit type, and actions were limited to View Details and Manage Ticket. Browser access was unavailable, so CDN delivery, browser-console state and the precise user-visible failure could not be independently observed.

The shared table now includes `ticket_actions.html`. A small vanilla-JavaScript controller temporarily moves the open menu under `document.body` and positions it fixed to the button. This removes the clipping ancestor while retaining horizontal table scrolling. Ticket menus intentionally use their own `data-ticket-menu` attribute instead of competing with Bootstrap's delegated dropdown handler, and remain independent of Bootstrap JavaScript/CDN availability. Other navigation dropdowns continue using the one Bootstrap bundle.

Placement is right-aligned and clamped within viewport margins, opens upward when needed, and scrolls internally if the viewport is short. Opening another menu, clicking outside, leaving the menu by keyboard, or scrolling the surrounding page closes it. Escape closes it and restores button focus; arrow/Home/End keys move through actions. Each button has type=button, a unique control ID and expanded state.

View Details, Assign Technician, Change Priority and Update Status link to real permitted forms/anchors. Archive Ticket is available only for completed unarchived tickets and submits a versioned CSRF-protected POST after confirmation. Every mutation continues through the existing backend permission and lifecycle checks. Archived tickets offer View Details only.

## Operator commands

From the configured project environment:

```powershell
.venv310\Scripts\python.exe -m flask --app app init-admin
.venv310\Scripts\python.exe -m flask --app app create-technician
```

The first is for initial setup only and refuses additional administrators. The second prompts for technician email, name, department, and a hidden confirmed strong password. Existing administrators use My Profile and Change Password. Students/staff use `/register`. No privileged credentials are hardcoded or exposed in templates.

## Executed checks

`python -m unittest discover -s tests -v`: **26 tests passed in 52.834 seconds**, Python 3.10.20. Coverage includes public registration, immediate login, Student/Staff mapping, rejected browser privilege escalation, duplicate email/ID checks including a concurrent signup race, validation/password non-reflection, configurable domains, CSRF/rate limits, singleton admin including inactive records, technician provisioning, removed routes, sidebar content, form anchors, archive POST/filter behavior and the existing ticket/security/upload tests.

Live HTTP checks on the restarted local server returned 200 for `/login`, `/register`, and `/static/js/main.js`. Route-map inspection found no administrative user-management routes.

Browser access host unavailable: visual menu opening/clipping, console errors, desktop/mobile rendering and keyboard interaction remain manual checks. Live GCP connectivity and index behavior were not tested; existing adapters and private attachment authorization remain unchanged and offline SDK tests pass. Existing Python 3.10 support warnings and per-worker rate-limit limitations still apply. No new infrastructure or paid services were introduced; this does not guarantee zero cloud charges.

## Changed files

- Backend/configuration: `app.py`, `config.py`, `.env.example`, `routes/auth.py`, `routes/admin.py`, `services/user_service.py`.
- Templates: `auth/login.html`, new `auth/register.html`, `components/sidebar.html`, `components/filters.html`, `components/ticket_table.html`, new `components/ticket_actions.html`, `tickets/detail.html`, `dashboard.html`, `help.html`.
- Removed: `templates/admin/users.html`, `templates/admin/user_edit.html`.
- Frontend: `static/js/main.js`, `static/css/style.css`.
- Tests: `tests/test_system.py`, new `tests/test_registration.py`.
- Documentation: `README.md`, `docs/DEPLOYMENT.md`, `docs/ARCHITECTURE.md`, `docs/TESTING.md`, `docs/FILES.md`, `docs/VALIDATION.md`, this file.
