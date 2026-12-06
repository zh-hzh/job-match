# -*- coding: utf-8 -*-
"""实习僧自动投递：读 ads_application 的待投递记录，打开详情页点“投个简历”。

实习僧不需要打招呼，点击“投个简历”后按页面弹窗选择默认简历并确认。
页面改版时只改下面的选择器常量。
"""

from __future__ import annotations

import os
import random
import time
from datetime import datetime
from pathlib import Path

from DrissionPage import ChromiumOptions, WebPage

from common.config import ROOT
from common.db import query
from common.notify import notify
from sources.browser_finder import find_chrome_browser
from . import selectors as S

USER_DATA_DIR = os.getenv(
    'SHIXISENG_USER_DATA_DIR',
    os.path.join(ROOT, 'data', 'browser', 'shixiseng_user_data'),
)
DEBUG_DIR = os.path.join(ROOT, 'data', 'apply_debug')
LOGIN_TIMEOUT = int(os.getenv('SHIXISENG_LOGIN_TIMEOUT', '180'))
PAGE_WAIT = 2.0
APPLY_DELAY = 8.0

APPLY_BUTTONS = (
    # 正文区的按钮最稳定；顶部悬浮按钮在页面未加载完时点击容易落空
    'css:.resume_content .resume_apply',
    'css:.resume_apply',
    'css:.btn-box.resume_apply',
    'text:投个简历',
    'text:立即投递',
)
DELIVER_DIALOG = 'css:.deliver-dialog-box'
DIALOG_SELECTORS = (
    'css:.el-dialog',
    'css:.el-message-box',
    'css:.modal',
    'css:[role=dialog]',
)
CONFIRM_TEXTS = (
    '确认投递', '确定投递', '立即投递', '投递简历', '确认申请',
    '确认', '确定', '提交', '投递',
)
SUCCESS_MARKERS = (
    '投递成功', '已投递', '已申请', '简历已投递', '投递已发送', '已发送简历',
)
QR_EXPIRED_MARKERS = (
    '二维码已失效', '二维码失效', '二维码已过期', '二维码过期',
    '点击刷新', '刷新二维码',
)
LOGIN_SELECTORS = ('css:.logined', 'css:.header .logined')
FORM_DEFAULTS = {
    '到岗时间': '1周内',
    '实习时长': '3个月以内',
    '每周出勤': '5天',
}


def make_page():
    os.makedirs(USER_DATA_DIR, exist_ok=True)
    co = ChromiumOptions()
    browser = find_chrome_browser()
    if browser:
        co.set_browser_path(browser)
    co.no_imgs(False)
    co.set_argument('--user-data-dir', USER_DATA_DIR)
    co.set_argument('--disable-blink-features=AutomationControlled')
    co.set_argument('--start-maximized')
    try:
        co.set_local_port(9223)
    except Exception:
        pass
    return WebPage(chromium_options=co)


def body_text(page):
    try:
        return page.ele('tag:body', timeout=1).text or ''
    except Exception:
        return ''


def is_logged_in(page):
    for sel in LOGIN_SELECTORS:
        try:
            if page.ele(sel, timeout=1):
                return True
        except Exception:
            pass
    try:
        if page.ele('css:.login', timeout=1):
            return False
    except Exception:
        pass
    return '登录/注册' not in body_text(page)


def ensure_login(page, timeout=LOGIN_TIMEOUT):
    page.get('https://www.shixiseng.com/')
    time.sleep(PAGE_WAIT)
    if is_logged_in(page):
        return True
    print('  [!] 未登录实习僧，请在打开的浏览器中扫码登录（最长等 %d 秒）' % timeout)
    notify('需要登录实习僧', '请扫码登录，登录后 worker 会自动继续')
    start = time.time()
    while time.time() - start < timeout:
        time.sleep(3)
        if is_logged_in(page):
            print('  [OK] 登录成功')
            return True
        refresh_qr(page)
    return False


def refresh_qr(page):
    """登录二维码过期时自动点“刷新”，避免刚扫就提示失效。"""
    text = body_text(page)
    if not any(marker in text for marker in QR_EXPIRED_MARKERS):
        return False
    for sel in ('text:刷新', 'text:点击刷新', 'text:刷新二维码', 'text:重新获取'):
        try:
            ele = page.ele(sel, timeout=0.5)
            if ele and _visible(ele):
                ele.click()
                time.sleep(0.5)
                return True
        except Exception:
            pass
    return False


