import secrets
from flask import Blueprint, render_template, request, redirect, url_for, session, g, flash
from werkzeug.security import check_password_hash, generate_password_hash
from backend.utils.decorators import login_required
from backend.utils.security import limiter
from backend.utils.helpers import store, audit, now
from backend.utils import validators as v
from backend.services.user_service import find_email, register_user

bp = Blueprint('auth', __name__)
DUMMY_HASH = generate_password_hash(secrets.token_urlsafe(24))


@bp.route('/register', methods=['GET', 'POST'])
@limiter.limit('5 per hour', methods=['POST'])
def register():
    error = None
    if request.method == 'POST':
        try:
            register_user(request.form)
        except ValueError as exc:
            error = str(exc)
        else:
            flash('Account created successfully. You can sign in now.', 'success')
            return redirect(url_for('auth.login'))
    return render_template('auth/register.html', error=error), 400 if error else 200


@bp.route('/login', methods=['GET', 'POST'])
@limiter.limit('5 per minute', methods=['POST'])
def login():
    error = None
    if request.method == 'POST':
        user = find_email(request.form.get('email', '').strip().lower()[:254])
        valid = check_password_hash(user['password_hash'] if user else DUMMY_HASH, request.form.get('password', '')[:129])
        if valid and user and user['is_active']:
            session.clear()
            session.update(user_id=user['id'], version=user['session_version'])
            session.permanent = True
            if user['role'] == 'admin':
                store().run(lambda tx: audit(tx, user['id'], 'Administrator signed in', user['id'], 'user'))
            return redirect(url_for('main.dashboard'))
        error = 'Unable to sign in with these credentials.'
    return render_template('auth/login.html', error=error)


@bp.post('/logout')
@login_required
def logout():
    session.clear()
    return redirect(url_for('auth.login'))


@bp.route('/profile', methods=['GET', 'POST'])
@login_required
def profile():
    if request.method == 'POST':
        name = v.text(request.form.get('full_name'), 'Full name', 2, 100)
        department = v.text(request.form.get('department'), 'Department', 0, 100)
        def commit(tx):
            user = tx.get('users', g.user['id'])
            user.update(full_name=name, department=department, updated_at=now())
            tx.set('users', user['id'], user)
            audit(tx, user['id'], 'Profile updated', user['id'], 'user')
        store().run(commit)
        flash('Profile updated.', 'success')
        return redirect(url_for('auth.profile'))
    return render_template('profile.html')


@bp.route('/change-password', methods=['GET', 'POST'])
@login_required
@limiter.limit('5 per minute', methods=['POST'])
def change_password():
    if request.method == 'POST':
        if not check_password_hash(g.user['password_hash'], request.form.get('current_password', '')):
            raise ValueError('Current password is incorrect.')
        password = v.password(request.form.get('password', ''))
        if password != request.form.get('confirm_password'):
            raise ValueError('Passwords do not match.')
        hashed = generate_password_hash(password)
        def commit(tx):
            user = tx.get('users', g.user['id'])
            if user['session_version'] != g.user['session_version']:
                raise ValueError('Account changed. Sign in again.')
            user.update(password_hash=hashed, session_version=user['session_version'] + 1, updated_at=now())
            tx.set('users', user['id'], user)
            audit(tx, user['id'], 'Password changed', user['id'], 'user')
        store().run(commit)
        session.clear()
        flash('Password changed. Sign in again.', 'success')
        return redirect(url_for('auth.login'))
    return render_template('auth/change_password.html')
