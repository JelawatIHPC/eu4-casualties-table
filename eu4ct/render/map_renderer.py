"""
地图渲染模块
根据省份主权信息和战役位置在 provinces.bmp 上绘制占领条纹和战役标记

用法:
    from eu4ct.render.map_renderer import render_map
    render_map(provinces_dict, battles_dict, output_path)

battles_dict:
    key: prov_id (int)
    value: dict {
        'location_id': int,
        'total_forces': int,       所有在该地点发生战役的人数总和
        'attackers': set[str],     所有参与进攻方的 tag 集合
        'defenders': set[str],     所有参与防守方的 tag 集合
        'battles_ordered': list,   按时间排序的 (date_str, battle_info) 列表
    }
"""

import os
import sys

import numpy as np
from PIL import Image, ImageDraw

from eu4ct.paths import get_assets_dir
from eu4ct.data.color_to_prov_id import COLOR_TO_PROV_ID
from eu4ct.data.prov_id_to_position import PROV_ID_TO_POSITION
from eu4ct.data.tag_to_color import TAG_TO_COLOR
from eu4ct.core.patterns import is_dynamic_tag
from eu4ct.render.flag_loader import load_flag


def _check_assets_exist(provinces_bmp_path, heightmap_path):
    """检查资源文件是否存在，不存在则显示安装提示并退出"""
    missing_files = []
    if not os.path.exists(provinces_bmp_path):
        missing_files.append('provinces.bmp')
    if not os.path.exists(heightmap_path):
        missing_files.append('heightmap.bmp')
    
    if missing_files:
        print("\n" + "=" * 80)
        print(f"错误: 未找到资源文件 {', '.join(missing_files)}")
        print("=" * 80)
        print(f"预期路径:")
        print(f"  {provinces_bmp_path}")
        print(f"  {heightmap_path}")
        print("\n请先运行安装脚本从EU4游戏复制资源文件:")
        print("  python install.py <eu4_game_path>")
        print("\n示例:")
        print("  python install.py \"D:\\Steam\\steamapps\\common\\Europa Universalis IV\"")
        print("=" * 80)
        sys.exit(1)

STRIPE_INTERVAL = 6
STRIPE_WIDTH = 3
AA_FACTOR = 4
DOT_FILL = (255, 0, 0, 255)
DOT_OUTLINE = (0, 0, 0, 255)
DOT_BORDER_WIDTH = 1
OCEAN_COLOR = (94, 115, 178)
LAKE_COLOR = (68, 107, 163)
DEFAULT_COLOR = (112, 112, 112)
BRIGHTNESS_MIN = 0.75
BRIGHTNESS_MAX = 1.0
HEIGHTMAP_MIN = 0
HEIGHTMAP_MAX = 241
FLAG_W = 15
FLAG_H = 9
FLAG_BORDER = (0, 0, 0, 255)
FLAG_GAP = 2

