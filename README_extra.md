```python
class AccessRequestToken(db.Model):
    __tablename__ = "rdm_records_access_request_tokens"
    __user_data__ = "delete"

    email = db.Column(
        db.String,
        info={"user_data": "scrub", "copy_of": "accounts_user.email"},
    )
    full_name = db.Column(db.String, info={"user_data": "scrub"})
```

Will need indexes, comparing with lower() etc.

And enforce EVERY table has to at least have:
```python
__user_data__ = "none"       # no personal data, no link to a user
__user_data__ = "anonymize"
__user_data__ = "delete"
```
none tables dont get every column scanned.