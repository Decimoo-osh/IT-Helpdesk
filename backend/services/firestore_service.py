"""Shared storage interface. Cloud failures propagate; there is no fallback."""
from google.cloud import firestore
from google.cloud.firestore_v1.base_query import FieldFilter


class CloudTransaction:
    def __init__(self, store, transaction):
        self.store, self.transaction, self.pending = store, transaction, []

    def get(self, collection, key):
        snap = self.store.db.collection(collection).document(key).get(transaction=self.transaction)
        return snap.to_dict() if snap.exists else None

    def query(self, collection, filters=(), limit=50, after=None, descending=True):
        return [s.to_dict() for s in self.store.build(collection, filters, limit, after, descending).stream(transaction=self.transaction)]

    def set(self, collection, key, value):
        self.pending.append((self.store.db.collection(collection).document(key), dict(value, id=key)))


class FirestoreStore:
    def __init__(self, project):
        self.db = firestore.Client(project=project)

    def build(self, collection, filters=(), limit=None, after=None, descending=True):
        query = self.db.collection(collection)
        for field, op, value in filters:
            if field == 'id':
                field, value = '__name__', self.db.collection(collection).document(value)
            query = query.where(filter=FieldFilter(field, op, value))
        query = query.order_by('__name__', direction='DESCENDING' if descending else 'ASCENDING')
        if after:
            query = query.start_after({'__name__': self.db.collection(collection).document(after)})
        return query.limit(limit) if limit else query

    def get(self, collection, key):
        snap = self.db.collection(collection).document(key).get()
        return snap.to_dict() if snap.exists else None

    def query(self, collection, filters=(), limit=50, after=None, descending=True):
        return [s.to_dict() for s in self.build(collection, filters, limit, after, descending).stream()]

    def count(self, collection, filters=()):
        query = self.db.collection(collection)
        for field, op, value in filters:
            if field == 'id':
                field, value = '__name__', self.db.collection(collection).document(value)
            query = query.where(filter=FieldFilter(field, op, value))
        return query.count().get()[0][0].value

    def run(self, callback):
        @firestore.transactional
        def execute(transaction):
            tx = CloudTransaction(self, transaction)
            result = callback(tx)
            for ref, value in tx.pending:
                transaction.set(ref, value)
            return result
        return execute(self.db.transaction())
