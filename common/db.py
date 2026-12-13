# -*- coding: utf-8 -*-
"""MySQL 连接与基础操作。"""

from contextlib import contextmanager

import pymysql

from .config import MYSQL


def connect():
    return pymysql.connect(
        cursorclass=pymysql.cursors.DictCursor,
        autocommit=False,
        **MYSQL,
    )


def execute(sql, params=None):
    """执行单条写语句，返回受影响行数。"""
    with connect() as conn:
        with conn.cursor() as cur:
            affected = cur.execute(sql, params or ())
        conn.commit()
        return affected


def insert_returning_id(sql, params=None):
    """执行 INSERT，返回自增主键。"""
    with connect() as conn:
        with conn.cursor() as cur:
            cur.execute(sql, params or ())
            last_id = cur.lastrowid
        conn.commit()
        return last_id


def query(sql, params=None):
    """执行查询，返回 list[dict]。"""
    with connect() as conn:
        with conn.cursor() as cur:
            cur.execute(sql, params or ())
            return cur.fetchall()


def executemany(sql, seq_params):
    """批量写：共用一个连接和一次提交，比逐行 execute 快一个数量级。"""
    seq_params = list(seq_params)
    if not seq_params:
        return 0
    conn = connect()
    try:
        with conn.cursor() as cur:
            affected = cur.executemany(sql, seq_params)
        conn.commit()
        return affected
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


@contextmanager
def stream_query(sql, params=None):
    """流式查询：结果边读边用，不在内存里堆完整结果集。"""
    conn = connect()
    try:
        cur = conn.cursor(pymysql.cursors.SSDictCursor)
        cur.execute(sql, params or ())
        yield cur
    finally:
        conn.close()
