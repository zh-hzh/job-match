-- 迁移：log 表第二批增强
-- 背景：问题记录第 6 条曾因 schema 漂移删除计数列，现按 2026-12-15 结论恢复，
--       并新增 parent_log_id，用于回答「detail 由哪条 list 请求发现」。
-- 说明：历史行不回填（旧采集没有候选数，BOSS detail 未记页码，无法精确还原）。

ALTER TABLE ods_crawl_log
  ADD COLUMN parent_log_id BIGINT UNSIGNED NULL
    COMMENT '父请求：detail 由哪条 list 请求发现（历史行 NULL）' AFTER page_no,
  ADD COLUMN candidate_count INT NULL
    COMMENT 'list=本页返回候选数；detail=NULL（历史行 NULL）' AFTER parent_log_id,
  ADD COLUMN fetched_count INT NULL
    COMMENT 'list=本页实际发起详情数；detail=发起即 1（历史行 NULL）' AFTER candidate_count,
  ADD KEY idx_parent_log (parent_log_id);
