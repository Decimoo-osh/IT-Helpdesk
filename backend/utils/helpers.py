import secrets
from datetime import datetime, timezone
from flask import current_app


def now():
    return datetime.now(timezone.utc).isoformat(timespec='microseconds')


def new_id():
    return datetime.now(timezone.utc).strftime('%Y%m%d%H%M%S%f') + secrets.token_hex(6)


def store():
    return current_app.extensions['store']


def audit(tx, actor, action, target, kind='ticket'):
    key = new_id()
    tx.set('audit_logs', key, {'user_id': actor, 'action': action, 'target_id': target,
                             'target_type': kind, 'timestamp': now()})
