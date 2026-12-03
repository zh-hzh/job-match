# -*- coding: utf-8 -*-
"""实习僧纯解析函数：HTML → 字段。不碰网络、不碰数据库，便于测试。"""

import re
from datetime import datetime

from bs4 import BeautifulSoup

from . import selectors as S


def _text(soup, selectors):
    for sel in selectors:
        el = soup.select_one(sel)
        if el:
            value = ' '.join(el.get_text(' ', strip=True).split())
            if value:
                return value
    return ''


def parse_search_links(html):
    """搜索页 → 去重后的岗位 id 列表（保持页面顺序）。"""
    ids = re.findall(S.DETAIL_LINK_RE, html or '')
    seen = set()
    out = []
    for job_id in ids:
        if job_id not in seen:
            seen.add(job_id)
            out.append(job_id)
    return out


def is_unavailable(html):
    """失效判据只看正文：`<script>` 里的 JS 资源名也可能含「页面不存在」。"""
    soup = BeautifulSoup(html or '', 'lxml')
    for tag in soup(['script', 'style']):
        tag.decompose()
    text = soup.get_text(' ', strip=True)
    return any(marker in text for marker in S.UNAVAILABLE_MARKERS)


def _clean_location(text):
    text = re.sub(r'^工作地点[：:]\s*', '', text or '')
    text = re.sub(r'\s*收起地图\s*$', '', text)
    return text.strip()


def _split_location(location_raw):
    """`天津市/天津市/南开区 格调大厦608` → (area, address)。"""
    address = _clean_location(location_raw)
    if not address:
        return '', ''
    parts = address.split('/')
    if len(parts) >= 3:
        area = parts[2].split(' ')[0]
    else:
        m = re.search(r'([\u4e00-\u9fa5]{2,8}区)', address)
        area = re.sub(r'^.*?市', '', m.group(1)) if m else ''
    return area, address


def _parse_refresh(text):
    m = re.search(r'(\d{4}-\d{2}-\d{2} \d{2}:\d{2}:\d{2})', text or '')
    if not m:
        return None
    try:
        return datetime.strptime(m.group(1), '%Y-%m-%d %H:%M:%S')
    except ValueError:
        return None


def _parse_deadline(soup):
    """截止日期不在 JD 正文里，而在独立的文本节点中。"""
    for text in soup.find_all(string=re.compile(S.DEADLINE_RE)):
        m = re.search(S.DEADLINE_RE, text)
        if not m:
            continue
        try:
            return datetime.strptime(m.group(1), '%Y-%m-%d').date()
        except ValueError:
            pass
    return None


def parse_detail(html, job_id):
    """详情页 → ODS 字段 dict（英文键）。"""
    soup = BeautifulSoup(html or '', 'lxml')

    position = _text(soup, S.POSITION)
    company = _text(soup, S.COMPANY)
    description = _text(soup, S.DESCRIPTION)
    requirements = _text(soup, S.REQUIREMENTS)
    jd = '\n'.join(p for p in (description, requirements) if p)
    jd = jd.replace('投个简历', '').strip()

    city = _text(soup, S.CITY)
    location_raw = _text(soup, S.JOB_CITY)
    area, address = _split_location(location_raw)

    welfare_el = soup.select_one(S.WELFARE[0])
    welfare = ','.join(
        ' '.join(s.get_text(' ', strip=True).split())
        for s in welfare_el.select('span')
    ) if welfare_el else ''

    refresh_raw = _text(soup, S.REFRESH_TIME)
    row = {
        'job_key': job_id,
        'url': 'https://www.shixiseng.com/intern/%s' % job_id,
        'title': position,
        'city_name': city,
        'area': area,
        'address': address,
        'company': company,
        'salary_raw': _text(soup, S.SALARY),
        'days_per_week_raw': _text(soup, S.WORK_WEEK),
        'intern_duration_raw': _text(soup, S.WORK_TIME),
        'degree_raw': _text(soup, S.DEGREE),
        # 平台不提供技能标签，留空；技能只存在于 JD 正文
        'skills_raw': '',
        'welfare_raw': welfare,
        'jd_text': jd,
        'company_info': _text(soup, S.COMPANY_INTRO),
        'refresh_time': _parse_refresh(refresh_raw),
        'deadline': _parse_deadline(soup),
        'valid': bool(position and company),
    }
    return row
