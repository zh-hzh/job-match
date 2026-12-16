-- =========================================================
-- 020 新建 dim_date 日历维
-- 背景：快照只记当天真正观测到的岗位（没采到就没有行），日环比天然断点；
--       DWS 周汇总、月度趋势、ADS 批次对齐都需要一个不漏日期的日历。
-- 说明：
--   1) 覆盖 2026-01-01 ~ 2028-12-31，一天一行，主键 date_key
--   2) week_no 用 ISO 周（YEARWEEK(d, 3)）：周一起算、跨年周不被切两段；
--      同时给 iso_year，按周分组要用 (iso_year, week_no) 而不是日历年——
--      例如 2027-01-01 属于 ISO 2026-W53
--   3) is_workday 先按周一至周五算，不编节假日与调休——没有权威数据源，
--      宁可粗一点，也不要造一份错的节假日表；后续要精确再单独补 is_holiday
--   4) 不在 DWD 里 join：按需查询，避免给每行都挂一份日期属性
-- 可重复执行
-- =========================================================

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

INSERT INTO dim_date
  (date_key, year, quarter, month, day_of_month, week_no, iso_year,
   day_of_week, day_name, is_weekend, is_workday)
SELECT d, YEAR(d), QUARTER(d), MONTH(d), DAY(d),
       YEARWEEK(d, 3) MOD 100, YEARWEEK(d, 3) DIV 100, WEEKDAY(d) + 1,
       ELT(WEEKDAY(d) + 1, '周一','周二','周三','周四','周五','周六','周日'),
       IF(WEEKDAY(d) >= 5, 1, 0),
       IF(WEEKDAY(d) >= 5, 0, 1)
FROM (
  SELECT DATE_ADD('2026-01-01',
                  INTERVAL (a.n + b.n * 10 + c.n * 100 + e.n * 1000) DAY) AS d
  FROM (SELECT 0 AS n UNION ALL SELECT 1 UNION ALL SELECT 2 UNION ALL SELECT 3
        UNION ALL SELECT 4 UNION ALL SELECT 5 UNION ALL SELECT 6 UNION ALL SELECT 7
        UNION ALL SELECT 8 UNION ALL SELECT 9) a
  CROSS JOIN (SELECT 0 AS n UNION ALL SELECT 1 UNION ALL SELECT 2 UNION ALL SELECT 3
        UNION ALL SELECT 4 UNION ALL SELECT 5 UNION ALL SELECT 6 UNION ALL SELECT 7
        UNION ALL SELECT 8 UNION ALL SELECT 9) b
  CROSS JOIN (SELECT 0 AS n UNION ALL SELECT 1 UNION ALL SELECT 2 UNION ALL SELECT 3
        UNION ALL SELECT 4 UNION ALL SELECT 5 UNION ALL SELECT 6 UNION ALL SELECT 7
        UNION ALL SELECT 8 UNION ALL SELECT 9) c
  CROSS JOIN (SELECT 0 AS n UNION ALL SELECT 1) e
) t
WHERE d BETWEEN '2026-01-01' AND '2028-12-31'
ON DUPLICATE KEY UPDATE year = VALUES(year);
