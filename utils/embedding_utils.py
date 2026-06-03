import os
import time
from typing import List, Optional


class EmbeddingClient:
    """
    DeepSeek Embedding 客户端（延迟初始化，避免导入时因缺少 API Key 崩溃）

    使用方法：
        client = embedding_client  # 全局单例
        vec = client.embed("这是一段商品描述")
    """

    def __init__(self):
        self._client = None
        self._dim = None

    def _ensure_client(self):
        if self._client is not None:
            return True
        api_key = os.environ.get("DEEPSEEK_API_KEY")
        if not api_key:
            print("[embedding] DEEPSEEK_API_KEY 未设置，embedding 功能不可用")
            return False
        base_url = os.environ.get("DEEPSEEK_BASE_URL", "https://api.deepseek.com")
        self.model = os.environ.get("DEEPSEEK_EMBED_MODEL", "deepseek-embedding")
        from openai import OpenAI
        self._client = OpenAI(api_key=api_key, base_url=base_url)
        return True

    def embed(self, text: str) -> Optional[List[float]]:
        if not text or not text.strip():
            return None
        if not self._ensure_client():
            return None

        for attempt in range(3):
            try:
                resp = self._client.embeddings.create(
                    input=[text],
                    model=self.model,
                )
                vec = resp.data[0].embedding
                if self._dim is None:
                    self._dim = len(vec)
                return vec
            except Exception as e:
                status = getattr(e, 'status_code', None) or getattr(e, 'http_status', None)
                if status in (401, 403):
                    print(f"[embedding] 认证失败，请检查 DEEPSEEK_API_KEY: {e}")
                    return None
                print(f"[embedding] 第{attempt+1}次尝试失败: {e}")
                if attempt < 2:
                    time.sleep(1)
        return None

    @property
    def dim(self):
        return self._dim


# 全局单例（延迟初始化，安全导入）
embedding_client = EmbeddingClient()
