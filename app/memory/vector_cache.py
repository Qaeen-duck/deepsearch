import faiss
import numpy as np
import json
import os
from typing import Optional
from sentence_transformers import SentenceTransformer


class VectorCache:
    def __init__(
            self,
            embedding_model: str,
            index_path: str = "data/faiss.index",
            metadata_path: str = "data/faiss_meta.json"
    ):
        self.embedder = SentenceTransformer(embedding_model)

        self.index_path = index_path
        self.metadata_path = metadata_path

        # 动态获取 embedding 维度
        test_vec = self.embedder.encode(
            "test",
            normalize_embeddings=True,
            convert_to_numpy=True
        )
        self.dim = test_vec.shape[0]
        print(f"[VectorCache] embedding dim = {self.dim}")

        # 初始化 index（cosine 相似度 → inner product）
        self.index = faiss.IndexFlatIP(self.dim)

        # metadata：id → report_id
        self.metadata = []

        # 尝试加载已有数据
        self._load()

        # 如果加载后 index 非空，做一致性校验
        if self.index.ntotal > 0:
            if self.index.d != self.dim:
                raise ValueError(
                    f"❌ FAISS 维度({self.index.d}) != 当前 embedding 维度({self.dim})"
                )

    # ==================== 初始化加载 ====================
    def _load(self):
        if os.path.exists(self.index_path):
            self.index = faiss.read_index(self.index_path)

        if os.path.exists(self.metadata_path):
            with open(self.metadata_path, "r", encoding="utf-8") as f:
                self.metadata = json.load(f)

    def _save(self):
        os.makedirs(os.path.dirname(self.index_path), exist_ok=True)
        os.makedirs(os.path.dirname(self.metadata_path), exist_ok=True)

        faiss.write_index(self.index, self.index_path)

        with open(self.metadata_path, "w", encoding="utf-8") as f:
            json.dump(self.metadata, f, ensure_ascii=False, indent=2)

    # ==================== embedding ===================
    def _embed(self, text: str) -> np.ndarray:
        vec = self.embedder.encode(
            text,
            normalize_embeddings=True,
            convert_to_numpy=True
        )
        return vec.astype("float32")

    # ==================== 查询（语义缓存命中） ====================
    def search(self, query: str, top_k: int = 3, threshold: float = 0.85) -> Optional[dict]:
        """返回最相似的缓存结果"""
        if len(self.metadata) == 0:
            return None

        print("Semantic Searching...")

        query_vec = self._embed(query).reshape(1, -1)

        # 维度保护
        if query_vec.shape[1] != self.index.d:
            raise ValueError(
                f"维度不一致: vec={query_vec.shape[1]}, index={self.index.d}"
            )

        scores, indices = self.index.search(query_vec, top_k)   # 返回相似度和索引

        for score, idx in zip(scores[0], indices[0]):
            if idx == -1:
                continue

            if score >= threshold:
                return {
                    "score": float(score),
                    "metadata": self.metadata[idx]
                }

        return None

    # ==================== 写入缓存 ====================
    def add(
            self,
            query: str,
            report_id: str,
            summary: str,
            file_path: str
    ):

        vec = self._embed(query).reshape(1, -1)

        if vec.shape[1] != self.index.d:
            raise ValueError(
                f"维度不一致: vec={vec.shape[1]}, index={self.index.d}"
            )

        self.index.add(vec)

        self.metadata.append({
            "query": query,
            "report_id": report_id,
            "summary": summary,
            "file_path": file_path
        })

        self._save()