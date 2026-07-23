from pathlib import Path
from unittest.mock import Mock

import pytest
from sqlalchemy.exc import OperationalError
from sqlalchemy.orm import Session

from backend.app.api.dependencies import get_db
from backend.app.core.config import settings
from backend.app.core.token import create_access_token
from backend.app.model.stored_file import StoredFile
from backend.app.model.user import User
from backend.app.services.file_storage import (
    FileStorageError,
    LocalFileStorage,
)


def register_user_and_get_auth_headers(
    client,
    email: str,
) -> dict[str, str]:
    register_response = client.post(
        "/api/v1/auth/register",
        json={
            "email": email,
            "password": "strong-password",
            "full_name": "Test User",
        },
    )

    user_id = register_response.json()["id"]
    access_token = create_access_token(
        subject=str(user_id)
    )

    return {
        "Authorization": f"Bearer {access_token}",
    }


def test_upload_text_file_persists_metadata_and_content(
    client,
    monkeypatch,
    tmp_path: Path,
):
    upload_directory = tmp_path / "uploads"

    monkeypatch.setattr(
        settings,
        "UPLOAD_DIRECTORY",
        upload_directory,
    )

    headers = register_user_and_get_auth_headers(
        client,
        email="upload@example.com",
    )
    content = "Hello, workspace!".encode("utf-8")

    response = client.post(
        "/api/v1/files",
        headers=headers,
        files={
            "file": (
                "notes.txt",
                content,
                "text/plain",
            )
        },
    )

    assert response.status_code == 201

    payload = response.json()

    assert payload["id"] is not None
    assert payload["original_filename"] == "notes.txt"
    assert payload["content_type"] == "text/plain"
    assert payload["size_bytes"] == len(content)
    assert payload["created_at"] is not None
    assert "user_id" not in payload
    assert "storage_key" not in payload

    stored_paths = list(upload_directory.iterdir())

    assert len(stored_paths) == 1
    assert stored_paths[0].name != "notes.txt"
    assert stored_paths[0].read_bytes() == content


@pytest.mark.parametrize(
    (
        "filename",
        "content_type",
        "content",
        "max_size_bytes",
        "expected_status",
        "expected_code",
        "expected_message",
    ),
    [
        (
            "notes.pdf",
            "application/pdf",
            b"hello",
            1024,
            415,
            "unsupported_file_type",
            "Only .txt files are supported.",
        ),
        (
            "notes.txt",
            "text/plain",
            b"\xff",
            1024,
            415,
            "unsupported_file_encoding",
            "File must contain valid UTF-8 text.",
        ),
        (
            "notes.txt",
            "text/plain",
            b"",
            1024,
            400,
            "file_empty",
            "File must not be empty.",
        ),
        (
            "notes.txt",
            "text/plain",
            b"1234",
            3,
            413,
            "file_too_large",
            "File exceeds the maximum allowed size.",
        ),
    ],
)
def test_upload_rejects_invalid_file(
    client,
    monkeypatch,
    tmp_path: Path,
    filename,
    content_type,
    content,
    max_size_bytes,
    expected_status,
    expected_code,
    expected_message,
):
    upload_directory = tmp_path / "uploads"

    monkeypatch.setattr(
        settings,
        "UPLOAD_DIRECTORY",
        upload_directory,
    )
    monkeypatch.setattr(
        settings,
        "MAX_UPLOAD_SIZE_BYTES",
        max_size_bytes,
    )

    headers = register_user_and_get_auth_headers(
        client,
        email="validation@example.com",
    )

    response = client.post(
        "/api/v1/files",
        headers=headers,
        files={
            "file": (
                filename,
                content,
                content_type,
            )
        },
    )

    assert response.status_code == expected_status
    assert response.json() == {
        "error": {
            "code": expected_code,
            "message": expected_message,
        }
    }

    assert not upload_directory.exists()


