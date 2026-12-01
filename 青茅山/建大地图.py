#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""青茅山 · 全局大地图生成器（阶段 2d：整图放大 / 点位放大 / 山寨扩环 / 建筑回寨）

产出：
  · 大地图.json       —— 权威数据（grid / REGIONS / PLACES / PLACE_AREAS / 竹林块统计 / 地形计数）
  · engine.js 内 WORLD 段 —— 用标记块幂等替换，双端共用同一份口径

阶段 2d 改动（用户：地图再大一点、历练点太挤、山寨略增、建筑别排到寨外）：
  · 整图面积 ×1.5：96×128=12288 → 118×157=18526（行列各 ×√1.5≈1.225，实测 ×1.51）
  · 历练点片区面积 ×1.2：半径 7×8 → 7√1.2 × 8√1.2（浮点半径，格数精确 ×1.2）
  · 山寨外框 12×11 → 14×13（略微放大）；内城 10×9 逐格照抄不动，
    多出的一圈环带填「路」并放收回的寨属建筑，建筑全在寨墙内
  · 7 个「听起来就是建筑」的地点（蜂箱/聚材坊/酒场/醉肆/鳞盘/花酒行商）
    从野外大片区域改为「寨内建筑」：PLACES 仍留 30 键，但不再铺野外格、不刷怪
  · 野外剩 23 片，中心改按 5×5 格位铺开（行间距 23 / 列间距 31，排除 2 个压寨格位），
    区域直径约 16×18，行间留 ~7 格、列间留 ~13 格，明显不挤
  · 三寨 frame 重排到 西北(2,2) / 中心(52,70) / 东南(96,128)；禁地仍东北角
  · 竹林种子按 √1.5 缩放重排；竹林深处算法不变；山岩仍只撒草地；BFS 校验三寨连通
  · 确定性强：固定随机种子 20261130，跑两次结果不漂移

阶段 2h 改动（用户：不能有路穿过那几片地区 / 有的地区被山寨占掉 / 排列太整齐）：
  · 弃用 5×5 等距格位（行间距23 / 列间距31 的完美棋盘），改「候选池 + 最远点采样」
    撒 23 个不规则中心：最小中心距 20.5、5 条行带覆盖、固定种子、禁地仍东北角
  · 撒点时整片椭圆（外接盒 + 2 格余量）与三寨 frame 不相交 → 不再出现
    「野松林 (12,16) 被熊家寨吃掉 81 格」这类缺角区域
  · 生成顺序改为「先铺 23 片区域 → 再铺路」：路用 Dijkstra 在地区格之外绕行，
    旧版一条笔直长折线穿过 6 片地区共 93 格的问题根除
  · 地图尺寸 / 内城 / 7 建筑回寨 / 视口 / 寻路 / 竹林与山岩算法 全部不动
