from flask import abort, current_app
from backend.utils.helpers import store, new_id, now, audit
from backend.utils import validators as v
from backend.services.notification_service import notify
from backend.services.storage_service import storage, validate_image

STATUSES = ('Open', 'In Progress', 'Resolved', 'Closed', 'Reopened')
PRIORITIES = ('Low', 'Medium', 'High', 'Critical')
TRANSITIONS = {'Open': ('In Progress',), 'In Progress': ('Resolved',),
               'Resolved': ('Closed', 'Reopened'), 'Closed': (), 'Reopened': ('In Progress',)}
# Used only by the explicit compatibility migration, never as accepted input.
LEGACY_STATUSES = {'Assigned': 'Open', 'On Hold': 'In Progress'}


def visible_filters(user):
    if user['role'] == 'admin':
        return []
    return [('requester_id', '==', user['id'])]


def can_view(user, ticket):
    return user['role'] == 'admin' or ticket['requester_id'] == user['id']


def can_work(user, ticket):
    return user['role'] == 'admin'


def get_ticket(key, user):
    ticket = store().get('tickets', v.identifier(key))
    if not ticket:
        abort(404)
    if not can_view(user, ticket):
        abort(403)
    ticket['status'] = LEGACY_STATUSES.get(ticket['status'], ticket['status'])
    return ticket


def history(tx, ticket, actor, action, previous=None):
    tx.set('ticket_history', new_id(), {'ticket_id': ticket['id'], 'changed_by': actor['id'], 'changed_by_name': actor['full_name'],
           'action': action, 'previous_status': previous, 'new_status': ticket['status'], 'created_at': now()})
    audit(tx, actor['id'], action, ticket['id'])


def attachment_upload(upload):
    if not upload or not upload.filename:
        return None
    data, content_type, filename = validate_image(upload)
    name = storage().upload(data, content_type)
    return {'storage_object_name': name, 'content_type': content_type, 'original_filename': filename,
            'file_size': len(data), 'created_at': now()}


def cleanup_attachment(attachment):
    if attachment:
        try:
            storage().delete(attachment['storage_object_name'])
        except Exception:
            current_app.logger.exception('Orphan cleanup failed; inspect private bucket objects.')


def create_ticket(user, data, upload=None):
    key = new_id()
    ticket = {'id': key, 'ticket_number': 'HD-' + key[:4] + '-' + key[4:].upper(),
              'requester_id': user['id'], 'requester_name': user['full_name'],
              'subject': v.text(data.get('subject'), 'Subject', 5, 160),
              'description': v.text(data.get('description'), 'Description', 10, 5000),
              'category_id': v.identifier(data.get('category_id')),
              'department': user['department'], 'building': v.text(data.get('building'), 'Building', 1, 100),
              'room_number': v.text(data.get('room_number'), 'Room', 1, 50),
              'status': 'Open', 'priority': 'Medium', 'handled_by': 'Administrator',
              'resolution': '', 'archived': False, 'created_at': now(), 'updated_at': now(),
              'assigned_at': None, 'resolved_at': None, 'closed_at': None, 'accepted_at': None,
              'visible_to': [user['id']], 'version': 1}
    # Exact normalized token search, not full-collection substring scanning.
    ticket['search_tokens'] = list(set(ticket['subject'].lower().split() + [ticket['ticket_number'].lower()]))
    ticket['subject_search'] = ticket['subject'].lower()
    ticket['created_day'] = ticket['created_at'][:10]
    attachment = attachment_upload(upload)
    try:
        def commit(tx):
            category = tx.get('categories', ticket['category_id'])
            admins = tx.query('users', [('role', '==', 'admin'), ('is_active', '==', True)], limit=100)
            if not category or not category['is_active']:
                raise ValueError('Choose an active category.')
            ticket['category_name'] = category['name']
            tx.set('tickets', key, ticket)
            if attachment:
                tx.set('ticket_attachments', new_id(), dict(attachment, ticket_id=key, uploaded_by=user['id']))
            history(tx, ticket, user, 'Ticket submitted')
            notify(tx, [a['id'] for a in admins], user['id'], ticket, 'New support request')
        store().run(commit)
    except Exception:
        cleanup_attachment(attachment)
        raise
    return key


def migrate_legacy_ticket(tx, ticket):
    previous = ticket['status']
    if previous not in LEGACY_STATUSES:
        return False
    ticket.update(status=LEGACY_STATUSES[previous], handled_by='Administrator',
                  legacy_status=previous, updated_at=now(), version=ticket.get('version', 1) + 1)
    # Existing assignment metadata and all prior history remain untouched.
    history(tx, ticket, {'id': 'system-migration', 'full_name': 'System migration'},
            'Administrator workflow migration: ' + previous + ' to ' + ticket['status'], previous)
    tx.set('tickets', ticket['id'], ticket)
    return True


def migrate_legacy_tickets():
    count = 0
    for legacy in LEGACY_STATUSES:
        while True:
            rows = store().query('tickets', [('status', '==', legacy)], limit=100)
            if not rows:
                break
            for row in rows:
                def commit(tx):
                    current = tx.get('tickets', row['id'])
                    return bool(current and migrate_legacy_ticket(tx, current))
                count += int(store().run(commit))
    return count


