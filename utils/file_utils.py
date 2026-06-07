import json
import shutil
from pathlib import Path
from urllib.parse import quote


class FileTool:
    """基础文件操作工具类 —— 所有方法均为静态方法，可复用"""

    @staticmethod
    def read_json(path, key=None):
        """读取 JSON 文件，可指定 key 返回子项"""
        with open(path, 'r', encoding='utf-8') as f:
            data = json.load(f)
        return data.get(key) if key else data

    @staticmethod
    def write_json(path, key, value):
        """写入键值对到 JSON 文件"""
        try:
            with open(path, 'r', encoding='utf-8') as f:
                data = json.load(f)
        except (FileNotFoundError, json.JSONDecodeError):
            data = {}
        data[key] = value
        with open(path, 'w', encoding='utf-8') as f:
            json.dump(data, f, ensure_ascii=False, indent=2)

    @staticmethod
    def init_json(path, defaults=None):
        """初始化 JSON 文件，仅在文件不存在或为空时写入默认值"""
        defaults = defaults or {}
        try:
            with open(path, 'r', encoding='utf-8') as f:
                content = f.read().strip()
                if not content:
                    raise json.JSONDecodeError("empty", "", 0)
                json.loads(content)
        except (FileNotFoundError, json.JSONDecodeError):
            path = Path(path)
            path.parent.mkdir(parents=True, exist_ok=True)
            with open(path, 'w', encoding='utf-8') as f:
                json.dump(defaults, f, ensure_ascii=False, indent=2)

    @staticmethod
    def read_txt(path):
        """读取文本文件全部内容"""
        with open(path, 'r', encoding='utf-8') as f:
            return f.read()

    @staticmethod
    def write_txt(path, text="", append=False):
        """写入文本文件，append=True 时追加"""
        mode = 'a' if append else 'w'
        with open(path, mode, encoding='utf-8') as f:
            f.write(text)

    @staticmethod
    def save_images(image_dir, images):
        """保存图片列表到指定目录，返回已保存的文件路径列表"""
        image_dir = Path(image_dir)
        image_dir.mkdir(parents=True, exist_ok=True)
        saved = []
        for img in images:
            if img and img.filename:
                img_path = image_dir / img.filename
                img.save(str(img_path))
                saved.append(str(img_path))
        return saved

    @staticmethod
    def remove_dir(dir_path):
        """安全删除目录及其内容"""
        dir_path = Path(dir_path)
        if dir_path.exists() and dir_path.is_dir():
            shutil.rmtree(str(dir_path))

    @staticmethod
    def get_user_config_path(uid):
        """获取用户配置文件路径"""
        base = Path(__file__).resolve().parent.parent
        return base / "static" / "users" / str(uid) / "upload" / "config.json"


class FindFileTool(FileTool):
    """寻物（found_item）文件操作子类 —— 管理 static/users/{uid}/upload/find/{id}/"""

    CONFIG_KEY = "find_number"

    @staticmethod
    def get_next_id(uid):
        """获取下一个 find ID 并自动递增"""
        config_path = FileTool.get_user_config_path(uid)
        FileTool.init_json(config_path, {"find_number": 0, "lost_number": 0})
        current = FileTool.read_json(config_path, FindFileTool.CONFIG_KEY) or 0
        next_id = current + 1
        FileTool.write_json(config_path, FindFileTool.CONFIG_KEY, next_id)
        return next_id

    @staticmethod
    def get_image_dir(uid, find_id):
        """获取 find 图片存储目录路径"""
        base = Path(__file__).resolve().parent.parent
        return base / "static" / "users" / str(uid) / "upload" / "find" / str(find_id)

    @staticmethod
    def save_images(uid, find_id, images):
        """保存 find 图片至 static/users/{uid}/upload/find/{find_id}/"""
        image_dir = FindFileTool.get_image_dir(uid, find_id)
        return FileTool.save_images(image_dir, images)

    @staticmethod
    def delete_images(uid, find_id):
        """删除 find 图片目录"""
        image_dir = FindFileTool.get_image_dir(uid, find_id)
        FileTool.remove_dir(image_dir)


