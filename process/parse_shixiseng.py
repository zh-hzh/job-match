# -*- coding: utf-8 -*-
"""实习僧 ODS 解析：读原文 → 写 ods_shixiseng_job。"""

import os
from datetime import date

from common.config import RAW_DIR
from common.db import execute, query
from sources.shixiseng.parser import parse_detail

PARSER_VERSION = 'v2'

INSERT_SQL = """
    INSERT INTO ods_shixiseng_job
      (sys_crawl_log_id, sys_batch_id, sys_platform, job_key, url, sys_raw_file,
       sys_content_hash, sys_parser_version, sys_keyword, sys_city_param,
       sys_page_no, sys_crawl_date,
       title, city_name, address, company, company_scale_raw, salary_raw,
       days_per_week_raw, intern_duration_raw, degree_raw, tags_raw,
       jd_text, company_info, refresh_time, deadline)
    VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s,
            %s, %s, %s, %s, %s, %s, %s, %s, %s, %s,
            %s, %s, %s, %s, %s, %s)
    ON DUPLICATE KEY UPDATE
      sys_raw_file = VALUES(sys_raw_file),
      sys_content_hash = VALUES(sys_content_hash),
      sys_parser_version = VALUES(sys_parser_version),
      sys_keyword = VALUES(sys_keyword),
      sys_city_param = VALUES(sys_city_param),
      sys_page_no = VALUES(sys_page_no),
      title = VALUES(title),
      city_name = VALUES(city_name),
      address = VALUES(address),
      company = VALUES(company),
      company_scale_raw = VALUES(company_scale_raw),
      salary_raw = VALUES(salary_raw),
      days_per_week_raw = VALUES(days_per_week_raw),
      intern_duration_raw = VALUES(intern_duration_raw),
      degree_raw = VALUES(degree_raw),
      tags_raw = VALUES(tags_raw),
      jd_text = VALUES(jd_text),
      company_info = VALUES(company_info),
      refresh_time = VALUES(refresh_time),
      deadline = VALUES(deadline)
"""


def parse_batch(batch_id):
    """解析一个批次里所有成功的详情原文，返回写入/更新行数。"""
    logs = query(
        """
        SELECT id, batch_id, file_path, content_hash, fetched_at,
               keyword, city_param, page_no
        FROM ods_crawl_log
        WHERE platform = 'shixiseng'
          AND data_type = 'detail'
          AND status = 'success'
          AND batch_id = %s
          AND file_path IS NOT NULL
        ORDER BY id
        """,
        (batch_id,),
    )

    written = 0
    for log in logs:
        path = os.path.join(RAW_DIR, log['file_path'])
        try:
            with open(path, encoding='utf-8') as f:
                html = f.read()
        except OSError as exc:
            print('  ⚠ 读不到原文：%s（%s）' % (path, exc))
            continue

        job_id = os.path.splitext(os.path.basename(log['file_path']))[0]
        row = parse_detail(html, job_id)
        if not row['valid']:
            print('  ⏭ 字段没解析出来：%s' % job_id)
            continue

        crawl_date = (log['fetched_at'].date()
                      if log.get('fetched_at') else date.today())
        execute(INSERT_SQL, (
            log['id'], log['batch_id'], 'shixiseng', row['job_key'],
            row['url'], log['file_path'],
            log['content_hash'], PARSER_VERSION,
            log['keyword'], log['city_param'], log['page_no'], crawl_date,
            row['title'], row['city_name'], row['address'],
            row['company'], row['company_scale_raw'], row['salary_raw'],
            row['days_per_week_raw'], row['intern_duration_raw'],
            row['degree_raw'], row['tags_raw'], row['jd_text'],
            row['company_info'], row['refresh_time'], row['deadline'],
        ))
        written += 1

    print('实习僧 ODS 解析完成：%d 条（batch=%s）' % (written, batch_id))
    return written
