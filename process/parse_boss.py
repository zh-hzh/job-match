# -*- coding: utf-8 -*-
"""BOSS ODS 解析：读原始列表/详情 JSON → 写 ods_boss_job_list / ods_boss_job_detail。"""

import json
import os
from datetime import date

from common.config import RAW_DIR
from common.db import execute, executemany, query
from sources.boss.parser import parse_detail_item, parse_list_item

# 解析规则版本：字段映射或清洗规则变化时递增，便于定位需要重放的行
PARSER_VERSION = 'v1'

LIST_FIELDS = (
    'encryptJobId', 'jobName', 'brandName', 'salaryDesc', 'jobExperience',
    'jobDegree', 'jobLabels', 'jobType', 'cityName', 'city', 'areaDistrict',
    'businessDistrict', 'skills', 'welfareList', 'brandIndustry', 'brandStage',
    'brandStageName', 'brandScale', 'brandScaleName', 'industry', 'bossName',
    'bossTitle', 'bossOnline', 'bossCert', 'goldHunter', 'jobValidStatus',
    'proxyJob', 'proxyType', 'daysPerWeekDesc', 'leastMonthDesc', 'gps',
    'itemId', 'isShield', 'outland', 'anonymous', 'lid', 'encryptBrandId',
    'encryptBossId', 'securityId', 'expectId', 'bossAvatar', 'brandLogo',
    'iconWord', 'iconFlagList', 'afterNameIcons', 'beforeNameIcons',
    'showTopPosition', 'contact', 'optimal', 'atsDirectPost',
)
LIST_SYS_FIELDS = (
    'sys_batch_id', 'sys_crawl_date', 'sys_keyword', 'sys_city_param',
    'sys_page_no', 'sys_job_type_param', 'sys_raw_file', 'sys_content_hash',
    'sys_parser_version', 'sys_fetched_at', 'sys_crawl_log_id',
)
DETAIL_FIELDS = (
    'encryptId', 'jobName', 'positionName', 'position', 'locationName',
    'location', 'locationUrl', 'experienceName', 'degreeName', 'jobType',
    'salaryDesc', 'payTypeDesc', 'postDescription', 'address',
    'encryptAddressId', 'longitude', 'latitude', 'showSkills', 'invalidStatus',
    'jobStatusDesc', 'proxyJob', 'proxyType', 'recruitmentCountDesc',
    'anonymous', 'encryptUserId', 'brandName', 'industryName', 'industry',
    'stageName', 'stage', 'scaleName', 'scale', 'introduce', 'labels',
    'activeTime', 'encryptBrandId', 'customerBrandName',
    'customerBrandStageName', 'visibleBrandInfo', 'focusBrand', 'bossInfo_name',
    'bossInfo_title', 'activeTimeDesc', 'bossInfo_bossOnline',
    'bossInfo_brandName', 'certificated', 'bossSource', 'staticMapUrl',
    'pcStaticMapUrl', 'baiduStaticMapUrl', 'baiduPcStaticMapUrl',
    'overseasAddressList', 'overseasInfo', 'logo', 'tiny', 'large',
    'tagIconUrl', 'avatarStickerUrl',
)
DETAIL_SYS_FIELDS = (
    'sys_trigger_list_id', 'sys_batch_id', 'sys_crawl_date', 'sys_raw_file',
    'sys_content_hash', 'sys_parser_version', 'sys_fetched_at', 'sys_crawl_log_id',
)


def _insert_sql(table, fields, sys_fields, key_fields):
    columns = list(fields) + list(sys_fields)
    quoted = ', '.join('`%s`' % c for c in columns)
    marks = ', '.join(['%s'] * len(columns))
    updates = ', '.join('`%s` = VALUES(`%s`)' % (c, c)
                        for c in columns if c not in key_fields)
    return ('INSERT INTO %s (%s) VALUES (%s) ON DUPLICATE KEY UPDATE %s'
            % (table, quoted, marks, updates))


LIST_SQL = _insert_sql(
    'ods_boss_job_list', LIST_FIELDS, LIST_SYS_FIELDS,
    ('encryptJobId', 'sys_raw_file'),
)
# 详情表按天留存（主键 encryptId + sys_crawl_date），同一天重抓覆盖当天行
DETAIL_SQL = _insert_sql(
    'ods_boss_job_detail', DETAIL_FIELDS, DETAIL_SYS_FIELDS,
    ('encryptId', 'sys_crawl_date'),
)