def find_apply_button(page):
    for sel in APPLY_BUTTONS:
        try:
            ele = page.ele(sel, timeout=2)
            if ele:
                return ele
        except Exception:
            pass
    return None


def _visible(ele):
    try:
        size = ele.rect.size
        return bool(size and size[0] > 0 and size[1] > 0)
    except Exception:
        return False


def dialog_info(page):
    result = []
    for sel in DIALOG_SELECTORS:
        try:
            for ele in page.eles(sel, timeout=1):
                if not _visible(ele):
                    continue
                text = (ele.text or '').strip()
                if text:
                    result.append((sel, text, ele))
        except Exception:
            pass
    return result


def wait_deliver_dialog(page, timeout=6.0):
    """点击“投个简历”后等投递弹窗真正可见，避免抢在弹窗渲染前判断。"""
    end = time.time() + timeout
    while time.time() < end:
        try:
            box = page.ele(DELIVER_DIALOG, timeout=0.5)
            if box and _visible(box):
                return True
        except Exception:
            pass
        time.sleep(0.4)
    return False


def input_value(page, ele):
    if not ele:
        return ''
    try:
        return (page.run_js('return arguments[0].value', ele) or '').strip()
    except Exception:
        return ''


def pick_resume(page):
    """弹窗默认会选中一份简历；若都没选中就点第一份，避免确认按钮不可用。"""
    try:
        if page.ele('css:.user-resume .right-item__img img[src*="radio-choosed"]', timeout=1):
            return True
        for img in page.eles('css:.user-resume .right-item__img img', timeout=1):
            if 'radio-choose' in (img.attr('src') or ''):
                img.click()
                time.sleep(0.3)
                return True
    except Exception:
        pass
    return True


def fill_delivery_form(page):
    """实习僧投递弹窗的到岗时间/实习时长/每周出勤通常已预填，只有空值时才补默认值。"""
    items = page.eles('css:.complete-info__item', timeout=2)
    for item in items:
        try:
            title_ele = item.ele('css:.complete-info__item-title', timeout=1)
            title = (title_ele.text or '').strip().rstrip('：:') if title_ele else ''
            if not title:
                continue
            desired = FORM_DEFAULTS.get(title)
            if not desired:
                continue
            inner = item.ele('css:.el-input__inner', timeout=1)
            if input_value(page, inner):
                continue
            select_box = item.ele('css:.el-select', timeout=1)
            if not select_box:
                continue
            select_box.click()
            time.sleep(0.5)
            dropdown = None
            for dd in item.eles('css:.el-select-dropdown', timeout=2):
                try:
                    if _visible(dd):
                        dropdown = dd
                        break
                except Exception:
                    pass
            if not dropdown:
                print('    [警告] 下拉框没有打开：%s' % title)
                continue
            option = dropdown.ele(
                'xpath:.//li[contains(@class,"el-select-dropdown__item") and '
                'contains(normalize-space(.), "%s")]' % desired, timeout=2)
            if not option:
                print('    [警告] 找不到选项：%s = %s' % (title, desired))
                continue
            try:
                option.click()
            except Exception:
                try:
                    option.click(by_js=True)
                except Exception:
                    pass
            time.sleep(0.3)
            value = input_value(page, inner)
            if value:
                print('    补充信息：%s = %s' % (title, value))
            else:
                print('    [警告] 选项未生效：%s = %s' % (title, desired))
        except Exception as exc:
            print('    [警告] 补充信息设置失败：%s' % exc)
    return True


def click_confirm(page, dialogs):
    button_selectors = (
        'css:.common-deliver__footer .btn',
        'css:.deliver-dialog-box .btn',
        'css:.el-dialog__footer .el-button--primary',
        'css:.el-message-box__btns .el-button--primary',
        'css:.el-dialog__footer button',
        'css:.el-message-box__btns button',
        'tag:button',
    )
    containers = [dialog for _sel, _text, dialog in dialogs]
    # 弹窗结构异常时兜底在整页找“确认投递”
    containers.append(page)
    for container in containers:
        for selector in button_selectors:
            if container is page and selector == 'tag:button':
                continue
            try:
                for btn in container.eles(selector, timeout=1):
                    if not _visible(btn):
                        continue
                    label = (btn.text or '').strip()
                    if '取消' in label or '关闭' in label:
                        continue
                    if any(word in label for word in CONFIRM_TEXTS):
                        btn.click()
                        return label
            except Exception:
                pass
    return None


