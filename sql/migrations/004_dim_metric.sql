-- 迁移：新增 dim_metric（指标口径字典）
-- 背景：指标定义原来散在文档与各脚本里，同一个人算两遍可能得出两个数。
--       dim_metric 让每个指标都有唯一登记：定义、公式、粒度、时点/期间、口径版本。
-- 说明：只登记定义，不存指标值。指标值由各层现算，避免多一份数据要维护。
-- 执行顺序：可重复执行（CREATE IF NOT EXISTS + INSERT ... ON DUPLICATE KEY UPDATE）。

CREATE TABLE IF NOT EXISTS dim_metric (
    metric_name    VARCHAR(64)  NOT NULL COMMENT '指标英文名，全库唯一',
    display_name   VARCHAR(64)  NOT NULL COMMENT '中文名',
    definition     VARCHAR(512) NOT NULL COMMENT '一句话定义',
    formula        VARCHAR(512) NOT NULL COMMENT '计算式',
    grain          VARCHAR(32)  NOT NULL COMMENT '粒度：run / day / week / snapshot',
    period_type    VARCHAR(16)  NOT NULL COMMENT 'asof 时点 / period 期间',
    source_table   VARCHAR(64)  NOT NULL COMMENT '取数主表',
    rule_version   VARCHAR(32)  NOT NULL COMMENT '口径所属版本',
    effective_from DATE         NOT NULL COMMENT '生效日期',
    note           VARCHAR(256) DEFAULT NULL COMMENT '边界说明、已知限制',
    updated_at     TIMESTAMP    NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
    PRIMARY KEY (metric_name),
    KEY idx_metric_grain (grain, period_type)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COMMENT='指标口径字典';

INSERT INTO dim_metric
    (metric_name, display_name, definition, formula, grain, period_type, source_table, rule_version, effective_from, note)
VALUES
('active_jobs', '在架岗位数',
 '某一快照日在架的岗位总数', 'COUNT(*) WHERE is_active = 1', 'snapshot', 'asof',
 'dwd_job_snapshot', 'dwd-v1', '2026-12-14', '跨天不可比，只能同一天比较'),

('active_intern_jobs', '在架实习岗数',
 '在架且岗位类型为实习的岗位数，是 ADS 的评估池', 'COUNT(*) WHERE is_active = 1 AND job_type = 实习', 'snapshot', 'asof',
 'dwd_job', 'dwd-v1', '2026-12-14', '与 eval_jobs 当前相等但不保证长期相等'),

('jd_coverage', 'JD 覆盖率',
 '在架实习岗中有 JD 全文的占比，衡量语义判断的可行度', '有 jd_text 的在架实习岗数 / 在架实习岗数', 'snapshot', 'asof',
 'dwd_job', 'dwd-v1', '2026-12-14', '当前 99.5%（932/937）；全职岗不抓详情，不纳入分母'),

('new_jobs', '新增岗位数',
 '区间内首次出现的岗位数，去重按 platform + job_key', 'COUNT(DISTINCT job_key) WHERE first_seen_date BETWEEN 区间起 和 区间止', 'day', 'period',
 'dwd_job', 'dwd-v1', '2026-12-14', '期间指标，不能与 asof 指标相除'),

('avg_salary_daily', '平均日薪',
 '在架实习岗折算日薪的算术平均', 'AVG(日薪) WHERE is_active = 1 AND job_type = 实习 AND 薪资已知', 'snapshot', 'asof',
 'dwd_job_snapshot', 'dwd-v1', '2026-12-14', '排除薪资未知的岗位；日薪 = 月薪 × 12 / 52 / 每周天数'),

('eval_jobs', '评估数',
 '某次 run 中参与评估的岗位数', 'COUNT(*) WHERE run_id = 指定值', 'run', 'asof',
 'ads_job_eval', 'ads-v10', '2026-12-14', 'pass_rate 的分母用它，不用 active_intern_jobs'),

('pass_jobs', '通过数',
 '某次 run 中自动通过的岗位数', 'COUNT(*) WHERE run_id = 指定值 AND pass_flag = 1', 'run', 'asof',
 'ads_job_eval', 'ads-v10', '2026-12-14', '通过不等于已投递'),

('manual_jobs', '待确认数',
 '某次 run 中需人工判断的岗位数', 'COUNT(*) WHERE run_id = 指定值 AND needs_manual = 1', 'run', 'asof',
 'ads_job_eval', 'ads-v10', '2026-12-14', '系统判断不了时上收给人，不假装确定'),

('reject_jobs', '拒绝数',
 '某次 run 中被规则拒绝的岗位数', 'COUNT(*) WHERE run_id = 指定值 AND pass_flag = 0 AND needs_manual = 0', 'run', 'asof',
 'ads_job_eval', 'ads-v10', '2026-12-14', '四项之和应等于 eval_jobs'),

('pass_rate', '通过率',
 '通过数占评估数的比例', 'pass_jobs / eval_jobs', 'run', 'asof',
 'ads_job_eval', 'ads-v10', '2026-12-14', '分母用 eval_jobs；不可与期间指标混算'),

('applied_jobs', '已投递数',
 '区间内实际投出的岗位数，含打招呼与投简历', 'COUNT(*) WHERE status IN (已打招呼, 已投递) AND applied_at BETWEEN 区间起 和 区间止', 'day', 'period',
 'ads_application', 'app-v1', '2026-12-14', '不含已忽略与失败'),

('ignored_jobs', '已忽略数',
 '区间内人工跳过的岗位数', 'COUNT(*) WHERE status = 已忽略 AND updated_at BETWEEN 区间起 和 区间止', 'day', 'period',
 'ads_application', 'app-v1', '2026-12-14', '忽略也是决策，用来校准规则'),

('replied_jobs', '回复数',
 '区间内收到 HR 回复的投递数', 'COUNT(*) WHERE replied_at BETWEEN 区间起 和 区间止', 'day', 'period',
 'ads_application', 'app-v1', '2026-12-14', '字段待 P4 增补；当前不是 0，是没有数据'),

('reply_rate', '回复率',
 '回复数占已投递数的比例，衡量岗位与话术的有效性', 'replied_jobs / applied_jobs', 'week', 'period',
 'ads_application', 'app-v1', '2026-12-14', '当前不可算：无回复字段，不能按 0% 解读')
ON DUPLICATE KEY UPDATE
    display_name = VALUES(display_name),
    definition = VALUES(definition),
    formula = VALUES(formula),
    grain = VALUES(grain),
    period_type = VALUES(period_type),
    source_table = VALUES(source_table),
    rule_version = VALUES(rule_version),
    effective_from = VALUES(effective_from),
    note = VALUES(note);
