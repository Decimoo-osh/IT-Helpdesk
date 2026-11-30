# Validation and demonstration

Run `python -m unittest discover -s tests -v`. Tests create isolated temporary JSON stores and generated image bytes, without cloud access or seeded production statistics.

## Manual checks

- Initialize one administrator; register two requesters and provision two technicians through the CLI. Verify login failure is generic, logout is POST, and deactivated accounts lose access.
- Student submits a ticket with each supported image type. Try malformed data, an oversized image, invalid category, empty subject and a request over 2 MB. Ensure clean validation and no saved invalid tickets.
- Admin assigns and prioritizes; technician accepts, starts, comments publicly, adds an internal note and resolves with details. Requester reopens, then confirms a subsequent resolution. Admin archives.
- With two tabs, modify a ticket and submit the older form: verify the version conflict is rejected.
- A second requester and an unassigned technician must get 403 for the detail and attachment URLs. Reassign a ticket and confirm the former technician immediately loses access. Verify no private note content appears in requester responses.
- Test duplicate email/ID registration, rejection of browser-supplied privileged roles, immediate requester login, CSRF/rate limits, single-administrator initialization under concurrent attempts, and technician CLI provisioning in the real Firestore deployment.
- Verify filtering, both sort directions and multiple cursor pages with actual Firestore indexes; use each filter combination planned for demonstration.
- Check empty and populated dashboards, counts, charts, notifications, read ownership, CSV formula-prefix escaping and the export row cap.
- Test at 320, 375, 768, 1024 and 1672 pixels. Check offcanvas navigation, collapsed desktop sidebar, dropdowns, Ctrl+K, tab order, focus indicators, screen-reader labels, upload preview/removal and horizontal table scrolling.
- Inspect production HTTPS redirects, cookies and security headers; test direct public bucket access fails; verify port 8000 is closed externally and SSH is restricted.
- Measure memory and latency with two workers on the actual e2-micro. Record peak RSS, swap, request latency and cloud usage. Test a restart and backup restoration.

## Live demonstration sequence

1. Show the real GCP project, running VM, attached service account and firewall rules.
2. Open the deployed HTTPS site and sign in as student/staff.
3. Submit an issue with an image. Show the resulting Firestore records and private GCS object.
4. Sign in as admin, review and assign the request.
5. Sign in as technician, accept, start troubleshooting, add notes and resolve.
6. Sign in as requester, confirm the resolution and show the timeline.
7. Demonstrate denied access to another requester's ticket/attachment and hidden internal notes.
8. Explain application controls and cloud boundaries. Show real journald logs and measurements.

Do not substitute generated screenshots or synthetic data for deployment evidence.
