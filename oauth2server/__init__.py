"""Stand-in for invenio-oauth2server: OAuth applications and their tokens.

* ``models``:    ``oauth2server_client`` (applications) and ``oauth2server_token``.
* ``user_data``: the blocker for owners of applications that other users use.
* ``ext``:       ``init_oauth2server(app)``, registers the blocker.
"""
