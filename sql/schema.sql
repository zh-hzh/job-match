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
--    列表行有 area/商圈/实习天数，没有 address/JD；详情行有 address/JD，没有 area/商圈。
--    单看 ODS 会出现「同一岗位一行有、一行没有」，这是接口差异，不是漏写；按岗位看请用 DWD。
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
  area            VARCHAR(64)     NULL COMMENT '区县（仅列表接口 areaDistrict）',
  business_area   VARCHAR(128)    NULL COMMENT '商圈（仅列表接口 businessDistrict）',
  address         VARCHAR(512)    NULL COMMENT '详细地址（仅详情接口 jobInfo.address）',
  company         VARCHAR(255)    NULL COMMENT '公司名',
  -- 薪资 / 经验 / 学历
  salary_raw      VARCHAR(64)     NULL COMMENT '薪资原文，如 15-16K',
  experience_raw  VARCHAR(64)     NULL COMMENT '经验原文，如 1年以内',
  degree_raw      VARCHAR(32)     NULL COMMENT '学历原文，如 本科',
  job_type_raw    VARCHAR(16)     NULL COMMENT '平台岗位类型原始值 jobType（0社招，4实习，5校招/应届；校招需结合标题判断是否实习）',
  -- 实习条件（BOSS 列表 daysPerWeekDesc / leastMonthDesc）
  days_per_week_raw   VARCHAR(32) NULL COMMENT '每周天数原文，如 5天/周（仅列表接口 daysPerWeekDesc）',
  intern_duration_raw VARCHAR(32) NULL COMMENT '实习时长原文，如 3个月（仅列表接口 leastMonthDesc）',
  -- 公司画像
  industry        VARCHAR(128)    NULL COMMENT '领域',
  company_stage   VARCHAR(64)     NULL COMMENT '融资阶段/性质',
  company_scale   VARCHAR(32)     NULL COMMENT '公司规模',
  -- 标签与正文
  skills_raw      TEXT            NULL COMMENT '技能标签，空格分隔（列表 skills / 详情 showSkills）',
  welfare_raw     TEXT            NULL COMMENT '福利标签（列表 welfareList / 详情 brandComInfo.labels）',
  location_raw    VARCHAR(255)    NULL COMMENT 'GPS坐标字符串（列表 gps / 详情经纬度）',
  jd_text         MEDIUMTEXT      NULL COMMENT '岗位职责和要求全文（仅详情接口 postDescription）',
  company_info    TEXT            NULL COMMENT '公司介绍（仅详情接口 brandComInfo）',
  -- 状态
  is_invalid      VARCHAR(8)      NULL COMMENT '是否已失效：是/否（列表 jobValidStatus / 详情 invalidStatus）',
  is_proxy_hire   VARCHAR(8)      NULL COMMENT '是否代招：是/否（列表 proxyJob / 详情 proxyJob）',
  -- HR 信息
  hr_active       VARCHAR(32)     NULL COMMENT 'HR活跃度（仅详情接口 bossInfo.activeTimeDesc）',
  hr_online       VARCHAR(8)      NULL COMMENT 'HR是否在线：是/否（列表 bossOnline / 详情 bossInfo.bossOnline）',
  hr_title        VARCHAR(64)     NULL COMMENT 'HR职位（列表 bossTitle / 详情 bossInfo.title）',
  hr_name         VARCHAR(64)     NULL COMMENT 'HR姓名，如 李女士（列表 bossName / 详情 bossInfo.name）',
  hr_company      VARCHAR(255)    NULL COMMENT 'HR所属公司（列表 brandName / 详情 bossInfo.brandName）',
  PRIMARY KEY (id),
  KEY idx_crawl_log (crawl_log_id),
  KEY idx_platform_job (platform, job_key),
  UNIQUE KEY uk_crawl_job (crawl_log_id, job_key),
  KEY idx_crawl_date (crawl_date)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci COMMENT='BOSS岗位贴源表';

