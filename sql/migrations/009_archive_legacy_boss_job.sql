-- 迁移：旧版 BOSS 岗位表改名归档
-- 背景：006 已把 ods_boss_job 拆成 ods_boss_job_list / ods_boss_job_detail，
--       旧表停止写入但仍留在库中，列名为旧风格（无 sys_ 前缀），易与新表混淆。
-- 处理：改名为 ods_boss_job_legacy，数据一行不动，只作为历史归档。

RENAME TABLE ods_boss_job TO ods_boss_job_legacy;

ALTER TABLE ods_boss_job_legacy
  COMMENT = '【历史归档】旧版 BOSS 岗位表：2026-12-14 拆分为 list/detail 后停止写入，仅留档，勿用于新查询';
