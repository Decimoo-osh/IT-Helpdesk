"""Offline SDK contract checks; these are not live Firestore integration tests."""
import unittest
from google.auth.credentials import AnonymousCredentials
from google.cloud import firestore
from backend.services.firestore_service import FirestoreStore, CloudTransaction


class FirestoreAdapterTests(unittest.TestCase):
    def setUp(self):
        self.store = FirestoreStore.__new__(FirestoreStore)
        self.store.db = firestore.Client(project='offline-validation', credentials=AnonymousCredentials())

    def test_authorized_query_with_cursor_and_date_bounds(self):
        query = self.store.build('tickets', [('visible_to', 'array_contains', 'technician'),
            ('archived', '==', False), ('id', '>=', '20261130'), ('id', '<=', '20261130z')],
            limit=21, after='20261130120000000000abc')
        proto = query._to_protobuf()
        self.assertEqual(proto.order_by[0].field.field_path, '__name__')
        self.assertEqual(proto.limit, 21)
        self.assertTrue(proto.start_at.values[0].reference_value.endswith('/tickets/20261130120000000000abc'))
        fields = [f.field_filter.field.field_path for f in proto.where.composite_filter.filters]
        self.assertEqual(fields, ['visible_to', 'archived', '__name__', '__name__'])

    def test_transaction_writes_are_buffered_until_reads_complete(self):
        tx = CloudTransaction(self.store, object())
        tx.set('tickets', 'test-id', {'subject': 'Test'})
        ref, row = tx.pending[0]
        self.assertEqual(ref.path, 'tickets/test-id')
        self.assertEqual(row['id'], 'test-id')
        self.assertEqual(row['subject'], 'Test')

    def test_personal_active_status_query_is_bounded(self):
        query = self.store.build('tickets', [('requester_id', '==', 'owner'),
            ('status', 'in', ['Open', 'In Progress', 'Reopened', 'Resolved'])], limit=21)
        proto = query._to_protobuf()
        self.assertEqual(proto.limit, 21)
        self.assertEqual(proto.where.composite_filter.filters[0].field_filter.field.field_path, 'requester_id')
        self.assertEqual(len(proto.where.composite_filter.filters[1].field_filter.value.array_value.values), 4)


if __name__ == '__main__':
    unittest.main()
