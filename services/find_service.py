from datetime import datetime
from dal.Find_SQL import Find_SQL
from dal.Both_find_and_lost import Both_find_and_lost
from utils.ai_tool import AITool
from utils.user_tool import User_tool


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
        user_tool = User_tool(uid)
        found_time = form.get('found_time')
        location = form.get('location')
        description = form.get('description')
        images = files.getlist('images')

        if not images or not any(img.filename for img in images):
            return {'success': False, 'error': '请上传图片'}

        find_id = user_tool.get_next_find_id()
        saved_paths = user_tool.insert_find_images(find_id, images)
        ai_description = AITool.analyze_images(saved_paths)

        if not found_time:
            found_time = datetime.now().strftime('%Y-%m-%dT%H:%M')
        if not location:
            location = "未知"
        if not description:
            description = ai_description or "无"

        try:
            self.find_db.report_found_item(uid, found_time, location, description, find_id)
            matches = self.cross_db.try_match_found_lost(find_id)
            return {
                'success': True,
                'found_id': find_id,
                'matches': matches,
                'error': None
            }
        except Exception as e:
            return {'success': False, 'error': str(e), 'found_id': None, 'matches': []}

    def delete_report(self, uid, report_id):
        """删除拾物记录"""
        try:
            self.find_db.delete_found_item(report_id)
            return {'success': True, 'error': None}
        except Exception as e:
            return {'success': False, 'error': str(e)}