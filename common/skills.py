# -*- coding: utf-8 -*-
"""技能词典：DWD 提取与 ADS 匹配共用，避免规则散落在各个脚本里。

匹配规则：
- 英文别名按词边界匹配（`sql` 不会命中 `mysql`，`hive` 不会命中 `archive`）；
- 中文别名按包含匹配（`数仓` 可命中 `离线数仓`）；
- 同一规范名命中多个别名时只保留一次。
"""

import re

# 规范名 -> 别名列表（英文统一小写）
SKILL_ALIASES = {
    'SQL': ['sql'],
    'MySQL': ['mysql'],
    'PostgreSQL': ['postgresql', 'postgres'],
    'Oracle': ['oracle'],
    'Hive': ['hive'],
    'Hadoop': ['hadoop'],
    'HDFS': ['hdfs'],
    'MapReduce': ['mapreduce'],
    'Spark': ['spark', 'pyspark', 'spark sql', 'spark streaming'],
    'Flink': ['flink'],
    'Kafka': ['kafka'],
    'HBase': ['hbase'],
    'ClickHouse': ['clickhouse'],
    'Doris': ['doris'],
    'Hudi': ['hudi'],
    'Iceberg': ['iceberg'],
    'Databricks': ['databricks'],
    'MaxCompute': ['maxcompute'],
    'DataWorks': ['dataworks'],
    'Python': ['python'],
    'Pandas': ['pandas'],
    'NumPy': ['numpy'],
    'Java': ['java'],
    'Scala': ['scala'],
    'Shell': ['shell'],
    'Linux': ['linux'],
    'ETL': ['etl'],
    'CDC': ['cdc', 'change data capture'],
    '数据建模': ['数据建模', '维度建模', '数仓建模', '星型模型'],
    '数据管道': ['数据管道', '数据链路'],
    'Airflow': ['airflow'],
    'DolphinScheduler': ['dolphinscheduler', 'dolphin scheduler'],
    'Azkaban': ['azkaban'],
    'PowerBI': ['power bi', 'powerbi'],
    'Tableau': ['tableau'],
    'FineBI': ['finebi', '帆软'],
    'Superset': ['superset'],
    'Excel': ['excel'],
    '数据仓库': ['数仓', '数据仓库', '离线数仓', '实时数仓', '湖仓'],
}


def _has_chinese(text):
    return bool(re.search(r'[\u4e00-\u9fff]', text))


def _compile():
    patterns = []
    for canonical, aliases in SKILL_ALIASES.items():
        for alias in aliases:
            if _has_chinese(alias):
                patterns.append((canonical, alias, None))
            else:
                patterns.append((
                    canonical,
                    alias,
                    re.compile(r'(?<![a-z0-9])' + re.escape(alias) + r'(?![a-z0-9])'),
                ))
    return patterns


_PATTERNS = _compile()


def extract_skills(text):
    """从 JD 或任意文本中提取技能规范名，按词典顺序返回去重列表。"""
    if not text:
        return []
    text = str(text)
    lower = text.lower()
    found = []
    for canonical, alias, pattern in _PATTERNS:
        hit = pattern.search(lower) if pattern else (alias in text)
        if hit and canonical not in found:
            found.append(canonical)
    return found