-- ------------------------------------------------------------
-- 3. 实习僧岗位贴源表
--    只存实习僧真实提供的字段；没有 HR、领域等列。
--    公司规模原文存 company_scale_raw，来自 Nuxt SSR 的 scale 字段。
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
  address             VARCHAR(512)    NULL COMMENT '详细地址（详情接口 .job_city 原文，不拆区县）',
  company             VARCHAR(255)    NULL COMMENT '公司名',
  company_scale_raw   VARCHAR(32)     NULL COMMENT '公司规模原文，如 2000人以上',
  -- 薪资 / 实习要求 / 学历
  salary_raw          VARCHAR(64)     NULL COMMENT '薪资原文，如 100-120/天',
  days_per_week_raw   VARCHAR(32)     NULL COMMENT '每周天数原文，如 5天／周',
  intern_duration_raw VARCHAR(32)     NULL COMMENT '实习时长原文，如 实习6个月',
  degree_raw          VARCHAR(32)     NULL COMMENT '学历原文',
  -- 标签与正文
  tags_raw            TEXT            NULL COMMENT '标签原文，逗号分隔（技能/福利/方向混合，平台无类型标记）',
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
  ('连云港','江苏',2), ('宿迁','江苏',2), ('杭州','浙江',2),
  ('全国','全国',2)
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
  job_type            VARCHAR(16)  NULL COMMENT '实习/全职/兼职',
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
  hr_name             VARCHAR(64)  NULL COMMENT 'HR姓名原文（仅 BOSS；实习僧为 NULL）',
  hr_gender           VARCHAR(8)   NULL COMMENT 'female/male/unknown（仅 BOSS；实习僧为 NULL）',
  hr_name_base        VARCHAR(32)  NULL COMMENT '去掉女士/先生后的姓名（仅 BOSS；实习僧为 NULL）',
  hr_title            VARCHAR(64)  NULL COMMENT 'HR职位（仅 BOSS；实习僧为 NULL）',
  hr_active           VARCHAR(32)  NULL COMMENT 'HR活跃度（仅 BOSS；实习僧为 NULL）',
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
  id                      BIGINT UNSIGNED AUTO_INCREMENT PRIMARY KEY COMMENT '技术主键',
  snapshot_date           DATE         NOT NULL COMMENT '快照日期',
  platform                VARCHAR(16)  NOT NULL COMMENT '来源平台 boss/shixiseng',
  job_key                 VARCHAR(128) NOT NULL COMMENT '平台岗位ID',
  title                   VARCHAR(255) NULL COMMENT '岗位标题',
  company                 VARCHAR(255) NULL COMMENT '公司名',
  city_name               VARCHAR(64)  NULL COMMENT '城市',
  job_type                VARCHAR(16)  NULL COMMENT '实习/全职/兼职',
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

