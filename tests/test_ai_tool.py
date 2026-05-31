# tests/test_ai_tool.py
import unittest
from src.tools.ai_tool import AITool

class TestAITool(unittest.TestCase):

    def test_generate_embedding_success(self):
        """正常生成128维向量"""
        text = "iPhone 14 Pro 黑色 256G 九成新"
        emb = AITool.generate_embedding(text)
        self.assertIsNotNone(emb)
        self.assertEqual(len(emb), 128)
        self.assertTrue(all(-1 <= v <= 1 for v in emb))

    def test_generate_embedding_empty(self):
        """空文本应返回None"""
        emb = AITool.generate_embedding("")
        self.assertIsNone(emb)

if __name__ == '__main__':
    unittest.main()
