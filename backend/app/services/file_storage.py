from pathlib import Path
from uuid import uuid4


class FileStorageError(Exception):
    pass


class LocalFileStorage:
    def __init__(self, upload_directory: Path) -> None:
        self.upload_directory = upload_directory

    def save(self, content: bytes) -> str:
        storage_key = str(uuid4())
        stored_path = self.upload_directory / storage_key

        try:
            self.upload_directory.mkdir(
                parents=True,
                exist_ok=True,
            )
            stored_path.write_bytes(content)
        except OSError as error:
            raise FileStorageError(
                "Failed to store file."
            ) from error

        return storage_key

    def delete(self, storage_key: str) -> None:
        stored_path = self.upload_directory / storage_key

        try:
            stored_path.unlink(missing_ok=True)
        except OSError as error:
            raise FileStorageError(
                "Failed to delete stored file."
            ) from error

    def read(self,storage_key: str) -> bytes :
        stored_path = self.upload_directory / storage_key

        try:
            return stored_path.read_bytes()
        except OSError as error:
            raise FileStorageError(
                "Failed to read stored file."
            ) from error

    def get_file_path(
        self,
        storage_key: str,
    ) -> Path:
        stored_path = self.upload_directory / storage_key
        try:
            if stored_path.is_file():
                return stored_path

            raise FileNotFoundError(
                "Failed to locate stored file."
            )
        except OSError as error:
            raise FileStorageError(
                "Failed to locate stored file."
            ) from error
