# -*- coding: utf-8 -*-
"""DWD：把 ODS 观测按天合并成快照，再从快照重建岗位当前态。

粒度：
  dwd_job_snapshot  一个 (snapshot_date, platform, job_key) 一行：当天观测到的画像
  dwd_job           一个 (platform, job_key) 一行：最近一次观测的画像 + 跨天列

一次运行的顺序：
  1. 读 ODS（BOSS 列表+详情 UNION / 实习僧观测行），按 (job_key, crawl_date) 合并后写快照
  2. 对今天出现过的岗位，按快照日期升序合并（后一天的非空值覆盖前一天）后写 dwd_job
  3. 汇总 ads_crawl_stat

不在 DWD 判在架/失效：那是业务结论，由下游按 platform_offline + last_seen_date + 阈值算。
"""

from __future__ import annotations

import argparse
import hashlib
import os
import re

from common.db import execute, executemany, query, stream_query

# 写入规则版本：解析口径或字段优先级变化时递增，便于区分存量行的生成规则
DWD_VERSION = 'v2'

# ------------------------------------------------------------
# 字段清单：原文 → 派生 → 证据
# 原文列平台给什么写什么；派生列只由原文算，可从原文重算校验。
# ------------------------------------------------------------

RAW_FIELDS = (
    'url', 'title', 'company', 'city_name', 'area', 'business_area', 'address',
    'salary_raw', 'experience_raw', 'degree_raw', 'job_type_raw',
    'days_per_week_raw', 'intern_duration_raw', 'company_stage',
    'company_scale_raw', 'industry', 'skills_raw', 'tags_raw', 'company_info',
    'jd_text', 'hr_name', 'hr_title', 'hr_online', 'hr_active', 'proxy_raw',
    'platform_offline', 'deadline',
)

DERIVED_FIELDS = (
    'job_type', 'salary_type', 'salary_min', 'salary_max',
    'salary_monthly_min', 'salary_monthly_max', 'exp_min_years',
    'degree_level', 'days_per_week', 'intern_duration_months',
    'company_size_level', 'hr_gender', 'hr_name_base', 'is_proxy_hire',
)

JD_FIELDS = ('jd_hash', 'jd_len')

SNAPSHOT_COLUMNS = (('snapshot_date', 'platform', 'job_key')
                    + RAW_FIELDS + DERIVED_FIELDS + JD_FIELDS
                    + ('source_list', 'source_detail', 'obs_count',
                       'last_log_id', 'dwd_version'))

JOB_COLUMNS = (('platform', 'job_key')
               + RAW_FIELDS + DERIVED_FIELDS + JD_FIELDS
               + ('last_log_id', 'dwd_version',
                  'first_seen_date', 'last_seen_date', 'last_snapshot_date'))


# ------------------------------------------------------------
# ODS 数据源
# BOSS 列表/详情两张表 UNION 成「按岗位观测」的输入，实习僧只有详情观测。
# 这里只做列重命名和类型转换（如 jobType 数字 → 原文文本、标签 JSON → 空格文本），
# 不加工业务口径；派生字段在 _derive 里生成。
# ------------------------------------------------------------

def _json_tags(column):
    """JSON 数组列 → 空格分隔文本（技能/福利匹配按空格切分）。"""
    return ("TRIM(REPLACE(REPLACE(REPLACE(REPLACE(COALESCE(%s, '[]'), '[', ''), "
            "']', ''), '\"', ''), ',', ' '))" % column)


