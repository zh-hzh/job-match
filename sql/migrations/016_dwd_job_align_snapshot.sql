-- =========================================================
-- 016 DWD 岗位当前态表对齐快照：补原文列、去 is_active
-- 背景：旧 dwd_job 只留了少数分析字段，原文列（经验/学历/公司阶段/标签…）在
--       ODS 之外没有落点，下游无法回溯口径；is_active 又把「平台是否下架」
--       和「超过 N 天未见」两种业务结论混进了事实层。
-- 说明：
--   1) 补原文列与 jd_hash/jd_len/dwd_version/last_snapshot_date
--   2) last_crawl_log_id 改名 last_log_id，与快照表同名
--   3) 删 is_active：在架判定由下游用 platform_offline + last_seen_date + 阈值做
--   4) 存量行 last_snapshot_date 回填 last_seen_date，dwd_version 标 v1
-- 可重复执行
-- =========================================================

-- 1) 血缘列改名
SET @has_old := (
  SELECT COUNT(*) FROM information_schema.columns
  WHERE table_schema = DATABASE() AND table_name = 'dwd_job'
    AND column_name = 'last_crawl_log_id'
);
SET @sql := IF(@has_old = 1,
  'ALTER TABLE dwd_job CHANGE last_crawl_log_id last_log_id BIGINT UNSIGNED NULL COMMENT ''最新一次观测的 crawl_log.id''',
  'DO 0');
PREPARE stmt FROM @sql; EXECUTE stmt; DEALLOCATE PREPARE stmt;

-- 2) 删业务布尔列
SET @has_active := (
  SELECT COUNT(*) FROM information_schema.columns
  WHERE table_schema = DATABASE() AND table_name = 'dwd_job'
    AND column_name = 'is_active'
);
SET @sql := IF(@has_active = 1,
  'ALTER TABLE dwd_job DROP COLUMN is_active',
  'DO 0');
PREPARE stmt FROM @sql; EXECUTE stmt; DEALLOCATE PREPARE stmt;

-- 3) 补原文列、JD 辅助列、版本列与快照日期
SET @has_ver := (
  SELECT COUNT(*) FROM information_schema.columns
  WHERE table_schema = DATABASE() AND table_name = 'dwd_job'
    AND column_name = 'dwd_version'
);
SET @sql := IF(@has_ver = 0,
  'ALTER TABLE dwd_job
     ADD COLUMN area                  VARCHAR(64)   NULL COMMENT ''区/县（仅 BOSS 列表）'' AFTER city_name,
     ADD COLUMN business_area         VARCHAR(64)   NULL COMMENT ''商圈（仅 BOSS 列表）'' AFTER area,
     ADD COLUMN experience_raw        VARCHAR(64)   NULL COMMENT ''经验原文'' AFTER salary_raw,
     ADD COLUMN degree_raw            VARCHAR(32)   NULL COMMENT ''学历原文'' AFTER experience_raw,
     ADD COLUMN job_type_raw          VARCHAR(16)   NULL COMMENT ''平台岗位类型原值'' AFTER degree_raw,
     ADD COLUMN days_per_week_raw     VARCHAR(32)   NULL COMMENT ''每周天数原文'' AFTER job_type_raw,
     ADD COLUMN intern_duration_raw   VARCHAR(32)   NULL COMMENT ''实习时长原文'' AFTER days_per_week_raw,
     ADD COLUMN company_stage         VARCHAR(32)   NULL COMMENT ''融资阶段原文'' AFTER intern_duration_raw,
     ADD COLUMN company_scale_raw     VARCHAR(32)   NULL COMMENT ''公司规模原文'' AFTER company_stage,
     ADD COLUMN industry              VARCHAR(128)  NULL COMMENT ''行业原文'' AFTER company_scale_raw,
     ADD COLUMN tags_raw              TEXT          NULL COMMENT ''福利/吸引点标签原文'' AFTER skills_raw,
     ADD COLUMN company_info          TEXT          NULL COMMENT ''公司介绍原文'' AFTER tags_raw,
     ADD COLUMN hr_online             TINYINT       NULL COMMENT ''HR 是否在线：1是 0否 NULL未知'' AFTER hr_title,
     ADD COLUMN proxy_raw             TINYINT       NULL COMMENT ''是否代招原值：1是 0否'' AFTER hr_active,
     ADD COLUMN platform_offline      TINYINT       NULL COMMENT ''平台标记失效：1是 0否 NULL未知'' AFTER proxy_raw,
     ADD COLUMN last_snapshot_date    DATE          NULL COMMENT ''最近一次观测所在快照日'' AFTER last_seen_date,
     ADD COLUMN jd_hash               CHAR(32)      NULL COMMENT ''JD 正文 MD5'' AFTER jd_text,
     ADD COLUMN jd_len                INT           NULL COMMENT ''JD 正文字符数'' AFTER jd_hash,
     ADD COLUMN dwd_version           VARCHAR(8)    NULL COMMENT ''DWD 写入规则版本'' AFTER jd_len',
  'DO 0');
PREPARE stmt FROM @sql; EXECUTE stmt; DEALLOCATE PREPARE stmt;

-- 4) 存量行回填：最近快照日 = 最近观测日；规则版本标旧版
UPDATE dwd_job SET last_snapshot_date = last_seen_date WHERE last_snapshot_date IS NULL;
UPDATE dwd_job SET dwd_version = 'v1' WHERE dwd_version IS NULL;

-- 5) 新读取口径（last_seen_date 阈值）用到的索引
SET @has_idx := (
  SELECT COUNT(*) FROM information_schema.statistics
  WHERE table_schema = DATABASE() AND table_name = 'dwd_job'
    AND index_name = 'idx_last_seen'
);
SET @sql := IF(@has_idx = 0,
  'ALTER TABLE dwd_job ADD KEY idx_last_seen (platform, last_seen_date)',
  'DO 0');
PREPARE stmt FROM @sql; EXECUTE stmt; DEALLOCATE PREPARE stmt;
