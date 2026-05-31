import shutil
from pathlib import Path

from src.tools.File_tool import FileTool, FindFileTool, LostFileTool, GoodsFileTool


class User_tool:
    """用户文件管理工具 —— 管理用户目录、头像、及 find/lost 图片"""

    def __init__(self, uid):
        self.uid = uid
        base_dir = Path(__file__).resolve().parent.parent.parent
        self.path = base_dir / "static" / "users" / str(uid)
        self.default_avatar = base_dir / "static" / "images" / "default_avatar.jpg"
        self.config_path = self.path / "upload" / "config.json"

    # ==================== 用户初始化 ====================

    def init_user_dir(self):
        """创建用户目录结构并初始化 config.json"""
        upload = self.path / "upload"
        dirs = [self.path, upload, upload / "find", upload / "goods", upload / "lost"]
        for d in dirs:
            d.mkdir(parents=True, exist_ok=True)
        FileTool.init_json(self.config_path, {"find_number": 0, "lost_number": 0, "goods_number": 0})

    def init_avatar(self):
        """复制默认头像（如尚未设置）"""
        avatar = self.path / "avatar.jpg"
        if not avatar.exists():
            shutil.copy(str(self.default_avatar), str(avatar))

    def new_user(self):
        """创建新用户：初始化目录 + 默认头像"""
        try:
            self.init_user_dir()
            self.init_avatar()
        except Exception as e:
            print(f"用户创建失败: {e}")
            return False
        print(f"用户 {self.uid} 创建成功")
        return True

    # ==================== find 图片操作 ====================

    def get_next_find_id(self):
        """从 config.json 获取下一个 find ID 并自动递增"""
        return FindFileTool.get_next_id(self.uid)

    def insert_find_images(self, find_id, images):
        """保存 find 图片至 static/users/{uid}/upload/find/{find_id}/"""
        return FindFileTool.save_images(self.uid, find_id, images)

    def delete_find_images(self, find_id):
        """删除 find 图片目录"""
        FindFileTool.delete_images(self.uid, find_id)

    # ==================== lost 图片操作 ====================

    def get_next_lost_id(self):
        """从 config.json 获取下一个 lost ID 并自动递增"""
        return LostFileTool.get_next_id(self.uid)

    def insert_lost_images(self, lost_id, images):
        """保存 lost 图片至 static/users/{uid}/upload/lost/{lost_id}/"""
        return LostFileTool.save_images(self.uid, lost_id, images)

    def delete_lost_images(self, lost_id):
        """删除 lost 图片目录"""
        LostFileTool.delete_images(self.uid, lost_id)

    # ==================== goods 图片操作 ====================

    def get_next_goods_id(self):
        """从 config.json 获取下一个 goods ID 并自动递增"""
        return GoodsFileTool.get_next_id(self.uid)

    def insert_goods_images(self, goods_id, images):
        """保存 goods 图片至 static/users/{uid}/upload/goods/{goods_id}/"""
        return GoodsFileTool.save_images(self.uid, goods_id, images)

    def delete_goods_images(self, goods_id):
        """删除 goods 图片目录"""
        GoodsFileTool.delete_images(self.uid, goods_id)

    def get_goods_first_image(self, goods_id):
        """获取商品第一张图片 URL"""
        return GoodsFileTool.get_first_image(self.uid, goods_id)

    def get_goods_all_images(self, goods_id):
        """获取商品所有图片 URL 列表"""
        return GoodsFileTool.get_all_images(self.uid, goods_id)

    def ensure_upload_dirs(self):
        upload = self.path / "upload"
        for sub in ("find", "goods", "lost"):
            (upload / sub).mkdir(parents=True, exist_ok=True)