"""Copy ``user_data_spec.TABLE_SPEC`` onto the SQLAlchemy tables and columns.

The rest of this module reads the labels from ``table.info`` and
``column.info``. Copying the spec there at startup means the check and the
generated SQL don't need to know where the labels were written.
"""

TABLE_ENTRY_KEYS = ("policy", "columns", "scrub_functions")
"""Keys allowed in one table's entry of the spec."""

SPEC_NAME = "user_data_spec.TABLE_SPEC"
"""How error messages name the spec."""


def apply_table_spec(metadata, table_spec):
    """Copy the spec onto the tables and columns, and return the entries that match nothing.

    For example, the entry
        "posts": {"policy": "anonymize",
                  "columns": {"body": "scrub", "extra": "scrub"},
                  "scrub_functions": {"extra": scrub_post_extra}}
    sets:
        posts.info["user_data"] = "anonymize"
        posts.c.body.info["user_data"] = "scrub"
        posts.c.extra.info["user_data"] = "scrub"
        posts.c.extra.info["scrub_function"] = scrub_post_extra

    An entry for a table or column that doesn't exist is an error, for example:
        ["posts.bodyy: listed in user_data_spec.TABLE_SPEC, but the table has no such column"]
    """
    errors = []

    for table_name, table_entry in table_spec.items():
        table = metadata.tables.get(table_name)
        if table is None:
            errors.append(f"{table_name}: listed in {SPEC_NAME}, but there is no such table")
            continue

        errors.extend(check_table_entry_keys(table_name, table_entry))
        apply_table_policy(table, table_entry)
        errors.extend(apply_column_labels(table, table_entry))
        errors.extend(apply_scrub_functions(table, table_entry))

    return errors


def check_table_entry_keys(table_name, table_entry):
    """Return an error for each unknown key in a table's entry, for example a typo like "polcy"."""
    errors = []
    for key in table_entry:
        if key not in TABLE_ENTRY_KEYS:
            errors.append(f"{table_name}: unknown key {key!r} in {SPEC_NAME}, use one of {TABLE_ENTRY_KEYS}")
    return errors


def apply_table_policy(table, table_entry):
    """Copy the table's policy to ``table.info``. The user table has none."""
    if "policy" not in table_entry:
        return
    table.info["user_data"] = table_entry["policy"]


def apply_column_labels(table, table_entry):
    """Copy each column's label to ``column.info``, and return the columns that don't exist."""
    errors = []
    column_labels = table_entry.get("columns", {})

    for column_name, label in column_labels.items():
        column = table.columns.get(column_name)
        if column is None:
            errors.append(missing_column_error(table.name, column_name))
            continue
        column.info["user_data"] = label

    return errors


def apply_scrub_functions(table, table_entry):
    """Copy each scrub function to ``column.info``, and return the columns that don't exist."""
    errors = []
    scrub_functions = table_entry.get("scrub_functions", {})

    for column_name, function in scrub_functions.items():
        column = table.columns.get(column_name)
        if column is None:
            errors.append(missing_column_error(table.name, column_name))
            continue
        column.info["scrub_function"] = function

    return errors


def missing_column_error(table_name, column_name):
    """Return the error for a spec entry that names a column the table doesn't have."""
    return f"{table_name}.{column_name}: listed in {SPEC_NAME}, but the table has no such column"
