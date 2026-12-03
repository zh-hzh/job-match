-- 项目：Boss和实习僧招聘（job-match）
-- 阶段：ODS（贴源层）
-- 说明：只建 ODS 三张表；DWD/ADS 等 ODS 跑通后再单独设计。
-- 兼容：MySQL 5.7+，utf8mb4，InnoDB。

-- 按需先建库：
-- CREATE DATABASE IF NOT EXISTS job_match
--   DEFAULT CHARACTER SET utf8mb4
--   COLLATE utf8mb4_unicode_ci;
-- USE job_match;

-- ------------------------------------------------------------
-- 1. 抓取请求台账
--    一次请求一行（列表页 / 详情页），用于血缘、重放、对账、增量重试。
-- ------------------------------------------------------------
CREATE TABLE IF NOT EXISTS ods_crawl_log (
  id              BIGINT UNSIGNED NOT NULL AUTO_INCREMENT COMMENT '主键',
  batch_id        VARCHAR(32)     NOT NULL COMMENT '一次运行的批次号',
  platform        VARCHAR(16)     NOT NULL COMMENT '平台：boss/shixiseng/zhaopin',
  data_type       VARCHAR(16)     NOT NULL COMMENT '请求类型：list=列表页/搜索接口，一次返回多个岗位摘要；detail=详情页/详情接口，一次返回一个岗位的完整JD和HR',
  keyword         VARCHAR(128)    NULL COMMENT '搜索关键词',
  city_param      VARCHAR(64)     NULL COMMENT '采集城市参数，如 全国/上海，不是岗位实际城市',
  job_type_param  VARCHAR(16)     NULL COMMENT '采集岗位类型：实习/全职',
  page_no         INT             NULL COMMENT '页码',
  url             VARCHAR(1024)   NULL COMMENT '请求地址',
  file_path       VARCHAR(512)    NULL COMMENT '原文文件相对路径',
  content_hash    CHAR(32)        NULL COMMENT '原文MD5',
  http_status     INT             NULL COMMENT 'HTTP状态码',
  status          VARCHAR(16)     NOT NULL DEFAULT 'success' COMMENT '业务结果：success=成功且有数据，empty=成功但0条，failed=失败',
  error_msg       VARCHAR(255)    NULL COMMENT '失败原因，如403风控、超时、登录失效',
  fetched_at      DATETIME        NULL COMMENT '抓取时间',
  created_at      DATETIME        NOT NULL DEFAULT CURRENT_TIMESTAMP COMMENT '入库时间',
  PRIMARY KEY (id),
  KEY idx_batch_platform (batch_id, platform),
  KEY idx_fetched_at (fetched_at),
  KEY idx_status (status)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci COMMENT='抓取请求台账';

-- ------------------------------------------------------------
-- 2. BOSS 岗位贴源表
--    只存 BOSS 真实提供的字段，不掺实习僧字段，不拆分薪资/经验。
--    一个岗位一次观测一行：列表摘要、详情补全各一行，等 DWD 合并。
-- ------------------------------------------------------------
CREATE TABLE IF NOT EXISTS ods_boss_job (
  id              BIGINT UNSIGNED NOT NULL AUTO_INCREMENT COMMENT '主键',
  crawl_log_id    BIGINT UNSIGNED NOT NULL COMMENT '关联 ods_crawl_log.id',
  batch_id        VARCHAR(32)     NOT NULL COMMENT '批次号',
  platform        VARCHAR(16)     NOT NULL DEFAULT 'boss' COMMENT '平台，固定 boss',
  job_key         VARCHAR(128)    NOT NULL COMMENT '从岗位链接提取的岗位键',
  url             VARCHAR(1024)   NULL COMMENT '岗位链接',
  raw_file        VARCHAR(512)    NULL COMMENT '原文文件路径',
  content_hash    CHAR(32)        NULL COMMENT '行内容MD5',
  parser_version  VARCHAR(16)     NULL COMMENT '解析器版本',
  crawl_date      DATE            NOT NULL COMMENT '抓取日期',
  created_at      DATETIME        NOT NULL DEFAULT CURRENT_TIMESTAMP COMMENT '入库时间',
  -- 岗位基本信息
  title           VARCHAR(255)    NULL COMMENT '职位名称',
  city_name       VARCHAR(64)     NULL COMMENT '城市',
  area            VARCHAR(64)     NULL COMMENT '区县',
  business_area   VARCHAR(128)    NULL COMMENT '商圈',
  address         VARCHAR(512)    NULL COMMENT '详细地址',
  company         VARCHAR(255)    NULL COMMENT '公司名',
  -- 薪资 / 经验 / 学历
  salary_raw      VARCHAR(64)     NULL COMMENT '薪资原文，如 15-16K',
  experience_raw  VARCHAR(64)     NULL COMMENT '经验原文，如 1年以内',
  degree_raw      VARCHAR(32)     NULL COMMENT '学历原文，如 本科',
  -- 实习条件（BOSS 列表 daysPerWeekDesc / leastMonthDesc）
  days_per_week_raw   VARCHAR(32) NULL COMMENT '每周天数原文，如 5天/周',
  intern_duration_raw VARCHAR(32) NULL COMMENT '实习时长原文，如 3个月',
  -- 公司画像
  industry        VARCHAR(128)    NULL COMMENT '领域',
  company_stage   VARCHAR(64)     NULL COMMENT '融资阶段/性质',
  company_scale   VARCHAR(32)     NULL COMMENT '公司规模',
  -- 标签与正文
  skills_raw      TEXT            NULL COMMENT '技能标签，空格分隔',
  welfare_raw     TEXT            NULL COMMENT '福利标签',
  location_raw    VARCHAR(255)    NULL COMMENT 'GPS坐标字符串',
  jd_text         MEDIUMTEXT      NULL COMMENT '岗位职责和要求全文',
  company_info    TEXT            NULL COMMENT '公司介绍',
  -- 状态
  is_invalid      VARCHAR(8)      NULL COMMENT '是否已失效：是/否',
  is_proxy_hire   VARCHAR(8)      NULL COMMENT '是否代招：是/否',
  -- HR 信息
  hr_active       VARCHAR(32)     NULL COMMENT 'HR活跃度',
  hr_online       VARCHAR(8)      NULL COMMENT 'HR是否在线：是/否',
  hr_title        VARCHAR(64)     NULL COMMENT 'HR职位',
  hr_name         VARCHAR(64)     NULL COMMENT 'HR姓名，如 李女士',
  hr_company      VARCHAR(255)    NULL COMMENT 'HR所属公司，可识别代招/猎头',
  PRIMARY KEY (id),
  KEY idx_crawl_log (crawl_log_id),
  KEY idx_platform_job (platform, job_key),
  UNIQUE KEY uk_crawl_job (crawl_log_id, job_key),
  KEY idx_crawl_date (crawl_date)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci COMMENT='BOSS岗位贴源表';

-- ------------------------------------------------------------
-- 3. 实习僧岗位贴源表
--    只存实习僧真实提供的字段；没有 HR、领域、规模等列。
--    「经验」拆成每周天数和实习时长两列原样存，合并在 DWD。
-- ------------------------------------------------------------
CREATE TABLE IF NOT EXISTS ods_shixiseng_job (
  id                  BIGINT UNSIGNED NOT NULL AUTO_INCREMENT COMMENT '主键',
  crawl_log_id        BIGINT UNSIGNED NOT NULL COMMENT '关联 ods_crawl_log.id',
  batch_id            VARCHAR(32)     NOT NULL COMMENT '批次号',
  platform            VARCHAR(16)     NOT NULL DEFAULT 'shixiseng' COMMENT '平台，固定 shixiseng',
  job_key             VARCHAR(128)    NOT NULL COMMENT '从岗位链接提取的岗位键',
  url                 VARCHAR(1024)   NULL COMMENT '岗位链接',
  raw_file            VARCHAR(512)    NULL COMMENT '原文文件路径',
  content_hash        CHAR(32)        NULL COMMENT '行内容MD5',
  parser_version      VARCHAR(16)     NULL COMMENT '解析器版本',
  crawl_date          DATE            NOT NULL COMMENT '抓取日期',
  created_at          DATETIME        NOT NULL DEFAULT CURRENT_TIMESTAMP COMMENT '入库时间',
  -- 岗位基本信息
  title               VARCHAR(255)    NULL COMMENT '职位名称',
  city_name           VARCHAR(64)     NULL COMMENT '城市',
  area                VARCHAR(64)     NULL COMMENT '区县（修复 .job_city 解析后写入）',
  address             VARCHAR(512)    NULL COMMENT '详细地址（修复 .job_city 解析后写入）',
  company             VARCHAR(255)    NULL COMMENT '公司名',
  -- 薪资 / 实习要求 / 学历
  salary_raw          VARCHAR(64)     NULL COMMENT '薪资原文，如 100-120/天',
  days_per_week_raw   VARCHAR(32)     NULL COMMENT '每周天数原文，如 5天／周',
  intern_duration_raw VARCHAR(32)     NULL COMMENT '实习时长原文，如 实习6个月',
  degree_raw          VARCHAR(32)     NULL COMMENT '学历原文',
  -- 标签与正文
  skills_raw          TEXT            NULL COMMENT '技能标签，逗号分隔（平台无技能区块，通常为空）',
  welfare_raw         TEXT            NULL COMMENT '福利标签，逗号分隔',
  jd_text             MEDIUMTEXT      NULL COMMENT '岗位职责和要求全文',
  company_info        TEXT            NULL COMMENT '公司介绍',
  -- 时间
  refresh_time        DATETIME        NULL COMMENT '刷新时间，如 2026-08-17 14:39:34',
  deadline            DATE            NULL COMMENT '截止日期，如 2027-08-18',
  PRIMARY KEY (id),
  KEY idx_crawl_log (crawl_log_id),
  KEY idx_platform_job (platform, job_key),
  UNIQUE KEY uk_crawl_job (crawl_log_id, job_key),
  KEY idx_crawl_date (crawl_date)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci COMMENT='实习僧岗位贴源表';

-- ------------------------------------------------------------
-- 4. 运维视图：批次汇总
--    只读视图，给人看「这次请求了多少、成功多少、ODS 有多少行」。
--    派生统计不写回 ODS 表。
-- ------------------------------------------------------------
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
    SELECT batch_id, platform FROM ods_boss_job
    UNION ALL
    SELECT batch_id, platform FROM ods_shixiseng_job
  ) x
  GROUP BY batch_id, platform
) j ON j.batch_id = l.batch_id AND j.platform = l.platform
GROUP BY l.batch_id, l.platform, j.ods_rows;

-- ------------------------------------------------------------
-- 5. DIM：城市维度
--    平台只给 city_name，不告诉「哪个城市优先」。
--    优先级是业务规则，单独放一张维表，匹配时 join。
-- ------------------------------------------------------------
CREATE TABLE IF NOT EXISTS dim_city (
  city_name VARCHAR(64) NOT NULL COMMENT '城市名，与 ODS.city_name 对齐',
  province  VARCHAR(32) NOT NULL COMMENT '省份',
  tier      TINYINT     NOT NULL DEFAULT 3 COMMENT '1核心 2可接受 3不投',
  PRIMARY KEY (city_name),
  KEY idx_tier (tier)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci COMMENT='城市维度：优先级分层';

INSERT INTO dim_city (city_name, province, tier) VALUES
  ('徐州','江苏',1), ('苏州','江苏',1), ('南京','江苏',1), ('上海','上海',1),
  ('无锡','江苏',2), ('常州','江苏',2), ('南通','江苏',2), ('扬州','江苏',2),
  ('镇江','江苏',2), ('泰州','江苏',2), ('盐城','江苏',2), ('淮安','江苏',2),
  ('连云港','江苏',2), ('宿迁','江苏',2), ('杭州','浙江',2)
ON DUPLICATE KEY UPDATE province = VALUES(province), tier = VALUES(tier);

-- ------------------------------------------------------------
-- 6. DWD：岗位当前态
--    粒度：一个 (platform, job_key) 一行。
--    平台特有字段可空：BOSS 有 HR/规模，实习僧有天数/时长/截止日期。
-- ------------------------------------------------------------
CREATE TABLE IF NOT EXISTS dwd_job (
  id                  BIGINT UNSIGNED AUTO_INCREMENT PRIMARY KEY COMMENT '技术主键',
  platform            VARCHAR(16)  NOT NULL COMMENT 'boss/shixiseng',
  job_key             VARCHAR(128) NOT NULL COMMENT '平台岗位ID',
  url                 VARCHAR(1024) NULL COMMENT '岗位链接，投递用',
  title               VARCHAR(255) NULL COMMENT '岗位标题',
  company             VARCHAR(255) NULL COMMENT '公司名',
  city_name           VARCHAR(64)  NULL COMMENT '城市',
  job_type            VARCHAR(16)  NULL COMMENT '实习/全职',
  salary_raw          VARCHAR(64)  NULL COMMENT '薪资原文',
  salary_type         VARCHAR(16)  NULL COMMENT '月/日/时/面议',
  salary_min          INT          NULL COMMENT '原单位下限',
  salary_max          INT          NULL COMMENT '原单位上限',
  salary_monthly_min  INT          NULL COMMENT '折算月薪下限',
  salary_monthly_max  INT          NULL COMMENT '折算月薪上限',
  exp_min_years       DECIMAL(4,1) NULL COMMENT '经验下限（年）',
  days_per_week       TINYINT      NULL COMMENT '实习每周天数',
  intern_duration_months TINYINT   NULL COMMENT '实习时长（月）',
  degree_level        TINYINT      NULL COMMENT '0不限 1大专 2本科 3硕士 4博士',
  skills_raw          TEXT         NULL COMMENT '技能标签原文',
  jd_text             MEDIUMTEXT   NULL COMMENT 'JD全文',
  hr_name             VARCHAR(64)  NULL COMMENT 'HR姓名原文',
  hr_gender           VARCHAR(8)   NULL COMMENT 'female/male/unknown',
  hr_name_base        VARCHAR(32)  NULL COMMENT '去掉女士/先生后的姓名',
  hr_title            VARCHAR(64)  NULL COMMENT 'HR职位',
  hr_active           VARCHAR(32)  NULL COMMENT 'HR活跃度',
  company_size_level  TINYINT      NULL COMMENT '0未知 1小 2中 3大',
  is_proxy_hire       VARCHAR(8)   NULL COMMENT '是否代招',
  deadline            DATE         NULL COMMENT '实习截止日期',
  first_seen_date     DATE         NULL COMMENT '首次发现',
  last_seen_date      DATE         NULL COMMENT '最近发现',
  is_active           TINYINT      NOT NULL DEFAULT 1 COMMENT '1在架 0失效/7天未见',
  address             VARCHAR(512) NULL COMMENT '详细地址',
  last_crawl_log_id   BIGINT UNSIGNED NULL COMMENT '最新一次观测的 crawl_log.id',
  updated_at          DATETIME     NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP COMMENT '更新时间',
  UNIQUE KEY uk_platform_job (platform, job_key),
  KEY idx_city (city_name),
  KEY idx_job_type (job_type),
  KEY idx_degree (degree_level),
  KEY idx_company_size (company_size_level),
  KEY idx_salary_monthly (salary_monthly_min),
  KEY idx_active (is_active),
  KEY idx_deadline (deadline)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci COMMENT='DWD岗位当前态';

-- ------------------------------------------------------------
-- 7. DWD：岗位每日快照
--    粒度：一个 (snapshot_date, platform, job_key) 一行。
--    每天从 dwd_job 的活跃岗位复制分析字段，不存 JD/技能/地址。
-- ------------------------------------------------------------
CREATE TABLE IF NOT EXISTS dwd_job_snapshot (
  id                      BIGINT UNSIGNED AUTO_INCREMENT PRIMARY KEY,
  snapshot_date           DATE         NOT NULL COMMENT '快照日期',
  platform                VARCHAR(16)  NOT NULL COMMENT '来源平台 boss/shixiseng',
  job_key                 VARCHAR(128) NOT NULL COMMENT '平台岗位ID',
  title                   VARCHAR(255) NULL COMMENT '岗位标题',
  company                 VARCHAR(255) NULL COMMENT '公司名',
  city_name               VARCHAR(64)  NULL COMMENT '城市',
  job_type                VARCHAR(16)  NULL COMMENT '实习/全职',
  salary_type             VARCHAR(16)  NULL COMMENT '月/日/时/面议',
  salary_min              INT          NULL COMMENT '原单位下限',
  salary_max              INT          NULL COMMENT '原单位上限',
  salary_monthly_min      INT          NULL COMMENT '折算月薪下限',
  salary_monthly_max      INT          NULL COMMENT '折算月薪上限',
  exp_min_years           DECIMAL(4,1) NULL COMMENT '经验下限（年）',
  days_per_week           TINYINT      NULL COMMENT '实习每周天数',
  intern_duration_months  TINYINT      NULL COMMENT '实习时长（月）',
  degree_level            TINYINT      NULL COMMENT '0不限 1大专 2本科 3硕士 4博士',
  company_size_level      TINYINT      NULL COMMENT '0未知 1小 2中 3大',
  is_active               TINYINT      NULL COMMENT '1在架 0失效/7天未见',
  is_new                  TINYINT      NULL COMMENT '1=first_seen_date为当天',
  UNIQUE KEY uk_snapshot (snapshot_date, platform, job_key),
  KEY idx_snapshot_date (snapshot_date)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci COMMENT='DWD岗位每日快照';
