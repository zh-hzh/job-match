-- 迁移：实习僧 ODS 补公司行业列、移除推导出来的 url
-- 依据：严格贴源（数据标准 §1 / 问题记录第 8 条）
-- 说明：
--   1) industry：详情页 Nuxt SSR 数据里本来就有（形如 industry="广告/传媒/公关/展览"），
--      此前只提取了 company_scale_raw，行业漏了。补齐后与 BOSS 侧 brandIndustry /
--      industryName 对齐，为将来建 dim_company 留数据。
--   2) url：实测 32805/32805 行都等于 CONCAT('https://www.shixiseng.com/intern/', job_key)，
--      是拼接出来的推导值，不是抓到的原文。按贴源原则移出 ODS，改由 DWD 统一拼，
--      与 BOSS 侧（list/detail 都不存 url）保持一致。
--   3) 可重复执行：先查 information_schema 判断列是否存在。

-- 1. 补 industry
SET @has_industry := (
  SELECT COUNT(*) FROM information_schema.columns
  WHERE table_schema = DATABASE()
    AND table_name = 'ods_shixiseng_job'
    AND column_name = 'industry'
);
SET @sql_industry := IF(@has_industry = 0,
  'ALTER TABLE ods_shixiseng_job ADD COLUMN industry VARCHAR(64) NULL COMMENT ''公司行业原文（Nuxt SSR industry，如 广告/传媒/公关/展览）'' AFTER company_scale_raw',
  'DO 0');
PREPARE stmt FROM @sql_industry;
EXECUTE stmt;
DEALLOCATE PREPARE stmt;

-- 2. 删除 url（推导值）
SET @has_url := (
  SELECT COUNT(*) FROM information_schema.columns
  WHERE table_schema = DATABASE()
    AND table_name = 'ods_shixiseng_job'
    AND column_name = 'url'
);
SET @sql_url := IF(@has_url = 1,
  'ALTER TABLE ods_shixiseng_job DROP COLUMN url',
  'DO 0');
PREPARE stmt FROM @sql_url;
EXECUTE stmt;
DEALLOCATE PREPARE stmt;
