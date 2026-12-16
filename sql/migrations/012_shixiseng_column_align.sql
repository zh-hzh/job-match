-- =========================================================
-- 012 实习僧 ODS 列名贴源化 + 补 12 列 + 清理无用 sys 列
-- 原则：
--   1) 业务列名必须等于页面 Nuxt 数据里的键名（h.xxx），不再自己起名
--      —— 否则「贴源」只停留在嘴上，字段对照还得查映射表
--   2) 只保留采集过程真正需要的 sys 列；恒等常量、可推导、冗余的一律删除
-- 只跑一次
-- =========================================================

-- 1. 先把历史文本值规整成数字，再改类型
--    历史行存的是「5天／周」「实习6个月」，而 Nuxt 原文 h.day / h.month 本来就是数字，
--    规整后与原文键语义一致；提取不出数字的清空，避免类型转换失败。
UPDATE ods_shixiseng_job
   SET days_per_week_raw = REGEXP_SUBSTR(days_per_week_raw, '[0-9]+')
 WHERE days_per_week_raw IS NOT NULL AND days_per_week_raw NOT REGEXP '^[0-9]+$';

UPDATE ods_shixiseng_job
   SET intern_duration_raw = REGEXP_SUBSTR(intern_duration_raw, '[0-9]+')
 WHERE intern_duration_raw IS NOT NULL AND intern_duration_raw NOT REGEXP '^[0-9]+$';

UPDATE ods_shixiseng_job SET days_per_week_raw = NULL
 WHERE days_per_week_raw IS NOT NULL AND days_per_week_raw NOT REGEXP '^[0-9]+$';

UPDATE ods_shixiseng_job SET intern_duration_raw = NULL
 WHERE intern_duration_raw IS NOT NULL AND intern_duration_raw NOT REGEXP '^[0-9]+$';

-- 2. 业务列改名 → Nuxt 键名（CHANGE COLUMN 保留原有数据）
ALTER TABLE ods_shixiseng_job
  CHANGE COLUMN title iname VARCHAR(255) NULL COMMENT '岗位名（h.iname）',
  CHANGE COLUMN company cname VARCHAR(255) NULL COMMENT '公司名（h.cname）',
  CHANGE COLUMN city_name city VARCHAR(64) NULL COMMENT '岗位所在城市（h.city）',
  CHANGE COLUMN salary_raw salary_desc VARCHAR(64) NULL COMMENT '薪资原文（h.salary_desc），如 200-250/天',
  CHANGE COLUMN degree_raw degree VARCHAR(32) NULL COMMENT '学历要求（h.degree）',
  CHANGE COLUMN days_per_week_raw day INT NULL COMMENT '每周出勤天数（h.day，原文为数字）',
  CHANGE COLUMN intern_duration_raw month INT NULL COMMENT '实习月数（h.month，原文为数字）',
  CHANGE COLUMN company_scale_raw scale VARCHAR(32) NULL COMMENT '公司规模原文（h.scale），如 150-500人',
  CHANGE COLUMN jd_text info MEDIUMTEXT NULL COMMENT '岗位职责与要求全文（页面正文转纯文本）',
  CHANGE COLUMN refresh_time refresh DATETIME NULL COMMENT '刷新时间（h.refresh）',
  CHANGE COLUMN deadline endtime DATE NULL COMMENT '截止日期（h.endtime）',
  CHANGE COLUMN id sys_id BIGINT UNSIGNED NOT NULL AUTO_INCREMENT COMMENT '自增主键（管道生成）';

