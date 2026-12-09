from src.infra.transports.blob_storage.ports.protocol import BlobStorageProtocol


class FakeBlobStorage(BlobStorageProtocol):
    """In-memory blob storage: {(bucket, path): bytes}."""

    def __init__(self, error: Exception | None = None) -> None:
        self.blobs: dict[tuple[str, str], bytes] = {}
        self.error = error

    async def upload_file_from_bytes(
        self,
        bucket_name: str,
        file_bytes: str | bytes,
        to_storage_path: str,
        content_type: str,
    ) -> tuple[str, str]:
        if self.error is not None:
            raise self.error
        data = file_bytes.encode() if isinstance(file_bytes, str) else file_bytes
        self.blobs[(bucket_name, to_storage_path)] = data
        return bucket_name, to_storage_path
