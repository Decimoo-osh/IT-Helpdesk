from datetime import datetime, timezone, timedelta
from flask import Blueprint, render_template, g, request, redirect, url_for, abort, flash
from backend.utils.helpers import store
from backend.utils.decorators import login_required
from backend.utils.validators import identifier
from backend.services.ticket_service import visible_filters, STATUSES

bp = Blueprint('main', __name__)
ACTIVE_STATUSES = tuple(s for s in STATUSES if s != 'Closed')


def personal_ticket_page(history=False):
    """Query one ownership-scoped page; history uses the original tickets."""
    from backend.routes.tickets import filters_for
    allowed = {key: request.args.get(key, '') for key in ('q', 'category_id', 'date_from', 'date_to')}
    # Reuse validated search/date filters, but never accept identity or archive overrides.
    filters = [f for f in filters_for({'role': 'requester', 'id': g.user['id']}, allowed) if f[0] != 'archived']
    status = request.args.get('status', '')
    if not history and status and status not in ACTIVE_STATUSES:
        raise ValueError('Choose an active ticket status.')
    filters.append(('status', '==', 'Closed') if history else
                   ('status', '==', status) if status else ('status', 'in', list(ACTIVE_STATUSES)))
    after = request.args.get('after')
    if after:
        identifier(after)
    rows = store().query('tickets', filters, limit=21, after=after)
    return render_template('user/ticket_history.html' if history else 'user/my_tickets.html',
        tickets=rows[:20], history_view=history, active_statuses=ACTIVE_STATUSES,
        total=store().count('tickets', filters),
        completed_total=store().count('tickets', [('requester_id', '==', g.user['id']), ('status', '==', 'Closed')]) if history else None,
        categories=store().query('categories', limit=100),
        next_cursor=rows[19]['id'] if len(rows) > 20 else None)


@bp.get('/user/tickets')
@login_required
def my_tickets():
    return personal_ticket_page()


@bp.get('/user/ticket-history')
@login_required
def ticket_history():
    return personal_ticket_page(history=True)


@bp.get('/')
@login_required
def dashboard():
    if g.user['role'] != 'admin':
        filters = [('requester_id', '==', g.user['id'])]
        counts = {s: store().count('tickets', filters + [('status', '==', s)]) for s in STATUSES}
        local_time = datetime.now(timezone(timedelta(hours=8)))
        return render_template('user/dashboard.html', counts=counts, total=sum(counts.values()),
            today=local_time.strftime('%b %d, %Y'), history_view=False,
            tickets=store().query('tickets', filters, limit=6),
            recent_notifications=store().query('notifications', [('user_id', '==', g.user['id'])], limit=5))
    filters = visible_filters(g.user) + [('archived', '==', False)]
    counts = {s: store().count('tickets', filters + [('status', '==', s)]) for s in STATUSES}
    total = sum(counts.values())
    categories = store().query('categories', limit=100)
    volumes = [(c['name'], store().count('tickets', filters + [('category_id', '==', c['id'])])) for c in categories]
    volumes.sort(key=lambda pair: pair[1], reverse=True)
    colors = ['#1677ff', '#f59e0b', '#16a34a', '#64748b', '#f97316']
    stops, position = [], 0
    for (status, count), color in zip(counts.items(), colors):
        end = position + count / total * 100 if total else 0
        stops.append(f'{color} {position:.3f}% {end:.3f}%')
        position = end
    local_time = datetime.now(timezone(timedelta(hours=8)))
    greeting = 'Good morning' if local_time.hour < 12 else 'Good afternoon' if local_time.hour < 18 else 'Good evening'
    return render_template('dashboard.html', counts=counts, total=total, volumes=volumes[:5],
                           chart=', '.join(stops) if total else '#e2e8f0 0% 100%', colors=colors,
                           greeting=greeting, today=local_time.strftime('%b %d, %Y'),
                           tickets=store().query('tickets', filters, limit=6))


@bp.route('/notifications', methods=['GET', 'POST'])
@login_required
def notifications():
    if request.method == 'POST':
        key = request.form.get('notification_id')
        def commit(tx):
            rows = [tx.get('notifications', identifier(key))] if key else tx.query('notifications', [('user_id', '==', g.user['id']), ('is_read', '==', False)], limit=100)
            for row in rows:
                if not row or row['user_id'] != g.user['id']:
                    abort(403)
                row['is_read'] = True
                tx.set('notifications', row['id'], row)
        store().run(commit)
        flash('Notifications marked as read (up to 100).', 'success')
        return redirect(url_for('main.notifications'))
    rows = store().query('notifications', [('user_id', '==', g.user['id'])], limit=21, after=request.args.get('after'))
    return render_template('notifications.html', notifications=rows[:20], next_cursor=rows[19]['id'] if len(rows) > 20 else None)


@bp.get('/help')
@login_required
def help_page():
    return render_template('help.html')
