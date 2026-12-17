"""The deletion steps, the retries, the blockers and the JSON key labels. No OpenSearch needed."""

import pytest
import sqlalchemy as sa
from oauth2server.models import Client, Token
from poc import create_app
from poc.cli import seed_data
from poc.db import db
from poc.models import User
from poc.related_data_models import Post
from poc.user_data import (
    DeletionBlocked,
    delete_user_data,
    request_user_deletion,
    retry_unfinished_deletions,
    run_user_deletion,
)
from poc.user_data.deletion import has_given_up, retry_given_up_deletion
from poc.user_data.models import UserDeletion
from poc.user_data.policy import EXTERNAL_DELETE_STATEMENTS, register_external_delete
from poc.user_data.prevention import check_scrub_function

BROKEN_STATEMENT = sa.text("UPDATE table_that_does_not_exist SET x = 1")
"""Makes the SQL step fail, like a lost database connection would."""


@pytest.fixture
def app():
    app = create_app({"SQLALCHEMY_DATABASE_URI": "sqlite://", "TESTING": True, "SEARCH_ENABLED": False})
    with app.app_context():
        seed_data()
        yield app


@pytest.fixture
def alice(app):
    return db.session.scalar(db.select(User).filter_by(username="alice"))


@pytest.fixture
def bob(app):
    return db.session.scalar(db.select(User).filter_by(username="bob"))


@pytest.fixture
def broken_sql():
    """Make the SQL step fail until the test calls ``fix()``."""

    class BrokenSql:
        def fix(self):
            EXTERNAL_DELETE_STATEMENTS.pop("broken", None)

    register_external_delete("broken", BROKEN_STATEMENT)
    broken = BrokenSql()
    yield broken
    broken.fix()


#
# Table policy and JSON labels
#


def test_table_policy_comes_from_the_model_attribute(app):
    assert db.metadata.tables["posts"].info["user_data"] == "anonymize"
    assert db.metadata.tables["thumbnail"].info["user_data"] == "delete"


def test_json_columns_are_cleaned_by_their_function(app, alice, bob):
    alice.preferences = {"visibility": "public", "locale": "en", "timezone": "Europe/Zurich"}
    alice_post = alice.posts[0]
    alice_post.extra = {
        "contacts": [{"email": "alice@example.org", "name": "Alice", "role": "author"}],
        "language": "en",
    }
    bob_post = bob.posts[0]
    bob_post.extra = {"contacts": [{"email": "bob@example.org", "name": "Bob"}]}
    db.session.commit()

    delete_user_data(db.session, alice.id)
    db.session.expire_all()

    assert alice.preferences == {"visibility": "public", "locale": "en"}
    assert alice_post.extra == {"contacts": [{"role": "author"}], "language": "en"}
    assert bob_post.extra == {"contacts": [{"email": "bob@example.org", "name": "Bob"}]}


def test_scrub_function_must_be_a_function(app):
    column = sa.Column("extra", sa.JSON, info={"user_data": "scrub", "scrub_function": "scrub_extra"})

    errors = check_scrub_function("posts.extra", column)

    assert errors == ["posts.extra: scrub_function must be a function, got 'scrub_extra'"]


def test_scrub_function_needs_a_scrub_label(app):
    column = sa.Column("extra", sa.JSON, info={"user_data": "keep", "scrub_function": dict})

    errors = check_scrub_function("posts.extra", column)

    assert errors == ["posts.extra: scrub_function only works on a column labelled 'scrub'"]


#
# Blockers
#


def add_oauth_app(owner, users):
    """Add an application owned by ``owner``, with a token for each user in ``users``."""
    client = Client(client_id="lab-sync", name="Lab sync", user_id=owner.id, client_secret="s3cret")
    db.session.add(client)
    for user in users:
        db.session.add(Token(client_id=client.client_id, user_id=user.id, access_token=f"token-{user.id}"))
    db.session.commit()


def test_owner_of_an_app_used_by_others_is_blocked(app, alice, bob):
    add_oauth_app(owner=alice, users=[alice, bob])

    with pytest.raises(DeletionBlocked) as error:
        request_user_deletion(db.session, alice.id)

    assert error.value.messages == {
        "oauth-apps-with-users": (
            "You own OAuth applications that other users use: Lab sync. "
            "Delete them first in Applications settings."
        )
    }


def test_owner_of_an_app_only_they_use_is_deleted_with_the_app(app, alice):
    add_oauth_app(owner=alice, users=[alice])

    deletion = delete_user_data(db.session, alice.id)

    assert deletion.state == "done"
    assert db.session.query(Client).count() == 0
    assert db.session.query(Token).count() == 0


def test_user_of_someone_elses_app_only_loses_their_token(app, alice, bob):
    add_oauth_app(owner=alice, users=[alice, bob])

    delete_user_data(db.session, bob.id)

    remaining_tokens = db.session.scalars(db.select(Token.user_id)).all()
    assert remaining_tokens == [alice.id]
    assert db.session.query(Client).count() == 1


#
# Steps and retries
#


def test_deletion_runs_every_step(app, alice):
    deletion = delete_user_data(db.session, alice.id)

    assert deletion.state == "done"
    assert deletion.attempts == 0
    assert deletion.row_ids["accounts_user"] == [alice.id]
    assert sorted(deletion.row_ids["posts"]) == [1, 2]


def test_a_failed_step_keeps_the_state_and_the_data(app, alice, broken_sql):
    deletion = delete_user_data(db.session, alice.id)

    assert deletion.state == "search_cleaned"
    assert deletion.attempts == 1
    assert deletion.last_error == "OperationalError in delete_from_database"

    db.session.expire_all()
    assert alice.email == "alice@example.org"


def test_retry_finishes_the_deletion(app, alice, broken_sql):
    delete_user_data(db.session, alice.id)
    broken_sql.fix()

    retry_unfinished_deletions(db.session)

    db.session.expire_all()
    assert alice.email is None
    deletion = latest_deletion_of(alice.id)
    assert deletion.state == "done"


def test_retry_gives_up_after_max_attempts(app, alice, broken_sql):
    app.config["USER_DELETION_MAX_ATTEMPTS"] = 2
    deletion = delete_user_data(db.session, alice.id)
    deletion = run_user_deletion(db.session, deletion.id)
    assert has_given_up(deletion)

    broken_sql.fix()
    retry_unfinished_deletions(db.session)
    assert latest_deletion_of(alice.id).state == "search_cleaned"

    deletion = retry_given_up_deletion(db.session, deletion.id)
    assert deletion.state == "done"


def test_a_second_request_returns_the_unfinished_deletion(app, alice, broken_sql):
    first = delete_user_data(db.session, alice.id)

    second = request_user_deletion(db.session, alice.id)

    assert second.id == first.id


def latest_deletion_of(user_id):
    """Return the latest deletion row of a user."""
    query = db.select(UserDeletion).filter_by(user_id=user_id).order_by(UserDeletion.id.desc())
    return db.session.scalars(query).first()