BOSS_ODS_UNION = """
  SELECT
    l.sys_id AS id,
    l.sys_crawl_log_id AS crawl_log_id,
    l.sys_crawl_date AS crawl_date,
    l.encryptJobId AS job_key,
    'list' AS source,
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
    l.brandStageName AS company_stage,
    l.brandScaleName AS company_scale_raw,
    l.brandIndustry AS industry,
    %s AS skills_raw,
    %s AS tags_raw,
    NULL AS company_info,
    NULL AS jd_text,
    l.bossName AS hr_name,
    l.bossTitle AS hr_title,
    l.bossOnline AS hr_online,
    NULL AS hr_active,
    l.proxyJob AS proxy_raw,
    CASE WHEN l.jobValidStatus IS NULL THEN NULL
         WHEN l.jobValidStatus = 1 THEN 0 ELSE 1 END AS platform_offline,
    NULL AS deadline
  FROM ods_boss_job_list l
  UNION ALL
  SELECT
    d.sys_crawl_log_id AS id,
    d.sys_crawl_log_id AS crawl_log_id,
    d.sys_crawl_date AS crawl_date,
    d.encryptId AS job_key,
    'detail' AS source,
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
    d.stageName AS company_stage,
    d.scaleName AS company_scale_raw,
    d.industryName AS industry,
    %s AS skills_raw,
    %s AS tags_raw,
    d.introduce AS company_info,
    d.postDescription AS jd_text,
    d.bossInfo_name AS hr_name,
    d.bossInfo_title AS hr_title,
    d.bossInfo_bossOnline AS hr_online,
    d.activeTimeDesc AS hr_active,
    d.proxyJob AS proxy_raw,
    CASE WHEN d.invalidStatus IS NULL THEN NULL
         WHEN d.invalidStatus = 1 THEN 1 ELSE 0 END AS platform_offline,
    NULL AS deadline
  FROM ods_boss_job_detail d
""" % (_json_tags('l.skills'), _json_tags('l.welfareList'),
       _json_tags('d.showSkills'), _json_tags('d.labels'))

SHIXISENG_ODS_SOURCE = """
  SELECT
    o.sys_id AS id,
    o.sys_crawl_log_id AS crawl_log_id,
    o.sys_crawl_date AS crawl_date,
    o.job_key AS job_key,
    'detail' AS source,
    o.url AS url,
    o.iname AS title,
    o.cname AS company,
    o.city AS city_name,
    NULL AS area,
    NULL AS business_area,
    o.address AS address,
    o.salary_desc AS salary_raw,
    NULL AS experience_raw,
    o.degree AS degree_raw,
    NULL AS job_type_raw,
    CAST(o.day AS CHAR) AS days_per_week_raw,
    CAST(o.month AS CHAR) AS intern_duration_raw,
    o.stock_status AS company_stage,
    o.scale AS company_scale_raw,
    o.industry AS industry,
    NULL AS skills_raw,
    o.attraction AS tags_raw,
    o.company_info AS company_info,
    o.info AS jd_text,
    NULL AS hr_name,
    NULL AS hr_title,
    NULL AS hr_online,
    NULL AS hr_active,
    NULL AS proxy_raw,
    NULL AS platform_offline,
    o.endtime AS deadline
  FROM ods_shixiseng_job o
"""


def ods_source(platform):
    """某平台 ODS 的 SELECT：列名已对齐 DWD 合并逻辑。"""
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
    """每周天数：Boss 原文是「5天」，实习僧是数字 5。"""
    if raw in (None, ''):
        return None
    m = re.search(r'(\d+)', str(raw))
    return int(m.group(1)) if m else None


def parse_months(raw):
    """实习时长：Boss 原文是「3个月」，实习僧是数字 3。"""
    if raw in (None, ''):
        return None
    s = str(raw).strip()
    if s.isdigit():
        return int(s)
    m = re.search(r'(\d+)\s*个月', s)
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


