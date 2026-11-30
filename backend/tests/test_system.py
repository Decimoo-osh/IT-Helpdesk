"""Integration checks using real Flask requests, JSON persistence and Pillow."""
import io
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from PIL import Image
from backend.app import create_app
from backend.services.user_service import save_user
from backend.services.ticket_service import create_ticket
from backend.utils.helpers import store

PASSWORD = 'Test-Only-Password42!'


class CampusDeskFixture(unittest.TestCase):
    def setUp(self):
        test_root = Path(__file__).resolve().parents[1] / 'instance' / 'tests'
        test_root.mkdir(parents=True, exist_ok=True)
        self.temp = tempfile.TemporaryDirectory(dir=test_root)
        self.app = create_app({'TESTING': True, 'SECRET_KEY': 'test-key-' * 8,
            'LOCAL_DEV_MODE': True, 'DATA_DIR': self.temp.name,
            'WTF_CSRF_ENABLED': False, 'RATELIMIT_ENABLED': False})
        self.context = self.app.app_context()
        self.context.push()
        self.client = self.app.test_client()
        self.ids = {}
        for role, name in [('admin', 'Admin'), ('technician', 'Tech'), ('technician', 'Othertech'), ('requester', 'Student'), ('requester', 'Other')]:
            self.ids[name] = save_user({'full_name': name, 'email': name.lower() + '@campus.test', 'password': PASSWORD, 'role': role,
                                       'is_active': True, 'department': 'Computing'})
        self.app.test_cli_runner().invoke(args=['init-categories'])

    def tearDown(self):
        self.context.pop()
        self.temp.cleanup()

    def login(self, name='Admin'):
        return self.client.post('/login', data={'email': name.lower() + '@campus.test', 'password': PASSWORD})

    def user(self, name):
        return store().get('users', self.ids[name])

    def ticket(self):
        return create_ticket(self.user('Student'), {'subject': 'Projector is broken', 'description': 'The projector does not power on.', 'category_id': '0', 'building': 'Science', 'room_number': '201'})

    def action(self, key, action, **kwargs):
        return self.client.post('/tickets/' + key, data={'action': action, 'version': str(store().get('tickets', key)['version']), **kwargs})


