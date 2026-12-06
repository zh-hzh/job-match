# -*- coding: utf-8 -*-
"""投递招呼语模板。

个人信息不写进代码，统一从项目根目录 .env 读取（.env 已被 gitignore）：
  JOB_MATCH_GRAD_YEAR / JOB_MATCH_SCHOOL / JOB_MATCH_MAJOR / JOB_MATCH_AVAILABILITY
"""

import os
import re

import common.config  # noqa: F401  确保 .env 已加载

# 岗位标题末尾的平台编号，如 数据仓库开发实习(A188763)
TITLE_CODE_RE = re.compile(r'\s*[（(]\s*[A-Za-z]{1,4}\d{2,}\s*[)）]\s*$')


def _env(key):
    return (os.getenv(key) or '').strip()


def profile_intro():
    """如“2028届本科毕业生，某某大学数据相关专业”。"""
    year = _env('JOB_MATCH_GRAD_YEAR')
    school = _env('JOB_MATCH_SCHOOL')
    major = _env('JOB_MATCH_MAJOR')
    parts = ['%s届本科毕业生' % year if year else '本科毕业生']
    if school or major:
        parts.append(school + major)
    return '，'.join(parts)


def availability_text():
    """带前导逗号的可实习说明；未配置时为空串。"""
    text = _env('JOB_MATCH_AVAILABILITY')
    return '，' + text if text else ''


def clean_title(title):
    """去掉岗位标题末尾的括号编号，避免写进招呼语。"""
    title = (title or '').strip()
    return TITLE_CODE_RE.sub('', title).strip() or title


def build_greeting(row):
    """根据岗位行生成招呼语，不做外部调用。"""
    city = row.get('city_name') or '贵司所在地'
    title = clean_title(row.get('title')) or '数据开发实习生'
    raw = row.get('skills_raw') or 'SQL、Python、Hive'
    parts = [s.strip() for s in raw.replace('，', ',').split(',') if s.strip()]
    skills = '、'.join(parts[:3]) if parts else 'SQL、Python、Hive'
    hr = (row.get('hr_name') or '').strip()
    hr_title = (row.get('hr_title') or '').strip()
    # 优先称呼 HR 姓名（如“李先生”）；没有姓名时退回职位（如“招聘经理”）
    hello = ('%s您好' % (hr or hr_title)) if (hr or hr_title) else '您好'
    return ('%s，我是%s，关注到贵司在%s招聘的「%s」实习岗位。'
            '我熟悉 %s 等数据开发技能%s。'
            '方便的话想进一步沟通，简历我可以发您，谢谢！'
            % (hello, profile_intro(), city, title, skills, availability_text()))
