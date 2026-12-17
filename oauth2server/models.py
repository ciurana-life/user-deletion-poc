"""OAuth applications and tokens, with the same foreign keys as invenio-oauth2server.

``Token.client_id`` has ``ondelete="CASCADE"``, like in Invenio: deleting an
application deletes every token issued for it, also the tokens of other users.
That is why the deletion of an application owner is blocked while other users
still use the application (see ``user_data``).
"""

from poc.db import db
from poc.models import User


class Client(db.Model):
    """An OAuth application, owned by the user who registered it."""

    __tablename__ = "oauth2server_client"
    __user_data__ = "delete"

    client_id = db.Column(db.String(255), primary_key=True, info={"user_data": "keep"})
    name = db.Column(db.String(40), info={"user_data": "keep"})
    description = db.Column(db.Text, info={"user_data": "keep"})
    website = db.Column(db.String(255), info={"user_data": "keep"})
    user_id = db.Column(db.Integer, db.ForeignKey(User.id, ondelete="CASCADE"), nullable=True)
    client_secret = db.Column(db.String(255), info={"user_data": "scrub"})
    is_internal = db.Column(db.Boolean, default=False, info={"user_data": "keep"})


class Token(db.Model):
    """A token that lets an application act for a user."""

    __tablename__ = "oauth2server_token"
    __user_data__ = "delete"

    id = db.Column(db.Integer, primary_key=True)
    client_id = db.Column(
        db.String(255),
        db.ForeignKey(Client.client_id, ondelete="CASCADE"),
        nullable=False,
    )
    user_id = db.Column(db.Integer, db.ForeignKey(User.id, ondelete="CASCADE"), nullable=True)
    access_token = db.Column(db.String(255), info={"user_data": "scrub"})
    is_personal = db.Column(db.Boolean, default=False, info={"user_data": "keep"})