"""
import json, re, random, math, heapq
from collections import deque
from pathlib import Path

ROOT = Path(__file__).resolve().parent
ROWS, COLS = 118, 157        # 18526 格 = 12288 × 1.51（面积 ×1.5）
ERODE = 2
VIEW_RADIUS, PATH_MAX_STEPS = 7, 30
SEED = 20261130
RND = random.Random(SEED)

# ---------------------------------------------------------------------------
# 地点区域参数（阶段2d：面积 ×1.2）
# ---------------------------------------------------------------------------
PLACE_SCALE = 1.2                       # 片区面积倍率
PLACE_RX = 7 * math.sqrt(PLACE_SCALE)   # ≈ 7.67（浮点半径，面积精确 ×1.2）
PLACE_RY = 8 * math.sqrt(PLACE_SCALE)   # ≈ 8.76
PLACE_RX_MAX = 13
PLACE_MIN_CELLS = 180                   # 被寨墙/路裁掉后仍至少 180 格（上一版 156~177 ×1.2 ≈ 187~212）
DEEP_RATIO = 0.52                       # 归一化距离 ≤0.52 为深处高危；外圈为边缘低危
EDGE_JITTER = 0.055                     # 边界轻微扰动，避免正圆

# 5 行 × 5 列 = 25 个格位，排除 2 个压在寨墙框内的中心 → 23 个野外地点
ROW_CENTERS = [12, 35, 58, 81, 104]     # 行间距 23
# ---------------------------------------------------------------------------
# 阶段 2h：中心改为「不规则撒点」，不再是 5×5 等距格位
#   旧口径 ROW_CENTERS=[12,35,58,81,104] / COL_CENTERS=[16,47,78,109,140] 是完美棋盘，
#   且 (12,16) 的椭圆被熊家寨 frame 吃掉 81 格（用户说的「地区被山寨占掉」）。
#   新口径：候选池 + 最远点采样（top-K 随机打破平局）+ 5 条行带覆盖，
#   最小中心距 20.5，整片椭圆与任何寨框保持 ≥2 格余量，固定种子不漂移。
# ---------------------------------------------------------------------------
BAN_CENTER = (12, 140)                   # 轰雷山·禁地固定东北角（历史口径保留）
PLACE_MIN_GAP = 20.5                     # 最小中心距（validate [30] 要求 ≥20）
CENTER_MARGIN = 2                        # 撒点边界留白（在 ceil(rx/ry) 之外再加）
FRAME_CLEAR_PAD = 2                      # 椭圆外接盒与寨框之间额外留白

# 用户点名「熊家聚材坊 / 白家聚材坊 / 熊家酒厂(表内作 熊家酒场) 等」，连同醉肆、
# 蜂箱、鳞盘、花酒行商一并回寨；酒肆 / 客栈等寨内功能格本来就在内城，不会再排到寨外。
INNER_BUILDINGS = {
    '东坡蜂箱': '熊家寨', '熊家聚材坊': '熊家寨', '熊家酒场': '熊家寨',
    '花酒行商': '古月寨',
    '醉肆': '白家寨', '东坡养鱼鳞盘': '白家寨', '白家聚材坊': '白家寨',
}
# 新增环带里的建筑格位（相对 frame 左上角 (R0,C0)；frame 内部 r 1..12 / c 1..11）
BLD_SLOTS = {
    '熊家寨': [('东坡蜂箱', 2, 10), ('熊家聚材坊', 4, 10), ('熊家酒场', 6, 10)],
    '古月寨': [('花酒行商', 2, 10)],
    '白家寨': [('醉肆', 2, 10), ('东坡养鱼鳞盘', 4, 10), ('白家聚材坊', 6, 10)],
}

# 三寨内城（逐格照抄，不改动；engine.MAPS / 地图.json 的权威内城口径保持原样）
INNER = {
 '古月寨': {
   'gate_c': 6, '本命蛊': '月光蛊', '流派': ['月道','光道'], 'regionId': 'guyue',
   'grid': [
     ['', '', '', '', '', '竹林', '寨门', '竹林', '竹林'],
     ['', '竹林深处', '竹林', '竹林', '竹林', '竹林', '路', '竹林', '竹林'],
     ['', '竹林深处', '竹林', '蛊室', '竹林', '竹林', '路', '酒肆', '竹林'],
     ['', '竹林深处', '竹林', '学堂', '路', '演武广场', '路', '客栈', '竹林'],
     ['', '竹林深处', '竹林', '竹林', '路', '路', '悬赏榜', '竹林', '竹林'],
     ['', '竹林深处', '竹林', '竹林', '路', '商铺', '竹林', '竹林', ''],
     ['', '竹林深处', '竹林', '竹林', '家主阁', '竹林', '竹林', '竹林深处', ''],
     ['', '竹林深处', '竹林', '竹林', '竹林', '竹林', '竹林深处', '竹林深处', ''],
     ['', '竹林深处', '竹林深处', '竹林深处', '竹林深处', '竹林深处', '', '', ''],
     ['', '', '', '', '', '', '', '', '']
   ]},
 '白家寨': {
   'gate_c': 6, '本命蛊': '溪流蛊', '流派': ['冰道','水道'], 'regionId': 'baijia',
   'grid': [
     ['', '', '', '竹林', '竹林', '竹林', '寨门', '竹林', ''],
     ['', '竹林深处', '竹林', '竹林', '路', '路', '路', '竹林', '竹林'],
     ['', '竹林深处', '竹林', '蛊室', '路', '商铺', '路', '酒肆', '竹林'],
     ['', '竹林深处', '竹林', '学堂', '路', '演武广场', '路', '客栈', '竹林'],
     ['', '竹林深处', '竹林', '竹林', '路', '路', '悬赏榜', '竹林', '竹林'],
     ['', '竹林深处', '竹林', '竹林', '路', '家主阁', '竹林', '竹林', ''],
     ['', '竹林深处', '竹林', '竹林', '竹林', '路', '竹林', '竹林深处', ''],
     ['', '竹林深处', '竹林', '竹林', '竹林', '竹林', '竹林深处', '竹林深处', ''],
     ['', '竹林深处', '竹林深处', '竹林深处', '竹林深处', '竹林深处', '竹林深处', '', ''],
     ['', '', '', '', '', '', '', '', '']
   ]},
 '熊家寨': {
   'gate_c': 5, '本命蛊': '熊力蛊', '流派': ['力道','奴道'], 'regionId': 'xiongjia',
   'grid': [
     ['', '', '', '', '竹林', '寨门', '竹林', '竹林', ''],
     ['', '竹林深处', '竹林', '竹林', '竹林', '路', '竹林', '竹林', ''],
     ['', '竹林深处', '竹林', '蛊室', '竹林', '路', '酒肆', '竹林', ''],
     ['', '竹林深处', '竹林', '学堂', '路', '演武广场', '路', '客栈', '竹林'],
     ['', '竹林深处', '竹林', '竹林', '路', '路', '悬赏榜', '竹林', '竹林'],
     ['', '竹林深处', '竹林', '竹林', '路', '商铺', '竹林', '竹林', ''],
     ['', '竹林深处', '竹林', '竹林', '家主阁', '竹林', '竹林', '竹林深处', ''],
     ['', '竹林深处', '竹林', '竹林', '竹林', '竹林', '竹林深处', '竹林深处', ''],
     ['', '竹林深处', '竹林深处', '竹林深处', '竹林深处', '竹林深处', '竹林深处', '', ''],
     ['', '', '', '', '', '', '', '', '']
   ]}
}

# 阶段2d：外框略微放大 12×11 → 14×13；三寨按整图重排 西北 / 中心 / 东南
FRAME = {
 '熊家寨': {'R0': 2,  'C0': 2},
 '古月寨': {'R0': 52, 'C0': 70},
 '白家寨': {'R0': 96, 'C0': 128},
}
FRAME_H, FRAME_W = 14, 13

# ---------------------------------------------------------------------------
# 方位图地点：名称 / 类别 / 说明（中心坐标由 SLOTS 自动分配）
# 阶段2d：7 个建筑类改「寨内建筑」，只留在 PLACES 作元数据，不铺野外区域
# ---------------------------------------------------------------------------
PLACES_DEF = [
 ('东坡蜂箱',      '寨内建筑', '大片蜂场，产蜂蜜。'),
 ('熊家聚材坊',    '寨内建筑', '兑换材料的寨属作坊。'),
 ('野松林',        '危险',     '松林幽深，兽力蛊虫出没。'),
 ('熊家酒场',      '寨内建筑', '酿猴豪酒的寨属酒场。'),
 ('狗熊岭',        '危险',     '熊家领地边界，犬熊盘踞。'),
 ('白骨原',        '资源',     '荒芜平原，遍地骨粉。'),
 ('黄金山',        '资源',     '露天金矿，青茅山外围。'),
 ('月兰花海',      '资源',     '月光蛊食材，月兰成海。'),
 ('地下溶洞·灵泉', '资源',     '元石根基，灵泉暗涌。'),
 ('月下竹林',      '危险',     '酒虫与青竹酒坊所酿，月下竹影最密。'),
 ('山鹿草甸',      '危险',     '血豪鹿王栖居，草药丰茂。'),
 ('山溪瀑布',      '危险',     '水蜗潜伏，近水易中毒。'),
 ('猴群石林',      '危险',     '群攻关卡，石林间猴群成阵。'),
 ('毒虫崖',        '危险',     '花酒传承一脉，蛊师毒腺之地。'),
 ('花酒行商',      '寨内建筑', '玉皮蛊与酒虫、花酒的行商。'),
 ('醉肆',          '寨内建筑', '白家酒肆，酒旗斜挑。'),
 ('狮子岭',        '危险',     '月痕兽适合栖息之岭。'),
 ('黑棘林',        '危险',     '大光蛊与月芒蛊方所出。'),
 ('寒潭·老千八',   '危险',     '寒潭极冷，火炉蛊可克。'),
 ('铁鳞坡',        '危险',     '山中王盘踞，需战甲方可过。'),
 ('刺棘林',        '危险',     '二转防御可过。'),
 ('豺狼领地',      '危险',     '兽群群攻之地。'),
 ('赤炎坡',        '危险',     '推荐月痕蛊应对。'),
 ('月兰花田',      '资源',     '月光蛊出没的花田。'),
 ('东坡养鱼鳞盘',  '寨内建筑', '鱼鳞蛊养殖的鳞盘。'),
 ('白家聚材坊',    '寨内建筑', '兑换材料的寨属作坊。'),
 ('大瀑布',        '资源',     '后山大瀑布。'),
 ('深潭·苦贝',     '资源',     '苦贝酒原料出处。'),
 ('溪流分支',      '资源',     '水道路线分支。'),
 ('轰雷山·禁地',   '禁地',     '三寨禁地，无人敢入。'),
]
PLACE_CAT_ORDER = ['资源', '设施', '危险', '禁地', '寨内建筑']

# 不规则竹林：中心 (r,c) / 椭圆半径 (rx,ry) / 生长次数 / 挖洞率
# 阶段2d：中心按 √1.5 缩放重排到 118×157，半径不变（竹林不放大，避免盖满整图）
BAMBOO_SEEDS = [
 (15, 42, 7, 6, 160, .06), (22, 98, 8, 7, 180, .07),
 (32, 56, 7, 6, 150, .06), (37,118, 8, 6, 175, .08),
 (47, 24, 7, 6, 150, .06), (56,113, 7, 6, 160, .07),
 (64, 37, 8, 6, 170, .07), (66, 86, 8, 7, 180, .07),
 (76,122, 8, 6, 170, .07), (81, 24, 7, 6, 150, .06),
 (88, 49, 8, 6, 165, .07), (98, 76, 8, 7, 180, .07),
 (103,37, 7, 6, 150, .06), (108,93, 8, 6, 170, .07),
 (110,118,6, 5, 130, .06), (10, 73, 6, 5, 130, .06),
 (42,137, 7, 5, 140, .07), (69,142, 6, 5, 130, .06),
 ( 4, 24, 2, 1,   5, .0),   # 小块：长≤3 / 宽≤2 / 格数≤6，验证「不满足条件不误转深处」
]

ROCK_RATE = 0.012
ROCK_CLUSTER = 0.35


def slot_assignment():
    """23 个野外地点 → 23 个中心坐标；禁地固定东北角，其余按方位图顺序行优先分配。"""
def frame_clear(cr, cc, rx, ry):
    """整片椭圆（外接盒 + 余量）是否完全避开三寨 frame。"""
    for f in FRAME.values():
        R0, C0 = f['R0'], f['C0']
        if (cr - rx - FRAME_CLEAR_PAD <= R0 + FRAME_H - 1 and
            cr + rx + FRAME_CLEAR_PAD >= R0 and
            cc - ry - FRAME_CLEAR_PAD <= C0 + FRAME_W - 1 and
            cc + ry + FRAME_CLEAR_PAD >= C0):
            return False
    return True


def boundary_ok(cr, cc):
    mr = math.ceil(PLACE_RX) + CENTER_MARGIN
    mc = math.ceil(PLACE_RY) + CENTER_MARGIN
    return mr <= cr < ROWS - mr and mc <= cc < COLS - mc


def scatter_centers():
    """23 个不规则中心：候选池 + 最远点采样；返回 {地点名: (r,c)}。

    独立性：用 SEED+1 的独立随机流，不扰动竹林 / 山岩原有 RND 序列。
    """
    rnd = random.Random(SEED + 1)
    cands = []
    for r in range(10, ROWS - 10, 2):
        for c in range(10, COLS - 10, 2):
            cr, cc = r + rnd.randint(-2, 2), c + rnd.randint(-3, 3)
            if not boundary_ok(cr, cc): continue
            if not frame_clear(cr, cc, PLACE_RX, PLACE_RY): continue
            if math.hypot(cr - BAN_CENTER[0], cc - BAN_CENTER[1]) < PLACE_MIN_GAP: continue
            cands.append((cr, cc))
    cands = list(dict.fromkeys(cands))
    rnd.shuffle(cands)
    placed = [BAN_CENTER]
    # 阶段2c 口径：三寨出生点 ±20 内至少各有 1 个地点区域（出寨就有历练点）。
    # 2h 改不规则撒点后，先为每个寨预留一个「近寨但不压寨框」的中心。
    for v, f in FRAME.items():
        br, bc = f['R0'] + 1, f['C0'] + 1 + INNER[v]['gate_c']
        near = [p for p in cands
                if abs(p[0]-br) <= 20 and abs(p[1]-bc) <= 20
                and all(math.hypot(p[0]-q[0], p[1]-q[1]) >= PLACE_MIN_GAP for q in placed)]
        if not near:
            raise SystemExit('%s 出生点 20 格内找不到合规中心' % v)
        placed.append(rnd.choice(near))
    for _ in range(23 - len(placed)):
        pool = []
        for p in cands:
            if p in placed: continue
            md = min(math.hypot(p[0]-q[0], p[1]-q[1]) for q in placed)
            if md >= PLACE_MIN_GAP: pool.append((md, p))
        if not pool:
            raise SystemExit('中心撒点失败：候选耗尽（已放 %d 个）' % len(placed))
        pool.sort(key=lambda x: -x[0])
        # 在「离已选点最远」的前 25% 里随机挑：保证间距，又打散规整感
        placed.append(rnd.choice(pool[:max(1, len(pool)//4)])[1])
    assert len(placed) == 23
    bands = [sum(1 for p in placed if (p[0]-10)//22 == b) for b in range(5)]
    assert min(bands) >= 2, '中心行带覆盖不均：%s' % bands
    # 按「行带 → 由左到右」排序后依次分给 PLACES_DEF，方位语义不至于完全乱序
    rest = sorted((p for p in placed if p != BAN_CENTER), key=lambda x: (x[0]//22, x[1]))
    out, k = {}, 0
    for name, cat, desc in PLACES_DEF:
        if name in INNER_BUILDINGS: continue
        if name == '轰雷山·禁地': out[name] = BAN_CENTER
        else: out[name] = rest[k]; k += 1
    assert k == 22 and len(out) == 23, '野外地点分配异常 k=%d out=%d' % (k, len(out))
    return out

def build():
    g = [['草地' for _ in range(COLS)] for _ in range(ROWS)]
    owner = [[None for _ in range(COLS)] for _ in range(ROWS)]
    regions = {}

    # 1) 三寨内城 + 寨墙框 + 新增环带（建筑全在寨墙内）
    for v, f in FRAME.items():
        R0, C0 = f['R0'], f['C0']; d = INNER[v]; inner = d['grid']
        IH, IW = len(inner), len(inner[0])
        gate_c = C0 + 1 + d['gate_c']
        for r in range(R0, R0 + FRAME_H):
            for c in range(C0, C0 + FRAME_W):
                owner[r][c] = v
                edge = (r == R0 or r == R0 + FRAME_H - 1 or
                        c == C0 or c == C0 + FRAME_W - 1)
                if r == R0 and c == gate_c: g[r][c] = '寨门'
                elif edge: g[r][c] = '寨墙'
                else:
                    ir, ic = r - R0 - 1, c - C0 - 1
                    # 内城逐格照抄；多出的一圈环带先填「路」保证寨内连通
                    g[r][c] = inner[ir][ic] if (ir < IH and ic < IW) else '路'
        # 阶段2d：寨属建筑落在环带内（不是野外），酒肆/客栈等原本就在内城
        for name, dr, dc in BLD_SLOTS[v]:
            g[R0 + dr][C0 + dc] = name
        regions[v] = {
            'regionId': d['regionId'], 'faction': v,
            'r0': R0, 'c0': C0, 'h': FRAME_H, 'w': FRAME_W,
            'innerR0': R0 + 1, 'innerC0': C0 + 1,
            '内城高': IH, '内城宽': IW,
            'gate': {'r': R0, 'c': gate_c},
            'gateOuter': {'r': R0 - 1, 'c': gate_c},
            'birth': {'r': R0 + 1, 'c': gate_c},
            '本命蛊': d['本命蛊'], '流派': d['流派'],
            '建筑': [n for n, _, _ in BLD_SLOTS[v]],
            '遭遇表': {'竹林': 0.25, '竹林深处': 0.40},
            '危险权重': {'竹林': 8, '竹林深处': 16},
            '有瀑布与花酒传承': False  # 2w：已迁到三寨之间的青茅山地块
        }

    # 2) 阶段2h：先铺 23 片野外区域（占位 claimed），再铺路 —— 路才不会穿过地区
    assign = scatter_centers()
    claimed = set()
    places, areas, tile_map, deep_tiles = {}, {}, {}, {}
    area_report = []

    def collect(cr, cc, rx, ry):
        """在 (cr,cc) 周围收集可占地格，返回 [(r,c,d)]；d 为归一化距离。"""
        out = []
        for r in range(cr - math.ceil(rx), cr + math.ceil(rx) + 1):
            for c in range(cc - math.ceil(ry), cc + math.ceil(ry) + 1):
                if not (0 <= r < ROWS and 0 <= c < COLS): continue
                if owner[r][c] is not None: continue          # 寨墙 / 内城 / 环带
                if g[r][c] in ('路', '寨门', '寨墙'): continue
                if (r, c) in claimed: continue               # 先到先得，互不重叠
                d = math.sqrt(((r - cr) / rx) ** 2 + ((c - cc) / ry) ** 2)
                noise = (((r * 73856093) ^ (c * 19349663)) % 1000) / 1000.0
                if d <= 1.0 + EDGE_JITTER * (noise - 0.5):
                    out.append((r, c, d))
        return out

    for name, cat, desc in PLACES_DEF:
        if name in INNER_BUILDINGS: continue
        cr, cc = assign[name]
        assert frame_clear(cr, cc, PLACE_RX, PLACE_RY), '%s 中心压寨框 r%dc%d' % (name, cr, cc)
        rx, ry = PLACE_RX, PLACE_RY
        cells = collect(cr, cc, rx, ry)
        # 放大兜底：只在「放大后仍不碰寨框」时允许，避免被寨框裁出缺角
        while len(cells) < PLACE_MIN_CELLS and rx < PLACE_RX_MAX:
            nrx, nry = rx + 1, ry + 1
            if not frame_clear(cr, cc, nrx, nry): break
            rx, ry = nrx, nry
            cells = collect(cr, cc, rx, ry)
        edge_n = deep_n = 0
        for r, c, d in cells:
            claimed.add((r, c))
            if d <= DEEP_RATIO:
                g[r][c] = name + '·深处'; deep_n += 1
            else:
                g[r][c] = name; edge_n += 1
        total = edge_n + deep_n
        thick = round((1 - DEEP_RATIO) * min(rx, ry), 1)
        places[name] = {
            '名称': name, '类别': cat, 'r': cr, 'c': cc, '说明': desc,
            '危险': cat in ('危险', '禁地'),
            '状态': '地形区域已建 · 功能按各点挂靠，遇怪见 encounter',
            '遇怪': {
                '概率': '边缘低危 普通40% / 深处高危 普通40%+首领15%',
                '怪物': '按 历练点怪物表.json 挂靠，首领只在深处高危格出现',
                '状态': '已实装 · 阶段2c 区域化 / 2d 放大 / 2h 重排'
            },
            '区域': {'类型': '野外区域', '边缘地形': name, '深处地形': name + '·深处',
                     '中心': {'r': cr, 'c': cc}, '半径': {'rx': round(rx, 2), 'ry': round(ry, 2)},
                     '边缘格数': edge_n, '深处格数': deep_n, '总格数': total,
                     '边缘厚度': thick}
        }
        areas[name] = {
            '名称': name, '类别': cat, '边缘': name, '深处': name + '·深处',
            'r': cr, 'c': cc, 'rx': round(rx, 2), 'ry': round(ry, 2),
            '边缘格数': edge_n, '深处格数': deep_n, '总格数': total,
            '边缘厚度': thick, '深处比例': DEEP_RATIO
        }
        tile_map[name] = name
        tile_map[name + '·深处'] = name
        deep_tiles[name + '·深处'] = True
        area_report.append((name, cr, cc, rx, ry, edge_n, deep_n, total))

    # 3) 阶段2h：路改为「绕开全部已占区域的 Dijkstra」，不再是一条笔直长折线
    def carve_road(src, dst):
        """在非地区格上找最短路；地区格 / 寨墙 / 山岩 禁行，起终点（寨门外侧）放行。"""
        def walkable(r, c):
            if not (0 <= r < ROWS and 0 <= c < COLS): return False
            if (r, c) == src or (r, c) == dst: return True
            if (r, c) in claimed: return False
            if owner[r][c] is not None: return False
            return g[r][c] not in ('', '寨墙', '山岩', '寨门')
        def cost(r, c):
            # 确定性噪声：让路有自然弯曲，同时不偏离最短路太远
            return 1 + (((r * 73856093) ^ (c * 19349663)) % 5) * 0.15
        dist = {src: 0.0}; prev = {src: None}
        q = [(0.0, src[0], src[1])]
        while q:
            d, r, c = heapq.heappop(q)
            if d > dist.get((r, c), float('inf')) + 1e-9: continue
            if (r, c) == dst: break
            for dr, dc in ((1,0),(-1,0),(0,1),(0,-1)):
                nr, nc = r + dr, c + dc
                if not walkable(nr, nc): continue
                nd = d + cost(nr, nc)
                if nd < dist.get((nr, nc), float('inf')) - 1e-9:
                    dist[(nr, nc)] = nd; prev[(nr, nc)] = (r, c)
                    heapq.heappush(q, (nd, nr, nc))
        if dst not in prev: raise SystemExit('三寨门外侧寻路失败：%s → %s' % (src, dst))
        path, cur = [], dst
        while cur is not None:
            path.append(cur); cur = prev[cur]
        path.reverse()
        for r, c in path:
            if g[r][c] == '草地': g[r][c] = '路'
        return path

    x = regions['熊家寨']['gateOuter']
    y = regions['古月寨']['gateOuter']
    z = regions['白家寨']['gateOuter']
    road_paths = [
        carve_road((x['r'], x['c']), (y['r'], y['c'])),
        carve_road((y['r'], y['c']), (z['r'], z['c'])),
    ]
    for q in (x, y, z):
        if owner[q['r']][q['c']] is None and g[q['r']][q['c']] == '草地':
            g[q['r']][q['c']] = '路'

    # 4) 阶段2d：7 个建筑类地点只登记元数据（已回寨内），不铺野外格
    for name, cat, desc in PLACES_DEF:
        if name not in INNER_BUILDINGS: continue
        v = INNER_BUILDINGS[name]
        slot = next((s for s in BLD_SLOTS[v] if s[0] == name), None)
        assert slot, '%s 未在 %s 的环带格位登记' % (name, v)
        _, dr, dc = slot
        R0, C0 = FRAME[v]['R0'], FRAME[v]['C0']
        assert g[R0 + dr][C0 + dc] == name, '%s 未落到寨墙内' % name
        places[name] = {
            '名称': name, '类别': '寨内建筑', '归属山寨': v,
            'r': R0 + dr, 'c': C0 + dc, '说明': desc,
            '危险': False,
            '状态': '已迁回寨内 · 建筑格已落寨墙内 · 功能挂起',
            '遇怪': {'状态': '寨内不刷怪', '概率': 0, '怪物': '无'},
            '区域': {'类型': '寨内建筑', '归属山寨': v,
                     '格位': {'r': R0 + dr, 'c': C0 + dc},
                     '边缘地形': name, '说明': '位于寨墙内，不铺野外区域，不刷怪'}
        }


    # 中心格校验：必须落在该地点自身的地形（边缘或深处）
    for name, cat, desc in PLACES_DEF:
        if name in INNER_BUILDINGS: continue
        cr, cc = assign[name]
        if g[cr][cc] not in (name, name + '·深处'):
            raise SystemExit('地点中心未落在本区域：%s r%dc%d = %s' % (name, cr, cc, g[cr][cc]))
        if places[name]['区域']['总格数'] < 100:
            raise SystemExit('地点区域不足 100 格：%s = %d' %
                             (name, places[name]['区域']['总格数']))

    # 硬约束：寨内建筑只出现在寨墙内；野外地点区域不含任何寨内建筑名
    for name in INNER_BUILDINGS:
        v = INNER_BUILDINGS[name]; f = FRAME[v]
        hits = [(r, c) for r in range(ROWS) for c in range(COLS) if g[r][c] == name]
        assert len(hits) == 1, '%s 在全局出现 %d 次' % (name, len(hits))
        r, c = hits[0]
        assert (f['R0'] <= r < f['R0'] + FRAME_H and
                f['C0'] <= c < f['C0'] + FRAME_W), '%s 排到寨外了' % name
        for a in areas.values():
            assert a['边缘'] != name and a['深处'] != name, '%s 混进野外区域' % name
    # 阶段2h 硬约束：路不穿地区 / 地区不被寨框裁 / 中心不整齐 / 间距达标
    for name, a in areas.items():
        assert a['总格数'] >= 185, '%s 区域不足 185 格：%d' % (name, a['总格数'])
        assert frame_clear(a['r'], a['c'], a['rx'], a['ry']), '%s 椭圆压寨框' % name
    _cs = list(assign.values())
    _gap = min(math.hypot(_cs[i][0]-_cs[j][0], _cs[i][1]-_cs[j][1])
               for i in range(len(_cs)) for j in range(i+1, len(_cs)))
    assert _gap >= 20, '最小中心距不足 20：%.2f' % _gap
    _road_in_area = [(r, c) for (r, c) in claimed if g[r][c] == '路']
    assert not _road_in_area, '路穿过地区 %d 格：%s' % (len(_road_in_area), _road_in_area[:3])
    _rows = sorted(set(p[0] for p in _cs)); _cols = sorted(set(p[1] for p in _cs))
    assert len(_rows) >= 12 and len(_cols) >= 12, '中心仍像等距格位：行%d 列%d' % (len(_rows), len(_cols))


    deep_tiles['竹林深处'] = True

    # 5) 不规则竹林：椭圆约束下随机生长 + 挖洞（只在草地，天然绕开地点与路）
    for cr, cc, rx, ry, grow, hole in BAMBOO_SEEDS:
        cells = {(cr, cc)}
        for _ in range(grow):
            sr, sc = RND.choice(tuple(cells))
            dr, dc = RND.choice(((1,0),(-1,0),(0,1),(0,-1)))
            nr, nc = sr + dr, sc + dc
            if not (0 <= nr < ROWS and 0 <= nc < COLS): continue
            if owner[nr][nc] is not None or g[nr][nc] != '草地': continue
            er, ec = (nr - cr) / rx, (nc - cc) / ry
            if er * er + ec * ec <= 1 + 0.28 * (RND.random() - 0.5):
                cells.add((nr, nc))
        for cell in list(cells):
            if hole and RND.random() < hole and len(cells) > 4:
                cells.discard(cell)
        for r, c in cells:
            if owner[r][c] is None and g[r][c] == '草地': g[r][c] = '竹林'

    # 6) 整片竹林 → 内部深处（算法不变）
    def wild_b(r, c):
        return (0 <= r < ROWS and 0 <= c < COLS and owner[r][c] is None
                and g[r][c] == '竹林')
    seen = set(); blocks = []
    for r in range(ROWS):
        for c in range(COLS):
            if (r, c) in seen or not wild_b(r, c): continue
            q = deque([(r, c)]); seen.add((r, c)); blk = []
            while q:
                cr, cc = q.popleft(); blk.append((cr, cc))
                for dr, dc in ((1,0),(-1,0),(0,1),(0,-1)):
                    nx = (cr+dr, cc+dc)
                    if nx not in seen and wild_b(*nx): seen.add(nx); q.append(nx)
            rs = [x[0] for x in blk]; cs = [x[1] for x in blk]
            h = max(rs)-min(rs)+1; w = max(cs)-min(cs)+1; n = len(blk)
            ok = (h > 3 and w > 1 and n > 8)
            info = {'r0':min(rs),'c0':min(cs),'长':h,'宽':w,'格数':n,'判定':ok,'深处格数':0}
            blocks.append(info)
            if not ok: continue
            S = set(blk); dist = {}; dq = deque()
            for cell in blk:
                cr2, cc2 = cell
                if any((cr2+dr, cc2+dc) not in S for dr, dc in ((1,0),(-1,0),(0,1),(0,-1))):
                    dist[cell] = 0; dq.append(cell)
            while dq:
                cr2, cc2 = dq.popleft()
                for dr, dc in ((1,0),(-1,0),(0,1),(0,-1)):
                    nx = (cr2+dr, cc2+dc)
                    if nx in S and nx not in dist:
                        dist[nx] = dist[(cr2,cc2)] + 1; dq.append(nx)
            maxd = max(dist.values()) if dist else 0
            k = max(1, min(ERODE, maxd))
            inner = [x for x in blk if dist.get(x, 0) >= k]
            if not inner and blk: inner = [max(blk, key=lambda x: dist.get(x, 0))]
            for cr2, cc2 in inner: g[cr2][cc2] = '竹林深处'
            info['深处格数'] = len(inner)

    # 7) 少量山岩：只撒草地
    for r in range(ROWS):
        for c in range(COLS):
            if owner[r][c] is not None or g[r][c] != '草地': continue
            if RND.random() < ROCK_RATE:
                g[r][c] = '山岩'
                if RND.random() < ROCK_CLUSTER:
                    dr, dc = RND.choice(((1,0),(-1,0),(0,1),(0,-1)))
                    nr, nc = r+dr, c+dc
                    if (0 <= nr < ROWS and 0 <= nc < COLS and owner[nr][nc] is None
                            and g[nr][nc] == '草地'): g[nr][nc] = '山岩'

    # 8) 连通性兜底
    def passable(r, c):
        return 0 <= r < ROWS and 0 <= c < COLS and g[r][c] not in ('', '寨墙', '山岩')
    def conn(a, b):
        A, B = regions[a]['birth'], regions[b]['birth']
        q = deque([(A['r'], A['c'])]); seen2 = {(A['r'], A['c'])}
        while q:
            r, c = q.popleft()
            if (r, c) == (B['r'], B['c']): return True
            for dr, dc in ((1,0),(-1,0),(0,1),(0,-1)):
                nx = (r+dr, c+dc)
                if nx not in seen2 and passable(*nx): seen2.add(nx); q.append(nx)
        return False
    if not all(conn(a, b) for a, b in
               (('熊家寨','古月寨'), ('古月寨','白家寨'), ('熊家寨','白家寨'))):
        for r in range(ROWS):
            for c in range(COLS):
                if g[r][c] == '山岩': g[r][c] = '草地'

    return g, regions, places, areas, tile_map, deep_tiles, blocks, area_report


def world_js(g, regions, places, areas, tile_map, deep_tiles):
    def row(a): return '[' + ','.join(json.dumps(x, ensure_ascii=False) for x in a) + ']'
    gj = '[\n' + ',\n'.join('      ' + row(r) for r in g) + '\n    ]'
    def js_obj(o): return json.dumps(o, ensure_ascii=False, indent=2).replace('\n', '\n    ')
    rj, pj = js_obj(regions), js_obj(places)
    aj, tj, dj = js_obj(areas), js_obj(tile_map), js_obj(deep_tiles)
    return f'''  /* === WORLD_GRID_BEGIN === 由 建大地图.py 生成，勿手改 === */
  const WORLD = {{
    rows: {ROWS}, cols: {COLS},
    grid: {gj},
    REGIONS: {rj},
    PLACES: {pj},
    PLACE_AREAS: {aj},
    PLACE_TILE_MAP: {tj},
    DEEP_TILES: {dj},
    VIEW_RADIUS: {VIEW_RADIUS}, PATH_MAX_STEPS: {PATH_MAX_STEPS}, ERODE: {ERODE}
  }};
  function tileWorld(r, c) {{ return (WORLD.grid[r] || [])[c] || ''; }}
  function passableWorld(r, c) {{
    const t = tileWorld(r, c);
    return r >= 0 && r < WORLD.rows && c >= 0 && c < WORLD.cols &&
      t !== '' && t !== '寨墙' && t !== '山岩';
  }}
  function regionFactionAt(r, c) {{
    for (const k in WORLD.REGIONS) {{
      const x = WORLD.REGIONS[k];
      if (r >= x.r0 && r < x.r0 + x.h && c >= x.c0 && c < x.c0 + x.w) return x.faction;
    }} return null;
  }}
  function regionAt(r, c) {{
    for (const k in WORLD.REGIONS) {{
      const x = WORLD.REGIONS[k];
      if (r >= x.r0 && r < x.r0 + x.h && c >= x.c0 && c < x.c0 + x.w) return x.regionId;
    }} return 'wild';
  }}
  /** 地形值 → 地点元数据；「地点名·深处」也归到同一地点；寨内建筑直接命中 PLACES */
  function placeInfo(t) {{
    if (Object.prototype.hasOwnProperty.call(WORLD.PLACES, t)) return WORLD.PLACES[t];
    const n = WORLD.PLACE_TILE_MAP[t];
    return n ? WORLD.PLACES[n] : null;
  }}
  /** 地形值 → 野外地点区域元数据（寨内建筑无区域，返回 null） */
  function placeAreaOf(t) {{
    const n = WORLD.PLACE_TILE_MAP[t];
    return n ? WORLD.PLACE_AREAS[n] : null;
  }}
  /** 是否深处高危地块（地点深处 + 竹林深处） */
  function isDeepTile(t) {{
    return t === '竹林深处' || !!WORLD.DEEP_TILES[t];
  }}
  function viewportOf(r, c) {{
    const k = WORLD.VIEW_RADIUS, r0 = r - k, c0 = c - k, out = [];
    for (let rr = r0; rr <= r + k; rr++) {{
      const line = [];
      for (let cc = c0; cc <= c + k; cc++) line.push(tileWorld(rr, cc));
      out.push(line);
    }}
    return {{ r0: r0, c0: c0, r: r, c: c, grid: out }};
  }}
  function findPathWorld(sr, sc, tr, tc) {{
    if (!passableWorld(tr, tc)) return null;
    if (Math.abs(tr - sr) > WORLD.VIEW_RADIUS || Math.abs(tc - sc) > WORLD.VIEW_RADIUS) return null;
    const local = (r, c) => {{
      const f = regionFactionAt(r, c) || regionFactionAt(sr, sc);
      return f ? CFG.DANGER_COST : {{ '竹林': 8, '竹林深处': 16 }};
    }};
    const key = (r, c) => r + ',' + c;
    const dist = {{ [key(sr, sc)]: 0 }}, prev = {{ [key(sr, sc)]: null }}, q = [[0, sr, sc]];
    while (q.length) {{
      q.sort((a, b) => a[0] - b[0]);
      const [d, r, c] = q.shift();
      if (d > (dist[key(r, c)] ?? Infinity)) continue;
      if (r === tr && c === tc) break;
      for (const [dr, dc] of [[-1,0],[1,0],[0,-1],[0,1]]) {{
        const nr = r + dr, nc = c + dc, k = key(nr, nc);
        if (!passableWorld(nr, nc)) continue;
        const w = 1 + (local(nr, nc)[tileWorld(nr, nc)] || 0);
        const nd = d + w;
        if (nd < (dist[k] ?? Infinity)) {{ dist[k] = nd; prev[k] = [r, c]; q.push([nd, nr, nc]); }}
      }}
    }}
    const k = key(tr, tc);
    if (!(k in prev)) return null;
    const path = []; let cur = [tr, tc];
    while (cur) {{ path.unshift(cur); cur = prev[key(cur[0], cur[1])]; }}
    path.shift();
    return path.length > WORLD.PATH_MAX_STEPS ? null : path;
  }}
  function gateNeedsTwo(zhuan, fromR, fromC, toR, toC) {{
    const a = regionFactionAt(fromR, fromC), b = regionFactionAt(toR, toC);
    return !!a && !b && zhuan < 2;
  }}
  /* === WORLD_GRID_END === */'''


def main():
    g, regions, places, areas, tile_map, deep_tiles, blocks, report = build()
    flat = [t for row in g for t in row]
    counts = {k: flat.count(k) for k in
              ('草地','路','寨墙','山岩','竹林','竹林深处','寨门')}
    for cat in PLACE_CAT_ORDER:
        counts['地点·' + cat] = sum(1 for p in places.values() if p['类别'] == cat)
    counts['地点·合计'] = len(places)
    counts['地点·野外区域'] = len(areas)
    counts['寨内建筑格'] = sum(1 for t in flat if t in INNER_BUILDINGS)
    counts['地点格·边缘低危'] = sum(a['边缘格数'] for a in areas.values())
    counts['地点格·深处高危'] = sum(a['深处格数'] for a in areas.values())
    counts['地点格·合计'] = counts['地点格·边缘低危'] + counts['地点格·深处高危']

    data = {
      'meta': {
        '说明': '阶段2d：整图面积 ×1.5（118×157=18526）、历练点片区面积 ×1.2、'
                '山寨外框 12×11→14×13 加环带、7 个建筑类地点收回寨内、'
                '野外 23 片按 5×5 格位重排（行间距23 / 列间距31）不再挤',
        'rows': ROWS, 'cols': COLS, '总格数': ROWS*COLS,
        '上一版格数': 12288, '相对上一版倍数': round(ROWS*COLS/12288, 2),
        '最初格数': 8034, '面积倍数': round(ROWS*COLS/1610, 2),
        '随机种子': SEED,
        'ERODE': ERODE, 'VIEW_RADIUS': VIEW_RADIUS, 'PATH_MAX_STEPS': PATH_MAX_STEPS,
        '寨墙': '外圈一圈，不可移动不可选择；寨门为唯一开口；寨门格算寨内',
        '路': '阶段2h：Dijkstra 在三个寨门外侧之间绕开 23 片野外区域连通；'
              '路格不属于任何地区、不穿过地区；山岩不盖路，路不是唯一通道',
        '山岩': '少量不可通行障碍，仅撒草地；生成后 BFS 校验三寨仍连通',
        '竹林': '不规则形状：椭圆约束随机生长 + 挖洞；阶段2d 中心按 √1.5 缩放重排，半径不变',
        '竹林深处规则': '四邻连通竹林块：长>3 且 宽>1 且 格数>8 → 内部腐蚀 %d 层变深处；寨内逐格照抄不参与' % ERODE,
        '整图放大': {'上一版': '96×128 = 12288', '本版': '118×157 = 18526',
                   '倍率': round(ROWS*COLS/12288, 3),
                   '口径': '面积 ×1.5，行列各 ×√1.5≈1.225（与阶段2a「大小×1.5」同为面积口径）'},
        '点位放大': {'倍率': PLACE_SCALE, '半径': {'rx': round(PLACE_RX,3), 'ry': round(PLACE_RY,3)},
                   '口径': '面积 ×1.2 → 半径 ×√1.2≈1.095（浮点半径）',
                   '每片最小格数': PLACE_MIN_CELLS, '半径上限': PLACE_RX_MAX,
                   '深处比例': DEEP_RATIO, '边界扰动': EDGE_JITTER,
                   '边缘厚度': '约 3.7 格（(1-0.52)×min(rx,ry)）',
                   '中心排布': '阶段2h：弃用 5×5 等距格位（原行间距23/列间距31 太整齐），'
                              '改「候选池 + 最远点采样（top-K 随机打破平局）」撒 23 个不规则中心；'
                              '最小中心距 %.1f、5 条行带覆盖、固定种子 %d+1、'
                              '轰雷山·禁地仍固定东北角 (12,140)' % (PLACE_MIN_GAP, SEED),
                   '互不重叠': '先到先得 claimed 集合；只落草地，跳过寨墙 / 内城 / 环带 / 路 / 寨门；'
                              '阶段2h 起「先铺区域再铺路」，区域不再被路切开；'
                              '撒点时整片椭圆与三寨 frame 保持 ≥2 格余量，不被寨框裁出缺角'},
        '山寨扩环': {'外框': '12×11 → 14×13（略微放大，面积 ×1.38）',
                   '内城': '10×9 逐格照抄不动；engine.MAPS / 地图.json 权威内城口径保持原样',
                   '新增环带': 'frame 内多出右侧 2 列 + 下方 2 行，填「路」保证寨内连通',
                   '方位重排': '熊家西北 (2,2) / 古月中心 (52,70) / 白家东南 (96,128)',
                   '寨内建筑': '7 个建筑类地点落在环带格位，全部在寨墙内；'
                              '酒肆/客栈/商铺等原本就在内城，不会排到寨外'},
        '建筑回寨': {
          '地点': list(INNER_BUILDINGS.keys()),
          '归属': INNER_BUILDINGS,
          '口径': '用户点名「熊家聚材坊 / 白家聚材坊 / 熊家酒厂(表内 熊家酒场) 等听起来就是建筑的」，'
                 '连同东坡蜂箱 / 东坡养鱼鳞盘 / 醉肆 / 花酒行商一并改为寨子的建筑；'
                 'PLACES 仍保留 30 键（元数据），但类别改「寨内建筑」、寨内不刷怪、不再铺野外区域',
          '怪表': '历练点怪物表.json 本身不动（数值留档）；服务端 MOB_TILES 跳过寨内建筑地点，'
                 '东坡蜂箱 / 花酒行商 两个怪表点位不再在野外刷怪',
          '硬约束': '7 个建筑地形值在全局只出现 1 次且必在所属寨 frame 内；'
                   '23 片野外区域不含任何寨内建筑名',
        },
        '野外遭遇': 'Q136 分段不变；只有深处高危格（含竹林深处）才有首领段，边缘低危首领段为 0',
        '刷怪登记': '竹林深处 野猪 40% / 野猪王 15%；野猪王 血500 攻60 速12',
        '阶段2h': {
          '用户口径': '不能有路穿过那几片地区 / 有的地区被山寨占掉 / 地区排列太整齐',
          '根因': '旧版先铺一条笔直长折线再铺地区，地区 collect 跳过路格 → 6 片地区被切开共 93 格；'
                  '5×5 等距格位 (12,16) 的椭圆与熊家寨 frame 重叠，被吃掉 81 格；'
                  '行间距恒 23 / 列间距恒 31，肉眼是完美棋盘',
          '修法': '生成顺序改为「先铺 23 片区域 → 再 Dijkstra 绕行铺路」；'
                  '中心改候选池 + 最远点采样，撒点即避开寨框；固定种子不漂移',
          '不动': '118×157=18526 格 / 三寨内城 / 7 建筑回寨 / 视口 7 / 寻路 30 步 / '
                  '竹林与山岩算法 / PLACES 30 键 / 野外 23 片 / 每片 ≥185 格 / 最小中心距 ≥20',
        },
        '旧存档': '不用清档；地图尺寸未变，explored / marks 字段自动补齐',
        '竹林块统计': blocks,
        '地形计数': counts,
        '地点区域统计': [
          {'名称': n, '中心': {'r': r, 'c': c}, '半径': {'rx': round(rx,2), 'ry': round(ry,2)},
           '边缘格数': e, '深处格数': d, '总格数': t}
          for n, r, c, rx, ry, e, d, t in report
        ],
      },
      'grid': g, 'REGIONS': regions, 'PLACES': places,
      'PLACE_AREAS': areas, 'PLACE_TILE_MAP': tile_map, 'DEEP_TILES': deep_tiles,
    }
    # 阶段2w：后山瀑布 / 花酒传承迁到三寨之间的青茅山地块（上下相邻）
    g[81][109] = '后山瀑布'; g[82][109] = '花酒传承'
    data['grid'] = g
    (ROOT/'大地图.json').write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding='utf-8')

    p = ROOT/'engine.js'; s = p.read_text(encoding='utf-8')
    js = world_js(g, regions, places, areas, tile_map, deep_tiles)
    pat = re.compile(r'  /\* === WORLD_GRID_BEGIN ===.*?/\* === WORLD_GRID_END === \*/', re.S)
    if pat.search(s): s = pat.sub(lambda m: js, s, count=1)
    else:
        anchor = '  // ---------------- 三寨地图（权威，与 地图.json 一致） ----------------'
        if anchor not in s: raise SystemExit('engine.js 缺插入锚点')
        s = s.replace(anchor, js + '\n\n' + anchor, 1)
    old = "    const t = tileAt(grid, r, c);\n    return r >= 0 && r < grid.length && c >= 0 && c < grid[0].length && t !== '' && t !== '寨墙';"
    new = ("    const t = tileAt(grid, r, c);\n"
           "    return r >= 0 && r < grid.length && c >= 0 && c < grid[0].length &&\n"
           "      t !== '' && t !== '寨墙' && t !== '山岩';")
    if old in s: s = s.replace(old, new, 1)
    p.write_text(s, encoding='utf-8')

    print('全局网格 %d×%d = %d 格（上一版 12288，面积 ×%s）' %
          (ROWS, COLS, ROWS*COLS, round(ROWS*COLS/12288, 2)))
    print('地形计数', counts)
    print('野外区域：%d 片，最小 %d 格 / 最大 %d 格 / 合计 %d 格' %
          (len(report), min(x[7] for x in report), max(x[7] for x in report),
           sum(x[7] for x in report)))
    print('深处高危格 %d / 边缘低危格 %d；寨内建筑格 %d' %
          (counts['地点格·深处高危'], counts['地点格·边缘低危'], counts['寨内建筑格']))
    print('竹林连通块 %d 个，判定成立 %d 个；竹林深处总格数 %d' %
          (len(blocks), sum(1 for b in blocks if b['判定']), flat.count('竹林深处')))
    print('不满足条件块是否被误转：', [b['深处格数'] for b in blocks if not b['判定']])
    for v in ('熊家寨','古月寨','白家寨'):
        q = regions[v]
        print('  %s frame r%dc%d %dx%d / 墙口 r%dc%d / 出生 r%dc%d / 建筑 %s' %
              (v, q['r0'], q['c0'], q['h'], q['w'],
               q['gate']['r'], q['gate']['c'], q['birth']['r'], q['birth']['c'],
               '、'.join(q['建筑'])))
    for n, r, c, rx, ry, e, d, t in report:
        print('  %s 中心 r%dc%d 半径%.1f×%.1f → 边缘%d / 深处%d / 共%d 格' %
              (n, r, c, rx, ry, e, d, t))

if __name__ == '__main__':
    main()
