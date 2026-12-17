"""Run a user deletion in steps that can be retried after a crash.

Each step saves its result in the ``accounts_user_deletion`` row before the
next one starts:

1. ``collect_row_ids``: find the ids of every row the deletion touches, and
   save them. Deleted rows can't be found afterwards.
2. ``clean_search_first``: remove the user's documents from OpenSearch, before
   the database. If the next step crashes, no personal data is left in search
   that nobody can find any more.
3. ``delete_from_database``: run the SQL. The new state is saved in the same
   transaction, so the data and the state can't disagree.
4. ``sync_search_with_database``: index again the rows that still exist
   (anonymized), and delete the documents of the rows that are gone.

Every step can run twice without harm: deleting a missing document or a
missing row does nothing, and reindexing writes the same document again. So a
retry simply starts again from the saved state.

In Invenio, ``run_user_deletion`` is a Celery task that retries itself, and
``retry_unfinished_deletions`` runs from Celery beat, for workers that died
without raising an error.
"""

from flask import current_app

from .blockers import get_blockers
from .models import UserDeletion
from .policy import (
    AFTER_DELETE_HOOKS,
    BEFORE_DELETE_HOOKS,
    DELETE_STATEMENTS,
    EXTERNAL_DELETE_STATEMENTS,
    apply_function_scrubs,
    find_user_row_ids,
)


class DeletionBlocked(Exception):
    """The user can't be deleted yet. ``messages`` says why, by blocker name."""

    def __init__(self, messages):
        super().__init__(", ".join(messages.values()))
        self.messages = messages


def request_user_deletion(session, user_id):
    """Check the blockers, then save a new deletion in the "requested" state.

    If the user already has a deletion that is not done, it is returned
    instead of creating a second one.
    """
    messages = get_blockers(user_id)
    if messages:
        raise DeletionBlocked(messages)

    unfinished_deletion = find_unfinished_deletion(session, user_id)
    if unfinished_deletion is not None:
        return unfinished_deletion

    deletion = UserDeletion(user_id=user_id, state="requested", attempts=0)
    session.add(deletion)
    session.commit()
    return deletion


def find_unfinished_deletion(session, user_id):
    """Return the user's deletion that is not done yet, or None."""
    query = session.query(UserDeletion).filter(
        UserDeletion.user_id == user_id,
        UserDeletion.state != "done",
    )
    return query.first()


def collect_row_ids(session, deletion):
    """Step 1: save the ids of every row the deletion will touch."""
    deletion.row_ids = find_user_row_ids(session, deletion.user_id)
    deletion.state = "collected"
    session.commit()


def clean_search_first(session, deletion):
    """Step 2: remove the user's data from OpenSearch before touching the database."""
    for hook in BEFORE_DELETE_HOOKS.values():
        hook(deletion.user_id, deletion.row_ids)

    deletion.state = "search_cleaned"
    session.commit()


def delete_from_database(session, deletion):
    """Step 3: run the deletion SQL and save the new state, in one transaction.

    The JSON columns cleaned by a function go first, while every row still exists.
    """
    parameters = {"target_user_id": deletion.user_id}

    apply_function_scrubs(session, deletion.user_id)

    for statement in EXTERNAL_DELETE_STATEMENTS.values():
        session.execute(statement, parameters)

    for statement in DELETE_STATEMENTS:
        session.execute(statement, parameters)

    deletion.state = "db_deleted"
    session.commit()


def sync_search_with_database(session, deletion):
    """Step 4: make the documents of every touched row match the database again."""
    session.expire_all()

    for hook in AFTER_DELETE_HOOKS.values():
        hook(deletion.user_id, deletion.row_ids)

    deletion.state = "done"
    session.commit()


STEP_FOR_STATE = {
    "requested": collect_row_ids,
    "collected": clean_search_first,
    "search_cleaned": delete_from_database,
    "db_deleted": sync_search_with_database,
}
"""Which step runs from which state, in order. Each step moves the deletion to the next state."""


def run_remaining_steps(session, deletion):
    """Run every step from the deletion's current state to the end."""
    for state, step in STEP_FOR_STATE.items():
        if deletion.state == state:
            step(session, deletion)


def record_failure(session, deletion_id, error):
    """Count the failed attempt and save what went wrong.

    Only the error type and the step are saved, for example
    "OperationalError in delete_from_database". The full message can hold
    personal data, such as the email in a unique constraint error.
    """
    deletion = session.get(UserDeletion, deletion_id)
    failed_step = STEP_FOR_STATE[deletion.state]

    deletion.attempts = deletion.attempts + 1
    deletion.last_error = f"{type(error).__name__} in {failed_step.__name__}"
    session.commit()


def run_user_deletion(session, deletion_id):
    """Run the steps that are left. Safe to call again after a crash or an error.

    Returns the deletion, with ``state == "done"`` when it finished.
    """
    deletion = session.get(UserDeletion, deletion_id)

    try:
        run_remaining_steps(session, deletion)
    except Exception as error:
        session.rollback()
        record_failure(session, deletion_id, error)
        current_app.logger.exception("User deletion %s failed", deletion_id)

    return session.get(UserDeletion, deletion_id)


def has_given_up(deletion):
    """Return True when the deletion failed too many times and waits for an admin."""
    max_attempts = current_app.config["USER_DELETION_MAX_ATTEMPTS"]
    return deletion.state != "done" and deletion.attempts >= max_attempts


def retry_unfinished_deletions(session):
    """Run again every deletion that is not done and has attempts left.

    In Invenio this runs from Celery beat. It would also skip deletions updated
    in the last minutes, and lock each row (``SELECT ... FOR UPDATE SKIP
    LOCKED``), so it never runs at the same time as the task it retries.
    """
    unfinished_deletions = session.query(UserDeletion).filter(UserDeletion.state != "done").all()

    for deletion in unfinished_deletions:
        if has_given_up(deletion):
            continue
        run_user_deletion(session, deletion.id)


def retry_given_up_deletion(session, deletion_id):
    """Admin action: reset the attempts of a deletion that gave up, and run it again."""
    deletion = session.get(UserDeletion, deletion_id)
    deletion.attempts = 0
    session.commit()
    return run_user_deletion(session, deletion_id)


def delete_user_data(session, user_id):
    """Request a user deletion and run it straight away.

    In Invenio the request happens in the web request, and the run is a Celery task.
    """
    deletion = request_user_deletion(session, user_id)
    return run_user_deletion(session, deletion.id)
