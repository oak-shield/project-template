import asyncio
from collections.abc import AsyncIterator

from google.api_core.exceptions import GoogleAPICallError
from google.auth.credentials import AnonymousCredentials
from google.cloud import storage

from src.infra.observability.tracing import Category, traced
from src.infra.transports.blob_storage.ports.protocol import BlobStorageProtocol
from src.infra.transports.exceptions import TransportError


def _build_client(api_endpoint: str = "") -> storage.Client:
    if not api_endpoint:
        return storage.Client()
    return storage.Client(
        project="local-emulator",
        client_options={"api_endpoint": api_endpoint},
        credentials=AnonymousCredentials(),
    )


class GcpStorageAdapter(BlobStorageProtocol):
    def __init__(self, client: storage.Client | None = None) -> None:
        self._client = client or _build_client()

    @traced(Category.STORAGE)
    async def upload_file_from_bytes(
        self,
        bucket_name: str,
        file_bytes: str | bytes,
        to_storage_path: str,
        content_type: str,
    ) -> tuple[str, str]:
        try:
            await asyncio.to_thread(
                self._upload, bucket_name, file_bytes, to_storage_path, content_type
            )
        except GoogleAPICallError as exc:
            raise TransportError(str(exc)) from exc

        return bucket_name, to_storage_path

    def _upload(
        self,
        bucket_name: str,
        file_bytes: str | bytes,
        to_storage_path: str,
        content_type: str,
    ) -> None:
        blob = self._client.bucket(bucket_name).blob(to_storage_path)
        blob.upload_from_string(file_bytes, content_type=content_type)

    @traced(Category.STORAGE)
    async def download_file_as_bytes(self, bucket_name: str, storage_path: str) -> bytes:
        try:
            return await asyncio.to_thread(self._download, bucket_name, storage_path)
        except GoogleAPICallError as exc:
            raise TransportError(str(exc)) from exc

    def _download(self, bucket_name: str, storage_path: str) -> bytes:
        data: bytes = self._client.bucket(bucket_name).blob(storage_path).download_as_bytes()
        return data

    def close(self) -> None:
        self._client.close()


async def provide_gcp_storage_adapter(api_endpoint: str = "") -> AsyncIterator[GcpStorageAdapter]:
    adapter = GcpStorageAdapter(client=_build_client(api_endpoint))
    try:
        yield adapter
    finally:
        await asyncio.to_thread(adapter.close)
