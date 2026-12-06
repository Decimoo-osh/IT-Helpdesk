# CampusDesk — IT Helpdesk & Maintenance

A lightweight Flask/Jinja application following the supplied navy-and-blue CampusDesk dashboard reference. It implements administrator-handled ticket workflows, requester self-service, secure sessions, local JSON development storage, and production Firestore/GCS adapters. No frontend build is needed.

## Project structure

```
Helpdesk/
├── backend/                  # Server-side Flask app, routes, services, utils, tests, local instance/
│   ├── app.py                # Application factory (backend.app:app) and CLI commands
│   ├── config.py             # Environment loading from root .env and Config
│   ├── local_store.py        # Local JSON datastore (backend/instance/)
│   ├── requirements.txt      # Python dependencies
│   ├── routes/               # Blueprints: auth, admin, tickets, user
│   ├── services/             # Business logic, Firestore, GCS, notifications
│   ├── utils/                # Decorators, validators, CSRF/rate-limiting, helpers
│   ├── instance/             # Local dev database.json and uploads/ (gitignored)
│   └── tests/                # Automated unittest suite
├── frontend/                 # Server-rendered UI assets
│   ├── templates/            # Jinja2 HTML templates (base, dashboards, tickets, admin, user, components, errors)
│   └── static/               # CSS (style.css), JS (main.js), and images
├── deployment/               # Production VM assets (setup.sh, helpdesk.service, nginx-helpdesk.conf)
├── docs/                     # Architecture, deployment, testing, and validation notes
├── .env.example              # Environment variable template
└── README.md
```

- **Backend (`backend/`)**: Authentication, registration, role-based access control, ticket lifecycle, Firestore & Cloud Storage integration, input validation, security controls, notifications, reports, audit logs, local JSON storage, and automated tests.
- **Frontend (`frontend/`)**: Jinja2 templates, CSS, JavaScript, icons, and responsive UI components served by Flask (`/static`).
- **Deployment (`deployment/`)**: Ubuntu 22.04 LTS setup script (`setup.sh`), Gunicorn systemd unit (`helpdesk.service` using `backend.app:app`), and Nginx reverse proxy (`nginx-helpdesk.conf` serving `frontend/static/`).

## Run locally

Use Python 3.10 (the requested deployment version). On Windows (from the root `Helpdesk/` directory):

```powershell
py -3.10 -m venv .venv
.venv\Scripts\python.exe -m pip install -r backend\requirements.txt
Copy-Item .env.example .env
.venv\Scripts\python.exe -c "import secrets; print(secrets.token_hex(32))"
```

Put the generated secret into `.env`; set `LOCAL_DEV_MODE=true`, `SESSION_COOKIE_SECURE=false`, and `TRUST_PROXY=false` (`DATA_DIR=instance` resolves to `backend/instance/`). No cloud values are needed in local mode. Do not commit `.env`.

```powershell
.venv\Scripts\python.exe -m flask --app backend.app init-categories
.venv\Scripts\python.exe -m flask --app backend.app init-admin
.venv\Scripts\python.exe -m flask --app backend.app run --host 127.0.0.1 --port 5000
```

If migrating existing legacy tickets (`Assigned` → `Open`, `On Hold` → `In Progress`), run:

```powershell
.venv\Scripts\python.exe -m flask --app backend.app migrate-tickets
```

Open `http://127.0.0.1:5000`. The admin initializer securely prompts for credentials; there is no default password. Students and staff register through Create an Account on the sign-in page. Only one administrator may be initialized, including inactive administrator records. Empty dashboards are intentional until real tickets are submitted.

Linux/macOS: `python3.10 -m venv .venv`, `source .venv/bin/activate`, then use `python -m pip install -r backend/requirements.txt` and `flask --app backend.app ...` equivalents. The development server is local-only; production uses the files in `deployment/` (`gunicorn --workers 2 --worker-class sync --bind 127.0.0.1:8000 backend.app:app`).

## Implemented

- Role-aware dashboard and navigation, six data-driven metrics, CSS donut, category volumes, workload counts, recent ticket table, profile menu and mobile navigation.
- Password hashing, CSRF, login/submission rate limits, strong passwords, current account checks, session expiry/revocation, POST logout and CLI initialization.
- Ticket creation, assignment/reassignment, priority changes, acceptance, validated lifecycle, hold, reopen, requester confirmation, archive, version conflicts and atomic history/audit/notification writes.
- Public conversation, permission-filtered internal notes, supporting images, escalation/reassignment requests, activity timeline and notifications.
- Public student/staff registration with transactional email/ID uniqueness, single-admin CLI initialization, technician CLI provisioning, category editing/deactivation, profile/password screens, support settings, CSV reports and audit browsing.
- Private image upload/read endpoints, actual image validation/re-encoding, size/pixel limits, safe filenames, randomized object names and compensating cleanup.
- Exact subject/reference ticket search, role-scoped filters, creation-order cursor pagination, aggregation counts and capped reports.

## Files and collections

