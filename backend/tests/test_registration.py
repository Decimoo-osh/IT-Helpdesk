import re
from concurrent.futures import ThreadPoolExecutor
from backend.tests.test_system import CampusDeskFixture, PASSWORD
from backend.services.user_service import register_user, save_user, find_email
from backend.utils.helpers import store


class RegistrationTests(CampusDeskFixture):
    def payload(self, **changes):
        return dict(first_name='Jamie', last_name='Student', email='jamie@campus.test',
                    requester_type='Student', identification_number='2026-001', department='Science',
                    password=PASSWORD, confirm_password=PASSWORD, **changes)

    def test_public_registration_fixed_permissions_and_login(self):
        self.assertEqual(self.client.get('/register').status_code, 200)
        response = self.client.post('/register', data=self.payload(role='admin', is_active='false'))
        self.assertEqual(response.status_code, 302)
        user = find_email('jamie@campus.test')
        self.assertEqual(user['role'], 'requester')
        self.assertTrue(user['is_active'])
        self.assertNotEqual(user['password_hash'], PASSWORD)
        response = self.client.post('/login', data={'email': user['email'], 'password': PASSWORD})
        self.assertEqual(response.status_code, 302)
        self.assertIn(b'Submit Ticket', self.client.get('/').data)

    def test_duplicate_email_and_id_and_validation(self):
        data = self.payload()
        self.client.post('/register', data=data)
        self.assertEqual(self.client.post('/register', data=dict(data, email='JAMIE@CAMPUS.TEST', identification_number='OTHER')).status_code, 400)
        self.assertEqual(self.client.post('/register', data=dict(data, email='different@campus.test', identification_number='2026-001')).status_code, 400)
        self.assertEqual(self.client.post('/register', data=dict(data, requester_type='technician')).status_code, 400)
        self.assertEqual(self.client.post('/register', data=dict(data, confirm_password='wrong')).status_code, 400)
        self.assertEqual(self.client.post('/register', data=dict(data, first_name='')).status_code, 400)
        self.assertNotIn(PASSWORD.encode(), self.client.post('/register', data=dict(data, confirm_password='wrong')).data)
        self.app.config['REGISTRATION_EMAIL_DOMAINS'] = ('ua.edu.ph',)
        self.assertEqual(self.client.post('/register', data=dict(data, email='other@example.com')).status_code, 400)

    def test_staff_cannot_choose_technician(self):
        self.client.post('/register', data=dict(self.payload(), requester_type='Staff', role='technician'))
        user = find_email('jamie@campus.test')
        self.assertEqual(user['requester_type'], 'Staff')
        self.assertEqual(user['role'], 'requester')

    def test_registration_duplicate_race(self):
        def attempt():
            with self.app.app_context():
                try:
                    register_user(self.payload())
                    return True
                except ValueError:
                    return False
        with ThreadPoolExecutor(max_workers=2) as executor:
            results = list(executor.map(lambda _: attempt(), range(2)))
        self.assertEqual(results.count(True), 1)
        self.assertEqual(store().count('users', [('normalized_email', '==', 'jamie@campus.test')]), 1)

    def test_removed_routes_sidebar_and_existing_records(self):
        self.login()
        page = self.client.get('/').text
        sidebar = page.split('<aside', 1)[1].split('</aside>', 1)[0]
        self.assertIn('All Tickets', sidebar)
        for forbidden in ('ticket-nav', 'Submit Ticket', '/admin/users', 'Archived Tickets'):
            self.assertNotIn(forbidden, sidebar)
        for path in ('/admin/users', '/admin/users/new', '/admin/users/' + self.ids['Student'] + '/edit'):
            self.assertEqual(self.client.get(path).status_code, 404)
            self.assertEqual(self.client.post(path, data={'role': 'admin'}).status_code, 404)
        self.assertEqual(store().count('users'), 5)
        self.assertIn(b'Create Ticket', self.client.get('/tickets').data)
        self.assertIn(b'Archived tickets', self.client.get('/tickets').data)

    def test_single_admin_including_inactive_and_technician_cli(self):
        user = self.user('Admin')
        store().run(lambda tx: tx.set('users', user['id'], dict(user, is_active=False)))
        with self.assertRaises(ValueError):
            save_user({'full_name': 'Second Admin', 'email': 'second@campus.test', 'role': 'admin', 'password': PASSWORD, 'is_active': True})
        runner = self.app.test_cli_runner()
        result = runner.invoke(args=['init-admin', '--email', 'second@campus.test', '--name', 'Second', '--password', PASSWORD])
        self.assertNotEqual(result.exit_code, 0)
        result = runner.invoke(args=['create-technician', '--email', 'newtech@campus.test', '--name', 'New Tech', '--department', 'IT', '--password', PASSWORD])
        self.assertEqual(result.exit_code, 0, result.output)
        self.assertEqual(find_email('newtech@campus.test')['role'], 'technician')

    def test_action_menu_targets_and_archive_post(self):
        key = self.ticket()
        self.login()
        page = self.client.get('/').text
        self.assertIn('data-ticket-menu=', page)
        self.assertNotIn('#assign-technician', page)
        self.assertIn('#change-priority', page)
        self.assertIn('#update-status', page)
        detail = self.client.get('/tickets/' + key).text
        self.assertNotIn('id="assign-technician"', detail)
        self.assertIn('Handled by:</strong> Administrator', detail)
        self.assertIn('id="ticket-save-form"', detail)
        self.assertIn('id="change-priority"', detail)
        self.assertIn('id="update-status"', detail)
        self.assertIn('Save Changes', detail)
        ticket = store().get('tickets', key)
        store().run(lambda tx: tx.set('tickets', key, dict(ticket, status='Resolved')))
        page = self.client.get('/').text
        self.assertIn('Archive Ticket', page)
        self.assertIn('data-confirm=', page)
        self.assertEqual(self.action(key, 'archive').status_code, 302)
        self.assertNotIn(ticket['subject'], self.client.get('/tickets').text)
        self.assertIn(ticket['subject'], self.client.get('/tickets?archived=true').text)

    def test_registration_csrf_and_rate_limit(self):
        from backend.app import create_app
        app = create_app({'TESTING': True, 'SECRET_KEY': 'csrf-register-' * 4, 'LOCAL_DEV_MODE': True,
                          'DATA_DIR': self.temp.name, 'WTF_CSRF_ENABLED': True, 'RATELIMIT_ENABLED': True})
        client = app.test_client()
        self.assertEqual(client.post('/register', data=self.payload()).status_code, 400)
        token = re.search(r'name="csrf_token" value="([^"]+)"', client.get('/register').text).group(1)
        for _ in range(5):
            self.assertEqual(client.post('/register', data={'csrf_token': token}).status_code, 400)
        self.assertEqual(client.post('/register', data={'csrf_token': token}).status_code, 429)


