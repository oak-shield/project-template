"""GcpStorageAdapter against the GCS emulator (`docker compose up -d`)."""

import uuid

import pytest
from google.cloud import storage

from src.infra.transports.blob_storage.adapters.gcp_storage import GcpStorageAdapter
from src.infra.transports.exceptions import TransportError
from tests.fakes.otel import RecordedSpans


@pytest.fixture
def adapter(storage_client: storage.Client) -> GcpStorageAdapter:
    return GcpStorageAdapter(client=storage_client)


async def test_downloads_the_bytes_that_were_uploaded(
    adapter: GcpStorageAdapter, bucket: storage.Bucket
) -> None:
    path = f"tests/{uuid.uuid4()}.csv"
    content = "Título;Autor;Código\r\n".encode("latin-1")
    await adapter.upload_file_from_bytes(
        bucket_name=bucket.name,
        file_bytes=content,
        to_storage_path=path,
        content_type="text/csv",
    )

    downloaded = await adapter.download_file_as_bytes(bucket_name=bucket.name, storage_path=path)

    assert downloaded == content


async def test_missing_path_raises_transport_error(
    adapter: GcpStorageAdapter, bucket: storage.Bucket
) -> None:
    with pytest.raises(TransportError):
        await adapter.download_file_as_bytes(
            bucket_name=bucket.name, storage_path=f"tests/{uuid.uuid4()}.csv"
        )


async def test_each_upload_and_download_is_a_storage_span(
    adapter: GcpStorageAdapter, bucket: storage.Bucket, spans: RecordedSpans
) -> None:
    path = f"tests/{uuid.uuid4()}.csv"
    await adapter.upload_file_from_bytes(
        bucket_name=bucket.name,
        file_bytes=b"a;b",
        to_storage_path=path,
        content_type="text/csv",
    )
    await adapter.download_file_as_bytes(bucket_name=bucket.name, storage_path=path)

    for name in (
        "GcpStorageAdapter.upload_file_from_bytes",
        "GcpStorageAdapter.download_file_as_bytes",
    ):
        assert spans.named(name).attributes["app.io.category"] == "storage"  # type: ignore[index]
