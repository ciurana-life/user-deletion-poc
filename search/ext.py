"""Startup: check the direct indexes and connect the OpenSearch policy to user deletion."""

from poc.user_data.policy import register_after_delete, register_before_delete

from .direct_indexes import check_direct_indexes
from .policy import reindex_after_user_deletion, remove_documents_before_user_deletion


def init_search(app):
    """Clean the user's documents before and after every user deletion.

    Like audit logs, this package calls into the user data module, and the user
    data module never imports it. Call it after every package has registered
    its direct indexes.
    """
    app.config.setdefault("SEARCH_HOST", "http://localhost:19200")
    app.config.setdefault("SEARCH_INDEX_PREFIX", "poc-")
    app.config.setdefault("SEARCH_ENABLED", True)

    errors = check_direct_indexes()
    if errors:
        raise TypeError("Direct indexes without a user data policy:\n " + "\n ".join(errors))

    register_before_delete("search", remove_documents_before_user_deletion)
    register_after_delete("search", reindex_after_user_deletion)
