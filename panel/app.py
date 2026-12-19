# -*- coding: utf-8 -*-
"""FastAPI 本地复核面板：读最新 ADS 运行，确认/跳过岗位，写投递记录。"""

from __future__ import annotations

import os
import queue
import subprocess
import sys
import threading
from datetime import date, datetime
from decimal import Decimal
from pathlib import Path
from urllib.parse import urlparse

from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse
from pydantic import BaseModel

from common.browser_session import (
    BOSS_PORT, BOSS_PROFILE, SHIXISENG_PORT, SHIXISENG_PROFILE, open_url,
)
from common.config import ACTIVE_JOB_SQL
from common.db import connect, execute, query
from config.greeting import build_greeting

BASE_DIR = Path(__file__).resolve().parent
PROJECT_ROOT = BASE_DIR.parent
AUTO_APPLY = (os.getenv('JOB_MATCH_AUTO_APPLY') or '1').strip().lower() not in ('0', 'false')
APPLY_MODULES = {
    'boss': 'process.run_boss_apply',
    'shixiseng': 'process.run_shixiseng_apply',
}

app = FastAPI(title='Job Match ADS Panel')

_apply_queue = queue.Queue()
_apply_thread = None
_apply_lock = threading.Lock()
_apply_queued = set()


def _apply_worker():
    """后台串行执行投递，避免同一个浏览器 profile 被并发打开。"""
    while True:
        platform, app_id = _apply_queue.get()
        try:
            module = APPLY_MODULES.get(platform)
            if not module:
                continue
            print('[auto-apply] 开始 %s id=%s' % (platform, app_id), flush=True)
            subprocess.run(
                [sys.executable, '-m', module, '--id', str(app_id)],
                cwd=str(PROJECT_ROOT), timeout=900,
            )
            print('[auto-apply] 结束 %s id=%s' % (platform, app_id), flush=True)
        except Exception as exc:
            print('[auto-apply] 失败 %s id=%s: %s' % (platform, app_id, exc), flush=True)
        finally:
            with _apply_lock:
                _apply_queued.discard(app_id)
            _apply_queue.task_done()


def enqueue_apply(platform, app_id):
    """确认/重试后自动投递；返回是否已入队。"""
    global _apply_thread
    if not AUTO_APPLY or not app_id:
        return False
    with _apply_lock:
        if app_id in _apply_queued:
            return False
        _apply_queued.add(app_id)
        if _apply_thread is None or not _apply_thread.is_alive():
            _apply_thread = threading.Thread(target=_apply_worker, daemon=True)
            _apply_thread.start()
    _apply_queue.put((platform, app_id))
    return True


@app.on_event('startup')
def _resume_pending_apply():
    """面板重启后把仍处于待投递/待打招呼的记录重新入队，避免队列丢失后卡住。"""
    if not AUTO_APPLY:
        return
    try:
        rows = query("""
            SELECT id, platform FROM ads_application
            WHERE status IN ('待投递', '待打招呼')
            ORDER BY id
        """)
    except Exception as e:
        # 数据库暂时没起来时不要让整个面板启动失败，页面里会提示具体错误
        print('[panel] 启动恢复跳过：%s' % e, flush=True)
        return
    for row in rows:
        enqueue_apply(row['platform'], row['id'])


class ConfirmBody(BaseModel):
    note: str | None = None


class FailBody(BaseModel):
    error_msg: str | None = None


class OpenJobBody(BaseModel):
    url: str


@app.post('/api/open-job')
def open_job(body: OpenJobBody):
    """用自动化 profile 的浏览器打开岗位，和投递共用同一份登录 cookie。"""
    url = (body.url or '').strip()
    host = urlparse(url).netloc.lower()
    if host.endswith('zhipin.com'):
        profile, port = BOSS_PROFILE, BOSS_PORT
    elif host.endswith('shixiseng.com'):
        profile, port = SHIXISENG_PROFILE, SHIXISENG_PORT
    else:
        raise HTTPException(status_code=400, detail='不支持的岗位链接')
    if not open_url(profile, port, url):
        raise HTTPException(status_code=500, detail='没有找到可用的浏览器')
    return {'ok': True}


