# -*- coding: utf-8 -*-
"""ADS 筛选与评分规则。

规则集中在这里，run_ads_eval.py 只负责执行，不把阈值和权重写死在流程里。
调整规则时递增 RULE_VERSION，便于对比不同批次的结果。
"""

RULE_VERSION = 'ads-v9'

# 薪资底线（元/天）：上海 200，其他城市 100
# 仅作为排序参考，不再作为筛选门槛
SHANGHAI_DAILY_FLOOR = 200
DEFAULT_DAILY_FLOOR = 100

# 技术栈分梯队：核心=能独立干活，熟悉=项目里用过，了解=学过概念
# 评分按梯队加权；招呼语只写核心+熟悉，避免把“了解”说成“熟悉”
PROFILE_SKILL_TIERS = (
    ('核心', ('SQL', '数据仓库')),
    ('熟悉', ('Python', 'ETL', 'MySQL', 'Hive', 'Spark', 'Hadoop', 'HDFS', 'DolphinScheduler')),
    ('了解', ('Flink', 'HBase', 'Kafka', 'Doris', 'Java', 'Superset', 'Pandas', 'NumPy', 'Linux', 'Excel')),
)
PROFILE_SKILLS = tuple(s for _, skills in PROFILE_SKILL_TIERS for s in skills)
# 技能按梯队加权（核心 15、熟悉 8、了解 4），总分封顶 45，是权重最大的一项
SKILL_TIER_SCORES = {'核心': 15, '熟悉': 8, '了解': 4}
GREETING_SKILL_TIERS = ('核心', '熟悉')

# 标题方向：先判强噪声，再看次方向，最后判分析类噪声
# 届别不放在这里：24–27 届需要区分「仅限」和「优先」，单独判断
STRONG_NEGATIVE_TITLE_PATTERNS = (
    '算法', '视觉', '前端', '后端', '测试', '运维', '运营', '销售', '市场',
    '设计', '标注', '产品经理', '产品运营', '产品',
    '硬件', '嵌入式', '实施', '售前', '售后', '客服', '兼职',
)
# 分析类标题词：先看是否属于次方向，不属于才按噪声拒绝
ANALYSIS_TITLE_PATTERNS = ('数据分析', '分析师', '分析')
NEGATIVE_TITLE_PATTERNS = STRONG_NEGATIVE_TITLE_PATTERNS + ANALYSIS_TITLE_PATTERNS

# 次方向：只看标题，命中后转人工确认，不自动投；不做 JD 兜底，避免把采集/评测岗也拉进来
SECONDARY_TITLE_PATTERNS = (
    '数据科学', '数据处理', '商业分析', 'BI', '报表', '数据实习生',
)

# 届别：目标是 2028 届；明确限 24–27 届才排除，写「27届优先/均可/及以后」转人工
GRADUATION_EXCLUDE_PATTERNS = (
    '24届', '25届', '26届', '27届', '2024届', '2025届', '2026届', '2027届',
)
GRADUATION_TARGET_PATTERNS = ('28届', '2028届')
GRADUATION_SOFT_PATTERNS = (
    '优先', '均可', '不限', '也考虑', '欢迎', '及以后', '以后',
)

# 每周可出勤天数上限：超过 5 天意味着每周休息不足 2 天
MAX_DAYS_PER_WEEK = 5

POSITIVE_TITLE_PATTERNS = (
    '数据开发', '大数据开发', '数仓', '数据仓库', 'ETL', '数据工程',
    '数据研发', '数据平台', '数据中台', '数据应用', '数据集成', '数据治理',
    '湖仓', 'BI开发', '报表开发', '大数据架构', '数据架构', '大数据研发',
)

# 标题不明确时，用 JD 里的强方向词做二次判断
POSITIVE_JD_PATTERNS = (
    '数据开发', '大数据开发', '数仓', '数据仓库', '离线数仓', '实时数仓',
    'ETL', '数据工程', '数据研发', '数据平台', '数据集成', '数据治理',
    '湖仓', '数据建模', '数据管道', '数据仓库建设',
)

# 100 分制：技能匹配是决定性因素，其次薪资、城市；公司规模只做小幅加分
COMPANY_SIZE_SCORES = {3: 8, 2: 6, 1: 3, 0: 0}   # 大/中/小/未知
CITY_TIER_SCORES = {1: 12, 2: 7}
MAX_SALARY_SCORE = 15
MAX_SKILL_SCORE = 45
MAX_FRESHNESS_SCORE = 10
MAX_HR_SCORE = 10

# 薪资得分：按日薪上限算，达到底线 8 分，1.2 倍 11 分，1.5 倍及以上 15 分
# 低于底线或薪资未知只影响排序，不影响是否通过
SALARY_SCORE_BANDS = (
    (1.5, 15),
    (1.2, 11),
    (1.0, 8),
)
SALARY_BASE_SCORE = 3

# JD 硬性要求段落：出现在这里的技能/条件会被当作“必须满足”
HARD_SECTION_START = (
    '硬性要求', '必须满足', '任职资格', '任职要求', '岗位要求', '任职条件',
    '要求：', '要求:',
)
HARD_SECTION_END = (
    '软性要求', '加分项', '福利', '工作职责', '岗位职责', '我们希望',
)

# 硬性要求里出现、但自己技能栈没有的关键项 -> 转人工确认，不直接投
HARD_GAP_PATTERNS = (
    'Flink', 'Kafka', 'ClickHouse', 'Doris', 'Java', 'Scala', 'Spring',
    '数据湖', '数湖', '数据中台', '大模型', 'LLM', 'AI 工具', 'AI工具',
)
HARD_EXP_PATTERNS = ('3年以上', '三年以上', '5年以上', '五年以上')

# JD 正文偏向数据治理/运维/知识图谱等，命中多个且没有数仓开发信号时转人工
OFFTARGET_JD_PATTERNS = (
    '数据治理', '数据运维', '数据录入', '数据维护', '数据校对', 'PMS',
    '知识图谱', 'Neo4j', 'Cypher', '元数据管理', '技术文档',
)
OFFTARGET_STRONG_PATTERNS = (
    'ETL', '数仓', '数据仓库', 'Spark', 'Flink', 'Hive', 'Kafka', '离线',
)

# 硬性要求只把“核心/熟悉”算作已覆盖；“了解”的技能不算，避免硬门槛被轻易放过
HARD_COVERED_SKILLS = tuple(
    skill for tier, skills in PROFILE_SKILL_TIERS if tier in ('核心', '熟悉') for skill in skills
) + ('Linux', 'Excel')

# HR 活跃度关键词 -> 得分
HR_ACTIVE_SCORES = (
    (('刚刚', '今日', '在线'), 10),
    (('3日', '本周'), 6),
    (('本月', '2周'), 3),
)
