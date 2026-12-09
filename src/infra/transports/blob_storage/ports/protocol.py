from typing import Protocol


class BlobStorageProtocol(Protocol):
    async def upload_file_from_bytes(
        self,
        bucket_name: str,
        file_bytes: str | bytes,
        to_storage_path: str,
        content_type: str,
    ) -> tuple[str, str]:
        pass
