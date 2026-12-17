-- =========================================================
-- 025 删除 dwd_job.last_snapshot_date
-- 背景：016 加这列时预期「观测日」与「快照分区日」可能分叉（补跑/重放）。
--       但当前实现里 dwd_job_snapshot.snapshot_date 直接取 ODS 的 sys_crawl_date，
--       观测日就是快照日；run_dwd 又把同一个值同时写进 last_seen_date 和
--       last_snapshot_date，两列恒等（库内 0 行不一致），属于同一日期两个名字。
-- 处理：只保留 last_seen_date；以后真需要快照分区日时再单独加，不预留占位列。
-- 只跑一次
-- =========================================================

ALTER TABLE dwd_job DROP COLUMN last_snapshot_date;
