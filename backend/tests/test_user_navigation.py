import re
from flask import template_rendered
from backend.tests.test_system import CampusDeskFixture
from backend.services.ticket_service import create_ticket
from backend.utils.helpers import store


class UserNavigationTests(CampusDeskFixture):
    def record(self, subject, status, owner='Student', archived=False):
        key = create_ticket(self.user(owner), {'subject': subject, 'description': 'Test a personal support request.',
            'category_id': '0', 'building': 'Science', 'room_number': '201'})
        ticket = store().get('tickets', key)
        store().run(lambda tx: tx.set('tickets', key, dict(ticket, status=status, archived=archived,
            resolution='Issue resolved.' if status in ('Resolved', 'Closed') else '',
            resolved_at=ticket['created_at'] if status in ('Resolved', 'Closed') else None,
            closed_at=ticket['created_at'] if status == 'Closed' else None)))
        return key

    def test_separate_pages_status_membership_and_ownership(self):
        for status in ('Open', 'In Progress', 'Reopened', 'Resolved', 'Closed'):
            self.record('Own request ' + status, status)
        self.record('Archived completed request', 'Closed', archived=True)
        self.record('Other private completed request', 'Closed', owner='Other')
        self.login('Student')
        active = self.client.get('/user/tickets')
        history = self.client.get('/user/ticket-history?requester_id=' + self.ids['Other'])
        self.assertEqual(active.status_code, 200)
        self.assertEqual(history.status_code, 200)
        for status in ('Open', 'In Progress', 'Reopened', 'Resolved'):
            self.assertIn(('Own request ' + status).encode(), active.data)
            self.assertNotIn(('Own request ' + status).encode(), history.data)
        self.assertNotIn(b'Own request Closed', active.data)
        self.assertIn(b'Own request Closed', history.data)
        self.assertIn(b'Archived completed request', history.data)
        self.assertNotIn(b'Other private completed request', history.data)
        self.assertIn(b'2 completed tickets', history.data)
        self.assertNotIn(b'<form method="post" action="/tickets/', history.data)

    def test_sidebar_headings_and_explicit_links(self):
        self.login('Student')
        for path, title in [('/user/tickets', 'My Tickets'), ('/user/ticket-history', 'Ticket History')]:
            page = self.client.get(path).text
            self.assertIn('<h1>' + title + '</h1>', page)
            sidebar = page.split('<aside', 1)[1].split('</aside>', 1)[0]
            active = re.findall(r'<a class="nav-item active"[^>]*>.*?<span>(.*?)</span>', sidebar)
            self.assertEqual(active, [title])
            self.assertNotIn('data-bs-toggle', sidebar)
        page = self.client.get('/').text
        overview = page.split('id="support-overview"', 1)[1].split('</section>', 1)[0]
        for bad in ('<a ', 'onclick', 'stretched-link', 'data-bs-toggle'):
            self.assertNotIn(bad, overview)
        self.assertIn('href="/user/tickets"', page)
        self.assertIn('href="/user/ticket-history"', page)
        self.assertIn('Recent Notifications', page)
        self.assertEqual(self.client.get('/tickets?status=Closed').location, '/user/ticket-history')

    def test_filters_and_cursor_preservation(self):
        for i in range(23):
            self.record('Completed request ' + str(i), 'Closed')
        self.record('Still awaiting confirmation', 'Resolved')
        self.login('Student')
        page = self.client.get('/user/ticket-history?category_id=0&date_from=2000-01-01').text
        link = re.search(r'href="([^"]*after=[^"]*)"', page).group(1).replace('&amp;', '&')
        self.assertIn('category_id=0', link)
        self.assertIn('date_from=2000-01-01', link)
        second = self.client.get(link).text
        self.assertEqual(second.count('class="subject-cell"'), 3)
        filtered = self.client.get('/user/ticket-history?q=Completed+request+5').text
        self.assertEqual(filtered.count('class="subject-cell"'), 1)
        self.assertIn('Still awaiting confirmation', self.client.get('/user/tickets?status=Resolved').text)
        self.assertEqual(self.client.get('/user/tickets?status=Closed').status_code, 400)
        empty_history = self.client.get('/user/ticket-history?date_to=2000-01-01').text
        self.assertNotIn('class="subject-cell"', empty_history)
        self.assertIn('0 matching filters', empty_history)

    def test_confirmation_moves_record_without_duplication(self):
        key = self.record('Confirm my resolved request', 'Resolved')
        self.login('Student')
        self.assertIn('Confirm my resolved request', self.client.get('/user/tickets').text)
        self.assertEqual(self.action(key, 'status', status='Reopened').status_code, 302)
        self.assertIn('Confirm my resolved request', self.client.get('/user/tickets').text)
        # Existing lifecycle test covers administrator troubleshooting after reopening.
        ticket = store().get('tickets', key)
        store().run(lambda tx: tx.set('tickets', key, dict(ticket, status='Resolved', resolution='Issue resolved again.', resolved_at=ticket['created_at'])))
        self.assertEqual(self.action(key, 'status', status='Closed').status_code, 302)
        self.assertNotIn('Confirm my resolved request', self.client.get('/user/tickets').text)
        self.assertIn('Confirm my resolved request', self.client.get('/user/ticket-history').text)
        self.assertEqual(store().count('tickets'), 1)
        detail = self.client.get('/tickets/' + key).text
        self.assertIn('id="activity-timeline"', detail)
        self.assertIn('Back to Ticket History', detail)
        self.login('Other')
        self.assertNotIn('Confirm my resolved request', self.client.get('/user/ticket-history').text)
        self.assertEqual(self.client.get('/tickets/' + key).status_code, 403)

    def test_dashboard_uses_all_personal_records_including_archived(self):
        self.record('Own open ticket', 'Open')
        self.record('Own in progress ticket', 'In Progress')
        self.record('Own resolved ticket', 'Resolved')
        self.record('Own archived ticket', 'Closed', archived=True)
        self.record('Other open ticket', 'Open', owner='Other')
        contexts = []
        def capture(sender, template, context, **extra):
            contexts.append(context)
        self.login('Student')
        with template_rendered.connected_to(capture, self.app):
            self.client.get('/')
        self.assertEqual(contexts[0]['total'], 4)
        self.assertEqual(contexts[0]['counts']['Open'], 1)
        self.assertEqual(contexts[0]['counts']['Resolved'], 1)

    def test_personal_routes_require_login(self):
        for path in ('/user/tickets', '/user/ticket-history'):
            self.assertEqual(self.client.get(path).status_code, 302)
