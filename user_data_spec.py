"""Every piece of personal data in the app, and what happens to it when a user is deleted.

This file is the only place where user data is labelled. The models, the audit
log schemas and the search mappings carry no labels. At startup each package
reads its own part of this file:

* ``TABLE_SPEC``: the user data module (``poc.user_data``, the invenio-accounts
  role) copies it onto the SQLAlchemy tables and columns, then checks the
  labels and builds the deletion SQL.
* ``AUDIT_LOG_FIELD_SPEC``: the audit logs package reads the label of each
  schema field from it.
* ``DIRECT_INDEX_SPEC``: the search package reads the policy of each index that
  is written straight to OpenSearch, and stores it in the index mapping.

The app refuses to start when something linked to a user is missing here, and
also when an entry here matches nothing in the code (for example a column that
was renamed).

Words used in this file:

* Table policy: what happens to the user's rows.
    - ``"delete"``: the rows are removed.
    - ``"anonymize"``: the rows stay, the ``"scrub"`` columns are emptied.
* Column or field label:
    - ``"ref"``: points at the user, or at a row that leads to the user. Used to
      find the user's rows, and kept.
    - ``"scrub"``: personal data, set to NULL (or removed from the JSON).
    - ``"keep"``: not personal, left as it is.

The columns ``id``, ``created`` and ``updated`` are ``"keep"`` and don't need
to be listed. A foreign key that leads to the user is ``"ref"`` even when it is
not listed, but listing it shows how the table reaches the user.
"""


#
# Scrub functions: for JSON columns where only part of the value is personal.
#


def scrub_preferences(preferences):
    """Return the user's preferences without the timezone. The rest is not personal.

    For example:
        {"visibility": "public", "locale": "en", "timezone": "Europe/Zurich"}
        -> {"visibility": "public", "locale": "en"}

    Running it twice gives the same result, so a retried deletion is safe.
    """
    if not preferences:
        return preferences

    scrubbed = dict(preferences)
    scrubbed.pop("timezone", None)
    return scrubbed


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


#
# Postgres tables
#

TABLE_SPEC = {
    # The user table. It has no policy: it is always anonymized, because other
    # rows (comments, posts) still point at it.
    "accounts_user": {
        "columns": {
            "email": "scrub",
            "username": "scrub",
            "full_name": "scrub",
            "affiliation": "scrub",
            "last_login_ip": "scrub",
            # Should become False on deletion, but the column is NOT NULL.
            "active": "keep",
            # {"visibility": "public", "locale": "en", "timezone": "Europe/Zurich"}
            "preferences": "scrub",
            # Added by the ChildUser and GrandChild models (single table inheritance).
            "something": "scrub",
            "something_else": "scrub",
        },
        "scrub_functions": {
            "preferences": scrub_preferences,
        },
    },
    # One row per deletion, so a crashed deletion can be finished later. Only ids.
    "accounts_user_deletion": {
        "policy": "anonymize",
        "columns": {
            "user_id": "ref",  # -> accounts_user.id
            "state": "keep",
            "row_ids": "keep",
            "attempts": "keep",
            "last_error": "keep",
        },
    },
    # Anonymize, not delete: other users' comments point at the posts.
    "posts": {
        "policy": "anonymize",
        "columns": {
            "user_id": "ref",  # -> accounts_user.id
            "title": "keep",
            "body": "scrub",
            # {"contacts": [{"email": "...", "name": "...", "role": "author"}], "language": "en"}
            "extra": "scrub",
        },
        "scrub_functions": {
            "extra": scrub_post_extra,
        },
    },
    # Kept like on GitHub: the comment stays and the author shows as "Deleted user".
    "comments": {
        "policy": "anonymize",
        "columns": {
            "user_id": "ref",  # -> accounts_user.id
            "post_id": "ref",  # -> posts.id
            "body": "keep",
        },
    },
    "thumbnail": {
        "policy": "delete",
        "columns": {
            "post": "ref",  # -> posts.id
            "img": "keep",
        },
    },
    "meta_thumbnail": {
        "policy": "delete",
        "columns": {
            "post": "ref",  # -> thumbnail.id
            "img": "keep",
        },
    },
    # OAuth applications. Deleting one deletes its tokens (ON DELETE CASCADE),
    # so the oauth2server package blocks the deletion while other users use it.
    "oauth2server_client": {
        "policy": "delete",
        "columns": {
            "user_id": "ref",  # -> accounts_user.id
            "client_id": "keep",
            "name": "keep",
            "description": "keep",
            "website": "keep",
            "client_secret": "scrub",
            "is_internal": "keep",
        },
    },
    "oauth2server_token": {
        "policy": "delete",
        "columns": {
            "user_id": "ref",  # -> accounts_user.id
            "client_id": "ref",  # -> oauth2server_client.client_id
            "access_token": "scrub",
            "is_personal": "keep",
        },
    },
}
"""What happens to each table linked to a user, keyed by table name.

* ``policy``: ``"delete"`` or ``"anonymize"``.
* ``columns``: the label of each column, keyed by column name.
* ``scrub_functions``: for ``"scrub"`` JSON columns where only part of the
  value is personal. The deletion calls the function on the value and saves
  what it returns, instead of setting the column to NULL.
"""


#
# Audit logs
#

AUDIT_LOG_FIELD_SPEC = {
    # Shared by every action (audit_logs.schema.AuditLogSchema).
    "action": "keep",
    "resource.type": "keep",
    "resource.id": "keep",
    "user_id": "ref",
    "resource_type": "keep",
    # A copy of the user, taken when the log is written.
    "user.id": "ref",
    "user.username": "scrub",
    "user.email": "scrub",
    # Every action of the PoC app (poc.auditlog.actions.BaseAuditLog).
    "metadata.ip_address": "scrub",
    "metadata.session": "scrub",
    # post.create: record content, like a record title.
    "metadata.title": "keep",
    # comment.create
    "metadata.post_id": "keep",
    # post.grant_update: the subject id is a user id when the type is "user".
    "metadata.before[].subject.id": "ref",
    "metadata.before[].subject.type": "keep",
    "metadata.before[].permission": "keep",
    "metadata.after[].subject.id": "ref",
    "metadata.after[].subject.type": "keep",
    "metadata.after[].permission": "keep",
}
"""The label of each audit log field, keyed by its path in the log.

A path is the same in every action that has the field, so it is listed once.
List items get ``[]`` in their path. Labels inside a list can't be ``"scrub"``
yet: the deletion SQL can't remove a key from every item of a list.
"""


#
# Indexes written straight to OpenSearch
#

DIRECT_INDEX_SPEC = {
    # Login events (poc.login_events): kept, without the email and the IP.
    "login-events": {
        "user_data": "anonymize",
        "user_field": "user.id",
        "scrub_fields": ["user.email", "ip"],
    },
}
"""What happens to the user's documents in each index with no table behind it.

Indexes built from Postgres rows are not listed: they are reindexed from the
database after the deletion.

* ``user_data``: the policy: ``"none"``, ``"delete"`` or ``"anonymize"``.
* ``user_field``: the field that holds the user id. Needed by "delete" and "anonymize".
* ``scrub_fields``: the fields removed from the user's documents. Needed by "anonymize".

The search package also stores it in the index mapping, as ``_meta``, so a scan
of the live cluster can read it.
"""
