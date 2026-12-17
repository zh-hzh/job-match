-- 项目：Boss和实习僧招聘（job-match）
-- 阶段：ODS / DIM / DWD / ADS 全量结构
-- 说明：ODS 贴源两层（BOSS 拆列表/详情），DIM 城市分层，DWD 当前态+日快照，ADS 评估结果。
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
  parent_log_id   BIGINT UNSIGNED NULL COMMENT '父请求：detail 由哪条 list 请求发现（历史行 NULL）',
  candidate_count INT             NULL COMMENT 'list=本页返回候选数；detail=NULL（历史行 NULL）',
  fetched_count   INT             NULL COMMENT 'list=本页实际发起详情数；detail=发起即 1（历史行 NULL）',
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
  KEY idx_status (status),
  KEY idx_parent_log (parent_log_id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci COMMENT='抓取请求台账';

-- ------------------------------------------------------------
-- 2. BOSS 岗位贴源表（拆成列表 / 详情两张）
--    依据《数据字典》§9：列表一行 = 一次出现，详情一行 = 一个岗位一天（014 起）。
--    字段保持 BOSS 接口原名，系统列 sys_ 前缀；派生字段不进 ODS。
--    旧表已由 006 拆分为 list/detail，009 改名为 ods_boss_job_legacy 归档，
--    018 再统一改成 archive_ 前缀（archive_ods_boss_job），不再写入，也不在本文件建表。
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
  sys_parser_version  VARCHAR(16)     NULL COMMENT '解析器版本，重放时区分新旧结果',
  sys_fetched_at      DATETIME        NULL COMMENT '抓取时间',
  sys_crawl_log_id    BIGINT UNSIGNED NULL COMMENT '产生这条列表行的 list 请求，关联 ods_crawl_log.id',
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

CREATE TABLE IF NOT EXISTS ods_boss_job_detail (
  -- 系统列
  sys_trigger_list_id BIGINT UNSIGNED NULL COMMENT '首次触发抓取的列表行 sys_id，允许 NULL',
  sys_batch_id        VARCHAR(64)     NOT NULL COMMENT '采集批次，对应 ods_crawl_log.batch_id',
  sys_crawl_date      DATE            NOT NULL COMMENT '采集日期',
  sys_raw_file        VARCHAR(255)    NULL COMMENT '原始报文路径（血缘）',
  sys_content_hash    CHAR(32)        NULL COMMENT '报文 MD5',
  sys_parser_version  VARCHAR(16)     NULL COMMENT '解析器版本，重放时区分新旧结果',
  sys_fetched_at      DATETIME        NULL COMMENT '最近一次抓取时间',
  sys_crawl_log_id    BIGINT UNSIGNED NULL COMMENT '最近一次抓取该详情的 detail 请求，关联 ods_crawl_log.id',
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
  PRIMARY KEY (encryptId, sys_crawl_date),
  KEY idx_trigger (sys_trigger_list_id),
  KEY idx_crawl_date (sys_crawl_date)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci COMMENT='BOSS岗位详情贴源表（一行=一个岗位一天）';

-- ------------------------------------------------------------
-- 3. 实习僧岗位贴源表
--    业务列名与页面 Nuxt 数据里的键名一致（h.xxx），不做改名，便于和原文逐字段对照。
--    平台给什么存什么；只有 Nuxt 里没有对应键的 company_info 来自 DOM。
--    「经验」拆成 day（每周天数）和 month（实习月数）两列原样存，合并在 DWD。
-- ------------------------------------------------------------
CREATE TABLE IF NOT EXISTS ods_shixiseng_job (
  sys_id              BIGINT UNSIGNED NOT NULL AUTO_INCREMENT COMMENT '自增主键（管道生成）',
  sys_crawl_log_id    BIGINT UNSIGNED NOT NULL COMMENT '关联 ods_crawl_log.id（产生本条观测的详情请求）',
  sys_parser_version  VARCHAR(16)     NULL COMMENT '解析器版本，重放时区分新旧结果',
  sys_keyword         VARCHAR(64)     NULL COMMENT '采集时使用的关键词',
  sys_city_param      VARCHAR(32)     NULL COMMENT '采集时传入的城市参数',
  sys_page_no         INT             NULL COMMENT '搜索结果第几页',
  sys_crawl_date      DATE            NOT NULL COMMENT '抓取日期',
  sys_raw_file        VARCHAR(512)    NULL COMMENT '原文文件路径（HTML 全量落盘，可据此回放）',
  sys_created_at      DATETIME        NOT NULL DEFAULT CURRENT_TIMESTAMP COMMENT '入库时间',
  -- 业务列名与页面 Nuxt 数据里的键名一致（h.xxx）
  job_key             VARCHAR(128)    NOT NULL COMMENT '岗位标识（从 h.url 提取的 inn_xxx）',
  url                 VARCHAR(1024)   NULL COMMENT '岗位链接原文（h.url，带 utm 参数，非拼接）',
  iname               VARCHAR(255)    NULL COMMENT '岗位名（h.iname）',
  cname               VARCHAR(255)    NULL COMMENT '公司名（h.cname）',
  city                VARCHAR(64)     NULL COMMENT '岗位所在城市（h.city）',
  address             VARCHAR(512)    NULL COMMENT '详细地址（h.address，不含城市区县）',
  cuuid               VARCHAR(32)     NULL COMMENT '公司唯一 ID（h.cuuid）',
  company_city        VARCHAR(64)     NULL COMMENT '公司所在城市（h.company_city），可不同于岗位城市',
  lat                 DECIMAL(10,6)   NULL COMMENT '岗位纬度（h.lat）',
  lng                 DECIMAL(10,6)   NULL COMMENT '岗位经度（h.lng）',
  -- 薪资
  salary_desc         VARCHAR(64)     NULL COMMENT '薪资原文（h.salary_desc），如 200-250/天',
  minsal              VARCHAR(16)     NULL COMMENT '薪资下限原文（h.minsal），如 200',
  maxsal              VARCHAR(16)     NULL COMMENT '薪资上限原文（h.maxsal），如 250',
  chance              VARCHAR(64)     NULL COMMENT '薪资补充说明（h.chance），如 面议',
  -- 实习要求
  degree              VARCHAR(32)     NULL COMMENT '学历要求（h.degree）',
  day                 INT             NULL COMMENT '每周出勤天数（h.day，原文为数字）',
  month               INT             NULL COMMENT '实习月数（h.month，原文为数字）',
  -- 公司属性
  scale               VARCHAR(32)     NULL COMMENT '公司规模原文（h.scale），如 150-500人',
  stock_status        VARCHAR(32)     NULL COMMENT '融资阶段（h.stock_status），如 未融资',
  company_status      VARCHAR(32)     NULL COMMENT '公司状态（h.company_status），如 normal',
  industry            VARCHAR(128)    NULL COMMENT '公司行业原文（h.industry），如 广告/传媒/公关/展览',
  delivered_num       INT             NULL COMMENT '投递人数（h.delivered_num）',
  -- 正文与标签
  attraction          TEXT            NULL COMMENT '福利/吸引力标签，JSON 数组原文（h.attraction），如 ["生日会","双休"]',
  info                MEDIUMTEXT      NULL COMMENT '岗位职责与要求全文（页面正文转纯文本）',
  company_info        TEXT            NULL COMMENT '公司介绍（页面 DOM .com_intro 提取，Nuxt 无对应键）',
  -- 时间
  refresh             DATETIME        NULL COMMENT '刷新时间（h.refresh）',
  endtime             DATE            NULL COMMENT '截止日期（h.endtime）',
  PRIMARY KEY (sys_id),
  UNIQUE KEY uk_crawl_job (sys_crawl_log_id, job_key),
  KEY idx_crawl_log (sys_crawl_log_id),
  KEY idx_job (job_key),
  KEY idx_crawl_date (sys_crawl_date)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci COMMENT='实习僧岗位贴源表';

-- ------------------------------------------------------------
-- 4. DIM：城市维度
--    平台只给 city_name，不告诉「哪个城市优先」。
--    优先级是业务规则，单独放一张维表，匹配时 join。
-- ------------------------------------------------------------
CREATE TABLE IF NOT EXISTS dim_city (
  city_name VARCHAR(64) NOT NULL COMMENT '城市名，与 ODS.city_name 对齐',
  province  VARCHAR(32) NOT NULL COMMENT '省份',
  tier      TINYINT     NOT NULL DEFAULT 0 COMMENT '居住成本档：1=可住家通勤(徐州) 2=合租≤900 3=合租900-1800 4=合租>1800 0=不去。只表示居住成本，不含岗位数量与城市好坏',
  in_scope  TINYINT     NOT NULL DEFAULT 1 COMMENT '是否在投递范围：1=投 0=明确不去。不在本表登记的城市按不投处理',
  rent_min  SMALLINT    NULL COMMENT '合租单间月租参考下限（元，2026-12 行情）',
  rent_max  SMALLINT    NULL COMMENT '合租单间月租参考上限（元，2026-12 行情）',
  PRIMARY KEY (city_name),
  KEY idx_tier (tier),
  KEY idx_scope (in_scope)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci COMMENT='城市维度：档位表示「去该城市的居住成本」，范围由 in_scope 表达，不表示当地岗位数量';

INSERT INTO dim_city (city_name, province, tier, in_scope, rent_min, rent_max) VALUES
  ('徐州','江苏',1,1,0,0),
  ('宿迁','江苏',2,1,300,600), ('淮安','江苏',2,1,200,600),
  ('连云港','江苏',2,1,300,600), ('盐城','江苏',2,1,300,600),
  ('扬州','江苏',2,1,400,800), ('泰州','江苏',2,1,400,800),
  ('镇江','江苏',2,1,500,900), ('南通','江苏',2,1,500,900),
  ('常州','江苏',2,1,500,900), ('济南','山东',2,1,550,900),
  ('合肥','安徽',2,1,440,900),
  ('南京','江苏',3,1,1200,1800), ('苏州','江苏',3,1,1500,1800),
  ('无锡','江苏',3,1,850,1200), ('青岛','山东',3,1,900,1400),
  ('上海','上海',4,1,2500,3500), ('杭州','浙江',4,1,1500,2500),
  ('北京','北京',0,0,NULL,NULL), ('天津','天津',0,0,NULL,NULL),
  ('广州','广东',0,0,NULL,NULL), ('深圳','广东',0,0,NULL,NULL), ('成都','四川',0,0,NULL,NULL)
ON DUPLICATE KEY UPDATE province = VALUES(province), tier = VALUES(tier),
  in_scope = VALUES(in_scope), rent_min = VALUES(rent_min), rent_max = VALUES(rent_max);

-- 这张表是**投递范围白名单**：只登记做过决策的城市（23 行），不在表里的默认不投。
-- 「能不能投」看 in_scope，不看 tier 是否等于某个值（022 之前用 tier 9 表示排除，已废弃）。
-- 档位只表达居住成本，不表达岗位多少：宿迁近、房租低，所以是 2 档；它没岗位是
-- 数据本身的事实，不需要靠低分压制。
-- 不要把线上出现过的城市都补进来：019 曾补登记 143 城，判定过度后由 021 回退。
-- 「全国」不是城市（是采集参数），不登记；出现该值的岗位走台账 T-011 城市归一。

-- ------------------------------------------------------------
-- 4.1 DIM：日期维度
--     快照只记当天真观测到的岗位，日环比会断点；周/月汇总要一个不漏日期的日历。
--     按需 join，不在 DWD 里挂日期属性。

-- ------------------------------------------------------------
-- 4.1 DIM：日期维度
--     快照只记当天真观测到的岗位，日环比会断点；周/月汇总要一个不漏日期的日历。
--     按需 join，不在 DWD 里挂日期属性。
-- ------------------------------------------------------------
CREATE TABLE IF NOT EXISTS dim_date (
  date_key     DATE     NOT NULL COMMENT '日期',
  year         SMALLINT NOT NULL COMMENT '年',
  quarter      TINYINT  NOT NULL COMMENT '季度 1-4',
  month        TINYINT  NOT NULL COMMENT '月 1-12',
  day_of_month TINYINT  NOT NULL COMMENT '日 1-31',
  week_no      TINYINT  NOT NULL COMMENT 'ISO 周 1-53（周一起算）',
  iso_year     SMALLINT NOT NULL COMMENT 'ISO 周年（跨年周归到 ISO 年，按周分组用这个）',
  day_of_week  TINYINT  NOT NULL COMMENT '1=周一 … 7=周日',
  day_name     VARCHAR(8) NOT NULL COMMENT '周一 … 周日',
  is_weekend   TINYINT  NOT NULL COMMENT '1=周末',
  is_workday   TINYINT  NOT NULL COMMENT '1=工作日（暂按周一至周五，不含节假日与调休）',
  PRIMARY KEY (date_key),
  KEY idx_year_month (year, month)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci COMMENT='日期维度：供周/月汇总与观测断点分析';

-- ------------------------------------------------------------
-- 5. DWD：岗位当前态
--    粒度：一个 (platform, job_key) 一行，取该岗位最近一次观测的画像。
--    原文列（平台给什么写什么）+ 派生列（只由原文算）+ 跨天列。
--    不存 is_active：在架/失效是业务结论，由下游用 platform_offline +
--    last_seen_date + 阈值（common/config.py: INACTIVE_DAYS）判定。
-- ------------------------------------------------------------
CREATE TABLE IF NOT EXISTS dwd_job (
  id                  BIGINT UNSIGNED AUTO_INCREMENT PRIMARY KEY COMMENT '技术主键',
  platform            VARCHAR(16)  NOT NULL COMMENT 'boss/shixiseng',
  job_key             VARCHAR(128) NOT NULL COMMENT '平台岗位ID',
  url                 VARCHAR(1024) NULL COMMENT '岗位链接，投递用',
  title               VARCHAR(255) NULL COMMENT '岗位标题',
  company             VARCHAR(255) NULL COMMENT '公司名',
  city_name           VARCHAR(64)  NULL COMMENT '城市',
  area                VARCHAR(64)  NULL COMMENT '区/县（仅 BOSS 列表）',
  business_area       VARCHAR(64)  NULL COMMENT '商圈（仅 BOSS 列表）',
  address             VARCHAR(512) NULL COMMENT '详细地址（仅 BOSS 详情）',
  job_type            VARCHAR(16)  NULL COMMENT '实习/全职/兼职',
  salary_raw          VARCHAR(64)  NULL COMMENT '薪资原文',
  experience_raw      VARCHAR(64)  NULL COMMENT '经验原文',
  degree_raw          VARCHAR(32)  NULL COMMENT '学历原文',
  job_type_raw        VARCHAR(16)  NULL COMMENT '平台岗位类型原值',
  days_per_week_raw   VARCHAR(32)  NULL COMMENT '每周天数原文',
  intern_duration_raw VARCHAR(32)  NULL COMMENT '实习时长原文',
  company_stage       VARCHAR(32)  NULL COMMENT '融资阶段原文',
  company_scale_raw   VARCHAR(32)  NULL COMMENT '公司规模原文',
  industry            VARCHAR(128) NULL COMMENT '行业原文',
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
  tags_raw            TEXT         NULL COMMENT '福利/吸引点标签原文',
  company_info        TEXT         NULL COMMENT '公司介绍原文',
  jd_text             MEDIUMTEXT   NULL COMMENT 'JD全文',
  jd_hash             CHAR(32)     NULL COMMENT 'JD 正文 MD5',
  jd_len              INT          NULL COMMENT 'JD 正文字符数',
  hr_name             VARCHAR(64)  NULL COMMENT 'HR姓名原文（仅 BOSS；实习僧为 NULL）',
  hr_gender           VARCHAR(8)   NULL COMMENT 'female/male/unknown（仅 BOSS；实习僧为 NULL）',
  hr_name_base        VARCHAR(32)  NULL COMMENT '去掉女士/先生后的姓名（仅 BOSS；实习僧为 NULL）',
  hr_title            VARCHAR(64)  NULL COMMENT 'HR职位（仅 BOSS；实习僧为 NULL）',
  hr_online           TINYINT      NULL COMMENT 'HR 是否在线：1是 0否 NULL未知',
  hr_active           VARCHAR(32)  NULL COMMENT 'HR活跃度（仅 BOSS；实习僧为 NULL）',
  proxy_raw           TINYINT      NULL COMMENT '是否代招原值：1是 0否',
  platform_offline    TINYINT      NULL COMMENT '平台标记失效：1是 0否 NULL未知',
  company_size_level  TINYINT      NULL COMMENT '0未知 1小 2中 3大',
  is_proxy_hire       VARCHAR(8)   NULL COMMENT '是否代招：是/否',
  deadline            DATE         NULL COMMENT '实习截止日期',
  first_seen_date     DATE         NULL COMMENT '首次出现（最早快照日）',
  last_seen_date      DATE         NULL COMMENT '最近出现（最新快照日）',
  last_snapshot_date  DATE         NULL COMMENT '最近一次观测所在快照日',
  last_log_id         BIGINT UNSIGNED NULL COMMENT '最新一次观测的 crawl_log.id',
  dwd_version         VARCHAR(8)   NULL COMMENT 'DWD 写入规则版本',
  updated_at          DATETIME     NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP COMMENT '更新时间',
  UNIQUE KEY uk_platform_job (platform, job_key),
  KEY idx_city (city_name),
  KEY idx_job_type (job_type),
  KEY idx_degree (degree_level),
  KEY idx_company_size (company_size_level),
  KEY idx_salary_monthly (salary_monthly_min),
  KEY idx_deadline (deadline),
  KEY idx_last_seen (platform, last_seen_date)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci COMMENT='DWD岗位当前态';

-- ------------------------------------------------------------
-- 6. DWD：岗位每日快照
--    粒度：一个 (snapshot_date, platform, job_key) 一行，记录当天观测到的画像。
--    直接由 ODS 当天观测合并而来（列表+详情），不从 dwd_job 反向复制：
--    这样历史天的 JD/地址/HR 都留得住，is_active 之类结论也不回流事实层。
-- ------------------------------------------------------------
CREATE TABLE IF NOT EXISTS dwd_job_snapshot (
  snapshot_date           DATE         NOT NULL COMMENT '快照日期',
  platform                VARCHAR(16)  NOT NULL COMMENT '来源平台 boss/shixiseng',
  job_key                 VARCHAR(128) NOT NULL COMMENT '平台岗位ID',
  source_list             TINYINT      NOT NULL DEFAULT 0 COMMENT '当天是否有列表观测：1是 0否',
  source_detail           TINYINT      NOT NULL DEFAULT 0 COMMENT '当天是否有详情观测：1是 0否',
  obs_count               INT          NOT NULL DEFAULT 0 COMMENT '当天该岗位的 ODS 观测行数',
  last_log_id             BIGINT UNSIGNED NULL COMMENT '当天最后一条观测的 crawl_log.id',
  url                     VARCHAR(1024) NULL COMMENT '岗位链接',
  title                   VARCHAR(255) NULL COMMENT '岗位标题',
  company                 VARCHAR(255) NULL COMMENT '公司名',
  city_name               VARCHAR(64)  NULL COMMENT '城市',
  area                    VARCHAR(64)  NULL COMMENT '区/县（仅 BOSS 列表）',
  business_area           VARCHAR(64)  NULL COMMENT '商圈（仅 BOSS 列表）',
  address                 VARCHAR(512) NULL COMMENT '详细地址（仅 BOSS 详情）',
  job_type                VARCHAR(16)  NULL COMMENT '实习/全职/兼职',
  salary_raw              VARCHAR(64)  NULL COMMENT '薪资原文',
  experience_raw          VARCHAR(64)  NULL COMMENT '经验原文',
  degree_raw              VARCHAR(32)  NULL COMMENT '学历原文',
  job_type_raw            VARCHAR(16)  NULL COMMENT '平台岗位类型原值',
  days_per_week_raw       VARCHAR(32)  NULL COMMENT '每周天数原文',
  intern_duration_raw     VARCHAR(32)  NULL COMMENT '实习时长原文',
  company_stage           VARCHAR(32)  NULL COMMENT '融资阶段原文',
  company_scale_raw       VARCHAR(32)  NULL COMMENT '公司规模原文',
  industry                VARCHAR(128) NULL COMMENT '行业原文',
  salary_type             VARCHAR(16)  NULL COMMENT '月/日/时/面议',
  salary_min              INT          NULL COMMENT '原单位下限',
  salary_max              INT          NULL COMMENT '原单位上限',
  salary_monthly_min      INT          NULL COMMENT '折算月薪下限',
  salary_monthly_max      INT          NULL COMMENT '折算月薪上限',
  exp_min_years           DECIMAL(4,1) NULL COMMENT '经验下限（年）',
  days_per_week           TINYINT      NULL COMMENT '实习每周天数',
  intern_duration_months  TINYINT      NULL COMMENT '实习时长（月）',
  degree_level            TINYINT      NULL COMMENT '0不限 1大专 2本科 3硕士 4博士',
  skills_raw              TEXT         NULL COMMENT '技能标签原文',
  tags_raw                TEXT         NULL COMMENT '福利/吸引点标签原文',
  company_info            TEXT         NULL COMMENT '公司介绍原文',
  jd_text                 MEDIUMTEXT   NULL COMMENT 'JD全文',
  jd_hash                 CHAR(32)     NULL COMMENT 'JD 正文 MD5，判断 JD 是否变化',
  jd_len                  INT          NULL COMMENT 'JD 正文字符数',
  hr_name                 VARCHAR(64)  NULL COMMENT 'HR姓名原文（仅 BOSS；实习僧为 NULL）',
  hr_title                VARCHAR(64)  NULL COMMENT 'HR职位（仅 BOSS；实习僧为 NULL）',
  hr_online               TINYINT      NULL COMMENT 'HR 是否在线：1是 0否 NULL未知',
  hr_active               VARCHAR(32)  NULL COMMENT 'HR 活跃度原文（仅 BOSS）',
  proxy_raw               TINYINT      NULL COMMENT '是否代招原值：1是 0否',
  platform_offline        TINYINT      NULL COMMENT '平台标记失效：1是 0否 NULL未知',
  company_size_level      TINYINT      NULL COMMENT '0未知 1小 2中 3大',
  hr_gender               VARCHAR(8)   NULL COMMENT 'female/male/unknown（解析 hr_name）',
  hr_name_base            VARCHAR(32)  NULL COMMENT '去掉女士/先生后的姓名',
  is_proxy_hire           VARCHAR(8)   NULL COMMENT '是否代招：是/否',
  deadline                DATE         NULL COMMENT '实习截止日期',
  dwd_version             VARCHAR(8)   NULL COMMENT 'DWD 写入规则版本',
  PRIMARY KEY (snapshot_date, platform, job_key),
  KEY idx_platform_job (platform, job_key, snapshot_date)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci COMMENT='DWD岗位每日快照';

-- ------------------------------------------------------------
-- 7. ADS：岗位筛选评估结果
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
-- 8. ADS：投递记录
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

-- ------------------------------------------------------------
-- 10. 指标口径字典
--     只登记定义，不存指标值；指标值由各层现算。
--     14 条指标记录见 migrations/004_dim_metric.sql。
-- ------------------------------------------------------------
CREATE TABLE IF NOT EXISTS dim_metric (
  metric_name    VARCHAR(64)  NOT NULL COMMENT '指标英文名，全库唯一',
  display_name   VARCHAR(64)  NOT NULL COMMENT '中文名',
  definition     VARCHAR(512) NOT NULL COMMENT '一句话定义',
  formula        VARCHAR(512) NOT NULL COMMENT '计算式',
  grain          VARCHAR(32)  NOT NULL COMMENT '粒度：run / day / week / snapshot',
  period_type    VARCHAR(16)  NOT NULL COMMENT 'asof 时点 / period 期间',
  source_table   VARCHAR(64)  NOT NULL COMMENT '取数主表',
  rule_version   VARCHAR(32)  NOT NULL COMMENT '口径所属版本',
  effective_from DATE         NOT NULL COMMENT '生效日期',
  note           VARCHAR(256) DEFAULT NULL COMMENT '边界说明、已知限制',
  updated_at     TIMESTAMP    NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
  PRIMARY KEY (metric_name),
  KEY idx_metric_grain (grain, period_type)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci COMMENT='指标口径字典';
