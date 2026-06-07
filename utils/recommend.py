"""二手商品智能推荐引擎 —— 基于 embedding 向量余弦相似度 + 多维加权排序 + 协同过滤"""

import math
import time
import json
import random
from datetime import datetime
from functools import lru_cache



def _load_recommend_config():
    """从系统配置加载推荐参数，DB不可用时回退到默认值"""
    try:
        from utils.config_loader import ConfigLoader
        return {
            'home_top_n': ConfigLoader.get_int('recommend_home_top_n', 4),
            'home_min_similarity': ConfigLoader.get_float('recommend_home_min_similarity', 0.7),
            'market_page_size': 20,
            'campus_weight': ConfigLoader.get_float('recommend_campus_weight', 0.4),
            'want_weight': ConfigLoader.get_float('recommend_want_weight', 0.15),
            'time_decay': ConfigLoader.get_float('recommend_time_decay', 0.08),
            'credit_weight': ConfigLoader.get_float('recommend_credit_weight', 0.12),
            'cold_start': ConfigLoader.get_str('recommend_cold_start', 'recency'),
            'use_collaborative': True,
            'collaborative_weight': 0.3,
            'content_weight': 0.7,
            'hybrid_personal_ratio': ConfigLoader.get_float('recommend_hybrid_personal_ratio', 0.7),
            'hybrid_hot_ratio': ConfigLoader.get_float('recommend_hybrid_hot_ratio', 0.3),
        }
    except Exception:
        return {
            'home_top_n': 4, 'home_min_similarity': 0.7, 'market_page_size': 20,
            'campus_weight': 0.4, 'want_weight': 0.15, 'time_decay': 0.08,
            'credit_weight': 0.12,
            'cold_start': 'recency', 'use_collaborative': True,
            'collaborative_weight': 0.3, 'content_weight': 0.7,
            'hybrid_personal_ratio': 0.7, 'hybrid_hot_ratio': 0.3,
        }


RECOMMEND_CONFIG = _load_recommend_config()