class LostFileTool(FileTool):
    """寻物启事（lost_item）文件操作子类 —— 管理 static/users/{uid}/upload/lost/{id}/"""

    CONFIG_KEY = "lost_number"

    @staticmethod
    def get_next_id(uid):
        """获取下一个 lost ID 并自动递增"""
        config_path = FileTool.get_user_config_path(uid)
        FileTool.init_json(config_path, {"find_number": 0, "lost_number": 0})
        current = FileTool.read_json(config_path, LostFileTool.CONFIG_KEY) or 0
        next_id = current + 1
        FileTool.write_json(config_path, LostFileTool.CONFIG_KEY, next_id)
        return next_id

    @staticmethod
    def get_image_dir(uid, lost_id):
        """获取 lost 图片存储目录路径"""
        base = Path(__file__).resolve().parent.parent
        return base / "static" / "users" / str(uid) / "upload" / "lost" / str(lost_id)

    @staticmethod
    def save_images(uid, lost_id, images):
        """保存 lost 图片至 static/users/{uid}/upload/lost/{lost_id}/"""
        image_dir = LostFileTool.get_image_dir(uid, lost_id)
        return FileTool.save_images(image_dir, images)

    @staticmethod
    def delete_images(uid, lost_id):
        """删除 lost 图片目录"""
        image_dir = LostFileTool.get_image_dir(uid, lost_id)
        FileTool.remove_dir(image_dir)


class GoodsFileTool(FileTool):
    """商品图片文件操作子类 —— 管理 static/users/{uid}/upload/goods/{goods_id}/"""

    CONFIG_KEY = "goods_number"
    _COUNTER_PATH = None

    @staticmethod
    def get_next_id(uid):
        """获取下一个 goods ID 并自动递增"""
        config_path = FileTool.get_user_config_path(uid)
        FileTool.init_json(config_path, {"find_number": 0, "lost_number": 0, "goods_number": 0})
        current = FileTool.read_json(config_path, GoodsFileTool.CONFIG_KEY) or 0
        next_id = current + 1
        FileTool.write_json(config_path, GoodsFileTool.CONFIG_KEY, next_id)
        return next_id

    @staticmethod
    def get_image_dir(uid, goods_id):
        """获取 goods 图片存储目录路径"""
        base = Path(__file__).resolve().parent.parent
        return base / "static" / "users" / str(uid) / "upload" / "goods" / str(goods_id)

    @staticmethod
    def save_images(uid, goods_id, images):
        """保存 goods 图片至 static/users/{uid}/upload/goods/{goods_id}/"""
        GoodsFileTool._first_image_cache.pop((uid, goods_id), None)
        GoodsFileTool._all_images_cache.pop((uid, goods_id), None)
        image_dir = GoodsFileTool.get_image_dir(uid, goods_id)
        return FileTool.save_images(image_dir, images)

    @staticmethod
    def delete_images(uid, goods_id):
        """删除 goods 图片目录"""
        GoodsFileTool._first_image_cache.pop((uid, goods_id), None)
        GoodsFileTool._all_images_cache.pop((uid, goods_id), None)
        image_dir = GoodsFileTool.get_image_dir(uid, goods_id)
        FileTool.remove_dir(image_dir)

    _first_image_cache = {}  # (uid, goods_id) -> url_or_None

    @classmethod
    def clear_cache(cls):
        cls._first_image_cache.clear()

    @staticmethod
    def get_first_image(uid, goods_id):
        """获取商品第一张图片的 URL 路径，无文件返回 None（带缓存）"""
        cache_key = (uid, goods_id)
        cached = GoodsFileTool._first_image_cache.get(cache_key)
        if cached is not None:
            return cached if cached != '__NONE__' else None

        image_dir = GoodsFileTool.get_image_dir(uid, goods_id)
        result = None
        if image_dir.exists() and image_dir.is_dir():
            try:
                first = next(f for f in sorted(image_dir.iterdir()) if f.is_file())
                result = f"/static/users/{uid}/upload/goods/{goods_id}/{quote(first.name)}"
            except StopIteration:
                result = None
        GoodsFileTool._first_image_cache[cache_key] = result if result else '__NONE__'
        return result

    _all_images_cache = {}  # (uid, goods_id) -> [urls]

    @staticmethod
    def get_all_images(uid, goods_id):
        """获取商品所有图片的 URL 路径列表（带缓存）"""
        cache_key = (uid, goods_id)
        cached = GoodsFileTool._all_images_cache.get(cache_key)
        if cached is not None:
            return cached
        image_dir = GoodsFileTool.get_image_dir(uid, goods_id)
        urls = []
        if image_dir.exists() and image_dir.is_dir():
            for f in sorted(image_dir.iterdir()):
                if f.is_file():
                    urls.append(f"/static/users/{uid}/upload/goods/{goods_id}/{quote(f.name)}")
        GoodsFileTool._all_images_cache[cache_key] = urls
        return urls

    @staticmethod
    def _counter_path():
        if GoodsFileTool._COUNTER_PATH is None:
            base = Path(__file__).resolve().parent.parent
            GoodsFileTool._COUNTER_PATH = base / "data" / "goods_counter.json"
        return GoodsFileTool._COUNTER_PATH
