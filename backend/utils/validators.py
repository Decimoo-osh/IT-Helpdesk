import re


def text(value, label, minimum=1, maximum=200):
    value = (value or '').strip()
    if not minimum <= len(value) <= maximum:
        raise ValueError(f'{label} must contain {minimum}–{maximum} characters.')
    return value


def email(value):
    value = text(value, 'Email', 3, 254).lower()
    if not re.fullmatch(r'[^\s@]+@[^\s@]+\.[^\s@]+', value):
        raise ValueError('Enter a valid email address.')
    return value


def password(value):
    if not 12 <= len(value) <= 128 or not all((re.search(r'[A-Z]', value), re.search(r'[a-z]', value), re.search(r'\d', value), re.search(r'[^\w\s]', value))):
        raise ValueError('Use 12–128 characters with uppercase, lowercase, a number, and a symbol.')
    return value


def identifier(value):
    if not re.fullmatch(r'[A-Za-z0-9_-]{1,100}', value or ''):
        raise ValueError('Invalid record identifier.')
    return value
