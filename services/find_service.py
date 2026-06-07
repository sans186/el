import os
import tempfile
import shutil
from datetime import datetime
from pathlib import Path

from dal.Find_SQL import Find_SQL
from dal.Both_find_and_lost import Both_find_and_lost
from utils.ai_tool import AITool
from utils.file_utils import FindFileTool
from utils.normalize import normalize_found_item


class FindService:
    def __init__(self):
        self.find_db = Find_SQL()
        self.cross_db = Both_find_and_lost()

    def upload_found_item(self, uid, form, files):
        """
        处理拾物上报
        返回字典: {
            'success': bool,
            'found_id': int | None,
            'matches': list,
            'error': str | None
        }
        """
        found_time = form.get('found_time')
        location = form.get('location')
        description = form.get('description')
        images = files.getlist('images')

        if not images or not any(img.filename for img in images):
            return {'success': False, 'error': '请上传图片'}

        if not found_time:
            found_time = datetime.now().strftime('%Y-%m-%dT%H:%M')
        if not location:
            location = "未知"

        # 先将图片保存到临时目录，用于 AI 分析
        temp_dir = tempfile.mkdtemp(prefix="jfoot_upload_")
        try:
            saved_paths = []
            for img in images:
                if img and img.filename:
                    p = os.path.join(temp_dir, img.filename)
                    img.save(p)
                    saved_paths.append(p)

            ai_description = AITool.analyze_images(saved_paths)

            if not description:
                description = ai_description or "无"

            # 先插入数据库，让 AUTO_INCREMENT 生成唯一 ID，避免 per-user 计数器导致主键重复
            found_id = self.find_db.report_found_item(uid, found_time, location, description)

            # 将临时图片移动到以数据库 ID 命名的正式目录
            final_dir = FindFileTool.get_image_dir(uid, found_id)
            final_dir.mkdir(parents=True, exist_ok=True)
            for f in os.listdir(temp_dir):
                shutil.move(os.path.join(temp_dir, f), str(final_dir / f))

            # 生成规范化文本用于匹配（统一句式，提升 AI 匹配准确性）
            normalized_text = normalize_found_item(
                title='',
                category='',
                description=description if description else '',
                location=location if location else '',
                found_time=found_time if found_time else '',
            )
            matches = self.cross_db.try_match_found_lost(found_id, normalized_text=normalized_text)
            return {
                'success': True,
                'found_id': found_id,
                'matches': matches,
                'error': None
            }
        except Exception as e:
            return {'success': False, 'error': str(e), 'found_id': None, 'matches': []}
        finally:
            shutil.rmtree(temp_dir, ignore_errors=True)

    def delete_report(self, uid, report_id):
        """删除拾物记录"""
        try:
            self.find_db.delete_found_item(report_id)
            return {'success': True, 'error': None}
        except Exception as e:
            return {'success': False, 'error': str(e)}