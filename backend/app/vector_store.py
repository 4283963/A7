import os
import uuid
import logging
from typing import List, Dict, Any, Optional
from .config import settings
from .retry_utils import (
    with_llm_retry,
    with_timeout,
    async_safe_execute,
    RETRYABLE_EXCEPTIONS,
)
from .circuit_breaker import CircuitBreakerRegistry

logger = logging.getLogger(__name__)


class VectorStoreService:
    def __init__(self):
        self.use_mock = not settings.OPENAI_API_KEY or settings.OPENAI_API_KEY == "your_openai_api_key_here"
        self.collection = None
        self._client = None
        self._embedding_function = None

        self._breaker = CircuitBreakerRegistry.get(
            "vector_store",
            failure_threshold=5,
            recovery_timeout=60.0,
            expected_exceptions=RETRYABLE_EXCEPTIONS,
        )

        self._init_chroma()

    def _init_chroma(self):
        try:
            import chromadb
            from chromadb.config import Settings as ChromaSettings

            os.makedirs(settings.CHROMA_PERSIST_DIR, exist_ok=True)

            self._client = chromadb.PersistentClient(
                path=settings.CHROMA_PERSIST_DIR,
                settings=ChromaSettings(anonymized_telemetry=False)
            )

            if self.use_mock:
                from chromadb.utils import embedding_functions
                self._embedding_function = embedding_functions.DefaultEmbeddingFunction()
            else:
                from langchain_openai import OpenAIEmbeddings
                self._embedding_function = OpenAIEmbeddings(
                    model=settings.EMBEDDING_MODEL,
                    api_key=settings.OPENAI_API_KEY
                )

            self.collection = self._client.get_or_create_collection(
                name="contract_clauses",
                embedding_function=self._embedding_function,
                metadata={"description": "Contract clauses and their embeddings"}
            )

            logger.info("Chroma vector store initialized successfully")
        except Exception as e:
            logger.warning(f"Chroma initialization failed, using mock mode: {e}")
            self.use_mock = True
            self._mock_embeddings = {}

    @with_llm_retry(max_attempts=3, min_wait=1.0, max_wait=5.0)
    @with_timeout(30.0)
    @CircuitBreakerRegistry.get("vector_store")
    async def _get_embedding(self, text: str) -> List[float]:
        if self.use_mock:
            return self._mock_embedding(text)

        try:
            if isinstance(self._embedding_function, list):
                return self._embedding_function
            result = self._embedding_function.embed_query(text)
            return result
        except Exception as e:
            logger.error(f"Failed to get embedding: {e}")
            return self._mock_embedding(text)

    def _mock_embedding(self, text: str) -> List[float]:
        import hashlib
        import numpy as np

        text_bytes = text.encode('utf-8')
        hash_obj = hashlib.md5(text_bytes)
        hash_hex = hash_obj.hexdigest()

        np.random.seed(int(hash_hex[:8], 16))
        embedding = np.random.randn(384).astype(float)
        embedding = embedding / np.linalg.norm(embedding)
        return embedding.tolist()

    async def add_clause(
        self,
        clause_id: str,
        text: str,
        metadata: Dict[str, Any]
    ) -> str:
        try:
            vector_id = metadata.get("vector_id") or f"clause_{clause_id}_{uuid.uuid4().hex[:8]}"

            if self.collection is not None and not self.use_mock:
                try:
                    self.collection.upsert(
                        documents=[text],
                        ids=[vector_id],
                        metadatas=[{
                            "clause_id": clause_id,
                            "contract_id": metadata.get("contract_id", ""),
                            "clause_type": metadata.get("clause_type", ""),
                            "is_edited": metadata.get("is_edited", 0),
                            **metadata
                        }]
                    )
                    logger.info(f"Added clause {clause_id} to vector store with ID {vector_id}")
                except Exception as e:
                    logger.warning(f"Failed to add to Chroma, using mock: {e}")
                    self._mock_embeddings[vector_id] = {
                        "text": text,
                        "clause_id": clause_id,
                        "metadata": metadata
                    }
            else:
                self._mock_embeddings[vector_id] = {
                    "text": text,
                    "clause_id": clause_id,
                    "metadata": metadata
                }

            return vector_id
        except Exception as e:
            logger.error(f"Error adding clause to vector store: {e}", exc_info=True)
            return f"clause_{clause_id}_{uuid.uuid4().hex[:8]}"

    async def update_clause(
        self,
        clause_id: str,
        new_text: str,
        metadata: Dict[str, Any],
        old_vector_id: Optional[str] = None
    ) -> str:
        try:
            if old_vector_id and self.collection is not None and not self.use_mock:
                try:
                    self.collection.delete(ids=[old_vector_id])
                    logger.info(f"Deleted old vector {old_vector_id}")
                except Exception as e:
                    logger.warning(f"Failed to delete old vector: {e}")

            vector_id = await self.add_clause(clause_id, new_text, metadata)
            logger.info(f"Updated clause {clause_id} in vector store")
            return vector_id
        except Exception as e:
            logger.error(f"Error updating clause in vector store: {e}", exc_info=True)
            return old_vector_id or f"clause_{clause_id}_{uuid.uuid4().hex[:8]}"

    async def delete_clause(self, vector_id: str):
        try:
            if self.collection is not None and not self.use_mock:
                self.collection.delete(ids=[vector_id])
                logger.info(f"Deleted vector {vector_id}")
            elif vector_id in self._mock_embeddings:
                del self._mock_embeddings[vector_id]
        except Exception as e:
            logger.error(f"Error deleting clause from vector store: {e}")

    async def search_similar(
        self,
        query_text: str,
        contract_id: Optional[str] = None,
        top_k: int = 5
    ) -> List[Dict[str, Any]]:
        try:
            if self.collection is not None and not self.use_mock:
                query_embedding = await self._get_embedding(query_text)

                where = None
                if contract_id:
                    where = {"contract_id": contract_id}

                results = self.collection.query(
                    query_embeddings=[query_embedding],
                    n_results=top_k,
                    where=where
                )

                matches = []
                for i in range(len(results["ids"][0])):
                    matches.append({
                        "id": results["ids"][0][i],
                        "text": results["documents"][0][i],
                        "metadata": results["metadatas"][0][i],
                        "distance": results["distances"][0][i] if "distances" in results else None
                    })
                return matches
            else:
                return self._mock_search(query_text, contract_id, top_k)
        except Exception as e:
            logger.error(f"Error searching vector store: {e}", exc_info=True)
            return self._mock_search(query_text, contract_id, top_k)

    def _mock_search(
        self,
        query_text: str,
        contract_id: Optional[str] = None,
        top_k: int = 5
    ) -> List[Dict[str, Any]]:
        matches = []
        query_lower = query_text.lower()

        for vector_id, data in self._mock_embeddings.items():
            if contract_id and data["metadata"].get("contract_id") != contract_id:
                continue

            text = data["text"].lower()
            if any(word in text for word in query_lower.split()):
                matches.append({
                    "id": vector_id,
                    "text": data["text"],
                    "metadata": data["metadata"],
                    "distance": 0.5
                })

        return matches[:top_k]


vector_store = VectorStoreService()
