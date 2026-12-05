# -*- coding: utf-8 -*-
"""FastAPI 本地复核面板：读最新 ADS 运行，确认/跳过岗位，写投递记录。"""

from __future__ import annotations

from datetime import date, datetime
from decimal import Decimal
from pathlib import Path

from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse
from pydantic import BaseModel

from common.db import connect, execute, query
from config.greeting import build_greeting

BASE_DIR = Path(__file__).resolve().parent
app = FastAPI(title='Job Match ADS Panel')


class ConfirmBody(BaseModel):
    note: str | None = None


class FailBody(BaseModel):
    error_msg: str | None = None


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


def _eval_row(run_id, platform, job_key):
    rows = query("""
        SELECT * FROM ads_job_eval
        WHERE run_id = %s AND platform = %s AND job_key = %s
    """, (run_id, platform, job_key))
    return rows[0] if rows else None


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
    counts = query(
        'SELECT status, COUNT(*) AS c FROM ads_application GROUP BY status'
    )
    return {
        'run': _serialize(run) if run else None,
        'application_counts': {r['status']: int(r['c']) for r in counts},
    }


@app.get('/api/jobs')
def jobs(filter: str = 'todo', run_id: str | None = None):
    run = _latest_run()
    if not run:
        return {'run': None, 'items': []}
    if not run_id:
        run_id = run['run_id']

    where = ['e.run_id = %s', '(e.pass_flag = 1 OR e.needs_manual = 1)']
    params = [run_id]
    if filter == 'todo':
        where.append('a.id IS NULL')
    elif filter == 'handled':
        # 已处理只留在队列中的（待投递/待打招呼）和失败的；完成/忽略的看历史
        where.append("a.status IN ('待投递', '待打招呼', '失败')")

    rows = query("""
        SELECT e.*, a.id AS application_id, a.status AS application_status,
               a.greeting_text, a.applied_at, a.error_msg
        FROM ads_job_eval e
        LEFT JOIN ads_application a
          ON a.platform = e.platform AND a.job_key = e.job_key
        WHERE %s
        ORDER BY e.pass_flag DESC, e.needs_manual ASC, e.rank_no ASC, e.score DESC
    """ % ' AND '.join(where), tuple(params))
    return {'run': _serialize(run), 'items': [_serialize(r) for r in rows]}


@app.post('/api/jobs/{platform}/{job_key}/confirm')
def confirm(platform: str, job_key: str, body: ConfirmBody):
    run = _latest_run()
    if not run:
        raise HTTPException(status_code=404, detail='没有评估结果')
    row = _eval_row(run['run_id'], platform, job_key)
    if not row:
        raise HTTPException(status_code=404, detail='最新评估中没有该岗位')
    if not (row['pass_flag'] == 1 or row['needs_manual'] == 1):
        raise HTTPException(status_code=400, detail='该岗位未通过筛选')
    greeting = build_greeting(row) if row['platform'] == 'boss' else None
    status = '待打招呼' if row['platform'] == 'boss' else '待投递'
    app_row = _write_application(row, status, body.note, greeting)
    return {
        'application': _serialize(app_row),
        'greeting': greeting,
        'need_greeting': row['platform'] == 'boss',
    }


@app.post('/api/jobs/{platform}/{job_key}/skip')
def skip(platform: str, job_key: str, body: ConfirmBody):
    run = _latest_run()
    if not run:
        raise HTTPException(status_code=404, detail='没有评估结果')
    row = _eval_row(run['run_id'], platform, job_key)
    if not row:
        raise HTTPException(status_code=404, detail='最新评估中没有该岗位')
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
    return {'ok': True}
