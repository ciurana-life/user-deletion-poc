"""Login events, written straight to OpenSearch with no table behind them.

A made-up example of a direct index, like an instance could add for its own
security logs. Its mapping ``_meta`` says what happens on user deletion: the
user's events stay, without the email and the IP.
"""

from datetime import datetime, timezone

from search.client import prefix_index, search_client
from search.direct_indexes import create_direct_index, register_direct_index

LOGIN_EVENTS_INDEX = "login-events"

LOGIN_EVENTS_MAPPING = {
    "_meta": {
        "user_data": "anonymize",
        "user_field": "user.id",
        "scrub_fields": ["user.email", "ip"],
    },
    "properties": {
        "@timestamp": {"type": "date"},
        "user": {
            "properties": {
                "id": {"type": "keyword"},
                "email": {"type": "keyword"},
            }
        },
        "ip": {"type": "ip"},
    },
}

register_direct_index(LOGIN_EVENTS_INDEX, LOGIN_EVENTS_MAPPING)


def record_login(user, ip):
    """Write one login event.

    For example:
        {"@timestamp": "...", "user": {"id": "1", "email": "alice@example.org"}, "ip": "10.0.0.1"}
    """
    create_direct_index(LOGIN_EVENTS_INDEX)

    document = {
        "@timestamp": datetime.now(timezone.utc).isoformat(),
        "user": {"id": str(user.id), "email": user.email},
        "ip": ip,
    }
    search_client().index(index=prefix_index(LOGIN_EVENTS_INDEX), body=document, refresh=True)