def test_database_failure_compensation(
    client,
    monkeypatch,
    tmp_path: Path,
):
    db = Mock(spec=Session)
    db.get.return_value = User(
        id=1,
        email="user@example.com",
        hashed_password="hashed-password",
        full_name="Test User",
        is_active=True,
    )

    db.flush.side_effect = OperationalError(
        "INSERT INTO stored_files",
        {},
        Exception("database failure"),
    )

    upload_directory = tmp_path / "uploads"

    monkeypatch.setattr(
        settings,
        "UPLOAD_DIRECTORY",
        upload_directory,
    )

    headers = register_user_and_get_auth_headers(
        client,
        email="validation@example.com",
    )

    def override_get_db():
        yield db

    client.app.dependency_overrides[get_db] = override_get_db

    content = "Hello, workspace!".encode("utf-8")

    response = client.post(
        "/api/v1/files",
        headers=headers,
        files={
            "file": (
                "notes.txt",
                content,
                "text/plain",
            )
        },
    )

    db.rollback.assert_called_once()
    db.commit.assert_not_called()

    assert response.status_code == 500
    assert response.json() == {
        "error": {
            "code": "file_persistence_error",
            "message": "Unable to persist file metadata.",
        }
    }
    assert upload_directory.exists()
    assert list(upload_directory.iterdir()) == []


def test_upload_requires_authentication(client):
    response = client.post(
        "/api/v1/files",
        files={
            "file": (
                "notes.txt",
                b"hello",
                "text/plain",
            )
        },
    )

    assert response.status_code == 401


def test_upload_rejects_inactive_user(
    client,
    monkeypatch,
    tmp_path: Path,
):
    upload_directory = tmp_path / "uploads"
    db = Mock(spec=Session)
    db.get.return_value = User(
        id=1,
        email="inactive@example.com",
        hashed_password="hashed-password",
        full_name="Inactive User",
        is_active=False,
    )

    def override_get_db():
        yield db

    client.app.dependency_overrides[get_db] = override_get_db
    monkeypatch.setattr(
        settings,
        "UPLOAD_DIRECTORY",
        upload_directory,
    )

    access_token = create_access_token(subject="1")
    response = client.post(
        "/api/v1/files",
        headers={
            "Authorization": f"Bearer {access_token}",
        },
        files={
            "file": (
                "notes.txt",
                b"hello",
                "text/plain",
            )
        },
    )

    assert response.status_code == 403
    assert response.json() == {
        "error": {
            "code": "inactive_user",
            "message": "User account is inactive.",
        }
    }
    db.add.assert_not_called()
    assert not upload_directory.exists()


def test_upload_requires_file_field(client):
    headers = register_user_and_get_auth_headers(
        client,
        email="missing-file@example.com",
    )

    response = client.post(
        "/api/v1/files",
        headers=headers,
    )

    assert response.status_code == 422


def test_upload_translates_filesystem_failure(
    client,
    monkeypatch,
    tmp_path: Path,
):
    upload_directory = tmp_path / "uploads"
    upload_directory.write_bytes(b"not a directory")

    monkeypatch.setattr(
        settings,
        "UPLOAD_DIRECTORY",
        upload_directory,
    )

    headers = register_user_and_get_auth_headers(
        client,
        email="storage-failure@example.com",
    )

    response = client.post(
        "/api/v1/files",
        headers=headers,
        files={
            "file": (
                "notes.txt",
                b"hello",
                "text/plain",
            )
        },
    )

    assert response.status_code == 500
    assert response.json() == {
        "error": {
            "code": "file_storage_error",
            "message": "Unable to store file.",
        }
    }
    assert upload_directory.read_bytes() == b"not a directory"


def test_database_failure_keeps_primary_error_when_cleanup_fails(
    client,
    caplog,
    monkeypatch,
    tmp_path: Path,
):
    db = Mock(spec=Session)
    db.get.return_value = User(
        id=1,
        email="user@example.com",
        hashed_password="hashed-password",
        full_name="Test User",
        is_active=True,
    )
    db.flush.side_effect = OperationalError(
        "INSERT INTO stored_files",
        {},
        Exception("database failure"),
    )

    def override_get_db():
        yield db

    def fail_delete(
        _storage: LocalFileStorage,
        _storage_key: str,
    ) -> None:
        raise FileStorageError("delete failed")

    client.app.dependency_overrides[get_db] = override_get_db
    monkeypatch.setattr(
        settings,
        "UPLOAD_DIRECTORY",
        tmp_path / "uploads",
    )
    monkeypatch.setattr(
        LocalFileStorage,
        "delete",
        fail_delete,
    )

    access_token = create_access_token(subject="1")

    with caplog.at_level(
        "ERROR",
        logger="backend.app.api.routes.files",
    ):
        response = client.post(
            "/api/v1/files",
            headers={
                "Authorization": f"Bearer {access_token}",
            },
            files={
                "file": (
                    "notes.txt",
                    b"hello",
                    "text/plain",
                )
            },
        )

    assert response.status_code == 500
    assert response.json()["error"]["code"] == (
        "file_persistence_error"
    )
    assert (
        "Unable to remove file after database failure."
        in caplog.text
    )
    assert len(list((tmp_path / "uploads").iterdir())) == 1


