from dal.Both_find_and_lost import Both_find_and_lost


class MatchService:
    def __init__(self):
        self.cross_db = Both_find_and_lost()

    def claim(self, uid, found_id):
        """失主发起认领"""
        request_id = self.cross_db.create_claim_request(uid, found_id)
        return request_id

    def notify(self, uid, lost_id):
        # 预留
        pass