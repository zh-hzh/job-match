-- =========================================================
-- 013 BOSS 两张贴源表补 sys_parser_version
-- 背景：实习僧表有 sys_parser_version，BOSS 拆分时漏了这一列，
--       导致解析规则改动后无法判断哪些行是旧规则写的、该重放哪些。
-- 说明：存量行统一标记为 v1（历史没有版本记录时的基线），
--       新写入的行由 parse_boss.py 的 PARSER_VERSION 决定。
-- 可重复执行
-- =========================================================

SET @has_list := (
  SELECT COUNT(*) FROM information_schema.columns
  WHERE table_schema = DATABASE()
    AND table_name = 'ods_boss_job_list'
    AND column_name = 'sys_parser_version'
);
SET @sql_list := IF(@has_list = 0,
  'ALTER TABLE ods_boss_job_list ADD COLUMN sys_parser_version VARCHAR(16) NULL COMMENT ''解析器版本，重放时区分新旧结果'' AFTER sys_content_hash',
  'DO 0');
PREPARE stmt FROM @sql_list;
EXECUTE stmt;
DEALLOCATE PREPARE stmt;

SET @has_detail := (
  SELECT COUNT(*) FROM information_schema.columns
  WHERE table_schema = DATABASE()
    AND table_name = 'ods_boss_job_detail'
    AND column_name = 'sys_parser_version'
);
SET @sql_detail := IF(@has_detail = 0,
  'ALTER TABLE ods_boss_job_detail ADD COLUMN sys_parser_version VARCHAR(16) NULL COMMENT ''解析器版本，重放时区分新旧结果'' AFTER sys_content_hash',
  'DO 0');
PREPARE stmt FROM @sql_detail;
EXECUTE stmt;
DEALLOCATE PREPARE stmt;

-- 存量行标记基线版本
UPDATE ods_boss_job_list SET sys_parser_version = 'v1'
 WHERE sys_parser_version IS NULL;

UPDATE ods_boss_job_detail SET sys_parser_version = 'v1'
 WHERE sys_parser_version IS NULL;