def test_get_stored_text_content_returns_owned_file(
    client,
    monkeypatch,
    tmp_path: Path,
):
    upload_directory = tmp_path / "uploads"

    monkeypatch.setattr(
        settings,
        "UPLOAD_DIRECTORY",
        upload_directory,
    )

    headers = register_user_and_get_auth_headers(
        client,
        email="read-content@example.com",
    )
    original_text = "你好，workspace!"

    upload_response = client.post(
        "/api/v1/files",
        headers=headers,
        files={
            "file": (
                "notes.txt",
                original_text.encode("utf-8"),
                "text/plain",
            )
        },
    )

    assert upload_response.status_code == 201

    uploaded_file = upload_response.json()
    file_id = uploaded_file["id"]

    response = client.get(
        f"/api/v1/files/{file_id}/content",
        headers=headers,
    )

    assert response.status_code == 200
    assert response.json() == {
        "file": uploaded_file,
        "content": original_text,
    }


def test_get_stored_text_content_requires_authentication(client):
    response = client.get("/api/v1/files/1/content")

    assert response.status_code == 401


def test_get_stored_text_content_returns_not_found(
    client,
):
    headers = register_user_and_get_auth_headers(
        client,
        email="missing-content@example.com",
    )

    response = client.get(
        "/api/v1/files/999/content",
        headers=headers,
    )

    assert response.status_code == 404
    assert response.json() == {
        "error": {
            "code": "file_not_found",
            "message": "File not found.",
        }
    }


def test_get_stored_text_content_hides_cross_user_file(
    client,
    monkeypatch,
    tmp_path: Path,
):
    monkeypatch.setattr(
        settings,
        "UPLOAD_DIRECTORY",
        tmp_path / "uploads",
    )
    owner_headers = register_user_and_get_auth_headers(
        client,
        email="content-owner@example.com",
    )
    other_headers = register_user_and_get_auth_headers(
        client,
        email="content-other@example.com",
    )

    upload_response = client.post(
        "/api/v1/files",
        headers=owner_headers,
        files={
            "file": (
                "private.txt",
                b"private content",
                "text/plain",
            )
        },
    )
    file_id = upload_response.json()["id"]

    cross_user_response = client.get(
        f"/api/v1/files/{file_id}/content",
        headers=other_headers,
    )
    owner_response = client.get(
        f"/api/v1/files/{file_id}/content",
        headers=owner_headers,
    )

    assert cross_user_response.status_code == 404
    assert cross_user_response.json()["error"]["code"] == (
        "file_not_found"
    )
    assert owner_response.status_code == 200
    assert owner_response.json()["content"] == "private content"


def test_get_stored_text_content_rolls_back_query_failure(
    client,
):
    db = Mock(spec=Session)
    db.get.return_value = User(
        id=1,
        email="user@example.com",
        hashed_password="hashed-password",
        full_name="Test User",
        is_active=True,
    )
    db.scalar.side_effect = OperationalError(
        "SELECT stored_files",
        {},
        Exception("database failure"),
    )

    def override_get_db():
        yield db

    client.app.dependency_overrides[get_db] = override_get_db
    access_token = create_access_token(subject="1")

    response = client.get(
        "/api/v1/files/1/content",
        headers={
            "Authorization": f"Bearer {access_token}",
        },
    )

    db.scalar.assert_called_once()
    db.rollback.assert_called_once()
    assert response.status_code == 500
    assert response.json() == {
        "error": {
            "code": "file_load_error",
            "message": "Unable to load file metadata.",
        }
    }


