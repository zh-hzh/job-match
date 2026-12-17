-- 023 同步表/列注释到 schema.sql（纯注释，不改结构、不动数据）
-- 起因：014/015/016/022 等迁移只改了结构，没同步注释，库里还留着旧口径，查表时容易误读

ALTER TABLE ads_application MODIFY COLUMN `status` varchar(16) NOT NULL DEFAULT '待确认' COMMENT '待确认/待投递/待打招呼/已投递/已打招呼/失败/面试/结束/已忽略';
ALTER TABLE ads_crawl_stat COMMENT='采集运行统计';
ALTER TABLE ads_crawl_stat MODIFY COLUMN `batch_count` int NOT NULL DEFAULT '0' COMMENT '本次运行包含的关键词/城市批次数';
ALTER TABLE ads_crawl_stat MODIFY COLUMN `crawl_date` date NOT NULL COMMENT '采集日期';
ALTER TABLE ads_crawl_stat MODIFY COLUMN `duplicate_rows` int NOT NULL DEFAULT '0' COMMENT '重复行数 = raw_rows - unique_jobs';
ALTER TABLE ads_crawl_stat MODIFY COLUMN `duration_seconds` int NULL COMMENT '本次运行耗时（秒）';
ALTER TABLE ads_crawl_stat MODIFY COLUMN `failed_requests` int NOT NULL DEFAULT '0' COMMENT '失败的请求数';
ALTER TABLE ads_crawl_stat MODIFY COLUMN `finished_at` datetime NULL COMMENT '最晚抓取时间';
ALTER TABLE ads_crawl_stat MODIFY COLUMN `invalid_jobs` int NOT NULL DEFAULT '0' COMMENT '本次岗位中当前已失效的数量';
ALTER TABLE ads_crawl_stat MODIFY COLUMN `new_jobs` int NOT NULL DEFAULT '0' COMMENT '首次出现的岗位数';
ALTER TABLE ads_crawl_stat MODIFY COLUMN `platform` varchar(16) NOT NULL COMMENT '平台 boss/shixiseng';
ALTER TABLE ads_crawl_stat MODIFY COLUMN `raw_rows` int NOT NULL DEFAULT '0' COMMENT '抓取到的岗位行数（含重复）';
ALTER TABLE ads_crawl_stat MODIFY COLUMN `run_id` varchar(32) NOT NULL COMMENT '采集运行号（按批次时间聚合）';
ALTER TABLE ads_crawl_stat MODIFY COLUMN `started_at` datetime NULL COMMENT '最早抓取时间';
ALTER TABLE ads_crawl_stat MODIFY COLUMN `unique_jobs` int NOT NULL DEFAULT '0' COMMENT '去重后的岗位数';
ALTER TABLE ads_crawl_stat MODIFY COLUMN `updated_jobs` int NOT NULL DEFAULT '0' COMMENT '之前出现过、本次再次出现的岗位数';
ALTER TABLE ads_job_eval MODIFY COLUMN `salary_ok` tinyint NULL COMMENT '1=日薪上限达标 0=未达标 NULL未知，仅展示不参与筛选';
ALTER TABLE dim_city COMMENT='城市维度：档位表示「去该城市的居住成本」，范围由 in_scope 表达，不表示当地岗位数量';
ALTER TABLE dim_city MODIFY COLUMN `in_scope` tinyint NOT NULL DEFAULT '1' COMMENT '是否在投递范围：1=投 0=明确不去。不在本表登记的城市按不投处理';
ALTER TABLE dim_city MODIFY COLUMN `tier` tinyint NOT NULL DEFAULT '0' COMMENT '居住成本档：1=可住家通勤(徐州) 2=合租≤900 3=合租900-1800 4=合租>1800 0=不去。只表示居住成本，不含岗位数量与城市好坏';
ALTER TABLE dwd_job MODIFY COLUMN `address` varchar(512) NULL COMMENT '详细地址（仅 BOSS 详情）';
ALTER TABLE dwd_job MODIFY COLUMN `first_seen_date` date NULL COMMENT '首次出现（最早快照日）';
ALTER TABLE dwd_job MODIFY COLUMN `is_proxy_hire` varchar(8) NULL COMMENT '是否代招：是/否';
ALTER TABLE dwd_job MODIFY COLUMN `last_seen_date` date NULL COMMENT '最近出现（最新快照日）';
ALTER TABLE ods_boss_job_detail COMMENT='BOSS岗位详情贴源表（一行=一个岗位一天）';
