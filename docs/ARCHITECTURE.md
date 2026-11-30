# CampusDesk architecture explanation

CampusDesk centralizes requests, protects student information, and gives administrators an accountable assignment workflow. Server-rendered Flask and Jinja minimize memory use and avoid a frontend build system. Firestore and Cloud Storage avoid hosting database processes on a 1 GB VM.

## Components, boundaries, and request flow

Use the following list to manually draw the required diagrams in **Visual Studio Community Edition**. No architecture diagram has been generated.

1. User boundary: administrator, IT support technician, student/staff, and browser.
2. Internet boundary: HTTPS port 443 to the VM external IP; HTTP port 80 redirects after TLS setup. Administrative SSH port 22 is source-restricted.
3. GCP project boundary: dedicated VPC/subnet and firewall rules admit only the specified inbound traffic. IAM grants the attached `helpdesk-app-sa` database and bucket-scoped object permissions.
4. VM boundary: Compute Engine e2-micro, Ubuntu 22.04, 1 GB RAM and 1 GB swap. Nginx serves `/static/` and proxies application requests to loopback `127.0.0.1:8000`. Gunicorn runs two synchronous workers under systemd and a restricted service user.
5. Application boundary: Flask validates session version, current account state, CSRF, role, ticket ownership/assignment and input. Templates escape user content. Only administrator routes manage categories. Public registration creates requester accounts only; trusted CLI commands initialize the single administrator and provision technicians.
6. Data boundary: the server obtains ADC from the attached VM identity and uses outbound HTTPS to Firestore Native `(default)` and a private GCS bucket. Browsers never access either directly.
7. Upload flow: authenticated form → 1 MB file and 2 MB request limits → Pillow verification, pixel limits and metadata-stripping re-encoding → unique private object → atomic database records/history/notifications. A failed database operation attempts object cleanup. An interrupted process or failed cleanup can still leave an orphan for operations review.
8. Attachment flow: browser → authenticated attachment route → ticket authorization → GCS bytes → private/no-store response. No public or signed bucket links are exposed.
9. Ticket update flow: session/RBAC → transaction reads current ticket/version → validate transition → commit ticket, history, audit and notifications together. Stale forms fail with a refresh message. Reassignment removes the former technician from the ticket visibility list.
10. Operations flow: stdout/stderr → journald; administrator → logs, metrics, backups and recovery exercises. IAM-controlled backup storage is separate from application runtime access.

## Design tradeoffs

The VM is a single point of failure and deployments interrupt service briefly. Firestore and GCS are managed services, but the application is not highly available. Scaling would require larger compute or multiple instances, shared rate-limit state and carefully measured connection/query capacity. Those are future enhancements, not implemented infrastructure.

Signed client sessions contain only an account ID, session version, CSRF state and expiry; account activation is checked each request. Password changes and administrative account edits invalidate older sessions. In-memory rate limits are per Gunicorn worker, reset on restart and are not DDoS protection. Account lockouts, MFA and centralized session revocation storage are future options.

All dashboard counts come from database aggregates. UI lists are bounded and cursor-paginated. Dashboard categories are capped at 100 and workload personnel at 30, with the top five displayed; large campuses should use precomputed summaries and stronger directory pagination. Category names and requester/technician names are historical ticket snapshots; later edits do not rewrite old tickets.

The JSON development adapter uses cross-process file locking and atomic replacement; it is not a production database. Cloud mode never silently falls back to JSON. No cloud credentials are committed.

Cloud connections, IAM, Nginx, systemd, TLS, Linux behavior and low-memory load tests require actual deployment verification. Security controls in code are not a penetration-testing certification.
