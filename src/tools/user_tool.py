from pathlib import Path
import shutil
import os

class User_tool:
    def __init__(self,uid):
        self.uid=uid
        # 使用绝对路径，基于当前文件位置计算项目根目录
        base_dir = Path(__file__).resolve().parent.parent.parent
        self.path = base_dir / "static" / "users" / str(uid)
        self.default_avatar = base_dir / "static" / "images" / "default_avatar.jpg"
        
    def init_user_dir(self):
        try:
            upload = self.path / "upload"
            paths = [self.path, upload, upload / "find", upload / "goods", upload / "lost"]
            for path in paths:
                path.mkdir(parents=True, exist_ok=True)
        except Exception as e:
            print(f"创建用户目录失败: {e}")
            raise e
            
    def init_avatar(self):
        try:
            avatar = self.path/"avatar.jpg"
            if not avatar.exists():
                shutil.copy(str(self.default_avatar), str(avatar))
        except Exception as e:
            print(f"创建用户头像失败: {e}")
            raise e

    def new_user(self):
        try:
            self.init_user_dir()
            self.init_avatar()
        except Exception as e:
            print(f"用户创建失败: {e}")
            return False
        print(f"用户 {self.uid} 创建成功")
        return True



u=User_tool(4)
u.new_user()
