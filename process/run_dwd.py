# -*- coding: utf-8 -*-
"""DWD：把两张 ODS 岗位表合并、解析、写入 dwd_job，并生成当日快照。

粒度：
  dwd_job           一个 (platform, job_key) 一行，当前态
  dwd_job_snapshot  一个 (snapshot_date, platform, job_key) 一行，每日快照
"""

from __future__ import annotations

import argparse
import os
import re
from datetime import date

from common.db import execute, executemany, query, stream_query


# ------------------------------------------------------------
# ODS 数据源
# BOSS 拆成列表/详情两张表后，DWD 用 UNION ALL 还原成「按岗位合并」的输入。
# 这里只做列重命名和类型转换（如 jobType 数字 → 原文文本、标签 JSON → 空格文本），
# 不加工业务口径；派生字段仍在 _build_row 里生成。
# ------------------------------------------------------------

def _json_tags(column):
    """JSON 数组列 → 空格分隔文本（技能/福利匹配按空格切分）。"""
    return ("TRIM(REPLACE(REPLACE(REPLACE(REPLACE(COALESCE(%s, '[]'), '[', ''), "
            "']', ''), '\"', ''), ',', ' '))" % column)


BOSS_ODS_UNION = """
  SELECT
    l.sys_id AS id,
    l.sys_crawl_log_id AS crawl_log_id,
    l.sys_batch_id AS batch_id,
    l.sys_crawl_date AS crawl_date,
    l.sys_job_type_param AS job_type_param,
    l.encryptJobId AS job_key,
    CONCAT('https://www.zhipin.com/job_detail/', l.encryptJobId, '.html') AS url,
    l.jobName AS title,
    l.brandName AS company,
    l.cityName AS city_name,
    l.areaDistrict AS area,
    l.businessDistrict AS business_area,
    NULL AS address,
    l.salaryDesc AS salary_raw,
    l.jobExperience AS experience_raw,
    l.jobDegree AS degree_raw,
    CAST(l.jobType AS CHAR) AS job_type_raw,
    l.daysPerWeekDesc AS days_per_week_raw,
    l.leastMonthDesc AS intern_duration_raw,
    l.brandIndustry AS industry,
    l.brandStageName AS company_stage,
    l.brandScaleName AS company_scale,
    %s AS skills_raw,
    %s AS welfare_raw,
    NULL AS jd_text,
    NULL AS company_info,
    CASE WHEN l.jobValidStatus IS NULL THEN NULL
         WHEN l.jobValidStatus = 1 THEN '否' ELSE '是' END AS is_invalid,
    CASE WHEN l.proxyJob IS NULL THEN NULL
         WHEN l.proxyJob = 1 THEN '是' ELSE '否' END AS is_proxy_hire,
    NULL AS hr_active,
    CASE WHEN l.bossOnline IS NULL THEN NULL
         WHEN l.bossOnline = 1 THEN '是' ELSE '否' END AS hr_online,
    l.bossTitle AS hr_title,
    l.bossName AS hr_name,
    l.brandName AS hr_company
  FROM ods_boss_job_list l
  UNION ALL
  SELECT
    0 AS id,
    d.sys_crawl_log_id AS crawl_log_id,
    d.sys_batch_id AS batch_id,
    d.sys_crawl_date AS crawl_date,
    NULL AS job_type_param,
    d.encryptId AS job_key,
    CONCAT('https://www.zhipin.com/job_detail/', d.encryptId, '.html') AS url,
    d.jobName AS title,
    d.brandName AS company,
    d.locationName AS city_name,
    NULL AS area,
    NULL AS business_area,
    d.address AS address,
    d.salaryDesc AS salary_raw,
    d.experienceName AS experience_raw,
    d.degreeName AS degree_raw,
    CAST(d.jobType AS CHAR) AS job_type_raw,
    NULL AS days_per_week_raw,
    NULL AS intern_duration_raw,
    d.industryName AS industry,
    d.stageName AS company_stage,
    d.scaleName AS company_scale,
    %s AS skills_raw,
    %s AS welfare_raw,
    d.postDescription AS jd_text,
    d.introduce AS company_info,
    CASE WHEN d.invalidStatus IS NULL THEN NULL
         WHEN d.invalidStatus = 1 THEN '是' ELSE '否' END AS is_invalid,
    CASE WHEN d.proxyJob IS NULL THEN NULL
         WHEN d.proxyJob = 1 THEN '是' ELSE '否' END AS is_proxy_hire,
    d.activeTimeDesc AS hr_active,
    CASE WHEN d.bossInfo_bossOnline IS NULL THEN NULL
         WHEN d.bossInfo_bossOnline = 1 THEN '是' ELSE '否' END AS hr_online,
    d.bossInfo_title AS hr_title,
    d.bossInfo_name AS hr_name,
    d.bossInfo_brandName AS hr_company
  FROM ods_boss_job_detail d
""" % (_json_tags('l.skills'), _json_tags('l.welfareList'),
       _json_tags('d.showSkills'), _json_tags('d.labels'))

