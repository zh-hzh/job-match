# -*- coding: utf-8 -*-
"""Windows 桌面通知。"""


def notify(title, message):
    try:
        from winotify import Notification
    except ImportError:
        print('[通知] %s：%s' % (title, message))
        return
    try:
        toast = Notification(
            app_id='Job Match',
            title=str(title)[:60],
            msg=str(message)[:200],
            duration='short',
        )
        toast.show()
    except Exception as exc:
        print('[通知失败] %s：%s（%s）' % (title, message, exc))
