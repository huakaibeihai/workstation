from pathlib import Path
from uuid import UUID

import pytest

from backend.app.services.file_storage import (
    FileStorageError,
    LocalFileStorage,
)


def test_save_creates_directory_and_writes_content(tmp_path: Path):
    upload_directory = tmp_path / "uploads"
    storage = LocalFileStorage(upload_directory)
    content = b"hello workspace"

    storage_key = storage.save(content)

    assert str(UUID(storage_key)) == storage_key
    assert upload_directory.is_dir()
    assert (upload_directory / storage_key).read_bytes() == content


def test_save_generates_unique_storage_keys(tmp_path: Path):
    storage = LocalFileStorage(tmp_path)

    first_key = storage.save(b"first")
    second_key = storage.save(b"second")

    assert first_key != second_key
    assert (tmp_path / first_key).read_bytes() == b"first"
    assert (tmp_path / second_key).read_bytes() == b"second"


def test_delete_removes_stored_file(tmp_path: Path):
    storage = LocalFileStorage(tmp_path)
    storage_key = storage.save(b"hello")
    stored_path = tmp_path / storage_key

    storage.delete(storage_key)

    assert not stored_path.exists()


def test_delete_ignores_missing_file(tmp_path: Path):
    storage = LocalFileStorage(tmp_path)

    storage.delete("253b510d-46de-4995-b4cb-e22695cc76a7")


def test_save_translates_filesystem_error(tmp_path: Path):
    upload_directory = tmp_path / "uploads"

    # 故意创建同名普通文件，使 storage 无法把它创建成目录。
    upload_directory.write_bytes(b"not a directory")

    storage = LocalFileStorage(upload_directory)

    with pytest.raises(FileStorageError) as exc_info:
        storage.save(b"hello")

    assert isinstance(exc_info.value.__cause__, OSError)


def test_delete_translates_filesystem_error(tmp_path: Path):
    storage = LocalFileStorage(tmp_path)
    storage_key = "253b510d-46de-4995-b4cb-e22695cc76a7"

    (tmp_path / storage_key).mkdir()

    with pytest.raises(FileStorageError) as exc_info:
        storage.delete(storage_key)

    assert isinstance(exc_info.value.__cause__, OSError)


def test_read_return_stored_content(tmp_path: Path):
    storage = LocalFileStorage(tmp_path)
    content = b"hello workspace"

    storage_key = storage.save(content)

    assert storage.read(storage_key) == content

def test_read_translates_filesystem_error(tmp_path: Path):
    storage = LocalFileStorage(tmp_path)

    with pytest.raises(FileStorageError) as exc_info:
        storage.read(
            "253b510d-46de-4995-b4cb-e22695cc76a7"
        )

    assert isinstance(
        exc_info.value.__cause__,
        FileNotFoundError,
    )


def test_get_file_path_returns_existing_file(tmp_path: Path):
    upload_path = tmp_path / "123"
    storage = LocalFileStorage(upload_path)
    content = b"123"
    storage_key = storage.save(content)
    path = storage.get_file_path(storage_key)

    assert path == upload_path / storage_key


def test_get_file_path_translates_missing_file(tmp_path: Path):
    upload_path = tmp_path / "123"
    storage = LocalFileStorage(upload_path)

    with pytest.raises(FileStorageError) as error:
        storage.get_file_path("123")

    assert isinstance(
        error.value.__cause__,
        FileNotFoundError,
    )