OCEAN_PROV_ID = [
    1252,1253,1254,1255,1256,1257,1258,1259,1263,1264,1265,1266,1267,1268,1269,1270,1271,1272,1274,1275,1276,1277,1278,1279,
	1280,1281,1282,1283,1284,1285,1286,1287,1288,1289,1290,1291,1292,1293,1294,1295,1296,1297,1298,1299,1300,1301,1302,1303,1304,
	1305,1307,1308,1309,1310,1311,1312,1313,1314,1315,1316,1317,1319,1320,1321,1322,1323,1324,1328,1329,1330,1331,1332,
	1333,1334,1335,1336,1337,1338,1339,1340,1341,1342,1343,1344,1345,1346,1347,1348,1349,1350,1351,1352,1353,1354,1355,1356,1357,
	1358,1359,1360,1361,1362,1363,1364,1365,1366,1367,1368,1369,1370,1371,1372,1373,1374,1375,1376,1377,1378,1379,1380,1381,1382,
	1383,1384,1385,1386,1387,1388,1389,1390,1391,1392,1393,1394,1395,1396,1397,1398,1399,1400,1401,1402,1403,1404,1405,1406,1407,
	1408,1409,1410,1411,1412,1413,1414,1415,1416,1417,1418,1419,1420,1421,1422,1423,1424,1425,1426,1427,1428,1429,1430,1431,1432,
	1433,1434,1435,1436,1437,1438,1439,1440,1441,1442,1443,1444,1445,1446,1447,1448,1449,1450,1451,1452,1453,1454,1455,1456,1457,
	1458,1459,1460,1461,1462,1463,1464,1465,1466,1467,1468,1469,1470,1471,1472,1473,1474,1475,1476,1477,1478,1479,1480,1481,1482,
	1483,1484,1485,1486,1487,1488,1489,1490,1491,1492,1493,1494,1495,1496,1497,1498,1499,1500,1501,1502,1503,1504,1505,1506,1507,
	1508,1509,1510,1511,1512,1513,1514,1515,1516,1517,1518,1519,1520,1521,1522,1523,1524,1525,1526,1527,1528,1529,1530,1531,1532,
	1533,1534,1535,1536,1537,1538,1539,1540,1541,1542,1543,1544,1545,1546,1547,1548,1549,1550,1551,1552,1553,1554,1555,1556,1557,
	1558,1559,1560,1561,1562,1563,1564,1565,1566,1567,1568,1569,1570,1571,1572,1573,1574,1575,1576,1577,1578,1579,1580,1581,1582,
	1583,1584,1585,1586,1587,1588,1589,1590,1591,1592,1593,1594,1595,1596,1597,1598,1599,1600,1601,1602,1603,1604,1605,1606,1607,
	1608,1609,1610,1611,1612,1613,1614,1615,1616,1617,1618,1619,1620,1621,1622,1623,1624,1625,1626,1627,1628,1629,1630,1631,1632,
	1633,1634,1635,1636,1637,1638,1639,1640,1641,1642,1643,1644,1645,1646,1647,1652,1666,1667,1668,1669,1670,1671,1672,1673,1674,
	1675,1676,1677,1678,1679,1680,1681,1682,1683,1684,1685,1686,1687,1688,1689,1690,1691,1692,1693,1694,1695,1696,1697,1698,1699,
	1700,1701,1702,1703,1704,1705,1706,1707,1708,1709,1710,1711,1712,1713,1714,1715,1716,1717,1718,1719,1720,1721,1722,1723,1724,
	1725,1726,1727,1728,1729,1730,1731,1732,1733,1734,1735,1736,1737,1738,1739,1740,1741,1924,1926,1927,1928,1929,1932,1975,
	1980,3004,3005,3006,3007,3008,3009,3010,3011,3012,3013,3014,3015,3016,3017,3018,3019,3020,3021,3022,3023,3024,3025,3026,3027,
	3028,3029,3030,3031,3032,3033,3034,3035,3036,3037,3038,3039,3040,3041,3042,3043,3044,3045,3046,3047,3048,3049,3050,3051,3052,
	3053,3054,3055,3056,3057,3058,3059,3060,3061,3062,3063,3064,3065,3066,3067,3068,3069,3070,3071,3072,3073,3074,3075,3076,3077,
	3078,3079,3080,3081,3082,3083,3084,3085,3086,3087,3088,3089,3090,3091,3092,3093,3094,3095,3096,3097,3098,3099,3100,3101,3102,
	3103,3104,3105,3106,3107,3108,3109,3110,3111,3112,3113,3114,3115,3116,3117,3118,3119,3120,3121,3122,3123,3124,3125,3126,3127,
	3128,3129,3130,3131,3132,3133,3134,3135,3136,3137,3138,3139,3140,3141,3142,3143,3144,3145,3146,3147,3148,3149,3150,3151,3152,
	3153,3154,3155,3156,3157,3158,3159,3160,3161,3162,3163,3164,3165,3166,3167,3168,3169,3170,3171,3172,3173,3174,3175,3176,3177,
	3178,3179,3180,3181,3182,3183,3184,3185,3186,3187,3188,3189,
	4224,4225,4226,4233,4234,4333,4346,4347,4357,4358
]

