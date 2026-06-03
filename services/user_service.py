from dal.User_SQL import User_SQL
from dal.Goods_SQL import Goods


class UserService:
    def __init__(self):
        self.user_db = User_SQL()
        self.goods_db = Goods()

    def get_profile(self, uid, viewer_uid=None):
        is_self = (viewer_uid == uid)
        if is_self:
            raw = self.user_db.find_user(uid)
            keys = ['uid', 'username', 'age', 'gender', 'campus',
                    'lost_posted_count', 'found_reported_count',
                    'handover_success_count', 'goods_on_sale_count',
                    'goods_sold_count', 'credit_score']
        else:
            raw = self.user_db.find_user_public(uid)
            keys = ['uid', 'username', 'age', 'gender', 'campus',
                    'credit_score', 'goods_on_sale_count',
                    'goods_sold_count', 'handover_success_count']
        if raw is None:
            return None
        return dict(zip(keys, raw))

    def get_public_goods(self, uid):
        goods_list = self.goods_db.get_user_public_goods(uid)
        for g in goods_list:
            g['create_time'] = str(g.get('create_time', ''))
        return goods_list

    def update_profile(self, uid, data):
        allowed = ['username', 'age', 'gender', 'campus']
        for field in allowed:
            if field in data:
                value = data[field]
                if field == 'username':
                    if not value or not value.strip():
                        raise ValueError('用户名不能为空')
                    value = value.strip()
                elif field == 'age':
                    value = int(value)
                    if value <= 0 or value > 150:
                        raise ValueError('年龄不合法')
                elif field == 'gender':
                    if value not in ('男', '女', '其他', '保密'):
                        raise ValueError('性别不合法')
                elif field == 'campus':
                    if value and value not in ('仙林', '鼓楼', '浦口', '苏州'):
                        raise ValueError('校区不合法')
                self.user_db.update_user_info(uid, field, value)