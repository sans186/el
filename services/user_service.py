import os
import re
from PIL import Image

from dal.User_SQL import User_SQL
from dal.Account_SQL import Account_SQL
from dal.Goods_SQL import Goods

# campus: DB stores INT (0=未设置, 1=鼓楼, 2=仙林, 3=苏州, 4=浦口)
CAMPUS_INT_TO_STR = {0: '', 1: '鼓楼', 2: '仙林', 3: '苏州', 4: '浦口'}
CAMPUS_STR_TO_INT = {'鼓楼': 1, '仙林': 2, '苏州': 3, '浦口': 4}


class UserService:
    def __init__(self):
        self.user_db = User_SQL()
        self.account_db = Account_SQL()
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
        result = dict(zip(keys, raw))
        result['campus'] = CAMPUS_INT_TO_STR.get(result.get('campus'), '')
        if is_self:
            account = self.account_db.find_account("uid", uid)
            if account:
                result['phone_number'] = account.phone_number or ''
                result['email'] = account.email or ''
        return result

    def get_public_goods(self, uid):
        goods_list = self.goods_db.get_user_public_goods(uid)
        for g in goods_list:
            g['create_time'] = str(g.get('create_time', ''))
        return goods_list

    def update_profile(self, uid, data):
        allowed = ['username', 'age', 'gender', 'campus', 'phone_number']
        errors = []
        print(f"[update_profile] uid={uid}, received data keys={list(data.keys())}, phone_number={repr(data.get('phone_number'))}")
        for field in allowed:
            if field not in data:
                continue
            value = data[field]
            if field == 'username':
                if value is None or (isinstance(value, str) and value.strip() == ''):
                    continue  # 允许用户名为空（仅更新其他字段时）
                value = value.strip()
            elif field == 'age':
                if value is None or (isinstance(value, str) and value.strip() == ''):
                    continue  # 允许年龄为空
                try:
                    value = int(value)
                except (ValueError, TypeError):
                    errors.append('年龄格式不合法')
                    continue
                if value <= 0 or value > 150:
                    errors.append('年龄不合法(1-150)')
                    continue
            elif field == 'gender':
                if value is None or (isinstance(value, str) and value.strip() == ''):
                    continue  # 允许性别为空
                if value not in ('男', '女', '其他', '保密'):
                    errors.append('性别不合法')
                    continue
            elif field == 'campus':
                if isinstance(value, int):
                    if value not in CAMPUS_INT_TO_STR:
                        errors.append('校区不合法')
                        continue
                elif isinstance(value, str):
                    value = value.strip()
                    if not value:
                        value = 0
                    else:
                        int_val = CAMPUS_STR_TO_INT.get(value)
                        if int_val is None:
                            errors.append('校区不合法')
                            continue
                        value = int_val
                else:
                    value = 0
            elif field == 'phone_number':
                print(f"[update_profile] processing phone_number: type={type(value).__name__}, value={repr(value)}")
                if isinstance(value, str):
                    value = value.strip()
                if not value:
                    print(f"[update_profile] phone_number empty after strip, skipping")
                    continue  # 手机号为空则跳过
                if not re.match(r"^1[3-9]\d{9}$", str(value)):
                    print(f"[update_profile] phone_number regex failed for: {repr(str(value))}")
                    errors.append('手机号格式错误')
                    continue
                try:
                    self.account_db.update_phone(uid, str(value))
                    print(f"[update_profile] phone_number update_phone call succeeded")
                except Exception as e:
                    print(f"[update_profile] phone_number update_phone failed: {e}")
                    errors.append(f'手机号保存失败: {e}')
                continue
            try:
                self.user_db.update_user_info(uid, field, value)
            except Exception as e:
                errors.append(f'{field}保存失败: {e}')

        if errors:
            raise ValueError('; '.join(errors))

    def update_avatar(self, uid, file):
        """保存用户头像到 static/users/{uid}/avatar.jpg"""
        if not file or not file.filename:
            raise ValueError('请选择头像文件')

        ext = os.path.splitext(file.filename)[1].lower()
        if ext not in ('.jpg', '.jpeg', '.png', '.gif', '.webp'):
            raise ValueError('仅支持 JPG/PNG/GIF/WebP 格式')

        avatar_dir = os.path.join('static', 'users', str(uid))
        os.makedirs(avatar_dir, exist_ok=True)
        avatar_path = os.path.join(avatar_dir, 'avatar.jpg')

        img = Image.open(file.stream)
        if img.mode in ('RGBA', 'P'):
            img = img.convert('RGB')

        size = 200
        w, h = img.size
        if w != size or h != size:
            crop = min(w, h)
            left = (w - crop) // 2
            top = (h - crop) // 2
            img = img.crop((left, top, left + crop, top + crop))
            # Pillow 11+ 移除了 Image.LANCZOS，使用 Image.Resampling.LANCZOS
            resample = getattr(Image, 'Resampling', None)
            lanczos = resample.LANCZOS if resample else getattr(Image, 'LANCZOS', 1)
            img = img.resize((size, size), lanczos)

        img.save(avatar_path, 'JPEG', quality=85)