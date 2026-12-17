# -*- coding: utf-8 -*-
"""注释一致性自检：库里每张表/每一列的注释都必须与 schema.sql 一致。

为什么要这个检查：迁移只改结构、忘了同步 COMMENT 时，库里会留着旧口径
（例如 dim_city 的表注释还写着「额外成本」、详情表还写着「一行=一个岗位」），
用 SHOW CREATE TABLE 看结构的人会被误导，而代码和文档看起来都是对的。

用法：
    python scripts/check_comments.py        # 有差异退出码 1
"""

import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from common.db import query  # noqa: E402

SCHEMA = ROOT / 'sql' / 'schema.sql'


def parse_schema():
    """返回 {(表, 列或 __table__): 注释}。"""
    src = SCHEMA.read_text(encoding='utf-8')
    want = {}
    blocks = re.findall(
        r'CREATE TABLE IF NOT EXISTS (\w+) \((.*?)\n\) ENGINE=[^;]*?COMMENT=\'([^\']*)\'',
        src, re.S)
    for table, body, table_comment in blocks:
        want[(table, '__table__')] = table_comment
        for m in re.finditer(r"^\s*`?(\w+)`?\s+[^\n]*?COMMENT '([^']*)'", body, re.M):
            want[(table, m.group(1))] = m.group(2)
    return want


def main():
    want = parse_schema()
    actual = {}
    for row in query("""
            SELECT table_name AS t, column_name AS c, column_comment AS cm
            FROM information_schema.columns WHERE table_schema = DATABASE()"""):
        actual[(row['t'], row['c'])] = row['cm']
    for row in query("""
            SELECT table_name AS t, table_comment AS cm
            FROM information_schema.tables WHERE table_schema = DATABASE()"""):
        actual[(row['t'], '__table__')] = row['cm']

    diffs = []
    for key, comment in sorted(want.items()):
        if key not in actual:
            continue
        if actual[key] != comment:
            diffs.append((key, actual[key], comment))

    if not diffs:
        print('注释一致性检查通过：%d 个表/列注释与 schema.sql 一致' % len(want))
        return 0

    print('注释不一致 %d 处（库 → schema.sql）：' % len(diffs))
    for (table, column), current, expected in diffs:
        name = table if column == '__table__' else '%s.%s' % (table, column)
        print('\n[%s]\n  库: %s\n  文: %s' % (name, current, expected))
    print('\n修法：写一个只改注释的迁移（ALTER TABLE … MODIFY COLUMN … COMMENT），'
          '并同步 schema.sql。')
    return 1


if __name__ == '__main__':
    sys.exit(main())
