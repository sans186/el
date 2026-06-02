"""用户工具类 —— 管理用户文件目录和图片操作"""
from pathlib import Path

from src.tools.File_tool import FileTool, FindFileTool, GoodsFileTool, LostFileTool


class User_tool:
    """用户工具类，封装用户文件目录管理、图片存取等操作"""

    def __init__(self, uid):
        self.uid = uid

    # ---------- 目录管理 ----------

    def _base_dir(self):
        return Path(__file__).resolve().parent.parent.parent / "static" / "users" / str(self.uid) / "upload"

    def ensure_upload_dirs(self):
        """确保用户上传目录结构存在"""
        base = self._base_dir()
        for sub in ("find", "lost", "goods"):
            (base / sub).mkdir(parents=True, exist_ok=True)

    def new_user(self):
        """新用户初始化：创建上传目录和配置文件"""
        self.ensure_upload_dirs()
        config_path = FileTool.get_user_config_path(self.uid)
        FileTool.init_json(config_path, {"find_number": 0, "lost_number": 0, "goods_number": 0})

    # ---------- Find 图片操作 ----------

    def get_next_find_id(self):
        return FindFileTool.get_next_id(self.uid)

    def insert_find_images(self, find_id, images):
        return FindFileTool.save_images(self.uid, find_id, images)

    def get_find_all_images(self, find_id):
        return self._get_image_urls("find", find_id)

    def delete_find_images(self, find_id):
        FindFileTool.delete_images(self.uid, find_id)

    # ---------- Lost 图片操作 ----------

    def insert_lost_images(self, lost_id, images):
        return LostFileTool.save_images(self.uid, lost_id, images)

    def delete_lost_images(self, lost_id):
        LostFileTool.delete_images(self.uid, lost_id)

    # ---------- Goods 图片操作 ----------

    def insert_goods_images(self, goods_id, images):
        return GoodsFileTool.save_images(self.uid, goods_id, images)

    def get_goods_all_images(self, goods_id):
        return GoodsFileTool.get_all_images(self.uid, goods_id)

    def delete_goods_images(self, goods_id):
        GoodsFileTool.delete_images(self.uid, goods_id)

    # ---------- 通用 ----------

    def _get_image_urls(self, category, item_id):
        """获取指定类别图片的 URL 路径列表"""
        image_dir = self._base_dir() / category / str(item_id)
        from urllib.parse import quote
        urls = []
        if image_dir.exists() and image_dir.is_dir():
            for f in sorted(image_dir.iterdir()):
                if f.is_file():
                    urls.append(f"/static/users/{self.uid}/upload/{category}/{item_id}/{quote(f.name)}")
        return urls
