-- 迁移：拆分 ods_boss_job → ods_boss_job_list / ods_boss_job_detail
-- 依据：数据字典 §9（v2 定稿）
-- 说明：
--   1) 旧表 ods_boss_job 不删除，只是停止写入，留档备查。
--   2) 迁移口径：jd_text 为空 → 列表行；jd_text 非空 → 详情行，按 encryptId 去重保留最新一条。
--   3) 历史行缺 sys_keyword / sys_city_param / sys_page_no，只能保留 NULL，组合血缘无法恢复。
--   4) 可重复执行：列表表按 (sys_raw_file, encryptJobId) 幂等，详情表按 encryptId 幂等。

-- ------------------------------------------------------------
-- 1. 列表表：一行 = 一次出现（同一岗位被不同关键词/日期搜到会写多行）
-- ------------------------------------------------------------
CREATE TABLE IF NOT EXISTS ods_boss_job_list (
  -- 系统列（采集过程生成）
  sys_id              BIGINT UNSIGNED NOT NULL AUTO_INCREMENT COMMENT '自增主键，列表行唯一标识',
  sys_batch_id        VARCHAR(64)     NOT NULL COMMENT '采集批次，对应 ods_crawl_log.batch_id',
  sys_crawl_date      DATE            NOT NULL COMMENT '采集日期',
  sys_keyword         VARCHAR(64)     NULL COMMENT '采集时使用的关键词（历史数据为 NULL）',
  sys_city_param      VARCHAR(32)     NULL COMMENT '采集时传入的城市参数（历史数据为 NULL）',
  sys_page_no         INT             NULL COMMENT '搜索结果第几页（历史数据为 NULL）',
  sys_job_type_param  VARCHAR(16)     NULL COMMENT '采集时传入的岗位类型参数',
  sys_raw_file        VARCHAR(255)    NULL COMMENT '原始报文路径（血缘）',
  sys_content_hash    CHAR(32)        NULL COMMENT '报文 MD5',
  sys_fetched_at      DATETIME        NULL COMMENT '抓取时间',
  -- 接口原始字段（保持 BOSS 原名，值原样）
  encryptJobId        VARCHAR(64)     NOT NULL COMMENT '岗位唯一标识',
  jobName             VARCHAR(255)    NULL COMMENT '岗位名称',
  brandName           VARCHAR(255)    NULL COMMENT '公司名称',
  salaryDesc          VARCHAR(64)     NULL COMMENT '薪资描述（原样）',
  jobExperience       VARCHAR(64)     NULL COMMENT '经验要求',
  jobDegree           VARCHAR(32)     NULL COMMENT '学历要求',
  jobLabels           JSON            NULL COMMENT '经验学历标签数组',
  jobType             TINYINT         NULL COMMENT '岗位类型：0全职 4实习 5校招 6兼职',
  cityName            VARCHAR(32)     NULL COMMENT '城市',
  city                INT             NULL COMMENT '城市编码',
  areaDistrict        VARCHAR(64)     NULL COMMENT '区/县（仅列表接口有）',
  businessDistrict    VARCHAR(64)     NULL COMMENT '商圈（仅列表接口有）',
  skills              JSON            NULL COMMENT '技能标签数组',
  welfareList         JSON            NULL COMMENT '福利标签数组',
  brandIndustry       VARCHAR(64)     NULL COMMENT '公司行业',
  brandStage          INT             NULL COMMENT '融资阶段编码（列表接口未返回，恒 NULL）',
  brandStageName      VARCHAR(32)     NULL COMMENT '融资阶段',
  brandScale          INT             NULL COMMENT '规模编码（列表接口未返回，恒 NULL）',
  brandScaleName      VARCHAR(32)     NULL COMMENT '公司规模',
  industry            INT             NULL COMMENT '行业编码',
  bossName            VARCHAR(64)     NULL COMMENT 'HR 姓名',
  bossTitle           VARCHAR(64)     NULL COMMENT 'HR 职位',
  bossOnline          TINYINT         NULL COMMENT 'HR 是否在线',
  bossCert            TINYINT         NULL COMMENT 'HR 认证等级',
  goldHunter          TINYINT         NULL COMMENT '金牌猎头标记',
  jobValidStatus      TINYINT         NULL COMMENT '岗位是否有效：1有效',
  proxyJob            TINYINT         NULL COMMENT '是否代招',
  proxyType           TINYINT         NULL COMMENT '代招类型',
  daysPerWeekDesc     VARCHAR(32)     NULL COMMENT '每周天数描述',
  leastMonthDesc      VARCHAR(32)     NULL COMMENT '最少实习月数',
  gps                 JSON            NULL COMMENT '经纬度对象',
  itemId              INT             NULL COMMENT '搜索结果全局排位',
  isShield            TINYINT         NULL COMMENT '是否屏蔽',
  outland             TINYINT         NULL COMMENT '是否海外',
  anonymous           TINYINT         NULL COMMENT '是否匿名',
  lid                 VARCHAR(64)     NULL COMMENT '请求链路 ID',
  encryptBrandId      VARCHAR(64)     NULL COMMENT '公司加密 ID',
  encryptBossId       VARCHAR(64)     NULL COMMENT 'HR 加密 ID',
  securityId          VARCHAR(512)    NULL COMMENT '详情接口所需令牌',
  expectId            BIGINT          NULL COMMENT '期望 ID',
  -- 存档类字段（无分析价值，仅供追溯）
  bossAvatar          VARCHAR(512)    NULL COMMENT 'HR 头像',
  brandLogo           VARCHAR(512)    NULL COMMENT '公司 Logo',
  iconWord            VARCHAR(32)     NULL COMMENT '标签词',
  iconFlagList        JSON            NULL COMMENT '图标标记数组',
  afterNameIcons      JSON            NULL COMMENT '名称后图标',
  beforeNameIcons     JSON            NULL COMMENT '名称前图标',
  showTopPosition     TINYINT         NULL COMMENT '是否置顶展示',
  contact             TINYINT         NULL COMMENT '是否可直接联系',
  optimal             TINYINT         NULL COMMENT '是否优选',
  atsDirectPost       TINYINT         NULL COMMENT '是否 ATS 直招',
  PRIMARY KEY (sys_id),
  UNIQUE KEY uk_raw_job (sys_raw_file, encryptJobId),
  KEY idx_job_date (encryptJobId, sys_crawl_date),
  KEY idx_batch (sys_batch_id),
  KEY idx_crawl_date (sys_crawl_date)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci COMMENT='BOSS岗位列表贴源表（一行=一次出现）';

-- ------------------------------------------------------------
-- 2. 详情表：一行 = 一个岗位（encryptId 唯一）
-- ------------------------------------------------------------
CREATE TABLE IF NOT EXISTS ods_boss_job_detail (
  -- 系统列
  sys_trigger_list_id BIGINT UNSIGNED NULL COMMENT '首次触发抓取的列表行 sys_id，允许 NULL',
  sys_batch_id        VARCHAR(64)     NOT NULL COMMENT '采集批次，对应 ods_crawl_log.batch_id',
  sys_crawl_date      DATE            NOT NULL COMMENT '采集日期',
  sys_raw_file        VARCHAR(255)    NULL COMMENT '原始报文路径（血缘）',
  sys_content_hash    CHAR(32)        NULL COMMENT '报文 MD5',
  sys_fetched_at      DATETIME        NULL COMMENT '首次抓取时间',
  -- 接口原始字段：jobInfo
  encryptId           VARCHAR(64)     NOT NULL COMMENT '岗位唯一标识（= 列表表 encryptJobId）',
  jobName             VARCHAR(255)    NULL COMMENT '岗位名称',
  positionName        VARCHAR(64)     NULL COMMENT '岗位分类名',
  `position`          INT             NULL COMMENT '岗位分类编码',
  locationName        VARCHAR(32)     NULL COMMENT '城市',
  location            INT             NULL COMMENT '城市编码',
  locationUrl         VARCHAR(64)     NULL COMMENT '城市链接',
  experienceName      VARCHAR(64)     NULL COMMENT '经验/实习时长要求',
  degreeName          VARCHAR(32)     NULL COMMENT '学历要求',
  jobType             TINYINT         NULL COMMENT '岗位类型',
  salaryDesc          VARCHAR(64)     NULL COMMENT '薪资描述',
  payTypeDesc         VARCHAR(32)     NULL COMMENT '薪资类型描述',
  postDescription     LONGTEXT        NULL COMMENT 'JD 正文',
  address             VARCHAR(255)    NULL COMMENT '详细地址（仅详情接口有）',
  encryptAddressId    VARCHAR(64)     NULL COMMENT '地址加密 ID',
  longitude           DECIMAL(10,6)   NULL COMMENT '经度',
  latitude            DECIMAL(10,6)   NULL COMMENT '纬度',
  showSkills          JSON            NULL COMMENT '技能标签数组',
  invalidStatus       TINYINT         NULL COMMENT '岗位是否失效',
  jobStatusDesc       VARCHAR(64)     NULL COMMENT '岗位状态描述',
  proxyJob            TINYINT         NULL COMMENT '是否代招',
  proxyType           TINYINT         NULL COMMENT '代招类型',
  recruitmentCountDesc VARCHAR(32)    NULL COMMENT '招聘人数描述',
  anonymous           TINYINT         NULL COMMENT '是否匿名',
  encryptUserId       VARCHAR(64)     NULL COMMENT 'HR 加密 ID',
  -- 接口原始字段：brandComInfo
  brandName           VARCHAR(255)    NULL COMMENT '公司名称',
  industryName        VARCHAR(64)     NULL COMMENT '行业名称',
  industry            INT             NULL COMMENT '行业编码',
  stageName           VARCHAR(32)     NULL COMMENT '融资阶段',
  stage               INT             NULL COMMENT '融资阶段编码',
  scaleName           VARCHAR(32)     NULL COMMENT '公司规模',
  scale               INT             NULL COMMENT '规模编码',
  introduce           TEXT            NULL COMMENT '公司介绍',
  labels              JSON            NULL COMMENT '福利标签数组',
  activeTime          BIGINT          NULL COMMENT '活跃时间戳',
  encryptBrandId      VARCHAR(64)     NULL COMMENT '公司加密 ID',
  customerBrandName   VARCHAR(255)    NULL COMMENT '客户品牌名',
  customerBrandStageName VARCHAR(32)  NULL COMMENT '客户品牌阶段',
  visibleBrandInfo    TINYINT         NULL COMMENT '品牌信息是否可见',
  focusBrand          TINYINT         NULL COMMENT '是否重点品牌',
  -- 接口原始字段：bossInfo（name/title/bossOnline 加前缀避歧义）
  bossInfo_name       VARCHAR(64)     NULL COMMENT 'HR 姓名',
  bossInfo_title      VARCHAR(64)     NULL COMMENT 'HR 职位',
  activeTimeDesc      VARCHAR(32)     NULL COMMENT 'HR 活跃时间描述',
  bossInfo_bossOnline TINYINT         NULL COMMENT 'HR 是否在线',
  bossInfo_brandName  VARCHAR(255)    NULL COMMENT 'HR 所属公司',
  certificated        TINYINT         NULL COMMENT 'HR 是否认证',
  bossSource          TINYINT         NULL COMMENT 'HR 来源标记',
  -- 存档类字段
  staticMapUrl        VARCHAR(512)    NULL COMMENT '静态地图',
  pcStaticMapUrl      VARCHAR(512)    NULL COMMENT 'PC 静态地图',
  baiduStaticMapUrl   VARCHAR(512)    NULL COMMENT '百度静态地图',
  baiduPcStaticMapUrl VARCHAR(512)    NULL COMMENT '百度 PC 静态地图',
  overseasAddressList JSON            NULL COMMENT '海外地址列表',
  overseasInfo        JSON            NULL COMMENT '海外信息',
  logo                VARCHAR(512)    NULL COMMENT '公司 Logo',
  tiny                VARCHAR(512)    NULL COMMENT 'HR 小头像',
  large               VARCHAR(512)    NULL COMMENT 'HR 大头像',
  tagIconUrl          VARCHAR(512)    NULL COMMENT '标签图标',
  avatarStickerUrl    VARCHAR(512)    NULL COMMENT '头像贴纸',
  PRIMARY KEY (encryptId),
  KEY idx_trigger (sys_trigger_list_id),
  KEY idx_crawl_date (sys_crawl_date)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci COMMENT='BOSS岗位详情贴源表（一行=一个岗位）';

-- ------------------------------------------------------------
-- 3. 历史数据迁移
-- ------------------------------------------------------------
-- 3.1 列表行：jd_text 为空的历史行
INSERT INTO ods_boss_job_list (
  encryptJobId, jobName, brandName, salaryDesc, jobExperience, jobDegree,
  jobLabels, jobType, cityName, city, areaDistrict, businessDistrict,
  skills, welfareList, brandIndustry, brandStage, brandStageName,
  brandScale, brandScaleName, industry,
  bossName, bossTitle, bossOnline, bossCert, goldHunter,
  jobValidStatus, proxyJob, proxyType, daysPerWeekDesc, leastMonthDesc,
  gps, itemId, isShield, outland, anonymous, lid,
  encryptBrandId, encryptBossId, securityId, expectId,
  bossAvatar, brandLogo, iconWord, iconFlagList, afterNameIcons,
  beforeNameIcons, showTopPosition, contact, optimal, atsDirectPost,
  sys_batch_id, sys_crawl_date, sys_keyword, sys_city_param, sys_page_no,
  sys_job_type_param, sys_raw_file, sys_content_hash, sys_fetched_at
)
SELECT
  job_key, title, company, salary_raw, experience_raw, degree_raw,
  NULL, NULLIF(job_type_raw, ''), city_name, NULL, area, business_area,
  IF(skills_raw IS NULL OR skills_raw = '', NULL, JSON_ARRAY(skills_raw)),
  IF(welfare_raw IS NULL OR welfare_raw = '', NULL, JSON_ARRAY(welfare_raw)),
  industry, NULL, company_stage, NULL, company_scale, NULL,
  hr_name, hr_title,
  CASE hr_online WHEN '是' THEN 1 WHEN '否' THEN 0 ELSE NULL END,
  NULL, NULL,
  CASE is_invalid WHEN '是' THEN 0 WHEN '否' THEN 1 ELSE NULL END,
  CASE is_proxy_hire WHEN '是' THEN 1 WHEN '否' THEN 0 ELSE NULL END,
  NULL, days_per_week_raw, intern_duration_raw,
  NULL, NULL, NULL, NULL, NULL, NULL,
  NULL, NULL, NULL, NULL,
  NULL, NULL, NULL, NULL, NULL,
  NULL, NULL, NULL, NULL, NULL,
  batch_id, crawl_date, NULL, NULL, NULL,
  NULL, raw_file, content_hash, created_at
FROM ods_boss_job
WHERE jd_text IS NULL OR TRIM(jd_text) = ''
ON DUPLICATE KEY UPDATE sys_batch_id = VALUES(sys_batch_id);

-- 3.2 详情行：jd_text 非空，按 encryptId 去重保留最新一条
INSERT INTO ods_boss_job_detail (
  encryptId, jobName, positionName, `position`, locationName, location,
  locationUrl, experienceName, degreeName, jobType, salaryDesc, payTypeDesc,
  postDescription, address, encryptAddressId, longitude, latitude,
  showSkills, invalidStatus, jobStatusDesc, proxyJob, proxyType,
  recruitmentCountDesc, anonymous, encryptUserId,
  brandName, industryName, industry, stageName, stage, scaleName, scale,
  introduce, labels, activeTime, encryptBrandId, customerBrandName,
  customerBrandStageName, visibleBrandInfo, focusBrand,
  bossInfo_name, bossInfo_title, activeTimeDesc, bossInfo_bossOnline,
  bossInfo_brandName, certificated, bossSource,
  staticMapUrl, pcStaticMapUrl, baiduStaticMapUrl, baiduPcStaticMapUrl,
  overseasAddressList, overseasInfo, logo, tiny, large, tagIconUrl,
  avatarStickerUrl,
  sys_trigger_list_id, sys_batch_id, sys_crawl_date, sys_raw_file,
  sys_content_hash, sys_fetched_at
)
SELECT
  t.job_key, t.title, NULL, NULL, t.city_name, NULL,
  NULL, t.experience_raw, t.degree_raw, NULLIF(t.job_type_raw, ''), t.salary_raw, NULL,
  t.jd_text, t.address, NULL, NULL, NULL,
  IF(t.skills_raw IS NULL OR t.skills_raw = '', NULL, JSON_ARRAY(t.skills_raw)),
  CASE t.is_invalid WHEN '是' THEN 1 WHEN '否' THEN 0 ELSE NULL END,
  NULL,
  CASE t.is_proxy_hire WHEN '是' THEN 1 WHEN '否' THEN 0 ELSE NULL END,
  NULL, NULL, NULL, NULL,
  t.company, t.industry, NULL, t.company_stage, NULL, t.company_scale, NULL,
  t.company_info,
  IF(t.welfare_raw IS NULL OR t.welfare_raw = '', NULL, JSON_ARRAY(t.welfare_raw)),
  NULL, NULL, NULL, NULL, NULL, NULL,
  t.hr_name, t.hr_title, t.hr_active,
  CASE t.hr_online WHEN '是' THEN 1 WHEN '否' THEN 0 ELSE NULL END,
  t.hr_company, NULL, NULL,
  NULL, NULL, NULL, NULL,
  NULL, NULL, NULL, NULL, NULL, NULL,
  NULL,
  NULL, t.batch_id, t.crawl_date, t.raw_file,
  t.content_hash, t.created_at
FROM (
  SELECT o.*, ROW_NUMBER() OVER (PARTITION BY o.job_key ORDER BY o.id DESC) AS rn
  FROM ods_boss_job o
  WHERE o.jd_text IS NOT NULL AND TRIM(o.jd_text) <> ''
) t
WHERE t.rn = 1
ON DUPLICATE KEY UPDATE sys_batch_id = VALUES(sys_batch_id);

-- 3.3 回填详情行的溯源指针：优先同批次列表行，否则取该岗位最早的一条列表行
UPDATE ods_boss_job_detail d
SET d.sys_trigger_list_id = COALESCE(
  (SELECT MIN(l.sys_id) FROM ods_boss_job_list l
   WHERE l.encryptJobId = d.encryptId AND l.sys_batch_id = d.sys_batch_id),
  (SELECT MIN(l.sys_id) FROM ods_boss_job_list l
   WHERE l.encryptJobId = d.encryptId)
);

-- ------------------------------------------------------------
-- 4. 批次汇总视图改读新表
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
    SELECT sys_batch_id AS batch_id, 'boss' AS platform FROM ods_boss_job_list
    UNION ALL
    SELECT sys_batch_id, 'boss' FROM ods_boss_job_detail
    UNION ALL
    SELECT batch_id, platform FROM ods_shixiseng_job
  ) x
  GROUP BY batch_id, platform
) j ON j.batch_id = l.batch_id AND j.platform = l.platform
GROUP BY l.batch_id, l.platform, j.ods_rows;

-- ------------------------------------------------------------
-- 验证（执行后手工运行）
-- 期望：list_rows ≈ 72413；detail_rows ≈ 344；
--       detail_with_trigger ≈ detail_rows（历史列表行齐全时应全部可回填）
-- ------------------------------------------------------------
-- SELECT
--   (SELECT COUNT(*) FROM ods_boss_job_list)                    AS list_rows,
--   (SELECT COUNT(*) FROM ods_boss_job_detail)                  AS detail_rows,
--   (SELECT COUNT(*) FROM ods_boss_job_detail
--     WHERE sys_trigger_list_id IS NOT NULL)                    AS detail_with_trigger;
