from datetime import datetime
from dal.Lost_SQL import Lost_SQL
from dal.Both_find_and_lost import Both_find_and_lost
from utils.normalize import normalize_lost_item


class LostService:
    def __init__(self):
        self.lost_db = Lost_SQL()
        self.cross_db = Both_find_and_lost()

    def upload_lost_item(self, uid, form, files):
        """发布寻物启事，返回 {'success':bool, 'lost_id':int, 'matches':list, 'error':str}"""
        last_seen_time = form.get('last_seen_time')
        last_seen_location = form.get('last_seen_location')
        description = form.get('description')
        images = files.getlist('images')

        if not all([last_seen_time, last_seen_location, description]):
            return {'success': False, 'error': '请完整填写所有字段'}

        try:
            last_seen_dt = datetime.strptime(last_seen_time, '%Y-%m-%dT%H:%M')
        except ValueError:
            return {'success': False, 'error': '时间格式不正确'}

        try:
            lost_id = self.lost_db.report_lost_item(
                uid, last_seen_dt, last_seen_location, description, images
            )
            # 生成规范化文本用于匹配（统一句式，提升 AI 匹配准确性）
            normalized_text = normalize_lost_item(
                title='',
                category='',
                description=description if description else '',
                location=last_seen_location if last_seen_location else '',
                lost_time=last_seen_time if last_seen_time else '',
            )
            matches = self.cross_db.try_match_lost_found(lost_id, normalized_text=normalized_text)
            return {'success': True, 'lost_id': lost_id, 'matches': matches, 'error': None}
        except Exception as e:
            return {'success': False, 'error': str(e)}

    def delete_report(self, uid, report_id):
        try:
            self.lost_db.delete_lost_item(report_id)
            return {'success': True, 'error': None}
        except Exception as e:
            return {'success': False, 'error': str(e)}