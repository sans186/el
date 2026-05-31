# tests/test_recommend.py
import unittest
import random
from src.tools.recommend import RecommendEngine

class TestRecommendEngine(unittest.TestCase):

    def setUp(self):
        self.engine = RecommendEngine()

    def test_cosine_similarity(self):
        vec_a = [1.0, 0.0, 0.0]
        vec_b = [0.0, 1.0, 0.0]
        vec_c = [1.0, 0.0, 0.0]

        sim_ab = self.engine.cosine_similarity(vec_a, vec_b)
        sim_ac = self.engine.cosine_similarity(vec_a, vec_c)

        self.assertAlmostEqual(sim_ab, 0.0, places=5)
        self.assertAlmostEqual(sim_ac, 1.0, places=5)

    def test_cosine_similarity_zero_vector(self):
        vec_zero = [0.0] * 128
        vec_rand = [random.random() for _ in range(128)]
        sim = self.engine.cosine_similarity(vec_zero, vec_rand)
        self.assertEqual(sim, 0.0)

    def test_average_vectors(self):
        vecs = [[1.0, 2.0], [3.0, 4.0]]
        avg = self.engine._average_vectors(vecs)   # 假设该方法存在，可能需要实现
        self.assertEqual(avg, [2.0, 3.0])

if __name__ == '__main__':
    unittest.main()
