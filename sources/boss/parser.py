# -*- coding: utf-8 -*-
"""BOSS 纯解析函数：列表 job / 详情 zpData → ODS 两表字段。

贴源原则：字段名保持 BOSS 接口原名，值原样返回，不做任何派生计算。
数组/对象统一转 JSON 文本入库，空的保持 None。
"""

import json


def _json(value):
    """数组/对象转 JSON 文本；None 原样返回。"""
    if value is None:
        return None
    return json.dumps(value, ensure_ascii=False)


def parse_list_item(job):
    """列表接口的一个 job → ods_boss_job_list 一行。"""
    return {
        'encryptJobId': job.get('encryptJobId'),
        'jobName': job.get('jobName'),
        'brandName': job.get('brandName'),
        'salaryDesc': job.get('salaryDesc'),
        'jobExperience': job.get('jobExperience'),
        'jobDegree': job.get('jobDegree'),
        'jobLabels': _json(job.get('jobLabels')),
        'jobType': job.get('jobType'),
        'cityName': job.get('cityName'),
        'city': job.get('city'),
        'areaDistrict': job.get('areaDistrict'),
        'businessDistrict': job.get('businessDistrict'),
        'skills': _json(job.get('skills')),
        'welfareList': _json(job.get('welfareList')),
        'brandIndustry': job.get('brandIndustry'),
        'brandStage': job.get('brandStage'),
        'brandStageName': job.get('brandStageName'),
        'brandScale': job.get('brandScale'),
        'brandScaleName': job.get('brandScaleName'),
        'industry': job.get('industry'),
        'bossName': job.get('bossName'),
        'bossTitle': job.get('bossTitle'),
        'bossOnline': job.get('bossOnline'),
        'bossCert': job.get('bossCert'),
        'goldHunter': job.get('goldHunter'),
        'jobValidStatus': job.get('jobValidStatus'),
        'proxyJob': job.get('proxyJob'),
        'proxyType': job.get('proxyType'),
        'daysPerWeekDesc': job.get('daysPerWeekDesc'),
        'leastMonthDesc': job.get('leastMonthDesc'),
        'gps': _json(job.get('gps')),
        'itemId': job.get('itemId'),
        'isShield': job.get('isShield'),
        'outland': job.get('outland'),
        'anonymous': job.get('anonymous'),
        'lid': job.get('lid'),
        'encryptBrandId': job.get('encryptBrandId'),
        'encryptBossId': job.get('encryptBossId'),
        'securityId': job.get('securityId'),
        'expectId': job.get('expectId'),
        'bossAvatar': job.get('bossAvatar'),
        'brandLogo': job.get('brandLogo'),
        'iconWord': job.get('iconWord'),
        'iconFlagList': _json(job.get('iconFlagList')),
        'afterNameIcons': _json(job.get('afterNameIcons')),
        'beforeNameIcons': _json(job.get('beforeNameIcons')),
        'showTopPosition': job.get('showTopPosition'),
        'contact': job.get('contact'),
        'optimal': job.get('optimal'),
        'atsDirectPost': job.get('atsDirectPost'),
    }


def parse_detail_item(zp):
    """详情接口的 zpData → ods_boss_job_detail 一行。"""
    job_info = zp.get('jobInfo') or {}
    brand_info = zp.get('brandComInfo') or {}
    boss_info = zp.get('bossInfo') or {}

    return {
        # jobInfo
        'encryptId': job_info.get('encryptId'),
        'jobName': job_info.get('jobName'),
        'positionName': job_info.get('positionName'),
        'position': job_info.get('position'),
        'locationName': job_info.get('locationName'),
        'location': job_info.get('location'),
        'locationUrl': job_info.get('locationUrl'),
        'experienceName': job_info.get('experienceName'),
        'degreeName': job_info.get('degreeName'),
        'jobType': job_info.get('jobType'),
        'salaryDesc': job_info.get('salaryDesc'),
        'payTypeDesc': job_info.get('payTypeDesc'),
        'postDescription': job_info.get('postDescription'),
        'address': job_info.get('address'),
        'encryptAddressId': job_info.get('encryptAddressId'),
        'longitude': job_info.get('longitude'),
        'latitude': job_info.get('latitude'),
        'showSkills': _json(job_info.get('showSkills')),
        'invalidStatus': job_info.get('invalidStatus'),
        'jobStatusDesc': job_info.get('jobStatusDesc'),
        'proxyJob': job_info.get('proxyJob'),
        'proxyType': job_info.get('proxyType'),
        'recruitmentCountDesc': job_info.get('recruitmentCountDesc'),
        'anonymous': job_info.get('anonymous'),
        'encryptUserId': job_info.get('encryptUserId'),
        'staticMapUrl': job_info.get('staticMapUrl'),
        'pcStaticMapUrl': job_info.get('pcStaticMapUrl'),
        'baiduStaticMapUrl': job_info.get('baiduStaticMapUrl'),
        'baiduPcStaticMapUrl': job_info.get('baiduPcStaticMapUrl'),
        'overseasAddressList': _json(job_info.get('overseasAddressList')),
        'overseasInfo': _json(job_info.get('overseasInfo')),
        # brandComInfo
        'brandName': brand_info.get('brandName'),
        'industryName': brand_info.get('industryName'),
        'industry': brand_info.get('industry'),
        'stageName': brand_info.get('stageName'),
        'stage': brand_info.get('stage'),
        'scaleName': brand_info.get('scaleName'),
        'scale': brand_info.get('scale'),
        'introduce': brand_info.get('introduce'),
        'labels': _json(brand_info.get('labels')),
        'activeTime': brand_info.get('activeTime'),
        'encryptBrandId': brand_info.get('encryptBrandId'),
        'customerBrandName': brand_info.get('customerBrandName'),
        'customerBrandStageName': brand_info.get('customerBrandStageName'),
        'visibleBrandInfo': brand_info.get('visibleBrandInfo'),
        'focusBrand': brand_info.get('focusBrand'),
        'logo': brand_info.get('logo'),
        # bossInfo（name/title/bossOnline 加前缀避歧义）
        'bossInfo_name': boss_info.get('name'),
        'bossInfo_title': boss_info.get('title'),
        'activeTimeDesc': boss_info.get('activeTimeDesc'),
        'bossInfo_bossOnline': boss_info.get('bossOnline'),
        'bossInfo_brandName': boss_info.get('brandName'),
        'certificated': boss_info.get('certificated'),
        'bossSource': boss_info.get('bossSource'),
        'tiny': boss_info.get('tiny'),
        'large': boss_info.get('large'),
        'tagIconUrl': boss_info.get('tagIconUrl'),
        'avatarStickerUrl': boss_info.get('avatarStickerUrl'),
    }
