# -*- coding: utf-8 -*-
"""原文落盘 + 抓取请求台账。"""

import hashlib
import os
from datetime import datetime

from .config import RAW_DIR
from .db import insert_returning_id


def new_batch_id():
    """一次运行的批次号，例如 20261202_153000。"""
    return datetime.now().strftime("%Y%m%d_%H%M%S")


def save_raw(platform, batch_id, data_type, name, content, ext="html"):
    """把原始响应写到 data/raw/<platform>/<batch_id>/<data_type>/ 下。

    Returns:
        (相对路径, md5)
    """
    rel = os.path.join(platform, batch_id, data_type, "%s.%s" % (name, ext))
    path = os.path.join(RAW_DIR, rel)
    os.makedirs(os.path.dirname(path), exist_ok=True)

    data = content.encode("utf-8") if isinstance(content, str) else content
    with open(path, "wb") as f:
        f.write(data)

    return rel.replace("\\", "/"), hashlib.md5(data).hexdigest()


def log_request(*, batch_id, platform, data_type, keyword=None, city_param=None,
                job_type_param=None, page_no=None, url=None, file_path=None,
                content_hash=None, http_status=None, status="success",
                candidate_count=None, fetched_count=0,
                error_msg=None, fetched_at=None):
    """写一行 ods_crawl_log，返回 id。

    candidate_count:
        list  = 本页解析出的候选岗位数；detail = None（不适用）
    fetched_count:
        list  = 本页实际发起详情请求的数量；detail = 1（发起即记 1，成功与否看 status）
    """
    sql = """
        INSERT INTO ods_crawl_log
          (batch_id, platform, data_type, keyword, city_param, job_type_param,
           page_no, url, file_path, content_hash, http_status, status,
           candidate_count, fetched_count, error_msg, fetched_at)
        VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
    """
    return insert_returning_id(sql, (
        batch_id, platform, data_type, keyword, city_param, job_type_param,
        page_no, url, file_path, content_hash, http_status, status,
        candidate_count, fetched_count, error_msg,
        fetched_at or datetime.now().replace(microsecond=0),
    ))
