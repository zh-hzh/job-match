-- 迁移：实习僧 ODS 系统列统一 sys_ 前缀（第二批命名统一）
-- 结论：业务列保留平台字段语义，系统列（管道生成）全部加 sys_；
--       主键 id、业务标识 job_key / url 不加前缀。
-- 注意：视图 v_crawl_summary 依赖 batch_id / platform，先删后重建。

DROP VIEW IF EXISTS v_crawl_summary;

ALTER TABLE ods_shixiseng_job
  CHANGE COLUMN batch_id sys_batch_id VARCHAR(32) NOT NULL COMMENT '批次号',
  CHANGE COLUMN platform sys_platform VARCHAR(16) NOT NULL DEFAULT 'shixiseng' COMMENT '平台，固定 shixiseng',
  CHANGE COLUMN raw_file sys_raw_file VARCHAR(512) NULL COMMENT '原文文件路径',
  CHANGE COLUMN content_hash sys_content_hash CHAR(32) NULL COMMENT '行内容MD5',
  CHANGE COLUMN parser_version sys_parser_version VARCHAR(16) NULL COMMENT '解析器版本',
  CHANGE COLUMN crawl_date sys_crawl_date DATE NOT NULL COMMENT '抓取日期',
  CHANGE COLUMN created_at sys_created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP COMMENT '入库时间';

CREATE OR REPLACE VIEW v_crawl_summary AS
SELECT
  l.batch_id,
  l.platform,
  SUM(l.data_type = 'list')   AS list_requests,
  SUM(l.data_type = 'detail') AS detail_requests,
  SUM(l.status = 'success')   AS success_requests,
  SUM(l.status = 'failed')    AS failed_requests,
  SUM(l.status = 'empty')     AS empty_requests,
  COALESCE(j.ods_rows, 0)     AS ods_rows
FROM ods_crawl_log l
LEFT JOIN (
  SELECT batch_id, platform, COUNT(*) AS ods_rows
  FROM (
    SELECT sys_batch_id AS batch_id, 'boss' AS platform FROM ods_boss_job_list
    UNION ALL
    SELECT sys_batch_id, 'boss' FROM ods_boss_job_detail
    UNION ALL
    SELECT sys_batch_id, sys_platform FROM ods_shixiseng_job
  ) x
  GROUP BY batch_id, platform
) j ON j.batch_id = l.batch_id AND j.platform = l.platform
GROUP BY l.batch_id, l.platform, j.ods_rows;
