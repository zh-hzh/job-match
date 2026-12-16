# -*- coding: utf-8 -*-
"""实习僧 ODS 解析：读原文 → 写 ods_shixiseng_job。"""

import os
from datetime import date

from common.config import RAW_DIR
from common.db import execute, query
from sources.shixiseng.parser import parse_detail

PARSER_VERSION = 'v4'

INSERT_SQL = """
    INSERT INTO ods_shixiseng_job
      (sys_crawl_log_id, sys_parser_version, sys_keyword, sys_city_param,
       sys_page_no, sys_crawl_date, sys_raw_file,
       job_key, url, iname, cname, city, address, cuuid, company_city,
       lat, lng, salary_desc, minsal, maxsal, chance, degree, day, month,
       scale, stock_status, company_status, industry, delivered_num,
       attraction, info, company_info, refresh, endtime)
    VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s,
            %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s,
            %s, %s, %s, %s)
    ON DUPLICATE KEY UPDATE
      sys_raw_file = VALUES(sys_raw_file),
      sys_parser_version = VALUES(sys_parser_version),
      sys_keyword = VALUES(sys_keyword),
      sys_city_param = VALUES(sys_city_param),
      sys_page_no = VALUES(sys_page_no),
      url = VALUES(url),
      iname = VALUES(iname),
      cname = VALUES(cname),
      city = VALUES(city),
      address = VALUES(address),
      cuuid = VALUES(cuuid),
      company_city = VALUES(company_city),
      lat = VALUES(lat),
      lng = VALUES(lng),
      salary_desc = VALUES(salary_desc),
      minsal = VALUES(minsal),
      maxsal = VALUES(maxsal),
      chance = VALUES(chance),
      degree = VALUES(degree),
      day = VALUES(day),
      month = VALUES(month),
      scale = VALUES(scale),
      stock_status = VALUES(stock_status),
      company_status = VALUES(company_status),
      industry = VALUES(industry),
      delivered_num = VALUES(delivered_num),
      attraction = VALUES(attraction),
      info = VALUES(info),
      company_info = VALUES(company_info),
      refresh = VALUES(refresh),
      endtime = VALUES(endtime)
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
            log['id'], PARSER_VERSION, log['keyword'], log['city_param'],
            log['page_no'], crawl_date, log['file_path'],
            row['job_key'], row['url'], row['iname'], row['cname'],
            row['city'], row['address'], row['cuuid'], row['company_city'],
            row['lat'], row['lng'], row['salary_desc'], row['minsal'],
            row['maxsal'], row['chance'], row['degree'], row['day'],
            row['month'], row['scale'], row['stock_status'],
            row['company_status'], row['industry'], row['delivered_num'],
            row['attraction'], row['info'], row['company_info'],
            row['refresh'], row['endtime'],
        ))
        written += 1

    print('实习僧 ODS 解析完成：%d 条（batch=%s）' % (written, batch_id))
    return written
