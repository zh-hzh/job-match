# -*- coding: utf-8 -*-
"""BOSS 采集：浏览器抓列表/详情接口，原文落盘 + 写 ods_crawl_log。"""

import json
import re
import sys
import time
from datetime import date
from urllib.parse import quote

from DrissionPage import WebPage

from common.browser_session import focus_browser
from common.block_state import parse_block_until, set_block_until
from common.db import query
from common.raw_store import log_request, new_batch_id, save_raw
from .config import (
    BOSS_DETAIL_JOB_TYPES, LOGIN_TIMEOUT, MIN_NEW_PER_PAGE, SLEEP_DETAIL, SLEEP_PAGE,
    SOFT_STOP_PAGES, USER_DATA_DIR, co, resolve_city,
)

LIST_API = 'zpgeek/search/joblist.json'
DETAIL_API = 'job/detail.json'
# 翻页交给接口的 hasMore 决定；这个上限只是接口异常时防死循环。
PAGE_GUARD = 200


def _detect_blocked(page):
    """判断当前页面是不是 BOSS 的「访问受限」页。

    命中时解析页面给出的解封时间（「将于 2026-12-17 19:28 恢复正常」），
    并写入本地状态，下次开跑前就能直接跳过，不必再用请求去试。
    Returns:
        (是否受限, 解封时间或 None)
    """
    try:
        url = (page.url or '').lower()
        html = page.html or ''
    except Exception:
        return False, None
    if 'zp/403' not in url and '访问受限' not in html:
        return False, None
    return True, parse_block_until(html)


def _safe_name(value):
    return re.sub(r'[\\/:*?"<>|\s]+', '_', value or '').strip('_') or 'all'


def _detail_done(job_key, on_date=None):
    """同一天已经抓过详情的岗位不再重复请求（跨关键词/城市去重）。

    判重日期由调用方传入、默认本机当天，不用 MySQL 的 CURDATE()：
    解析落库用的是请求时间（fetched_at）的日期，两者跨零点会错位，
    出现「判重说没有、写进去算昨天」。
    """
    on_date = on_date or date.today()
    try:
        rows = query(
            'SELECT 1 AS x FROM ods_boss_job_detail '
            'WHERE encryptId = %s AND sys_crawl_date = %s LIMIT 1',
            (job_key, on_date),
        )
        return bool(rows)
    except Exception:
        # 表还没建/查询失败时不跳过，宁可多抓一次
        return False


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