def apply_status(ticket, user, target, resolution):
    previous = ticket['status']
    if target not in STATUSES or target not in TRANSITIONS[previous]:
        raise ValueError('Invalid status transition.')
    owner = ticket['requester_id'] == user['id']
    if target == 'Closed':
        if not owner:
            abort(403)
        if not ticket.get('resolution'):
            raise ValueError('A resolution must be recorded before confirmation.')
        ticket['closed_at'] = now()
    elif target == 'Reopened':
        if not (owner or user['role'] == 'admin'):
            abort(403)
        ticket.update(resolved_at=None, closed_at=None)
    else:
        if user['role'] != 'admin':
            abort(403)
        if target == 'Resolved':
            ticket.update(resolution=v.text(resolution, 'Resolution details', 10, 5000),
                          resolved_at=now(), resolved_by=user['id'])
    ticket['status'] = target


def update_ticket(key, user, data, upload=None):
    original = get_ticket(key, user)
    if original['archived']:
        raise ValueError('Archived tickets are read-only.')
    action = data.get('action')
    if action in ('save', 'priority', 'attachment', 'archive') and user['role'] != 'admin':
        abort(403)
    if action in ('assign', 'accept', 'escalate'):
        abort(403)
    attachment = attachment_upload(upload) if action == 'attachment' else None
    try:
        def commit(tx):
            ticket = tx.get('tickets', key)
            if not ticket or not can_view(user, ticket):
                abort(403)
            if ticket['archived']:
                raise ValueError('Archived tickets are read-only.')
            if str(ticket['version']) != data.get('version'):
                raise ValueError('This ticket changed. Refresh and try again.')
            migrate_legacy_ticket(tx, ticket)
            previous = ticket['status']
            events = []
            public_messages = []
            if action == 'save':
                target = data.get('status')
                priority = data.get('priority')
                if priority not in PRIORITIES or target not in STATUSES:
                    raise ValueError('Choose a valid status and priority.')
                notes = v.text(data.get('notes'), 'Troubleshooting notes', 0, 5000)
                if target != previous:
                    apply_status(ticket, user, target, data.get('resolution'))
                    events.append('Status changed from ' + previous + ' to ' + target)
                    public_messages.append('Status changed to ' + target)
                elif target == 'Resolved':
                    resolution = v.text(data.get('resolution'), 'Resolution details', 10, 5000)
                    if resolution != ticket.get('resolution'):
                        ticket['resolution'] = resolution
                        events.append('Resolution details updated')
                        public_messages.append('Resolution details updated')
                if priority != ticket['priority']:
                    events.append('Priority changed from ' + ticket['priority'] + ' to ' + priority)
                    ticket['priority'] = priority
                if notes:
                    tx.set('ticket_comments', new_id(), {'ticket_id': key, 'author_id': user['id'],
                        'author_name': user['full_name'], 'message': notes, 'is_internal': True, 'created_at': now()})
                    events.append('Internal troubleshooting note added')
            elif action == 'priority':
                if data.get('priority') not in PRIORITIES:
                    raise ValueError('Invalid priority.')
                events.append('Priority changed from ' + ticket['priority'] + ' to ' + data['priority'])
                ticket['priority'] = data['priority']
            elif action == 'status':
                apply_status(ticket, user, data.get('status'), data.get('resolution'))
                events.append('Status changed from ' + previous + ' to ' + ticket['status'])
                public_messages.append('Status changed to ' + ticket['status'])
            elif action == 'comment':
                internal = data.get('is_internal') == 'on'
                if internal and user['role'] != 'admin':
                    abort(403)
                message = v.text(data.get('message'), 'Reply', 1, 5000)
                tx.set('ticket_comments', new_id(), {'ticket_id': key, 'author_id': user['id'],
                    'author_name': user['full_name'], 'message': message, 'is_internal': internal, 'created_at': now()})
                events.append('Internal note added' if internal else 'Public reply added')
                if not internal:
                    public_messages.append('Public reply added')
            elif action == 'attachment':
                if not attachment:
                    raise ValueError('Choose an image.')
                tx.set('ticket_attachments', new_id(), dict(attachment, ticket_id=key, uploaded_by=user['id']))
                events.append('Supporting image added')
                public_messages.append('Supporting image added')
            elif action == 'archive':
                if previous not in ('Closed', 'Resolved'):
                    raise ValueError('Only completed tickets can be archived.')
                ticket['archived'] = True
                events.append('Ticket archived')
            else:
                raise ValueError('Unknown ticket action.')
            ticket.update(updated_at=now(), version=ticket['version'] + 1, handled_by='Administrator')
            tx.set('tickets', key, ticket)
            for message in events:
                history(tx, ticket, user, message, previous)
            for message in public_messages:
                notify(tx, [ticket['requester_id']], user['id'], ticket, message)
        store().run(commit)
    except Exception:
        cleanup_attachment(attachment)
        raise
