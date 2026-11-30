# Deploying CampusDesk to Google Compute Engine

These are deployment instructions, not evidence of a completed deployment. Run cloud commands from an authenticated administrator's Cloud Shell. The app uses VM-attached ADC; do not create service-account JSON keys.

## Prepare the project

Create/select a project and enable billing in the Cloud Console. Set a billing budget with several alert thresholds; alerts do not cap spending. Choose a globally unique bucket name. Replace the sample variables below.

```bash
export PROJECT_ID=your-project-id
export BUCKET_NAME=your-unique-private-bucket
gcloud config set project "$PROJECT_ID"
gcloud services enable compute.googleapis.com firestore.googleapis.com storage.googleapis.com iam.googleapis.com
gcloud firestore databases create --database='(default)' --location=us-central1 --type=firestore-native
gcloud storage buckets create "gs://$BUCKET_NAME" --location=us-central1 --uniform-bucket-level-access
gcloud storage buckets update "gs://$BUCKET_NAME" --public-access-prevention
gcloud iam service-accounts create helpdesk-app-sa --display-name='CampusDesk application'
export APP_SA="helpdesk-app-sa@$PROJECT_ID.iam.gserviceaccount.com"
gcloud projects add-iam-policy-binding "$PROJECT_ID" --member="serviceAccount:$APP_SA" --role=roles/datastore.user
gcloud storage buckets add-iam-policy-binding "gs://$BUCKET_NAME" --member="serviceAccount:$APP_SA" --role=roles/storage.objectUser
```

`roles/datastore.user` permits server-side Firestore reads and writes. Bucket-scoped Object User permits image creation, reads and cleanup, without making the bucket public. Use a dedicated project/database as the trust boundary; this IAM role is broader than application RBAC. Browser clients never receive cloud credentials. Firestore client security rules should deny browser reads/writes; server ADC authorization is controlled by IAM.

## Network and VM

Use a dedicated VPC instead of inheriting permissive default-network rules. Replace `YOUR_PUBLIC_IP/32` with your administrative IP. If you use IAP SSH, configure IAP IAM and its documented address range instead. Do not open SSH to `0.0.0.0/0`.

```bash
gcloud compute networks create campusdesk-vpc --subnet-mode=custom
gcloud compute networks subnets create campusdesk-subnet --network=campusdesk-vpc --region=us-central1 --range=10.30.0.0/24
gcloud compute firewall-rules create campusdesk-web --network=campusdesk-vpc --allow=tcp:80,tcp:443 --source-ranges=0.0.0.0/0 --target-tags=campusdesk-web
gcloud compute firewall-rules create campusdesk-ssh --network=campusdesk-vpc --allow=tcp:22 --source-ranges=YOUR_PUBLIC_IP/32 --target-tags=campusdesk-admin
gcloud compute instances create campusdesk --zone=us-central1-a --machine-type=e2-micro \
  --image-family=ubuntu-2204-lts --image-project=ubuntu-os-cloud \
  --boot-disk-size=20GB --boot-disk-type=pd-standard \
  --subnet=campusdesk-subnet --tags=campusdesk-web,campusdesk-admin \
  --service-account="$APP_SA" --scopes=cloud-platform
```

