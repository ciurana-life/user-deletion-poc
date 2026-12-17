"""Classify user data in the database so it can be deleted, anonymized or exported.

* ``common``:     labels, policies and helpers used by both layers.
* ``prevention``: refuses to start the app if user data is unclassified.
* ``policy``:     builds the SQL that deletes or downloads a user's data.
* ``spec``:       copies ``user_data_spec.TABLE_SPEC`` onto the tables and columns.
* ``events``:     the startup hook that runs all of them.
* ``blockers``:   rules that stop a deletion for now, registered by other packages.
* ``models``:     the ``accounts_user_deletion`` table, one row per deletion.
* ``deletion``:   runs a deletion in steps that can be retried after a crash.

Importing this package registers the startup hook.
"""

from . import events  # noqa: F401  registers the after_configured listener
from . import models  # noqa: F401  the deletion table must exist before configure_mappers
from .blockers import get_blockers, register_blocker
from .deletion import (
    DeletionBlocked,
    delete_user_data,
    request_user_deletion,
    retry_unfinished_deletions,
    run_user_deletion,
)
from .policy import download_user_data

__all__ = (
    "DeletionBlocked",
    "delete_user_data",
    "download_user_data",
    "get_blockers",
    "register_blocker",
    "request_user_deletion",
    "retry_unfinished_deletions",
    "run_user_deletion",
)
