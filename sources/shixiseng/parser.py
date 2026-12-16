# -*- coding: utf-8 -*-
"""实习僧纯解析函数：HTML → 字段。不碰网络、不碰数据库，便于测试。"""

import json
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


def _clean_address(location_raw):
    """`工作地点：天津市/天津市/南开区 格调大厦608` → 完整地址原文，不拆区县。"""
    return _clean_location(location_raw)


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


def _parse_company_scale(html):
    """从 Nuxt SSR 数据里取公司规模，只认带「人」的值。"""
    for value in re.findall(S.COMPANY_SCALE_RE, html or ''):
        value = value.strip()
        if '人' in value:
            return value
    return ''


_UNICODE_ESC = re.compile(r'\\u([0-9a-fA-F]{4})')


def _unescape(value):
    """Nuxt 数据里的斜杠是 \\u002F 形式，还原成可读文本。"""
    return _UNICODE_ESC.sub(lambda m: chr(int(m.group(1), 16)), value or '')


def _parse_company_industry(html):
    """从 Nuxt SSR 数据里取公司行业原文，如 广告/传媒/公关/展览。"""
    for value in re.findall(S.COMPANY_INDUSTRY_RE, html or ''):
        value = _unescape(value).strip()
        if value:
            return value
    return ''


def _nuxt_prefix(html):
    """页面 Nuxt 数据里岗位对象的变量名。

    webpack 压缩后这个变量名不固定（实测出现过 g / h / i / j），
    所以不能写死 `h.`，要先用唯一的 iname 字段反查当前页面用的是哪个字母。
    """
    m = re.search(r'([A-Za-z_$][\w$]{0,3})\.iname="', html or '')
    return m.group(1) if m else None


def _nuxt_str(html, prefix, key):
    """取 Nuxt 岗位对象里的字符串字段：<prefix>.<key>="..."，已还原 \\uXXXX。"""
    if not prefix:
        return ''
    m = re.search(r'\b%s\.%s="([^"]*)"' % (re.escape(prefix), re.escape(key)), html or '')
    return _unescape(m.group(1)).strip() if m else ''


def _nuxt_num(html, prefix, key):
    """取 Nuxt 岗位对象里的数字字段，返回数字字符串。"""
    if not prefix:
        return None
    m = re.search(r'\b%s\.%s=(-?\d+(?:\.\d+)?)' % (re.escape(prefix), re.escape(key)), html or '')
    return m.group(1) if m else None


def _nuxt_json(html, prefix, key):
    """取 Nuxt 岗位对象里的数组字段，原样保留 JSON 文本。"""
    if not prefix:
        return None
    m = re.search(r'\b%s\.%s=(\[[^\]]*\])' % (re.escape(prefix), re.escape(key)), html or '')
    return _unescape(m.group(1)) if m else None


def _to_int(value):
    if value in (None, ''):
        return None
    try:
        return int(float(value))
    except (TypeError, ValueError):
        return None


def _first_int(text):
    m = re.search(r'(\d+)', text or '')
    return int(m.group(1)) if m else None


def _parse_date(text):
    m = re.search(r'(\d{4}-\d{2}-\d{2})', text or '')
    if not m:
        return None
    try:
        return datetime.strptime(m.group(1), '%Y-%m-%d').date()
    except ValueError:
        return None


def parse_detail(html, job_id):
    """详情页 → ODS 字段 dict。

    列名与页面 Nuxt 数据里的键名保持一致（h.xxx），优先取原文键，
    取不到时退回 DOM 选择器，保证贴源同时不丢字段。
    """
    soup = BeautifulSoup(html or '', 'lxml')
    nux = _nuxt_prefix(html)

    def pick(nuxt_key, dom_selectors):
        return _nuxt_str(html, nux, nuxt_key) or _text(soup, dom_selectors)

    position = pick('iname', S.POSITION)
    company = pick('cname', S.COMPANY)
    city = pick('city', S.CITY)
    address = _clean_address(pick('address', S.JOB_CITY))
    salary_desc = pick('salary_desc', S.SALARY)
    degree = pick('degree', S.DEGREE)

    day = _to_int(_nuxt_num(html, nux, 'day'))
    if day is None:
        day = _first_int(_text(soup, S.WORK_WEEK))
    month = _to_int(_nuxt_num(html, nux, 'month'))
    if month is None:
        month = _first_int(_text(soup, S.WORK_TIME))

    description = _text(soup, S.DESCRIPTION)
    requirements = _text(soup, S.REQUIREMENTS)
    jd = '\n'.join(p for p in (description, requirements) if p)
    jd = jd.replace('投个简历', '').strip()

    attraction = _nuxt_json(html, nux, 'attraction')
    if not attraction:
        tags_el = soup.select_one(S.TAGS[0])
        labels = [
            ' '.join(s.get_text(' ', strip=True).split())
            for s in tags_el.select('span')
        ] if tags_el else []
        labels = [x for x in labels if x]
        attraction = json.dumps(labels, ensure_ascii=False) if labels else None

    refresh = _parse_refresh(_nuxt_str(html, nux, 'refresh')) or \
        _parse_refresh(_text(soup, S.REFRESH_TIME))
    endtime = _parse_date(_nuxt_str(html, nux, 'endtime')) or _parse_deadline(soup)

    row = {
        'job_key': job_id,
        'url': _nuxt_str(html, nux, 'url'),
        'iname': position,
        'cname': company,
        'city': city,
        'address': address,
        'cuuid': _nuxt_str(html, nux, 'cuuid'),
        'company_city': _nuxt_str(html, nux, 'company_city'),
        'lat': _nuxt_num(html, nux, 'lat'),
        'lng': _nuxt_num(html, nux, 'lng'),
        'salary_desc': salary_desc,
        'minsal': _nuxt_str(html, nux, 'minsal'),
        'maxsal': _nuxt_str(html, nux, 'maxsal'),
        'chance': _nuxt_str(html, nux, 'chance'),
        'degree': degree,
        'day': day,
        'month': month,
        'scale': _parse_company_scale(html),
        'stock_status': _nuxt_str(html, nux, 'stock_status'),
        'company_status': _nuxt_str(html, nux, 'company_status'),
        'industry': _parse_company_industry(html),
        'delivered_num': _to_int(_nuxt_num(html, nux, 'delivered_num')),
        'attraction': attraction,
        'info': jd,
        'company_info': _text(soup, S.COMPANY_INTRO),
        'refresh': refresh,
        'endtime': endtime,
        'valid': bool(position and company),
    }
    return row