`app.py` is the application factory/entry point and CLI; `config.py` handles environment configuration; `local_store.py` handles JSON persistence. `routes/` contains authentication, administration, shared permission-scoped ticket and dashboard controllers. `services/` implements Firestore, storage, users, ticket transactions and notifications. `utils/` contains validation, authorization, CSRF/rate limiting and helpers. `templates/` and `static/` contain the full responsive UI. `tests/test_system.py` exercises the integrated application. Deployment assets are `setup.sh`, `helpdesk.service`, `nginx-helpdesk.conf`, and `.env.example`.

| Collection | Purpose / principal fields |
|---|---|
| users | name, normalized email, hash, role, department, active flag, session version, timestamps |
| email_index | SHA-256 normalized-email document ID → unique user ID |
| identification_index | SHA-256 normalized student/employee ID ? unique user ID |
| tickets | reference, owner, subject/normalized subject, description, category snapshot, location, priority/status, assignment, resolution, archive flag, visibility list, version, timestamps |
| ticket_comments | ticket, author, message, internal flag, timestamp |
| ticket_attachments | ticket, uploader, private object name, safe filename, MIME type, byte size, timestamp |
| ticket_history | ticket, actor, action, previous/new status, timestamp |
| categories | name, description, activation flag, timestamps |
| notifications | recipient, ticket, title, message, read flag, timestamp |
| audit_logs | actor, action, target ID/type, timestamp |
| settings | support contact and availability |
| system | transaction guard for administrative role changes |

IDs use UTC time prefixes plus random suffixes for unique, creation-ordered cursor pagination in both adapters. This is an intentional deviation from Firestore auto-generated random IDs. Timestamps are generated on the application server in UTC, displayed in Asia/Manila (UTC+8). Date-range filters currently use UTC creation days. Keep the VM clock synchronized. Ticket references include the unique ID rather than a globally contended sequential counter.

## Deployment and architecture

Follow [GCP deployment instructions](docs/DEPLOYMENT.md) for project/billing, APIs, private bucket, service account/IAM, dedicated VPC/firewall, e2-micro Ubuntu 22.04 VM, indexes, setup, initialization and TLS. Read [architecture notes](docs/ARCHITECTURE.md) for components and request flows to manually draw in Visual Studio Community Edition. No architecture diagrams or deployment evidence are fabricated.

## Tests

Run from the root `Helpdesk/` directory:

```powershell
.venv\Scripts\python.exe -m unittest discover -s backend/tests -v
```

See [manual testing and demonstration checklist](docs/TESTING.md). Automated execution results and verification limits are recorded in `docs/VALIDATION.md` after testing.

## Limits and remaining enhancements

- Cloud resources are not provisioned by source generation. Actual GCP/ADC connectivity, Firestore indexes/transactions, bucket privacy, Linux deployment, TLS and VM load must be verified in your project.
- Exact subject/reference search avoids full-collection scans; fuzzy/full-text search is not implemented. The global search is ticket-only.
- Reports export at most 1,000 matching tickets; average resolution time is explicitly based on that bounded sample. Counts use aggregation queries. Custom filter combinations need matching Firestore indexes.
- Category directory caps at 100; technician selection caps at 100 and dashboard workload calculation at 30 technicians. Comments/history show 100 at a time with earlier-page links; attachment lists cap at 50. Unread bulk marking handles 100 at a time.
- Dashboard category and technician labels use stored snapshots. No fabricated trend percentages or undefined-capacity workload percentages are shown.
- A process crash during upload/commit can leave an orphan; review storage consistency operationally. Failed cleanup is logged. Image uploads are public to the authorized ticket participants, even when uploaded by technicians.
- Per-worker memory rate limiting, single-VM availability and the JSON adapter have the limitations described in the architecture document. The fixed package versions follow the request and require advisory review before real production use.
- Optional feedback ratings, historical comparisons, configurable technician capacity, full-text search, broader report visualizations, forced initial-password changes and MFA remain future enhancements. No email/SMS/chat/AI integrations are included.

## Registration and account provisioning

Normal users have separate **My Tickets** (`/user/tickets`) and **Ticket History** (`/user/ticket-history`) pages. My Tickets includes unresolved requests and resolved requests awaiting confirmation; History contains closed requests, including archived closed records. The requester dashboard overview is informational, with explicit navigation buttons. See [navigation fix notes](docs/USER_NAVIGATION.md).

Visit `/register` or choose **Create an Account** on the login page. Required fields are first/last name, email, Student/Staff account type, identification number, department and matching strong passwords. Both account types become active requesters immediately. Public role/activation values are ignored. Set `REGISTRATION_EMAIL_DOMAINS=ua.edu.ph` (or a comma-separated list) to restrict exact email domains; blank allows any domain. This does not verify institutional identity.

Use `flask --app app init-admin` once and `flask --app app create-technician` for IT support. Both prompt for passwords without echoing them. Existing accounts and ticket assignments are preserved. User-management website routes and templates have been removed. See [change notes and validation](docs/ADMIN_SIMPLIFICATION.md).

## Required Firestore Indexes

Create the following indexes in the (default) Firestore database
before using CampusDesk.

| Collection | Field | Order | Query Scope |
|---|---|---|---|
| `categories` | `__name__` | Descending | Collection |
| `audit_logs` | `__name__` | Descending | Collection |

These indexes are required by the application's database queries.
Missing indexes may cause HTTP 500 errors.

Wait until both indexes are ready before testing the application.