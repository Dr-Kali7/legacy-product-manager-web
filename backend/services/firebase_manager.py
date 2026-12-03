"""
Firebase Manager - Core Firebase operations
"""

import base64
from collections.abc import Iterable
from itertools import islice
from threading import Lock
from typing import Any, Optional

import firebase_admin
from firebase_admin import credentials, firestore, storage
from google.cloud.firestore import DELETE_FIELD
from google.cloud.firestore_v1.base_query import FieldFilter

from services.firebase_config import (
    AppConfig,
    get_firebase_credentials,
    validate_firebase_config,
)
from utils.logging_config import get_logger

logger = get_logger(__name__)


class FirebaseManager:
    """Firebase manager for database and storage operations.

    Thread-safe singleton implementation for Firebase operations.
    Manages Firestore database and Cloud Storage connections.
    """

    _instance: Optional["FirebaseManager"] = None
    _initialized: bool = False
    _lock: Lock = Lock()

    def __new__(cls, storage_bucket_name: str | None = None) -> "FirebaseManager":
        """Create or return existing singleton instance (thread-safe).

        Args:
            storage_bucket_name: Optional storage bucket name (only used on first initialization)

        Returns:
            FirebaseManager instance
        """
        if cls._instance is None:
            with cls._lock:
                if cls._instance is None:
                    cls._instance = super().__new__(cls)
                    cls._instance._pending_storage_bucket = storage_bucket_name  # type: ignore
        return cls._instance

    def __init__(self, storage_bucket_name: str | None = None) -> None:
        """Initialize the Firebase manager (thread-safe).

        Args:
            storage_bucket_name: The name of the storage bucket. Defaults to None.
                Note: Only used on first initialization, subsequent calls are ignored.

        Raises:
            ValueError: If the Firebase configuration is invalid.
        """
        if self._initialized:
            return

        with self._lock:
            if self._initialized:
                return

            if not validate_firebase_config():
                raise ValueError("Firebase configuration is invalid")

            try:
                cred_dict = get_firebase_credentials()
                cred = credentials.Certificate(cred_dict)
                app = firebase_admin.initialize_app(cred)
                logger.info("Firebase initialized successfully")
            except Exception as e:
                logger.info(f"Firebase already initialized: {e}")

            self.db = firestore.client()
            self.db_secondary = firestore.client(database_id=AppConfig.DB_SECONDARY)

            bucket_name = (
                getattr(self, "_pending_storage_bucket", None)
                or storage_bucket_name
                or AppConfig.STORAGE_BUCKET
            )
            self.storage_bucket_name = bucket_name

            if self.storage_bucket_name:
                try:
                    self.bucket = storage.bucket(self.storage_bucket_name, app)
                    logger.info(
                        f"Google Cloud Storage initialized with bucket: {self.storage_bucket_name}"
                    )
                except Exception as e:
                    logger.warning(f"Failed to initialize Google Cloud Storage: {e}")
                    self.bucket = None
            else:
                self.bucket = None

            self._initialized = True
            if hasattr(self, "_pending_storage_bucket"):
                delattr(self, "_pending_storage_bucket")

    def get_dashboard(self, collection_name: str) -> dict[str, Any] | None:
        """Get the dashboard data for a collection.

        Args:
            collection_name (str): The name of the collection.

        Returns:
            Optional[Dict[str, Any]]: The dashboard data.
        """
        try:
            col = self.db.collection(collection_name)

            total = col.count().get()[0][0].value
            low_stock = col.where(filter=FieldFilter("stock", "<", 10)).count().get()[0][0].value
            out_of_stock = col.where(filter=FieldFilter("stock", "==", 0)).count().get()[0][0].value

            return {
                "total": total,
                "low_stock": low_stock,
                "out_of_stock": out_of_stock,
            }
        except Exception as e:
            logger.error(f"Error getting dashboard: {e}")
            return {"total": 0, "low_stock": 0, "out_of_stock": 0}

    def get_data(
        self, collection_name: str, use_secondary_db: bool = False, *keys: str
    ) -> dict[str, Any]:
        """Get data from Firestore.

        Args:
            collection_name (str): The name of the collection.
            *keys: The keys of the document.

        Returns:
            Optional[Dict[str, Any]]: The data.
        """
        try:
            db = self.db if not use_secondary_db else self.db_secondary
            if len(keys) == 0:
                docs = db.collection(collection_name).stream()
                result = {doc.id: doc.to_dict() for doc in docs}
                logger.debug(
                    f"Retrieved {len(result)} documents from collection '{collection_name}'"
                )
                return result

            doc_ref = db.collection(collection_name).document(str(keys[0]))
            doc = doc_ref.get()

            if not doc.exists:
                logger.error(f"Document '{keys[0]}' not found in '{collection_name}'.")
                return {}

            data: dict[str, Any] = doc.to_dict()

            for key in keys[1:]:
                if isinstance(data, dict) and key in data:
                    data = data[key]
                else:
                    return {}

            return data

        except Exception as e:
            logger.error(f"Error retrieving data: {e}")
            return {}

    def add_new_channel(self, channel_name: str, collection_name: str) -> bool:
        """Add a new channel to Firestore.

        Args:
            channel_name (str): The name of the channel.

        Returns:
            bool: True if the channel is added, False otherwise.
        """
        coll_ref = self.db.collection(collection_name)
        for chunk in self.chunks(coll_ref.stream()):
            batch = self.db.batch()
            for doc in chunk:
                if channel_name not in doc.to_dict().get("channels", {}):
                    batch.set(
                        coll_ref.document(doc.id),
                        {"channels": {channel_name: False}},
                        merge=True,
                    )
            batch.commit()
        return True

    def remove_channel(self, channel_name: str, collection_name: str) -> bool:
        """Remove a channel from Firestore.

        Args:
            channel_name (str): The name of the channel.

        Returns:
            bool: True if the channel is removed, False otherwise.
        """
        coll_ref = self.db.collection(collection_name)
        for chunk in self.chunks(coll_ref.stream()):
            batch = self.db.batch()
            for doc in chunk:
                channels = doc.to_dict().get("channels", {})
                if channel_name in channels:
                    del channels[channel_name]
                batch.update(coll_ref.document(doc.id), {"channels": channels})
            batch.commit()
        return True

    def rename_channel(self, old_channel_name: str, new_channel_name: str) -> bool:
        """Rename a channel in Firestore.

        Args:
            old_channel_name (str): The old name of the channel.
            new_channel_name (str): The new name of the channel.

        Returns:
            bool: True if the channel is renamed, False otherwise.
        """
        collection_name = AppConfig.COLLECTION_NAME
        coll_ref = self.db.collection(collection_name)
        for chunk in self.chunks(coll_ref.stream()):
            batch = self.db.batch()
            for doc in chunk:
                channels = doc.to_dict().get("channels", {})
                if old_channel_name in channels:
                    channels[new_channel_name] = channels[old_channel_name]
                    del channels[old_channel_name]
                batch.update(coll_ref.document(doc.id), {"channels": channels})
            batch.commit()
        return True

    def update_data(
        self,
        new_val: Any,
        collection_name: str,
        mode: str = "set",
        use_secondary_db: bool = False,
        *keys: str,
    ) -> bool:
        """Update data in Firestore.

        Args:
            new_val: The new value to set/append/remove
            collection_name: The name of the collection
            mode: The mode of the update ('set', 'append', 'merge', or 'remove'). Defaults to 'set'
            use_secondary_db (bool): Whether to use the secondary database.
            *keys: The keys of the document (document_id, field_path...)

        Returns:
            True if the data is updated, False otherwise
        """
        try:
            db = self.db if not use_secondary_db else self.db_secondary
            if len(keys) == 0:
                coll_ref = db.collection(collection_name)
                for doc in coll_ref.stream():
                    coll_ref.document(doc.id).set(new_val, merge=True)
                return True

            doc_ref = db.collection(collection_name).document(keys[0])
            if mode == "set":
                if len(keys) == 1:
                    doc_ref.set(new_val, merge=False)
                else:
                    field_path = ".".join(keys[1:])
                    doc_ref.update({field_path: new_val})
                return True

            elif mode == "merge":
                if len(keys) == 1:
                    doc_ref.set(new_val, merge=True)
                else:
                    field_path = ".".join(keys[1:])
                    doc_ref.update({field_path: new_val})
                return True

            elif mode == "append":
                if len(keys) == 1:
                    logger.error("For 'append', please specify the document field.")
                    return False
                field_path = ".".join(keys[1:])
                doc_ref.update({field_path: firestore.ArrayUnion([new_val])})
                return True

            elif mode == "remove":
                if len(keys) == 1:
                    logger.error("For 'remove', please specify the document field.")
                    return False
                field_path = ".".join(keys[1:])
                doc_ref.update({field_path: firestore.ArrayRemove([new_val])})
                return True

            else:
                logger.error("Unsupported mode. Use 'set', 'append' or 'remove'.")
                return False

        except Exception as e:
            logger.error(f"Error during update: {e}")
            return False

    def add_document(
        self, data: dict[str, Any], collection_name: str, use_secondary_db: bool = False
    ) -> bool:
        """Add a document to Firestore.

        Args:
            data (Dict[str, Any]): The data.
            collection_name (str): The name of the collection.
            use_secondary_db (bool): Whether to use the secondary database.

        Returns:
            bool: True if the document is added, False otherwise.
        """
        try:
            db = self.db if not use_secondary_db else self.db_secondary

            def convert_types(item: Any) -> Any:
                if isinstance(item, (int, float)):
                    return str(item)
                elif isinstance(item, dict):
                    return {k: convert_types(v) for k, v in item.items()}
                elif isinstance(item, list):
                    return [convert_types(i) for i in item]
                return item

            if isinstance(data, list):
                data = [convert_types(item) for item in data]
            else:
                data = convert_types(data)

            if "sku" in data or "id" in data:
                doc_id = str(data.get("sku") or data["id"])
                db.collection(collection_name).document(doc_id).set(data)
            else:
                db.collection(collection_name).add(data)

            return True

        except Exception as e:
            logger.error(f"Error adding data: {e}")
            return False

    def delete_document(
        self, collection_name: str, document_id: str, use_secondary_db: bool = False
    ) -> bool:
        """Delete a document from Firestore.

        Args:
            collection_name (str): The name of the collection.
            document_id (str): The id of the document.
            use_secondary_db (bool): Whether to use the secondary database.

        Returns:
            bool: True if the document is deleted, False otherwise.
        """
        try:
            db = self.db if not use_secondary_db else self.db_secondary
            db.collection(collection_name).document(document_id).delete()
            logger.info(f"Document '{document_id}' deleted from '{collection_name}'.")
            return True
        except Exception as e:
            logger.error(f"Error deleting document: {e}")
            return False

    def query_by_barcode(self, collection_name: str, barcode: str) -> dict[str, Any]:
        """Search for products by barcode.

        Args:
            collection_name (str): The name of the collection.
            barcode (str): The barcode.

        Returns:
            Dict[str, Any]: The products.
        """
        try:
            results = {}
            barcode_str = str(barcode).strip()

            barcode_numeric = None
            if barcode_str.isdigit():
                barcode_numeric = int(barcode_str)

            try:
                query = self.db.collection(collection_name).where(
                    filter=FieldFilter("barcode", "==", barcode_str)
                )
                docs = query.stream()
                for doc in docs:
                    results[doc.id] = doc.to_dict()
            except Exception as e:
                logger.error(f"Exact search error: {e}")

            if not results and barcode_numeric is not None:
                try:
                    query = self.db.collection(collection_name).where(
                        filter=FieldFilter("barcode", "==", barcode_numeric)
                    )
                    docs = query.stream()
                    for doc in docs:
                        results[doc.id] = doc.to_dict()
                except Exception as e:
                    logger.error(f"Numeric search error: {e}")

            if not results:
                try:
                    query = self.db.collection(collection_name).where(
                        filter=FieldFilter("barcode", "array_contains", barcode_str)
                    )
                    docs = query.stream()
                    for doc in docs:
                        results[doc.id] = doc.to_dict()
                except Exception as e:
                    logger.error(f"Array_contains error: {e}")

                if not results and barcode_numeric is not None:
                    try:
                        query = self.db.collection(collection_name).where(
                            filter=FieldFilter("barcode", "array_contains", barcode_numeric)
                        )
                        docs = query.stream()
                        for doc in docs:
                            results[doc.id] = doc.to_dict()
                    except Exception as e:
                        logger.error(f"Numeric array_contains error: {e}")

            if not results:
                try:
                    query = self.db.collection(collection_name).where(
                        filter=FieldFilter("variant_barcode_index", "array_contains", barcode_str)
                    )
                    docs = query.stream()
                    for doc in docs:
                        results[doc.id] = doc.to_dict()
                except Exception as e:
                    logger.error(f"Variant barcode index array_contains error: {e}")

            logger.info(
                f"Firebase barcode search completed for '{barcode_str}', "
                f"{len(results)} results found."
            )
            return results

        except Exception as e:
            logger.error(f"General error during barcode search: {e}")
            return {}

    def add_column_to_document(
        self,
        doc_ref: firestore.DocumentReference,
        column_name: str,
        default_value: dict | list | str | int | float | bool,
    ) -> bool:
        """Add a column for a specific document in a collection.

        Args:
            doc_ref (firestore.DocumentReference): The reference to the document.
            column_name (str): The name of the column.
            default_value (dict|list|str|int|float|bool): The default value of the column.

        Returns:
            bool: True if the column is added, False otherwise.
        """
        try:
            doc_ref.update({column_name: default_value})
            return True
        except Exception as e:
            logger.error(f"Error adding column: {e}")
            return False

    def update_language_column(
        self,
        doc: firestore.DocumentSnapshot,
        column_name: str,
        new_values: dict,
        max_retries: int = 3,
    ) -> bool:
        """Update the language column for a specific document in a collection.

        Args:
            doc (firestore.DocumentSnapshot): The reference to the document.
            column_name (str): The name of the column.
            new_values: The new values of the column.
            max_retries (int): Maximum number of retry attempts.

        Returns:
            bool: True if the column is updated, False otherwise.
        """
        import time

        for attempt in range(max_retries):
            try:
                old_doc = doc.to_dict()
                doc_ref = doc.reference

                if old_doc.get(column_name) is None:
                    resp = self.add_column_to_document(doc_ref, column_name, {**new_values})
                    return resp

                old_column = old_doc[column_name]
                old_column.update(**new_values)
                doc_ref.update({column_name: old_column})
                return True

            except Exception as e:
                logger.warning(f"Attempt {attempt + 1} failed for document {doc.id}: {e}")
                if attempt < max_retries - 1:
                    wait_time = 2**attempt
                    time.sleep(wait_time)
                    continue
                else:
                    logger.error(f"All {max_retries} attempts failed for document {doc.id}: {e}")
                    return False
        return False

    def update_all_documents_column(
        self, collection_name: str, column_name: str, new_values: dict
    ) -> bool:
        """Update a column for each document in a collection.

        Args:
            collection_name (str): The name of the collection.
            column_name (str): The name of the column.
            new_values: The new values of the column.

        Returns:
            bool: True if the column is updated, False otherwise.
        """
        import time

        from tqdm import tqdm

        try:
            total_docs = self.db.collection(collection_name).count().get()[0][0].value
            logger.info(
                f"Starting batch update for {total_docs} documents "
                f"in collection '{collection_name}'"
            )

            batch_size = 100
            processed = 0

            docs_query = self.db.collection(collection_name).stream()
            docs_list = list(docs_query)

            for i in tqdm(range(0, len(docs_list), batch_size), desc="Processing batches"):
                batch_docs = docs_list[i : i + batch_size]

                for doc in batch_docs:
                    try:
                        resp = self.update_language_column(doc, column_name, new_values)
                        if not resp:
                            logger.warning(f"Failed to update document {doc.id}")
                            continue
                        processed += 1

                        time.sleep(0.01)

                    except Exception as doc_error:
                        logger.error(f"Error updating document {doc.id}: {doc_error}")
                        continue

                time.sleep(0.1)

            logger.info(
                f"Batch update completed. Processed {processed} out of {len(docs_list)} documents"
            )
            return processed > 0

        except Exception as e:
            logger.error(f"Error updating column: {e}")
            return False

    def add_column_to_all_documents(
        self,
        collection_name: str,
        column_name: str,
        default_value: dict | list | str | int | float | bool,
    ) -> bool:
        """Add a column with a default value to all documents in a collection.

        Args:
            collection_name (str): The name of the collection.
            column_name (str): The name of the column to add.
            default_value (dict|list|str|int|float|bool): The default value for the column.

        Returns:
            bool: True if the column was added to at least one document, False otherwise.
        """
        import time

        from tqdm import tqdm

        try:
            total_docs = self.db.collection(collection_name).count().get()[0][0].value
            logger.info(
                f"Starting to add column '{column_name}' to {total_docs} documents "
                f"in collection '{collection_name}'"
            )

            batch_size = 5
            processed = 0

            docs_query = self.db.collection(collection_name).stream()
            docs_list = list(docs_query)

            for i in tqdm(range(0, len(docs_list), batch_size), desc="Processing batches"):
                batch_docs = docs_list[i : i + batch_size]
                batch = self.db.batch()

                for doc in batch_docs:
                    try:
                        doc_data = doc.to_dict()
                        if column_name not in doc_data:
                            doc_ref = doc.reference
                            batch.update(doc_ref, {column_name: default_value})
                            processed += 1
                    except Exception as doc_error:
                        logger.error(f"Error processing document {doc.id}: {doc_error}")
                        continue

                if processed > 0:
                    try:
                        batch.commit()
                        time.sleep(0.1)  # Rate limiting
                    except Exception as batch_error:
                        logger.error(f"Error committing batch: {batch_error}")
                        continue

            logger.info(
                f"Column addition completed. Added '{column_name}' to {processed} "
                f"out of {len(docs_list)} documents"
            )
            return processed > 0

        except Exception as e:
            logger.error(f"Error adding column to all documents: {e}")
            return False

    def remove_column_from_all_documents(
        self,
        collection_name: str,
        column_name: str,
    ) -> bool:
        """Remove a column from all documents in a collection.

        Args:
            collection_name (str): The name of the collection.
            column_name (str): The name of the column to remove.

        Returns:
            bool: True if the column was removed from at least one document, False otherwise.
        """
        import time

        from tqdm import tqdm

        try:
            total_docs = self.db.collection(collection_name).count().get()[0][0].value
            logger.info(
                f"Starting to remove column '{column_name}' from {total_docs} documents "
                f"in collection '{collection_name}'"
            )

            batch_size = 500
            processed = 0

            docs_query = self.db.collection(collection_name).stream()
            docs_list = list(docs_query)

            for i in tqdm(range(0, len(docs_list), batch_size), desc="Processing batches"):
                batch_docs = docs_list[i : i + batch_size]
                batch = self.db.batch()

                for doc in batch_docs:
                    try:
                        doc_data = doc.to_dict()
                        if column_name in doc_data:
                            doc_ref = doc.reference
                            batch.update(doc_ref, {column_name: DELETE_FIELD})
                            processed += 1
                    except Exception as doc_error:
                        logger.error(f"Error processing document {doc.id}: {doc_error}")
                        continue

                if processed > 0:
                    try:
                        batch.commit()
                        time.sleep(0.1)  # Rate limiting
                    except Exception as batch_error:
                        logger.error(f"Error committing batch: {batch_error}")
                        continue

            logger.info(
                f"Column removal completed. Removed '{column_name}' from {processed} "
                f"out of {len(docs_list)} documents"
            )
            return processed > 0

        except Exception as e:
            logger.error(f"Error removing column from all documents: {e}")
            return False

    def upload_file_from_base64(
        self,
        base64_data: str,
        destination_path: str,
        content_type: str = "image/png",
        bucket_name: str | None = None,
    ) -> str | None:
        """Upload a file from base64 data to Firebase Storage.

        Args:
            base64_data (str): Base64 encoded file data (with or without data URL prefix)
            destination_path (str): Path where file should be stored in bucket
            content_type (str): MIME type of the file
            bucket_name (Optional[str]): Bucket name; if provided, uses it instead of default.

        Returns:
            Optional[str]: Public URL of the uploaded file, or None if upload failed
        """

        try:
            bucket_to_use = self.bucket
            if bucket_name:
                try:
                    bucket_to_use = storage.bucket(bucket_name, firebase_admin.get_app())
                    logger.info(f"Using bucket: {bucket_name}")
                except Exception as e:
                    logger.error(f"Failed to get bucket {bucket_name}: {e}")
                    return None

            if not bucket_to_use:
                logger.error("Storage bucket not initialized")
                return None

            if "base64," in base64_data:
                base64_data = base64_data.split("base64,")[1]

            file_data = base64.b64decode(base64_data)

            blob = bucket_to_use.blob(destination_path)
            blob.upload_from_string(file_data, content_type=content_type)

            blob.make_public()

            bucket_label = bucket_name or self.storage_bucket_name
            logger.info(
                f"File uploaded successfully to {destination_path} in bucket {bucket_label}"
            )
            return blob.public_url  # type: ignore

        except Exception as e:
            logger.error(f"Error uploading file to storage: {e}")
            return None

    def delete_file(self, file_path: str, bucket_name: str | None = None) -> bool:
        """Delete a file from Firebase Storage.

        Args:
            file_path (str): Path to the file in the bucket
            bucket_name (Optional[str]): Bucket name; if provided, uses it instead of default.

        Returns:
            bool: True if file was deleted successfully, False otherwise
        """
        try:
            bucket_to_use = self.bucket
            if bucket_name:
                try:
                    bucket_to_use = storage.bucket(bucket_name, firebase_admin.get_app())
                    logger.debug(f"Using bucket for deletion: {bucket_name}")
                except Exception as e:
                    logger.error(f"Failed to get bucket {bucket_name}: {e}")
                    return False

            if not bucket_to_use:
                logger.error("Storage bucket not initialized")
                return False

            blob = bucket_to_use.blob(file_path)
            blob.delete()

            bucket_label = bucket_name or self.storage_bucket_name
            logger.info(f"File deleted successfully: {file_path} from bucket {bucket_label}")
            return True

        except Exception as e:
            logger.error(f"Error deleting file from storage: {e}")
            return False

    def delete_file_by_url(self, file_url: str) -> bool:
        """Delete a file from Firebase Storage using its public URL.

        Extracts the bucket name and file path from the URL and deletes the file
        from the appropriate bucket (supports multiple buckets including product images bucket).

        Args:
            file_url (str): Public URL of the file
                Format: https://storage.googleapis.com/bucket_name/path/to/file

        Returns:
            bool: True if file was deleted successfully, False otherwise
        """
        try:
            if "storage.googleapis.com" not in file_url:
                logger.warning(f"Invalid storage URL format: {file_url[:100]}")
                return False

            # URL structure: https://storage.googleapis.com/bucket_name/path/to/file
            url_parts = file_url.split("storage.googleapis.com/")
            if len(url_parts) < 2:
                logger.warning(f"Could not parse storage URL: {file_url[:100]}")
                return False

            bucket_and_path = url_parts[1]
            first_slash = bucket_and_path.find("/")
            if first_slash == -1:
                logger.warning(f"Could not extract bucket and path from URL: {file_url[:100]}")
                return False

            bucket_name = bucket_and_path[:first_slash]
            file_path = bucket_and_path[first_slash + 1 :]

            return self.delete_file(file_path, bucket_name=bucket_name)

        except Exception as e:
            logger.error(f"Error deleting file by URL: {e}")
            return False

    def download_file_bytes_by_url(self, file_url: str) -> bytes:
        """Download file bytes from Firebase Storage using its public URL via the Admin SDK.

        Uses service account credentials instead of public HTTP access, which works
        even when public access is restricted due to billing or IAM changes.

        Args:
            file_url: Public URL of the file.
                Format: https://storage.googleapis.com/bucket_name/path/to/file

        Returns:
            File bytes.

        Raises:
            ValueError: If the URL format cannot be parsed.
            Exception: If the download fails.
        """
        if "storage.googleapis.com" not in file_url:
            raise ValueError(f"Invalid storage URL format: {file_url[:100]}")

        url_parts = file_url.split("storage.googleapis.com/")
        if len(url_parts) < 2:
            raise ValueError(f"Could not parse storage URL: {file_url[:100]}")

        bucket_and_path = url_parts[1]
        first_slash = bucket_and_path.find("/")
        if first_slash == -1:
            raise ValueError(f"Could not extract bucket and path from URL: {file_url[:100]}")

        bucket_name = bucket_and_path[:first_slash]
        file_path = bucket_and_path[first_slash + 1 :]

        bucket = storage.bucket(bucket_name, firebase_admin.get_app())
        blob = bucket.blob(file_path)
        return blob.download_as_bytes()  # type: ignore

    def chunks(self, iterable: Iterable[Any], size: int = 500) -> Iterable[list[Any]]:
        """Chunk an iterable into smaller lists of a given size."""
        iterator = iter(iterable)
        for first in iterator:
            yield [first] + list(islice(iterator, size - 1))
