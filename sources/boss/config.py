# -*- coding: utf-8 -*-
"""BOSS 浏览器与城市配置。"""

import json
import os

from DrissionPage import ChromiumOptions

from sources.browser_finder import find_chrome_browser

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
CITY_DATA_PATH = os.path.join(ROOT, 'configs', 'weizhi.json')

# 直接复用 boss-crawler 已经登录的浏览器 profile，避免重新扫码。
USER_DATA_DIR = os.getenv(
    'BOSS_USER_DATA_DIR',
    r'D:\projects\boss-crawler\assets\chrome_user_data',
)
os.makedirs(USER_DATA_DIR, exist_ok=True)

co = ChromiumOptions()
_browser = find_chrome_browser()
if _browser:
    co.set_browser_path(_browser)
co.no_imgs(False)
co.set_argument('--user-data-dir', USER_DATA_DIR)
co.set_argument('--disable-blink-features=AutomationControlled')
# 固定调试端口：面板/采集/投递都接同一个浏览器，共用一份登录 cookie
co.set_local_port(9222)

# 列表/详情都在等真实接口响应（listen.wait），固定 sleep 只是防封保险。
# 原来 1.5 / 3.0 秒是无条件等待，页面对了也要等满，占了大半耗时。
SLEEP_PAGE = 0.5
SLEEP_DETAIL = 0.8
# 大量请求后 BOSS 会踢登录态；等太久通常也等不到扫码，快速失败更利于暴露问题
LOGIN_TIMEOUT = 60


def resolve_city(name):
    """城市名 → BOSS city code；认不出来返回 None。"""
    name = (name or '').strip()
    if not name or name in ('全国', '不限', '100010000'):
        return '100010000'
    if name.isdigit():
        return name

    try:
        with open(CITY_DATA_PATH, encoding='utf-8') as f:
            data = json.load(f)
    except (OSError, json.JSONDecodeError):
        return None

    zp = data.get('zpData', {})
    cities = list(zp.get('hotCitySites', []))
    for group in zp.get('siteGroup', []):
        cities.extend(group.get('cityList', []))

    for city in cities:
        if city.get('name') == name:
            return str(city.get('code'))
    for city in cities:
        if name in (city.get('name') or ''):
            return str(city.get('code'))
    return None