-- 2. 新增列（12 个，全部来自 Nuxt 原文键）
ALTER TABLE ods_shixiseng_job
  ADD COLUMN url VARCHAR(1024) NULL COMMENT '岗位链接原文（h.url，带 utm 参数，非拼接）' AFTER job_key,
  ADD COLUMN cuuid VARCHAR(32) NULL COMMENT '公司唯一 ID（h.cuuid）' AFTER address,
  ADD COLUMN company_city VARCHAR(64) NULL COMMENT '公司所在城市（h.company_city），可不同于岗位城市' AFTER cuuid,
  ADD COLUMN lat DECIMAL(10,6) NULL COMMENT '岗位纬度（h.lat）' AFTER company_city,
  ADD COLUMN lng DECIMAL(10,6) NULL COMMENT '岗位经度（h.lng）' AFTER lat,
  ADD COLUMN minsal VARCHAR(16) NULL COMMENT '薪资下限原文（h.minsal），如 200' AFTER salary_desc,
  ADD COLUMN maxsal VARCHAR(16) NULL COMMENT '薪资上限原文（h.maxsal），如 250' AFTER minsal,
  ADD COLUMN chance VARCHAR(64) NULL COMMENT '薪资补充说明（h.chance），如 面议' AFTER maxsal,
  ADD COLUMN stock_status VARCHAR(32) NULL COMMENT '融资阶段（h.stock_status），如 未融资' AFTER scale,
  ADD COLUMN company_status VARCHAR(32) NULL COMMENT '公司状态（h.company_status），如 normal' AFTER stock_status,
  ADD COLUMN delivered_num INT NULL COMMENT '投递人数（h.delivered_num）' AFTER company_status,
  ADD COLUMN attraction TEXT NULL COMMENT '福利/吸引力标签，JSON 数组原文（h.attraction），如 ["生日会","双休"]' AFTER info;

-- 3. 删除用不上的列
--    sys_platform    : 恒等于表名，零信息
--    sys_batch_id    : 可由 sys_crawl_log_id 关联 ods_crawl_log.batch_id 得到，冗余
--    sys_content_hash: 实测 32805 行 32805 个不同值（页面每次都有动态内容），起不到去重作用
--    tags_raw        : 与 attraction 重复，且来自 DOM 拼接而非原文键
ALTER TABLE ods_shixiseng_job
  DROP INDEX idx_platform_job,
  DROP COLUMN sys_batch_id,
  DROP COLUMN sys_platform,
  DROP COLUMN sys_content_hash,
  DROP COLUMN tags_raw,
  ADD KEY idx_job (job_key);

-- 4. 保留列补全/修正注释
ALTER TABLE ods_shixiseng_job
  MODIFY COLUMN job_key VARCHAR(128) NOT NULL COMMENT '岗位标识（从 h.url 提取的 inn_xxx）',
  MODIFY COLUMN sys_crawl_log_id BIGINT UNSIGNED NOT NULL COMMENT '关联 ods_crawl_log.id（产生本条观测的详情请求）',
  MODIFY COLUMN sys_raw_file VARCHAR(512) NULL COMMENT '原文文件路径（HTML 全量落盘，可据此回放）',
  MODIFY COLUMN sys_parser_version VARCHAR(16) NULL COMMENT '解析器版本，重放时区分新旧结果',
  MODIFY COLUMN sys_keyword VARCHAR(64) NULL COMMENT '采集时使用的关键词',
  MODIFY COLUMN sys_city_param VARCHAR(32) NULL COMMENT '采集时传入的城市参数',
  MODIFY COLUMN sys_page_no INT NULL COMMENT '搜索结果第几页',
  MODIFY COLUMN sys_crawl_date DATE NOT NULL COMMENT '抓取日期',
  MODIFY COLUMN sys_created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP COMMENT '入库时间',
  MODIFY COLUMN address VARCHAR(512) NULL COMMENT '详细地址（h.address，不含城市区县）',
  MODIFY COLUMN industry VARCHAR(128) NULL COMMENT '公司行业原文（h.industry），如 广告/传媒/公关/展览',
  MODIFY COLUMN company_info TEXT NULL COMMENT '公司介绍（页面 DOM .com_intro 提取，Nuxt 无对应键）';
