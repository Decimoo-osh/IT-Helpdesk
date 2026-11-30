from backend.utils.helpers import new_id, now


def notify(tx, recipients, actor, ticket, message):
    for user_id in set(recipients) - {actor, None, ''}:
        tx.set('notifications', new_id(), {'user_id': user_id, 'ticket_id': ticket['id'],
               'title': ticket['ticket_number'], 'message': message, 'is_read': False, 'created_at': now()})