def _applied_now(page):
    """页面出现成功文案，或投递按钮已变成“已投递/已申请”。"""
    if any(marker in body_text(page) for marker in SUCCESS_MARKERS):
        return True
    btn = find_apply_button(page)
    if btn:
        label = (btn.text or '').strip()
        if any(word in label for word in ('已投递', '已申请', '继续沟通')):
            return True
    return False


def wait_applied(page, timeout=12.0):
    """确认后轮询结果；弹窗 3 秒还没关就补点一次确认，成功返回 True。"""
    start = time.time()
    retried = False
    while time.time() - start < timeout:
        time.sleep(1)
        if _applied_now(page):
            return True
        if not retried and time.time() - start >= 3:
            dialogs = dialog_info(page)
            if dialogs:
                # 第一次点击可能落在按钮禁用/动画状态，补点一次
                click_confirm(page, dialogs)
                retried = True
    return False


def save_debug(page, job_key, tag):
    os.makedirs(DEBUG_DIR, exist_ok=True)
    stamp = datetime.now().strftime('%Y%m%d_%H%M%S')
    base = os.path.join(DEBUG_DIR, '%s_%s_%s' % (stamp, job_key, tag))
    try:
        with open(base + '.html', 'w', encoding='utf-8') as f:
            f.write(page.html)
    except Exception:
        pass
    try:
        page.get_screenshot(path=base + '.png', full_page=True)
    except Exception:
        pass
    return base


def pending_applications(limit=3, app_id=None):
    sql = ("SELECT id, job_key, title, company, url FROM ads_application "
           "WHERE platform = 'shixiseng' AND status = '待投递'")
    params = []
    if app_id:
        sql += ' AND id = %s'
        params.append(app_id)
    sql += ' ORDER BY id'
    if limit and not app_id:
        sql += ' LIMIT %s'
        params.append(limit)
    return query(sql, tuple(params))


def mark_application(app_id, status, error=None):
    # 只回写仍在队列中的记录，避免覆盖用户运行期间的撤销/人工修改
    if status == '已投递':
        sql = ("UPDATE ads_application SET status = '已投递', error_msg = NULL, "
               "applied_at = NOW(), last_action_at = NOW() "
               "WHERE id = %s AND status IN ('待投递', '待打招呼')")
        params = (app_id,)
    else:
        sql = ("UPDATE ads_application SET status = %s, error_msg = %s, "
               "last_action_at = NOW() "
               "WHERE id = %s AND status IN ('待投递', '待打招呼')")
        params = (status, error, app_id)
    from common.db import execute
    execute(sql, params)


