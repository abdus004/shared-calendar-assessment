"""Safe migration and uniqueness enforcement for canonical user emails."""

from __future__ import annotations

from typing import Any

from pymongo import ASCENDING
from pymongo.collection import Collection
from pymongo.errors import DuplicateKeyError


NORMALIZED_EMAIL_FIELD = "email_normalized"
NORMALIZED_EMAIL_INDEX = "uniq_users_email_normalized"


class UserEmailIndexError(RuntimeError):
    """Raised when user email uniqueness cannot be established safely."""


def normalize_email(email: str) -> str:
    """Return the canonical email key shared by OAuth and the unique index."""
    return email.strip().casefold()


def ensure_user_email_index(users: Collection) -> None:
    """Backfill canonical keys and establish a global unique index without data loss.

    Duplicate or malformed records stop initialization. No user records are deleted or
    merged; missing canonical keys are added only after the full collection is checked.
    """
    documents = list(users.find({}, {"_id": 1, "email": 1, NORMALIZED_EMAIL_FIELD: 1}))
    seen: set[str] = set()
    missing_keys: list[tuple[Any, str]] = []

    for document in documents:
        email = document.get("email")
        if not isinstance(email, str) or not normalize_email(email):
            raise UserEmailIndexError("user records must contain a nonempty string email")
        canonical = normalize_email(email)
        if canonical in seen:
            raise UserEmailIndexError("duplicate normalized user emails exist; resolve records manually")
        seen.add(canonical)

        if NORMALIZED_EMAIL_FIELD not in document:
            missing_keys.append((document["_id"], email))
        elif document[NORMALIZED_EMAIL_FIELD] != canonical:
            raise UserEmailIndexError("a user email normalization value does not match its email")

    existing = [
        info
        for info in users.index_information().values()
        if info.get("key") == [(NORMALIZED_EMAIL_FIELD, ASCENDING)]
    ]
    if any(
        "partialFilterExpression" in info or info.get("sparse") is True
        for info in existing
    ):
        raise UserEmailIndexError("normalized user email index must not be partial or sparse")
    if existing and (len(existing) != 1 or existing[0].get("unique") is not True):
        raise UserEmailIndexError("normalized user email index is not globally unique")

    for user_id, original_email in missing_keys:
        canonical = normalize_email(original_email)
        users.update_one(
            {
                "_id": user_id,
                "email": original_email,
                NORMALIZED_EMAIL_FIELD: {"$exists": False},
            },
            {"$set": {NORMALIZED_EMAIL_FIELD: canonical}},
        )
        current = users.find_one({"_id": user_id}, {"email": 1, NORMALIZED_EMAIL_FIELD: 1})
        if (
            current is None
            or not isinstance(current.get("email"), str)
            or normalize_email(current["email"]) != current.get(NORMALIZED_EMAIL_FIELD)
        ):
            raise UserEmailIndexError("user email changed during index initialization")

    if users.count_documents({NORMALIZED_EMAIL_FIELD: {"$exists": False}}) != 0:
        raise UserEmailIndexError("canonical user email backfill is incomplete")

    if not existing:
        try:
            index_name = users.create_index(
                [(NORMALIZED_EMAIL_FIELD, ASCENDING)],
                unique=True,
                name=NORMALIZED_EMAIL_INDEX,
            )
        except DuplicateKeyError:
            raise UserEmailIndexError(
                "duplicate normalized user emails prevent unique index creation; resolve records manually"
            ) from None
        index_info = users.index_information().get(index_name)
        if (
            not index_info
            or index_info.get("unique") is not True
            or index_info.get("key") != [(NORMALIZED_EMAIL_FIELD, ASCENDING)]
            or "partialFilterExpression" in index_info
            or index_info.get("sparse") is True
        ):
            raise UserEmailIndexError("normalized user email uniqueness is not enforced")