LAKE_PROV_ID = [
    1250,1251,1260,1261,1262,1325,1326,1327,1648,1649,1650,1651,1653,1654,1655,1656,1657,1658,1659,1660,1661,1662,1663,1664,1665,
	1883,1884,1885,1886,1887,1888,1889,1890,1891,1892,1893,1894,1895,1896,1897,1898,1899,1900,1902,1903,1904,1905,1906,1907,
	1908,1909,1910,1911,1912,1913,1914,1915,1916,1917,1918,1919,1920,1921,1922,1923,1976,1977,2000,2001,2471,2953,
	4132,4133,4134,4135,4136,4137,4138,4139,4140,4940,4941,
	4235,4870
]

OCEAN_PROV_ID_SET = set(OCEAN_PROV_ID)
LAKE_PROV_ID_SET = set(LAKE_PROV_ID)


def _draw_antialiased_dot(img, cx, cy, radius):
    w, h = img.size
    r_px = max(1, round(radius))
    pad = r_px + DOT_BORDER_WIDTH
    box_px = pad * 2 + 1
    if box_px < 3:
        box_px = 3

    aa_box = box_px * AA_FACTOR
    aa_img = Image.new('RGBA', (aa_box, aa_box), (0, 0, 0, 0))
    aa_draw = ImageDraw.Draw(aa_img)
    aa_cx = aa_box / 2
    aa_cy = aa_box / 2
    aa_r = r_px * AA_FACTOR
    aa_border = DOT_BORDER_WIDTH * AA_FACTOR

    aa_draw.ellipse(
        [aa_cx - aa_r, aa_cy - aa_r, aa_cx + aa_r, aa_cy + aa_r],
        fill=DOT_FILL,
        outline=DOT_OUTLINE,
        width=int(aa_border),
    )

    aa_img = aa_img.resize((box_px, box_px), Image.LANCZOS)

    paste_x = cx - box_px // 2
    paste_y = cy - box_px // 2

    if paste_x < 0 or paste_y < 0 or paste_x + box_px > w or paste_y + box_px > h:
        paste_x = max(0, paste_x)
        paste_y = max(0, paste_y)
        clip_w = min(box_px, w - paste_x)
        clip_h = min(box_px, h - paste_y)
        if clip_w <= 0 or clip_h <= 0:
            return
        aa_img = aa_img.crop((0, 0, clip_w, clip_h))

    bg = img.crop((paste_x, paste_y, paste_x + aa_img.width, paste_y + aa_img.height))
    composite = Image.alpha_composite(bg, aa_img)
    img.paste(composite, (paste_x, paste_y))


def _rects_overlap(r1, r2):
    return not (r1[2] <= r2[0] or r1[0] >= r2[2] or r1[3] <= r2[1] or r1[1] >= r2[3])


def _draw_flag(img, flag_img, cx, cy):
    w, h = img.size
    fw = FLAG_W + 2
    fh = FLAG_H + 2

    paste_x = cx - fw // 2
    paste_y = cy - fh

    if paste_x < 0:
        paste_x = 0
    if paste_y < 0:
        paste_y = 0
    if paste_x + fw > w or paste_y + fh > h:
        return None

    bg = img.crop((paste_x, paste_y, paste_x + fw, paste_y + fh)).convert('RGBA')
    flag_bg = Image.new('RGBA', (fw, fh), (0, 0, 0, 0))
    flag_bg.paste(flag_img, (1, 1))

    draw_flag = ImageDraw.Draw(flag_bg)
    draw_flag.rectangle([0, 0, fw - 1, fh - 1], outline=FLAG_BORDER)

    composite = Image.alpha_composite(bg, flag_bg)
    img.paste(composite, (paste_x, paste_y))

    return (paste_x, paste_y, paste_x + fw, paste_y + fh)


