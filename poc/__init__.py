"""Minimal app to prototype user-data deletion."""
import sqlalchemy as sa
from flask import Flask

from .db import db

def create_app(config=None):
    app = Flask(__name__)
    app.config.update(
        SQLALCHEMY_DATABASE_URI="sqlite:///poc.db",
        SECRET_KEY="dev",
    )
    if config:
        app.config.update(config)

    db.init_app(app)


    from . import models, related_data_models  # noqa: F401  load every model
    from audit_logs import models as audit_log_models  # noqa: F401
    from oauth2server import models as oauth2server_models  # noqa: F401
    from . import user_data   # noqa: E402,F401  registers the mapper listener for every model
    sa.orm.configure_mappers()  # This is what InvenioDB does before starting.

    # Register the audit log actions, then check their labels and build their SQL.
    # Like invenio-audit-logs, this runs in init_app, after the models are configured.
    from . import auditlog  # noqa: F401
    from audit_logs.ext import init_audit_logs
    init_audit_logs(app)

    app.config.setdefault("USER_DELETION_MAX_ATTEMPTS", 5)

    # OAuth applications: the blocker for owners of applications other users use.
    from oauth2server.ext import init_oauth2server
    init_oauth2server(app)

    # OpenSearch: the indexes built from Postgres, the direct indexes, and the
    # cleanup before and after a user deletion.
    from . import search_indexes  # noqa: F401  registers the indexes
    from . import login_events  # noqa: F401  registers the login events index
    from search.ext import init_search
    init_search(app)

    # Jobs: their log lines go straight to OpenSearch.
    from . import demo_jobs  # noqa: F401  registers the jobs
    from jobs.ext import init_jobs
    init_jobs(app)

    from . import cli, views

    app.register_blueprint(views.bp)
    cli.register(app)

    with app.app_context():
        db.create_all()

    return app