class CampusDeskTests(CampusDeskFixture):
    def test_login_logout_and_deactivation(self):
        self.assertEqual(self.client.get('/').status_code, 302)
        self.assertIn(b'Unable to sign in', self.client.post('/login', data={'email': 'student@campus.test', 'password': 'bad'}).data)
        self.assertEqual(self.login('Student').status_code, 302)
        self.assertEqual(self.client.get('/').status_code, 200)
        user = self.user('Student')
        store().run(lambda tx: tx.set('users', user['id'], dict(user, is_active=False)))
        self.assertEqual(self.client.get('/').status_code, 302)
        self.login()
        self.assertEqual(self.client.get('/logout').status_code, 405)
        self.assertEqual(self.client.post('/logout').status_code, 302)

    def test_admin_pages_and_empty_states(self):
        self.login()
        for path in ('/', '/tickets', '/tickets/new', '/admin/categories', '/admin/reports', '/admin/audit-logs', '/admin/settings', '/notifications', '/profile', '/change-password', '/help', '/missing'):
            with self.subTest(path=path):
                self.assertEqual(self.client.get(path).status_code, 404 if path == '/missing' else 200)

    def test_full_ticket_lifecycle(self):
        key = self.ticket()
        self.login()
        self.assertEqual(self.action(key, 'save', status='In Progress', priority='High', notes='Private diagnostic details').status_code, 302)
        self.assertEqual(self.action(key, 'comment', message='We are checking the cable.').status_code, 302)
        self.assertEqual(self.action(key, 'save', status='Resolved', priority='High', resolution='Replaced the damaged power cable.').status_code, 302)
        self.login('Student')
        page = self.client.get('/tickets/' + key)
        self.assertNotIn(b'Private diagnostic details', page.data)
        self.assertIn(b'We are checking the cable.', page.data)
        self.assertEqual(self.action(key, 'status', status='Reopened').status_code, 302)
        self.login()
        self.assertEqual(self.action(key, 'save', status='In Progress', priority='High').status_code, 302)
        self.assertEqual(self.action(key, 'save', status='Resolved', priority='High', resolution='Replaced faulty power supply too.').status_code, 302)
        self.login('Student')
        self.assertEqual(self.action(key, 'status', status='Closed').status_code, 302)
        self.login()
        self.assertEqual(self.action(key, 'archive').status_code, 302)
        self.assertEqual(self.action(key, 'comment', message='Cannot change').status_code, 400)
        self.assertTrue(store().get('tickets', key)['archived'])

    def test_permissions_and_concurrency(self):
        key = self.ticket()
        self.login('Other')
        self.assertEqual(self.client.get('/tickets/' + key).status_code, 403)
        for path in ('/admin/reports', '/admin/categories', '/admin/audit-logs', '/admin/settings'):
            self.assertEqual(self.client.get(path).status_code, 403)
        self.login('Student')
        self.assertEqual(self.action(key, 'priority', priority='Critical').status_code, 403)
        self.assertEqual(self.action(key, 'save', status='In Progress', priority='High').status_code, 403)
        self.assertEqual(self.action(key, 'assign', assigned_to=self.ids['Tech']).status_code, 403)
        self.assertEqual(self.action(key, 'comment', message='Hidden', is_internal='on').status_code, 403)
        self.login('Tech')
        self.assertEqual(self.client.get('/tickets/' + key).status_code, 403)
        self.assertEqual(self.action(key, 'save', status='In Progress', priority='High').status_code, 403)
        self.assertEqual(self.action(key, 'accept').status_code, 403)
        self.assertEqual(self.action(key, 'escalate', message='Need help').status_code, 403)
        self.assertNotIn(b'Projector is broken', self.client.get('/user/tickets').data)
        self.login()
        stale = store().get('tickets', key)['version']
        self.assertEqual(self.action(key, 'save', status='In Progress', priority='High').status_code, 302)
        self.assertEqual(self.client.post('/tickets/' + key, data={'action': 'priority', 'priority': 'Critical', 'version': str(stale)}).status_code, 400)

    def test_submission_and_image_access(self):
        self.login('Student')
        image = io.BytesIO()
        Image.new('RGB', (10, 10), 'blue').save(image, 'PNG')
        image.seek(0)
        response = self.client.post('/tickets/new', data={'subject': 'Broken classroom projector', 'description': 'The display has stopped working.', 'category_id': '0', 'building': 'A', 'room_number': '202', 'image': (image, '../../image.png'), 'requester_id': self.ids['Other']})
        self.assertEqual(response.status_code, 302)
        ticket = store().query('tickets')[0]
        self.assertEqual(ticket['requester_id'], self.ids['Student'])
        attachment = store().query('ticket_attachments')[0]
        self.assertEqual(attachment['original_filename'], 'image.png')
        self.assertEqual(self.client.get('/attachments/' + attachment['id']).status_code, 200)
        self.login('Other')
        self.assertEqual(self.client.get('/attachments/' + attachment['id']).status_code, 403)

    def test_upload_formats_and_rejections(self):
        from backend.services.storage_service import validate_image
        from werkzeug.datastructures import FileStorage
        for fmt in ('JPEG', 'PNG', 'WEBP'):
            image = io.BytesIO()
            Image.new('RGB', (10, 10)).save(image, fmt)
            image.seek(0)
            self.assertTrue(validate_image(FileStorage(image, filename='test.' + fmt))[0])
        for raw in (b'fake image', b'x' * (1024 * 1024 + 1)):
            with self.assertRaises(ValueError):
                validate_image(FileStorage(io.BytesIO(raw), filename='fake.png'))
        image = io.BytesIO()
        Image.new('RGB', (10, 10)).save(image, 'GIF')
        image.seek(0)
        with self.assertRaises(ValueError):
            validate_image(FileStorage(image, filename='test.gif'))

    def test_notifications_ownership(self):
        self.ticket()
        self.login()
        note = store().query('notifications', [('user_id', '==', self.ids['Admin'])])[0]
        self.login('Other')
        self.assertEqual(self.client.post('/notifications', data={'notification_id': note['id']}).status_code, 403)
        self.login()
        self.assertEqual(self.client.post('/notifications', data={'notification_id': note['id']}).status_code, 302)
        self.assertTrue(store().get('notifications', note['id'])['is_read'])

    def test_last_admin_and_profile_privileges(self):
        with self.assertRaises(ValueError):
            save_user(dict(self.user('Admin'), role='requester'), user_id=self.ids['Admin'])
        self.login('Student')
        self.client.post('/profile', data={'full_name': 'Student Updated', 'department': 'Science', 'role': 'admin', 'is_active': 'false'})
        self.assertEqual(self.user('Student')['role'], 'requester')
        self.assertTrue(self.user('Student')['is_active'])

    def test_password_change_and_session_revocation(self):
        self.login('Student')
        other = self.app.test_client()
        other.post('/login', data={'email': 'student@campus.test', 'password': PASSWORD})
        response = self.client.post('/change-password', data={'current_password': PASSWORD, 'password': 'New-Strong-Password42!', 'confirm_password': 'New-Strong-Password42!'})
        self.assertEqual(response.status_code, 302)
        self.assertEqual(other.get('/').status_code, 302)

    def test_validation_csv_and_filters(self):
        key = self.ticket()
        self.login()
        ticket = store().get('tickets', key)
        store().run(lambda tx: tx.set('tickets', key, dict(ticket, subject='=HYPERLINK("bad")')))
        response = self.client.get('/admin/reports?export=csv')
        self.assertIn(b"'=HYPERLINK", response.data)
        self.assertIn(b'1 matching requests', self.client.get('/tickets?q=projector+is+broken').data)
        self.assertIn(b'0 matching requests', self.client.get('/tickets?status=Closed').data)
        self.assertEqual(self.client.get('/tickets?status=Fake').status_code, 400)
        self.assertEqual(self.client.get('/tickets?date_from=bad').status_code, 400)

    def test_upload_failure_and_transaction_cleanup(self):
        from backend.services.storage_service import storage
        from werkzeug.datastructures import FileStorage
        image = io.BytesIO()
        Image.new('RGB', (10, 10)).save(image, 'PNG')
        image.seek(0)
        data = {'subject': 'Broken projector', 'description': 'Something stopped working.', 'category_id': 'missing', 'building': 'A', 'room_number': '1'}
        with self.assertRaises(ValueError):
            create_ticket(self.user('Student'), data, FileStorage(image, filename='test.png'))
        self.assertEqual(list(storage().root.iterdir()), [])
        self.assertEqual(store().count('tickets'), 0)
        image.seek(0)
        with patch.object(storage(), 'upload', side_effect=RuntimeError('Cloud failure')):
            with self.assertRaises(RuntimeError):
                create_ticket(self.user('Student'), dict(data, category_id='0'), FileStorage(image, filename='test.png'))
        self.assertEqual(store().count('tickets'), 0)

    def test_csrf_and_rate_limit(self):
        app = create_app({'TESTING': True, 'SECRET_KEY': 'csrf-test-' * 8, 'LOCAL_DEV_MODE': True,
                          'DATA_DIR': self.temp.name, 'WTF_CSRF_ENABLED': True, 'RATELIMIT_ENABLED': True})
        client = app.test_client()
        self.assertEqual(client.post('/login', data={}).status_code, 400)
        import re
        token = re.search(r'name="csrf_token" value="([^"]+)"', client.get('/login').text).group(1)
        for _ in range(5):
            self.assertEqual(client.post('/login', data={'csrf_token': token, 'email': 'wrong', 'password': 'wrong'}).status_code, 200)
        self.assertEqual(client.post('/login', data={'csrf_token': token}).status_code, 429)

    def test_cursor_pagination_and_counts(self):
        for i in range(23):
            store().run(lambda tx, i=i: tx.set('tickets', f'ticket{i:03}', {'status': 'Open', 'archived': False}))
        first = store().query('tickets', limit=20)
        second = store().query('tickets', limit=20, after=first[-1]['id'])
        self.assertEqual(len(first), 20)
        self.assertEqual(len(second), 3)
        self.assertFalse({r['id'] for r in first} & {r['id'] for r in second})
        self.assertEqual(store().count('tickets', [('status', '==', 'Open')]), 23)

    def test_management_forms_and_settings(self):
        self.login()
        response = self.client.post('/admin/categories', data={'name': 'Test Equipment', 'description': 'Testing', 'is_active': 'on'})
        self.assertEqual(response.status_code, 302)
        self.assertEqual(store().count('categories'), 11)
        self.assertEqual(self.client.post('/admin/settings', data={'support_contact': 'Campus IT office', 'availability': 'Weekdays 8 AM to 5 PM'}).status_code, 302)
        self.assertIn(b'Weekdays 8 AM to 5 PM', self.client.get('/help').data)
        result = self.app.test_cli_runner().invoke(args=['init-admin', '--email', 'duplicate@campus.test', '--name', 'Duplicate', '--password', PASSWORD])
        self.assertNotEqual(result.exit_code, 0)

    def test_status_requirements_and_legacy_migration(self):
        key = self.ticket()
        self.login()
        self.assertEqual(self.action(key, 'save', status='Resolved', priority='Medium', resolution='Skip workflow').status_code, 400)
        self.assertEqual(self.action(key, 'save', status='Assigned', priority='Medium').status_code, 400)
        self.assertEqual(self.action(key, 'save', status='On Hold', priority='Medium').status_code, 400)
        self.assertEqual(self.action(key, 'save', status='In Progress', priority='Medium').status_code, 302)
        self.assertEqual(self.action(key, 'save', status='Resolved', priority='Medium', resolution='short').status_code, 400)

        assigned_key = self.ticket()
        hold_key = self.ticket()
        assigned_row = store().get('tickets', assigned_key)
        hold_row = store().get('tickets', hold_key)
        store().run(lambda tx: (
            tx.set('tickets', assigned_key, dict(assigned_row, status='Assigned', assigned_to=self.ids['Tech'], assigned_name='Tech')),
            tx.set('tickets', hold_key, dict(hold_row, status='On Hold', assigned_to=self.ids['Tech'], assigned_name='Tech')),
        ))
        result = self.app.test_cli_runner().invoke(args=['migrate-tickets'])
        self.assertEqual(result.exit_code, 0, result.output)
        self.assertIn('Migrated 2 legacy ticket(s).', result.output)
        migrated_assigned = store().get('tickets', assigned_key)
        migrated_hold = store().get('tickets', hold_key)
        self.assertEqual(migrated_assigned['status'], 'Open')
        self.assertEqual(migrated_assigned['legacy_status'], 'Assigned')
        self.assertEqual(migrated_assigned['handled_by'], 'Administrator')
        self.assertEqual(migrated_assigned['assigned_name'], 'Tech')
        self.assertEqual(migrated_hold['status'], 'In Progress')
        self.assertEqual(migrated_hold['legacy_status'], 'On Hold')
        history = store().query('ticket_history', [('ticket_id', '==', assigned_key)], limit=10)
        self.assertTrue(any('Assigned to Open' in entry['action'] for entry in history))
        self.assertEqual(len(history), 2)

    def test_xss_and_request_size(self):
        key = self.ticket()
        self.login('Student')
        self.action(key, 'comment', message='<script>alert(1)</script>')
        response = self.client.get('/tickets/' + key)
        self.assertNotIn(b'<script>alert(1)</script>', response.data)
        self.assertIn(b'&lt;script&gt;', response.data)
        self.assertEqual(response.headers['X-Content-Type-Options'], 'nosniff')
        self.assertEqual(response.headers['Cache-Control'], 'no-store')
        response = self.client.post('/tickets/new', data={'description': 'x' * (2 * 1024 * 1024 + 1)})
        self.assertEqual(response.status_code, 413)


if __name__ == '__main__':
    unittest.main()
