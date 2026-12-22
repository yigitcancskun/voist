import hashlib
import logging
import uuid
from collections.abc import Sequence

from openai import AsyncOpenAI

from src.core.config import Settings

try:
    from qdrant_client import AsyncQdrantClient
    from qdrant_client.http import models as qmodels
except ImportError:  # pragma: no cover
    AsyncQdrantClient = None
    qmodels = None

logger = logging.getLogger(__name__)

DEFAULT_BANKING_DOCUMENTS = [
    {
        "id": "banking-card-protection",
        "text": "Kart çalınması veya kayıp bildiriminde ilk adım kartı geçici olarak bloke etmek ve müşteriyi güvenli doğrulama akışına almaktır.",
    },
    {
        "id": "banking-fraud-urgency",
        "text": "Şüpheli işlem ve dolandırıcılık çağrılarında ilk cümle kısa, net ve aksiyon odaklı olmalıdır.",
    },
    {
        "id": "banking-account-access",
        "text": "Hesap erişimi ve şifre sorunlarında önce güvenlik doğrulaması, sonra erişim geri kazanım adımları uygulanmalıdır.",
    },
    {
        "id": "banking-transfer-issue",
        "text": "Transfer ve işlem problemlerinde işlem durumu net olarak anlatılmalı, tamamlanmamış işlemler tamamlandı gibi sunulmamalıdır.",
    },
]


class VectorStoreService:
    def __init__(self, settings: Settings) -> None:
        self.settings = settings
        self._client = (
            AsyncQdrantClient(url=settings.qdrant_url, api_key=settings.qdrant_api_key)
            if AsyncQdrantClient and settings.qdrant_url
            else None
        )
        self._embed_client = (
            AsyncOpenAI(api_key=settings.embedding_api_key, base_url=settings.embedding_base_url)
            if settings.embedding_api_key
            else None
        )
        self._ready = False

    async def ensure_ready(self) -> None:
        if not self._client or not qmodels:
            return
        try:
            await self._ensure_collection(self.settings.qdrant_rag_collection)
            await self._ensure_collection(self.settings.qdrant_conversation_collection)
            await self.seed_default_documents()
            self._ready = True
        except Exception:
            logger.exception("qdrant.ensure_ready_failed")

    async def seed_default_documents(self) -> None:
        if not self._client or not qmodels:
            return
        texts = [document["text"] for document in DEFAULT_BANKING_DOCUMENTS]
        vectors = await self.embed_texts(texts)
        points = [
            qmodels.PointStruct(
                id=str(uuid.uuid5(uuid.NAMESPACE_URL, document["id"])),
                vector=vector,
                payload={
                    "text": document["text"],
                    "source_type": "policy",
                    "language": "tr",
                },
            )
            for document, vector in zip(DEFAULT_BANKING_DOCUMENTS, vectors, strict=False)
        ]
        await self._client.upsert(
            collection_name=self.settings.qdrant_rag_collection,
            wait=True,
            points=points,
        )

    async def index_turn(
        self,
        *,
        session_id: str,
        turn_id: int,
        role: str,
        route: str | None,
        text: str,
        created_at: str,
    ) -> None:
        if not self._client or not qmodels or not text.strip():
            return
        try:
            vector = (await self.embed_texts([text]))[0]
            await self._client.upsert(
                collection_name=self.settings.qdrant_conversation_collection,
                wait=False,
                points=[
                    qmodels.PointStruct(
                        id=str(uuid.uuid5(uuid.NAMESPACE_URL, f"{session_id}-{turn_id}")),
                        vector=vector,
                        payload={
                            "session_id": session_id,
                            "turn_id": turn_id,
                            "speaker": role,
                            "route": route,
                            "text": text,
                            "source_type": "conversation",
                            "created_at": created_at,
                            "language": "tr",
                        },
                    )
                ],
            )
        except Exception:
            logger.exception("qdrant.index_turn_failed session_id=%s turn_id=%s", session_id, turn_id)

    async def search_context(self, query: str, limit: int) -> list[str]:
        if not self._client or not qmodels or not query.strip():
            return []
        try:
            vector = (await self.embed_texts([query]))[0]
            results = await self._client.query_points(
                collection_name=self.settings.qdrant_rag_collection,
                query=vector,
                limit=limit,
                with_payload=True,
            )
            snippets: list[str] = []
            for result in results.points:
                payload = result.payload or {}
                text = payload.get("text")
                if isinstance(text, str):
                    snippets.append(text)
            return snippets
        except Exception:
            logger.exception("qdrant.search_context_failed")
            return []

    async def embed_texts(self, texts: Sequence[str]) -> list[list[float]]:
        if self._embed_client:
            response = await self._embed_client.embeddings.create(
                model=self.settings.embedding_model,
                input=list(texts),
            )
            return [list(item.embedding) for item in response.data]
        return [self._fallback_embedding(text) for text in texts]

    async def _ensure_collection(self, collection_name: str) -> None:
        if not self._client or not qmodels:
            return
        exists = await self._client.collection_exists(collection_name)
        if exists:
            return
        await self._client.create_collection(
            collection_name=collection_name,
            vectors_config=qmodels.VectorParams(
                size=self.settings.embedding_dimensions,
                distance=qmodels.Distance.COSINE,
            ),
        )

    def _fallback_embedding(self, text: str) -> list[float]:
        dimensions = self.settings.embedding_dimensions
        vector = [0.0] * dimensions
        for token in text.lower().split():
            digest = hashlib.sha256(token.encode("utf-8")).digest()
            bucket = int.from_bytes(digest[:4], "big") % dimensions
            direction = 1.0 if digest[4] % 2 == 0 else -1.0
            vector[bucket] += direction
        norm = sum(value * value for value in vector) ** 0.5 or 1.0
        return [value / norm for value in vector]
