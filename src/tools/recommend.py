"""二手商品智能推荐引擎 —— 基于 embedding 向量余弦相似度 + 多维加权排序"""

import math
import time
from datetime import datetime
from functools import lru_cache


RECOMMEND_CONFIG = {
    # 首页推荐
    'home_top_n': 4,
    'home_min_similarity': 0.85,
    # 市场推荐权重
    'market_page_size': 20,
    'campus_weight': 0.3,
    'want_weight': 0.2,
    'time_decay': 0.1,
    # 冷启动策略: 'recency' | 'random' | 'popular'
    'cold_start': 'recency',
}


class RecommendEngine:
    CAMPUS_WEIGHT = RECOMMEND_CONFIG['campus_weight']
    WANT_WEIGHT = RECOMMEND_CONFIG['want_weight']
    TIME_DECAY = RECOMMEND_CONFIG['time_decay']

    def __init__(self, goods_db):
        self.db = goods_db

    # ---------- 向量计算 ----------

    @staticmethod
    def cosine_similarity(vec1, vec2):
        """计算两个等长列表的余弦相似度"""
        if not vec1 or not vec2 or len(vec1) != len(vec2):
            return 0.0
        dot = sum(a * b for a, b in zip(vec1, vec2))
        norm1 = math.sqrt(sum(a * a for a in vec1))
        norm2 = math.sqrt(sum(b * b for b in vec2))
        if norm1 == 0 or norm2 == 0:
            return 0.0
        return dot / (norm1 * norm2)

    # ---------- 用户兴趣向量 ----------

    def user_interest_vector(self, uid):
        """获取用户想要商品的平均向量，无想要返回 None"""
        wanted_ids = self.db.get_user_wanted_goods_ids(uid)
        if not wanted_ids:
            return None
        vectors = []
        for gid in wanted_ids:
            emb = self.db.get_goods_embedding(gid)
            if emb:                     # 只要向量有效即可，不再限制长度
                vectors.append(emb)
        if not vectors:
            return None
        dim = len(vectors[0])
        avg = [0.0] * dim
        for vec in vectors:
            for i in range(dim):
                avg[i] += vec[i]
        for i in range(dim):
            avg[i] /= len(vectors)
        return avg

    # ---------- 缓存全量向量（每分钟刷新） ----------

    @lru_cache(maxsize=1)
    def _get_all_on_sale_embeddings_cached(self, uid: int, cache_buster: int):
        """缓存 60 秒的全局商品向量列表，cache_buster 用于强制刷新"""
        return self.db.get_all_on_sale_embeddings(exclude_uid=uid)

    def _get_all_on_sale(self, uid):
        """获取当前分钟对应的缓存数据"""
        return self._get_all_on_sale_embeddings_cached(uid, int(time.time() // 60))

    # ---------- 首页推荐 ----------

    def recommend_for_home(self, uid, top_n=None, min_similarity=None):
        """首页推荐：与用户兴趣最相似的商品，降级为冷启动策略"""
        top_n = top_n or RECOMMEND_CONFIG['home_top_n']
        min_similarity = min_similarity or RECOMMEND_CONFIG['home_min_similarity']

        user_vec = self.user_interest_vector(uid)

        if user_vec is None:
            return self._cold_start_recommend(uid, top_n)

        all_goods = self._get_all_on_sale(uid)
        _normalize_campus(all_goods)

        scored = []
        for g in all_goods:
            emb = g.get('embedding')
            if not emb:                 # 不再检查长度，只要求非空
                continue
            sim = self.cosine_similarity(user_vec, emb)
            if sim >= min_similarity:
                scored.append((sim, g))

        scored.sort(key=lambda x: x[0], reverse=True)
        result = []
        for sim, g in scored[:top_n]:
            g['similarity'] = round(sim, 4)
            result.append(g)
        return result

    # ---------- 市场推荐排序 ----------

    def recommend_for_market(self, uid, page=1, per_page=None, campus=None,
                             campus_weight=None, want_weight=None, time_decay=None):
        """市场页推荐：综合相似度+同校区+想要数+时间新鲜度，加权排序分页"""
        per_page = per_page or RECOMMEND_CONFIG['market_page_size']
        campus_weight = campus_weight if campus_weight is not None else self.CAMPUS_WEIGHT
        want_weight = want_weight if want_weight is not None else self.WANT_WEIGHT
        time_decay = time_decay if time_decay is not None else self.TIME_DECAY

        user_vec = self.user_interest_vector(uid)
        all_goods = self._get_all_on_sale(uid)
        _normalize_campus(all_goods)

        already_filtered = False
        if campus is not None:
            all_goods = [g for g in all_goods if g.get('campus') == campus]
            already_filtered = True

        if user_vec is None:
            return self._cold_start_market(all_goods, uid, page, per_page,
                                           already_filtered=already_filtered)

        # 归一化准备
        max_wants = max((g.get('likes_count', 0) for g in all_goods), default=1) or 1
        now = datetime.now()
        user_campus = self._get_user_campus(uid)

        scored = []
        for g in all_goods:
            emb = g.get('embedding')
            sim = self.cosine_similarity(user_vec, emb) if emb else 0.0

            # 同校区加分
            campus_bonus = 1.0 if (user_campus is not None and g.get('campus') == user_campus) else 0.0

            # 想要数归一化
            want_score = g.get('likes_count', 0) / max_wants

            # 时间新鲜度（天）
            create_time = g.get('create_time')
            if create_time:
                if isinstance(create_time, str):
                    try:
                        create_time = datetime.strptime(create_time, '%Y-%m-%d %H:%M:%S')
                    except ValueError:
                        create_time = now
                days = (now - create_time).days
            else:
                days = 30
            time_score = math.exp(-time_decay * days)

            total = sim + campus_weight * campus_bonus + want_weight * want_score + time_decay * time_score
            scored.append((total, sim, g))

        scored.sort(key=lambda x: x[0], reverse=True)

        offset = (page - 1) * per_page
        page_items = scored[offset:offset + per_page]

        result = []
        for total_score, sim, g in page_items:
            g['similarity'] = round(sim, 4)
            g['score'] = round(total_score, 4)
            result.append(g)
        return result

    # ---------- 冷启动 ----------

    def _cold_start_recommend(self, uid, top_n):
        """新用户冷启动：按发布时间倒序 + 同校区优先"""
        all_goods = self._get_all_on_sale(uid)   # 使用缓存
        _normalize_campus(all_goods)
        strategy = RECOMMEND_CONFIG.get('cold_start', 'recency')
        user_campus = self._get_user_campus(uid)

        if strategy == 'popular':
            all_goods.sort(key=lambda g: g.get('likes_count', 0), reverse=True)
            return all_goods[:top_n]
        elif strategy == 'random':
            import random
            random.shuffle(all_goods)
            return all_goods[:top_n]

        # recency 策略
        if user_campus is None:
            # 无校区信息，直接按时间降序
            all_goods.sort(key=lambda g: str(g.get('create_time', '')), reverse=True)
            return all_goods[:top_n]

        # 同校区优先
        same_campus = [g for g in all_goods if g.get('campus') == user_campus]
        diff_campus = [g for g in all_goods if g.get('campus') != user_campus]
        same_campus.sort(key=lambda g: str(g.get('create_time', '')), reverse=True)
        diff_campus.sort(key=lambda g: str(g.get('create_time', '')), reverse=True)
        return (same_campus + diff_campus)[:top_n]

    def _cold_start_market(self, all_goods, uid, page, per_page, already_filtered=False):
        """新用户市场列表冷启动。

        already_filtered=True 时，all_goods 已在上层按 campus 筛选，
        直接按时间倒序分页，不再做同校区分组。
        """
        if already_filtered:
            all_goods.sort(key=lambda g: str(g.get('create_time', '')), reverse=True)
        else:
            user_campus = self._get_user_campus(uid)
            if user_campus is None:
                all_goods.sort(key=lambda g: str(g.get('create_time', '')), reverse=True)
            else:
                same_campus = [g for g in all_goods if g.get('campus') == user_campus]
                diff_campus = [g for g in all_goods if g.get('campus') != user_campus]
                same_campus.sort(key=lambda g: str(g.get('create_time', '')), reverse=True)
                diff_campus.sort(key=lambda g: str(g.get('create_time', '')), reverse=True)
                all_goods = same_campus + diff_campus

        offset = (page - 1) * per_page
        return all_goods[offset:offset + per_page]

    # ---------- 辅助 ----------

    def _get_user_campus(self, uid):
        """获取用户校区，返回 int 或 None"""
        try:
            with self.db.txn() as conn:
                with conn.cursor() as cur:
                    cur.execute("SELECT campus FROM user WHERE uid = %s", (uid,))
                    row = cur.fetchone()
                    if row:
                        val = row[0] if isinstance(row, (tuple, list)) else row.get('campus')
                        return int(val) if val is not None else None
        except Exception:
            pass
        return None


def _normalize_campus(goods_list):
    """统一 campus 字段为 int 类型（远程 API 可能返回 str）"""
    for g in goods_list:
        if g.get('campus') is not None:
            g['campus'] = int(g['campus'])