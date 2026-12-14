-- 迁移：dwd_job_snapshot 补 jd_text / hr_name / hr_title
-- 原因：快照是日粒度事实表，下游（语义匹配、HR/公司维度分析）应当只读快照，
--       不能回查 dwd_job —— 那只是当前态，历史会被覆盖。
-- 说明：历史快照不回填。老日期当时确实没有存这三个字段，用今天的 dwd_job 反填
--       会把「现在」的 JD 写进过去的日期，属于伪造历史；保持 NULL 才诚实。

ALTER TABLE dwd_job_snapshot
  ADD COLUMN jd_text  MEDIUMTEXT  NULL COMMENT 'JD全文' AFTER degree_level,
  ADD COLUMN hr_name  VARCHAR(64) NULL COMMENT 'HR姓名原文（仅 BOSS；实习僧为 NULL）' AFTER jd_text,
  ADD COLUMN hr_title VARCHAR(64) NULL COMMENT 'HR职位（仅 BOSS；实习僧为 NULL）' AFTER hr_name;

-- 只补今天的快照：今天的 JD 和今天的 dwd_job 是同一时点，反填不会失真。
UPDATE dwd_job_snapshot s
JOIN dwd_job j ON j.platform = s.platform AND j.job_key = s.job_key
SET s.jd_text  = j.jd_text,
    s.hr_name  = j.hr_name,
    s.hr_title = j.hr_title
WHERE s.snapshot_date = CURDATE()
  AND (s.jd_text IS NULL OR s.hr_name IS NULL OR s.hr_title IS NULL)
  AND (j.jd_text IS NOT NULL OR j.hr_name IS NOT NULL OR j.hr_title IS NOT NULL);