SHIXISENG_ODS_SOURCE = """
  SELECT o.*,
         o.sys_id AS id,
         o.iname AS title,
         o.cname AS company,
         o.city AS city_name,
         o.salary_desc AS salary_raw,
         o.degree AS degree_raw,
         o.day AS days_per_week_raw,
         o.month AS intern_duration_raw,
         o.scale AS company_scale_raw,
         o.attraction AS tags_raw,
         o.info AS jd_text,
         o.refresh AS refresh_time,
         o.endtime AS deadline,
         o.sys_crawl_log_id AS crawl_log_id,
         l.batch_id AS batch_id,
         'shixiseng' AS platform,
         o.sys_crawl_date AS crawl_date,
         o.sys_raw_file AS raw_file,
         o.sys_parser_version AS parser_version,
         o.sys_created_at AS created_at,
         l.job_type_param
  FROM ods_shixiseng_job o
  LEFT JOIN ods_crawl_log l ON l.id = o.sys_crawl_log_id
"""


def ods_source(platform):
    """DWD 读取某平台 ODS 的 SELECT 语句（列名已对齐 DWD 合并逻辑）。"""
    return BOSS_ODS_UNION if platform == 'boss' else SHIXISENG_ODS_SOURCE



# ------------------------------------------------------------
# 解析规则
# ------------------------------------------------------------

def parse_salary(raw):
    """返回 (salary_type, min, max)，单位保持原样。"""
    if not raw:
        return None, None, None
    s = str(raw).replace(' ', '').replace('，', ',')
    if '面议' in s:
        return '面议', None, None

    m = re.search(r'(\d+(?:\.\d+)?)-(\d+(?:\.\d+)?)K', s, re.I)
    if m:
        return '月', int(float(m.group(1)) * 1000), int(float(m.group(2)) * 1000)
    m = re.search(r'(\d+(?:\.\d+)?)K', s, re.I)
    if m:
        v = int(float(m.group(1)) * 1000)
        return '月', v, v

    m = re.search(r'(\d+(?:\.\d+)?)-(\d+(?:\.\d+)?)(?:元)?/天', s)
    if m:
        return '日', int(float(m.group(1))), int(float(m.group(2)))
    m = re.search(r'(\d+(?:\.\d+)?)(?:元)?/天', s)
    if m:
        v = int(float(m.group(1)))
        return '日', v, v

    m = re.search(r'(\d+(?:\.\d+)?)-(\d+(?:\.\d+)?)(?:元)?/时', s)
    if m:
        return '时', int(float(m.group(1))), int(float(m.group(2)))
    m = re.search(r'(\d+(?:\.\d+)?)(?:元)?/时', s)
    if m:
        v = int(float(m.group(1)))
        return '时', v, v

    m = re.search(r'(\d+(?:\.\d+)?)-(\d+(?:\.\d+)?)(?:元)?/月', s)
    if m:
        return '月', int(float(m.group(1))), int(float(m.group(2)))
    m = re.search(r'(\d+(?:\.\d+)?)(?:元)?/月', s)
    if m:
        v = int(float(m.group(1)))
        return '月', v, v

    return '其他', None, None


def to_monthly(value, salary_type, days_per_week):
    """把原单位薪资折算成月薪，用于跨平台比较。"""
    if value is None:
        return None
    if salary_type == '月':
        return int(value)
    days = days_per_week or 5
    if salary_type == '日':
        return int(round(value * days * 52 / 12))
    if salary_type == '时':
        return int(round(value * 8 * days * 52 / 12))
    return None


