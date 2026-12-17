"""Parts shared by the prevention layer and the policy layer.

Every table that leads to the user (directly or through other tables via
foreign keys) must say what to do with its data:

* Table policy, set on the model with ``__user_data__ = ...``:
    - ``"delete"``:    the user's rows are removed.
    - ``"anonymize"``: the rows are kept, personal columns are scrubbed.
    - ``"none"``:      no personal data and no link to a user.

  A table without a model class (``db.Table(...)``) sets it with
  ``info={"user_data": ...}`` instead.

* Column label, set with ``db.Column(..., info={"user_data": ...})``:
    - ``"ref"``:    points at the user (or at another user-linked table).
    - ``"scrub"``:  personal data, emptied on delete/anonymize.
    - ``"keep"``:   not personal, left untouched.

* A JSON column is labelled as a whole, never key by key. ``"scrub"`` sets it
  to NULL. To keep part of it, add ``"scrub_function": f``: the deletion calls
  ``f(value)`` and saves what it returns.

Foreign keys to user-linked tables are labeled ``"ref"`` automatically, and the
columns in ``DEFAULTS`` are ``"keep"``. **Everything else must be labeled**.

The column ``info`` dict is plain SQLAlchemy metadata: it lives only in Python,
never reaches the database and needs no migration.
"""

DEFAULTS = {"id": "keep", "created": "keep", "updated": "keep"}
"""Labels for common columns that don't need annotating."""

USER_TABLE = "accounts_user"
"""Table name of the user object."""

LABELS = ("ref", "scrub", "keep")
"""Allowed column labels: ``db.Column(..., info={"user_data": <label>})``."""

POLICIES = ("delete", "anonymize")
"""Policies of tables that hold a user's data: ``__user_data__ = <policy>``."""

NO_USER_DATA = "none"
"""Policy of tables with no personal data and no link to a user."""

MODEL_POLICY_ATTRIBUTE = "__user_data__"
"""Class attribute that holds a model's table policy."""


def parents(table_or_column):
    """Return the names of the tables that a table or column points to via FKs."""
    return {fk.target_fullname.split(".")[0] for fk in table_or_column.foreign_keys}


def copy_model_policies_to_tables(mappers):
    """Copy each model's ``__user_data__`` into its table's ``info``.

    The rest of the code reads the policy from ``table.info["user_data"]``, so
    tables made with ``db.Table`` (no model class) work the same way.
    For example, ``class Post: __user_data__ = "anonymize"`` sets
    ``posts.info["user_data"] = "anonymize"``.

    Only the class that declares the attribute counts, not its subclasses. A
    subclass with its own table must declare its own policy.
    """
    for mapper in mappers:
        model = mapper.class_
        declared_attributes = vars(model)
        if MODEL_POLICY_ATTRIBUTE not in declared_attributes:
            continue

        policy = declared_attributes[MODEL_POLICY_ATTRIBUTE]
        table = mapper.local_table
        table.info["user_data"] = policy


def classify(col, linked):  # TODO - might be good to annotate types here -> (LABELS | None)
    """Return the label of a column, or None if it is not classified."""
    if "user_data" in col.info:
        return col.info["user_data"]
    if parents(col) & linked:
        return "ref"
    return DEFAULTS.get(col.key)


def get_table_policy(table):
    """Return "delete" or "anonymize" for a table.

    The user table has no policy label. It is always anonymized, because its
    row must stay for foreign keys (for example from comments).
    """
    if table.name == USER_TABLE:
        return "anonymize"
    return table.info["user_data"]


def has_user_data_policy(table):
    """Return True if the table says it holds a user's data ("delete" or "anonymize")."""
    policy = table.info.get("user_data")
    return policy in POLICIES


def find_user_linked_tables(metadata):
    """Return the names of every table that leads to the user, at any depth.

    A table is linked when one of its foreign keys points to a linked table,
    or when it declares a "delete" or "anonymize" policy (for example a table
    that copies the email without a foreign key).
    """
    linked = {USER_TABLE}
    changed = True
    while changed:
        changed = False
        for table in metadata.tables.values():
            if table.name in linked:
                continue

            points_to_a_linked_table = bool(parents(table) & linked)
            if points_to_a_linked_table or has_user_data_policy(table):
                linked.add(table.name)
                changed = True
    return linked


def get_scrub_function(column):
    """Return the function that cleans this JSON column, or None to set the whole value to NULL.

    For example:
        info={"user_data": "scrub"}                                       -> None
        info={"user_data": "scrub", "scrub_function": scrub_preferences}  -> scrub_preferences
    """
    return column.info.get("scrub_function")
