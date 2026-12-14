# -*- coding: utf-8 -*-
"""岗位方向定义（唯一来源）。

采集关键词、标题判定、JD 兜底、处置方式（自动 / 转人工 / 拒绝）全部从这里取。
改方向只改这个文件，不要在 run_daily / run_ads_eval 里另写词表。

族的划分依据是「工作实质」，不是「叫法」：
  数仓开发族：写 SQL、做 ETL、搭数仓、维护数据链路 —— 名字有 11 种，活是一种
  数据治理族：定标准、查质量、写文档、管流程
  数据分析族：面向业务出结论
  数据架构族：偏设计与组件选型，实习岗极少
"""

# 族 -> 优先级：1 主攻，2 次选，3 观察（观察族一律转人工）
FAMILY_PRIORITY = {
    '数仓开发': 1,
    '数据治理': 3,
    '数据分析': 3,
    '数据架构': 3,
}

# 族 -> 处置：auto 自动通过 / manual 转人工 / reject 直接拒
# 分析族设 reject：目标明确不做数据分析，转人工只会制造噪音（实测 81 条）
FAMILY_MODE = {
    '数仓开发': 'auto',
    '数据治理': 'manual',
    '数据分析': 'reject',
    '数据架构': 'manual',
}

# 每个标签：所属族、采集关键词、标题词、JD 兜底词
# 采集关键词与标题词分开：搜索按名字搜，投递按族投，两者不必相同
DIRECTIONS = {
    # ---------------- 数仓开发族 ----------------
    '数据仓库': dict(
        family='数仓开发',
        crawl_keywords=('数据仓库', '数仓开发', '数据仓库开发'),
        title_patterns=('数仓', '数据仓库', '离线数仓', '实时数仓'),
        jd_patterns=('数仓', '数据仓库建设', '数据建模', '离线数仓', '实时数仓'),
    ),
    '湖仓': dict(
        family='数仓开发',
        crawl_keywords=('湖仓', '数据湖'),
        title_patterns=('湖仓', '数据湖'),
        jd_patterns=('湖仓', '数据湖', 'Iceberg', 'Hudi', 'Paimon'),
    ),
    'ETL': dict(
        family='数仓开发',
        crawl_keywords=('ETL', 'ETL开发'),
        title_patterns=('ETL',),
        jd_patterns=('ETL', '数据清洗', '数据转换'),
    ),
    '数据工程': dict(
        family='数仓开发',
        crawl_keywords=('数据工程',),
        title_patterns=('数据工程',),
        jd_patterns=('数据工程', '数据管道', '数据仓库建设'),
    ),
    '数据平台': dict(
        family='数仓开发',
        crawl_keywords=('数据平台', '数据中台'),
        title_patterns=('数据平台', '数据中台'),
        jd_patterns=('数据平台', '数据中台', '数据服务'),
    ),
    '数据集成': dict(
        family='数仓开发',
        crawl_keywords=('数据集成', '数据同步'),
        title_patterns=('数据集成', '数据同步'),
        jd_patterns=('数据集成', '数据同步', 'CDC'),
    ),
    '数据应用': dict(
        family='数仓开发',
        crawl_keywords=('数据应用开发', '数据应用'),
        title_patterns=('数据应用',),
        jd_patterns=('数据应用',),
    ),
    '数据研发': dict(
        family='数仓开发',
        crawl_keywords=('数据研发',),
        title_patterns=('数据研发',),
        jd_patterns=('数据研发',),
    ),
    'BI开发': dict(
        family='数仓开发',
        crawl_keywords=('BI开发', '报表开发'),
        title_patterns=('BI开发', '报表开发'),
        jd_patterns=('报表开发', '看板开发'),
    ),
    # 泛化标签放最后：标题写「大数据开发」时也会命中「数据开发」，统一归到这里
    '数据开发': dict(
        family='数仓开发',
        crawl_keywords=('数据开发', '大数据开发'),
        title_patterns=('数据开发', '大数据开发'),
        jd_patterns=('数据开发', '数据管道'),
    ),
    # ---------------- 治理族 ----------------
    '数据治理': dict(
        family='数据治理',
        crawl_keywords=('数据治理', '数据质量', '元数据'),
        title_patterns=('数据治理',),
        jd_patterns=('数据治理', '数据质量', '元数据', '数据标准', '数据资产'),
    ),
    # ---------------- 分析族 ----------------
    '数据分析': dict(
        family='数据分析',
        crawl_keywords=('数据分析', '商业分析', '数据科学'),
        title_patterns=('数据分析', '分析师', '数据科学', '商业分析',
                        '数据处理', '数据实习生', 'BI', '报表'),
        jd_patterns=(),
    ),
    # ---------------- 架构族 ----------------
    '大数据架构': dict(
        family='数据架构',
        crawl_keywords=('大数据架构', '数据架构'),
        title_patterns=('大数据架构', '数据架构'),
        jd_patterns=('数据架构', '架构设计'),
    ),
}

# 匹配顺序：具体在前，泛化在后。
# 否则「数据开发（数仓方向）」会先命中「数据开发」，丢掉更具体的数仓标签。
TAG_ORDER = (
    '数据仓库', '湖仓', 'ETL', '数据工程', '数据平台', '数据集成',
    '数据应用', '数据研发', 'BI开发', '数据治理', '数据分析', '大数据架构',
    '数据开发',
)


def _build_patterns(field):
    """按 TAG_ORDER 展开词表，并生成「词 -> 标签」映射（先出现者优先）。"""
    patterns = []
    word_to_tag = {}
    for tag in TAG_ORDER:
        for word in DIRECTIONS[tag][field]:
            if word in word_to_tag:
                continue
            word_to_tag[word] = tag
            patterns.append(word)
    return tuple(patterns), word_to_tag


TITLE_PATTERNS, WORD_TO_TAG = _build_patterns('title_patterns')
JD_PATTERNS, JD_WORD_TO_TAG = _build_patterns('jd_patterns')


def family_of(tag):
    return DIRECTIONS.get(tag, {}).get('family')


def priority_of(tag):
    return FAMILY_PRIORITY.get(family_of(tag), 3)


def mode_of(tag):
    """auto 自动通过 / manual 转人工；未知标签按 reject 处理。"""
    family = family_of(tag)
    if family is None:
        return 'reject'
    return FAMILY_MODE.get(family, 'manual')


def crawl_keywords(max_priority=2):
    """按优先级取采集关键词，去重且保持顺序。

    P3 扩采集时用它替换 run_daily.py 里的硬编码列表：
      max_priority=1 只采主攻族，=2 含次选，=3 全采
    """
    words = []
    for tag in TAG_ORDER:
        if priority_of(tag) > max_priority:
            continue
        for word in DIRECTIONS[tag]['crawl_keywords']:
            if word not in words:
                words.append(word)
    return tuple(words)
