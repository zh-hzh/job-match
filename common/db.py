# -*- coding: utf-8 -*-
"""MySQL 连接与基础操作。"""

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
