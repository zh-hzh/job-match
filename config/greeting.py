# -*- coding: utf-8 -*-
"""投递招呼语模板。"""

import re

GREETING_TEMPLATE = (
    "您好，我是2028届本科毕业生，某大学数据相关专业专业，"
    "关注到贵司在{city}招聘的「{title}」实习岗位。"
    "我熟悉 {skills} 等数据开发技能，2027年1月起可实习，寒假可全职 5 天/周。"
    "方便的话想进一步沟通，简历我可以发您，谢谢！"
)

# 岗位标题末尾的平台编号，如 数据仓库开发实习(A188763)
TITLE_CODE_RE = re.compile(r'\s*[（(]\s*[A-Za-z]{1,4}\d{2,}\s*[)）]\s*$')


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
    return GREETING_TEMPLATE.format(city=city, title=title, skills=skills)
