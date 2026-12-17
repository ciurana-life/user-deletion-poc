"""Tests for the central spec (``user_data_spec.py``).

With the labels in one file, far from the code, the new risk is an entry that
no longer matches the code: a renamed column, a typo, a removed audit log
field. These tests check that the app refuses to start in those cases.
"""

import sqlalchemy as sa

from audit_logs.labels import find_unused_field_labels
from poc.user_data.common import find_user_linked_tables
from poc.user_data.prevention import check_all_user_data
from poc.user_data.spec import apply_table_spec
from search.direct_indexes import check_direct_indexes
from user_data_spec import AUDIT_LOG_FIELD_SPEC, DIRECT_INDEX_SPEC


def build_metadata():
    """Return a small schema, separate from the app's: a user table and a notes table."""
    metadata = sa.MetaData()
    sa.Table(
        "accounts_user",
        metadata,
        sa.Column("id", sa.Integer, primary_key=True),
        sa.Column("email", sa.String),
    )
    sa.Table(
        "notes",
        metadata,
        sa.Column("id", sa.Integer, primary_key=True),
        sa.Column("user_id", sa.Integer, sa.ForeignKey("accounts_user.id")),
        sa.Column("body", sa.Text),
    )
    return metadata


def test_spec_is_copied_onto_tables_and_columns():
    metadata = build_metadata()
    spec = {
        "accounts_user": {"columns": {"email": "scrub"}},
        "notes": {"policy": "delete", "columns": {"body": "scrub"}, "scrub_functions": {"body": str.strip}},
    }

    errors = apply_table_spec(metadata, spec)

    notes = metadata.tables["notes"]
    assert errors == []
    assert notes.info["user_data"] == "delete"
    assert notes.c.body.info["user_data"] == "scrub"
    assert notes.c.body.info["scrub_function"] is str.strip
    assert metadata.tables["accounts_user"].c.email.info["user_data"] == "scrub"


def test_column_missing_from_the_spec_is_reported():
    metadata = build_metadata()
    spec = {
        "accounts_user": {"columns": {"email": "scrub"}},
        "notes": {"policy": "delete", "columns": {}},
    }

    apply_table_spec(metadata, spec)
    errors = check_all_user_data(metadata, find_user_linked_tables(metadata))

    assert errors == ["notes.body: missing in user_data_spec.TABLE_SPEC"]


def test_table_missing_from_the_spec_is_reported():
    metadata = build_metadata()
    spec = {"accounts_user": {"columns": {"email": "scrub"}}}

    apply_table_spec(metadata, spec)
    errors = check_all_user_data(metadata, find_user_linked_tables(metadata))

    assert "notes: set a policy in user_data_spec.TABLE_SPEC" in errors


def test_renamed_column_is_reported():
    metadata = build_metadata()
    spec = {"notes": {"policy": "delete", "columns": {"text": "scrub"}}}

    errors = apply_table_spec(metadata, spec)

    assert errors == ["notes.text: listed in user_data_spec.TABLE_SPEC, but the table has no such column"]


def test_unknown_table_is_reported():
    metadata = build_metadata()
    spec = {"note": {"policy": "delete", "columns": {}}}

    errors = apply_table_spec(metadata, spec)

    assert errors == ["note: listed in user_data_spec.TABLE_SPEC, but there is no such table"]


def test_misspelt_key_is_reported():
    metadata = build_metadata()
    spec = {"notes": {"polcy": "delete", "columns": {"body": "scrub"}}}

    errors = apply_table_spec(metadata, spec)

    assert errors == [
        "notes: unknown key 'polcy' in user_data_spec.TABLE_SPEC, use one of ('policy', 'columns', 'scrub_functions')"
    ]


def test_audit_log_label_that_no_action_has_is_reported(monkeypatch):
    monkeypatch.setitem(AUDIT_LOG_FIELD_SPEC, "metadata.titel", "keep")
    labels_by_action = {"post.create": {"metadata.title": "keep"}}

    unused_paths = find_unused_field_labels(labels_by_action)

    assert "metadata.titel" in unused_paths


def test_direct_index_that_is_not_registered_is_reported(monkeypatch):
    monkeypatch.setitem(DIRECT_INDEX_SPEC, "old-events", {"user_data": "delete", "user_field": "user.id"})

    errors = check_direct_indexes()

    assert "old-events: listed in user_data_spec.DIRECT_INDEX_SPEC, but no such index is registered" in errors
