# -*- coding: utf-8 -*-
"""全局配置：路径与 MySQL 连接参数。

数据库密码不写进代码，统一从环境变量读：
  JOB_MATCH_DB_HOST / PORT / USER / PASSWORD / NAME
"""

import os

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
RAW_DIR = os.path.join(ROOT, "data", "raw")


def _load_env(path):
    """读取项目根目录的 .env（不存在就跳过）。不依赖 python-dotenv。"""
    if not os.path.exists(path):
        return
    with open(path, encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if not line or line.startswith("#") or "=" not in line:
                continue
            key, value = line.split("=", 1)
            os.environ.setdefault(key.strip(), value.strip().strip("'\""))


_load_env(os.path.join(ROOT, ".env"))

# 「在架」口径：平台没有标记失效，且最近 N 天内仍被观测到。
# 这是业务结论，DWD 只存客观字段（platform_offline / last_seen_date），
# 阈值只在这里改，ADS 筛选、实时评估、面板统一引用。
INACTIVE_DAYS = int(os.getenv('JOB_MATCH_INACTIVE_DAYS', '7'))
ACTIVE_JOB_SQL = ("COALESCE({alias}.platform_offline, 0) = 0 "
                  "AND {alias}.last_seen_date >= "
                  "DATE_SUB(CURDATE(), INTERVAL %d DAY)" % INACTIVE_DAYS)

MYSQL = {
    "host": os.getenv("JOB_MATCH_DB_HOST", "127.0.0.1"),
    "port": int(os.getenv("JOB_MATCH_DB_PORT", "3306")),
    "user": os.getenv("JOB_MATCH_DB_USER", "root"),
    "password": os.getenv("JOB_MATCH_DB_PASSWORD", ""),
    "database": os.getenv("JOB_MATCH_DB_NAME", "job_match"),
    "charset": "utf8mb4",
}