def _latest_run():
    rows = query("""
        SELECT run_id, batch_date, MAX(created_at) AS created_at,
               COUNT(*) AS total,
               SUM(pass_flag = 1) AS passed,
               SUM(needs_manual = 1) AS manual
        FROM ads_job_eval
        GROUP BY run_id, batch_date
        ORDER BY created_at DESC, run_id DESC
        LIMIT 1
    """)
    return rows[0] if rows else None


def _latest_eval(platform, job_key):
    """取该岗位最新一次评估，不限定 run，保证跨批次未处理岗位仍能确认。"""
    rows = query("""
        SELECT e.*, j.jd_text, j.hr_gender
        FROM ads_job_eval e
        LEFT JOIN dwd_job j
          ON j.platform = e.platform AND j.job_key = e.job_key
        WHERE e.platform = %s AND e.job_key = %s
        ORDER BY e.created_at DESC, e.id DESC
        LIMIT 1
    """, (platform, job_key))
    return rows[0] if rows else None


def _pool_counts():
    """待处理池：每个岗位取最新评估，排除已有投递记录的岗位。

    拆成两组数字：`total/passed/manual` 只算**在架**（7 天内观测到且平台没标下线），
    `expired` 是其中已失效的条数。面板默认只显示在架，失效的收进「显示已失效」开关。
    失效与否随阈值变化，所以不落列、每次查询现算（和当年删掉的 dwd_job.is_active 同理）。
    """
    rows = query("""
        WITH latest AS (
          SELECT e.platform, e.job_key, e.pass_flag, e.needs_manual,
                 ROW_NUMBER() OVER (
                   PARTITION BY e.platform, e.job_key
                   ORDER BY e.created_at DESC, e.id DESC
                 ) AS rn
          FROM ads_job_eval e
        ),
        pool AS (
          SELECT l.platform, l.job_key, l.pass_flag, l.needs_manual,
                 CASE WHEN j.platform IS NULL THEN 1
                      WHEN %s THEN 1 ELSE 0 END AS active
          FROM latest l
          LEFT JOIN ads_application a
            ON a.platform = l.platform AND a.job_key = l.job_key
          LEFT JOIN dwd_job j
            ON j.platform = l.platform AND j.job_key = l.job_key
          WHERE l.rn = 1
            AND (l.pass_flag = 1 OR l.needs_manual = 1)
            AND a.id IS NULL
        )
        SELECT COALESCE(SUM(active), 0) AS total,
               COALESCE(SUM(active = 1 AND pass_flag = 1), 0) AS passed,
               COALESCE(SUM(active = 1 AND needs_manual = 1), 0) AS manual,
               COALESCE(SUM(active = 0), 0) AS expired
        FROM pool
    """ % ACTIVE_JOB_SQL.format(alias='j'))
    return rows[0] if rows else {'total': 0, 'passed': 0, 'manual': 0, 'expired': 0}


def _application(platform, job_key):
    rows = query(
        'SELECT * FROM ads_application WHERE platform = %s AND job_key = %s',
        (platform, job_key),
    )
    return rows[0] if rows else None


def _serialize(row):
    out = {}
    for key, value in row.items():
        if isinstance(value, Decimal):
            out[key] = float(value)
        elif isinstance(value, datetime):
            out[key] = value.strftime('%Y-%m-%d %H:%M:%S')
        elif isinstance(value, date):
            out[key] = value.isoformat()
        else:
            out[key] = value
    return out


def _write_application(row, status, note=None, greeting=None):
    existing = _application(row['platform'], row['job_key'])
    if existing and existing['status'] in ('已投递', '已打招呼', '面试', '结束'):
        raise HTTPException(status_code=409, detail='该岗位已投递或已打招呼，不能重复操作')

    sql = """
        INSERT INTO ads_application
          (platform, job_key, pool_batch_date, pool_run_id, title, company,
           city_name, url, salary_raw, score, status, source, greeting_text,
           confirmed_at, last_action_at, note)
        VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, 'manual', %s,
                NOW(), NOW(), %s)
        ON DUPLICATE KEY UPDATE
          pool_batch_date = VALUES(pool_batch_date),
          pool_run_id = VALUES(pool_run_id),
          title = VALUES(title),
          company = VALUES(company),
          city_name = VALUES(city_name),
          url = VALUES(url),
          salary_raw = VALUES(salary_raw),
          score = VALUES(score),
          status = VALUES(status),
          greeting_text = VALUES(greeting_text),
          confirmed_at = NOW(),
          last_action_at = NOW(),
          note = VALUES(note)
    """
    with connect() as conn:
        with conn.cursor() as cur:
            cur.execute(sql, (
                row['platform'], row['job_key'], row['batch_date'], row['run_id'],
                row['title'], row['company'], row['city_name'], row['url'],
                row['salary_raw'], row['score'], status, greeting, note,
            ))
        conn.commit()
    return _application(row['platform'], row['job_key'])


