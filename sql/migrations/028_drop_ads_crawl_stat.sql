-- 028 删除 ads_crawl_stat：采集统计不谈分层越层，直接不建
--
-- 删的理由（和 024 删 dim_metric 同一条判据）：
--   1. 没有读取方：全仓库只有 process/run_dwd.py 在写（INSERT/DELETE/print），
--      panel/、process/run_ads*.py、任何查询都零引用，是张只写不读的表；
--   2. 数据来源越层：它是 ads_ 表，数据却由 DWD 任务直接从 ods_boss_job_list /
--      ods_boss_job_detail / ods_crawl_log 聚合（跳过 DWD），同时 ADS 表由 DWD 写，
--      分层两条硬约束都违反了（07-数据标准 §二 单向、不跳层）；
--   3. 不是唯一来源：要看某天采了多少、覆盖多少，ods_crawl_log 与 ods_*_job
--      当天去重能直接算出来（补抓候选、覆盖率验收都是这么查的），不需要预聚合表。
--
-- 影响：run_dwd.py 的 build_crawl_stats 与 STAT_SQL 同批删除，DWD 任务不再写任何 ads_ 表。
-- 如果以后面板要展示采集曲线，再按「需求驱动」在 DWD 建采集事实表，不要让 ADS 直连 ODS。

DROP TABLE IF EXISTS ads_crawl_stat;
