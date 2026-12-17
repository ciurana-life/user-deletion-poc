"""What this package does when a user is deleted.

The user's applications and tokens are deleted by the generated SQL (both
tables have the "delete" policy). Before that, a blocker checks that no other
user uses one of the user's applications: deleting the application would
delete their tokens too, and break their integrations without warning.
"""

from poc.db import db

from .models import Client, Token


def find_apps_used_by_other_users(user_id):
    """Return the names of the user's applications that other users have authorized.

    For example: ["Lab sync"]
    """
    query = (
        db.select(Client.name)
        .join(Token, Token.client_id == Client.client_id)
        .where(Client.user_id == user_id)
        .where(Token.user_id != user_id)
        .distinct()
        .order_by(Client.name)
    )
    return list(db.session.scalars(query))


def owns_apps_used_by_other_users(user_id):
    """Blocker: return a message when the user owns an application that other users use."""
    app_names = find_apps_used_by_other_users(user_id)
    if not app_names:
        return None

    names = ", ".join(app_names)
    return (
        f"You own OAuth applications that other users use: {names}. "
        "Delete them first in Applications settings."
    )