def apply_one(page, app, dry_run=False):
    url = app.get('url') or 'https://www.shixiseng.com/intern/%s' % app['job_key']
    print('\n  · %s / %s' % (app['title'], app['company']))
    print('    %s' % url)
    page.get(url)
    time.sleep(PAGE_WAIT)

    text = body_text(page)
    if any(marker in text for marker in S.UNAVAILABLE_MARKERS):
        return 'failed', '岗位已失效'
    # 部分岗位“简历要求：中文 英文”，点投递只会弹“请完善中&英文简历后投递”
    if '简历要求' in text and '英文' in text.split('简历要求', 1)[1][:40]:
        return 'failed', '该岗位要求中英文简历，需先完善英文简历'

    btn = find_apply_button(page)
    if not btn:
        if any(marker in text for marker in SUCCESS_MARKERS):
            return 'applied', '页面已显示已投递'
        save_debug(page, app['job_key'], 'no_button')
        return 'failed', '未找到投递按钮'

    if dry_run:
        print('    [dry-run] 投递按钮：%s' % (btn.text or '').strip())
        return 'dry-run', None

    print('    点击：%s' % (btn.text or '').strip())
    opened = False
    for attempt in range(2):
        try:
            btn.click()
        except Exception:
            pass
        if wait_deliver_dialog(page):
            opened = True
            break
        print('    [警告] 第 %d 次点击后弹窗未出现，重试' % (attempt + 1))
        time.sleep(1)

    dialogs = dialog_info(page)
    if dialogs:
        print('    弹窗：%s' % ' | '.join(t.replace('\n', ' ')[:80] for _, t, _ in dialogs))
        if any('登录' in t and ('扫码' in t or '密码' in t) for _, t, _ in dialogs):
            notify('实习僧需要登录', '投递过程中出现登录弹窗，请处理后重试')
            save_debug(page, app['job_key'], 'login_dialog')
            return 'failed', '投递过程中需要登录'
        dialog_text = ' '.join(t for _, t, _ in dialogs)
        if '完善' in dialog_text and '简历' in dialog_text:
            save_debug(page, app['job_key'], 'need_english_resume')
            return 'failed', '该岗位要求完善中英文简历'
        pick_resume(page)
        fill_delivery_form(page)
    elif not opened:
        save_debug(page, app['job_key'], 'no_dialog')
        return 'failed', '点击后没有出现投递弹窗'

    label = click_confirm(page, dialogs)
    if not label:
        save_debug(page, app['job_key'], 'no_confirm')
        return 'failed', '弹窗中没有找到确认按钮'
    print('    确认：%s' % label)

    if wait_applied(page):
        return 'applied', None

    dialogs = dialog_info(page)
    if dialogs:
        save_debug(page, app['job_key'], 'dialog_left')
        return 'failed', '弹窗未关闭：%s' % dialogs[0][1].replace('\n', ' ')[:80]

    save_debug(page, app['job_key'], 'unknown')
    return 'failed', '未检测到投递成功标记'


def run(limit=3, app_id=None, dry_run=False):
    apps = pending_applications(limit, app_id)
    if not apps:
        print('没有待投递的实习僧岗位')
        return

    page = make_page()
    try:
        if not dry_run and not ensure_login(page):
            notify('实习僧投递暂停', '登录超时，未执行投递')
            print('登录超时，退出')
            return

        success = failed = 0
        for index, app in enumerate(apps):
            try:
                result, msg = apply_one(page, app, dry_run=dry_run)
            except Exception as exc:
                print('    [异常] %s' % exc)
                result, msg = 'failed', '执行异常：%s' % exc
            if result == 'applied':
                mark_application(app['id'], '已投递')
                success += 1
                print('    [OK] 已投递')
            elif result == 'failed':
                mark_application(app['id'], '失败', msg)
                failed += 1
                print('    [FAIL] %s' % msg)
            if index < len(apps) - 1:
                delay = APPLY_DELAY + random.uniform(0, 4)
                print('    等待 %.1f 秒' % delay)
                time.sleep(delay)

        if not dry_run:
            notify('实习僧投递完成', '成功 %d，失败 %d' % (success, failed))
    finally:
        try:
            page.quit()
        except Exception:
            pass


def login():
    page = make_page()
    try:
        return ensure_login(page)
    finally:
        try:
            page.quit()
        except Exception:
            pass


def inspect(limit=1, app_id=None, click=False):
    apps = pending_applications(limit, app_id)
    if not apps:
        print('没有待投递的实习僧岗位')
        return
    app = apps[0]
    page = make_page()
    try:
        if not ensure_login(page):
            print('登录超时，退出')
            return
        url = app.get('url') or 'https://www.shixiseng.com/intern/%s' % app['job_key']
        page.get(url)
        time.sleep(PAGE_WAIT)
        print('标题：%s / %s' % (app['title'], app['company']))
        print('地址：%s' % url)
        btn = find_apply_button(page)
        if not btn:
            print('未找到投递按钮')
            save_debug(page, app['job_key'], 'inspect_no_button')
            return
        print('按钮：%s' % (btn.text or '').strip())
        print('HTML：%s' % (btn.html or '')[:500])
        if click:
            print('点击按钮（不点确认）…')
            btn.click()
            time.sleep(2)
            for _sel, text, _ele in dialog_info(page):
                print('弹窗：%s' % text.replace('\n', ' ')[:300])
        save_debug(page, app['job_key'], 'inspect')
        print('调试文件已保存到 %s' % DEBUG_DIR)
    finally:
        try:
            page.quit()
        except Exception:
            pass

