"""Schema shared by every audit log.

Every field has a label in ``user_data_spec.AUDIT_LOG_FIELD_SPEC``, keyed by
its path, for example "user.email": "scrub".

``Nested`` and ``List`` fields don't need a label: their inner fields have one.
Unknown keys are dropped (``unknown = EXCLUDE``), so the labelled fields are the
full list of what can be stored.
"""

from marshmallow import EXCLUDE, Schema, fields


class ResourceSchema(Schema):
    """The resource the action was done on."""

    class Meta:
        unknown = EXCLUDE

    type = fields.Str(required=True)
    id = fields.Str(required=True)


class UserSchema(Schema):
    """Copy of the user who did the action, taken when the log is written."""

    class Meta:
        unknown = EXCLUDE

    id = fields.Str(required=True)
    username = fields.Str(required=False)
    email = fields.Email(required=True)


class MetadataSchema(Schema):
    """Base for each action's metadata. Actions add their own fields."""

    class Meta:
        unknown = EXCLUDE


class AuditLogSchema(Schema):
    """Main schema for one audit log."""

    class Meta:
        unknown = EXCLUDE

    action = fields.Str(required=True)
    resource = fields.Nested(ResourceSchema, required=True)
    user = fields.Nested(UserSchema, required=True)
    metadata = fields.Nested(MetadataSchema, required=False)

    # Stored in their own columns, not in the JSON.
    user_id = fields.Str(required=True)
    resource_type = fields.Str(required=True)


COLUMN_FIELDS = ("action", "user_id", "resource_type")
"""Fields stored in their own column. Everything else goes in the ``json`` column."""