def test_get_stored_text_content_translates_missing_physical_file(
    client,
    monkeypatch,
    tmp_path: Path,
):
    upload_directory = tmp_path / "uploads"
    monkeypatch.setattr(
        settings,
        "UPLOAD_DIRECTORY",
        upload_directory,
    )
    headers = register_user_and_get_auth_headers(
        client,
        email="missing-physical@example.com",
    )

    upload_response = client.post(
        "/api/v1/files",
        headers=headers,
        files={
            "file": (
                "notes.txt",
                b"hello",
                "text/plain",
            )
        },
    )
    file_id = upload_response.json()["id"]
    stored_paths = list(upload_directory.iterdir())
    assert len(stored_paths) == 1

    stored_paths[0].unlink()

    response = client.get(
        f"/api/v1/files/{file_id}/content",
        headers=headers,
    )

    assert response.status_code == 500
    assert response.json() == {
        "error": {
            "code": "file_read_error",
            "message": "Unable to read stored file.",
        }
    }


def test_get_stored_text_content_rejects_corrupted_utf8(
    client,
    monkeypatch,
    tmp_path: Path,
):
    upload_directory = tmp_path / "uploads"
    monkeypatch.setattr(
        settings,
        "UPLOAD_DIRECTORY",
        upload_directory,
    )
    headers = register_user_and_get_auth_headers(
        client,
        email="corrupted-content@example.com",
    )

    upload_response = client.post(
        "/api/v1/files",
        headers=headers,
        files={
            "file": (
                "notes.txt",
                b"valid content",
                "text/plain",
            )
        },
    )
    file_id = upload_response.json()["id"]
    stored_paths = list(upload_directory.iterdir())
    assert len(stored_paths) == 1

    stored_paths[0].write_bytes(b"\xff")

    response = client.get(
        f"/api/v1/files/{file_id}/content",
        headers=headers,
    )

    assert response.status_code == 500
    assert response.json() == {
        "error": {
            "code": "file_content_invalid",
            "message": "Stored file content is invalid.",
        }
    }

def test_list_stored_files_returns_only_current_user_files_in_newest_first_order(
    client,
    monkeypatch,
    tmp_path: Path,
):
    header_a = register_user_and_get_auth_headers(
        client,
        email="userA@example.com",
    )
    header_b = register_user_and_get_auth_headers(
        client,
        email="userB@example.com",
    )
    upload_directory = tmp_path / "uploads"

    monkeypatch.setattr(
        settings,
        "UPLOAD_DIRECTORY",
        upload_directory,
    )

    created_files = []

    for filename, content in [
        ("note1.txt", b"1"),
        ("note2.txt", b"2"),
        ("note3.txt", b"3"),
    ]:
        response = client.post(
            "/api/v1/files",
            headers=header_a,
            files={
                "file": (
                    filename,
                    content,
                    "text/plain",
                ),
            },
        )
        assert response.status_code == 201
        created_files.append(response.json())

    response4 = client.post(
        "/api/v1/files",
        headers=header_b,
        files={
            "file": (
                "note4.txt",
                b"4",
                "text/plain",
            ),
        },
    )
    assert response4.status_code == 201

    storefilelist = client.get(
        "/api/v1/files",
        headers=header_a,
    )

    assert storefilelist.status_code == 200
    payload = storefilelist.json()

    assert payload["items"] == list(
        reversed(created_files)
    )
    assert payload["limit"] == 20
    assert payload["offset"] == 0


def test_list_stored_files_returns_empty_list_when_user_has_no_files(client):
    headers = register_user_and_get_auth_headers(
        client,
        email="empty-files@example.com",
    )
    response = client.get(
        "/api/v1/files",
        headers=headers,
    )

    assert response.status_code == 200
    assert response.json() == {
        "items": [],
        "limit": 20,
        "offset": 0,
    }


def test_list_stored_files_applies_limit_and_offset(
    client,
    monkeypatch,
    tmp_path: Path,
):
    headers = register_user_and_get_auth_headers(
        client,
        email="pagination-files@example.com",
    )

    upload_directory = tmp_path / "uploads"

    monkeypatch.setattr(
        settings,
        "UPLOAD_DIRECTORY",
        upload_directory,
    )

    created_files = []

    for filename, content in [
        ("note1.txt", b"1"),
        ("note2.txt", b"2"),
        ("note3.txt", b"3"),
    ]:
        response = client.post(
            "/api/v1/files",
            headers=headers,
            files={
                "file": (
                    filename,
                    content,
                    "text/plain",
                ),
            },
        )
        assert response.status_code == 201
        created_files.append(response.json())

    response = client.get(
        "/api/v1/files?limit=1&offset=1",
        headers=headers,
    )

    assert response.status_code == 200

    payload = response.json()

    assert payload["items"] == [created_files[1]]
    assert payload["limit"] == 1
    assert payload["offset"] == 1


