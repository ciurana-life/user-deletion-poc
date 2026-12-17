"""Startup: register what this package does when a user is deleted."""

from poc.user_data.blockers import register_blocker

from .user_data import owns_apps_used_by_other_users


def init_oauth2server(app):
    """Block the deletion of users whose applications other users use."""
    register_blocker("oauth-apps-with-users", owns_apps_used_by_other_users)