def parse_exp(raw):
    """经验原文 -> 年限下限。"""
    if not raw:
        return None
    s = str(raw)
    if any(k in s for k in ('不限', '在校', '应届')):
        return 0.0
    m = re.search(r'(\d+(?:\.\d+)?)\s*-\s*(\d+(?:\.\d+)?)\s*年', s)
    if m:
        return float(m.group(1))
    if re.search(r'\d+(?:\.\d+)?\s*年以内', s):
        return 0.0
    m = re.search(r'(\d+(?:\.\d+)?)\s*年以上', s)
    if m:
        return float(m.group(1))
    if re.search(r'\d+(?:\.\d+)?\s*年以下', s):
        return 0.0
    return None


def parse_days(raw):
    if not raw:
        return None
    m = re.search(r'(\d+)', str(raw))
    return int(m.group(1)) if m else None


def parse_months(raw):
    if not raw:
        return None
    m = re.search(r'(\d+)\s*个月', str(raw))
    return int(m.group(1)) if m else None


def parse_degree(raw):
    if not raw:
        return None
    s = str(raw)
    if '不限' in s:
        return 0
    if any(k in s for k in ('高中', '中专', '中技', '初中')):
        return 0
    if '大专' in s:
        return 1
    if '本科' in s:
        return 2
    if '硕士' in s:
        return 3
    if '博士' in s:
        return 4
    return None


def parse_hr(name):
    """返回 (hr_gender, hr_name_base)。"""
    if not name:
        return None, None
    s = str(name).strip()
    for suffix in ('女士', '先生', '小姐'):
        if s.endswith(suffix):
            gender = 'male' if suffix == '先生' else 'female'
            return gender, s[: -len(suffix)]
    return 'unknown', s


def parse_company_size(raw):
    """公司规模 -> 0未知 / 1小 / 2中 / 3大。"""
    if not raw:
        return 0
    s = str(raw).replace(',', '')
    m = re.search(r'(\d+)', s)
    if not m:
        return 0
    n = int(m.group(1))
    if n < 100:
        return 1
    if n < 1000:
        return 2
    return 3


# BOSS 平台 jobType 原值（不是我方编号，ODS 必须原样存储）
BOSS_JOB_TYPE_FULLTIME = '0'
BOSS_JOB_TYPE_INTERN = '4'
BOSS_JOB_TYPE_CAMPUS = '5'
BOSS_JOB_TYPE_PARTTIME = '6'


def infer_job_type(platform, title, param=None, raw=None):
    """岗位类型口径：平台 jobType 优先，其次标题，最后采集参数/平台兜底。

    BOSS 的 jobType 实测含义：
      0 = 社招全职；4 = 实习；5 = 校招/应届（可能含实习，也可能含校招全职）；
      6 = 兼职/日结（样本为数据采集、标注、全栈兼职等），不能算实习。
    所以 5 不能直接判实习，仍需结合标题；6 直接判兼职，不再回退到采集参数。
    """
    if raw not in (None, ''):
        code = str(raw).strip()
        if code == BOSS_JOB_TYPE_INTERN:
            return '实习'
        if code == BOSS_JOB_TYPE_FULLTIME:
            return '全职'
        if code == BOSS_JOB_TYPE_PARTTIME:
            return '兼职'
        if code == BOSS_JOB_TYPE_CAMPUS and not (title and (
                '实习' in str(title) or 'intern' in str(title).lower())):
            return '全职'
    if title and ('实习' in str(title) or 'intern' in str(title).lower()):
        return '实习'
    if param:
        return param
    if platform == 'shixiseng':
        return '实习'
    return '全职'


# 实习僧没有平台技能标签，DWD 从 JD 正文里按技能词典提取；BOSS 直接用平台 skills/showSkills。
# 词典统一放在 common/skills.py，DWD 和后续 ADS 共用。


# ------------------------------------------------------------
# 合并与构建
# ------------------------------------------------------------

