-- =========================================================
-- 015 DWD 每日快照重构：补齐原文列、证据列，去掉技术主键与业务布尔
-- 背景：原快照每天从 dwd_job 复制 20 个分析字段，是「当前态的投影」，
--       不是「当天观测的记录」：详情字段只能用最新值、原文无法回溯、
--       is_active/is_new 也把业务结论混进了事实层。
-- 说明：
--   1) 粒度仍是 (snapshot_date, platform, job_key)，改为直接做主键，去掉 id
--   2) 补原文列（含 jd_text 之外的 url/薪资原文/标签/公司介绍等）、证据列
--      （source_list/source_detail/obs_count/last_log_id）与 JD 辅助列
--   3) 删除 is_active / is_new：在架判定由下游按 platform_offline + last_seen_date 做
--   4) 历史行不回填新列，保持 NULL，仅新增列结构
-- 可重复执行
-- =========================================================

-- 1) 去掉自增属性（新主键不含 id）
SET @auto := (
  SELECT COUNT(*) FROM information_schema.columns
  WHERE table_schema = DATABASE() AND table_name = 'dwd_job_snapshot'
    AND column_name = 'id' AND extra LIKE '%auto_increment%'
);
SET @sql := IF(@auto = 1,
  'ALTER TABLE dwd_job_snapshot MODIFY id BIGINT UNSIGNED NOT NULL COMMENT ''技术主键''',
  'DO 0');
PREPARE stmt FROM @sql; EXECUTE stmt; DEALLOCATE PREPARE stmt;

-- 2) 旧唯一键与新主键同列，先删掉
SET @has_uk := (
  SELECT COUNT(*) FROM information_schema.statistics
  WHERE table_schema = DATABASE() AND table_name = 'dwd_job_snapshot'
    AND index_name = 'uk_snapshot'
);
SET @sql := IF(@has_uk > 0,
  'ALTER TABLE dwd_job_snapshot DROP INDEX uk_snapshot',
  'DO 0');
PREPARE stmt FROM @sql; EXECUTE stmt; DEALLOCATE PREPARE stmt;

-- 3) 主键由 id 换成 (snapshot_date, platform, job_key)
SET @pk_on_id := (
  SELECT COUNT(*) FROM information_schema.statistics
  WHERE table_schema = DATABASE() AND table_name = 'dwd_job_snapshot'
    AND index_name = 'PRIMARY' AND column_name = 'id'
);
SET @sql := IF(@pk_on_id > 0,
  'ALTER TABLE dwd_job_snapshot DROP PRIMARY KEY, ADD PRIMARY KEY (snapshot_date, platform, job_key)',
  'DO 0');
PREPARE stmt FROM @sql; EXECUTE stmt; DEALLOCATE PREPARE stmt;

-- 4) 删技术主键列
SET @has_id := (
  SELECT COUNT(*) FROM information_schema.columns
  WHERE table_schema = DATABASE() AND table_name = 'dwd_job_snapshot'
    AND column_name = 'id'
);
SET @sql := IF(@has_id = 1, 'ALTER TABLE dwd_job_snapshot DROP COLUMN id', 'DO 0');
PREPARE stmt FROM @sql; EXECUTE stmt; DEALLOCATE PREPARE stmt;

-- 5) 删业务布尔列（is_active 的判定移到下游，is_new 由 first_seen_date 推导）
SET @has_active := (
  SELECT COUNT(*) FROM information_schema.columns
  WHERE table_schema = DATABASE() AND table_name = 'dwd_job_snapshot'
    AND column_name = 'is_active'
);
SET @sql := IF(@has_active = 1,
  'ALTER TABLE dwd_job_snapshot DROP COLUMN is_active, DROP COLUMN is_new',
  'DO 0');
PREPARE stmt FROM @sql; EXECUTE stmt; DEALLOCATE PREPARE stmt;