def test_list_stored_files_rolls_back_on_database_failure(client):
    headers = register_user_and_get_auth_headers(
        client,
        email="pagination-files@example.com",
    )

    db = Mock(spec=Session)

    db.get.return_value = User(
        id=1,
        email="pagination-files@example.com",
        hashed_password="hashed-password",
        full_name="Test User",
        is_active=True,
    )
    db.scalars.side_effect = OperationalError(
        "SELECT stored_files",
        {},
        Exception("database failure"),
    )

    def override_get_db():
        yield db

    client.app.dependency_overrides[get_db] = override_get_db

    response = client.get(
        "/api/v1/files",
        headers=headers,
    )

    db.scalars.assert_called_once()
    db.rollback.assert_called_once()
    assert response.status_code == 500
    assert response.json() == {
        "error": {
            "code": "file_list_error",
            "message": "Unable to list files.",
        }
    }


def test_delete_stored_file_removes_metadata_and_physical_file(
    client,
    monkeypatch,
    tmp_path: Path,
):
    headers = register_user_and_get_auth_headers(
        client,
        email="test@test.com",
    )

    upload_directory = tmp_path / "uploads"

    monkeypatch.setattr(
        settings,
        "UPLOAD_DIRECTORY",
        upload_directory,
    )

    upload_response = client.post(
        "/api/v1/files",
        headers=headers,
        files={
            "file": (
                "delete-me.txt",
                b"delete me",
                "text/plain",
            )
        },
    )

    assert upload_response.status_code == 201
    stored_paths = list(upload_directory.iterdir())
    assert len(stored_paths) == 1
    stored_path = stored_paths[0]

    stored_file = upload_response.json()
    file_id = stored_file["id"]

    delete_response = client.delete(
        f"/api/v1/files/{file_id}",
        headers=headers,
    )

    assert delete_response.status_code == 204
    assert delete_response.content == b""

    override_get_db = client.app.dependency_overrides[get_db]
    db_generator = override_get_db()
    db = next(db_generator)

    try:
        assert db.get(StoredFile, file_id) is None
    finally:
        db_generator.close()

    assert not stored_path.exists()


def test_delete_stored_file_keeps_logical_deletion_when_physical_cleanup_fails(
    client,
    monkeypatch,
    tmp_path: Path,
    caplog,
):
    upload_directory = tmp_path / "uploads"

    monkeypatch.setattr(
        settings,
        "UPLOAD_DIRECTORY",
        upload_directory,
    )

    headers = register_user_and_get_auth_headers(
        client,
        email="delete-cleanup-failure@example.com",
    )

    upload_response = client.post(
        "/api/v1/files",
        headers=headers,
        files={
            "file": (
                "delete-me.txt",
                b"delete me",
                "text/plain",
            )
        },
    )

    assert upload_response.status_code == 201

    file_id = upload_response.json()["id"]

    stored_paths = list(upload_directory.iterdir())
    assert len(stored_paths) == 1
    stored_path = stored_paths[0]

    def fail_delete(
        _storage: LocalFileStorage,
        _storage_key: str,
    ) -> None:
        raise FileStorageError("delete failed")

    monkeypatch.setattr(
        LocalFileStorage,
        "delete",
        fail_delete,
    )

    with caplog.at_level(
        "ERROR",
        logger="backend.app.api.routes.files",
    ):
        delete_response = client.delete(
            f"/api/v1/files/{file_id}",
            headers=headers,
        )

    assert delete_response.status_code == 204
    assert delete_response.content == b""

    override_get_db = client.app.dependency_overrides[get_db]
    db_generator = override_get_db()
    db = next(db_generator)

    try:
        assert db.get(StoredFile, file_id) is None
    finally:
        db_generator.close()

    assert stored_path.exists()

    assert (
        "Unable to remove physical file after metadata deletion."
        in caplog.text
    )


