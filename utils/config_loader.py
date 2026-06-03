"""
ConfigLoader — 系统配置统一读取工具
优先从 system_config 表读取，失败时回退到默认值。带内存缓存（60秒）。
"""
import time


class ConfigLoader:
    _cache = {}
    _cache_time = 0
    _cache_ttl = 60

    @classmethod
    def _load_all(cls):
        """从数据库加载所有配置到缓存"""
        now = time.time()
        if cls._cache and (now - cls._cache_time) < cls._cache_ttl:
            return
        try:
            from dal.Admin_SQL import Admin_SQL
            db = Admin_SQL()
            configs = db.get_all_configs()
            cls._cache = {}
            for c in configs:
                cls._cache[c['config_key']] = {
                    'value': c['config_value'],
                    'type': c['config_type']
                }
            cls._cache_time = now
        except Exception as e:
            # 数据库不可用时保持旧缓存或空缓存
            if not cls._cache:
                cls._cache = {}
            print(f"[ConfigLoader] 加载配置失败（使用缓存/默认值）: {e}")

    @classmethod
    def get(cls, key, default=None):
        """读取配置值（自动类型转换）"""
        cls._load_all()
        entry = cls._cache.get(key)
        if entry is None:
            return default
        return cls._convert(entry['value'], entry['type'])

    @classmethod
    def _convert(cls, value, config_type):
        """根据类型转换值"""
        if config_type == 'int':
            try:
                return int(value)
            except (ValueError, TypeError):
                return 0
        elif config_type == 'float':
            try:
                return float(value)
            except (ValueError, TypeError):
                return 0.0
        elif config_type == 'bool':
            return str(value).lower() in ('true', '1', 'yes')
        elif config_type == 'json':
            import json
            try:
                return json.loads(value)
            except (json.JSONDecodeError, TypeError):
                return None
        return str(value)

    @classmethod
    def get_int(cls, key, default=0):
        return cls.get(key, default)

    @classmethod
    def get_float(cls, key, default=0.0):
        return cls.get(key, default)

    @classmethod
    def get_bool(cls, key, default=False):
        return cls.get(key, default)

    @classmethod
    def get_str(cls, key, default=''):
        return cls.get(key, default)

    @classmethod
    def invalidate_cache(cls):
        """清除缓存（管理员更新配置后调用）"""
        cls._cache = {}
        cls._cache_time = 0