def _collect_list(page, keyword, city, limit, batch_id, stats, job_type=None, max_pages=0,
                  min_new=None, soft_stop=None):
    city_code = resolve_city(city)
    if not city_code:
        raise ValueError('认不出的城市：%s（可传城市名或 BOSS city code）' % city)

    url = ('https://www.zhipin.com/web/geek/jobs?city=%s&query=%s'
           % (city_code, quote(keyword)))
    # 搜实习时必须带上求职类型，否则返回结果九成是社招全职，
    # 实习岗会被挤到十几页之后，详情队列也凑不满。
    # 实测「数据开发/上海」：无参数第一页 15 条里只有 1 条 jobType=4；
    # 加参数后同一页 7 条实习，第一页即可凑满详情队列。
    # 类型集合读 config.BOSS_DETAIL_JOB_TYPES（现在是 (4,)），不是写死，
    # 以后要连带校招就配成 (4, 5)，URL 会拼成 &jobType=4&jobType=5。
    # 注意这不是严格过滤（仍会混入其他类型），详情队列按同一集合再判一次。
    if job_type == '实习':
        url += ''.join('&jobType=%d' % t for t in BOSS_DETAIL_JOB_TYPES)
    print('\nBOSS 列表：%s / %s（city=%s）' % (keyword, city, city_code))

    jobs = []
    seen = set()
    # 连续几页「新增实习岗」太少；到 soft_stop 说明这组已经翻到头了。
    # 两个阈值可由上层按城市覆写（上海/徐州这类主供城市放宽，避免 3 页就收手）。
    min_new = MIN_NEW_PER_PAGE if min_new is None else min_new
    soft_stop = SOFT_STOP_PAGES if soft_stop is None else soft_stop
    thin_streak = 0
    page.listen.start(LIST_API)
    page.get(url)
    time.sleep(1)

    for page_no in range(1, PAGE_GUARD + 1):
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
            # 先看页面：如果是「访问受限」页，把解封时间记到本地状态，
            # 下次开跑前直接跳过，避免【在刑期里反复请求把解封时间越推越晚】。
            blocked, until = _detect_blocked(page)
            if blocked:
                until = set_block_until(
                    'boss', until,
                    '采集时撞到访问受限页（%s/%s）' % (city, keyword))
            log_request(
                batch_id=batch_id, platform='boss', data_type='list',
                keyword=keyword, city_param=city, job_type_param=job_type, page_no=page_no, url=url,
                status='failed',
                error_msg=('访问受限，%s 恢复' % until.strftime('%m-%d %H:%M'))
                if blocked and until else '列表接口无响应',
            )
            # 接口无响应基本等于 403 风控；上游据此判断是否该停掉整个平台
            stats['blocked'] = True
            stats['blocked_until'] = until.strftime('%Y-%m-%d %H:%M') if until else None
            break

        zp_data = body.get('zpData') or {}
        job_list = zp_data.get('jobList') or []
        has_more = bool(zp_data.get('hasMore'))
        rel, md5 = save_raw(
            'boss', batch_id, 'list',
            '%s_%s_p%d' % (_safe_name(keyword), _safe_name(city), page_no),
            json.dumps(body, ensure_ascii=False), 'json')

        new_jobs = []
        for job in job_list:
            job_key = job.get('encryptJobId')
            if not job_key or job_key in seen:
                continue
            seen.add(job_key)
            # 列表行无论什么岗位类型都会由解析阶段全量入库；
            # 这里只决定详情队列：类型必须落在 BOSS_DETAIL_JOB_TYPES 里（现在是 (4,)）。
            if job.get('jobType') not in BOSS_DETAIL_JOB_TYPES:
                continue
            new_jobs.append({
                'job_key': job_key,
                'url': 'https://www.zhipin.com/job_detail/%s.html' % job_key,
                # 列表接口已返回 securityId，详情可直接调接口，省掉整页 HTML 加载
                'security_id': job.get('securityId'),
            })
            if limit and len(jobs) + len(new_jobs) >= limit:
                break

        list_log_id = log_request(
            batch_id=batch_id, platform='boss', data_type='list',
            keyword=keyword, city_param=city, job_type_param=job_type, page_no=page_no, url=url,
            file_path=rel, content_hash=md5, http_status=200,
            status='success' if job_list else 'empty',
            candidate_count=len(job_list), fetched_count=len(new_jobs),
        )
        for item in new_jobs:
            item['list_log_id'] = list_log_id
        stats['list_pages'] += 1
        print('  · 第 %d 页：%d 条候选，计划抓 %d 条详情'
              % (page_no, len(job_list), len(new_jobs)))

        jobs.extend(new_jobs)
        if not job_list or not has_more:
            break
        if limit and len(jobs) >= limit:
            break
        if max_pages and page_no >= max_pages:
            break
        thin_streak = thin_streak + 1 if len(new_jobs) < min_new else 0
        if thin_streak >= soft_stop:
            print('  · 连续 %d 页新增实习岗不足 %d 条，停止翻页'
                  % (soft_stop, min_new))
            break
        time.sleep(SLEEP_PAGE)

    page.listen.stop()
    return jobs


