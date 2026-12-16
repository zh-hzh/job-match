-- =========================================================
-- 018 归档对象收口：废弃表统一 archive_ 前缀，删掉坏视图
-- 背景：库里有三类「看不出是不是活的」对象——
--   1) ods_boss_job_legacy：009 归档的旧 BOSS 岗位表，名字还带 ods_ 前缀，容易被当成现行表
--   2) v_crawl_summary：引用了实习僧表早已不存在的 sys_batch_id / sys_platform，
--      查询直接报 1356，代码零引用（批次对账已由 ads_crawl_stat + ods_crawl_log 自身字段承担）
--   3) bak_dwd_*_20261216：DWD 重构前的临时备份，验证完成后单独清理（不进迁移，
--      因为新环境不会有这两张表）
-- 说明：归档表只改名 + 改注释，数据一行不动；今后归档对象统一用 archive_ 前缀，
--       前缀即状态，不再占用 ods_/dwd_/ads_ 分层命名空间。
-- 可重复执行
-- =========================================================

SET @has_legacy := (
  SELECT COUNT(*) FROM information_schema.tables
  WHERE table_schema = DATABASE() AND table_name = 'ods_boss_job_legacy'
);
SET @has_archive := (
  SELECT COUNT(*) FROM information_schema.tables
  WHERE table_schema = DATABASE() AND table_name = 'archive_ods_boss_job'
);
SET @sql := IF(@has_legacy = 1 AND @has_archive = 0,
  'RENAME TABLE ods_boss_job_legacy TO archive_ods_boss_job',
  'DO 0');
PREPARE stmt FROM @sql; EXECUTE stmt; DEALLOCATE PREPARE stmt;

SET @has_archive := (
  SELECT COUNT(*) FROM information_schema.tables
  WHERE table_schema = DATABASE() AND table_name = 'archive_ods_boss_job'
);
SET @sql := IF(@has_archive = 1,
  'ALTER TABLE archive_ods_boss_job COMMENT = ''只读归档：2026-12-14 由 ods_boss_job 拆表后留下的旧表，数据一行未动，代码零引用''',
  'DO 0');
PREPARE stmt FROM @sql; EXECUTE stmt; DEALLOCATE PREPARE stmt;

DROP VIEW IF EXISTS v_crawl_summary;
