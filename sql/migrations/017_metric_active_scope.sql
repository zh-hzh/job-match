-- =========================================================
-- 017 DWD 去掉 is_active 后同步指标口径
-- 背景：2026-12-16 DWD 重构把 is_active 从 dwd_job / dwd_job_snapshot 移除，
--       在架判定改为「platform_offline 未标记失效 + last_seen_date 在阈值内」，
--       阈值在 common/config.py: INACTIVE_DAYS（默认 7 天）。
-- 说明：只改定义与公式文本，不动指标值（指标值由各层现算）。
--       本地轮次只记当前口径，历史口径看 rule_version = dwd-v1 的旧行语义。
-- 可重复执行
-- =========================================================

UPDATE dim_metric
SET definition = '当前态里「平台未标记失效且 7 天内仍被观测到」的实习岗数，是 ADS 的评估池',
    formula = 'COUNT(*) WHERE COALESCE(platform_offline,0) = 0 AND last_seen_date >= CURDATE() - 7 AND job_type = 实习',
    rule_version = 'dwd-v2',
    effective_from = '2026-12-16',
    note = '阈值见 common/config.py: INACTIVE_DAYS；与 eval_jobs 当前相等但不保证长期相等'
WHERE metric_name = 'active_intern_jobs';

UPDATE dim_metric
SET definition = '某一快照日观测到的、平台未标记失效的岗位总数',
    formula = 'COUNT(*) WHERE COALESCE(platform_offline,0) = 0 AND snapshot_date = 指定日',
    rule_version = 'dwd-v2',
    effective_from = '2026-12-16',
    note = '快照只记当天真观测到的岗位；未观测到的岗位不出现，跨天不可比'
WHERE metric_name = 'active_jobs';

UPDATE dim_metric
SET definition = '平台未标记失效且在架窗口内的实习岗，折算日薪的算术平均',
    formula = 'AVG(日薪) WHERE COALESCE(platform_offline,0) = 0 AND last_seen_date >= CURDATE() - 7 AND job_type = 实习 AND 薪资已知',
    rule_version = 'dwd-v2',
    effective_from = '2026-12-16',
    note = '排除薪资未知的岗位；日薪 = 月薪 × 12 / 52 / 每周天数'
WHERE metric_name = 'avg_salary_daily';

UPDATE dim_metric
SET definition = '在架实习岗中有 JD 全文的占比，衡量语义判断的可行度',
    formula = 'COUNT(jd_text IS NOT NULL) / COUNT(*) WHERE COALESCE(platform_offline,0) = 0 AND last_seen_date >= CURDATE() - 7 AND job_type = 实习',
    rule_version = 'dwd-v2',
    effective_from = '2026-12-16',
    note = '全职岗不抓详情，不纳入分母；口径变更后需重算基线'
WHERE metric_name = 'jd_coverage';
