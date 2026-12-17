from .db import Timestamp, db
from .models import User


def scrub_post_extra(extra):
    """Return the post's extra data without the email and name of each contact.

    For example:
        {"contacts": [{"email": "alice@example.org", "name": "Alice", "role": "author"}], "language": "en"}
        -> {"contacts": [{"role": "author"}], "language": "en"}
    """
    if not extra:
        return extra

    scrubbed_contacts = []
    for contact in extra.get("contacts", []):
        scrubbed_contact = dict(contact)
        scrubbed_contact.pop("email", None)
        scrubbed_contact.pop("name", None)
        scrubbed_contacts.append(scrubbed_contact)

    scrubbed = dict(extra)
    scrubbed["contacts"] = scrubbed_contacts
    return scrubbed


class Post(db.Model, Timestamp):
    """Example of ForeignKey data related to user
    """
    __tablename__ = "posts"
    # Anonymize, not delete: other users' comments point at the posts.
    __user_data__ = "anonymize"

    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey(User.id), nullable=False)
    title = db.Column(db.String(255), nullable=False, info={"user_data": "keep"})
    body = db.Column(db.Text, info={"user_data": "scrub"})
    # Open JSON, for example {"contacts": [{"email": "...", "name": "...", "role": "author"}], "language": "en"}.
    extra = db.Column(
        db.JSON,
        default=dict,
        info={"user_data": "scrub", "scrub_function": scrub_post_extra},
    )

    author = db.relationship(User, back_populates="posts")
    comments = db.relationship("Comment", back_populates="post")


class Thumbnail(db.Model, Timestamp):
    __tablename__ = "thumbnail"
    __user_data__ = "delete"

    id = db.Column(db.Integer, primary_key=True)
    img = db.Column(db.Integer, info={"user_data": "keep"})
    post = db.Column(db.Integer, db.ForeignKey(Post.id), nullable=False)
    ...
    # TODO

class MetaThumbnail(db.Model, Timestamp):
    __tablename__ = "meta_thumbnail"
    __user_data__ = "delete"

    id = db.Column(db.Integer, primary_key=True)
    img = db.Column(db.Integer, info={"user_data": "keep"})
    post = db.Column(db.Integer, db.ForeignKey(Thumbnail.id), nullable=False)

class Comment(db.Model, Timestamp):
    __tablename__ = "comments"
    # Kept like on GitHub: the comment stays and the author shows as "Deleted user".
    __user_data__ = "anonymize"

    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey(User.id), nullable=False)
    post_id = db.Column(db.Integer, db.ForeignKey(Post.id), nullable=False)
    body = db.Column(db.Text, nullable=False, info={"user_data": "keep"})

    author = db.relationship(User, back_populates="comments")
    post = db.relationship(Post, back_populates="comments")

class UnrelatedDataTwo(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    body = db.Column(db.Text, nullable=False)

class Record(db.Model, Timestamp):
    __tablename__ = "records"

    id = db.Column(db.Integer, primary_key=True)
    data = db.Column(db.JSON, nullable=False, default=dict)

    @classmethod
    def owned_by(cls, user_id):
        """Records whose JSON says {"access": {"owned_by": {"user": "<id>"}}}."""
        owner = cls.data["access"]["owned_by"]["user"].as_string()
        return cls.query.filter(owner == str(user_id))

    @property
    def title(self):
        return self.data.get("metadata", {}).get("title", "")
