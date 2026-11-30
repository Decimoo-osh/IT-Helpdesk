import io
from flask import Blueprint, render_template, request, g, redirect, url_for, flash, send_file, abort
from backend.utils.decorators import login_required
from backend.utils.security import limiter
from backend.utils.helpers import store
from backend.utils.validators import identifier
from backend.services.ticket_service import (visible_filters, get_ticket, create_ticket, update_ticket,
                                     can_work, STATUSES, PRIORITIES, TRANSITIONS)
from backend.services.storage_service import storage

bp = Blueprint('tickets', __name__)


def filters_for(user, args):
    filters = visible_filters(user) + [('archived', '==', args.get('archived') == 'true')]
    for field in ('status', 'priority', 'category_id', 'department', 'building'):
        value = args.get(field, '').strip()[:160]
        if value:
            if field == 'status' and value not in STATUSES or field == 'priority' and value not in PRIORITIES:
                raise ValueError('Invalid filter.')
            filters.append((field, '==', value))
    query = args.get('q', '').strip().lower()[:160]
    if query:
        filters.append(('ticket_number' if query.startswith('hd-') else 'subject_search', '==', query.upper() if query.startswith('hd-') else query))
    # ISO dates have lexical ordering; name cursors remain ordered by creation IDs.
    for name, op in (('date_from', '>='), ('date_to', '<=')):
        if args.get(name):
            from datetime import date
            value = date.fromisoformat(args[name]).isoformat()
            filters.append(('id', op, value.replace('-', '') + ('z' if op == '<=' else '')))
    return filters


@bp.get('/tickets')
@login_required
def listing():
    if g.user['role'] != 'admin':
        args = request.args.to_dict()
        endpoint = 'main.ticket_history' if args.get('status') == 'Closed' else 'main.my_tickets'
        if endpoint == 'main.ticket_history':
            args.pop('status', None)
        return redirect(url_for(endpoint, **args))
    filters = filters_for(g.user, request.args)
    after = request.args.get('after')
    if after:
        identifier(after)
    descending = request.args.get('sort', 'newest') != 'oldest'
    rows = store().query('tickets', filters, 21, after, descending)
    return render_template('tickets/list.html', title='Tickets', tickets=rows[:20],
                           next_cursor=rows[19]['id'] if len(rows) > 20 else None,
                           total=store().count('tickets', filters), categories=store().query('categories', limit=100))


@bp.route('/tickets/new', methods=['GET', 'POST'])
@login_required
@limiter.limit('10 per hour', methods=['POST'])
def submit():
    categories = store().query('categories', [('is_active', '==', True)], limit=100)
    error = None
    if request.method == 'POST':
        try:
            key = create_ticket(g.user, request.form, request.files.get('image'))
            flash('Your support request has been submitted.', 'success')
            return redirect(url_for('tickets.detail', key=key))
        except ValueError as exc:
            error = str(exc)
    return render_template('user/submit.html', categories=categories, error=error), 400 if error else 200


@bp.route('/tickets/<key>', methods=['GET', 'POST'])
@login_required
@limiter.limit('30 per minute', methods=['POST'])
def detail(key):
    ticket = get_ticket(key, g.user)
    if request.method == 'POST':
        update_ticket(key, g.user, request.form, request.files.get('image'))
        flash('Ticket updated.', 'success')
        return redirect(url_for('tickets.detail', key=key))
    working = can_work(g.user, ticket)
    filters = [('ticket_id', '==', key)]
    comments = store().query('ticket_comments', filters + ([] if working else [('is_internal', '==', False)]), limit=100, after=request.args.get('comments_after'))
    history = store().query('ticket_history', filters, limit=100, after=request.args.get('history_after'))
    # Internal note content is never fetched for requesters.
    return render_template('tickets/detail.html', ticket=ticket, working=working, comments=comments,
                           history=history, attachments=store().query('ticket_attachments', filters, limit=50),
                           transitions=TRANSITIONS[ticket['status']])


@bp.get('/attachments/<key>')
@login_required
def attachment(key):
    row = store().get('ticket_attachments', identifier(key))
    if not row:
        abort(404)
    get_ticket(row['ticket_id'], g.user)
    response = send_file(io.BytesIO(storage().read(row['storage_object_name'])), mimetype=row['content_type'],
                         download_name=row['original_filename'], max_age=0)
    response.headers['Cache-Control'] = 'private, no-store'
    response.headers['Content-Security-Policy'] = "default-src 'none'; sandbox"
    return response
