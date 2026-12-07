#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""青茅山 · 南疆整图生成器（阶段 2m）

方案敲定书 §7 六件待拍板按推荐项落地：
  ① 出生点口径：内城 10×9 与出生格相对寨门的偏移逐格不动，三寨全局坐标可重排 → 品字聚拢
  ② 青茅山锚在示例图「龟背山位置」SVG (470,440)；山体跨黄龙江，三寨群落在陆侧不压江
  ③ 龟背山：SVG 未画 → 降为青茅山核心区内的子地点名（地名不丢，不再占独立大区）
  ④ 整图 300×400 = 120,000 格（2l 的 ×2.27）
  ⑤ 青茅山核心区 30×34 ≈ 2,880 格（13.7× 普通片区），寨间距 6 格
  ⑥ 仍单文件内嵌 WORLD.grid；双端小地图改脏格重绘（客户端侧，本生成器不负责）

沿用口径：三条大江贯通切 6 块 / 江不可涉水 + 渡口 + 浅滩 canWade /
每个地名都有可进入区域（38 普通大区 + 1 核心区 + 24 子地点 = 63 片，PLACES 70 个）/
片区最小中心距 28 / 路 Dijkstra 绕行不穿地区 / 固定种子连跑两次不漂移。

产出：
  · 大地图.json     —— 权威数据（grid / REGIONS / PLACES / PLACE_AREAS / 江网元数据）
  · engine.js       —— 用 WORLD_GRID_BEGIN/END 标记块幂等替换
