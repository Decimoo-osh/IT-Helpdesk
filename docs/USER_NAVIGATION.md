# Normal-user navigation and dashboard fixes

## Causes and implementation

Ticket History linked to the generic `tickets.listing` endpoint with `status=Closed`. That endpoint still rendered the same My Tickets heading/template. The sidebar also inferred selection from query parameters rather than a dedicated page endpoint.

The overview heading and metric cards did not have their own click handlers. However, the rows inside the support overview were anchors pointing to the shared ticket listing, creating unintended navigation from the informational section.

Requesters now use dedicated routes and templates:

- `/user/tickets`: My Tickets, querying the authenticated owner's Open, Assigned, In Progress, On Hold, Reopened and Resolved records. Resolved requests remain here until confirmation.
- `/user/ticket-history`: Ticket History, querying that same owner's Closed records, including archived closed tickets. It has a distinct heading, breadcrumb, completion count, search/category/submission-date filters, timestamps, and read-only detail/resolution/timeline links.
- The normal-user dashboard has a non-clickable Your Support Overview and four actual-data statistics, explicit navigation buttons, recent tickets and recent notifications. Total Submitted includes all personal records, including archived ones; Resolved Tickets counts the current Resolved status, and Closed records remain part of the total.

Sidebar active styling uses endpoints, with status-aware highlighting on ticket details. Global search and the submission Cancel button point to My Tickets for requesters. Old requester `/tickets` links redirect to the appropriate dedicated page for compatibility; neither new route redirects to the other. Administrator and technician listing behavior is retained.

No records are copied or migrated. The existing resolution-confirmation transaction changes a ticket to Closed, so it naturally leaves My Tickets and enters Ticket History. Reopened requests are included in My Tickets. Reopening an already Closed ticket remains prohibited by the existing lifecycle. No feedback links were added because feedback is not implemented.

## Queries and authorization

Both routes always constrain `requester_id` to the current session account. Browser-supplied owner IDs cannot override it. Reads are bounded to 21 records for a 20-row cursor page, with aggregation counts and preserved search/category/date/status parameters. Active pages use Firestore `in` for the six permitted statuses. The local adapter now supports the same operation. Date filters use the existing UTC submission-date/document-name bounds.

Firestore may require collection-scope indexes for `requester_id ASC, status ASC, __name__ DESC`, plus selected category/search combinations. Follow the existing deployment index procedure and verify actual cloud queries before production use. No new collection or external dependency was introduced.

## Changed files

- `routes/user.py`, `routes/tickets.py`, `local_store.py`
- New `templates/user/dashboard.html`, `my_tickets.html`, `ticket_history.html`, `ticket_filters.html`, `ticket_table.html`
- `templates/components/sidebar.html`, `templates/components/navbar.html`, `templates/user/submit.html`, `templates/tickets/detail.html`
- New `tests/test_user_navigation.py`; updated `tests/test_firestore_adapter.py`
- `README.md`, `docs/DEPLOYMENT.md`, `docs/FILES.md`, `docs/VALIDATION.md`, this document

## Manual browser checks

Sign in as a normal user. Visit each sidebar destination and confirm matching headings/highlights. Click the overview heading, cards and labels: they should not navigate. Use the explicit buttons. Confirm a resolved ticket and verify it moves to History. Open historical resolution/timeline links. Check 320px mobile and desktop widths, table scrolling and action menus. Browser visual checks remain unverified in this environment.

## Executed validation

- Python 3.10.20: `python -m unittest discover -s tests -v` — **33 tests passed in 66.745 seconds**.
- Added tests cover separate page membership for every status, archived closed records, owner isolation including forged owner parameters, matching sidebar highlights/headings, non-clickable overview markup, explicit navigation links, legacy URL compatibility, category/search/date filtering, preserved cursor parameters, confirmation moving the original record, reopening, authentication, aggregate dashboard counts, and bounded Firestore `in` query serialization.
- Existing registration, admin/technician workflows, ticket lifecycle, attachment authorization, CSRF, rate limiting, and other security tests also pass.
- Python compilation succeeded. The local server was restarted on port 5055. HTTP checks verified login responds and both personal routes redirect unauthenticated requests to sign-in; authenticated behavior was exercised through Flask integration tests.
- Visual desktop/mobile interaction and live Firestore/GCS calls were not executed. No deployment evidence or browser-test success is claimed.
