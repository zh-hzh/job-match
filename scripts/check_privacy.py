# -*- coding: utf-8 -*-
"""提交 / 推送前的隐私检查。

用法：
  python scripts/check_privacy.py --staged          # 检查暂存区
  python scripts/check_privacy.py --range origin/main..HEAD   # 检查待推送提交

规则：
  - 内置：Windows 用户绝对路径、邮箱、手机号、身份证号
  - 自定义：项目根目录 .privacy_rules，每行一个词（本地文件，已被 gitignore）
  - 误报可在该行加 privacy-ignore 注释跳过
"""

import argparse
import os
import re
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

BUILTIN_RULES = [
    ('Windows用户路径', re.compile(r'[A-Za-z]:[\\/]Users[\\/][^\\/\s"\']+')),
    ('邮箱', re.compile(r'[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}')),
    ('手机号', re.compile(r'(?<!\d)1[3-9]\d{9}(?!\d)')),
    ('身份证号', re.compile(r'(?<!\d)\d{17}[\dXx](?!\d)')),
]

SKIP_SUFFIX = ('.png', '.jpg', '.jpeg', '.gif', '.webp', '.pdf', '.zip',
               '.xlsx', '.xls', '.csv', '.ico')
IGNORE_MARK = 'privacy-ignore'


def load_custom_rules():
    path = os.path.join(ROOT, '.privacy_rules')
    words = []
    if os.path.exists(path):
        with open(path, encoding='utf-8') as f:
            for line in f:
                word = line.strip()
                if word and not word.startswith('#'):
                    words.append(word)
    return [(w, re.compile(re.escape(w), re.I)) for w in words]


def iter_added_lines(diff_args):
    cmd = ['git', 'diff', '-U0', '--no-color'] + diff_args
    out = subprocess.check_output(cmd, cwd=ROOT).decode('utf-8', 'ignore')
    current = ''
    for line in out.splitlines():
        if line.startswith('+++ b/'):
            current = line[6:]
        elif line.startswith('+') and not line.startswith('+++'):
            yield current, line[1:]


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--staged', action='store_true')
    parser.add_argument('--range')
    args = parser.parse_args()

    if args.staged:
        diff_args = ['--cached']
    elif args.range:
        diff_args = [args.range]
    else:
        diff_args = ['HEAD']

    rules = BUILTIN_RULES + load_custom_rules()
    hits = []
    for path, line in iter_added_lines(diff_args):
        if path.endswith(SKIP_SUFFIX) or IGNORE_MARK in line:
            continue
        for name, regex in rules:
            match = regex.search(line)
            if match:
                hits.append((path, name, line.strip()[:140]))
                break

    if not hits:
        print('隐私检查通过')
        return 0

    print('发现可能的隐私内容，已阻止：')
    for path, name, line in hits:
        print('  [%s] %s: %s' % (name, path, line))
    print('\n确认是误报可在该行加注释 %s；姓名/学校等写进 .privacy_rules，不要提交。'
          % IGNORE_MARK)
    return 1


if __name__ == '__main__':
    sys.exit(main())
