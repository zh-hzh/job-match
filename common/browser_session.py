# -*- coding: utf-8 -*-
"""浏览器 profile 与会话复用。

BOSS / 实习僧各自使用一个固定 profile 和固定调试端口：
- 面板“打开岗位”用同一个 profile 打开链接，登录一次即可；
- 采集和投递 worker 启动时如果发现端口已存在，会直接接入同一个浏览器，
  不再另开实例，所以 cookie 和登录态是同一份。
"""

import os
import subprocess
import urllib.request

from common.config import ROOT
from sources.browser_finder import find_chrome_browser

BOSS_PORT = 9222
SHIXISENG_PORT = 9223
BOSS_PROFILE = os.getenv(
    'BOSS_USER_DATA_DIR',
    r'D:\projects\boss-crawler\assets\chrome_user_data',
)
SHIXISENG_PROFILE = os.getenv(
    'SHIXISENG_USER_DATA_DIR',
    os.path.join(ROOT, 'data', 'browser', 'shixiseng_user_data'),
)


def debug_alive(port):
    """调试端口是否已有浏览器在监听。"""
    try:
        urllib.request.urlopen(
            'http://127.0.0.1:%d/json/version' % port, timeout=0.6)
        return True
    except Exception:
        return False


def open_url(profile_dir, port, url):
    """用指定 profile 打开链接；已有实例时只新开标签页。"""
    os.makedirs(profile_dir, exist_ok=True)
    if debug_alive(port):
        try:
            from DrissionPage import Chromium
            browser = Chromium(addr_or_opts='127.0.0.1:%d' % port)
            tab = browser.new_tab(url)
            # 切到新标签并把窗口带到前台，否则用户会觉得“点了没反应”
            try:
                tab.set.activate()
            except Exception:
                pass
            try:
                tab.set.window.max()
            except Exception:
                pass
            return True
        except Exception:
            pass
    browser_path = find_chrome_browser()
    if not browser_path:
        return False
    subprocess.Popen([
        browser_path,
        '--user-data-dir=%s' % profile_dir,
        '--remote-debugging-port=%d' % port,
        '--disable-blink-features=AutomationControlled',
        '--start-maximized',
        url,
    ])
    return True
