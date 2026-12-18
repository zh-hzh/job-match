-- =========================================================
-- 026 BOSS 详情表改为「一次抓取一行」，历史不覆盖
-- 背景：原来主键 (encryptId, sys_crawl_date)，同一天重抓会 UPSERT 覆盖整行，
--       同一天更早那次观测的原文路径、哈希、抓取时间、JD 原文都丢了；
--       `sys_trigger_list_id` 写着「首次触发」却被反复重算。
-- 目标：贴源 + 留史——每次详情请求一行，sys 列只描述「那一次抓取」。
-- 做法：
--   - 加自增主键 sys_id
--   - 唯一键改为 sys_crawl_log_id（一次 detail 请求一行；重放同一批幂等）
--   - 保留 (encryptId, sys_crawl_date) 索引供按天/按岗位查询
-- 只跑一次
-- =========================================================

ALTER TABLE ods_boss_job_detail
  DROP PRIMARY KEY,
  ADD COLUMN sys_id BIGINT UNSIGNED NOT NULL AUTO_INCREMENT
      COMMENT '自增主键，一次详情抓取一行' FIRST,
  ADD PRIMARY KEY (sys_id),
  ADD UNIQUE KEY uk_crawl_log (sys_crawl_log_id),
  ADD KEY idx_job_date (encryptId, sys_crawl_date),
  ADD KEY idx_job_fetch (encryptId, sys_fetched_at),
  COMMENT = 'BOSS岗位详情贴源表（一行=一次详情抓取，历史不覆盖）';

-- 注释同步：这三列的语义随「不覆盖」变了
ALTER TABLE ods_boss_job_detail
  MODIFY COLUMN sys_trigger_list_id BIGINT UNSIGNED NULL
      COMMENT '触发本次抓取的列表行 sys_id（同日多批次以最后一次为准）',
  MODIFY COLUMN sys_fetched_at DATETIME NULL
      COMMENT '本次抓取时间（一次抓取一行，不覆盖历史）',
  MODIFY COLUMN sys_crawl_log_id BIGINT UNSIGNED NULL
      COMMENT '产生这一行的 detail 请求，关联 ods_crawl_log.id；唯一键';
