# -*- coding: utf-8 -*-
"""投递招呼语模板。

个人信息不写进代码，统一从项目根目录 .env 读取（.env 已被 gitignore）：
  JOB_MATCH_GRAD_YEAR / JOB_MATCH_SCHOOL / JOB_MATCH_MAJOR / JOB_MATCH_AVAILABILITY

写法原则：不写客套话和岗位名，把 HR 最关心的信息放在前面——
可到岗时间、年级、技能匹配；总长度控制在三句话以内。
招呼语里的技能只写「岗位要求 ∩ 本人技术栈」的交集：
岗位没要求的技能（例如 JD 未提数仓）不主动写，避免夸大。
简历图片会在招呼语后紧接着发送，所以结尾只说明“简历在下面”，
不再反问“方便发您简历看看吗”。
"""

import os

import common.config  # noqa: F401  确保 .env 已加载
from common.skills import extract_skills
from config.ads_rules import GREETING_SKILL_TIERS, PROFILE_SKILL_TIERS

# 招呼语只写“核心”“熟悉”两档；“了解”的技能不写，避免把了解说成熟练
GREETING_SKILLS = tuple(
    skill
    for tier, skills in PROFILE_SKILL_TIERS if tier in GREETING_SKILL_TIERS
    for skill in skills
)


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


def matched_skills(row):
    """岗位要求与本人技术栈的交集，按技术栈梯队顺序返回。

    JD 优先（详情接口抓到了 jd_text），JD 没抓到时退回平台技能标签。
    两边都按 common.skills 的词典归一，保证「数仓」和「数据仓库」能对上。
    """
    job_skills = extract_skills(row.get('jd_text') or '')
    if not job_skills:
        job_skills = extract_skills(row.get('skills_raw') or '')
    if not job_skills:
        return []
    job_set = {s.lower() for s in job_skills}
    return [s for s in GREETING_SKILLS if s.lower() in job_set]


# 复姓按两字取姓，避免把“欧阳”拆成“欧”
COMPOUND_SURNAMES = (
    '欧阳', '司马', '上官', '诸葛', '东方', '皇甫', '尉迟', '公孙',
    '慕容', '司徒', '司空', '夏侯', '令狐', '长孙', '宇文', '南宫',
    '西门', '独孤', '轩辕', '端木', '百里', '东郭', '呼延', '羊舌',
    '微生', '梁丘', '左丘', '东门',
)

# 名字里出现这些词，说明字段里放的是职位而不是人名
TITLE_HINTS = ('经理', '主管', '总监', '老师', 'HR', 'hr', 'HRBP', '招聘', '人事', '校招', '专家')


def _surname(name):
    for surname in COMPOUND_SURNAMES:
        if name.startswith(surname):
            return surname
    return name[:1]


def hr_address(row):
    """HR 称呼：有性别才用“姓+先生/女士”，否则统一“你好”。

    BOSS 上大多数是“王女士/张先生”，直接用；
    全名（如“杨琼炜”）只有平台明确给出性别时才取姓，
    缺性别、只有姓名或只有职位时，都不猜，统一用“你好”。
    """
    name = (row.get('hr_name') or '').strip()
    gender = (row.get('hr_gender') or '').strip().lower()
    if name.endswith(('女士', '先生')):
        return name
    if not name or gender not in ('female', 'male'):
        return ''
    if any(hint in name for hint in TITLE_HINTS):
        return ''
    if name.startswith(('小', '阿')) and len(name) <= 3:
        return ''
    suffix = '女士' if gender == 'female' else '先生'
    if any('\u4e00' <= ch <= '\u9fff' for ch in name):
        if 1 <= len(name) <= 4:
            return _surname(name) + suffix
        return ''
    return name + suffix


def job_direction_text(row):
    """把岗位方向转成招呼语里自然的说法，避免开发岗也写“数据处理”。"""
    tag = (row.get('direction_tag') or '').strip()
    title = (row.get('title') or '').strip()
    mapping = {
        '数据开发': '数据开发',
        '数据工程': '数据工程',
        '数据仓库': '数据仓库开发',
        '数据平台': '数据平台开发',
        '数据研发': '数据研发',
        '数据治理': '数据治理',
        'ETL': ' ETL 开发',
        '数据应用': '数据应用开发',
        'BI开发': ' BI 开发',
        '大数据开发': '大数据开发',
        '大数据架构': '大数据开发',
    }
    if tag in mapping:
        return mapping[tag]
    if tag == '数据分析':
        if '数据科学' in title:
            return '数据分析和建模'
        if '数据处理' in title:
            return '数据处理'
        return '数据分析'
    return '数据处理'


def build_greeting(row):
    """根据岗位行生成招呼语，不做外部调用。"""
    skills = matched_skills(row)[:3]
    direction = job_direction_text(row)
    hello_name = hr_address(row)
    hello = ('%s你好' % hello_name) if hello_name else '你好'
    if skills:
        text = '%s，看到岗位需要%s。' % (hello, '、'.join(skills))
    else:
        text = '%s，看到岗位在招数据相关方向。' % hello
    text += '我是%s。' % profile_intro()
    avail = availability_text()
    if avail:
        text += avail + '。'
    if skills:
        text += '这些技能我平时做%s一直在用，' % direction
    else:
        text += '我有%s相关的学习和实践经历，' % direction
    text += '简历在下面，您有空看看。'
    return text
