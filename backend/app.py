import logging
from pathlib import Path
import click
from flask import Flask, g, session, render_template, request, url_for
from werkzeug.middleware.proxy_fix import ProxyFix
from backend.config import Config
from backend.utils.security import csrf, limiter
from backend.utils.helpers import store, now

BASE_DIR = Path(__file__).resolve().parent.parent
BACKEND_DIR = Path(__file__).resolve().parent
FRONTEND_DIR = BASE_DIR / 'frontend'


def create_app(test_config=None):
    app = Flask(
        __name__,
        template_folder=str(FRONTEND_DIR / 'templates'),
        static_folder=str(FRONTEND_DIR / 'static'),
        static_url_path='/static',
        instance_path=str(BACKEND_DIR / 'instance'),
    )
    app.config.from_object(Config)
    if test_config:
        app.config.update(test_config)
    if len(app.config['SECRET_KEY']) < 32:
        raise RuntimeError('Set SECRET_KEY to a random value of at least 32 characters.')
    if not app.config['LOCAL_DEV_MODE'] and not all((app.config['GCP_PROJECT_ID'], app.config['GCS_BUCKET_NAME'])):
        raise RuntimeError('Production requires GCP_PROJECT_ID and GCS_BUCKET_NAME.')
    if app.config['TRUST_PROXY']:
        app.wsgi_app = ProxyFix(app.wsgi_app, x_for=1, x_proto=1, x_host=0, x_port=0, x_prefix=0)
    if app.config['LOCAL_DEV_MODE']:
        from backend.local_store import LocalStore
        app.extensions['store'] = LocalStore(app.config['DATA_DIR'])
    else:
        from backend.services.firestore_service import FirestoreStore
        app.extensions['store'] = FirestoreStore(app.config['GCP_PROJECT_ID'])
    from backend.services.storage_service import Storage
    app.extensions['storage'] = Storage(app)
    csrf.init_app(app)
    limiter.init_app(app)
    from backend.routes import auth, admin, tickets, user
    for module in (auth, admin, tickets, user):
        app.register_blueprint(module.bp)

    @app.before_request
    def load_user():
        g.user = None
        if session.get('user_id'):
            user = store().get('users', session['user_id'])
            if user and user['is_active'] and user['session_version'] == session.get('version'):
                g.user = user
            else:
                session.clear()

    @app.after_request
    def headers(response):
        response.headers['X-Frame-Options'] = 'DENY'
        response.headers['X-Content-Type-Options'] = 'nosniff'
        response.headers['Referrer-Policy'] = 'strict-origin-when-cross-origin'
        if not request.path.startswith('/static/'):
            response.headers['Cache-Control'] = 'no-store'
        return response

    @app.context_processor
    def context():
        from backend.services.ticket_service import STATUSES, PRIORITIES
        if not hasattr(g, 'user'):
            g.user = None
        def page_url(**changes):
            args = request.args.to_dict()
            args.update(changes)
            return url_for(request.endpoint, **(request.view_args or {}), **args)
        settings = store().get('settings', 'general') if g.user else None
        notifications = store().query('notifications', [('user_id', '==', g.user['id']), ('is_read', '==', False)], limit=5) if g.user else []
        return dict(statuses=STATUSES, priorities=PRIORITIES, page_url=page_url,
                    support=settings or {'support_contact': 'Contact your campus IT office', 'availability': 'Contact your campus for support hours'},
                    unread=notifications)

    @app.template_filter('initials')
    def initials(value):
        return ''.join(part[0] for part in value.split()[:2]).upper()

    @app.template_filter('date')
    def date_filter(value):
        if not value:
            return '—'
        from datetime import datetime, timedelta, timezone
        return datetime.fromisoformat(value).astimezone(timezone(timedelta(hours=8))).strftime('%b %d, %Y · %I:%M %p')

    @app.errorhandler(ValueError)
    def validation_error(error):
        return render_template('errors/error.html', code=400, message=str(error)), 400

    def error_page(error):
        code = getattr(error, 'code', 500)
        if code == 500:
            g.user = None  # Render without database reads when a backend is unavailable.
        messages = {400: 'The request could not be validated. Return and try again.', 403: 'You do not have permission to access this resource.',
                    404: 'We could not find that page or record.', 413: 'This request is too large. Images may be up to 1 MB; requests up to 2 MB.',
                    429: 'Too many requests. Please wait before trying again.', 500: 'Something went wrong. Please try again or contact support.'}
        return render_template('errors/error.html', code=code, message=messages[code]), code
    for code in (400, 403, 404, 413, 429, 500):
        app.register_error_handler(code, error_page)

    @app.cli.command('init-admin')
    @click.option('--email', prompt=True)
    @click.option('--name', prompt='Full name')
    @click.password_option(confirmation_prompt=True)
    def init_admin(email, name, password):
        """Create an administrator without embedding credentials in source."""
        from backend.services.user_service import save_user
        count = store().count('users', [('role', '==', 'admin')])
        if count > 1:
            raise click.ClickException('Multiple administrator accounts exist. Review them through a controlled maintenance process; no records were changed.')
        if count:
            raise click.ClickException('An administrator already exists (including inactive accounts). No additional administrator was created.')
        try:
            save_user({'email': email, 'full_name': name, 'password': password, 'role': 'admin', 'is_active': True, 'department': 'IT'})
        except ValueError as exc:
            raise click.ClickException(str(exc)) from exc
        click.echo('Administrator created.')

    @app.cli.command('create-technician')
    @click.option('--email', prompt=True)
    @click.option('--name', prompt='Full name')
    @click.option('--department', prompt=True, default='IT')
    @click.password_option(confirmation_prompt=True)
    def create_technician(email, name, department, password):
        """Provision IT support through trusted server access only."""
        from backend.services.user_service import save_user
        try:
            save_user({'email': email, 'full_name': name, 'department': department,
                       'password': password, 'role': 'technician', 'requester_type': 'Staff', 'is_active': True})
        except ValueError as exc:
            raise click.ClickException(str(exc)) from exc
        click.echo('Technician created.')

    @app.cli.command('init-categories')
    def init_categories():
        """Install default categories; never overwrite edited records."""
        names = ['Computer Hardware', 'Software and Applications', 'Internet and Network', 'Printer and Scanner', 'Account and Login', 'Projector and Multimedia', 'Electrical Equipment', 'Air Conditioning', 'Classroom Maintenance', 'Other Issues']
        def commit(tx):
            existing = [(str(i), tx.get('categories', str(i))) for i in range(len(names))]
            for (key, row), name in zip(existing, names):
                if not row:
                    tx.set('categories', key, {'name': name, 'description': '', 'is_active': True, 'created_at': now(), 'updated_at': now()})
        store().run(commit)
        click.echo('Default categories initialized.')

    @app.cli.command('migrate-tickets')
    def migrate_tickets():
        """Safely migrate legacy Assigned and On Hold tickets to the administrator workflow."""
        from backend.services.ticket_service import migrate_legacy_tickets
        count = migrate_legacy_tickets()
        click.echo(f'Migrated {count} legacy ticket(s).')
    return app


# Flask CLI uses the factory; Gunicorn imports the same configured application.
# Tests import create_app without requiring production configuration.
import os
if os.getenv('SECRET_KEY'):
    app = create_app()