def test_delete_stored_file_preserves_physical_file_on_database_failure(
    client,
    monkeypatch,
    tmp_path: Path,
):
    storage = LocalFileStorage(tmp_path)
    storage_key = storage.save(b"delete me")
    stored_path = tmp_path / storage_key

    monkeypatch.setattr(
        settings,
        "UPLOAD_DIRECTORY",
        tmp_path,
    )

    db = Mock(spec=Session)
    db.get.return_value = User(
        id=1,
        email="delete-database-error@example.com",
        hashed_password="hashed-password",
        full_name="Test User",
        is_active=True,
    )

    stored_file = StoredFile(
        id=10,
        user_id=1,
        original_filename="delete-me.txt",
        storage_key=storage_key,
        content_type="text/plain",
        size_bytes=9,
    )
    db.scalar.return_value = stored_file
    db.commit.side_effect = OperationalError(
        "DELETE FROM stored_files",
        {},
        Exception("database failure"),
    )

    def override_get_db():
        yield db

    client.app.dependency_overrides[get_db] = override_get_db

    storage_delete = Mock()
    monkeypatch.setattr(
        LocalFileStorage,
        "delete",
        storage_delete,
    )

    access_token = create_access_token(subject="1")
    response = client.delete(
        "/api/v1/files/10",
        headers={
            "Authorization": f"Bearer {access_token}",
        },
    )

    db.delete.assert_called_once_with(stored_file)
    db.rollback.assert_called_once()
    storage_delete.assert_not_called()
    assert stored_path.exists()
    assert response.status_code == 500
    assert response.json() == {
        "error": {
            "code": "file_delete_error",
            "message": "Unable to delete file.",
        }
    }


def test_delete_stored_file_preserves_other_user_file(
    client,
    monkeypatch,
    tmp_path: Path,
):
    upload_directory = tmp_path / "uploads"
    monkeypatch.setattr(
        settings,
        "UPLOAD_DIRECTORY",
        upload_directory,
    )

    owner_headers = register_user_and_get_auth_headers(
        client,
        email="delete-owner@example.com",
    )
    other_user_headers = register_user_and_get_auth_headers(
        client,
        email="delete-other-user@example.com",
    )

    upload_response = client.post(
        "/api/v1/files",
        headers=owner_headers,
        files={
            "file": (
                "private.txt",
                b"private content",
                "text/plain",
            )
        },
    )
    assert upload_response.status_code == 201

    file_id = upload_response.json()["id"]
    stored_paths = list(upload_directory.iterdir())
    assert len(stored_paths) == 1
    stored_path = stored_paths[0]

    delete_response = client.delete(
        f"/api/v1/files/{file_id}",
        headers=other_user_headers,
    )

    assert delete_response.status_code == 404
    assert delete_response.json() == {
        "error": {
            "code": "file_not_found",
            "message": "File not found.",
        }
    }
    assert stored_path.exists()

    owner_response = client.get(
        f"/api/v1/files/{file_id}/content",
        headers=owner_headers,
    )
    assert owner_response.status_code == 200
    assert owner_response.json()["content"] == "private content"


def test_delete_stored_file_returns_not_found_for_missing_file(client):
    headers = register_user_and_get_auth_headers(
        client,
        email="delete-missing@example.com",
    )

    response = client.delete(
        "/api/v1/files/999",
        headers=headers,
    )

    assert response.status_code == 404
    assert response.json() == {
        "error": {
            "code": "file_not_found",
            "message": "File not found.",
        }
    }


def test_download_stored_file_returns_original_bytes_and_attachment_headers(
    client,
    monkeypatch,
    tmp_path: Path,
):
    upload_directory = tmp_path / "uploads"

    monkeypatch.setattr(
        settings,
        "UPLOAD_DIRECTORY",
        upload_directory,
    )

    headers = register_user_and_get_auth_headers(
        client,
        email="download-file@example.com",
    )

    content = "Hello, raw download!".encode("utf-8")

    upload_response = client.post(
        "/api/v1/files",
        headers=headers,
        files={
            "file": (
                "download-notes.txt",
                content,
                "text/plain",
            )
        },
    )

    assert upload_response.status_code == 201

    file_id = upload_response.json()["id"]

    response = client.get(
        f"/api/v1/files/{file_id}/download",
        headers=headers,
    )

    assert response.status_code == 200
    assert response.content == content

    assert response.headers["content-type"].startswith(
        "text/plain"
    )
    assert response.headers["content-length"] == str(
        len(content)
    )

    content_disposition = response.headers[
        "content-disposition"
    ]

    assert "attachment" in content_disposition
    assert "download-notes.txt" in content_disposition


