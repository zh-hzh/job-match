# -*- coding: utf-8 -*-
"""实习僧页面选择器。平台改版时只改这一个文件。

探测日期：2026-10-19。页面是 Nuxt SSR —— 搜索页和详情页的 HTML 里已经带好了
全部内容，不需要登录、不需要开浏览器。
"""

SEARCH_URL = 'https://www.shixiseng.com/interns?keyword={keyword}&city={city}&page={page}'

# 详情链接的正则（搜索页里 http/https、带不带 www 都出现过，只认 id）
DETAIL_LINK_RE = r'/intern/(inn_[A-Za-z0-9]+)'

# 详情页字段。用 CSS 选择器，按顺序取第一个有文本的。
POSITION = ('.new_job_name',)
SALARY = ('.job_money',)
CITY = ('.job_position',)
DEGREE = ('.job_academic',)
WORK_WEEK = ('.job_week',)
WORK_TIME = ('.job_time',)
# 2026-12-04 修正：`.job_good_list` 是平台唯一的标签区，技能/福利/岗位方向混在一起，
# 平台没有类型标记，因此 ODS 只按「标签原文」整体存储，不拆技能和福利。
TAGS = ('.job_good_list',)
DESCRIPTION = ('.job_detail',)
REQUIREMENTS = ('.resume_content',)
COMPANY = ('.com-name',)
COMPANY_INTRO = ('.com_intro',)
COMPANY_TAGS = ('.com-tags',)
# 2026-12-05 新增：公司规模在 Nuxt SSR 数据里，形如 h.scale="2000人以上"
COMPANY_SCALE_RE = r'\.scale="([^"]*)"'
# 2026-12-16 新增：公司行业同样在 Nuxt SSR 数据里，形如 industry="广告\u002F传媒\u002F公关"
COMPANY_INDUSTRY_RE = r'\bindustry="([^"]*)"'

# 2026-12-02 新增：完整工作地点、刷新时间、截止日期
# 详情页「工作地点」形如：天津市/天津市/南开区 格调大厦608
JOB_CITY = ('.job_city',)
# 详情页「刷新时间」形如：2026-08-17 14:39:34 刷新
REFRESH_TIME = ('.job_date',)
# 正文里的「截止日期：2027-08-18」
DEADLINE_RE = r'截止日期[：:]\s*(\d{4}-\d{2}-\d{2})'

# 详情页里出现这些文案 → 岗位已失效
UNAVAILABLE_MARKERS = ('该职位已关闭', '职位已下线', '该职位已失效', '页面不存在')
