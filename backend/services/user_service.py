import hashlib
from werkzeug.security import generate_password_hash
from backend.utils import validators as v
from backend.utils.helpers import store, now, new_id, audit

ROLES = ('admin', 'technician', 'requester')


def email_key(email):
    return hashlib.sha256(email.encode()).hexdigest()


def find_email(email):
    index = store().get('email_index', email_key(email))
    return store().get('users', index['user_id']) if index else None


def save_user(data, actor=None, user_id=None):
    name = v.text(data.get('full_name'), 'Full name', 2, 100)
    address = v.email(data.get('email'))
    role = data.get('role', 'requester')
    if role not in ROLES:
        raise ValueError('Choose a valid role.')
    department = v.text(data.get('department'), 'Department', 0, 100)
    requester_type = data.get('requester_type', 'Student')
    if requester_type not in ('Student', 'Staff'):
        raise ValueError('Choose Student or Staff.')
    active = data.get('is_active') in (True, 'on', 'true')
    raw_password = data.get('password', '')
    hashed = generate_password_hash(v.password(raw_password)) if raw_password else None
    key = user_id or new_id()

    def commit(tx):
        # A shared guard serializes role changes, including concurrent last-admin edits.
        guard = tx.get('system', 'admin_guard') or {'version': 0}
        old = tx.get('users', key)
        index = tx.get('email_index', email_key(address))
        admins = tx.query('users', [('role', '==', 'admin')], limit=2)
        legacy_email = tx.query('users', [('normalized_email', '==', address)], limit=1)
        if role == 'admin' and any(a['id'] != key for a in admins):
            raise ValueError('An administrator account already exists. Additional administrators are not allowed.')
        if index and index['user_id'] != key:
            raise ValueError('An account with this email already exists.')
        if legacy_email and legacy_email[0]['id'] != key:
            raise ValueError('An account with this email already exists.')
        if old and old['email'] != address:
            raise ValueError('Account email is immutable. Create a new account if it changes.')
        if old and old['role'] == 'admin' and old['is_active'] and (role != 'admin' or not active) and len(admins) <= 1:
            raise ValueError('The last active administrator must remain active.')
        if not old and not hashed:
            raise ValueError('A strong initial password is required.')
        row = dict(old or {}, full_name=name, email=address, normalized_email=address,
                   role=role, department=department, requester_type=requester_type,
                   is_active=active, created_at=(old or {}).get('created_at', now()), updated_at=now(),
                   session_version=(old or {}).get('session_version', 0) + 1)
        if hashed:
            row['password_hash'] = hashed
        tx.set('users', key, row)
        tx.set('email_index', email_key(address), {'user_id': key})
        tx.set('system', 'admin_guard', {'version': guard['version'] + 1})
        audit(tx, actor or key, 'Account updated' if old else 'Account created', key, 'user')
    store().run(commit)
    return key


def register_user(data):
    """Public account creation: role and activation never come from the browser."""
    import re
    from flask import current_app
    first = v.text(data.get('first_name'), 'First name', 1, 50)
    last = v.text(data.get('last_name'), 'Last name', 1, 50)
    address = v.email(data.get('email'))
    account_type = data.get('requester_type')
    if account_type not in ('Student', 'Staff'):
        raise ValueError('Choose Student or Staff as the account type.')
    identification = v.text(data.get('identification_number'), 'Student or employee ID', 2, 50).upper()
    if not re.fullmatch(r'[A-Z0-9][A-Z0-9._-]*', identification):
        raise ValueError('Identification number may contain letters, numbers, dots, underscores and hyphens.')
    department = v.text(data.get('department'), 'Department', 1, 100)
    password = v.password(data.get('password', ''))
    if password != data.get('confirm_password'):
        raise ValueError('Passwords do not match.')
    domains = current_app.config['REGISTRATION_EMAIL_DOMAINS']
    if domains and address.rsplit('@', 1)[1] not in domains:
        raise ValueError('Use an email address from an allowed institutional domain: ' + ', '.join(domains))
    hashed = generate_password_hash(password)
    key = new_id()
    def commit(tx):
        email_index = tx.get('email_index', email_key(address))
        id_index = tx.get('identification_index', email_key(identification))
        legacy_email = tx.query('users', [('normalized_email', '==', address)], limit=1)
        legacy_id = tx.query('users', [('identification_number', '==', identification)], limit=1)
        if email_index or legacy_email:
            raise ValueError('An account with this email already exists.')
        if id_index or legacy_id:
            raise ValueError('An account with this identification number already exists.')
        tx.set('users', key, {'full_name': first + ' ' + last, 'first_name': first, 'last_name': last,
            'email': address, 'normalized_email': address, 'identification_number': identification,
            'password_hash': hashed, 'role': 'requester', 'requester_type': account_type,
            'department': department, 'is_active': True, 'session_version': 1,
            'created_at': now(), 'updated_at': now()})
        tx.set('email_index', email_key(address), {'user_id': key})
        tx.set('identification_index', email_key(identification), {'user_id': key})
        audit(tx, key, 'Public account registered', key, 'user')
    store().run(commit)
    return key