def render_map(provinces, battles, output_path, provinces_bmp_path=None, dynamic_info=None):
    """渲染地图
    
    Args:
        provinces: 省份主权信息
        battles: 战役信息
        output_path: 输出路径
        provinces_bmp_path: provinces.bmp路径
        dynamic_info: {动态TAG: {'name': 中文名, 'map_color': (R, G, B)}} 用于动态国家颜色显示
    """
    if provinces_bmp_path is None:
        provinces_bmp_path = get_assets_dir('provinces.bmp')
    heightmap_path = get_assets_dir('heightmap.bmp')
    
    # 检查资源文件是否存在
    _check_assets_exist(provinces_bmp_path, heightmap_path)

    img = Image.open(provinces_bmp_path).convert('RGB')
    heightmap = Image.open(heightmap_path).convert('L')
    width, height = img.size

    # 转换为 numpy 数组
    img_array = np.array(img, dtype=np.uint16)  # (H, W, 3) uint16 防止乘法溢出
    hm_array = np.array(heightmap, dtype=np.uint8)  # (H, W)

    # 预计算亮度系数
    hm_range = HEIGHTMAP_MAX - HEIGHTMAP_MIN
    hm_coeff = np.zeros(256, dtype=np.float64)
    for v in range(256):
        t = min(max((v - HEIGHTMAP_MIN) / hm_range, 0), 1) if hm_range else 1
        hm_coeff[v] = BRIGHTNESS_MIN + t * (BRIGHTNESS_MAX - BRIGHTNESS_MIN)

    # 将高度图转为亮度系数矩阵 (H, W)
    brightness = hm_coeff[hm_array]  # (H, W) float64

    stripe_period = STRIPE_INTERVAL + STRIPE_WIDTH

    # 构建颜色查找表
    # 将 (R, G, B) 映射为单个整数索引：R * 65536 + G * 256 + B
    color_to_int = lambda r, g, b: (r << 16) | (g << 8) | b

    # 构建 color_int -> prov_id 映射
    color_int_to_prov = {}
    for (r, g, b), prov_id in COLOR_TO_PROV_ID.items():
        color_int_to_prov[color_to_int(r, g, b)] = prov_id

    # 将像素颜色转为整数索引矩阵 (H, W)
    pixel_int = (img_array[:, :, 0].astype(np.uint32) << 16) | \
                (img_array[:, :, 1].astype(np.uint32) << 8) | \
                img_array[:, :, 2].astype(np.uint32)

    # 构建 prov_id -> (owner_color_int, controller_color_int) 映射
    # 先构建 prov_id -> (owner_tag, controller_tag)
    prov_owner_controller = {}
    for prov_id, (owner_tag, controller_tag) in provinces.items():
        # 对动态TAG使用动态颜色，否则使用字典颜色
        if dynamic_info and owner_tag in dynamic_info:
            owner_color = dynamic_info[owner_tag]['map_color']
        else:
            owner_color = TAG_TO_COLOR.get(owner_tag)
        
        if dynamic_info and controller_tag in dynamic_info:
            controller_color = dynamic_info[controller_tag]['map_color']
        else:
            controller_color = TAG_TO_COLOR.get(controller_tag)
        
        owner_color_int = color_to_int(*owner_color) if owner_color else None
        controller_color_int = color_to_int(*controller_color) if controller_color else None
        prov_owner_controller[prov_id] = (owner_color_int, controller_color_int, owner_tag, controller_tag)

    # 使用 numpy 向量化处理
    # 默认颜色矩阵
    default_color_int = color_to_int(*DEFAULT_COLOR)
    ocean_color_int = color_to_int(*OCEAN_COLOR)
    lake_color_int = color_to_int(*LAKE_COLOR)

    # 输出颜色矩阵，初始化为默认颜色
    result_colors = np.full((height, width), default_color_int, dtype=np.uint32)

    # 构建颜色 -> prov_id 映射的查找表
    # 使用颜色整数作为索引，构建直接查找表（最大 16777216 = 256^3 太大）
    # 改为只对出现的颜色构建查找表
    # 使用 numpy unique 和向量化映射
    unique_colors, inverse_indices = np.unique(pixel_int, return_inverse=True)
    
    # 构建 unique_color -> prov_id 映射数组
    prov_id_lookup = np.array([color_int_to_prov.get(int(c), -1) for c in unique_colors], dtype=np.int32)
    
    # 使用 inverse_indices 重建 prov_id_map
    prov_id_map_flat = prov_id_lookup[inverse_indices]
    prov_id_map = prov_id_map_flat.reshape((height, width))

    # 构建 prov_id 查找数组（最大 prov_id 约 5000）
    max_prov_id_in_map = int(prov_id_map.max()) if prov_id_map.size > 0 else 0
    max_prov_id_from_data = max(prov_owner_controller.keys(), default=0)
    max_prov_id = max(max_prov_id_in_map, max_prov_id_from_data)
    lookup_owner = np.full(max_prov_id + 1, default_color_int, dtype=np.uint32)
    lookup_controller = np.full(max_prov_id + 1, default_color_int, dtype=np.uint32)
    lookup_is_ocean = np.zeros(max_prov_id + 1, dtype=bool)
    lookup_is_lake = np.zeros(max_prov_id + 1, dtype=bool)
    lookup_same_tag = np.zeros(max_prov_id + 1, dtype=bool)
    lookup_has_controller = np.zeros(max_prov_id + 1, dtype=bool)

    for prov_id, (owner_ci, ctrl_ci, owner_tag, ctrl_tag) in prov_owner_controller.items():
        if owner_ci is not None:
            lookup_owner[prov_id] = owner_ci
        if ctrl_ci is not None:
            lookup_controller[prov_id] = ctrl_ci
            lookup_has_controller[prov_id] = True
        lookup_same_tag[prov_id] = (owner_tag == ctrl_tag)

    # 单独设置海洋和湖泊省份标记（这些省份可能没有owner信息）
    for pid in OCEAN_PROV_ID_SET:
        if pid <= max_prov_id:
            lookup_is_ocean[pid] = True
    for pid in LAKE_PROV_ID_SET:
        if pid <= max_prov_id:
            lookup_is_lake[pid] = True

    # 向量化处理：创建 prov_id 掩码
    valid_prov_mask = (prov_id_map >= 0) & (prov_id_map <= max_prov_id)

    # 处理海洋省份
    ocean_mask = valid_prov_mask & lookup_is_ocean[prov_id_map]
    result_colors[ocean_mask] = ocean_color_int

    # 处理湖泊省份
    lake_mask = valid_prov_mask & (~ocean_mask) & lookup_is_lake[prov_id_map]
    result_colors[lake_mask] = lake_color_int

    # 处理普通省份
    normal_mask = valid_prov_mask & (~ocean_mask) & (~lake_mask)
    if np.any(normal_mask):
        owner_colors = lookup_owner[prov_id_map[normal_mask]]
        controller_colors = lookup_controller[prov_id_map[normal_mask]]
        same_tags = lookup_same_tag[prov_id_map[normal_mask]]

        # 计算条纹位置
        ny, nx = np.where(normal_mask)
        stripe_mask = ((nx + ny) % stripe_period) < STRIPE_WIDTH

        # 相同 tag 或无 controller 颜色时使用 owner 颜色
        has_ctrl = lookup_has_controller[prov_id_map[normal_mask]]
        final_colors = np.where(
            same_tags | ~has_ctrl,
            owner_colors,
            np.where(stripe_mask, controller_colors, owner_colors)
        )

        result_colors[normal_mask] = final_colors

    # 应用亮度
    result_r = ((result_colors >> 16) & 0xFF).astype(np.float64) * brightness
    result_g = ((result_colors >> 8) & 0xFF).astype(np.float64) * brightness
    result_b = (result_colors & 0xFF).astype(np.float64) * brightness

    img_array[:, :, 0] = np.clip(result_r, 0, 255).astype(np.uint8)
    img_array[:, :, 1] = np.clip(result_g, 0, 255).astype(np.uint8)
    img_array[:, :, 2] = np.clip(result_b, 0, 255).astype(np.uint8)

    img = Image.fromarray(img_array.astype(np.uint8), mode='RGB')

    if not battles:
        img.save(output_path)
        print(f"地图已保存: {output_path}")
        return

    img = img.convert('RGBA')
    w, h = img.size
    MIN_RADIUS = 4
    MAX_RADIUS = 12

    max_forces = max(entry.get('total_forces', 0) for entry in battles.values()) if battles else 0

    battle_positions = []
    for loc_id, entry in battles.items():
        total_forces = entry.get('total_forces', 0)
        if max_forces > 0:
            radius = MIN_RADIUS + (total_forces / max_forces) * (MAX_RADIUS - MIN_RADIUS)
        else:
            radius = MIN_RADIUS

        pos = PROV_ID_TO_POSITION.get(loc_id)
        if pos is None:
            continue

        cx, cy = pos
        cy = h - cy
        r_px = max(1, round(radius))
        battle_positions.append((cx, cy, r_px, total_forces, entry))

    for cx, cy, r_px, total_forces, entry in sorted(battle_positions, key=lambda x: x[3]):
        _draw_antialiased_dot(img, cx, cy, r_px)

    occupied_rects = []

    for cx, cy, r_px, total_forces, entry in sorted(battle_positions, key=lambda x: x[3], reverse=True):
        attackers = entry.get('attackers', set())
        defenders = entry.get('defenders', set())
        battles_ordered = entry.get('battles_ordered', [])

        if not attackers and not defenders:
            continue

        seen_att = set()
        seen_def = set()
        att_flags = []
        def_flags = []
        for _, b_info in battles_ordered:
            att_tag = b_info.get('attacker_country')
            if att_tag and att_tag not in seen_att:
                # 对动态TAG使用纯白色旗
                if dynamic_info and att_tag in dynamic_info:
                    # 创建纯白色旗
                    white_flag = Image.new('RGB', (FLAG_W, FLAG_H), (255, 255, 255))
                    att_flags.append(white_flag)
                else:
                    fimg = load_flag(att_tag)
                    if fimg:
                        att_flags.append(fimg)
                seen_att.add(att_tag)
            
            def_tag = b_info.get('defender_country')
            if def_tag and def_tag not in seen_def:
                # 对动态TAG使用纯白色旗
                if dynamic_info and def_tag in dynamic_info:
                    # 创建纯白色旗
                    white_flag = Image.new('RGB', (FLAG_W, FLAG_H), (255, 255, 255))
                    def_flags.append(white_flag)
                else:
                    fimg = load_flag(def_tag)
                    if fimg:
                        def_flags.append(fimg)
                seen_def.add(def_tag)

        max_rows = max(len(att_flags), len(def_flags))
        if max_rows == 0:
            continue

        col_w = FLAG_W + 2
        row_h = FLAG_H + 2

        base_y = cy - r_px - DOT_BORDER_WIDTH - FLAG_GAP

        rects_to_draw = []
        all_flags_ok = True

        for row in range(max_rows):
            for col_idx in range(2):
                col_flags = att_flags if col_idx == 0 else def_flags
                if row >= len(col_flags):
                    continue

                flag_img = col_flags[row]
                fx = cx - col_w + col_idx * col_w
                if col_idx == 0:
                    fx += 1     # 框线重叠
                fy = base_y - (row + 1) * (row_h - 1)    # 框线重叠

                rx1 = fx
                ry1 = fy
                rx2 = fx + col_w
                ry2 = fy + row_h

                new_rect = (rx1, ry1, rx2, ry2)
                if any(_rects_overlap(new_rect, or_) for or_ in occupied_rects):
                    all_flags_ok = False
                    break

                rects_to_draw.append((flag_img, fx, fy, col_w, row_h))

            if not all_flags_ok:
                break

        if not all_flags_ok:
            continue

        for flag_img, fx, fy, cw, rh in rects_to_draw:
            flag_img = flag_img.resize((FLAG_W, FLAG_H), Image.LANCZOS)
            rect = _draw_flag(img, flag_img, fx + cw // 2, fy + rh)
            if rect:
                occupied_rects.append((rect[0] - 4, rect[1] - 4, rect[2] + 4, rect[3] + 4))

    img = img.convert('RGB')
    img.save(output_path)
    print(f"地图已保存: {output_path}")