def infer_job_type(platform, title, raw=None):
    """岗位类型口径：平台 jobType 优先，其次标题，最后平台兜底。

    BOSS 的 jobType 实测含义：
      0 = 社招全职；4 = 实习；5 = 校招/应届（可能含实习，也可能含校招全职）；
      6 = 兼职/日结（样本为数据采集、标注、全栈兼职等），不能算实习。
    所以 5 不能直接判实习，仍需结合标题；6 直接判兼职。
    采集参数（job_type_param）是请求参数不是观测事实，不再作为兜底。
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
    return '实习' if platform == 'shixiseng' else '全职'


# 实习僧没有平台技能标签，DWD 只存原文；技能抽取在 ADS 对通过硬门槛的候选做。


# ------------------------------------------------------------
# 合并与构建
# ------------------------------------------------------------

def _derive(platform, merged):
    """原文 → 派生字段（同时产出 JD 指纹）。"""
    salary_type, salary_min, salary_max = parse_salary(merged.get('salary_raw'))
    days = parse_days(merged.get('days_per_week_raw'))
    proxy = merged.get('proxy_raw')
    jd_text = merged.get('jd_text')

    return {
        'job_type': infer_job_type(platform, merged.get('title'),
                                   merged.get('job_type_raw')),
        'salary_type': salary_type,
        'salary_min': salary_min,
        'salary_max': salary_max,
        'salary_monthly_min': to_monthly(salary_min, salary_type, days),
        'salary_monthly_max': to_monthly(salary_max, salary_type, days),
        'exp_min_years': parse_exp(merged.get('experience_raw')),
        'degree_level': parse_degree(merged.get('degree_raw')),
        'days_per_week': days,
        'intern_duration_months': parse_months(merged.get('intern_duration_raw')),
        'company_size_level': parse_company_size(merged.get('company_scale_raw')),
        'hr_gender': parse_hr(merged.get('hr_name'))[0],
        'hr_name_base': parse_hr(merged.get('hr_name'))[1],
        'is_proxy_hire': (None if proxy is None
                          else ('是' if int(proxy) == 1 else '否')),
        'jd_hash': (hashlib.md5(str(jd_text).encode('utf-8')).hexdigest()
                    if jd_text else None),
        'jd_len': len(str(jd_text)) if jd_text else None,
    }


def _merge_day(day_rows):
    """同一天同一岗位的多条观测合并。

    列表行先铺底、详情行覆盖（详情字段更全），但两处例外：
      - experience_raw 用列表原文：详情页的 experienceName 常把实习条件写进去
        （问题记录第 15 条），不是经验要求
      - days_per_week_raw / intern_duration_raw / area / business_area 只有列表有，
        详情为 NULL，覆盖不到
    """
    list_rows = [r for r in day_rows if r['source'] == 'list']
    detail_rows = [r for r in day_rows if r['source'] == 'detail']

    merged = {}
    for row in list_rows + detail_rows:
        for field in RAW_FIELDS:
            value = row.get(field)
            if value not in (None, ''):
                merged[field] = value
    for row in list_rows:
        value = row.get('experience_raw')
        if value not in (None, ''):
            merged['experience_raw'] = value
    return merged, list_rows, detail_rows


def _snapshot_row(platform, job_key, crawl_date, day_rows):
    merged, list_rows, detail_rows = _merge_day(day_rows)
    log_ids = [r.get('crawl_log_id') for r in day_rows if r.get('crawl_log_id')]

    row = {f: merged.get(f) for f in RAW_FIELDS}
    row.update(_derive(platform, merged))
    row.update({
        'snapshot_date': crawl_date,
        'platform': platform,
        'job_key': job_key,
        'source_list': 1 if list_rows else 0,
        'source_detail': 1 if detail_rows else 0,
        'obs_count': len(day_rows),
        'last_log_id': max(log_ids) if log_ids else None,
        'dwd_version': DWD_VERSION,
    })
    return row


def iter_snapshot_rows(rows, platform):
    """流式合并：要求 rows 已按 (job_key, crawl_date) 排序，内存只留一天。"""
    job_key = crawl_date = None
    group = []
    for row in rows:
        key = (row['job_key'], row['crawl_date'])
        if group and key != (job_key, crawl_date):
            yield _snapshot_row(platform, job_key, crawl_date, group)
            group = []
        job_key, crawl_date = key
        group.append(row)
    if group:
        yield _snapshot_row(platform, job_key, crawl_date, group)


def _current_row(platform, group):
    """把一个岗位的多天快照合并成当前态：后一天的非空原文覆盖前一天。"""
    merged = {}
    for row in group:
        for field in RAW_FIELDS:
            value = row.get(field)
            if value not in (None, ''):
                merged[field] = value

    log_ids = [r.get('last_log_id') for r in group if r.get('last_log_id')]
    row = {f: merged.get(f) for f in RAW_FIELDS}
    row.update(_derive(platform, merged))
    row.update({
        'platform': platform,
        'job_key': group[0]['job_key'],
        'last_log_id': max(log_ids) if log_ids else None,
        'dwd_version': DWD_VERSION,
    })
    # 跨天列：一次出现只算一个观测日，所以首末日期就是快照首末日期
    row['first_seen_date'] = group[0]['snapshot_date']
    row['last_seen_date'] = group[-1]['snapshot_date']
    row['last_snapshot_date'] = group[-1]['snapshot_date']
    return row


def iter_current_rows(rows, platform):
    """要求 rows 已按 (job_key, snapshot_date) 排序。"""
    group = []
    for row in rows:
        if group and row['job_key'] != group[0]['job_key']:
            yield _current_row(platform, group)
            group = []
        group.append(row)
    if group:
        yield _current_row(platform, group)


# ------------------------------------------------------------
# 写库
# ------------------------------------------------------------

SNAPSHOT_SQL = """
    INSERT INTO dwd_job_snapshot (%s)
    VALUES (%s)
    ON DUPLICATE KEY UPDATE %s
