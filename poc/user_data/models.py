"""The table that tracks each user deletion, so a crashed deletion can be finished later."""

from ..db import Timestamp, db

STATES = ("requested", "collected", "search_cleaned", "db_deleted", "done")
"""The steps of a deletion, in order. ``state`` is the last step that finished."""


class UserDeletion(db.Model, Timestamp):
    """One user deletion and how far it got.

    For example, after a crash while running the SQL:
        UserDeletion(user_id=42, state="search_cleaned", attempts=1,
                     last_error="OperationalError in delete_from_database",
                     row_ids={"accounts_user": [42], "posts": [7, 9], ...})

    The row stays when the deletion is done. It only holds ids, like the
    anonymized account row it points to.
    """

    __tablename__ = "accounts_user_deletion"

    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey("accounts_user.id"), nullable=False)
    state = db.Column(db.String(32), nullable=False, default="requested")
    row_ids = db.Column(db.JSON)
    attempts = db.Column(db.Integer, nullable=False, default=0)
    last_error = db.Column(db.String(255))