"""
import json, re, random, math, heapq, io, sys
from collections import deque
from pathlib import Path
import numpy as np

ROOT = Path(__file__).resolve().parent
ROWS, COLS = 300, 400
VIEW_W, VIEW_H = 2000, 1400
SEED = 20261130
ERODE, VIEW_RADIUS, PATH_MAX_STEPS = 2, 7, 30

RX, RY = 7.668, 8.764          # 沿用片区半径（每片 ~210 格）
DEEP_RATIO, EDGE_JITTER = 0.52, 0.055
PLACE_GAP = 28                  # 38 片南疆大区最小中心距
# ---- 阶段 2m：青茅山核心区 / 三寨聚拢 / 子地点 ----
CORE_SVG = (470, 440)          # 示例图「龟背山」位置（SVG 未画龟背山，本轮作青茅山锚点）
CORE_RX, CORE_RY = 30, 34      # 核心区椭圆半径 → ~2,880 格
VILLAGE_GAP = 2                # 品字排布参数，实际寨间距 6 格
SUB_RX, SUB_RY = 4.2, 4.8      # 子地点半径（~55 格）
SUB_GAP = 8.5
SUB_TARGET = 24                # 23 个原青茅山地点 + 龟背山
CORE_NAMES = ('青茅山', '龟背山')   # 不参与 38 片普通大区

# ---- 从旧生成器拿内城 / 三寨 frame / 寨内建筑（不改动，保证出生点不变） ----
_old = (ROOT / '建大地图.py').read_text(encoding='utf-8').split('def main()')[0]
_old_ns = {'__name__': '_old_gen', '__file__': str(ROOT / '建大地图.py')}
exec(compile(_old, '建大地图.py', 'exec'), _old_ns)
INNER = _old_ns['INNER']
FRAME = _old_ns['FRAME']
INNER_BUILDINGS = _old_ns['INNER_BUILDINGS']
BLD_SLOTS = _old_ns['BLD_SLOTS']
FRAME_H, FRAME_W = 14, 13

# 原地点元数据与三寨 REGIONS 从静态快照读取：
# 快照在阶段 2l 首次运行前由旧 大地图.json 固化，之后本生成器重写大地图.json 也不影响幂等。
_snap = json.loads((ROOT / '青茅山原数据.json').read_text(encoding='utf-8'))
OLD_REGIONS = _snap['REGIONS']
OLD_PLACES = _snap['PLACES']

# ---- 三条江（用户提供 SVG path，两端贯通到边界）----
PATHS = {
 '黄龙江': 'M320,260 C380,380 460,480 520,560 C580,640 620,700 680,740 C760,790 900,800 1040,780 C1140,765 1220,760 1300,820 C1360,860 1420,940 1500,1040 C1560,1100 1620,1160 1700,1200',
 '赤龙江': 'M260,820 C420,780 620,720 820,700 C1020,680 1180,720 1300,820 C1380,890 1460,980 1540,1060 C1600,1120 1660,1160 1740,1200',
 '碧龙江': 'M520,520 C700,480 880,460 1060,470 C1200,480 1320,520 1420,580',
}
EXTEND = {
 '黄龙江': ((0, 200), (1850, 1400)),
 '赤龙江': ((0, 860), (1850, 1400)),
 '碧龙江': ((0, 560), (2000, 650)),
}
RIVER_W = {'黄龙江': 4, '赤龙江': 4, '碧龙江': 2}

_NODE_FILE = ROOT / 'docs/资料/南疆节点.json'
if not _NODE_FILE.exists():
    _NODE_FILE = Path('/data/workspace/_nanjiang_nodes.json')
NODES = json.loads(_NODE_FILE.read_text(encoding='utf-8'))
TEXT_XY = {
 '黄果山': (270,200), '玄冥山': (390,330), '龟背山': (470,440),
 '悬磁山·雷磁山': (1480,1000), '黄龙江入海口': (1740,1240),
 '花果山': (220,770), '雷流山': (410,745), '百兽山': (590,715),
 '紫竹山': (770,690), '凤凰山': (950,675), '人烟山脉': (440,340),
 '弑魂大凹地': (1050,1160), '顽石滩': (290,1160), '剑断山谷': (1240,290),
 '蜈蚣峡谷': (940,1120), '悲风山脉': (1660,290),
}

RIVER_NAMES = list(PATHS)
BRIDGE = '渡口'
WADE = '浅滩'          # 特殊涉水点：默认不可通行，canWade 放行
BLOCK_VALS = ('寨墙', '山岩')


def s2g(x, y):
    return (y / VIEW_H * ROWS, x / VIEW_W * COLS)


def bezier(d, per=90):
    nums = [float(v) for v in re.findall(r'-?\d+(?:\.\d+)?', d)]
    cur = (nums[0], nums[1]); pts = [cur]; i = 2
    while i + 6 <= len(nums):
        p1, p2, p3 = (nums[i],nums[i+1]), (nums[i+2],nums[i+3]), (nums[i+4],nums[i+5])
        for k in range(1, per+1):
            t = k/per; u = 1-t
            pts.append((u**3*cur[0]+3*u*u*t*p1[0]+3*u*t*t*p2[0]+t**3*p3[0],
                        u**3*cur[1]+3*u*u*t*p1[1]+3*u*t*t*p2[1]+t**3*p3[1]))
        cur = p3; i += 6
    return pts


def river_mask():
    from PIL import Image, ImageDraw
    mask = np.zeros((ROWS, COLS), dtype=np.int8)
    owner = {}
    lines = {}
    for name, d in PATHS.items():
        pts = bezier(d)
        pts = [EXTEND[name][0]] + pts + [EXTEND[name][1]]
        gp = [s2g(x, y) for x, y in pts]
        lines[name] = gp
        img = Image.new('L', (COLS, ROWS), 0)
        ImageDraw.Draw(img).line([(c, r) for r, c in gp], fill=255,
                                 width=RIVER_W[name], joint='curve')
        arr = (np.array(img) > 0).astype(np.int8)
        for r, c in np.argwhere(arr):
            owner[(int(r), int(c))] = name
        mask |= arr
    return mask, owner, lines


def components(blocked):
    lab = np.full((ROWS, COLS), -1, np.int32); k = 0; sizes = []
    for r0 in range(ROWS):
        for c0 in range(COLS):
            if blocked[r0, c0] or lab[r0, c0] >= 0: continue
            q = deque([(r0, c0)]); lab[r0, c0] = k; n = 0
            while q:
                r, c = q.popleft(); n += 1
                for dr, dc in ((1,0),(-1,0),(0,1),(0,-1)):
                    nr, nc = r+dr, c+dc
                    if 0 <= nr < ROWS and 0 <= nc < COLS and not blocked[nr, nc] and lab[nr, nc] < 0:
                        lab[nr, nc] = k; q.append((nr, nc))
            sizes.append(n); k += 1
    return lab, sizes


def bridges_for(mask, blocked):
    """沿江法线打通整条通道（江宽 4 格，只开 1 格过不去）。"""
    out = []
    for _ in range(80):
        lab, sizes = components(blocked)
        if len([s for s in sizes if s > 30]) <= 1: break
        best = None
        for r in range(1, ROWS-1):
            for c in range(1, COLS-1):
                if mask[r, c] != 1 or blocked[r, c] == 0: continue
                for dr, dc in ((1,0), (0,1)):
                    la, lb, cells = None, None, [(r,c)]
                    rr, cc = r, c
                    for _ in range(14):
                        rr, cc = rr+dr, cc+dc
                        if not (0 <= rr < ROWS and 0 <= cc < COLS): break
                        if mask[rr, cc] == 0: la = lab[rr, cc]; break
                        cells.append((rr, cc))
                    rr, cc = r, c
                    for _ in range(14):
                        rr, cc = rr-dr, cc-dc
                        if not (0 <= rr < ROWS and 0 <= cc < COLS): break
                        if mask[rr, cc] == 0: lb = lab[rr, cc]; break
                        cells.append((rr, cc))
                    if la is None or lb is None or la == lb: continue
                    if sizes[la] <= 30 or sizes[lb] <= 30: continue
                    score = min(sizes[la], sizes[lb])
                    if best is None or score > best[0]: best = (score, cells)
        if not best: break
        for rr, cc in best[1]:
            if 0 <= rr < ROWS and 0 <= cc < COLS and mask[rr, cc] == 1:
                blocked[rr, cc] = 0; out.append((rr, cc))
    return sorted(set(out))


def build():
    rnd = random.Random(SEED + 11)
    mask, river_owner, lines = river_mask()
    g = [['草地'] * COLS for _ in range(ROWS)]

    # 0) 阶段 2m：青茅山核心区中心（锚示例图「龟背山位置」）
    cr0, cc0 = s2g(*CORE_SVG)
    cr0, cc0 = int(cr0), int(cc0)

    # 三寨品字聚拢：山可跨江，但三寨框必须全在陆地；在核心区内自动找陆侧偏移
    def frames_at(vr, vc):
        return [('熊家寨', vr-16-VILLAGE_GAP//2, vc-9-VILLAGE_GAP//2),
                ('古月寨', vr-16-VILLAGE_GAP//2, vc+8+VILLAGE_GAP//2),
                ('白家寨', vr+2+VILLAGE_GAP//2,  vc-1)]
    def frames_ok(fl):
        for _v, R0, C0 in fl:
            if not (2 <= R0 <= ROWS-FRAME_H-3 and 2 <= C0 <= COLS-FRAME_W-3): return False
            sub = mask[R0-3:R0+FRAME_H+3, C0-3:C0+FRAME_W+3]
            if sub.size == 0 or sub.any(): return False
        return True
    FRAME_LOCAL = None
    voffset = None
    for off_r in (0,-6,-12,-18,-24,-30,6,12,18,24,30):
        for off_c in (0,-10,-20,10,20,-30,30):
            fl = frames_at(cr0+off_r, cc0+off_c)
            if frames_ok(fl):
                FRAME_LOCAL = {v: {'R0': R0, 'C0': C0} for v, R0, C0 in fl}
                voffset = (off_r, off_c)
                break
        if FRAME_LOCAL: break
    if not FRAME_LOCAL:
        raise RuntimeError('青茅山核心区内找不到不压江的三寨群位置')

    # REGIONS 逐字段重算（内城 10×9 与出生格相对寨门偏移不动，只换全局坐标）
    NEW_REGIONS = {}
    for v, fs in FRAME_LOCAL.items():
        R0, C0 = fs['R0'], fs['C0']
        reg = dict(OLD_REGIONS[v])
        gate_c = C0 + 1 + INNER[v]['gate_c']
        reg.update({'r0': R0, 'c0': C0, 'innerR0': R0+1, 'innerC0': C0+1,
                    'gate': {'r': R0, 'c': gate_c},
                    'gateOuter': {'r': R0-1, 'c': gate_c},
                    'birth': {'r': R0+1, 'c': gate_c}})
        NEW_REGIONS[v] = reg
    _fd = []
    for i in range(3):
        for j in range(i+1, 3):
            _a, _b = list(FRAME_LOCAL.values())[i], list(FRAME_LOCAL.values())[j]
            _dr = max(0, max(_a['R0'], _b['R0']) - min(_a['R0']+FRAME_H, _b['R0']+FRAME_H))
            _dc = max(0, max(_a['C0'], _b['C0']) - min(_a['C0']+FRAME_W, _b['C0']+FRAME_W))
            _fd.append(math.hypot(_dr, _dc))
    FRAME_DIST = min(_fd)

    # 1) 江 / 渡口 / 浅滩（浅滩沿江随机少量，默认不可通行）
    for (r, c), name in river_owner.items(): g[r][c] = name
    blocked = mask.copy()
    bridge_cells = bridges_for(mask, blocked)
    for r, c in bridge_cells: g[r][c] = BRIDGE
    wade_cells = []
    river_pts = [(r, c) for (r, c) in river_owner if 1 <= r < ROWS-1 and 1 <= c < COLS-1]
    rnd.shuffle(river_pts)
    for r, c in river_pts[:18]:
        if g[r][c] in RIVER_NAMES:
            g[r][c] = WADE; wade_cells.append((r, c))

    # 1b) 青茅山核心区：整片椭圆（~2,880 格），江穿山而过、寨框随后覆盖
    core_cells = 0
    for r in range(cr0-math.ceil(CORE_RX), cr0+math.ceil(CORE_RX)+1):
        for c in range(cc0-math.ceil(CORE_RY), cc0+math.ceil(CORE_RY)+1):
            if not (0 <= r < ROWS and 0 <= c < COLS): continue
            if math.hypot((r-cr0)/CORE_RX, (c-cc0)/CORE_RY) > 1.0: continue
            if g[r][c] == '草地':
                g[r][c] = '青茅山'; core_cells += 1

    # 2) 三寨 frame：内城逐格照抄，全局坐标按核心区重排
    for v, fs in FRAME_LOCAL.items():
        R0, C0 = fs['R0'], fs['C0']
        for r in range(R0, R0+FRAME_H):
            for c in range(C0, C0+FRAME_W):
                g[r][c] = '寨墙'
        for r in range(R0+1, R0+13):
            for c in range(C0+1, C0+12):
                g[r][c] = '路'
        inner = INNER[v]['grid']
        for i, row in enumerate(inner):
            for j, t in enumerate(row):
                rr, cc = R0+1+i, C0+1+j
                if t: g[rr][cc] = t
        for name, dr, dc in BLD_SLOTS.get(v, []):
            g[R0+dr][C0+dc] = name
        # 寨门开口（与 NEW_REGIONS.gate 一致）
        gate = NEW_REGIONS[v]['gate']
        g[gate['r']][gate['c']] = '寨门'

    # 3) 38 片南疆大区域（青茅山升核心区、龟背山降子地点）：目标坐标附近吸附
    occupied = np.zeros((ROWS, COLS), bool)
    for r in range(ROWS):
        for c in range(COLS):
            if g[r][c] not in ('草地',) or mask[r, c]: occupied[r, c] = True
    # 寨框周边 3 格留白（寨门通道）
    for v, fs in FRAME_LOCAL.items():
        R0, C0 = fs['R0'], fs['C0']
        gr, gc = NEW_REGIONS[v]['gateOuter']['r'], NEW_REGIONS[v]['gateOuter']['c']
        for dr in range(-3, 4):
            for dc in range(-3, 4):
                r, c = gr+dr, gc+dc
                if 0 <= r < ROWS and 0 <= c < COLS: occupied[r, c] = True

    areas, report = {}, []
    centers = []
    BIG_NODES = [n for n in NODES if n['name'] not in CORE_NAMES]
    # 青茅山核心区单独登记（不是普通 210 格片区）
    areas['青茅山'] = {
        '名称': '青茅山', '类别': '核心', '边缘': '青茅山', '深处': '',
        'r': cr0, 'c': cc0, 'rx': CORE_RX, 'ry': CORE_RY,
        '边缘格数': core_cells, '深处格数': 0, '总格数': core_cells,
        '边缘厚度': 0, '深处比例': 0,
        '流域': '黄龙江·中游', '来源': 'SVG/方案2m', '可进入': True,
        '区域类型': '青茅山核心区',
    }
    report.append(('青茅山', cr0, cc0, CORE_RX, CORE_RY, core_cells, 0, core_cells))
    for n in BIG_NODES:
        xy = n['xy'] or TEXT_XY[n['name']]
        tr, tc = s2g(*xy)
        found = None
        for rad in (6, 12, 20, 32, 50, 75):
            cands = [(int(tr+dr), int(tc+dc)) for dr in range(-rad, rad+1, 2)
                     for dc in range(-rad, rad+1, 2)]
            rnd.shuffle(cands)
            for cr, cc in cands:
                mr, mc = math.ceil(RX)+2, math.ceil(RY)+2
                if not (mr <= cr < ROWS-mr and mc <= cc < COLS-mc): continue
                if any(math.hypot(cr-p[1], cc-p[2]) < PLACE_GAP for p in centers): continue
                box = occupied[cr-math.ceil(RX):cr+math.ceil(RX)+1,
                               cc-math.ceil(RY):cc+math.ceil(RY)+1]
                if box.any(): continue
                found = (cr, cc); break
            if found: break
        if not found: raise RuntimeError('无法为 %s 找到片区中心' % n['name'])
        cr, cc = found
        centers.append((n['name'], cr, cc))
        edge, deep = 0, 0
        for r in range(cr-math.ceil(RX), cr+math.ceil(RX)+1):
            for c in range(cc-math.ceil(RY), cc+math.ceil(RY)+1):
                if not (0 <= r < ROWS and 0 <= c < COLS): continue
                d = math.hypot((r-cr)/RX, (c-cc)/RY)
                noise = (((r*73856093) ^ (c*19349663)) % 1000)/1000.0
                if d > 1.0 + EDGE_JITTER*(noise-0.5): continue
                if g[r][c] != '草地': continue
                is_deep = d <= DEEP_RATIO
                g[r][c] = n['name'] + ('·深处' if is_deep else '')
                occupied[r, c] = True
                deep += is_deep; edge += (not is_deep)
        areas[n['name']] = {
            '名称': n['name'], '类别': n['cat'], '边缘': n['name'],
            '深处': n['name']+'·深处', 'r': cr, 'c': cc,
            'rx': round(RX,2), 'ry': round(RY,2),
            '边缘格数': edge, '深处格数': deep, '总格数': edge+deep,
            '边缘厚度': 3.7, '深处比例': DEEP_RATIO,
            '流域': n['basin'], '来源': n['src'], '可进入': True,
        }
        report.append((n['name'], cr, cc, RX, RY, edge, deep, edge+deep))

    # 4) 阶段 2m：24 片青茅山子地点（23 原 + 龟背山），山上 + 山脚外围环带
    #    核心区「禁止外部大区侵占」不等于「禁止子地点」，两者分层；按实际格位避让。
    old_wild = [k for k, v in OLD_PLACES.items() if v.get('类别') != '寨内建筑']
    sub_names = old_wild + ['龟背山']
    sub_occ = (mask == 1).copy()
    for _v, R0, C0 in [(v, fs['R0'], fs['C0']) for v, fs in FRAME_LOCAL.items()]:
        sub_occ[max(0,R0-2):R0+FRAME_H+2, max(0,C0-2):C0+FRAME_W+2] = True
    for name, x, y in centers:
        sub_occ[max(0,x-math.ceil(RX)):x+math.ceil(RX)+1,
                max(0,y-math.ceil(RY)):y+math.ceil(RY)+1] = True
    sub_centers = []
    for name in sub_names:
        found = None
        for _attempt in range(3000):
            ang = rnd.random()*2*math.pi
            rad = 0.40 + 1.30*rnd.random()
            x = int(cr0 + math.sin(ang)*CORE_RX*rad)
            y = int(cc0 + math.cos(ang)*CORE_RY*rad)
            a, b = math.ceil(SUB_RX)+2, math.ceil(SUB_RY)+2
            if not (a <= x < ROWS-a and b <= y < COLS-b): continue
            if any(math.hypot(x-p[1], y-p[2]) < SUB_GAP for p in sub_centers): continue
            box = sub_occ[x-math.ceil(SUB_RX):x+math.ceil(SUB_RX)+1,
                          y-math.ceil(SUB_RY):y+math.ceil(SUB_RY)+1]
            if box.any(): continue
            found = (x, y); break
        if not found: continue
        x, y = found
        sub_centers.append((name, x, y))
        edge, deep = 0, 0
        for r in range(x-math.ceil(SUB_RX), x+math.ceil(SUB_RX)+1):
            for c in range(y-math.ceil(SUB_RY), y+math.ceil(SUB_RY)+1):
                if not (0 <= r < ROWS and 0 <= c < COLS): continue
                if g[r][c] not in ('草地', '青茅山'): continue
                d = math.hypot((r-x)/SUB_RX, (c-y)/SUB_RY)
                if d > 1.0: continue
                is_deep = d <= DEEP_RATIO
                g[r][c] = name + ('·深处' if is_deep else '')
                occupied[r, c] = True
                deep += is_deep; edge += (not is_deep)
        areas[name] = {
            '名称': name,
            '类别': OLD_PLACES[name]['类别'] if name in OLD_PLACES else '资源',
            '边缘': name, '深处': name+'·深处', 'r': x, 'c': y,
            'rx': round(SUB_RX,2), 'ry': round(SUB_RY,2),
            '边缘格数': edge, '深处格数': deep, '总格数': edge+deep,
            '边缘厚度': 2.1, '深处比例': DEEP_RATIO,
            '流域': '青茅山·子地点' if name in OLD_PLACES else '黄龙江·上游',
            '来源': '原青茅山' if name in OLD_PLACES else '文字/示意补位',
            '可进入': True,
        }
        sub_occ[x-math.ceil(SUB_RX):x+math.ceil(SUB_RX)+1,
                y-math.ceil(SUB_RY):y+math.ceil(SUB_RY)+1] = True
        report.append((name, x, y, SUB_RX, SUB_RY, edge, deep, edge+deep))

    # 5) 少量竹林 / 山岩（只撒草地，不盖江与区域）
    for _ in range(int(26 * ROWS*COLS / 52800)):
        cr, cc = rnd.randint(4, ROWS-5), rnd.randint(4, COLS-5)
        for r in range(cr-3, cr+4):
            for c in range(cc-3, cc+4):
                if 0 <= r < ROWS and 0 <= c < COLS and g[r][c] == '草地' and rnd.random() < .55:
                    g[r][c] = '竹林'
    for _ in range(int(240 * ROWS*COLS / 52800)):
        r, c = rnd.randint(1, ROWS-2), rnd.randint(1, COLS-2)
        if g[r][c] == '草地': g[r][c] = '山岩'

    # 5b) 竹林深处：四邻连通块 长>3 且 宽>1 且 格数>8 → 内部腐蚀 2 层
    seen = set()
    for r in range(ROWS):
        for c in range(COLS):
            if (r, c) in seen or g[r][c] != '竹林': continue
            if any(f['R0'] <= r < f['R0']+FRAME_H and f['C0'] <= c < f['C0']+FRAME_W
                   for f in FRAME_LOCAL.values()): continue
            q = deque([(r, c)]); cells = []; seen.add((r, c))
            while q:
                rr, cc = q.popleft(); cells.append((rr, cc))
                for dr, dc in ((1,0),(-1,0),(0,1),(0,-1)):
                    nr, nc = rr+dr, cc+dc
                    if (nr, nc) in seen or not (0 <= nr < ROWS and 0 <= nc < COLS): continue
                    if g[nr][nc] != '竹林': continue
                    seen.add((nr, nc)); q.append((nr, nc))
            rs = [x[0] for x in cells]; cs = [x[1] for x in cells]
            L, Wd = max(rs)-min(rs)+1, max(cs)-min(cs)+1
            if not (L > 3 and Wd > 1 and len(cells) > 8): continue
            inset = set(cells)
            frontier = [(rr, cc) for rr, cc in cells
                        if any((rr+dr, cc+dc) not in inset
                               for dr, dc in ((1,0),(-1,0),(0,1),(0,-1)))]
            dist = {p2: 0 for p2 in frontier}; q2 = deque(frontier)
            while q2:
                rr, cc = q2.popleft()
                for dr, dc in ((1,0),(-1,0),(0,1),(0,-1)):
                    n2 = (rr+dr, cc+dc)
                    if n2 in inset and n2 not in dist:
                        dist[n2] = dist[(rr, cc)] + 1; q2.append(n2)
            for rr, cc in cells:
                if dist.get((rr, cc), 0) >= ERODE: g[rr][cc] = '竹林深处'

    # 6) 路：Dijkstra 串起三寨门外侧，绕开地区 / 只在渡口过江
    gates = [NEW_REGIONS[v]['gateOuter'] for v in NEW_REGIONS]
    def walkable(r, c):
        if not (0 <= r < ROWS and 0 <= c < COLS): return False
        t = g[r][c]
        if t in RIVER_NAMES or t == WADE: return False          # 江不可涉水
        if t in BLOCK_VALS: return False
        if t == BRIDGE or t == '路' or t == '寨门': return True
        if t == '草地' or t == '竹林' or t == '竹林深处': return True
        if t == '青茅山': return True                            # 核心山体：路可上山，不算历练点地区
        return False                                            # 历练点大区 / 子地点：路不穿
    def carve(src, dst):
        src = (src['r'], src['c']); dst = (dst['r'], dst['c'])
        dist = {src: 0.0}; prev = {src: None}; q = [(0.0, *src)]
        while q:
            d, r, c = heapq.heappop(q)
            if d > dist.get((r,c), float('inf')) + 1e-9: continue
            if (r,c) == dst: break
            for dr, dc in ((1,0),(-1,0),(0,1),(0,-1)):
                nr, nc = r+dr, c+dc
                if not walkable(nr, nc): continue
                nd = d + 1 + (((nr*73856093) ^ (nc*19349663)) % 5)*0.12
                if nd < dist.get((nr,nc), float('inf')) - 1e-9:
                    dist[(nr,nc)] = nd; prev[(nr,nc)] = (r,c); heapq.heappush(q, (nd,nr,nc))
        if dst not in prev: return False
        cur = dst; n = 0
        while cur is not None:
            if g[cur[0]][cur[1]] in ('草地','竹林','竹林深处','青茅山'):
                g[cur[0]][cur[1]] = '路'; n += 1
            cur = prev[cur]
        return n
    area_tile_names = set()
    for _nm, _a in areas.items():
        if _nm != '青茅山':
            area_tile_names.add(_nm)
            if _a.get('深处'): area_tile_names.add(_a['深处'])
    area_cells = [(r, c) for r in range(ROWS) for c in range(COLS)
                  if g[r][c] in area_tile_names]
    roads = [carve(gates[i], gates[i+1]) for i in range(len(gates)-1)]
    road_through_area = sum(1 for r, c in area_cells if g[r][c] == '路')

    # 7) 连通校验（江不可涉水、桥可通行、区域可进入）
    def conn(s, t):
        s = (s['r'], s['c']); t = (t['r'], t['c'])
        q = deque([s]); seen = {s}
        while q:
            r, c = q.popleft()
            if (r,c) == t: return True
            for dr, dc in ((1,0),(-1,0),(0,1),(0,-1)):
                nr, nc = r+dr, c+dc
                if (nr,nc) in seen or not (0 <= nr < ROWS and 0 <= nc < COLS): continue
                tile = g[nr][nc]
                if tile in RIVER_NAMES or tile == WADE or tile in BLOCK_VALS: continue
                seen.add((nr,nc)); q.append((nr,nc))
        return False
    connected = all(conn(gates[0], x) for x in gates[1:])

    # 8) 结构层：40 个南疆地名 + 30 个原地点 = 70 个 PLACES
    places = {}
    for n in NODES:
        name = n['name']; a = areas[name]
        is_core = name == '青茅山'
        is_sub = name == '龟背山'
        ptype = '青茅山核心区' if is_core else ('青茅山子地点' if is_sub else '南疆区域')
        note = n['note']
        if is_sub:
            note = 'SVG 未画龟背山；阶段2m 降为青茅山核心区内的子地点/地貌名（地名不丢）'
        places[name] = {
            '名称': name, '类别': n['cat'], 'r': a['r'], 'c': a['c'],
            '说明': note, '危险': n['cat'] in ('危险','禁地'),
            '状态': '阶段2m：区域已建，可进入；遇怪按地点档位',
            '流域': n['basin'], '来源': ('文字/示意补位' if is_sub else n['src']),
            '可进入': True,
            '遇怪': {'概率': '边缘低危 普通40% / 深处高危 普通40%+首领15%',
                     '怪物': '按地点档位（未挂怪表者复用野猪档）', '状态': '已实装'},
            '区域': {'类型': ptype, '边缘地形': name,
                     '深处地形': ('' if is_core else name+'·深处'),
                     '中心': {'r': a['r'], 'c': a['c']}, '半径': {'rx': a['rx'], 'ry': a['ry']},
                     '边缘格数': a['边缘格数'], '深处格数': a['深处格数'],
                     '总格数': a['总格数'], '边缘厚度': a['边缘厚度']},
        }
    for name, v in OLD_PLACES.items():
        if name in places: continue
        if name in areas:
            a = areas[name]; v = dict(v)
            v['r'], v['c'] = a['r'], a['c']; v['可进入'] = True
            v['区域'] = {'类型': '青茅山子地点', '边缘地形': name, '深处地形': name+'·深处',
                         '中心': {'r': a['r'], 'c': a['c']}, '半径': {'rx': a['rx'], 'ry': a['ry']},
                         '边缘格数': a['边缘格数'], '深处格数': a['深处格数'],
                         '总格数': a['总格数'], '边缘厚度': a['边缘厚度']}
        else:
            v = dict(v); v['可进入'] = True
            if v.get('类别') == '寨内建筑':
                owner = v.get('归属山寨')
                slot = next((x for x in BLD_SLOTS.get(owner, []) if x[0] == name), None)
                if slot:
                    R0, C0 = FRAME_LOCAL[owner]['R0'], FRAME_LOCAL[owner]['C0']
                    v['r'], v['c'] = R0 + slot[1], C0 + slot[2]
                    if isinstance(v.get('格位'), dict):
                        v['格位'] = {'r': v['r'], 'c': v['c']}
        places[name] = v

    tile_map = {}
    deep_tiles = {}
    for name, a in areas.items():
        tile_map[name] = name
        if a.get('深处'):
            tile_map[a['深处']] = name
            deep_tiles[a['深处']] = True
    deep_tiles['竹林深处'] = True
    river_tiles = {nm: [[r,c] for (r,c),o in river_owner.items() if o == nm]
                   for nm in RIVER_NAMES}

    # 竹林连通块统计（只统计野外，内城逐格照抄不参与）
    bamboo_seen = set(); bamboo_blocks = []
    for r in range(ROWS):
        for c in range(COLS):
            if (r, c) in bamboo_seen or g[r][c] not in ('竹林','竹林深处'): continue
            if any(f['R0'] <= r < f['R0']+FRAME_H and f['C0'] <= c < f['C0']+FRAME_W
                   for f in FRAME_LOCAL.values()): continue
            q = deque([(r, c)]); cells = []
            bamboo_seen.add((r, c))
            while q:
                rr, cc = q.popleft(); cells.append((rr, cc))
                for dr, dc in ((1,0),(-1,0),(0,1),(0,-1)):
                    nr, nc = rr+dr, cc+dc
                    if (nr, nc) in bamboo_seen or not (0 <= nr < ROWS and 0 <= nc < COLS): continue
                    if g[nr][nc] not in ('竹林','竹林深处'): continue
                    bamboo_seen.add((nr, nc)); q.append((nr, nc))
            rs = [x[0] for x in cells]; cs = [x[1] for x in cells]
            L, Wd = max(rs)-min(rs)+1, max(cs)-min(cs)+1
            n = len(cells); judge = L > 3 and Wd > 1 and n > 8
            bamboo_blocks.append({'长': L, '宽': Wd, '格数': n, '判定': judge,
                                  '深处格数': sum(1 for x, y in cells if g[x][y] == '竹林深处')})
    meta = {
      '竹林块统计': bamboo_blocks,
      '面积倍数': round(ROWS*COLS/1610, 2),
      '说明': '阶段2m：南疆整图 300×400 / 青茅山核心区 2880 格 / 三寨品字聚拢（寨间距 6）/ '
              '38 片普通大区 + 1 核心区 + 24 子地点 = 63 片 / 龟背山降级 / '
              '三条大江贯通 / 江水不可涉水（渡口与浅滩例外）/ 中心距 28',
      'rows': ROWS, 'cols': COLS, '总格数': ROWS*COLS,
      '相对上一版倍数': round(ROWS*COLS/52800, 2), '随机种子': SEED,
      'ERODE': ERODE, 'VIEW_RADIUS': VIEW_RADIUS, 'PATH_MAX_STEPS': PATH_MAX_STEPS,
      '尺度方案': '2m/B+：整张图为南疆全图；青茅山升核心大区，三寨聚拢其内（不再横跨地图）',
      '出生点': '内城 10×9 与出生格相对寨门偏移逐格不动；三寨全局坐标按核心区重排',
      '青茅山核心区': {'SVG锚点': list(CORE_SVG), '中心': {'r': cr0, 'c': cc0},
                    '半径': {'rx': CORE_RX, 'ry': CORE_RY}, '格数': core_cells,
                    '倍率': round(core_cells/210, 1), '山跨江': True,
                    '寨群偏移': list(voffset), '寨间距': FRAME_DIST},
      '三寨': {v: {'r0': f['R0'], 'c0': f['C0'], 'birth': NEW_REGIONS[v]['birth']}
               for v, f in FRAME_LOCAL.items()},
      '大江': {'名称': RIVER_NAMES, '江格数': int(mask.sum()),
               '贯通修正': '两端延伸到 viewBox 边界，否则只切成 2 块；实测切成 6 块',
               '通行': '江格不可移动、不可涉水；渡口可通行；浅滩默认不可通行，特殊情况由 canWade 放行'},
      '渡口格数': len(bridge_cells), '浅滩格数': len(wade_cells),
      '江切陆块': len([s for s in components(mask)[1] if s > 30]),
      '渡口后连通': connected, '路格穿地区': road_through_area, '路段': roads,
      '片区': {'南疆大区': len(BIG_NODES), '青茅山核心区': 1,
               '青茅山子地点': len(sub_centers), '合计': len(areas),
               '最小中心距': PLACE_GAP, '半径': {'rx': RX, 'ry': RY},
               '每片最小格数': 180},
      '地点区域统计': [
        {'名称': n, '中心': {'r': r, 'c': c}, '半径': {'rx': round(rx,2), 'ry': round(ry,2)},
         '边缘格数': e, '深处格数': d, '总格数': t}
        for n, r, c, rx, ry, e, d, t in report],
    }
    return g, NEW_REGIONS, places, areas, tile_map, deep_tiles, {
        'river_tiles': river_tiles,
        'bridge_tiles': [list(x) for x in bridge_cells],
        'wade_tiles': [list(x) for x in wade_cells],
        'river_names': RIVER_NAMES,
        'core': {'r': cr0, 'c': cc0, 'rx': CORE_RX, 'ry': CORE_RY,
                 'cells': core_cells, 'ratio': round(core_cells/210, 1)},
        'meta': meta,
    }


def world_js(g, regions, places, areas, tile_map, deep_tiles, extra):
    def row(a): return '[' + ','.join(json.dumps(x, ensure_ascii=False) for x in a) + ']'
    gj = '[\n' + ',\n'.join('      ' + row(r) for r in g) + '\n    ]'
    def js_obj(o): return json.dumps(o, ensure_ascii=False, indent=2).replace('\n', '\n    ')
    return f'''  /* === WORLD_GRID_BEGIN === 由 建南疆地图.py 生成，勿手改 === */
  const WORLD = {{
    rows: {ROWS}, cols: {COLS},
    grid: {gj},
    REGIONS: {js_obj(regions)},
    PLACES: {js_obj(places)},
    PLACE_AREAS: {js_obj(areas)},
    PLACE_TILE_MAP: {js_obj(tile_map)},
    DEEP_TILES: {js_obj(deep_tiles)},
    RIVER_NAMES: {js_obj(extra['river_names'])},
    RIVER_TILES: {js_obj(extra['river_tiles'])},
    BRIDGE_TILES: {js_obj(extra['bridge_tiles'])},
    WADE_TILES: {js_obj(extra['wade_tiles'])},
    BRIDGE: '{BRIDGE}', WADE: '{WADE}',
    CORE_AREA: {{ name: '青茅山', r: {extra['core']['r']}, c: {extra['core']['c']},
                 rx: {extra['core']['rx']}, ry: {extra['core']['ry']},
                 cells: {extra['core']['cells']}, ratio: {extra['core']['ratio']} }},
    VIEW_RADIUS: {VIEW_RADIUS}, PATH_MAX_STEPS: {PATH_MAX_STEPS}, ERODE: {ERODE}
  }};
  function tileWorld(r, c) {{ return (WORLD.grid[r] || [])[c] || ''; }}
  /** 玩家是否满足「特殊涉水」条件：先留接口，默认 false；
   *  服务端可据蛊虫 / 道具 / 境界 / 任务白名单覆写。 */
  function canWade(p, r, c) {{
    if (!p) return false;
    if (p.wadePermit) return true;
    if (Array.isArray(p.equipped) && p.equipped.some(x => /避水|渡水|踏浪/.test(x))) return true;
    return false;
  }}
  function passableWorld(r, c, wade) {{
    const t = tileWorld(r, c);
    if (!(r >= 0 && r < WORLD.rows && c >= 0 && c < WORLD.cols)) return false;
    if (WORLD.RIVER_NAMES.indexOf(t) >= 0) return false;   // 江水：不可移动、不可涉水
    if (t === WORLD.WADE) return !!wade;                    // 浅滩：仅特殊情况放行
    return t !== '' && t !== '寨墙' && t !== '山岩';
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
  function placeInfo(t) {{
    if (Object.prototype.hasOwnProperty.call(WORLD.PLACES, t)) return WORLD.PLACES[t];
    const n = WORLD.PLACE_TILE_MAP[t];
    return n ? WORLD.PLACES[n] : null;
  }}
  function placeAreaOf(t) {{
    const n = WORLD.PLACE_TILE_MAP[t];
    return n ? WORLD.PLACE_AREAS[n] : null;
  }}
  function isDeepTile(t) {{ return t === '竹林深处' || !!WORLD.DEEP_TILES[t]; }}
  function viewportOf(r, c) {{
    const k = WORLD.VIEW_RADIUS, r0 = r - k, c0 = c - k, out = [];
    for (let rr = r0; rr <= r + k; rr++) {{
      const line = [];
      for (let cc = c0; cc <= c + k; cc++) line.push(tileWorld(rr, cc));
      out.push(line);
    }}
    return {{ r0: r0, c0: c0, r: r, c: c, grid: out }};
  }}
  function findPathWorld(sr, sc, tr, tc, wade) {{
    if (!passableWorld(tr, tc, wade)) return null;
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
        if (!passableWorld(nr, nc, wade)) continue;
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
    g, regions, places, areas, tile_map, deep_tiles, extra = build()
    # 阶段2w：后山瀑布 / 花酒传承迁到三寨之间的青茅山地块（上下相邻）
    g[81][109] = '后山瀑布'; g[82][109] = '花酒传承'
    flat = [t for row in g for t in row]
    counts = {k: flat.count(k) for k in
              ('草地','路','寨墙','山岩','竹林','竹林深处','寨门','渡口','浅滩') +
              tuple(extra['river_names'])}
    data = {
      'meta': extra['meta'] | {'地形计数': counts,
                               '地点总数': len(places),
                               '地点区域数': len(areas)},
      'grid': g, 'REGIONS': regions, 'PLACES': places,
      'PLACE_AREAS': areas, 'PLACE_TILE_MAP': tile_map, 'DEEP_TILES': deep_tiles,
      'RIVER_TILES': extra['river_tiles'], 'BRIDGE_TILES': extra['bridge_tiles'],
      'WADE_TILES': extra['wade_tiles'],
    }
    (ROOT/'大地图.json').write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding='utf-8')

    p = ROOT/'engine.js'; s = p.read_text(encoding='utf-8')
    js = world_js(g, regions, places, areas, tile_map, deep_tiles, extra)
    pat = re.compile(r'  /\* === WORLD_GRID_BEGIN ===.*?/\* === WORLD_GRID_END === \*/', re.S)
    if not pat.search(s): raise SystemExit('engine.js 缺 WORLD_GRID 标记块')
    p.write_text(pat.sub(lambda m: js, s, count=1), encoding='utf-8')

    print('阶段2m 生成完成：%d×%d = %d 格' % (ROWS, COLS, ROWS*COLS))
    print('  青茅山核心区 %d 格（%.1f×普通片区）/ 三寨间距 %.1f / 寨群偏移 %s' % (
        extra['core']['cells'], extra['core']['ratio'],
        extra['meta']['青茅山核心区']['寨间距'], extra['meta']['青茅山核心区']['寨群偏移']))
    print('  南疆大区 %d / 子地点 %d / 地点总数 %d / 区域数 %d' % (
        extra['meta']['片区']['南疆大区'], extra['meta']['片区']['青茅山子地点'],
        len(places), len(areas)))
    print('  江格 %d / 渡口 %d / 浅滩 %d / 江切陆块 %d / 连通 %s' % (
        extra['meta']['大江']['江格数'], len(extra['bridge_tiles']),
        len(extra['wade_tiles']), extra['meta']['江切陆块'],
        extra['meta']['渡口后连通']))
    print('  路段 %s' % extra['meta']['路段'])
    print('  最小中心距 %.2f / 大区每片最小 %d 格' % (
        PLACE_GAP, min(a['总格数'] for k, a in areas.items()
                       if k not in ('青茅山',) and a['总格数'] > 100)))
    print('  三寨 birth（内城格位不变、全局坐标重排）：',
          {k: v['birth'] for k, v in regions.items()})


if __name__ == '__main__':
    main()
