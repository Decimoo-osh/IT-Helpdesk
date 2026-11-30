import csv
import io
from datetime import datetime
from flask import Blueprint, render_template, request, redirect, url_for, g, flash, Response
from backend.utils.decorators import roles
from backend.utils.helpers import store, new_id, now, audit
from backend.utils import validators as v
from backend.routes.tickets import filters_for
from backend.services.ticket_service import STATUSES, LEGACY_STATUSES

bp = Blueprint('admin', __name__, url_prefix='/admin')


@bp.route('/categories', methods=['GET', 'POST'])
@roles('admin')
def categories():
    if request.method == 'POST':
        key = v.identifier(request.form['id']) if request.form.get('id') else new_id()
        name = v.text(request.form.get('name'), 'Name', 2, 100)
        description = v.text(request.form.get('description'), 'Description', 0, 500)
        def commit(tx):
            old = tx.get('categories', key)
            tx.set('categories', key, {'name': name, 'description': description, 'is_active': request.form.get('is_active') == 'on',
                                      'created_at': old['created_at'] if old else now(), 'updated_at': now()})
            audit(tx, g.user['id'], 'Category saved', key, 'category')
        store().run(commit)
        flash('Category saved.', 'success')
        return redirect(url_for('admin.categories'))
    rows = store().query('categories', limit=100)
    return render_template('admin/categories.html', categories=rows,
                           volumes={c['id']: store().count('tickets', [('category_id', '==', c['id'])]) for c in rows})


@bp.get('/reports')
@roles('admin')
def reports():
    filters = filters_for(g.user, request.args)
    rows = store().query('tickets', filters, limit=1000)
    total = store().count('tickets', filters)
    if request.args.get('export') == 'csv':
        output = io.StringIO(newline='')
        writer = csv.writer(output)
        fields = ('ticket_number', 'subject', 'requester_name', 'category_name', 'department', 'building', 'room_number', 'priority', 'status', 'handled_by', 'created_at', 'resolved_at')
        writer.writerow(fields)
        for row in rows:
            values = []
            for field in fields:
                raw = row.get(field)
                if field == 'status':
                    raw = LEGACY_STATUSES.get(raw, raw)
                elif field == 'handled_by':
                    raw = raw or 'Administrator'
                value = str(raw or '')
                if value.lstrip().startswith(('=', '+', '-', '@', '\t', '\r', '\n')):
                    value = "'" + value
                values.append(value)
            writer.writerow(values)
        return Response(output.getvalue(), mimetype='text/csv', headers={'Content-Disposition': 'attachment; filename=campusdesk-tickets.csv'})
    counts = {s: store().count('tickets', filters + [('status', '==', s)]) for s in STATUSES}
    durations = [(datetime.fromisoformat(t['resolved_at']) - datetime.fromisoformat(t['created_at'])).total_seconds() / 3600 for t in rows if t.get('resolved_at')]
    return render_template('admin/reports.html', total=total, counts=counts, sample=len(rows),
                           average=round(sum(durations) / len(durations), 1) if durations else None,
                           categories=store().query('categories', limit=100))


@bp.get('/audit-logs')
@roles('admin')
def audit_logs():
    filters = []
    if request.args.get('q'):
        filters.append(('target_id', '==', request.args['q'][:100]))
    rows = store().query('audit_logs', filters, limit=31, after=request.args.get('after'))
    return render_template('admin/audit_logs.html', logs=rows[:30], next_cursor=rows[29]['id'] if len(rows) > 30 else None)


@bp.route('/settings', methods=['GET', 'POST'])
@roles('admin')
def settings():
    if request.method == 'POST':
        row = {'support_contact': v.text(request.form.get('support_contact'), 'Support contact', 3, 200),
               'availability': v.text(request.form.get('availability'), 'Availability', 3, 200)}
        def commit(tx):
            tx.set('settings', 'general', row)
            audit(tx, g.user['id'], 'Support settings updated', 'general', 'settings')
        store().run(commit)
        flash('Support settings updated.', 'success')
        return redirect(url_for('admin.settings'))
    return render_template('admin/settings.html')
