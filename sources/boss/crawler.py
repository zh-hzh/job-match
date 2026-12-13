# -*- coding: utf-8 -*-
"""BOSS 采集：浏览器抓列表/详情接口，原文落盘 + 写 ods_crawl_log。"""

import json
import re
import time
from urllib.parse import quote

from DrissionPage import WebPage

from common.browser_session import focus_browser
from common.raw_store import log_request, new_batch_id, save_raw
from .config import (
    LOGIN_TIMEOUT, MAX_PAGES, SLEEP_DETAIL, SLEEP_PAGE, USER_DATA_DIR, co, resolve_city,
)

LIST_API = 'zpgeek/search/joblist.json'
DETAIL_API = 'job/detail.json'


def _safe_name(value):
    return re.sub(r'[\\/:*?"<>|\s]+', '_', value or '').strip('_') or 'all'


def _is_intern_job(job):
    """按 BOSS jobType 判断是否实习：4 实习，0 社招，5 校招需结合标题。"""
    code = job.get('jobType')
    title = job.get('jobName') or ''
    if code == 4:
        return True
    if code == 0:
        return False
    return '实习' in title or 'intern' in title.lower()


def _need_login(page):
    try:
        url = (page.url or '').lower()
        if 'login' in url or 'security-check' in url:
            return True
    except Exception:
        pass
    try:
        if page.eles('css:.login-btn, css:.scan-login', timeout=2):
            return True
        if page.eles('css:.geetest_panel', timeout=2):
            return True
    except Exception:
        pass
    return False


def _logged_in(page):
    try:
        if page.eles('xpath://a[@href="https://www.zhipin.com/web/geek/recommend"]//img'):
            return True
    except Exception:
        pass
    try:
        if page.eles('xpath://a[@class="btn btn-outline header-login-btn"]'):
            return False
    except Exception:
        pass
    return not _need_login(page)


def _ensure_login(page):
    page.get('https://www.zhipin.com/web/geek/jobs')
    time.sleep(1)
    if _logged_in(page) and not _need_login(page):
        return True

    print('  [!] 未检测到登录，请在打开的浏览器中扫码（最长等 %d 秒）'
          % LOGIN_TIMEOUT, flush=True)
    focus_browser(USER_DATA_DIR, wait=2)
    start = time.time()
    while time.time() - start < LOGIN_TIMEOUT:
        time.sleep(3)
        try:
            if _logged_in(page) and not _need_login(page):
                print('  [OK] 登录成功', flush=True)
                return True
        except Exception:
            pass
    return False


def _body(response):
    if not response:
        return None
    try:
        body = response.response.body
    except Exception:
        return None
    if isinstance(body, str):
        try:
            return json.loads(body)
        except json.JSONDecodeError:
            return None
    return body if isinstance(body, dict) else None


def _collect_list(page, keyword, city, limit, batch_id, stats, job_type=None,
                  with_detail=True):
    city_code = resolve_city(city)
    if not city_code:
        raise ValueError('认不出的城市：%s（可传城市名或 BOSS city code）' % city)

    url = ('https://www.zhipin.com/web/geek/jobs?city=%s&query=%s'
           % (city_code, quote(keyword)))
    # 搜实习时必须带上求职类型，否则返回结果九成是社招全职，
    # 实习岗会被挤到十几页之后，详情队列也凑不满。
    if job_type == '实习':
        url += '&jobType=4'
    print('\nBOSS 列表：%s / %s（city=%s）' % (keyword, city, city_code))

    jobs = []
    seen = set()
    page.listen.start(LIST_API)
    page.get(url)
    time.sleep(1)

    for page_no in range(1, MAX_PAGES + 1):
        if page_no == 1:
            r = page.listen.wait(timeout=10)
            if r is None:
                page.scroll.to_bottom()
                r = page.listen.wait(timeout=10)
        else:
            page.scroll.to_bottom()
            r = page.listen.wait(timeout=10)

        body = _body(r)
        if not body:
            log_request(
                batch_id=batch_id, platform='boss', data_type='list',
                keyword=keyword, city_param=city, job_type_param=job_type, page_no=page_no, url=url,
                status='failed',
                error_msg='列表接口无响应',
            )
            break

        job_list = (body.get('zpData') or {}).get('jobList') or []
        rel, md5 = save_raw(
            'boss', batch_id, 'list',
            '%s_%s_p%d' % (_safe_name(keyword), _safe_name(city), page_no),
            json.dumps(body, ensure_ascii=False), 'json')

        new_jobs = []
        for job in job_list:
            job_key = job.get('encryptJobId')
            if not job_key or job_key in seen:
                continue
            # 目标为实习时，列表里的社招岗只保留原文和 ODS 列表行，不进入详情队列
            if job_type == '实习' and not _is_intern_job(job):
                continue
            seen.add(job_key)
            new_jobs.append({
                'job_key': job_key,
                'url': 'https://www.zhipin.com/job_detail/%s.html' % job_key,
            })
            if len(jobs) + len(new_jobs) >= limit:
                break

        log_request(
            batch_id=batch_id, platform='boss', data_type='list',
            keyword=keyword, city_param=city, job_type_param=job_type, page_no=page_no, url=url,
            file_path=rel, content_hash=md5, http_status=200,
            status='success' if job_list else 'empty',
        )
        stats['list_pages'] += 1
        print('  · 第 %d 页：%d 条候选，计划抓 %d 条'
              % (page_no, len(job_list), len(new_jobs)))

        if not job_list:
            break

        jobs.extend(new_jobs)
        if len(jobs) >= limit:
            break
        time.sleep(SLEEP_PAGE)

    page.listen.stop()
    return jobs


