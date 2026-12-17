"""Indexes written straight to OpenSearch, with no table behind them.

The Postgres labels can't see them, so each one says in its mapping ``_meta``
what happens to a user's documents. For example:

    "_meta": {
        "user_data": "anonymize",
        "user_field": "user.id",
        "scrub_fields": ["user.email", "ip"]
    }

* ``user_data``: the policy, like a table's: ``"none"``, ``"delete"`` or ``"anonymize"``.
* ``user_field``: the field that holds the user id. Needed by "delete" and "anonymize".
* ``scrub_fields``: the fields removed from the user's documents. Needed by
  "anonymize". Every other field is kept.
"""

from .client import prefix_index, search_client

DIRECT_INDEXES = {}
"""Mappings of the indexes written directly, keyed by index name (without the prefix)."""

INDEX_POLICIES = ("none", "delete", "anonymize")

REMOVE_FIELDS_SCRIPT = """
for (String path : params.paths) {
    String[] parts = path.splitOnToken('.');
    def parent = ctx._source;
    for (int i = 0; i < parts.length - 1; i++) {
        if (parent == null) {
            break;
        }
        parent = parent[parts[i]];
    }
    if (parent != null) {
        parent.remove(parts[parts.length - 1]);
    }
}
"""
"""Painless script that removes dotted field paths, for example "user.email", from a document."""


def register_direct_index(name, mapping):
    """Register an index that some code writes directly, with its mapping.

    For example: ``register_direct_index("login-events", LOGIN_EVENTS_MAPPING)``.
    """
    DIRECT_INDEXES[name] = mapping


def read_user_data_meta(mapping):
    """Return the user data part of a mapping's ``_meta``.

    For example:
        {"user_data": "anonymize", "user_field": "user.id", "scrub_fields": ["user.email", "ip"]}
    A mapping without ``_meta`` returns {}.
    """
    if "_meta" not in mapping:
        return {}
    return mapping["_meta"]


def check_index_meta(name, meta):
    """Return the errors in the ``_meta`` of one direct index."""
    policy = meta.get("user_data")

    if policy not in INDEX_POLICIES:
        return [f"{name}: set _meta.user_data to one of {INDEX_POLICIES}"]

    if policy == "none":
        return []

    if "user_field" not in meta:
        return [f"{name}: _meta.user_field is needed to find the user's documents"]

    if policy == "anonymize" and not meta.get("scrub_fields"):
        return [f"{name}: _meta.scrub_fields is needed by 'anonymize', for example ['user.email']"]

    return []


def check_direct_indexes():
    """Return the errors in every registered direct index. Runs at startup."""
    errors = []
    for name, mapping in DIRECT_INDEXES.items():
        meta = read_user_data_meta(mapping)
        errors.extend(check_index_meta(name, meta))
    return errors


def create_direct_index(name):
    """Create the index with its mapping, so ``_meta`` is set before the first write.

    An index that already exists is left as it is.
    """
    mapping = DIRECT_INDEXES[name]
    client = search_client()
    index_name = prefix_index(name)

    if client.indices.exists(index=index_name):
        return
    client.indices.create(index=index_name, body={"mappings": mapping})


def clean_direct_index(name, user_id):
    """Delete or anonymize one user's documents in a direct index, as its ``_meta`` says.

    Running it twice does no harm: the second run finds nothing left to change.
    """
    meta = read_user_data_meta(DIRECT_INDEXES[name])
    policy = meta["user_data"]

    if policy == "none":
        return

    client = search_client()
    index_name = prefix_index(name)
    query = {"term": {meta["user_field"]: str(user_id)}}

    if policy == "delete":
        client.delete_by_query(index=index_name, body={"query": query}, refresh=True, ignore=404)
        return

    script = {
        "source": REMOVE_FIELDS_SCRIPT,
        "lang": "painless",
        "params": {"paths": meta["scrub_fields"]},
    }
    client.update_by_query(
        index=index_name,
        body={"query": query, "script": script},
        refresh=True,
        conflicts="proceed",
        ignore=404,
    )


def clean_direct_indexes(user_id):
    """Delete or anonymize the user's documents in every direct index."""
    for name in DIRECT_INDEXES:
        clean_direct_index(name, user_id)
