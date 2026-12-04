"""Safe canonical-email backfill and unique-index tests."""

from __future__ import annotations

import mongomock
import pytest
from pymongo.errors import DuplicateKeyError, OperationFailure

from app.security.user_email_index import (
    NORMALIZED_EMAIL_FIELD,
    NORMALIZED_EMAIL_INDEX,
    UserEmailIndexError,
    ensure_user_email_index,
)


def test_backfills_canonical_email_and_creates_global_unique_index() -> None:
    users = mongomock.MongoClient().db.users
    user_id = users.insert_one({"email": "  Alice@Example.test  "}).inserted_id

    ensure_user_email_index(users)

    user = users.find_one({"_id": user_id})
    assert user[NORMALIZED_EMAIL_FIELD] == "alice@example.test"
    info = users.index_information()[NORMALIZED_EMAIL_INDEX]
    assert info["key"] == [(NORMALIZED_EMAIL_FIELD, 1)]
    assert info["unique"] is True
    assert "partialFilterExpression" not in info
    with pytest.raises(DuplicateKeyError):
        users.insert_one({"email": "ALICE@example.test", NORMALIZED_EMAIL_FIELD: "alice@example.test"})


def test_duplicate_existing_emails_stop_without_migrating_or_deleting_records() -> None:
    users = mongomock.MongoClient().db.users
    first = users.insert_one({"email": "Alice@example.test"}).inserted_id
    second = users.insert_one({"email": "alice@example.test "}).inserted_id

    with pytest.raises(UserEmailIndexError, match="duplicate normalized user emails"):
        ensure_user_email_index(users)

    assert users.count_documents({}) == 2
    assert NORMALIZED_EMAIL_FIELD not in users.find_one({"_id": first})
    assert NORMALIZED_EMAIL_FIELD not in users.find_one({"_id": second})
    assert NORMALIZED_EMAIL_INDEX not in users.index_information()


def test_mismatched_preexisting_canonical_value_fails_without_overwriting() -> None:
    users = mongomock.MongoClient().db.users
    user_id = users.insert_one(
        {"email": "alice@example.test", NORMALIZED_EMAIL_FIELD: "different@example.test"}
    ).inserted_id

    with pytest.raises(UserEmailIndexError, match="does not match"):
        ensure_user_email_index(users)

    assert users.find_one({"_id": user_id})[NORMALIZED_EMAIL_FIELD] == "different@example.test"


def test_partial_or_sparse_canonical_email_indexes_are_rejected() -> None:
    for options in (
        {"unique": True, "partialFilterExpression": {"disabled": False}},
        {"unique": True, "sparse": True},
    ):
        users = mongomock.MongoClient().db.users
        users.create_index([(NORMALIZED_EMAIL_FIELD, 1)], **options)
        with pytest.raises(UserEmailIndexError, match="must not be partial or sparse"):
            ensure_user_email_index(users)


def test_existing_non_unique_index_is_not_dropped_or_replaced() -> None:
    users = mongomock.MongoClient().db.users
    users.create_index([(NORMALIZED_EMAIL_FIELD, 1)])
    names_before = set(users.index_information())

    with pytest.raises(UserEmailIndexError, match="not globally unique"):
        ensure_user_email_index(users)

    assert set(users.index_information()) == names_before


def test_index_creation_failure_is_reported_without_dropping_users(monkeypatch) -> None:
    users = mongomock.MongoClient().db.users
    user_id = users.insert_one({"email": "alice@example.test"}).inserted_id
    original_create_index = users.create_index

    def fail_unique_index(keys, **kwargs):
        if kwargs.get("unique") is True:
            raise OperationFailure("index unavailable")
        return original_create_index(keys, **kwargs)

    monkeypatch.setattr(users, "create_index", fail_unique_index)
    with pytest.raises(OperationFailure):
        ensure_user_email_index(users)

    assert users.count_documents({}) == 1
    assert users.find_one({"_id": user_id})[NORMALIZED_EMAIL_FIELD] == "alice@example.test"