-- ------------------------------------------------------------
-- 8. ADS：岗位筛选评估结果
--    粒度：一个 (run_id, platform, job_key) 一行。
--    run_id 标识一次评估运行；同一天重跑也追加，不覆盖历史。
--    保留通过和拒绝记录，便于复盘误杀和调整规则。
-- ------------------------------------------------------------
CREATE TABLE IF NOT EXISTS ads_job_eval (
  id                      BIGINT UNSIGNED AUTO_INCREMENT PRIMARY KEY COMMENT '技术主键',
  run_id                  VARCHAR(32)  NOT NULL COMMENT 'ADS评估运行ID，格式 YYYYMMDD_HHMMSS_随机4位',
  batch_date              DATE         NOT NULL COMMENT '评估批次日期',
  platform                VARCHAR(16)  NOT NULL COMMENT '来源平台 boss/shixiseng',
  job_key                 VARCHAR(128) NOT NULL COMMENT '平台岗位ID',
  title                   VARCHAR(255) NULL COMMENT '岗位标题',
  company                 VARCHAR(255) NULL COMMENT '公司名',
  city_name               VARCHAR(64)  NULL COMMENT '城市',
  city_tier               TINYINT      NULL COMMENT '1核心 2可接受 3不投',
  salary_raw              VARCHAR(64)  NULL COMMENT '薪资原文',
  salary_type             VARCHAR(16)  NULL COMMENT '月/日/时/面议',
  salary_daily            DECIMAL(10,2) NULL COMMENT '折算日薪下限',
  salary_ok               TINYINT      NULL COMMENT '1=日薪上限达标 0=未达标 NULL未知，仅展示不参与筛选',
  salary_unknown          TINYINT      NOT NULL DEFAULT 0 COMMENT '1=面议或无法折算',
  degree_level            TINYINT      NULL COMMENT '0不限 1大专 2本科 3硕士 4博士',
  degree_ok               TINYINT      NULL COMMENT '1可投 0不可投',
  days_per_week           TINYINT      NULL COMMENT '实习每周天数',
  intern_duration_months  TINYINT      NULL COMMENT '实习时长（月）',
  hr_name                 VARCHAR(64)  NULL COMMENT 'HR姓名（仅 BOSS）',
  hr_title                VARCHAR(64)  NULL COMMENT 'HR职位（仅 BOSS）',
  hr_active               VARCHAR(32)  NULL COMMENT 'HR活跃度（仅 BOSS）',
  company_size_level      TINYINT      NULL COMMENT '0未知 1小 2中 3大',
  skills_raw              TEXT         NULL COMMENT 'DWD技能标签',
  skill_hits              INT          NOT NULL DEFAULT 0 COMMENT '命中简历技能数',
  direction_tag           VARCHAR(32)  NULL COMMENT '数据开发/数据仓库/ETL/数据工程/噪声等',
  pass_flag               TINYINT      NOT NULL DEFAULT 0 COMMENT '1通过 0拒绝',
  needs_manual            TINYINT      NOT NULL DEFAULT 0 COMMENT '1需人工确认',
  reject_stage            VARCHAR(16)  NULL COMMENT 'hard/direction/manual',
  reject_reason           VARCHAR(255) NULL COMMENT '拒绝或待确认原因',
  score                   DECIMAL(5,1) NOT NULL DEFAULT 0 COMMENT '软排序总分',
  score_breakdown         JSON         NULL COMMENT '各维度得分明细',
  rank_no                 INT          NULL COMMENT '同批通过岗位排名',
  url                     VARCHAR(1024) NULL COMMENT '岗位链接',
  deadline                DATE         NULL COMMENT '截止日期',
  first_seen_date         DATE         NULL COMMENT '首次发现',
  last_seen_date          DATE         NULL COMMENT '最近发现',
  rule_version            VARCHAR(16)  NOT NULL COMMENT '筛选规则版本',
  created_at              DATETIME     NOT NULL DEFAULT CURRENT_TIMESTAMP COMMENT '创建时间',
  updated_at              DATETIME     NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP COMMENT '更新时间',
  UNIQUE KEY uk_run_job (run_id, platform, job_key),
  KEY idx_eval_pass (run_id, pass_flag, score),
  KEY idx_eval_batch (batch_date, run_id),
  KEY idx_eval_city (city_name),
  KEY idx_eval_rule (rule_version)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci COMMENT='ADS岗位筛选评估结果';

-- ------------------------------------------------------------
-- 9. ADS：投递记录
--    粒度：一个 (platform, job_key) 一行，防止重复投递。
--    投递事实不可重建，不随筛选结果重跑而覆盖。
-- ------------------------------------------------------------
CREATE TABLE IF NOT EXISTS ads_application (
  id               BIGINT UNSIGNED AUTO_INCREMENT PRIMARY KEY COMMENT '技术主键',
  platform         VARCHAR(16)  NOT NULL COMMENT '来源平台 boss/shixiseng',
  job_key          VARCHAR(128) NOT NULL COMMENT '平台岗位ID',
  pool_batch_date  DATE         NULL COMMENT '来自哪一批筛选结果',
  pool_run_id      VARCHAR(32)  NULL COMMENT '来自哪一次 ADS 评估运行',
  title            VARCHAR(255) NULL COMMENT '岗位标题快照',
  company          VARCHAR(255) NULL COMMENT '公司名快照',
  city_name        VARCHAR(64)  NULL COMMENT '城市快照',
  url              VARCHAR(1024) NULL COMMENT '岗位链接快照',
  salary_raw       VARCHAR(64)  NULL COMMENT '薪资快照',
  score            DECIMAL(5,1) NULL COMMENT '筛选时的分数',
  status           VARCHAR(16)  NOT NULL DEFAULT '待确认' COMMENT '待确认/待投递/待打招呼/已投递/已打招呼/失败/面试/结束/已忽略',
  source           VARCHAR(16)  NOT NULL DEFAULT 'manual' COMMENT 'manual/auto',
  greeting_text    TEXT         NULL COMMENT '实际发送的招呼语',
  resume_path      VARCHAR(512) NULL COMMENT '投递使用的简历路径',
  confirmed_at     DATETIME     NULL COMMENT '人工确认时间',
  applied_at       DATETIME     NULL COMMENT '实际投递时间',
  last_action_at   DATETIME     NULL COMMENT '最近状态变化时间',
  error_msg        VARCHAR(500) NULL COMMENT '失败原因',
  note             VARCHAR(500) NULL COMMENT '备注',
  created_at       DATETIME     NOT NULL DEFAULT CURRENT_TIMESTAMP COMMENT '创建时间',
  updated_at       DATETIME     NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP COMMENT '更新时间',
  UNIQUE KEY uk_application (platform, job_key),
  KEY idx_application_status (status),
  KEY idx_application_batch (pool_batch_date),
  KEY idx_application_run (pool_run_id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci COMMENT='ADS投递记录';

-- ------------------------------------------------------------
-- 9. 采集运行统计
--    一次连续采集（矩阵里的所有关键词/城市）算一行，由 run_dwd 结束时计算。
-- ------------------------------------------------------------
CREATE TABLE IF NOT EXISTS ads_crawl_stat (
  run_id            VARCHAR(32) NOT NULL COMMENT '采集运行号（按批次时间聚合）',
  platform          VARCHAR(16) NOT NULL COMMENT '平台 boss/shixiseng',
  crawl_date        DATE        NOT NULL COMMENT '采集日期',
  batch_count       INT         NOT NULL DEFAULT 0 COMMENT '本次运行包含的关键词/城市批次数',
  raw_rows          INT         NOT NULL DEFAULT 0 COMMENT '抓取到的岗位行数（含重复）',
  unique_jobs       INT         NOT NULL DEFAULT 0 COMMENT '去重后的岗位数',
  duplicate_rows    INT         NOT NULL DEFAULT 0 COMMENT '重复行数 = raw_rows - unique_jobs',
  new_jobs          INT         NOT NULL DEFAULT 0 COMMENT '首次出现的岗位数',
  updated_jobs      INT         NOT NULL DEFAULT 0 COMMENT '之前出现过、本次再次出现的岗位数',
  invalid_jobs      INT         NOT NULL DEFAULT 0 COMMENT '本次岗位中当前已失效的数量',
  failed_requests   INT         NOT NULL DEFAULT 0 COMMENT '失败的请求数',
  duration_seconds  INT         NULL COMMENT '本次运行耗时（秒）',
  started_at        DATETIME    NULL COMMENT '最早抓取时间',
  finished_at       DATETIME    NULL COMMENT '最晚抓取时间',
  created_at        DATETIME    NOT NULL DEFAULT CURRENT_TIMESTAMP,
  PRIMARY KEY (run_id, platform),
  KEY idx_crawl_stat_date (crawl_date)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci COMMENT='采集运行统计';
