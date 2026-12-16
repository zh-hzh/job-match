-- =========================================================
-- 014 BOSS 详情贴源表改按天留存
-- 背景：原主键 encryptId 让详情只有「最后一次抓取」一份，DWD 做日快照时
--       历史天的详情字段（JD、地址、HR）永远取不到，只能拿到最新值。
-- 说明：主键改为 (encryptId, sys_crawl_date)，一个岗位一天一行；
--       同一天重抓仍覆盖当天那行（ON DUPLICATE KEY），跨天不再互相覆盖。
--       采集侧 _detail_done 本来就按「同一天是否已入库」判断，语义一致。
-- 可重复执行
-- =========================================================

SET @pk_cols := (
  SELECT COUNT(*) FROM information_schema.statistics
  WHERE table_schema = DATABASE()
    AND table_name = 'ods_boss_job_detail'
    AND index_name = 'PRIMARY'
);
SET @sql_pk := IF(@pk_cols = 1,
  'ALTER TABLE ods_boss_job_detail DROP PRIMARY KEY, ADD PRIMARY KEY (encryptId, sys_crawl_date)',
  'DO 0');
PREPARE stmt FROM @sql_pk;
EXECUTE stmt;
DEALLOCATE PREPARE stmt;