def _build_row(platform, merged, first_seen, last_seen, last_crawl_log_id):
    salary_type, salary_min, salary_max = parse_salary(merged.get('salary_raw'))
    days = parse_days(merged.get('days_per_week_raw'))
    months = parse_months(merged.get('intern_duration_raw'))
    exp_min = parse_exp(merged.get('experience_raw'))
    degree_level = parse_degree(merged.get('degree_raw'))
    hr_gender, hr_name_base = parse_hr(merged.get('hr_name'))
    company_size = parse_company_size(
        merged.get('company_scale_raw') or merged.get('company_scale'))

    is_invalid = merged.get('is_invalid')
    if is_invalid == '是':
        is_active = 0
    elif last_seen and (date.today() - last_seen).days > 7:
        is_active = 0
    else:
        is_active = 1

    # 技能：DWD 只保留平台原始标签；实习僧没有技能标签，为 None。
    # JD 抽取放到 ADS，只对通过筛选的候选做，避免给不投的岗位生成派生字段。
    skills = merged.get('skills_raw')

    # ODS 贴源保留平台原文 URL（实习僧的 h.url 带 utm 追踪参数），
    # 统一成不带查询串的干净链接属于清洗，放在 DWD 做。
    url = merged.get('url')
    if url and '?' in url:
        url = url.split('?', 1)[0]

    return {
        'platform': platform,
        'job_key': merged['job_key'],
        'url': url,
        'title': merged.get('title'),
        'company': merged.get('company'),
        'city_name': merged.get('city_name'),
        'job_type': infer_job_type(
            platform, merged.get('title'),
            merged.get('job_type_param'), merged.get('job_type_raw')),
        'salary_raw': merged.get('salary_raw'),
        'salary_type': salary_type,
        'salary_min': salary_min,
        'salary_max': salary_max,
        'salary_monthly_min': to_monthly(salary_min, salary_type, days),
        'salary_monthly_max': to_monthly(salary_max, salary_type, days),
        'exp_min_years': exp_min,
        'days_per_week': days,
        'intern_duration_months': months,
        'degree_level': degree_level,
        'skills_raw': skills,
        'jd_text': merged.get('jd_text'),
        'hr_name': merged.get('hr_name'),
        'hr_gender': hr_gender,
        'hr_name_base': hr_name_base,
        'hr_title': merged.get('hr_title'),
        'hr_active': merged.get('hr_active'),
        'company_size_level': company_size,
        'is_proxy_hire': merged.get('is_proxy_hire'),
        'deadline': merged.get('deadline'),
        'first_seen_date': first_seen,
        'last_seen_date': last_seen,
        'is_active': is_active,
        'address': merged.get('address'),
        'last_crawl_log_id': last_crawl_log_id,
    }


def _build_group(group, platform):
    """把同一个 job_key 的多天 ODS 行合并成一行 DWD。"""
    group.sort(key=lambda r: (r.get('crawl_date') or date.min, r.get('id') or 0))
    merged = {'platform': platform, 'job_key': group[0]['job_key']}
    for row in group:
        for key, value in row.items():
            if key in ('id', 'crawl_log_id', 'crawl_date', 'platform', 'job_key'):
                continue
            if value is not None and value != '':
                merged[key] = value
    dates = [r['crawl_date'] for r in group if r.get('crawl_date')]
    return _build_row(
        platform,
        merged,
        min(dates) if dates else None,
        max(dates) if dates else None,
        group[-1].get('crawl_log_id'),
    )


def merge_platform(rows, platform):
    groups = {}
    for row in rows:
        groups.setdefault(row['job_key'], []).append(row)
    return [_build_group(g, platform) for g in groups.values()]


def iter_merged(rows, platform):
    """流式版 merge_platform：要求 rows 已按 job_key 排序，内存只留一组。"""
    group = []
    for row in rows:
        if group and row['job_key'] != group[0]['job_key']:
            yield _build_group(group, platform)
            group = []
        group.append(row)
    if group:
        yield _build_group(group, platform)


def merge_existing(new_row, old_row):
    """增量更新时保留今天没抓到的字段和首次出现日期。"""
    if not old_row:
        return new_row
    for key, value in old_row.items():
        if key in ('id', 'platform', 'job_key', 'first_seen_date',
                   'last_seen_date', 'is_active', 'last_crawl_log_id'):
            continue
        if (new_row.get(key) is None or new_row.get(key) == '') and value not in (None, ''):
            new_row[key] = value
    if old_row.get('first_seen_date'):
        if (not new_row.get('first_seen_date')
                or old_row['first_seen_date'] < new_row['first_seen_date']):
            new_row['first_seen_date'] = old_row['first_seen_date']
    if old_row.get('last_seen_date'):
        if (not new_row.get('last_seen_date')
                or old_row['last_seen_date'] > new_row['last_seen_date']):
            new_row['last_seen_date'] = old_row['last_seen_date']
    return new_row