def test_download_stored_file_returns_stable_error_when_physical_file_is_missing(
    client,
    monkeypatch,
    tmp_path: Path,
):
    upload_directory = tmp_path / "uploads"

    monkeypatch.setattr(
        settings,
        "UPLOAD_DIRECTORY",
        upload_directory,
    )

    headers = register_user_and_get_auth_headers(
        client,
        email="download-missing-physical@example.com",
    )

    upload_response = client.post(
        "/api/v1/files",
        headers=headers,
        files={
            "file": (
                "missing.txt",
                b"missing content",
                "text/plain",
            )
        },
    )

    assert upload_response.status_code == 201

    file_id = upload_response.json()["id"]

    stored_paths = list(upload_directory.iterdir())
    assert len(stored_paths) == 1

    stored_paths[0].unlink()

    response = client.get(
        f"/api/v1/files/{file_id}/download",
        headers=headers,
    )

    assert response.status_code == 500
    assert response.json() == {
        "error": {
            "code": "file_read_error",
            "message": "Unable to read stored file.",
        }
    }


def test_download_stored_file_hides_other_user_file(
    client,
    monkeypatch,
    tmp_path: Path,
):
    upload_directory = tmp_path / "uploads"
    monkeypatch.setattr(
        settings,
        "UPLOAD_DIRECTORY",
        upload_directory,
    )

    owner_headers = register_user_and_get_auth_headers(
        client,
        email="download-owner@example.com",
    )
    other_user_headers = register_user_and_get_auth_headers(
        client,
        email="download-other-user@example.com",
    )

    content = b"private download"
    upload_response = client.post(
        "/api/v1/files",
        headers=owner_headers,
        files={
            "file": (
                "private.txt",
                content,
                "text/plain",
            )
        },
    )
    assert upload_response.status_code == 201

    file_id = upload_response.json()["id"]
    other_user_response = client.get(
        f"/api/v1/files/{file_id}/download",
        headers=other_user_headers,
    )

    assert other_user_response.status_code == 404
    assert other_user_response.json() == {
        "error": {
            "code": "file_not_found",
            "message": "File not found.",
        }
    }

    owner_response = client.get(
        f"/api/v1/files/{file_id}/download",
        headers=owner_headers,
    )
    assert owner_response.status_code == 200
    assert owner_response.content == content


def test_download_stored_file_rolls_back_database_failure(client):
    db = Mock(spec=Session)
    db.get.return_value = User(
        id=1,
        email="download-database-error@example.com",
        hashed_password="hashed-password",
        full_name="Test User",
        is_active=True,
    )
    db.scalar.side_effect = OperationalError(
        "SELECT stored_files",
        {},
        Exception("database failure"),
    )

    def override_get_db():
        yield db

    client.app.dependency_overrides[get_db] = override_get_db

    access_token = create_access_token(subject="1")
    response = client.get(
        "/api/v1/files/10/download",
        headers={
            "Authorization": f"Bearer {access_token}",
        },
    )

    db.rollback.assert_called_once()
    assert response.status_code == 500
    assert response.json() == {
        "error": {
            "code": "file_load_error",
            "message": "Unable to load file metadata.",
        }
    }


def test_download_stored_file_supports_byte_range(
    client,
    monkeypatch,
    tmp_path: Path,
):
    upload_directory = tmp_path / "uploads"
    monkeypatch.setattr(
        settings,
        "UPLOAD_DIRECTORY",
        upload_directory,
    )
    headers = register_user_and_get_auth_headers(
        client,
        email="download-range@example.com",
    )
    content = b"private download"
    upload_response = client.post(
        "/api/v1/files",
        headers=headers,
        files={
            "file": (
                "private.txt",
                content,
                "text/plain",
            )
        },
    )
    assert upload_response.status_code == 201
    file_id = upload_response.json()["id"]

    headers["Range"] = "bytes=0-4"
    download_response = client.get(
        f"/api/v1/files/{file_id}/download",
        headers=headers,
    )

    assert download_response.status_code == 206
    assert download_response.content == b"priva"
    assert download_response.headers["accept-ranges"] == "bytes"
    assert download_response.headers[
        "content-range"
    ] == f"bytes 0-4/{len(content)}"
    assert download_response.headers["content-length"] == "5"
    assert len(download_response.content) == 5
