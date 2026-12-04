# -*- coding: utf-8 -*-
"""BOSS 纯解析函数：列表 job / 详情 zpData → ODS 字段。"""

import re


def job_key_from_url(url):
    m = re.search(r'/job_detail/([^.]+)\.html', url or '')
    return m.group(1) if m else ''


def tri_state(value):
    """True/False/None → '是'/'否'/''。"""
    return '' if value is None else ('是' if value else '否')


def parse_list_job(job):
    """列表接口的一个 job → ODS 字段。"""
    job_key = job.get('encryptJobId') or ''
    return {
        'job_key': job_key,
        'url': 'https://www.zhipin.com/job_detail/%s.html' % job_key,
        'title': job.get('jobName') or '',
        'city_name': job.get('cityName') or '',
        'area': job.get('areaDistrict') or '',
        'business_area': job.get('businessDistrict') or '',
        'address': '',
        'company': job.get('brandName') or '',
        'salary_raw': job.get('salaryDesc') or '',
        'experience_raw': job.get('jobExperience') or '',
        'degree_raw': job.get('jobDegree') or '',
        'job_type_raw': '' if job.get('jobType') is None else str(job.get('jobType')),
        'days_per_week_raw': job.get('daysPerWeekDesc') or '',
        'intern_duration_raw': job.get('leastMonthDesc') or '',
        'industry': job.get('brandIndustry') or '',
        'company_stage': job.get('brandStageName') or '',
        'company_scale': job.get('brandScaleName') or '',
        'skills_raw': ' '.join(job.get('skills') or []),
        'welfare_raw': ' '.join(job.get('welfareList') or []),
        'location_raw': str(job.get('gps') or ''),
        'jd_text': '',
        'company_info': '',
        # 列表接口同样带这些字段，之前漏填导致 DWD 大部分岗位没有 HR
        'is_invalid': '' if job.get('jobValidStatus') is None else (
            '否' if job.get('jobValidStatus') == 1 else '是'),
        'is_proxy_hire': tri_state(job.get('proxyJob')),
        'hr_active': '',
        'hr_online': tri_state(job.get('bossOnline')),
        'hr_title': job.get('bossTitle') or '',
        'hr_name': job.get('bossName') or '',
        'hr_company': job.get('brandName') or '',
    }


def parse_detail(zp):
    """详情接口的 zpData → ODS 字段（详情独有的 + jobInfo 里同名字段）。"""
    job_info = zp.get('jobInfo') or {}
    brand_info = zp.get('brandComInfo') or {}
    boss_info = zp.get('bossInfo') or {}

    jd = job_info.get('postDescription') or job_info.get('postDesc') or ''
    for key in ('job_description', 'job_require', 'jobRequire', 'jobDescription'):
        value = job_info.get(key)
        if value:
            jd += '\n' + value

    company_info = ''
    if isinstance(brand_info, dict):
        for key in ('introduce', 'content', 'companyInfo', 'introduction'):
            value = brand_info.get(key)
            if value and str(value).strip():
                company_info = str(value).strip()
                break
    elif isinstance(brand_info, str):
        company_info = brand_info

    welfare = ''
    if isinstance(brand_info, dict) and isinstance(brand_info.get('labels'), list):
        welfare = ' '.join(
            str(x).strip() for x in brand_info['labels'] if str(x).strip())

    # 详情页同样带核心字段，按贴源原则一并落库（之前漏了，导致 ODS 详情行大面积为空）
    latitude = job_info.get('latitude')
    longitude = job_info.get('longitude')
    location = ''
    if latitude is not None and longitude is not None:
        location = str({'longitude': longitude, 'latitude': latitude})

    return {
        'title': job_info.get('jobName') or '',
        'city_name': job_info.get('locationName') or '',
        'address': (job_info.get('address') or '').strip(),
        'company': (brand_info.get('brandName')
                    or boss_info.get('brandName') or ''),
        'salary_raw': job_info.get('salaryDesc') or '',
        'experience_raw': job_info.get('experienceName') or '',
        'degree_raw': job_info.get('degreeName') or '',
        'job_type_raw': '' if job_info.get('jobType') is None else str(job_info.get('jobType')),
        'industry': brand_info.get('industryName') or '',
        'company_stage': brand_info.get('stageName') or '',
        'company_scale': brand_info.get('scaleName') or '',
        'skills_raw': ' '.join(job_info.get('showSkills') or []),
        'location_raw': location,
        'jd_text': jd,
        'company_info': company_info,
        'welfare_raw': welfare,
        'is_invalid': tri_state(job_info.get('invalidStatus')),
        'is_proxy_hire': tri_state(job_info.get('proxyJob')),
        'hr_active': boss_info.get('activeTimeDesc') or '',
        'hr_online': tri_state(boss_info.get('bossOnline')),
        'hr_title': boss_info.get('title') or '',
        'hr_name': boss_info.get('name') or '',
        'hr_company': boss_info.get('brandName') or '',
    }
