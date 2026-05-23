from pathlib import Path
import shutil
import os


class User_tool:
<<<<<<< HEAD
    def __init__(self, uid):
        self.uid = uid
        _file_dir = Path(__file__).resolve().parent  # src/tools/
        _project_root = _file_dir.parent.parent       # 项目根目录
        self.path = _project_root / "static" / "users" / str(uid)

=======
    def __init__(self,uid):
        self.uid=uid
        # 使用绝对路径，基于当前文件位置计算项目根目录
        base_dir = Path(__file__).resolve().parent.parent.parent
        self.path = base_dir / "static" / "users" / str(uid)
        self.default_avatar = base_dir / "static" / "images" / "default_avatar.jpg"
        
>>>>>>> origin/bear
    def init_user_dir(self):
        try:
            upload = self.path / "upload"
            paths = [self.path, upload, upload / "find", upload / "goods", upload / "lost"]
            for path in paths:
                path.mkdir(parents=True, exist_ok=True)
        except Exception as e:
            print(f"创建用户目录失败: {e}")
            raise e
<<<<<<< HEAD

=======
            
>>>>>>> origin/bear
    def init_avatar(self):
        try:
            avatar = self.path / "avatar.jpg"
            if not avatar.exists():
<<<<<<< HEAD
                shutil.copy(self.path.parent.parent / "images" / "default_avatar.jpg", avatar)
=======
                shutil.copy(str(self.default_avatar), str(avatar))
>>>>>>> origin/bear
        except Exception as e:
            print(f"创建用户头像失败: {e}")
            raise e


    """ *创建用户基本目录和默认头像* """
    def new_user(self):
        try:
            self.init_user_dir()
            self.init_avatar()
        except Exception as e:
            print(f"用户创建失败: {e}")
            return False
        print(f"用户 {self.uid} 创建成功")
        return True

    # -------------------- 失物图片（lost_item） --------------------
    def insert_lost_images(self, lost_id, images):
        """保存寻物启事图片至 static/users/{uid}/upload/lost/{lost_id}/"""
        image_dir = self.path / "upload" / "lost" / str(lost_id)
        self._save_images(image_dir, images)

    def delete_lost_images(self, lost_id):
        """删除寻物启事关联的所有图片"""
        image_dir = self.path / "upload" / "lost" / str(lost_id)
        self._remove_dir(image_dir)

    # -------------------- 捡到物品图片（found_item） --------------------
    def insert_found_images(self, found_id, images):
        """保存捡到物品图片至 static/users/{uid}/upload/find/{found_id}/"""
        image_dir = self.path / "upload" / "find" / str(found_id)
        self._save_images(image_dir, images)

    def delete_found_images(self, found_id):
        """删除捡到物品关联的所有图片"""
        image_dir = self.path / "upload" / "find" / str(found_id)
        self._remove_dir(image_dir)

    # -------------------- 内部辅助 --------------------
    def _save_images(self, image_dir, images):
        """将图片列表保存到指定目录"""
        image_dir.mkdir(parents=True, exist_ok=True)
        for image in images:
            if image and image.filename:
                try:
                    image_path = image_dir / image.filename
                    image.save(image_path)
                except Exception as e:
                    print(f"保存图片失败: {e}")
            else:
                print("未选择图片")

    def _remove_dir(self, dir_path):
        """删除目录及其所有内容"""
        if dir_path.exists():
            shutil.rmtree(dir_path)
            print(f"删除图片目录成功: {dir_path}")
