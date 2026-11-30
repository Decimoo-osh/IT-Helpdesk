# Executed validation — November 30, 2026

Latest modification: normal-user dashboard and navigation fixes passed **33 tests in 66.745 seconds** on Python 3.10.20. See [navigation change notes](USER_NAVIGATION.md) for modified files, behavior and verification limits. The earlier administrator simplification passed 26 tests; see [those change notes](ADMIN_SIMPLIFICATION.md). Results below describe the initial baseline.

## Passed

- **Python 3.10.20:** `python -m unittest discover -s tests -v` — **18 tests passed in 38.186 seconds** on Windows. Exact direct dependency versions from `requirements.txt` were installed in `.venv310`.
- Python 3.12: an earlier 15-test suite passed in 8.487 seconds. Final additional tests were executed on 3.10.
- Python compilation: `python -m compileall -q app.py config.py local_store.py services routes utils tests` succeeded.
- Bash syntax: Git Bash `bash -n setup.sh` exited successfully. This does not validate Ubuntu installation behavior.
- Local Flask preview server started successfully at loopback port 5000. It was stopped after the attempted browser checks. The isolated QA runner/data were removed.

The 18 tests cover authentication/deactivation/logout, all main rendered pages, complete ticket lifecycle, last-admin protection, requester and technician restrictions, reassignment revocation, stale-form conflicts, private-note filtering, private attachment access, JPEG/PNG/WEBP validation, malformed/oversized/unsupported uploads, cleanup and simulated cloud upload failures, notification ownership/read state, password/session revocation, profile role-injection resistance, filters, cursor pagination, counts, CSV injection escaping, CSRF, login throttling, management forms, support settings, hold/escalation and resolution validation, XSS escaping, request-size limits and response headers. Two tests validate offline Firestore SDK query serialization and buffered transaction writes; they are not cloud integration evidence.

## Issues found and resolved

- CSRF rejection can run before the user-loading hook. The error context now handles an absent user safely.
- Requesters use ownership filters rather than assignment visibility arrays, preventing listing leakage after a technician is demoted.
- Date filters use document-name bounds consistent with the cursor ordering; offline SDK serialization is checked.
- Error 500 renders without additional database reads, allowing a generic response during backend outages.
- Ticket timeline stores actor display names alongside stable IDs.

## Verification constraints

- The sandbox prevented Python 3.10 from accessing its restrictive temporary directories. The final suite passed outside the sandbox with automatic tool approval; this was a host permission issue, not a passing test claim for the failed attempts.
- Automatic approval review rejected the temporary QA sign-in shortcut. It was removed, and the regular login URL was attempted instead. The browser access host was unavailable. No screenshot, responsive viewport, keyboard-navigation or visual-reference fidelity check is claimed.
- No GCP resources were created. ADC, Firestore live queries/indexes/transaction retries, GCS permissions, Nginx, systemd, TLS and e2-micro performance remain deployment checks.
- The installed Google API Core package warns that Python 3.10 is no longer supported for future updates. The requested Python 3.10 stack was retained. Review an approved runtime upgrade before longer-term real-data operation.
- The requested fixed direct dependencies are installed, but transitive dependencies are resolved by the installer rather than pinned in a platform-specific lock file. Review dependency advisories before real-data deployment.

Use [the manual checklist](TESTING.md) and [deployment guide](DEPLOYMENT.md) to complete those checks with real evidence.