""" % (
    ', '.join(SNAPSHOT_COLUMNS),
    ', '.join(['%s'] * len(SNAPSHOT_COLUMNS)),
    ', '.join(f'{c} = VALUES({c})' for c in SNAPSHOT_COLUMNS
              if c not in ('snapshot_date', 'platform', 'job_key')),
)

JOB_SQL = """
    INSERT INTO dwd_job (%s)
    VALUES (%s)
    ON DUPLICATE KEY UPDATE %s
""" % (
    ', '.join(JOB_COLUMNS),
    ', '.join(['%s'] * len(JOB_COLUMNS)),
    ', '.join(f'{c} = VALUES({c})' for c in JOB_COLUMNS
              if c not in ('platform', 'job_key')),
)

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


def _batch_write(sql, rows, columns, batch_size=500):
    pending = []
    count = 0
    for row in rows:
        pending.append(tuple(row.get(c) for c in columns))
        count += 1
        if len(pending) >= batch_size:
            executemany(sql, pending)
            pending = []
    if pending:
        executemany(sql, pending)
    return count


def _key_filter(job_keys):
    keys = tuple(job_keys)
    return keys, ','.join(['%s'] * len(keys))


def write_snapshot(platform, full=False, job_keys=None, quiet=False):
    """读 ODS（默认只读当天）按天合并，写当日快照，返回写入的 (岗位, 天) 行数。"""
    where = []
    params = []
    if job_keys:
        keys, marks = _key_filter(job_keys)
        where.append(f'j.job_key IN ({marks})')
        params.extend(keys)
    elif not full:
        where.append('j.crawl_date = CURDATE()')
    sql = (
        'SELECT j.* FROM (%s) j %s '
        'ORDER BY j.job_key, j.crawl_date, j.source DESC, j.id'
        % (ods_source(platform), ('WHERE ' + ' AND '.join(where)) if where else '')
    )
    with stream_query(sql, tuple(params)) as cur:
        n = _batch_write(SNAPSHOT_SQL, iter_snapshot_rows(cur, platform),
                         SNAPSHOT_COLUMNS)
    if not quiet:
        print(f'[{platform}] 快照写入 {n} 行（岗位×天）')
    return n


def rebuild_current(platform, full=False, job_keys=None, quiet=False):
    """从快照重建 dwd_job：默认只重建今天出现过的岗位。"""
    if job_keys:
        keys, marks = _key_filter(job_keys)
        sql = (f'SELECT s.* FROM dwd_job_snapshot s '
               f'WHERE s.platform = %s AND s.job_key IN ({marks}) '
               f'ORDER BY s.job_key, s.snapshot_date')
        params = (platform,) + keys
    elif full:
        sql = ('SELECT s.* FROM dwd_job_snapshot s WHERE s.platform = %s '
               'ORDER BY s.job_key, s.snapshot_date')
        params = (platform,)
    else:
        sql = ("SELECT s.* FROM dwd_job_snapshot s "
               "JOIN (SELECT DISTINCT job_key FROM dwd_job_snapshot "
               "      WHERE platform = %s AND snapshot_date = CURDATE()) t "
               "  ON t.job_key = s.job_key "
               "WHERE s.platform = %s "
               "ORDER BY s.job_key, s.snapshot_date")
        params = (platform, platform)
    with stream_query(sql, params) as cur:
        n = _batch_write(JOB_SQL, iter_current_rows(cur, platform), JOB_COLUMNS)
    if not quiet:
        print(f'[{platform}] dwd_job 重建 {n} 个岗位')
    return n


def refresh_platform(platform, full=False, job_keys=None, quiet=False):
    """回填快照并重建当前态，返回写入的快照行数。"""
    written = write_snapshot(platform, full=full, job_keys=job_keys, quiet=quiet)
    rebuild_current(platform, full=full, job_keys=job_keys, quiet=quiet)
    return written


def crawl_health(platform, min_rows=500):
    """今天该平台是否真的采到了数据（防 403 当天写成半天的快照）。"""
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


def build_crawl_stats(inactive_days):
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
        # invalid：平台标记失效，或超过阈值没再被观测到（与下游筛选口径一致）
        quality = query(f"""
            SELECT
              SUM(d.first_seen_date = %s) AS new_jobs,
              SUM(d.first_seen_date < %s) AS updated_jobs,
              SUM(COALESCE(d.platform_offline, 0) = 1
                  OR d.last_seen_date <= DATE_SUB(%s, INTERVAL %s DAY)) AS invalid_jobs
            FROM dwd_job d
            WHERE d.platform = %s AND d.job_key IN ({keys_sub})
        """, (batch_date, batch_date, batch_date, inactive_days,
              s['platform']) + keys_params)[0]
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


def main(full=False):
    inactive_days = int(os.getenv('JOB_MATCH_INACTIVE_DAYS', '7'))
    total = 0
    for platform in ('boss', 'shixiseng'):
        if not full and not crawl_health(platform):
            # 今天没真正采到（403/登录失效/只写了几行），不把半天数据写成快照日
            print(f'[{platform}] 今天没有有效采集，跳过快照与当前态')
            continue
        total += refresh_platform(platform, full=full)

    print(f'dwd_job_snapshot 今日 '
          f"{query('SELECT COUNT(*) AS c FROM dwd_job_snapshot WHERE snapshot_date = CURDATE()')[0]['c']} 行")
    print(f'dwd_job 共 '
          f"{query('SELECT COUNT(*) AS c FROM dwd_job')[0]['c']} 个岗位"
          + ('（全量重建）' if full else '（仅刷新今天出现过的岗位）'))
    print(f'在架口径参考：platform_offline 未标记且 {inactive_days} 天内观测到 '
          f"{query('SELECT COUNT(*) AS c FROM dwd_job WHERE COALESCE(platform_offline, 0) = 0 AND last_seen_date >= DATE_SUB(CURDATE(), INTERVAL %s DAY)', (inactive_days,))[0]['c']} 个")
    build_crawl_stats(inactive_days)


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--full', action='store_true',
                        help='全量重建；默认只处理今天新入库的 ODS，避免历史越积越慢')
    args = parser.parse_args()
    main(full=args.full)
