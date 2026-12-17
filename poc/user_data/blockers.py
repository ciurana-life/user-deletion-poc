"""Blockers: rules that stop a user deletion for now.

Other packages register them, so this module never imports them. For example
the OAuth server package blocks the deletion of a user who owns an OAuth
application that other users have authorized.
"""

BLOCKERS = {}
"""Functions that get a user id and return a message, or None when nothing blocks. Keyed by name."""


def register_blocker(name, check):
    """Add a rule that can stop a user deletion.

    ``check(user_id)`` returns None when the user can be deleted, or a message
    that tells the user what to do first. For example:
        "You own OAuth applications that other users use: Lab sync. Delete them first."

    Registering the same name again replaces it, so creating the app twice
    (for example in tests) doesn't add it twice.
    """
    BLOCKERS[name] = check


def get_blockers(user_id):
    """Return the messages of every rule that blocks this user's deletion.

    For example: {"oauth-apps-with-users": "You own OAuth applications ..."}
    An empty dict means the user can be deleted.
    """
    messages = {}
    for name, check in BLOCKERS.items():
        message = check(user_id)
        if message is not None:
            messages[name] = message
    return messages