def _crawl_detail(page, job, keyword, city, batch_id, stats, job_type=None):
    url = job['url']
    job_key = job['job_key']
    if _detail_done(job_key):
        stats['detail_skipped'] += 1
        print('  · 跳过详情（今天已抓过）：%s' % job_key)
        return
    try:
        sid = job.get('security_id')
        if not sid:
            # 兜底：列表没带 securityId 时才加载详情页，从 HTML 里抠
            page.get(url)
            html = page.html
            m_sid = re.search(r"securityId:\s*'([^']+)'", html)
            m_jid = re.search(r"job_id:\s*'([^']+)'", html)
            if not m_sid or not m_jid:
                log_request(
                    batch_id=batch_id, platform='boss', data_type='detail',
                    keyword=keyword, city_param=city, job_type_param=job_type, url=url,
                    parent_log_id=job.get('list_log_id'), fetched_count=1,
                    status='failed',
                    error_msg='详情页取不到 securityId/job_id',
                )
                stats['detail_failed'] += 1
                return
            sid, jid = m_sid.group(1), m_jid.group(1)
        else:
            jid = job_key

        api_url = ('https://www.zhipin.com/wapi/zpgeek/job/detail.json'
                   '?securityId=%s&jobId=%s' % (sid, jid))
        page.listen.start(DETAIL_API)
        page.get(api_url)
        r = page.listen.wait(timeout=8)
        page.listen.stop()

        body = _body(r)
        if not body:
            log_request(
                batch_id=batch_id, platform='boss', data_type='detail',
                keyword=keyword, city_param=city, job_type_param=job_type, url=url,
                parent_log_id=job.get('list_log_id'), fetched_count=1,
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
            parent_log_id=job.get('list_log_id'), fetched_count=1,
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
            parent_log_id=job.get('list_log_id'), fetched_count=1,
            status='failed',
            error_msg=str(exc)[:255],
        )
        stats['detail_failed'] += 1
        print('  ⚠ 详情失败：%s（%s）' % (job_key, exc))
    finally:
        time.sleep(SLEEP_DETAIL)


def crawl(keyword, city, limit, batch_id=None, with_detail=True, job_type=None, max_pages=0,
          min_new=None, soft_stop=None):
    """抓一个 关键词 × 城市。

    max_pages 为该组翻页硬上限（0=只受软停止和 hasMore 约束）。
    min_new / soft_stop 覆写软停止阈值（None=用 config 默认：新增<3 连续 2 页收手）。

    Returns:
        (batch_id, stats)
    """
    batch_id = batch_id or new_batch_id()
    stats = {
        'list_pages': 0,
        'detail_success': 0,
        'detail_failed': 0,
        'detail_skipped': 0,
        'jobs': 0,
        'blocked': False,
    }

    print('  [browser] 连接/启动 BOSS 自动化浏览器（9222）...', flush=True)
    page = WebPage(chromium_options=co)
    print('  [browser] 已连接，检查登录状态...', flush=True)
    try:
        if not _ensure_login(page):
            # 退出码必须是失败，否则上游会把这一组当成成功，静默丢数据
            print('  ❌ 登录未完成，本组合不计为成功', flush=True)
            sys.exit(2)

        # 登录检查本身已经打开了岗位页：顺手判一次是不是「访问受限」，
        # 是的话立刻退出，别再发列表请求把解封时间往后推。
        blocked, until = _detect_blocked(page)
        if blocked:
            until = set_block_until('boss', until, '开跑前已是访问受限页')
            print('  ⛔ BOSS 账号受限，%s 才恢复，本组不发任何请求直接退出'
                  % until.strftime('%m-%d %H:%M'), flush=True)
            sys.exit(3)

        # 采集标签页屏蔽图片/字体/媒体：只加快列表懒加载，不改抓取内容。
        # 投递走另一个标签页，不受影响。
        try:
            # 只拦图片/视频：BOSS 薪资数字用自定义字体渲染，拦 woff/ttf 会让
            # 页面显示成方块（不影响 JSON 接口数据，但影响人工核对页面）。
            page.set.blocked_urls([
                '*.png', '*.jpg', '*.jpeg', '*.gif', '*.webp', '*.svg', '*.ico',
                '*.mp4', '*.mp3'])
        except Exception as exc:
            print('  [browser] 资源拦截未生效：%s' % exc, flush=True)

        jobs = _collect_list(page, keyword, city, limit, batch_id, stats, job_type,
                             max_pages=max_pages, min_new=min_new, soft_stop=soft_stop)
        if with_detail:
            for job in jobs:
                _crawl_detail(page, job, keyword, city, batch_id, stats, job_type)
    finally:
        print('浏览器保持打开，下次采集复用登录态', flush=True)

    # 实际消耗的请求数：翻页 + 详情（跳过的详情没发请求，不算）
    stats['requests'] = stats['list_pages'] + stats['detail_success'] + stats['detail_failed']
    print('\nBOSS 采集完成：%s' % stats)
    return batch_id, stats
