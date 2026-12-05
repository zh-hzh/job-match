# -*- coding: utf-8 -*-
"""实习僧自动投递入口。

用法：
  python -m process.run_shixiseng_apply --login
  python -m process.run_shixiseng_apply --inspect
  python -m process.run_shixiseng_apply --dry-run --limit 1
  python -m process.run_shixiseng_apply --limit 3
"""

import argparse

from sources.shixiseng.apply import inspect, login, run


def main(argv=None):
    parser = argparse.ArgumentParser(description='实习僧自动投递 worker')
    parser.add_argument('--limit', type=int, default=3, help='本次最多投递多少条，默认 3')
    parser.add_argument('--id', type=int, help='只处理指定 ads_application.id')
    parser.add_argument('--dry-run', action='store_true', help='只打开页面找按钮，不点击')
    parser.add_argument('--login', action='store_true', help='打开浏览器等待扫码登录')
    parser.add_argument('--inspect', action='store_true', help='检查第一条待投递岗位的按钮和页面')
    parser.add_argument('--click', action='store_true', help='inspect 时点击按钮，但不点确认')
    args = parser.parse_args(argv)

    if args.login:
        ok = login()
        print('登录成功' if ok else '登录超时')
        return
    if args.inspect:
        inspect(args.limit, args.id, click=args.click)
        return
    run(args.limit, args.id, dry_run=args.dry_run)


if __name__ == '__main__':
    main()
