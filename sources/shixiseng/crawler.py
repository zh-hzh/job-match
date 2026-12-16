# -*- coding: utf-8 -*-
"""实习僧采集：只负责抓原文 + 写 ods_crawl_log，不做字段解析。"""

import os
import re
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from urllib.parse import quote

import requests

from common.raw_store import log_request, new_batch_id, save_raw
from . import selectors as S
from .parser import is_unavailable, parse_search_links

HEADERS = {
    'User-Agent': ('Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 '
                   '(KHTML, like Gecko) Chrome/120.0 Safari/537.36'),
    'Accept-Language': 'zh-CN,zh;q=0.9',
}

PAGE_SIZE = 20
# 页间/组间间隔。实习僧没有 BOSS 那种日累计请求配额，历史上一次风控都没触发过，
# 2026-12-16 提速实测：间隔 1.0 → 0.5，单组耗时从 12–14 秒降到 8–10 秒。
REQUEST_INTERVAL = 0.5
# 详情并发数：串行时 2s/条，6 并发约 0.3s/条，10 并发约 0.2s/条。
# 太高容易触发风控，10 是当前实测上限。
DETAIL_WORKERS = int(os.getenv('JOB_MATCH_DETAIL_WORKERS', '10'))
_local = threading.local()


def _thread_session():
    """每个线程一个 Session：requests.Session 不保证线程安全。"""
    session = getattr(_local, 'session', None)
    if session is None:
        session = requests.Session()
        _local.session = session
    return session


def _safe_name(value):
    return re.sub(r'[\\/:*?"<>|\s]+', '_', value or '').strip('_') or 'all'


def _get(session, url, retries=2):
    """GET 一次，失败重试。返回 (html, http_status, error)。"""
    last_status = None
    last_error = None
    for attempt in range(retries + 1):
        try:
            resp = session.get(url, headers=HEADERS, timeout=25)
            last_status = resp.status_code
            if resp.status_code == 200:
                resp.encoding = 'utf-8'
                return resp.text, resp.status_code, None
            last_error = 'HTTP %s' % resp.status_code
            print('  ⚠ HTTP %s：%s' % (resp.status_code, url))
        except requests.RequestException as exc:
            last_error = str(exc)
            print('  ⚠ 请求失败（%d/%d）：%s' % (attempt + 1, retries + 1, exc))
        time.sleep(REQUEST_INTERVAL)
    return None, last_status, last_error


def crawl(keyword, city, limit, batch_id=None, job_type=None, max_pages=3):
    """抓取一个 关键词 × 城市。

    limit 表示每页最多抓多少条详情，max_pages 表示最多翻多少页。

    Returns:
        (batch_id, stats)
    """
    batch_id = batch_id or new_batch_id()
    session = requests.Session()
    seen = set()
    stats = {
        'list_pages': 0,
        'detail_success': 0,
        'detail_empty': 0,
        'detail_failed': 0,
        'jobs': 0,
    }

    print('\n实习僧采集：%s / %s / 每页最多 %d 条 / 最多 %d 页（batch=%s）'
          % (keyword, city, limit, max_pages, batch_id))

    for page in range(1, max_pages + 1):
        url = S.SEARCH_URL.format(
            keyword=quote(keyword), city=quote(city), page=page)
        html, http_status, error = _get(session, url)

        if html is None:
            log_request(
                batch_id=batch_id, platform='shixiseng', data_type='list',
                keyword=keyword, city_param=city, job_type_param=job_type, page_no=page, url=url,
                http_status=http_status, status='failed',
                error_msg=error,
            )
            break

        rel, md5 = save_raw(
            'shixiseng', batch_id, 'list',
            '%s_%s_p%d' % (_safe_name(keyword), _safe_name(city), page), html)

        ids = [i for i in parse_search_links(html) if i not in seen]
        page_ids = ids[:limit]
        list_log_id = log_request(
            batch_id=batch_id, platform='shixiseng', data_type='list',
            keyword=keyword, city_param=city, job_type_param=job_type, page_no=page, url=url,
            file_path=rel, content_hash=md5, http_status=http_status,
            status='success' if ids else 'empty',
            candidate_count=len(ids), fetched_count=len(page_ids),
        )
        stats['list_pages'] += 1
        print('  · 第 %d 页：%d 条候选，计划抓 %d 条'
              % (page, len(ids), len(page_ids)))

        if not page_ids:
            break

        def fetch(job_id):
            """抓一条详情，返回 success / empty / failed。用线程自己的 Session。"""
            detail_url = 'https://www.shixiseng.com/intern/%s' % job_id
            detail_html, detail_status, detail_error = _get(_thread_session(), detail_url)

            if detail_html is None:
                log_request(
                    batch_id=batch_id, platform='shixiseng', data_type='detail',
                    keyword=keyword, city_param=city, job_type_param=job_type, page_no=page, url=detail_url,
                    parent_log_id=list_log_id, fetched_count=1,
                    http_status=detail_status, status='failed',
                    error_msg=detail_error,
                )
                return 'failed'

            rel, md5 = save_raw(
                'shixiseng', batch_id, 'detail', job_id, detail_html)

            if is_unavailable(detail_html):
                log_request(
                    batch_id=batch_id, platform='shixiseng', data_type='detail',
                    keyword=keyword, city_param=city, job_type_param=job_type, page_no=page, url=detail_url,
                    parent_log_id=list_log_id, fetched_count=1,
                    file_path=rel, content_hash=md5, http_status=detail_status,
                    status='empty',
                    error_msg='岗位已失效',
                )
                return 'empty'

            log_request(
                batch_id=batch_id, platform='shixiseng', data_type='detail',
                keyword=keyword, city_param=city, job_type_param=job_type, page_no=page, url=detail_url,
                parent_log_id=list_log_id, fetched_count=1,
                file_path=rel, content_hash=md5, http_status=detail_status,
                status='success',
            )
            return 'success'

        for job_id in page_ids:
            seen.add(job_id)

        with ThreadPoolExecutor(max_workers=DETAIL_WORKERS) as pool:
            results = list(pool.map(fetch, page_ids))
        stats['detail_success'] += results.count('success')
        stats['detail_empty'] += results.count('empty')
        stats['detail_failed'] += results.count('failed')
        stats['jobs'] += results.count('success')

        time.sleep(REQUEST_INTERVAL)

    stats['requests'] = (stats['list_pages'] + stats['detail_success']
                         + stats['detail_empty'] + stats['detail_failed'])
    print('\n实习僧采集完成：%s' % stats)
    return batch_id, stats
