-- 022 城市维表重排：分级从「离家距离 6 档」改为「居住成本 4 档」，并拆出范围列
--
-- 为什么要改：
--   1. 原 6 档里 7 个可投城市占 5 档（徐州/南京/苏锡常/杭州/上海 各一档），
--      相邻档只差 1 分（12/10/9/8/7/6），在 100 分制里等于噪声；
--   2. 档位同时混了「能不能住家里」「房租高低」「岗位多少」三件事，
--      其中岗位量每天变，写进维表必然过期（宿迁因岗位少被打到 6 分，但它离徐州最近）；
--   3. tier 9 既表示「不投」又占档位，代码里 `CITY_EXCLUDED_TIER = 9` 是个魔法数。
--
-- 新的判据（只放稳定的东西）：
--   tier 1 = 可住家里，只有通勤成本（徐州，家在邳州）
--   tier 2 = 必须租房，合租单间月租 ≤ 900
--   tier 3 = 必须租房，合租单间月租 900–1800
--   tier 4 = 必须租房，合租单间月租 > 1800
--   in_scope = 0 表示明确不去，与档位无关（档位不再用 9 表示排除）
--   岗位供给量不进维表：宿迁等城市「没有候选」由数据本身体现，不靠低分压制。
--
-- 房租口径：合租单间（实习生实际选择），取 2026 年 12 月各城市租赁平台在挂房源区间。

ALTER TABLE dim_city
  ADD COLUMN in_scope TINYINT NOT NULL DEFAULT 1 COMMENT '是否在投递范围：1=投，0=明确不去',
  ADD COLUMN rent_min SMALLINT NULL COMMENT '合租单间月租参考下限（元，2026-12 行情）',
  ADD COLUMN rent_max SMALLINT NULL COMMENT '合租单间月租参考上限（元，2026-12 行情）';

-- 「全国」是采集参数不是城市，真出现 city_name='全国' 的岗位应归一到真实城市（台账 T-011）
DELETE FROM dim_city WHERE city_name = '全国';

-- 档 1：住家里，只付通勤（邳州到徐州市区约 1 小时）
UPDATE dim_city SET tier = 1, in_scope = 1, rent_min = 0, rent_max = 0
WHERE city_name = '徐州';

-- 档 2：必须租房但房租低（合租单间 300–900）
UPDATE dim_city SET tier = 2, in_scope = 1, rent_min = 300, rent_max = 900
WHERE city_name IN ('宿迁', '淮安', '连云港', '盐城', '扬州', '泰州', '镇江', '南通',
                    '常州', '济南', '合肥');

-- 档 3：房租中等（合租单间 900–1800）
UPDATE dim_city SET tier = 3, in_scope = 1, rent_min = 900, rent_max = 1800
WHERE city_name IN ('南京', '苏州', '无锡', '青岛');

-- 档 4：房租高（合租单间 1800–3500）
UPDATE dim_city SET tier = 4, in_scope = 1, rent_min = 1800, rent_max = 3500
WHERE city_name IN ('上海', '杭州');

-- 明确不去：档位置 0，房租不记
UPDATE dim_city SET tier = 0, in_scope = 0, rent_min = NULL, rent_max = NULL
WHERE city_name IN ('北京', '天津', '广州', '深圳', '成都');

ALTER TABLE dim_city
  MODIFY COLUMN tier TINYINT NOT NULL DEFAULT 0
    COMMENT '居住成本档：1=住家通勤 2=低房租 3=中房租 4=高房租 0=不去';