# ------------------------------------------------------------
# 写库
# ------------------------------------------------------------

JOB_COLUMNS = [
    'platform', 'job_key', 'url', 'title', 'company', 'city_name', 'job_type',
    'salary_raw', 'salary_type', 'salary_min', 'salary_max',
    'salary_monthly_min', 'salary_monthly_max',
    'exp_min_years', 'days_per_week', 'intern_duration_months', 'degree_level',
    'skills_raw', 'jd_text', 'hr_name', 'hr_gender', 'hr_name_base', 'hr_title',
    'hr_active', 'company_size_level', 'is_proxy_hire', 'deadline',
    'first_seen_date', 'last_seen_date', 'is_active', 'address',
    'last_crawl_log_id',
]

JOB_SQL = f"""
    INSERT INTO dwd_job ({', '.join(JOB_COLUMNS)})
    VALUES ({', '.join(['%s'] * len(JOB_COLUMNS))})
    ON DUPLICATE KEY UPDATE
      {', '.join(f'{c} = VALUES({c})' for c in JOB_COLUMNS if c not in ('platform', 'job_key'))}
"""

SNAPSHOT_SQL = """
    INSERT INTO dwd_job_snapshot (
      snapshot_date, platform, job_key, title, company, city_name, job_type,
      salary_type, salary_min, salary_max, salary_monthly_min, salary_monthly_max,
      exp_min_years, days_per_week, intern_duration_months, degree_level,
      jd_text, hr_name, hr_title,
      company_size_level, is_active, is_new
    )
    SELECT
      CURDATE(), platform, job_key, title, company, city_name, job_type,
      salary_type, salary_min, salary_max, salary_monthly_min, salary_monthly_max,
      exp_min_years, days_per_week, intern_duration_months, degree_level,
      jd_text, hr_name, hr_title,
      company_size_level, is_active,
      CASE WHEN first_seen_date = CURDATE() THEN 1 ELSE 0 END
    FROM dwd_job
    WHERE is_active = 1
    ON DUPLICATE KEY UPDATE
      title = VALUES(title), company = VALUES(company), city_name = VALUES(city_name),
      job_type = VALUES(job_type), salary_type = VALUES(salary_type),
      salary_min = VALUES(salary_min), salary_max = VALUES(salary_max),
      salary_monthly_min = VALUES(salary_monthly_min),
      salary_monthly_max = VALUES(salary_monthly_max),
      exp_min_years = VALUES(exp_min_years), days_per_week = VALUES(days_per_week),
      intern_duration_months = VALUES(intern_duration_months),
      degree_level = VALUES(degree_level),
      jd_text = VALUES(jd_text), hr_name = VALUES(hr_name),
      hr_title = VALUES(hr_title),
      company_size_level = VALUES(company_size_level),
      is_active = VALUES(is_active), is_new = VALUES(is_new)
"""


SNAPSHOT_SYNC_SQL = """
    UPDATE dwd_job_snapshot s
    JOIN dwd_job j ON j.platform = s.platform AND j.job_key = s.job_key
    SET s.is_active = j.is_active
    WHERE s.snapshot_date = CURDATE() AND s.is_active <> j.is_active
"""


STAT_SQL = """
    INSERT INTO ads_crawl_stat
      (run_id, platform, crawl_date, batch_count, raw_rows, unique_jobs,
       duplicate_rows, new_jobs, updated_jobs, invalid_jobs, failed_requests,
       duration_seconds, started_at, finished_at)
    VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
    ON DUPLICATE KEY UPDATE
      crawl_date = VALUES(crawl_date), batch_count = VALUES(batch_count),
      raw_rows = VALUES(raw_rows), unique_jobs = VALUES(unique_jobs),
      duplicate_rows = VALUES(duplicate_rows), new_jobs = VALUES(new_jobs),
      updated_jobs = VALUES(updated_jobs), invalid_jobs = VALUES(invalid_jobs),
      failed_requests = VALUES(failed_requests),
      duration_seconds = VALUES(duration_seconds),
      started_at = VALUES(started_at), finished_at = VALUES(finished_at)
"""


def upsert_job(row):
    execute(JOB_SQL, tuple(row.get(c) for c in JOB_COLUMNS))


