-- 迁移：ODS 行级血缘列统一（第一批）
-- 结论来源：2026-12-14 讨论
--   1) 实习僧详情表：crawl_log_id → sys_crawl_log_id，与 BOSS 命名统一；
--   2) 实习僧详情表：补 sys_keyword / sys_city_param / sys_page_no，岗位行自证来源；
--   3) BOSS list / detail：补 sys_crawl_log_id，指向产生该行的请求；
--   4) 历史回填：BOSS 按原文路径反查请求，实习僧按 sys_crawl_log_id 反填关键词/城市。
-- 说明：ALTER 部分只执行一次；回填部分可重复执行。

ALTER TABLE ods_shixiseng_job
  CHANGE COLUMN crawl_log_id sys_crawl_log_id BIGINT UNSIGNED NOT NULL
    COMMENT '关联 ods_crawl_log.id（产生这条观测的详情请求）',
  ADD COLUMN sys_keyword VARCHAR(64) NULL
    COMMENT '采集时使用的关键词（历史数据可能为 NULL）' AFTER parser_version,
  ADD COLUMN sys_city_param VARCHAR(32) NULL
    COMMENT '采集时传入的城市参数（历史数据可能为 NULL）' AFTER sys_keyword,
  ADD COLUMN sys_page_no INT NULL
    COMMENT '搜索结果第几页（历史数据为 NULL，detail 请求原先不记页码）' AFTER sys_city_param;

ALTER TABLE ods_boss_job_list
  ADD COLUMN sys_crawl_log_id BIGINT UNSIGNED NULL
    COMMENT '产生这条列表行的 list 请求，关联 ods_crawl_log.id' AFTER sys_fetched_at;

ALTER TABLE ods_boss_job_detail
  ADD COLUMN sys_crawl_log_id BIGINT UNSIGNED NULL
    COMMENT '最近一次抓取该详情的 detail 请求，关联 ods_crawl_log.id' AFTER sys_fetched_at;

-- BOSS 列表行：同一条原文可能被重试覆盖，取最早一次请求
UPDATE ods_boss_job_list l
JOIN (
  SELECT file_path, MIN(id) AS log_id
  FROM ods_crawl_log
  WHERE platform = 'boss' AND data_type = 'list' AND file_path IS NOT NULL
  GROUP BY file_path
) c ON c.file_path = l.sys_raw_file
SET l.sys_crawl_log_id = c.log_id
WHERE l.sys_crawl_log_id IS NULL;

-- BOSS 详情行：一岗一行保留最新，取最近一次详情请求
UPDATE ods_boss_job_detail d
JOIN (
  SELECT file_path, MAX(id) AS log_id
  FROM ods_crawl_log
  WHERE platform = 'boss' AND data_type = 'detail' AND file_path IS NOT NULL
  GROUP BY file_path
) c ON c.file_path = d.sys_raw_file
SET d.sys_crawl_log_id = c.log_id
WHERE d.sys_crawl_log_id IS NULL;

-- 实习僧：历史请求里已有关键词/城市，直接反填；页码当时未记录，保持 NULL
UPDATE ods_shixiseng_job o
JOIN ods_crawl_log l ON l.id = o.sys_crawl_log_id
SET o.sys_keyword = l.keyword,
    o.sys_city_param = l.city_param,
    o.sys_page_no = l.page_no
WHERE o.sys_keyword IS NULL AND o.sys_city_param IS NULL;

-- 验证（执行后手工运行）
-- SELECT COUNT(*) AS boss_list_rows,
--        SUM(sys_crawl_log_id IS NOT NULL) AS boss_list_with_log
-- FROM ods_boss_job_list;
-- SELECT COUNT(*) AS boss_detail_rows,
--        SUM(sys_crawl_log_id IS NOT NULL) AS boss_detail_with_log
-- FROM ods_boss_job_detail;
-- SELECT COUNT(*) AS sx_rows,
--        SUM(sys_keyword IS NOT NULL) AS sx_with_keyword,
--        SUM(sys_page_no IS NOT NULL) AS sx_with_page
-- FROM ods_shixiseng_job;