@app.get('/')
def index():
    return FileResponse(BASE_DIR / 'index.html')


@app.get('/api/meta')
def meta():
    run = _latest_run()
    pool = _pool_counts()
    counts = query(
        'SELECT status, COUNT(*) AS c FROM ads_application GROUP BY status'
    )
    return {
        'run': _serialize(run) if run else None,
        'pool': {
            'total': int(pool['total'] or 0),
            'passed': int(pool['passed'] or 0),
            'manual': int(pool['manual'] or 0),
            'expired': int(pool['expired'] or 0),
        },
        'application_counts': {r['status']: int(r['c']) for r in counts},
        'auto_apply': AUTO_APPLY,
    }


@app.get('/api/jobs')
def jobs(filter: str = 'todo', run_id: str | None = None, include_expired: bool = False):
    run = _latest_run()
    if not run:
        return {'run': None, 'items': []}

    # 每个岗位只取最新一次评估；不按 run 过滤，未处理的旧岗位不会因为
    # 新 run 出现而从面板消失。
    where = ['l.rn = 1', '(l.pass_flag = 1 OR l.needs_manual = 1)']
    if filter == 'todo':
        where.append('a.id IS NULL')
        # 默认只看在架：失效岗位（平台标下线 / 超阈值没再观测到）收进开关里。
        # dwd_job 没有这行时按「未知」处理照常显示，避免数据缺口被误当失效。
        if not include_expired:
            where.append('(j.platform IS NULL OR (%s))' % ACTIVE_JOB_SQL.format(alias='j'))
    elif filter == 'handled':
        # 已处理只留在队列中的（待投递/待打招呼）和失败的；完成/忽略的看历史。
        # 这里不过滤失效：已确认/已投递的岗位即使下线也要留在队列里收尾（问题记录 98）。
        where.append("a.status IN ('待投递', '待打招呼', '失败')")

    rows = query("""
        WITH latest AS (
          SELECT e.*,
                 ROW_NUMBER() OVER (
                   PARTITION BY e.platform, e.job_key
                   ORDER BY e.created_at DESC, e.id DESC
                 ) AS rn
          FROM ads_job_eval e
        )
        SELECT l.*, a.id AS application_id, a.status AS application_status,
               a.greeting_text, a.applied_at, a.error_msg,
               CASE WHEN j.platform IS NULL THEN NULL
                    WHEN %s THEN 1 ELSE 0 END AS is_active,
               DATEDIFF(CURDATE(), j.last_seen_date) AS stale_days,
               j.last_seen_date
        FROM latest l
        LEFT JOIN ads_application a
          ON a.platform = l.platform AND a.job_key = l.job_key
        LEFT JOIN dwd_job j
          ON j.platform = l.platform AND j.job_key = l.job_key
        WHERE %s
        ORDER BY l.pass_flag DESC, l.needs_manual ASC, l.score DESC, l.created_at DESC
    """ % (ACTIVE_JOB_SQL.format(alias='j'), ' AND '.join(where)))
    return {'run': _serialize(run), 'items': [_serialize(r) for r in rows]}


@app.post('/api/jobs/{platform}/{job_key}/confirm')
def confirm(platform: str, job_key: str, body: ConfirmBody):
    row = _latest_eval(platform, job_key)
    if not row:
        raise HTTPException(status_code=404, detail='没有该岗位的评估结果')
    if not (row['pass_flag'] == 1 or row['needs_manual'] == 1):
        raise HTTPException(status_code=400, detail='该岗位未通过筛选')
    greeting = build_greeting(row) if row['platform'] == 'boss' else None
    status = '待打招呼' if row['platform'] == 'boss' else '待投递'
    app_row = _write_application(row, status, body.note, greeting)
    auto_apply = enqueue_apply(row['platform'], app_row['id'])
    return {
        'application': _serialize(app_row),
        'greeting': greeting,
        'need_greeting': row['platform'] == 'boss',
        'auto_apply': auto_apply,
    }


