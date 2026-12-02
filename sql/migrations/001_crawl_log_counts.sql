-- 迁移：ods_crawl_log.job_count → candidate_count + fetched_count
-- 适用：已经用旧版 schema.sql 建过表、且想保留现有数据的库。
-- 新库直接执行 schema.sql 即可，不需要跑这个。
--
-- 语义：
--   candidate_count  list = 本页解析出的候选岗位数；detail = NULL
--   fetched_count    list = 本页实际发起详情请求的数量；detail = 1（发起即记 1，成功与否看 status）

ALTER TABLE ods_crawl_log
  CHANGE COLUMN job_count candidate_count INT NULL DEFAULT NULL
    COMMENT '候选数：list=本页解析出的岗位数；detail=NULL',
  ADD COLUMN fetched_count INT NOT NULL DEFAULT 0
    COMMENT '实际发起抓取数：list=本页发起的详情请求数；detail=1（成功与否看 status）'
    AFTER candidate_count;

-- 旧数据回填：
-- detail 行没有候选数；每条 detail 都算发起了一次抓取。
UPDATE ods_crawl_log SET candidate_count = NULL WHERE data_type = 'detail';
UPDATE ods_crawl_log SET fetched_count = 1 WHERE data_type = 'detail';

-- list 行的 fetched_count 无法从旧数据反推（旧表没有记录 limit），保持 0。
-- 测试数据建议直接清空重爬：
-- TRUNCATE TABLE ods_crawl_log;
