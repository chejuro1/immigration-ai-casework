
import os
import logging

from azure.identity import DefaultAzureCredential
from azure.storage.blob import BlobServiceClient, ContentSettings


logger = logging.getLogger(__name__)


class BlobStorageService:

    def __init__(self):
        self.account_name = os.environ["AZURE_STORAGE_ACCOUNT_NAME"]
        self.container_name = os.environ.get(
            "AZURE_STORAGE_CONTAINER_NAME",
            "case-documents"
        )

        self.account_url = (
            f"https://{self.account_name}.blob.core.windows.net"
        )

        self.credential = DefaultAzureCredential()

        self.blob_service_client = BlobServiceClient(
            account_url=self.account_url,
            credential=self.credential,
        )

        self.container_client = (
            self.blob_service_client.get_container_client(
                self.container_name
            )
        )

    def upload_document(
        self,
        blob_name: str,
        file_content: bytes,
        content_type: str,
    ):
        blob_client = self.container_client.get_blob_client(blob_name)

        blob_client.upload_blob(
            file_content,
            overwrite=False,
            content_settings=ContentSettings(
                content_type=content_type
            ),
        )

        logger.info("Uploaded document to Blob Storage: %s", blob_name)

    def download_document(self, blob_name: str) -> bytes:
        blob_client = self.container_client.get_blob_client(blob_name)

        downloader = blob_client.download_blob()

        return downloader.readall()

    def delete_document(self, blob_name: str):
        blob_client = self.container_client.get_blob_client(blob_name)

        blob_client.delete_blob()

        logger.info("Deleted document from Blob Storage: %s", blob_name)


blob_storage_service = BlobStorageService()