Port 8000 is never opened. The `cloud-platform` OAuth scope allows the attached identity to use its IAM permissions; IAM still determines access. The official [Compute Engine service-account guidance](https://docs.cloud.google.com/compute/docs/access/service-accounts) recommends this scope/IAM combination.

## Install and initialize

Copy this source directory to the VM (exclude `.venv`, `.env`, `.git`, `instance`, `.python`, `.uv-cache`), or clone your own repository. Run:

```bash
sudo bash setup.sh
sudoedit /etc/campus-helpdesk.env
```

Generate a secret with `python3 -c 'import secrets; print(secrets.token_hex(32))'`. Set the project and bucket, `LOCAL_DEV_MODE=false`, `TRUST_PROXY=true`. Keep `SESSION_COOKIE_SECURE=false` only during an HTTP demonstration with non-sensitive test data. Production real credentials require HTTPS.

```bash
sudo bash setup.sh
sudo -i
set -a
source /etc/campus-helpdesk.env
set +a
cd /opt/campus-helpdesk
.venv/bin/flask --app app init-categories
.venv/bin/flask --app app init-admin
exit
sudo systemctl status helpdesk nginx
sudo journalctl -u helpdesk -n 100 --no-pager
```

`init-admin` prompts for name, email and password with confirmation and hidden password entry. It refuses to run once any admin exists, even an inactive one. Run `.venv/bin/flask --app app create-technician` to provision technicians through the same trusted server shell. Students and staff use public registration and can sign in immediately.

The script is designed for Ubuntu 22.04, configures a 1 GB swap file, installs two synchronous Gunicorn workers, and serves static files through Nginx. On first run it creates the root-only environment file and stops so you can configure it. It does not overwrite an existing environment file. Rerunning copies the supplied HTTP Nginx configuration: preserve your Certbot-modified TLS configuration before a subsequent rerun, or deploy updated source with rsync and restart the service instead.

## Firestore indexes

Create and finish building indexes before the live demonstration. The app uses equality filters plus document-name cursors. Document IDs begin with UTC creation time; date bounds also filter document name, avoiding an incompatible second sort order. It does not use offset pagination or client-side collection scans.

Typical composite indexes, collection scope:

| Collection | Fields before final `__name__ DESC` |
|---|---|
| tickets | archived ASC |
| tickets | archived ASC, status ASC |
| tickets | requester_id ASC, archived ASC |
| tickets | requester_id ASC, archived ASC, status ASC |
| tickets | requester_id ASC, status ASC (personal active/history pages, without archived filter) |
| tickets | visible_to ARRAY_CONTAINS, archived ASC |
| tickets | visible_to ARRAY_CONTAINS, archived ASC, status ASC |
| tickets | assigned_to ASC, archived ASC, status ASC |
| tickets | category_id ASC, archived ASC |
| notifications | user_id ASC, is_read ASC |
| notifications | user_id ASC |
| ticket_comments | ticket_id ASC, is_internal ASC |
| ticket_history / ticket_attachments | ticket_id ASC |
| users | role ASC, is_active ASC |
| users | normalized_email ASC |
| users | identification_number ASC |

Additional filter combinations, search, and oldest-first sorting can require additional indexes. Open each supported filter combination in staging; Firestore logs return a console link with the exact required index definition. Create that index and wait for Ready, then retry. Never work around a missing index by reading the entire collection. See [Firestore index types and default name ordering](https://firebase.google.com/docs/firestore/query-data/index-overview). This repository does not claim all arbitrary filter combinations are pre-indexed. Use the Cloud Console to create matching indexes, including an explicit ascending `__name__` variant for oldest-first views where requested.

## HTTPS

Point your domain's DNS A record to the VM's reserved external IP. Replace `server_name _;` in `/etc/nginx/sites-available/campus-helpdesk` with your domain. Then:

```bash
sudo apt-get install -y certbot python3-certbot-nginx
sudo certbot --nginx -d helpdesk.example.edu --redirect
sudoedit /etc/campus-helpdesk.env
# Set SESSION_COOKIE_SECURE=true
sudo systemctl restart helpdesk
sudo certbot renew --dry-run
sudo nginx -t
```

Validate HTTPS and HTTP redirect, cookie Secure/HttpOnly/SameSite flags, firewall restrictions, private bucket denial, all role workflows and all indexes using real deployment evidence. TLS/Certbot and GCP connectivity have not been executed in the local development environment.

## Operations and recovery

- Inspect `journalctl -u helpdesk`, `systemctl status helpdesk nginx`, `free -h`, `swapon --show`, `df -h`, and `top`. Monitor cloud request latency, Firestore operations and Cloud Storage usage. Avoid logging passwords or ticket bodies.
- Start with the required two workers. If measured memory pressure persists, change `--workers 2` to `--workers 1` in the service, run `systemctl daemon-reload`, and restart. Document reduced concurrency in your project report.
- Keep OS security patches current. The package versions here are the requested fixed versions; review dependency advisories before using real production data.
- Schedule Firestore exports to a separate restricted backup bucket and enable suitable retention/PITR according to budget. Evaluate GCS soft-delete/versioning and lifecycle costs. Use a separate backup operator identity, not additional runtime permissions.
- Recovery: rebuild Ubuntu from this source, restore environment configuration securely, attach the runtime service account, restore Firestore and matching object backups, recreate indexes, then test attachment consistency and all roles. Back up and restore the session secret only through a controlled secret process; rotate it to invalidate sessions after an incident.
- Compute, persistent disk, external IPv4, storage capacity/operations, Firestore document/index operations, backups and network egress can incur charges. Do not assume $0 deployment. Consult current GCP pricing for your region and billing account.

Reference: [Firestore database creation command](https://docs.cloud.google.com/sdk/gcloud/reference/firestore/databases/create).
