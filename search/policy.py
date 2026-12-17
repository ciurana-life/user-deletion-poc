"""Policy layer for OpenSearch: what happens to indexed copies when a user is deleted.

The registered indexes only hold copies of Postgres rows, so there is nothing
to label here. The deletion cleans them in two steps (see
``poc.user_data.deletion``):

1. Before the SQL: the documents of every touched row are deleted, and the
   direct indexes are cleaned as ``user_data_spec.DIRECT_INDEX_SPEC`` says. If the SQL then fails,
   no personal data is left in OpenSearch.
2. After the SQL: the documents are made to match the database again.

+--------------------------------+------------------------------------------+
| The row after the deletion SQL | Its document                             |
+================================+==========================================+
| Anonymized (still there)       | Indexed again, without the scrubbed data |
+--------------------------------+------------------------------------------+
| Deleted                        | Deleted                                  |
+--------------------------------+------------------------------------------+

Download needs nothing from these indexes: the data is the same as in Postgres,
which is already exported.
"""

from flask import current_app

from .direct_indexes import clean_direct_indexes
from .indexer import delete_documents, reindex_rows


def remove_documents_before_user_deletion(user_id, user_row_ids):
    """Delete the documents of every row the deletion will touch, and clean the direct indexes.

    ``user_row_ids`` is collected before the SQL runs. For example:
        {"accounts_user": [1], "posts": [1, 2], "comments": [2], "thumbnail": [4]}
    """
    # Only for tests that run without OpenSearch.
    if not current_app.config["SEARCH_ENABLED"]:
        return

    for table_name, row_ids in user_row_ids.items():
        delete_documents(table_name, row_ids)

    clean_direct_indexes(user_id)


def reindex_after_user_deletion(user_id, user_row_ids):
    """Reindex or delete the documents of every row the deletion touched."""
    # Only for tests that run without OpenSearch.
    if not current_app.config["SEARCH_ENABLED"]:
        return

    for table_name, row_ids in user_row_ids.items():
        reindex_rows(table_name, row_ids)