def upsert_jobs(rows, batch_size=500):
    """批量写入，攒够一批提交一次，避免每行都新建连接。"""
    pending = []
    for row in rows:
        pending.append(tuple(row.get(c) for c in JOB_COLUMNS))
        if len(pending) >= batch_size:
            executemany(JOB_SQL, pending)
            pending = []
    if pending:
        executemany(JOB_SQL, pending)


def build_crawl_stats():
    """把连续采集的多个关键词/城市批次合并成一次运行，写入 ads_crawl_stat。"""
    batches = query("""
        SELECT batch_id, platform, MIN(fetched_at) AS started_at,
               MAX(fetched_at) AS finished_at,
               SUM(status = 'failed') AS failed_requests
        FROM ods_crawl_log
        WHERE fetched_at >= DATE_SUB(CURDATE(), INTERVAL 30 DAY)
        GROUP BY batch_id, platform
        ORDER BY platform, started_at
    """)
    # 同一平台连续批次间隔超过 2 小时，视为新的一次采集
    sessions = []
    current = None
    for b in batches:
        if not b['started_at']:
            continue
        if (current is None or b['platform'] != current['platform']
                or (b['started_at'] - current['finished_at']).total_seconds() > 7200):
            current = {'platform': b['platform'], 'batches': [],
                       'started_at': b['started_at'],
                       'finished_at': b['finished_at'], 'failed_requests': 0}
            sessions.append(current)
        current['batches'].append(b['batch_id'])
        current['finished_at'] = max(current['finished_at'], b['finished_at'])
        current['failed_requests'] += int(b['failed_requests'] or 0)

    execute("DELETE FROM ads_crawl_stat WHERE crawl_date >= DATE_SUB(CURDATE(), INTERVAL 30 DAY)")
    count = 0
    for s in sessions:
        if s['platform'] not in ('boss', 'shixiseng') or not s['batches']:
            continue
        marks = ','.join(['%s'] * len(s['batches']))
        params = tuple(s['batches'])
        if s['platform'] == 'boss':
            agg = query(f"""
                SELECT COUNT(*) AS raw_rows, COUNT(DISTINCT job_key) AS unique_jobs
                FROM (
                  SELECT encryptJobId AS job_key FROM ods_boss_job_list
                  WHERE sys_batch_id IN ({marks})
                  UNION ALL
                  SELECT encryptId FROM ods_boss_job_detail
                  WHERE sys_batch_id IN ({marks})
                ) x
            """, params * 2)[0]
            keys_sub = (
                f"SELECT encryptJobId AS job_key FROM ods_boss_job_list "
                f"WHERE sys_batch_id IN ({marks}) "
                f"UNION SELECT encryptId FROM ods_boss_job_detail "
                f"WHERE sys_batch_id IN ({marks})"
            )
            keys_params = params * 2
        else:
            agg = query(f"""
                SELECT COUNT(*) AS raw_rows, COUNT(DISTINCT o.job_key) AS unique_jobs
                FROM ods_shixiseng_job o
                JOIN ods_crawl_log l ON l.id = o.sys_crawl_log_id
                WHERE l.platform = %s AND l.batch_id IN ({marks})
            """, (s['platform'],) + params)[0]
            keys_sub = (
                f"SELECT o.job_key FROM ods_shixiseng_job o "
                f"JOIN ods_crawl_log l ON l.id = o.sys_crawl_log_id "
                f"WHERE l.platform = %s AND l.batch_id IN ({marks})"
            )
            keys_params = (s['platform'],) + params
        if not agg['raw_rows']:
            continue
        batch_date = s['started_at'].date()
        quality = query(f"""
            SELECT
              SUM(d.first_seen_date = %s) AS new_jobs,
              SUM(d.first_seen_date < %s) AS updated_jobs,
              SUM(d.is_active = 0) AS invalid_jobs
            FROM dwd_job d
            WHERE d.platform = %s AND d.job_key IN ({keys_sub})
        """, (batch_date, batch_date, s['platform']) + keys_params)[0]
        duration = int((s['finished_at'] - s['started_at']).total_seconds())
        run_id = 'run_' + s['started_at'].strftime('%Y%m%d_%H%M')
        execute(STAT_SQL, (
            run_id, s['platform'], batch_date, len(s['batches']),
            agg['raw_rows'], agg['unique_jobs'],
            agg['raw_rows'] - agg['unique_jobs'],
            int(quality['new_jobs'] or 0), int(quality['updated_jobs'] or 0),
            int(quality['invalid_jobs'] or 0), s['failed_requests'],
            duration, s['started_at'], s['finished_at'],
        ))
        count += 1
    print(f"ads_crawl_stat 写入 {count} 次采集运行")