class RecommendEngine:
    _cfg = RECOMMEND_CONFIG
    CAMPUS_WEIGHT = _cfg['campus_weight']
    WANT_WEIGHT = _cfg['want_weight']
    TIME_DECAY = _cfg['time_decay']
    CREDIT_WEIGHT = _cfg['credit_weight']
    USE_COLLABORATIVE = _cfg['use_collaborative']
    COLLABORATIVE_WEIGHT = _cfg['collaborative_weight']
    CONTENT_WEIGHT = _cfg['content_weight']
    HYBRID_PERSONAL_RATIO = _cfg['hybrid_personal_ratio']
    HYBRID_HOT_RATIO = _cfg['hybrid_hot_ratio']

    def __init__(self, goods_db):
        self.db = goods_db

    # ---------- 向量计算 ----------
    @staticmethod
    def cosine_similarity(vec1, vec2):
        if not vec1 or not vec2 or len(vec1) != len(vec2):
            return 0.0
        dot = sum(a * b for a, b in zip(vec1, vec2))
        norm1 = math.sqrt(sum(a * a for a in vec1))
        norm2 = math.sqrt(sum(b * b for b in vec2))
        if norm1 == 0 or norm2 == 0:
            return 0.0
        return dot / (norm1 * norm2)

    # ---------- 用户兴趣向量（带时间衰减） ----------
    def user_interest_vector_weighted(self, uid):
        """获取用户想要商品的平均向量，按时间衰减加权"""
        with self.db.txn() as conn:
            with conn.cursor() as cur:
                cur.execute("""
                    SELECT w.goods_id, w.created_at, g.embedding
                    FROM user_wanted_goods w
                    JOIN goods g ON w.goods_id = g.goods_id
                    WHERE w.uid = %s AND g.embedding IS NOT NULL
                    ORDER BY w.created_at DESC
                """, (uid,))
                rows = cur.fetchall()

        if not rows:
            return None

        def _col(row, idx, name):
            """优先按名称，回退按索引（兼容 remote API Row 和 pymysql tuple）"""
            try:
                return row[name]
            except (KeyError, TypeError):
                return row[idx]

        vectors = []
        now = datetime.now()
        for row in rows:
            emb_json = _col(row, 2, 'embedding')
            created_at = _col(row, 1, 'created_at')
            # 解析 embedding
            if isinstance(emb_json, str):
                try:
                    emb = json.loads(emb_json)
                except (json.JSONDecodeError, TypeError):
                    continue
            elif isinstance(emb_json, list):
                emb = emb_json
            else:
                continue  # 非预期类型，跳过
            # 时间衰减权重：e^(-0.1 * days_ago)
            if created_at:
                if isinstance(created_at, str):
                    try:
                        created_at = datetime.strptime(created_at, '%Y-%m-%d %H:%M:%S')
                    except ValueError:
                        created_at = now
                days_ago = (now - created_at).days
                weight = math.exp(-0.1 * days_ago)
            else:
                weight = 1.0
            vectors.append((weight, emb))

        # 加权平均
        dim = len(vectors[0][1])
        result = [0.0] * dim
        total_weight = 0.0
        for weight, vec in vectors:
            for i in range(dim):
                result[i] += weight * vec[i]
            total_weight += weight

        if total_weight == 0:
            return None
        return [v / total_weight for v in result]

    # 兼容旧方法
    def user_interest_vector(self, uid):
        return self.user_interest_vector_weighted(uid)

    # ---------- 缓存 ----------
    @lru_cache(maxsize=1)
    def _get_all_on_sale_embeddings_cached(self, uid: int, cache_buster: int):
        return self.db.get_all_on_sale_embeddings(exclude_uid=uid)

    def _get_all_on_sale(self, uid):
        return self._get_all_on_sale_embeddings_cached(uid, int(time.time() // 60))

    # ---------- 协同过滤相似度（预计算） ----------
    def get_collaborative_similarity(self, goods_id, candidate_id):
        """从预计算表中获取商品间的协同相似度"""
        if not RECOMMEND_CONFIG['use_collaborative']:
            return 0.0
        with self.db.txn() as conn:
            with conn.cursor() as cur:
                cur.execute(
                    "SELECT similarity FROM goods_similarity WHERE goods_id = %s AND similar_goods_id = %s",
                    (goods_id, candidate_id)
                )
                row = cur.fetchone()
                if row:
                    return float(row[0])
        return 0.0

    # ---------- 首页推荐 ----------
    def recommend_for_home(self, uid, top_n=None, min_similarity=None):
        top_n = top_n or RECOMMEND_CONFIG['home_top_n']
        min_similarity = min_similarity or RECOMMEND_CONFIG['home_min_similarity']

        user_vec = self.user_interest_vector(uid)
        if user_vec is None:
            return self._cold_start_recommend(uid, top_n)

        all_goods = self._get_all_on_sale(uid)
        _normalize_campus(all_goods)

        max_credit = max((g.get('credit_score', 100) for g in all_goods), default=100) or 100

        scored = []
        for g in all_goods:
            emb = g.get('embedding')
            if not emb:
                continue
            sim = self.cosine_similarity(user_vec, emb)
            if sim >= min_similarity:
                credit_norm = g.get('credit_score', 100) / max_credit
                total = sim + self.CREDIT_WEIGHT * credit_norm
                scored.append((total, sim, g))

        scored.sort(key=lambda x: x[0], reverse=True)
        result = []
        for total, sim, g in scored[:top_n]:
            g['similarity'] = round(sim, 4)
            g['score'] = round(total, 4)
            result.append(g)
        return result

    # ---------- 市场推荐（混合内容+协同） ----------
    def recommend_for_market(self, uid, page=1, per_page=None, campus=None,
                             campus_weight=None, want_weight=None, time_decay=None,
                             exclude_uid=None):
        per_page = per_page or RECOMMEND_CONFIG['market_page_size']
        campus_weight = campus_weight if campus_weight is not None else self.CAMPUS_WEIGHT
        want_weight = want_weight if want_weight is not None else self.WANT_WEIGHT
        time_decay = time_decay if time_decay is not None else self.TIME_DECAY

        user_vec = self.user_interest_vector(uid)
        all_goods = self.db.get_all_on_sale_embeddings(exclude_uid=exclude_uid)
        _normalize_campus(all_goods)

        # 校区筛选
        if campus is not None:
            all_goods = [g for g in all_goods if g.get('campus') == campus]

        if user_vec is None:
            # 冷启动：返回带伪分数的列表
            return self._cold_start_market_with_score(all_goods, uid, page, per_page)

        # 归一化准备
        max_wants = max((g.get('likes_count', 0) for g in all_goods), default=1) or 1
        max_credit = max((g.get('credit_score', 100) for g in all_goods), default=100) or 100
        now = datetime.now()
        user_campus = self._get_user_campus(uid)

        scored = []
        for g in all_goods:
            emb = g.get('embedding')
            # 内容相似度
            content_sim = self.cosine_similarity(user_vec, emb) if emb else 0.0

            # 协同相似度（可选）
            collab_sim = 0.0
            if RECOMMEND_CONFIG['use_collaborative']:
                # 取用户任意一个想要商品作为种子，计算协同相似度（简化版）
                wanted_ids = self.db.get_user_wanted_goods_ids(uid)
                if wanted_ids:
                    seed_id = wanted_ids[0]
                    collab_sim = self.get_collaborative_similarity(seed_id, g['goods_id'])

            # 混合相似度
            alpha = RECOMMEND_CONFIG['content_weight']
            beta = RECOMMEND_CONFIG['collaborative_weight']
            total_sim = alpha * content_sim + beta * collab_sim
            # 归一化（如果两个权重和不为1，则调整）
            if alpha + beta > 0:
                total_sim = total_sim / (alpha + beta)

            # 校区加成
            campus_bonus = 1.0 if (user_campus is not None and g.get('campus') == user_campus) else 0.0

            # 想要数归一化
            want_score = g.get('likes_count', 0) / max_wants

            # 时间新鲜度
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

            # 信用分加成
            credit_norm = g.get('credit_score', 100) / max_credit

            total = (total_sim + campus_weight * campus_bonus + want_weight * want_score
                     + time_decay * time_score + self.CREDIT_WEIGHT * credit_norm)
            scored.append((total, total_sim, g))

        scored.sort(key=lambda x: x[0], reverse=True)

        offset = (page - 1) * per_page
        page_items = scored[offset:offset + per_page]

        result = []
        for total_score, sim, g in page_items:
            g['similarity'] = round(sim, 4)
            g['score'] = round(total_score, 4)
            result.append(g)
        return result

    # ---------- 冷启动带分数 ----------
    def _cold_start_market_with_score(self, all_goods, uid, page, per_page):
        """冷启动时按发布时间+校区排序，并添加伪分数"""
        max_credit = max((g.get('credit_score', 100) for g in all_goods), default=100) or 100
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
        page_items = all_goods[offset:offset + per_page]

        # 计算伪分数（基于排名 + 信用分加成）
        result = []
        total = len(page_items)
        for idx, g in enumerate(page_items):
            pseudo_score = 1.0 - (idx / total) * 0.5 if total > 0 else 0.5
            credit_norm = g.get('credit_score', 100) / max_credit
            final_score = pseudo_score + self.CREDIT_WEIGHT * credit_norm
            g['similarity'] = 0.0
            g['score'] = round(final_score, 4)
            result.append(g)
        return result

    def _cold_start_recommend(self, uid, top_n):
        """首页冷启动"""
        all_goods = self._get_all_on_sale(uid)
        _normalize_campus(all_goods)
        strategy = RECOMMEND_CONFIG.get('cold_start', 'recency')
        user_campus = self._get_user_campus(uid)

        if strategy == 'popular':
            all_goods.sort(key=lambda g: (g.get('likes_count', 0), g.get('credit_score', 100)), reverse=True)
            return all_goods[:top_n]
        elif strategy == 'random':
            random.shuffle(all_goods)
            return all_goods[:top_n]

        # recency — 时效性优先，同时间按信用分排序
        if user_campus is None:
            all_goods.sort(key=lambda g: (str(g.get('create_time', '')), g.get('credit_score', 100)), reverse=True)
            return all_goods[:top_n]

        same_campus = [g for g in all_goods if g.get('campus') == user_campus]
        diff_campus = [g for g in all_goods if g.get('campus') != user_campus]
        same_campus.sort(key=lambda g: (str(g.get('create_time', '')), g.get('credit_score', 100)), reverse=True)
        diff_campus.sort(key=lambda g: (str(g.get('create_time', '')), g.get('credit_score', 100)), reverse=True)
        return (same_campus + diff_campus)[:top_n]

    # ---------- 辅助 ----------
    def _get_user_campus(self, uid):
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
    for g in goods_list:
        if g.get('campus') is not None:
            g['campus'] = int(g['campus'])
