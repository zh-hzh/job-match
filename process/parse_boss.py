# -*- coding: utf-8 -*-
"""BOSS ODS 解析：读原始列表/详情 JSON → 写 ods_boss_job。"""

import json
import os
from datetime import date

from common.config import RAW_DIR
from common.db import execute, query
from sources.boss.parser import job_key_from_url, parse_detail, parse_list_job

PARSER_VERSION = 'v1'

INSERT_SQL = """
    INSERT INTO ods_boss_job
      (crawl_log_id, batch_id, platform, job_key, url, raw_file,
       content_hash, parser_version, crawl_date,
       title, city_name, area, business_area, address, company,
       salary_raw, experience_raw, degree_raw, job_type_raw,
       days_per_week_raw, intern_duration_raw,
       industry, company_stage, company_scale,
       skills_raw, welfare_raw, location_raw,
       jd_text, company_info,
       is_invalid, is_proxy_hire,
       hr_active, hr_online, hr_title, hr_name, hr_company)
    VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s,
            %s, %s, %s, %s, %s, %s, %s, %s, %s, %s,
            %s, %s, %s, %s, %s, %s, %s, %s, %s, %s,
            %s, %s, %s, %s, %s, %s)
    ON DUPLICATE KEY UPDATE
      raw_file = VALUES(raw_file),
      content_hash = VALUES(content_hash),
      parser_version = VALUES(parser_version),
      title = VALUES(title),
      city_name = VALUES(city_name),
      area = VALUES(area),
      business_area = VALUES(business_area),
      address = VALUES(address),
      company = VALUES(company),
      salary_raw = VALUES(salary_raw),
      experience_raw = VALUES(experience_raw),
      degree_raw = VALUES(degree_raw),
      job_type_raw = VALUES(job_type_raw),
      days_per_week_raw = VALUES(days_per_week_raw),
      intern_duration_raw = VALUES(intern_duration_raw),
      industry = VALUES(industry),
      company_stage = VALUES(company_stage),
      company_scale = VALUES(company_scale),
      skills_raw = VALUES(skills_raw),
      welfare_raw = VALUES(welfare_raw),
      location_raw = VALUES(location_raw),
      jd_text = VALUES(jd_text),
      company_info = VALUES(company_info),
      is_invalid = VALUES(is_invalid),
      is_proxy_hire = VALUES(is_proxy_hire),
      hr_active = VALUES(hr_active),
      hr_online = VALUES(hr_online),
      hr_title = VALUES(hr_title),
      hr_name = VALUES(hr_name),
      hr_company = VALUES(hr_company)
"""


def _insert(row, log, crawl_date):
    execute(INSERT_SQL, (
        log['id'], log['batch_id'], 'boss', row.get('job_key', ''),
        row.get('url', ''), log['file_path'],
        log['content_hash'], PARSER_VERSION, crawl_date,
        row.get('title', ''), row.get('city_name', ''), row.get('area', ''),
        row.get('business_area', ''), row.get('address', ''),
        row.get('company', ''), row.get('salary_raw', ''),
        row.get('experience_raw', ''), row.get('degree_raw', ''),
        row.get('job_type_raw', ''),
        row.get('days_per_week_raw', ''), row.get('intern_duration_raw', ''),
        row.get('industry', ''), row.get('company_stage', ''),
        row.get('company_scale', ''), row.get('skills_raw', ''),
        row.get('welfare_raw', ''), row.get('location_raw', ''),
        row.get('jd_text', ''), row.get('company_info', ''),
        row.get('is_invalid', ''), row.get('is_proxy_hire', ''),
        row.get('hr_active', ''), row.get('hr_online', ''),
        row.get('hr_title', ''), row.get('hr_name', ''),
        row.get('hr_company', ''),
    ))


def parse_batch(batch_id):
    """解析一个批次里所有成功的列表/详情原文，返回写入/更新行数。"""
    logs = query(
        """
        SELECT id, batch_id, data_type, url, file_path, content_hash, fetched_at
        FROM ods_crawl_log
        WHERE platform = 'boss'
          AND batch_id = %s
          AND status = 'success'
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
                body = json.load(f)
        except (OSError, json.JSONDecodeError) as exc:
            print('  ⚠ 读不到原文：%s（%s）' % (path, exc))
            continue

        crawl_date = (log['fetched_at'].date()
                      if log.get('fetched_at') else date.today())

        if log['data_type'] == 'list':
            jobs = (body.get('zpData') or {}).get('jobList') or []
            for job in jobs:
                row = parse_list_job(job)
                if not row['job_key']:
                    continue
                _insert(row, log, crawl_date)
                written += 1

        elif log['data_type'] == 'detail':
            zp = body.get('zpData') or {}
            row = parse_detail(zp)
            row['job_key'] = job_key_from_url(log['url'])
            row['url'] = log['url']
            if not row['job_key']:
                continue
            _insert(row, log, crawl_date)
            written += 1

    print('BOSS ODS 解析完成：%d 条（batch=%s）' % (written, batch_id))
    return written