@app.post('/api/jobs/{platform}/{job_key}/skip')
def skip(platform: str, job_key: str, body: ConfirmBody):
    row = _latest_eval(platform, job_key)
    if not row:
        raise HTTPException(status_code=404, detail='没有该岗位的评估结果')
    app_row = _write_application(row, '已忽略', body.note, None)
    return {'application': _serialize(app_row)}


@app.get('/api/applications')
def applications(status: str | None = None):
    sql = 'SELECT * FROM ads_application'
    params = ()
    if status:
        sql += ' WHERE status = %s'
        params = (status,)
    sql += ' ORDER BY updated_at DESC, id DESC'
    return [_serialize(r) for r in query(sql, params)]


@app.post('/api/applications/{app_id}/applied')
def mark_applied(app_id: int):
    with connect() as conn:
        with conn.cursor() as cur:
            affected = cur.execute(
                "UPDATE ads_application SET status = '已投递', applied_at = NOW(), "
                "last_action_at = NOW() WHERE id = %s",
                (app_id,),
            )
        conn.commit()
    if not affected:
        raise HTTPException(status_code=404, detail='投递记录不存在')
    return {'ok': True}


@app.post('/api/applications/{app_id}/greeted')
def mark_greeted(app_id: int):
    with connect() as conn:
        with conn.cursor() as cur:
            affected = cur.execute(
                "UPDATE ads_application SET status = '已打招呼', applied_at = NOW(), "
                "last_action_at = NOW() WHERE id = %s",
                (app_id,),
            )
        conn.commit()
    if not affected:
        raise HTTPException(status_code=404, detail='打招呼记录不存在')
    return {'ok': True}


@app.post('/api/applications/{app_id}/failed')
def mark_failed(app_id: int, body: FailBody):
    with connect() as conn:
        with conn.cursor() as cur:
            affected = cur.execute(
                "UPDATE ads_application SET status = '失败', error_msg = %s, "
                "last_action_at = NOW() WHERE id = %s",
                (body.error_msg or '未知错误', app_id),
            )
        conn.commit()
    if not affected:
        raise HTTPException(status_code=404, detail='投递记录不存在')
    return {'ok': True}


@app.post('/api/applications/{app_id}/revoke')
def revoke(app_id: int):
    """撤销已确认但还没实际执行的任务，回到已忽略（可再重试）。"""
    affected = execute(
        "UPDATE ads_application SET status = '已忽略', error_msg = NULL, "
        "last_action_at = NOW() WHERE id = %s "
        "AND status IN ('待投递', '待打招呼', '失败')",
        (app_id,),
    )
    if not affected:
        raise HTTPException(status_code=400, detail='只有待处理或失败的记录可以撤销')
    return {'ok': True}


@app.post('/api/applications/{app_id}/apply')
def apply_pending(app_id: int):
    """把已确认但还停在待投递/待打招呼的记录重新加入队列。"""
    rows = query("""
        SELECT platform FROM ads_application
        WHERE id = %s AND status IN ('待投递', '待打招呼')
    """, (app_id,))
    if not rows:
        raise HTTPException(status_code=400, detail='只有待投递/待打招呼的记录可以投递')
    return {'ok': True, 'auto_apply': enqueue_apply(rows[0]['platform'], app_id)}


@app.post('/api/applications/{app_id}/retry')
def retry(app_id: int):
    rows = query('SELECT platform FROM ads_application WHERE id = %s', (app_id,))
    if not rows:
        raise HTTPException(status_code=404, detail='投递记录不存在')
    status = '待打招呼' if rows[0]['platform'] == 'boss' else '待投递'
    affected = execute(
        "UPDATE ads_application SET status = %s, error_msg = NULL, "
        "last_action_at = NOW() WHERE id = %s AND status IN ('失败', '已忽略')",
        (status, app_id),
    )
    if not affected:
        raise HTTPException(status_code=400, detail='只有失败或已忽略的记录可以重试')
    auto_apply = enqueue_apply(rows[0]['platform'], app_id)
    return {'ok': True, 'auto_apply': auto_apply}
