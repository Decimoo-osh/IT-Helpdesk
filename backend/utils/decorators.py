from functools import wraps
from flask import g, abort, redirect, url_for


def login_required(fn):
    @wraps(fn)
    def wrapped(*args, **kwargs):
        if not g.user:
            return redirect(url_for('auth.login'))
        return fn(*args, **kwargs)
    return wrapped


def roles(*allowed):
    def decorate(fn):
        @wraps(fn)
        @login_required
        def wrapped(*args, **kwargs):
            if g.user['role'] not in allowed:
                abort(403)
            return fn(*args, **kwargs)
        return wrapped
    return decorate