# 详情行溯源：优先取同批次触发它的列表行，其次同一天抓到的列表行（补抓批次
# 没有列表行，必须靠这一档指到当天那条），最后退回该岗位最早的一条列表行
TRIGGER_SQL = """
    UPDATE ods_boss_job_detail d
    SET d.sys_trigger_list_id = COALESCE(
      (SELECT MIN(l.sys_id) FROM ods_boss_job_list l
       WHERE l.encryptJobId = d.encryptId AND l.sys_batch_id = d.sys_batch_id),
      (SELECT MIN(l.sys_id) FROM ods_boss_job_list l
       WHERE l.encryptJobId = d.encryptId AND l.sys_crawl_date = d.sys_crawl_date),
      (SELECT MIN(l.sys_id) FROM ods_boss_job_list l
       WHERE l.encryptJobId = d.encryptId)
    )
    WHERE d.sys_trigger_list_id IS NULL AND d.sys_batch_id = %s
"""


# 详情补列表独有字段：区县/商圈/每周天数/最少实习月数只有列表接口返回，
# 按触发本次详情的列表行（sys_trigger_list_id）回填，保证与 JD 来自同一次观测。
# 指针指向更早日期的列表行也照取——岗位属性很少变，留 NULL 反而丢信息。
DETAIL_LIST_FIELDS_SQL = """
    UPDATE ods_boss_job_detail d
      JOIN ods_boss_job_list l ON l.sys_id = d.sys_trigger_list_id
       SET d.areaDistrict     = l.areaDistrict,
           d.businessDistrict = l.businessDistrict,
           d.daysPerWeekDesc  = l.daysPerWeekDesc,
           d.leastMonthDesc   = l.leastMonthDesc
     WHERE d.sys_batch_id = %s
"""


def _list_values(row, log, crawl_date):
    values = [row.get(c) for c in LIST_FIELDS]
    values.extend([
        log['batch_id'], crawl_date, log['keyword'], log['city_param'],
        log['page_no'], log['job_type_param'], log['file_path'],
        log['content_hash'], PARSER_VERSION, log['fetched_at'], log['id'],
    ])
    return tuple(values)


def _detail_values(row, log, crawl_date):
    values = [row.get(c) for c in DETAIL_FIELDS]
    values.extend([
        None, log['batch_id'], crawl_date, log['file_path'],
        log['content_hash'], PARSER_VERSION, log['fetched_at'], log['id'],
    ])
    return tuple(values)


def parse_batch(batch_id):
    """解析一个批次里所有成功的列表/详情原文，返回写入/更新行数。"""
    logs = query(
        """
        SELECT id, batch_id, data_type, keyword, city_param, job_type_param,
               page_no, url, file_path, content_hash, fetched_at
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
    skipped_no_job = 0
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
            rows = []
            for job in jobs:
                row = parse_list_item(job)
                if not row['encryptJobId']:
                    continue
                rows.append(_list_values(row, log, crawl_date))
            executemany(LIST_SQL, rows)
            written += len(rows)

        elif log['data_type'] == 'detail':
            zp = body.get('zpData') or {}
            row = parse_detail_item(zp)
            if not row['encryptId']:
                # 详情响应没有 jobInfo（反爬降级，只有 seed/name/ts）时取不到 encryptId，
                # 静默跳过会让岗位凭空消失，必须留痕（12-19 丢了 17 个实习岗）
                skipped_no_job += 1
                print('  ⚠ 详情原文无 encryptId，跳过：%s（jobInfo=%s）'
                      % (log['file_path'], bool(zp.get('jobInfo'))))
                continue
            executemany(DETAIL_SQL, [_detail_values(row, log, crawl_date)])
            written += 1

    # 详情先入库、列表后解析的批次也能补上指针
    execute(TRIGGER_SQL, (batch_id,))
    # 指针补齐后回填列表独有的 4 个字段（可重复执行，每次覆盖为最新值）
    execute(DETAIL_LIST_FIELDS_SQL, (batch_id,))

    print('BOSS ODS 解析完成：%d 条（batch=%s）' % (written, batch_id))
    if skipped_no_job:
        print('  ⚠ 其中 %d 条详情原文无岗位信息，未入库（疑似降级响应），'
              '需重抓' % skipped_no_job)
    return written
