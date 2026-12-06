# -*- coding: utf-8 -*-
"""投递招呼语模板。

个人信息不写进代码，统一从项目根目录 .env 读取（.env 已被 gitignore）：
  JOB_MATCH_GRAD_YEAR / JOB_MATCH_SCHOOL / JOB_MATCH_MAJOR / JOB_MATCH_AVAILABILITY

写法原则：不写客套话和岗位名，把 HR 最关心的信息放在前面——
可到岗时间、年级、技能匹配；总长度控制在三句话以内。
"""

import os

import common.config  # noqa: F401  确保 .env 已加载


def _env(key):
    return (os.getenv(key) or '').strip()


def profile_intro():
    """如“某某大学数据相关专业2028届本科生”。"""
    year = _env('JOB_MATCH_GRAD_YEAR')
    school = _env('JOB_MATCH_SCHOOL')
    major = _env('JOB_MATCH_MAJOR')
    prefix = (school + major).strip()
    if not prefix:
        return '%s届本科生' % year if year else '本科生'
    return '%s%s届本科生' % (prefix, year) if year else prefix + '本科生'


def availability_text():
    """可实习说明，未配置时为空串。"""
    return _env('JOB_MATCH_AVAILABILITY')


def candidate_skills():
    """本人真实掌握、可以在招呼语里写的技能，绝不使用岗位标签。"""
    raw = _env('JOB_MATCH_SKILLS')
    if not raw:
        return 'SQL、数据仓库'
    parts = [s.strip() for s in raw.replace('，', ',').split(',') if s.strip()]
    return '、'.join(parts[:4]) if parts else 'SQL、数据仓库'


def build_greeting(row):
    """根据岗位行生成招呼语，不做外部调用。"""
    skills = candidate_skills()
    hr = (row.get('hr_name') or '').strip()
    hr_title = (row.get('hr_title') or '').strip()
    # 优先称呼 HR 姓名（如“李先生”）；没有姓名时退回职位（如“招聘经理”）
    hello = ('%s您好' % (hr or hr_title)) if (hr or hr_title) else '您好'
    text = '%s，我是%s。' % (hello, profile_intro())
    avail = availability_text()
    if avail:
        text += avail + '。'
    text += '熟悉 %s，和岗位的数据开发要求比较匹配。' % skills
    text += '方便的话把简历发您看看？'
    return text
