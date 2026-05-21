from pathlib import Path
import shutil

class User_tool:
    def __init__(self,uid):
        self.uid=uid
        self.path=Path(f"../../static/users/{uid}")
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
                shutil.copy("../../static/images/default_avatar.jpg", avatar)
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