-- 6) 补原文列、派生列、证据列、JD 辅助列与版本列（一次性加，按 dwd_version 判断是否已加）
SET @has_ver := (
  SELECT COUNT(*) FROM information_schema.columns
  WHERE table_schema = DATABASE() AND table_name = 'dwd_job_snapshot'
    AND column_name = 'dwd_version'
);
SET @sql := IF(@has_ver = 0,
  'ALTER TABLE dwd_job_snapshot
     ADD COLUMN url                   VARCHAR(1024) NULL COMMENT ''岗位链接'' AFTER job_key,
     ADD COLUMN area                  VARCHAR(64)   NULL COMMENT ''区/县（仅 BOSS 列表）'' AFTER city_name,
     ADD COLUMN business_area         VARCHAR(64)   NULL COMMENT ''商圈（仅 BOSS 列表）'' AFTER area,
     ADD COLUMN address               VARCHAR(512)  NULL COMMENT ''详细地址（仅 BOSS 详情）'' AFTER business_area,
     ADD COLUMN salary_raw            VARCHAR(64)   NULL COMMENT ''薪资原文'' AFTER job_type,
     ADD COLUMN experience_raw        VARCHAR(64)   NULL COMMENT ''经验原文'' AFTER salary_raw,
     ADD COLUMN degree_raw            VARCHAR(32)   NULL COMMENT ''学历原文'' AFTER experience_raw,
     ADD COLUMN job_type_raw          VARCHAR(16)   NULL COMMENT ''平台岗位类型原值'' AFTER degree_raw,
     ADD COLUMN days_per_week_raw     VARCHAR(32)   NULL COMMENT ''每周天数原文'' AFTER job_type_raw,
     ADD COLUMN intern_duration_raw   VARCHAR(32)   NULL COMMENT ''实习时长原文'' AFTER days_per_week_raw,
     ADD COLUMN company_stage         VARCHAR(32)   NULL COMMENT ''融资阶段原文'' AFTER intern_duration_raw,
     ADD COLUMN company_scale_raw     VARCHAR(32)   NULL COMMENT ''公司规模原文'' AFTER company_stage,
     ADD COLUMN industry              VARCHAR(128)  NULL COMMENT ''行业原文'' AFTER company_scale_raw,
     ADD COLUMN skills_raw            TEXT          NULL COMMENT ''技能标签原文'' AFTER degree_level,
     ADD COLUMN tags_raw              TEXT          NULL COMMENT ''福利/吸引点标签原文'' AFTER skills_raw,
     ADD COLUMN company_info          TEXT          NULL COMMENT ''公司介绍原文'' AFTER tags_raw,
     ADD COLUMN hr_online             TINYINT       NULL COMMENT ''HR 是否在线：1是 0否 NULL未知'' AFTER hr_title,
     ADD COLUMN hr_active             VARCHAR(32)   NULL COMMENT ''HR 活跃度原文（仅 BOSS）'' AFTER hr_online,
     ADD COLUMN proxy_raw             TINYINT       NULL COMMENT ''是否代招原值：1是 0否'' AFTER hr_active,
     ADD COLUMN platform_offline      TINYINT       NULL COMMENT ''平台标记失效：1是 0否 NULL未知'' AFTER proxy_raw,
     ADD COLUMN hr_gender             VARCHAR(8)    NULL COMMENT ''female/male/unknown（解析 hr_name）'' AFTER company_size_level,
     ADD COLUMN hr_name_base          VARCHAR(32)   NULL COMMENT ''去掉女士/先生后的姓名'' AFTER hr_gender,
     ADD COLUMN is_proxy_hire         VARCHAR(8)    NULL COMMENT ''是否代招：是/否'' AFTER hr_name_base,
     ADD COLUMN source_list           TINYINT       NOT NULL DEFAULT 0 COMMENT ''当天是否有列表观测：1是 0否'' AFTER job_key,
     ADD COLUMN source_detail         TINYINT       NOT NULL DEFAULT 0 COMMENT ''当天是否有详情观测：1是 0否'' AFTER source_list,
     ADD COLUMN obs_count             INT           NOT NULL DEFAULT 0 COMMENT ''当天该岗位的 ODS 观测行数'' AFTER source_detail,
     ADD COLUMN last_log_id           BIGINT UNSIGNED NULL COMMENT ''当天最后一条观测的 crawl_log.id'' AFTER obs_count,
     ADD COLUMN deadline              DATE          NULL COMMENT ''实习截止日期'' AFTER last_log_id,
     ADD COLUMN jd_hash               CHAR(32)      NULL COMMENT ''JD 正文 MD5，判断 JD 是否变化'' AFTER jd_text,
     ADD COLUMN jd_len                INT           NULL COMMENT ''JD 正文字符数'' AFTER jd_hash,
     ADD COLUMN dwd_version           VARCHAR(8)    NULL COMMENT ''DWD 写入规则版本'' AFTER jd_len',
  'DO 0');
PREPARE stmt FROM @sql; EXECUTE stmt; DEALLOCATE PREPARE stmt;

-- 7) 主键已覆盖 snapshot_date，旧单列索引多余；补重建 dwd_job 用的组合索引
SET @has_idx := (
  SELECT COUNT(*) FROM information_schema.statistics
  WHERE table_schema = DATABASE() AND table_name = 'dwd_job_snapshot'
    AND index_name = 'idx_snapshot_date'
);
SET @sql := IF(@has_idx > 0,
  'ALTER TABLE dwd_job_snapshot DROP INDEX idx_snapshot_date',
  'DO 0');
PREPARE stmt FROM @sql; EXECUTE stmt; DEALLOCATE PREPARE stmt;

SET @has_ij := (
  SELECT COUNT(*) FROM information_schema.statistics
  WHERE table_schema = DATABASE() AND table_name = 'dwd_job_snapshot'
    AND index_name = 'idx_platform_job'
);
SET @sql := IF(@has_ij = 0,
  'ALTER TABLE dwd_job_snapshot ADD KEY idx_platform_job (platform, job_key, snapshot_date)',
  'DO 0');
PREPARE stmt FROM @sql; EXECUTE stmt; DEALLOCATE PREPARE stmt;

-- 8) 历史行标记为旧规则
UPDATE dwd_job_snapshot SET dwd_version = 'v1' WHERE dwd_version IS NULL;