def refresh_platform(platform, full=False):
    """按 job_key 顺序流式读 ODS、合并后批量写 dwd_job，返回写入岗位数。"""
    date_filter = "" if full else "WHERE j.crawl_date = CURDATE() "
    sql = (
        "SELECT j.* FROM (%s) j %s ORDER BY j.job_key, j.crawl_date, j.id"
        % (ods_source(platform), date_filter)
    )
    existing = {}
    if not full:
        existing = {
            r['job_key']: r
            for r in query("SELECT * FROM dwd_job WHERE platform = %s", (platform,))
        }

    counter = {'n': 0}

    def merged_rows():
        with stream_query(sql) as cur:
            for row in iter_merged(cur, platform):
                counter['n'] += 1
                yield merge_existing(row, existing.get(row['job_key']))

    upsert_jobs(merged_rows())
    print(f"[{platform}] 写入 {counter['n']} 个岗位")
    return counter['n']


def crawled_today(platform, min_rows=500):
    """今天该平台是否真的采到了数据。

    采集失败时会话可能只写入几十行甚至 0 行，这种情况不能据此判定岗位失效，
    否则会把仍然在线的岗位当成下架清理掉。
    """
    if platform == 'boss':
        rows = query("""
            SELECT
              (SELECT COUNT(*) FROM ods_boss_job_list WHERE sys_crawl_date = CURDATE())
            + (SELECT COUNT(*) FROM ods_boss_job_detail WHERE sys_crawl_date = CURDATE()) AS c
        """)
    else:
        rows = query("SELECT COUNT(*) AS c FROM ods_shixiseng_job "
                     "WHERE sys_crawl_date = CURDATE()")
    return int(rows[0]['c']) >= min_rows


def main(full=False):
    total = 0
    for platform in ('boss', 'shixiseng'):
        total += refresh_platform(platform, full=full)

    execute(SNAPSHOT_SQL)
    # 增量模式不会重新计算未出现在今天的岗位，这里统一把 N 天没再出现的岗位置为失效。
    # 基准日取「该平台最后一次采集成功日」而不是 CURDATE()：
    # 用 CURDATE() 时，今天没采集会让条件永远不满足，已下架岗位一直留在池子里。
    inactive_days = int(os.getenv('JOB_MATCH_INACTIVE_DAYS', '7'))
    health = {p: crawled_today(p) for p in ('boss', 'shixiseng')}
    for p, ok in health.items():
        base = query("SELECT DATE(MAX(created_at)) AS d FROM ods_crawl_log "
                     "WHERE platform = %s AND status = 'success'", (p,))[0]['d']
        if not base:
            print(f'[dwd] {p} 没有成功采集记录，跳过失效判定')
            continue
        if not ok:
            print(f'[dwd] {p} 今天未采集，按最后采集日 {base} 判定失效')
        n = execute(
            "UPDATE dwd_job SET is_active = 0 "
            "WHERE platform = %s AND is_active = 1 "
            "AND last_seen_date <= DATE_SUB(%s, INTERVAL %s DAY)",
            (p, base, inactive_days))
        print(f'[dwd] {p} 置为失效 {n} 个（基准日 {base}，阈值 {inactive_days} 天）')
    # 同日重跑时，已从活跃变为失效的岗位也要同步掉，避免快照残留旧状态
    execute(SNAPSHOT_SYNC_SQL)

    active = query("SELECT COUNT(*) AS c FROM dwd_job WHERE is_active = 1")[0]['c']
    snap = query("SELECT COUNT(*) AS c FROM dwd_job_snapshot WHERE snapshot_date = CURDATE()")[0]['c']
    print(f"dwd_job 写入 {total} 个岗位，活跃 {active} 个"
          + ("（全量重建）" if full else "（仅今天新入库）"))
    print(f"dwd_job_snapshot 今日 {snap} 行")
    build_crawl_stats()


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--full', action='store_true',
                        help='全量重建；默认只处理今天新入库的 ODS，避免历史越积越慢')
    args = parser.parse_args()
    main(full=args.full)
