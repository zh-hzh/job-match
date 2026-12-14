-- 迁移：dim_city 按「去那里的成本」重排 tier（ads-v10）
-- 背景：原来的 tier 是「1 核心 / 2 可接受 / 3 不投」，名单与真实投递意愿不符：
--   - 徐州和上海同档，但徐州是家、零房租
--   - 杭州 166 个实习岗被定为 tier 2，只得 7 分
--   - 北京/深圳/广州/成都不在表里，靠 COALESCE(tier, 3) 隐式排除，看不出原因
-- 新口径：tier 只表示「去那里的额外成本」，不表示「那里岗位多不多」。
--   1 住家（徐州）            12 分
--   2 南京                    10 分
--   3 苏州 / 无锡 / 常州        9 分
--   4 杭州                     8 分
--   5 上海                     7 分
--   6 合肥 / 济南 / 青岛 / 全国  6 分
--   9 排除（北京 / 深圳 / 广州 / 成都 / 天津）
-- 执行顺序：先 UPDATE 已有行，再 INSERT 缺失行，可重复执行。

-- 1) 已有城市重新定档
UPDATE dim_city SET tier = 1 WHERE city_name = '徐州';
UPDATE dim_city SET tier = 2 WHERE city_name = '南京';
UPDATE dim_city SET tier = 3 WHERE city_name IN ('苏州', '无锡', '常州');
UPDATE dim_city SET tier = 4 WHERE city_name = '杭州';
UPDATE dim_city SET tier = 5 WHERE city_name = '上海';
UPDATE dim_city SET tier = 6 WHERE city_name IN (
    '合肥', '济南', '青岛', '全国',
    '南通', '宿迁', '扬州', '镇江', '泰州', '淮安', '盐城', '连云港'
);
UPDATE dim_city SET tier = 9 WHERE city_name IN ('北京', '深圳', '广州', '成都', '天津');

-- 2) 补上缺失城市（含显式排除的城市，让「为什么排除」可查）
INSERT INTO dim_city (city_name, province, tier) VALUES
    ('无锡', '江苏', 3),
    ('常州', '江苏', 3),
    ('合肥', '安徽', 6),
    ('济南', '山东', 6),
    ('青岛', '山东', 6),
    ('北京', '北京', 9),
    ('天津', '天津', 9),
    ('深圳', '广东', 9),
    ('广州', '广东', 9),
    ('成都', '四川', 9)
ON DUPLICATE KEY UPDATE tier = VALUES(tier), province = VALUES(province);
