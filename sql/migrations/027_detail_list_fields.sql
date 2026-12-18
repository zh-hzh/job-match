-- =========================================================
-- 027 详情表补列表独有的 4 个字段
-- 背景：区县、商圈、每周天数、最少实习月数只有列表接口返回；
--       详情行原先只能留 NULL，DWD 合并时才从 list 借。
--       补进详情表后，详情单表自足，跨天合并也不丢这 4 列。
-- 取值：按 sys_trigger_list_id 指向的那条列表行（触发本次详情抓取的出现），
--       地址/天数与 JD 来自同一次观测；指针指向更早日期的行也照取（岗位属性很少变）。
-- 回填：迁移内按指针一次性回填历史 758 行；之后每批次由 parse_boss 回填。
-- 只跑一次
-- =========================================================

ALTER TABLE ods_boss_job_detail
  ADD COLUMN areaDistrict     VARCHAR(64) NULL
      COMMENT '区/县（列表接口字段，按 sys_trigger_list_id 回填）' AFTER address,
  ADD COLUMN businessDistrict VARCHAR(64) NULL
      COMMENT '商圈（列表接口字段，按 sys_trigger_list_id 回填）' AFTER areaDistrict,
  ADD COLUMN daysPerWeekDesc  VARCHAR(32) NULL
      COMMENT '每周天数（列表接口字段，按 sys_trigger_list_id 回填）' AFTER businessDistrict,
  ADD COLUMN leastMonthDesc   VARCHAR(32) NULL
      COMMENT '最少实习月数（列表接口字段，按 sys_trigger_list_id 回填）' AFTER daysPerWeekDesc;

UPDATE ods_boss_job_detail d
  JOIN ods_boss_job_list l ON l.sys_id = d.sys_trigger_list_id
   SET d.areaDistrict     = l.areaDistrict,
       d.businessDistrict = l.businessDistrict,
       d.daysPerWeekDesc  = l.daysPerWeekDesc,
       d.leastMonthDesc   = l.leastMonthDesc;