def _crawl_detail(page, job, keyword, city, batch_id, stats, job_type=None):
    url = job['url']
    job_key = job['job_key']
    try:
        page.get(url)
        html = page.html
        m_sid = re.search(r"securityId:\s*'([^']+)'", html)
        m_jid = re.search(r"job_id:\s*'([^']+)'", html)
        if not m_sid or not m_jid:
            log_request(
                batch_id=batch_id, platform='boss', data_type='detail',
                keyword=keyword, city_param=city, job_type_param=job_type, url=url,
                status='failed',
                error_msg='详情页取不到 securityId/job_id',
            )
            stats['detail_failed'] += 1
            return

        api_url = ('https://www.zhipin.com/wapi/zpgeek/job/detail.json'
                   '?securityId=%s&jobId=%s' % (m_sid.group(1), m_jid.group(1)))
        page.listen.start(DETAIL_API)
        page.get(api_url)
        r = page.listen.wait(timeout=8)
        page.listen.stop()

        body = _body(r)
        if not body:
            log_request(
                batch_id=batch_id, platform='boss', data_type='detail',
                keyword=keyword, city_param=city, job_type_param=job_type, url=url,
                status='failed',
                error_msg='详情接口无响应',
            )
            stats['detail_failed'] += 1
            return

        rel, md5 = save_raw(
            'boss', batch_id, 'detail', job_key,
            json.dumps(body, ensure_ascii=False), 'json')
        log_request(
            batch_id=batch_id, platform='boss', data_type='detail',
            keyword=keyword, city_param=city, job_type_param=job_type, url=url,
            file_path=rel, content_hash=md5, http_status=200,
            status='success',
        )
        stats['detail_success'] += 1
        stats['jobs'] += 1
        print('  ✅ %s' % job_key)
    except Exception as exc:
        try:
            page.listen.stop()
        except Exception:
            pass
        log_request(
            batch_id=batch_id, platform='boss', data_type='detail',
            keyword=keyword, city_param=city, job_type_param=job_type, url=url,
            status='failed',
            error_msg=str(exc)[:255],
        )
        stats['detail_failed'] += 1
        print('  ⚠ 详情失败：%s（%s）' % (job_key, exc))
    finally:
        time.sleep(SLEEP_DETAIL)


def crawl(keyword, city, limit, batch_id=None, with_detail=True, job_type=None):
    """抓一个 关键词 × 城市。

    Returns:
        (batch_id, stats)
    """
    batch_id = batch_id or new_batch_id()
    stats = {
        'list_pages': 0,
        'detail_success': 0,
        'detail_failed': 0,
        'jobs': 0,
    }

    print('  [browser] 连接/启动 BOSS 自动化浏览器（9222）...', flush=True)
    page = WebPage(chromium_options=co)
    print('  [browser] 已连接，检查登录状态...', flush=True)
    try:
        if not _ensure_login(page):
            print('  ❌ 登录未完成，停止采集', flush=True)
            return batch_id, stats

        jobs = _collect_list(page, keyword, city, limit, batch_id, stats, job_type,
                             with_detail=with_detail)
        if with_detail:
            for job in jobs:
                _crawl_detail(page, job, keyword, city, batch_id, stats, job_type)
    finally:
        print('浏览器保持打开，下次采集复用登录态', flush=True)

    print('\nBOSS 采集完成：%s' % stats)
    return batch_id, stats
