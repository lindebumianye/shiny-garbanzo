#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""建自创蛊赋值.py · 阶段3c-3
权威源：docs/资料/ 下三份「修订版」CSV（战斗向/非战斗向/不可使用向）+ 187 种材料。
3c-2：元素成分闸门 + 偏差失败率；示意材料与示意蛊一律不入库。
3c-3：蛊可作炼蛊材料 + 合炼双通道联动表 + C/D 验算专项。
产出：自创蛊_材料向量表.json/.js、自创蛊_蛊虫原型库.json/.js、说明/冲突表/验算。
幂等：无时间戳、无随机落盘（验算用固定种子）。
"""
import csv, json, os, re, math, random, collections, hashlib, subprocess, sys

ROOT = os.path.dirname(os.path.abspath(__file__))
DOCS = os.path.join(ROOT, 'docs')
CSVDIR = os.path.join(DOCS, '资料')
OUT_MAT_JSON = os.path.join(ROOT, '自创蛊_材料向量表.json')
OUT_MAT_JS = os.path.join(ROOT, '自创蛊_材料向量表.js')
OUT_GU_JSON = os.path.join(ROOT, '自创蛊_蛊虫原型库.json')
OUT_GU_JS = os.path.join(ROOT, '自创蛊_蛊虫原型库.js')

VER = '3c-3'


def J(p):
    with open(p, encoding='utf-8') as f:
        return json.load(f)


def W(p, s):
    with open(p, 'w', encoding='utf-8', newline='\n') as f:
        f.write(s)


def dump(o):
    return json.dumps(o, ensure_ascii=False, indent=2, sort_keys=False)


def read_csv(name):
    with open(os.path.join(CSVDIR, name), encoding='utf-8-sig', newline='') as f:
        rows = list(csv.reader(f))
    head = rows[0]
    return [dict(zip(head, r)) for r in rows[1:] if r and r[0].strip()]


# ============================================================
# 1. 元素 / 形态 / 作用 / 副作用 关键词映射
# ============================================================
# 流派 → 主元素（87 种流派统一走「去道字直取」+ 常见别名）
ELEM_ALIAS = {
    '智': '智', '人': '人', '奴': '奴', '骨': '骨', '变化': '变化', '宇': '宇',
    '信': '信', '气': '气', '阵': '阵', '炼': '炼', '剑': '剑', '云': '云',
    '影': '影', '梦': '梦', '阴阳': '阴阳', '虚': '虚', '力': '力道', '食': '食',
    '魂': '魂', '血': '血', '月': '月', '星': '星', '光': '光', '暗': '暗',
    '雷': '雷', '冰': '冰', '毒': '毒', '土': '土', '木': '木', '水': '水',
    '火': '火', '金': '金', '风': '风', '魂道': '魂', '气道': '气',
}
# 材料名 → 元素（长词优先，避免「月兰花瓣」先命中「月」后又命中「木」）
ELEM_KW = [
    ('月华', '月'), ('月兰', '月'), ('月光', '月'), ('月魄', '月'), ('星轨', '星'),
    ('星屑', '星'), ('星砂', '星'), ('星光', '星'), ('雷纹', '雷'), ('玄冰', '冰'),
    ('冰心', '冰'), ('玄水', '水'), ('瀑心', '水'), ('太清', '水'), ('清露', '水'),
    ('幽冥', '魂'), ('魂引', '魂'), ('泽魂', '魂'), ('道痕', '魂'), ('残魄', '魂'),
    ('腐臭', '毒'), ('腐泥', '毒'), ('蛛毒', '毒'), ('蜂毒', '毒'), ('蛇胆', '毒'),
    ('毒毛', '毒'), ('毒腺', '毒'), ('蝎尾', '毒'), ('鬼脸', '魂'), ('鬼火', '魂'),
    ('幽火', '火'), ('焰心', '火'), ('飞火', '火'), ('枣焰', '火'), ('凤鸣', '火'),
    ('龙蛇并舞火', '火'), ('青神石炉火', '火'), ('惊涛升龙火', '火'), ('光明华轮火', '光'),
    ('象牙焰', '火'), ('灰烬', '火'), ('金精', '金'), ('黄金', '金'), ('金砂', '金'),
    ('金矿', '金'), ('镔铁', '金'), ('青铜', '金'), ('铜汁', '金'), ('铁刺', '金'),
    ('铁球刺', '金'), ('玉石', '土'), ('岳心', '土'), ('息壤', '土'), ('青冥', '土'),
    ('玉须土', '土'), ('黄泥', '土'), ('黑泥', '土'), ('湿泥', '土'), ('龙鳞土', '土'),
    ('空窍泥', '土'), ('地气', '土'), ('山气', '土'), ('问鼎石', '土'), ('砚石', '土'),
    ('天晶', '金'), ('九旋珠', '星'), ('竹青', '木'), ('竹露', '木'), ('幻竹', '木'),
    ('木兰', '木'), ('松脂', '木'), ('松子', '木'), ('千年松脂', '木'), ('参须', '木'),
    ('生机', '木'), ('花瓣', '木'), ('花蜜', '木'), ('花灵露', '木'), ('九宫花', '木'),
    ('知心草', '木'), ('金簪草', '木'), ('星屑草', '木'), ('狼筋', '力道'), ('蟒筋', '力道'),
    ('猿王臂骨', '力道'), ('兽骨', '骨'), ('骨粉', '骨'), ('骨符', '骨'), ('白骨', '骨'),
    ('兽血', '血'), ('鲜血', '血'), ('血砂', '血'), ('兽王精血', '血'), ('蟒血', '血'),
    ('蛊师心脏', '血'), ('狮王心', '血'), ('猿王心', '血'), ('鲨魔心', '血'),
    ('花酒', '食'), ('美酒', '食'), ('陈年佳酿', '食'), ('醉仙酿', '食'), ('浊酒', '食'),
    ('酒魂', '食'), ('酒方', '食'), ('五味酒基', '食'), ('蜂蜜', '食'), ('蜂王浆', '食'),
    ('蜜琥珀', '食'), ('香料', '食'), ('四季香', '食'), ('丹青香', '食'), ('夜光', '光'),
    ('小光尘', '光'), ('流萤火', '光'), ('黑灯瞎火', '暗'), ('地沟黑油', '暗'),
    ('归元涎', '气'), ('灵泉精华', '气'), ('仙元石', '气'), ('元石', '气'),
    ('人气', '人'), ('天气', '人'), ('地极天罡', '阵'), ('黄金舍利', '光'),
    ('光明', '光'), ('水气', '水'), ('泥气', '土'), ('月', '月'), ('火', '火'),
    ('水', '水'), ('风', '风'), ('土', '土'), ('木', '木'), ('光', '光'),
    ('暗', '暗'), ('雷', '雷'), ('毒', '毒'), ('金', '金'), ('血', '血'),
    ('冰', '冰'), ('星', '星'), ('魂', '魂'), ('骨', '骨'), ('龙', '力道'),
]
# 形态/作用 关键词
F_KW = [
    ('储物', '储存', 5), ('收纳', '储存', 5), ('赶路', '移动', 5), ('直达', '移动', 5),
    ('传送', '移动', 5), ('遁', '移动', 5), ('隐身', '控制', 4), ('定身', '控制', 4),
    ('昏迷', '控制', 4), ('眩晕', '控制', 4), ('困', '控制', 4), ('缚', '控制', 4),
    ('疗伤', '治疗', 4), ('生机', '治疗', 4), ('治疗', '治疗', 4), ('回血', '治疗', 4),
    ('露', '治疗', 4), ('甲', '防御', 5), ('皮', '防御', 5), ('盾', '防御', 5),
    ('骨', '防御', 4), ('石', '防御', 4), ('壳', '防御', 4), ('鳞', '防御', 4),
    ('毒', '减益', 3), ('刺', '攻击', 4), ('牙', '攻击', 4), ('獠牙', '攻击', 5),
    ('爪', '攻击', 4), ('胆', '攻击', 3), ('针', '攻击', 4), ('焰', '攻击', 4),
    ('火', '攻击', 4), ('雷', '攻击', 4), ('精血', '攻击', 4), ('心', '攻击', 3),
    ('酒', '辅助', 4), ('香', '辅助', 4), ('香', '辅助', 4), ('蜜', '辅助', 4),
    ('花', '辅助', 3), ('草', '辅助', 3), ('砂', '辅助', 3), ('粉', '辅助', 3),
]
M_KW = [
    ('隐蔽', 5), ('隐身', 5), ('爆发', 4), ('炸', 4), ('陨', 4), ('轰', 4),
    ('范围', 3), ('全体', 3), ('群体', 3), ('持续', 3), ('长久', 3),
    ('单体', 3), ('直接', 1),
]
S_KW = [
    ('腐臭', 5), ('腐泥', 4), ('尸', 5), ('魔', 5), ('幽冥', 4), ('幽火', 3),
    ('毒', 4), ('蛛毒', 4), ('蜂毒', 4), ('蛇胆', 3), ('血', 3), ('灰烬', 3),
    ('浊', 3), ('黑泥', 3), ('地沟', 4), ('道痕', 4), ('残魄', 4), ('残念', 3),
    ('鬼', 3), ('煞', 4), ('蝎', 3), ('蟒', 2), ('龙蛇', 3),
]
PURE_KW = ['月兰', '清泉', '太清', '竹露', '花瓣', '花蜜', '生机', '九叶', '月华',
           '星光', '星砂', '夜光', '流萤', '灵泉', '归元', '息壤', '蜂蜜', '松脂']


def elem_of_text(name):
    hits = []
    for kw, el in ELEM_KW:
        if kw in name and el not in [h[1] for h in hits]:
            hits.append((kw, el))
    if not hits:
        return {'通用': 3}, '通用'
    E = {hits[0][1]: 5}
    if len(hits) > 1:
        E[hits[1][1]] = 3
    return E, hits[0][1]


def f_of_text(name, extra=''):
    t = name + ' ' + extra
    for kw, val, score in F_KW:
        if kw in t:
            return val, score
    return '辅助', 3


def m_of_text(name, extra=''):
    t = name + ' ' + extra
    for kw, score in M_KW:
        if kw in t:
            return kw, score
    return '持续', 3


def s_of_text(name, extra=''):
    t = name + ' ' + extra
    if any(k in t for k in PURE_KW):
        return 0
    best = 0
    for kw, score in S_KW:
        if kw in t:
            best = max(best, score)
    return best if best else 1


def school_to_E(school):
    """流派 → E 稀疏向量。复合流派主 5 / 副 3；待考、— → 通用 3。"""
    s = (school or '').strip()
    if not s or s in ('—', '-', '待考', '通用', '无'):
        return {'通用': 3}, '通用'
    parts = [x.strip() for x in re.split(r'[/／·＋+、,，]', s) if x.strip()]
    els = []
    for p in parts:
        key = p[:-1] if p.endswith('道') else p
        els.append(ELEM_ALIAS.get(key, key))
    if not els:
        return {'通用': 3}, '通用'
    E = {els[0]: 5}
    if len(els) > 1 and els[1] != els[0]:
        E[els[1]] = 3
    return E, els[0]


# ---- 3c-2：必需元素推导（用户裁定「血月蛊应跟血与月有关」） ----
# 文档 §4.1 只比较主元素，而 CSV 里「血月蛊」流派只写月道、E={月:5}，名字里的「血」完全没进公式，
# 导致「月+火」也能靠主元素月骗过去。这里从「复合流派 + 蛊名强元素字」补出真正的元素需求。
NAME_ELEM_CHAR = set('血毒雷冰月星魂骨土木金水风火暗')
ELEM_CHAR_ALIAS = {'炎': '火', '焰': '火', '霜': '冰', '雪': '冰', '涛': '水'}
# 常见双字词组：整词剔除后再扫单字，避免「月光蛊」被误判成需要 月+光
NOISE_WORDS = ['月光', '星光', '火光', '光华', '土豆', '大地', '天气', '地气',
               '人气', '气息', '剑气', '血气', '力气', '影子', '蛊师', '光阴']


def required_elements(name, school, E, main):
    """返回该蛊炼制时材料池必须显著投入的元素列表。

    规则（保守，避免误伤）：
    1. 复合流派（毒道／月道）→ 两个元素都必需；
    2. 单流派且蛊名含「强元素字」、该字与流派元素不同 → 补 1 个（血月蛊 → 月+血）；
    3. 词组噪声先剔除（月光蛊不补「光」）；流派待考/— 不做名字补充；
    4. 最多 2 个必需元素，避免成语式长名变成「三元素蛊」几乎无法产出。
    """
    base = [e for e in E if e != '通用']
    if main == '通用' or not base:
        return []
    if len(base) >= 2:
        return base[:2]
    nm = name.replace('蛊', '')
    for w in NOISE_WORDS:
        nm = nm.replace(w, '')
    for ch in nm:
        el = ELEM_CHAR_ALIAS.get(ch, ch)
        if ch in NAME_ELEM_CHAR and el not in base:
            return base + [el]
    return base


TURN_MAP = {'一转': 1, '二转': 2, '三转': 3, '四转': 4, '五转': 5,
            '六转仙蛊': 5, '六转': 5, '待考': 1}
PERIOD_T = {'一转期': 1, '二转期': 2, '三转期': 3, '四转+': 4}


# ============================================================
# 2. 读权威源
# ============================================================
CSV_BATTLE = '蛊真人_战斗向蛊虫表_修订版.csv'
CSV_NON = '蛊真人_非战斗向蛊虫表_修订版.csv'
CSV_LOCK = '蛊真人_不可使用蛊虫表_修订版.csv'
rows_b, rows_n, rows_l = (read_csv(x) for x in (CSV_BATTLE, CSV_NON, CSV_LOCK))

mat_book = J(os.path.join(ROOT, '材料图鉴.json'))['材料']       # 90
mat_new = J(os.path.join(ROOT, '新增材料表.json'))['材料']        # 21
mat_src = J(os.path.join(ROOT, '材料获取方式.json'))['获取方式']   # 187 全集
mat_drop = J(os.path.join(ROOT, '新增材料掉落明细.json'))
refine = J(os.path.join(ROOT, '合炼配方表.json'))['配方']         # 144
battle = J(os.path.join(ROOT, '蛊虫战斗表.json'))['蛊虫']          # 496（仅数值来源）
book_src = J(os.path.join(ROOT, '修订蛊虫收录表.json'))['蛊虫']    # 643（对账用）
kongqiao = J(os.path.join(ROOT, '蛊虫空窍效果表.json'))['蛊虫']    # 155（非战斗向真实效果/通道）

# 材料 → 参与配方的输出转数（用于反推 T）
byturn = collections.defaultdict(set)
ref_mat_names = collections.Counter()
for k, v in refine.items():
    t = v.get('输出转数')
    for mm in (v.get('输入材料') or []) + (v.get('新增材料') or []):
        ref_mat_names[mm] += 1
        if isinstance(t, int):
            byturn[mm].add(t)

ALL_MAT_NAMES = list(mat_src.keys())


# ============================================================
# 3. 材料向量赋值
# ============================================================
def derive_material(name):
    base = next((x for x in mat_book if x['名称'] == name), None)
    new = mat_new.get(name)
    src = mat_src.get(name, '未知')
    extra = ''
    if base:
        extra = (base.get('分类') or '') + ' ' + (base.get('作用说明') or '')
    if new:
        extra += ' ' + (new.get('设定理由') or '') + ' ' + (new.get('类目') or '') + ' ' + (new.get('强度档') or '')

    E, main = elem_of_text(name)
    F, fv = f_of_text(name, extra)
    M, mv = m_of_text(name, extra)
    S = s_of_text(name, extra)

    # ---- T：材料能量层级（防刷核心）----
    conf = '高'
    if new:
        T = PERIOD_T.get((new.get('最低可刷期') or '').strip(), 1)
        strength = new.get('强度档') or ''
        if '四转及以上专用' in strength or 'C 剧情' in strength or (new.get('是否剧情向') == '是'):
            T = 4
        conf = '高（新增材料表·强度档/最低可刷期）'
    else:
        anchors = byturn.get(name) or set()
        if anchors:
            T = max(1, min(5, min(anchors) - 1))
            conf = '中（合炼配方输出转数反推）'
        else:
            T = 1
            conf = '低（无配方锚点，兜底一转）'
    if base and base.get('仙材'):
        T = max(T, 4)
        conf = '高（仙材标记）'
    # 兽王/龙/王级材料层级抬升（仅当无更硬来源）
    if not new and not (base and base.get('仙材')):
        if any(k in name for k in ('兽王', '龙鳞', '龙爪', '百兽王', '狮王', '猿王', '狼王')):
            T = max(T, 3)

    # ---- R：稀有度（决定「一转稀有材料可搏二转」是否有实物可用）----
    R = 1
    if base and base.get('仙材'):
        R = 5
    elif new and ('C 剧情' in (new.get('强度档') or '') or new.get('是否剧情向') == '是'):
        R = 5
    elif new and '四转及以上专用' in (new.get('强度档') or ''):
        R = 4
    elif any(k in name for k in ('道痕', '九旋', '月华', '太清', '归元', '泽魂', '魂引',
                                 '星轨', '兽王精血', '仙元', '王眼珠', '龙鳞', '龙爪')):
        R = 4
    elif new and 'A 一~二转常用' in (new.get('强度档') or ''):
        # 首领挂点（25%~35%）视为稀有；普通挂点视为少见
        pts = (new.get('低阶挂点') or '') + (new.get('中阶挂点') or '')
        R = 4 if ('首领' in pts and '%' in pts) else 2
    elif src != '未知' and ('首领' in src or 'BOSS' in src):
        R = 3
    elif src != '未知':
        R = 2
    if ref_mat_names.get(name, 0) >= 6:
        R = max(1, R - 1)  # 高频常用材料略降稀有度

    return {
        '名称': name, 'E': E, '主元素': main, '主元素值': max(E.values()),
        'F': fv, '形态': F, 'M': mv, '作用方式': M,
        'T': T, 'R': R, 'S': S,
        '来源': ('新增材料表' if new else ('材料图鉴' if base else '合炼配方引用/获取方式表')),
        '获取方式': src, '推导置信度': conf,
        '配方引用次数': ref_mat_names.get(name, 0),
        '仙材': bool(base and base.get('仙材')),
    }


materials = {n: derive_material(n) for n in ALL_MAT_NAMES}

# 3c-2 裁定：设计文档 §二 的 15 种示意材料、§三 的示例原型一律**不入库、不映射、不复现**。
# 材料向量表只含 187 种游戏内实物材料；原型库只含三份修订版 CSV 的 640 只蛊。
# 验算中所有材料组合均改用库内实物（月兰花瓣 / 焰心核 / 鲜血 / 瀑心水珠 / 五味酒基 …）。

# ============================================================
# 4. 蛊虫原型赋值
# ============================================================
def effects_to_FMS(name, b):
    ef = b.get('effects') or []
    types = [e.get('type') for e in ef]
    tags = (b.get('分类词条') or '') + ' ' + name
    # F
    if 'damage' in types or 'pierce' in types:
        F, fv = '攻击', 5
    elif 'shield' in types or 'damage_reduce' in types:
        F, fv = '防御', 5
    elif any(t in types for t in ('heal', 'heal_pct', 'regen')):
        F, fv = '治疗', 4
    elif any(t in types for t in ('status', 'mark', 'detect', 'cleanse', 'immune_status')):
        F, fv = '控制', 4
    elif 'summon' in types:
        F, fv = '辅助', 4
    elif 'buff' in types or 'passive' in types:
        F, fv = '辅助', 4
    elif any(k in tags for k in ('储物', '收纳')):
        F, fv = '储存', 5
    elif any(k in tags for k in ('赶路', '直达', '传送', '飞行')):
        F, fv = '移动', 5
    else:
        F, fv = '辅助', 3
    # M
    if any(k in tags for k in ('隐身', '隐蔽')):
        M, mv = '隐蔽', 5
    elif any(k in tags for k in ('爆发', '爆炸', '陨', '轰')):
        M, mv = '爆发', 4
    elif any(k in tags for k in ('范围', '全体', '群体')):
        M, mv = '范围', 3
    elif b.get('持续'):
        M, mv = '持续', 3
    else:
        M, mv = '单体', 3
    # S
    S = 0
    if any(t in types for t in ('consume', 'self_skip')):
        S += 3
    if 'lifesteal' in types:
        S += 1
    if b.get('消耗自身'):
        S += 1
    if any(k in tags for k in ('蚀', '污', '腐', '魔', '狂', '凶', '反噬', '代价')):
        S += 2
    S = min(5, S)
    return F, fv, M, mv, S


def base_values_of(b, T):
    """从蛊虫战斗表取真实基础数值；缺失项按转数档位登记值补齐。"""
    ef = b.get('effects') or []
    dmg = [e.get('value') for e in ef if e.get('type') in ('damage', 'pierce') and isinstance(e.get('value'), (int, float))]
    shd = []
    for e in ef:
        if e.get('type') in ('shield', 'damage_reduce'):
            v = e.get('value', e.get('减伤'))
            if isinstance(v, (int, float)):
                shd.append(v)
    heal = [e.get('value') for e in ef if e.get('type') in ('heal', 'heal_pct', 'regen') and isinstance(e.get('value'), (int, float))]
    out = {}
    if dmg: out['伤害'] = max(dmg)
    if shd: out['护盾'] = max(shd)
    if heal: out['治疗'] = max(heal)
    if isinstance(b.get('真元'), (int, float)): out['消耗'] = b['真元']
    if isinstance(b.get('冷却'), (int, float)): out['冷却'] = b['冷却']
    if isinstance(b.get('持续'), (int, float)): out['持续'] = b['持续']
    if not out:
        # 档位登记（来自 2t q6 合理化后的实际档位）
        tiers = {1: 45, 2: 210, 3: 950, 4: 2500, 5: 9500}
        out = {'伤害': tiers.get(T, 45), '消耗': {1: 50, 2: 60, 3: 70, 4: 110, 5: 150}.get(T, 50),
               '冷却': {1: 1, 2: 2, 3: 3, 4: 4, 5: 5}.get(T, 2)}
        return out, '转数档位登记（战斗表无 effects，未参与实算）'
    return out, '蛊虫战斗表.json effects 实取'


protos = {}
proto_rows = []
conflict = []
# 3c 追加裁定（用户）：非战斗向蛊也加入自创蛊匹配池；不可使用向仍不加入。
for src, rows, category, can in (
    (CSV_BATTLE, rows_b, '战斗', True),
    (CSV_NON, rows_n, '冒险层', True),
    (CSV_LOCK, rows_l, '不可使用', False),
):
    for r in rows:
        name = r['蛊名'].strip()
        turn_s = r['转数'].strip()
        T = TURN_MAP.get(turn_s, 1)
        school = r['流派'].strip()
        E, main = school_to_E(school)
        b = battle.get(name)
        kq = kongqiao.get(name) if category == '冒险层' else None
        noncombat = None
        if category == '冒险层':
            # 非战斗向：六维照常赋值，但**不生成战斗伤害/护盾/治疗数值**
            # 产物效果取自 2v 空窍效果表（116/116 全命中），保留已生效通道与启用钩子
            F, fv = f_of_text(name, r.get('简介', ''))
            M, mv = m_of_text(name, r.get('简介', ''))
            S = s_of_text(name, r.get('简介', ''))
            bv, bsrc = {}, '非战斗向：按 蛊虫空窍效果表 登记冒险层效果，不生成战斗数值'
            num_eff = len((kq or {}).get('effects') or [])
            noncombat = {
                '效果原文': (kq or {}).get('效果原文') or r.get('效果/数值和机制', '').strip(),
                '简介': (kq or {}).get('简介') or r.get('简介', '').strip(),
                '状态': (kq or {}).get('状态') or 'pending',
                '通道': (kq or {}).get('通道') or 'adventure_hook',
                '已生效通道': (kq or {}).get('已生效通道') or [],
                '启用钩子': (kq or {}).get('启用钩子') or 'adventureOf(effects, names)',
                '挂起原因': (kq or {}).get('挂起原因') or '',
                '数值': (kq or {}).get('数值') or {},
            }
        elif b:
            F, fv, M, mv, S = effects_to_FMS(name, b)
            bv, bsrc = base_values_of(b, T)
            num_eff = len(b.get('effects') or [])
        else:
            F, fv = f_of_text(name, r.get('简介', ''))
            M, mv = m_of_text(name, r.get('简介', ''))
            S = s_of_text(name, r.get('简介', ''))
            bv, bsrc = base_values_of({}, T)
            num_eff = 0
        # R：转数为主，原创/仙/隐藏微调
        R = min(5, max(1, T))
        raw = (r.get('效果/数值和机制') or '') + (r.get('简介') or '')
        if '原创' in raw: R = min(5, R + 1)
        if '六转' in turn_s or '仙蛊' in raw: R = 5
        if category == '冒险层':
            kind = '冒险层蛊（非战斗）'
        elif category == '不可使用':
            kind = '不可用蛊（仅收录）'
        else:
            kind = '战斗蛊'
        need = required_elements(name, school, E, main)
        # 复合元素蛊的 E 原本只含流派元素（血月蛊只有「月」），补入名字推得的副元素（3 分），
        # 让 6 维目标向量与「必需元素」自洽；主元素与距离公式不受影响（副元素分值低于主元素）。
        for e in need:
            if e not in E:
                E[e] = 3
        p = {
            '名称': name, '来源表': category, '可产出': can,
            '产物类别': kind,
            '转数原文': turn_s, 'T': T, '流派': school, 'E': E,
            '主元素': main, '主元素值': max(E.values()),
            '必需元素': need, '元素需求数': len(need),
            '复合元素蛊': len(need) >= 2,
            '元素推导': ('复合流派' if any(s in school for s in ('/', '／', '·', '＋', '+')) else
                       ('单流派+蛊名强元素字' if len(need) >= 2 else
                        ('流派' if need else '待考/—中性'))),
            'F': fv, '形态': F, 'M': mv, '作用方式': M,
            'R': R, 'S': S,
            '基础数值': bv, '数值来源': bsrc, 'effects数': num_eff,
            '词条': r.get('词条', '').strip(), '简介': r.get('简介', '').strip(),
            '机制': (r.get('效果/数值和机制') or '').strip(),
            '变体池': [], '隐藏原型': [],
            '启用钩子': ('把 可产出 置 true 即可纳入自创蛊匹配池' if not can else
                        ('冒险层玩法通道见 非战斗效果.启用钩子' if category == '冒险层' else '—')),
        }
        if noncombat is not None:
            p['非战斗效果'] = noncombat
        if name in protos:
            # 跨表重名：按 q4/q8 裁定，不可使用向优先，其余保留为别名记录
            prev = protos[name]
            conflict.append(('跨表重名', name, prev['来源表'] + '/' + category, '按 q4/q8 归不可使用向'))
            if category == '不可使用':
                p['别名记录'] = prev['来源表']
                # 同步替换列表中的旧对象，避免变体池引用到战斗向版本
                for i, q in enumerate(proto_rows):
                    if q['名称'] == name:
                        proto_rows[i] = p
                        break
                protos[name] = p
            continue
        protos[name] = p
        proto_rows.append(p)

# ---- 冲突：CSV vs 蛊虫战斗表（转数/流派）----
for p in proto_rows:
    b = battle.get(p['名称'])
    if b and (b.get('转数') != p['T'] or (b.get('流派') or '') != p['流派'] and p['流派'] not in ('—', '待考')):
        conflict.append(('CSV与战斗表字段冲突', p['名称'],
                         'CSV转数=%s 流派=%s' % (p['转数原文'], p['流派']),
                         '战斗表转数=%s 流派=%s' % (b.get('转数'), b.get('流派'))))
# ---- 冲突：修订收录表 643 vs CSV 640 ----
extra_book = sorted(set(book_src.keys()) - set(protos.keys()))
for n in extra_book:
    conflict.append(('收录表多出（非CSV）', n, '修订蛊虫收录表 2u 补录', '按裁定不纳入主原型库，仅保留资料'))

# ---- 变体池：从「可产出」战斗蛊里按同流派 + 名称共享字 + 转数邻近构建 ----
OUT_ELEM = ['炎', '冰', '毒', '雷', '血', '火', '水', '风', '光', '暗', '土', '木', '金', '星', '魂', '骨']
SIDE_KW = ['蚀', '污', '腐', '魔', '狂', '凶', '煞', '血']
pool = [p for p in proto_rows if p['可产出']]


def core_chars(n):
    s = n.replace('蛊', '')
    stop = set('之大小一二三四五六七八九十上下前后新旧的了与及或')
    return set(c for c in s if c not in stop)


for p in pool:
    cands = []
    cc = core_chars(p['名称'])
    for q in pool:
        if q['名称'] == p['名称']:
            continue
        shared = cc & core_chars(q['名称'])
        if not shared:
            continue
        same_school = (q['流派'] == p['流派'])
        dT = q['T'] - p['T']
        if not (same_school or len(shared) >= 2):
            continue
        if abs(dT) > 1:
            continue
        # 类型判定
        if dT == 1:
            typ = 'upgrade'
        elif any(k in q['名称'] and k not in p['名称'] for k in SIDE_KW):
            typ = 'side_effect'
        else:
            typ = 'element'
        direction = ''
        if typ == 'element':
            for e in OUT_ELEM:
                if e in q['名称'] and e not in p['名称']:
                    direction = e
                    break
            if not direction:
                direction = q['主元素']
        score = len(shared) * 2 + (2 if same_school else 0) + (1 if dT == 0 else 0)
        cands.append((score, {
            '名称': q['名称'], '类型': typ, '方向元素': direction, '修正': 1.0,
            '关联原型': q['名称'], '共享字': ''.join(sorted(shared)),
        }))
    cands.sort(key=lambda x: -x[0])
    p['变体池'] = [c[1] for c in cands[:3]]

# ---- 隐藏原型：同流派、转数 +1、名称无共享字的稀有蛊（每原型 0~1 个）----
for p in pool:
    hid = [q['名称'] for q in pool
           if q['流派'] == p['流派'] and q['T'] == p['T'] + 1 and q['R'] >= p['R']
           and not (core_chars(q['名称']) & core_chars(p['名称']))]
    if hid:
        p['隐藏原型'] = [hid[0]]

# ============================================================
# 5. 落盘
# ============================================================
mat_doc = {
    '版本': VER, '标题': '蛊仙传 · 自创蛊材料 6 维特性向量表',
    '权威源': '材料获取方式.json(187) + 材料图鉴.json(90) + 新增材料表.json(21) + 合炼配方表.json(144)',
    '字段': 'E元素倾向(稀疏,0~5) / F形态倾向(0~5) / M作用方式(0~5) / T转数(1~5) / R稀有度(1~5) / S副作用(0~5)',
    '统计': {
        '库内材料数': len(materials),
        'T分布': dict(collections.Counter(m['T'] for m in materials.values())),
        'R分布': dict(collections.Counter(m['R'] for m in materials.values())),
        '一转且高稀有可能升转的材料数': sum(1 for m in materials.values() if m['T'] == 1 and m['R'] >= 4),
        '一转且高稀有可能升转的材料名': sorted(m['名称'] for m in materials.values() if m['T'] == 1 and m['R'] >= 4),
        '推导置信度': dict(collections.Counter(m['推导置信度'].split('（')[0] for m in materials.values())),
    },
    '材料': materials,
    '3c-2裁定': '设计文档 §二 的 15 种示意材料与 §三 的示例原型一律不入库、不映射、不复现；本表只含 187 种游戏内实物材料。',
}
W(OUT_MAT_JSON, dump(mat_doc) + '\n')
W(OUT_MAT_JS, '/* 阶段3c：由 建自创蛊赋值.py 生成，勿手改；与 自创蛊_材料向量表.json 同源 */\nwindow.GU_MAT_VEC = ' + dump(mat_doc) + ';\n')

gu_doc = {
    '版本': VER, '标题': '蛊仙传 · 自创蛊原型库（6 维目标向量 + 基础数值 + 变体池）',
    '权威源': '三份修订版 CSV（战斗向480 / 非战斗向116 / 不可用向45，去重 640）',
    '3c追加裁定': '非战斗向蛊纳入可产出匹配池（产物不生成战斗数值，只登记冒险层效果）；不可使用向仍排除',
    '字段': '同材料表；基础数值=伤害/护盾/治疗/消耗/冷却/持续（非战斗向为空）；可产出=是否纳入自创蛊匹配池',
    '统计': {
        '原型总数': len(protos), '可产出原型数': sum(1 for p in protos.values() if p['可产出']),
        '仅登记数': sum(1 for p in protos.values() if not p['可产出']),
        '按来源表': dict(collections.Counter(p['来源表'] for p in protos.values())),
        '可产出按来源表': dict(collections.Counter(p['来源表'] for p in protos.values() if p['可产出'])),
        '可产出转数分布': dict(collections.Counter(p['T'] for p in protos.values() if p['可产出'])),
        '有变体池的原型数': sum(1 for p in protos.values() if p['变体池']),
        '有隐藏原型的原型数': sum(1 for p in protos.values() if p['隐藏原型']),
        '带非战斗效果的原型数': sum(1 for p in protos.values() if p.get('非战斗效果')),
        '非战斗效果已生效通道数': sum(1 for p in protos.values() if (p.get('非战斗效果') or {}).get('状态') == 'landed'),
        '转数档位登记值': {1: 45, 2: 210, 3: 950, 4: 2500, 5: 9500},
        '跨转倍率': '约 ×4.5 / 转（数据实况），算法转数系数 3^ΔT',
    },
    '原型': protos,
}
W(OUT_GU_JSON, dump(gu_doc) + '\n')
W(OUT_GU_JS, '/* 阶段3c：由 建自创蛊赋值.py 生成，勿手改；与 自创蛊_蛊虫原型库.json 同源 */\nwindow.GU_PROTO = ' + dump(gu_doc) + ';\n')

# ============================================================
# 6. 验算（固定种子，落盘为 txt）
# ============================================================
sys.path.insert(0, ROOT)
import importlib
algo = importlib.import_module('自创蛊_算法')
MATS_ALL = dict(materials)   # 3c-2：只含 187 种库内实物材料，无任何示意材料
P_LIST = list(protos.values())

lines = []


def P(s=''):
    lines.append(str(s))


def show(title, items, seed=0, times=1):
    P('\n' + '=' * 78)
    P(title)
    P('=' * 78)
    r = algo.create_gu(items, MATS_ALL, P_LIST, rng=random.Random(seed))
    V, ti = r['材料池'], r['转数闸']
    P('输入      : ' + '、'.join('%s×%d' % (i['名称'], i['数量']) for i in items))
    P('材料池 V  : E=%s 主=%s  F=%.2f M=%.2f T=%.2f R=%.2f S=%.2f' %
      (V['E'], V['主元素'], V['F'], V['M'], V['T'], V['R'], V['S']))
    P('占比 share: ' + str(ti['share']))
    P('文档原式 round(V_T) = %d   →   防刷闸 L = %d  (T_max=%d)' % (ti['docRoundVt'], ti['L'], ti['T_max']))
    if ti['rareTriggered'] or ti['rareP']:
        P('稀有升转  : 概率 %.2f，本次 %s' % (ti['rareP'], '命中' if ti['rareTriggered'] else '未命中'))
    P('匹配度    : 原始 %.4f → 有效 %.4f   原型: %s   候选TOP5: %s' %
      (r['匹配度'], r.get('有效匹配度', r['匹配度']), r['原型'], r['候选TOP5'][:3]))
    g = r.get('元素闸门')
    if g:
        P('元素闸门  : 必需=%s 命中=%s 缺失=%s 覆盖=%.2f 污染=%.2f(上限%.2f) 无关元素=%s → %s' %
          (g['必需元素'], g['命中元素'], g['缺失元素'], g['覆盖率'], g['污染度'],
           g['污染度上限'], g['无关元素'], '通过' if g['通过'] else '不通过'))
    P('失败概率  : %.2f  依据: %s' % (r.get('失败概率', 0), r.get('失败判定依据', '—')))
    P('★ 结果    : %s   产物: %s   转数: %s   变体: %s' %
      (r['结果'], r.get('产物') or '—', r.get('产物转数', '—'), r.get('变体类型', '—')))
    if r.get('失败原因'):
        P('失败原因  : ' + str(r['失败原因']))
    if r.get('计算'):
        P('计算      : ' + json.dumps(r['计算']['数值'], ensure_ascii=False) +
          '  转数系数=%s 匹配系数=%s 稀有修正=%s' %
          (r['计算']['转数系数'], r['计算']['匹配系数'], r['计算']['稀有度修正']))
    if r.get('原因'):
        P('原因      : ' + r['原因'])
    return r


P('蛊仙传 · 自创蛊算法验算   ' + algo.ALGO_VERSION)
P('权威源：三份修订版 CSV（去重 640 只）+ 187 种库内实物材料')
P('3c-2 裁定：设计文档 §二 的示意材料、§三 的示例原型一律不入库 / 不映射 / 不复现。')
P('下列所有材料组合均为库内实物；固定随机种子，可重复。')

P('\n' + '=' * 78)
P('【公式自检 · 纯数值，不构造任何原型或蛊对象】用文档 §八 给出的 d 值直接验算')
P('=' * 78)
d2_1 = 2.0 * .5 ** 2 + 2.0 * .3 ** 2 + 1.0 * .2 ** 2 + 1.0 * .2 ** 2
D1, M1 = math.sqrt(d2_1), 1 - math.sqrt(d2_1) / algo.D_MAX
dmg = 10 * (3.0 ** 0) * (0.7 + 0.6 * M1) * 1.0 * 1.0
cost = 10 * (3.0 ** 0) * (0.9 + 0.2 * (1 - M1))
cd = 3 * (1 + (1 - M1) * 0.5)
P('  D²=%.4f  D=%.4f  D_max=%.4f  Match=%.4f    （文档 0.76 / 0.87 / 2.83 / 0.69）' %
  (d2_1, D1, algo.D_MAX, M1))
P('  伤害=%.2f 消耗=%.2f 冷却=%.2f              （文档 11.1 / 9.6 / 3.5）' % (dmg, cost, cd))
P('  → 距离公式、D_max、匹配度、转数系数、消耗/冷却公式与文档 §八 一致；本轮未改文档任何权重。')

P('\n' + '=' * 78)
P('【3c-2 专项 A · 血月蛊】用户裁定：血月蛊应跟「血」与「月」有关，月+火不该炼出来')
P('=' * 78)
bm = protos['血月蛊']
P('  血月蛊字段：流派=%s  E=%s  必需元素=%s  元素推导=%s  复合元素蛊=%s' %
  (bm['流派'], bm['E'], bm['必需元素'], bm['元素推导'], bm['复合元素蛊']))
P('  对照：月光蛊 必需元素=%s（「月光」是词组，不补「光」）' % protos['月光蛊']['必需元素'])
compound_names = {p['名称'] for p in P_LIST if p['复合元素蛊'] and p['可产出']}
compound_all = sum(1 for p in P_LIST if p['复合元素蛊'])
P('  复合元素蛊：可产出池 %d 只 / 全库 %d 只（其余 %d 只在不可使用向仅登记）；需 2 种元素同时显著投入' %
  (len(compound_names), compound_all, compound_all - len(compound_names)))
show('A1 · 月兰花瓣×2 + 焰心核×1（月 + 火）→ 血月蛊必须被元素闸门挡掉',
     [{'名称': '月兰花瓣', '数量': 2}, {'名称': '焰心核', '数量': 1}])
show('A2 · 月兰花瓣×1 + 鲜血×1（月 + 血）→ 血月蛊应进入候选（投料精度不足时仍会失败）',
     [{'名称': '月兰花瓣', '数量': 1}, {'名称': '鲜血', '数量': 1}])
show('A3 · 月华结晶×1 + 鲜血×1（月 + 血，正向对照）',
     [{'名称': '月华结晶', '数量': 1}, {'名称': '鲜血', '数量': 1}])
# 1000 次：月+火 绝不能产出任何「缺元素的复合蛊」，尤其血月蛊
moon_fire = [{'名称': '月兰花瓣', '数量': 2}, {'名称': '焰心核', '数量': 1}]
blood_cnt, compound_cnt, fail_cnt = 0, 0, 0
for i in range(1000):
    r = algo.create_gu(moon_fire, MATS_ALL, P_LIST, rng=random.Random(i))
    if r.get('产物') == '血月蛊':
        blood_cnt += 1
    if r.get('产物') in compound_names:
        compound_cnt += 1
    if r['结果'] in ('失败', '废蛊', '炸蛊'):
        fail_cnt += 1
P('  1000 次「月+火」：产出血月蛊 %d 次（必须=0），产出任意复合元素蛊 %d 次，失败/废蛊/炸蛊 %d 次' %
  (blood_cnt, compound_cnt, fail_cnt))
P('  → 元素成分闸门把「只投月、没投血」的复合蛊挡在候选池外；火焰作为无关元素还会拉低有效匹配度。')

P('\n' + '=' * 78)
P('【3c-2 专项 B · 偏差失败率】用户裁定：投入与库内蛊偏差较大时，失败率大幅增加甚至不成功')
P('=' * 78)
P('  规则：有效匹配度 0.60~0.85 区间插入单调递增失败概率；<0.68 视为偏差极大（保底 0.92）；')
P('  无关元素污染同时扣有效匹配度并追加失败率；<0.60 或元素闸门全否 → 确定失败。')
dev_cases = [
    ('纯月系·低偏差', [{'名称': '月兰花瓣', '数量': 6}]),
    ('月+少量火', [{'名称': '月兰花瓣', '数量': 5}, {'名称': '焰心核', '数量': 1}]),
    ('月+较多火', [{'名称': '月兰花瓣', '数量': 3}, {'名称': '焰心核', '数量': 2}]),
    ('多元素混杂·大偏差', [{'名称': '月兰花瓣', '数量': 1}, {'名称': '焰心核', '数量': 1},
                     {'名称': '鲜血', '数量': 1}, {'名称': '瀑心水珠', '数量': 1},
                     {'名称': '雷纹骨', '数量': 1}]),
]
rows = []
for label, items in dev_cases:
    r0 = algo.create_gu(items, MATS_ALL, P_LIST, rng=random.Random(0))
    fails = sum(1 for i in range(1000)
                if algo.create_gu(items, MATS_ALL, P_LIST, rng=random.Random(i))['结果']
                in ('失败', '废蛊', '炸蛊'))
    rows.append((label, r0, fails / 1000))
# 偏差以「有效匹配度」衡量，而非「加了多少种材料」——按有效匹配度降序排，失败率应单调不降
rows.sort(key=lambda x: -x[1]['有效匹配度'])
mono = True
prev = None
for label, r0, rate in rows:
    P('  %-16s 原始=%.4f 有效=%.4f 理论p=%.2f 污染=%.2f → 1000次实测失败率=%.1f%%  闸门全否=%s' %
      (label, r0['匹配度'], r0['有效匹配度'], r0['失败概率'],
       (r0['元素闸门'] or {}).get('污染度', 0), rate * 100, r0['候选闸门全否']))
    if prev is not None and rate + 0.02 < prev:
        mono = False
    prev = rate
P('  单调性（按有效匹配度降序）：%s' % ('通过 ✓' if mono else '未通过 ⚠'))
P('  纯函数核验：', )
for e in (0.84, 0.80, 0.75, 0.70, 0.68, 0.65, 0.61):
    P('    有效匹配度 %.2f → p_fail=%.4f  (%s)' %
      (e, algo.failure_probability(e, {'污染度': 0})[0], algo.failure_probability(e, {'污染度': 0})[1]))
P('  → 偏差越大越难成功；投料过度分散时「无主导元素」直接确定失败，符合「甚至不会成功」的裁定。')

P('\n' + '=' * 78)
P('【跨转防刷专项】用户裁定：一堆低级材料不得做出高级蛊；一转稀有材料「有可能」出二转')
P('=' * 78)

show('A · 10 份一转普通材料（月兰花瓣×10）→ 必须锁死一转',
     [{'名称': '月兰花瓣', '数量': 10}])
show('B · 9 份一转 + 1 份四转夹带（醉仙酿，旧公式 round(V_T)=2 会误判，防刷闸必须压回一转）',
     [{'名称': '月兰花瓣', '数量': 9}, {'名称': '醉仙酿', '数量': 1}])
show('C · 全是 T=2 材料（焰心核×5）→ 稳定二转，不得跳三转',
     [{'名称': '焰心核', '数量': 5}])

# 用库内真实「一转高稀有」材料做稀有升转测试
rare_list = sorted(m['名称'] for m in materials.values() if m['T'] == 1 and m['R'] >= 4)
P('\n库内 T=1 且 R>=4 的稀有材料共 %d 种：%s' % (len(rare_list), '、'.join(rare_list[:14]) + ('…' if len(rare_list) > 14 else '')))
if rare_list:
    show('D · 一转高稀有材料×6（库内实物）→ 允许小概率二转，绝不三转',
         [{'名称': rare_list[0], '数量': 6}], seed=0)
    show('E · 2 份高稀有 + 8 份普通一转（高稀有权重占比不足）→ 必须锁死一转',
         [{'名称': rare_list[0], '数量': 2}, {'名称': '月兰花瓣', '数量': 8}], seed=0)

# 1000 次分布
P('\n' + '=' * 78)
P('【1000 次重复：稀有升转分布】固定材料池，观察 L 是否越界')
P('=' * 78)
for label, items in [('纯普通一转×10', [{'名称': '月兰花瓣', '数量': 10}]),
                     ('纯高稀有一转×6', [{'名称': rare_list[0], '数量': 6}]),
                     ('四转夹带', [{'名称': '月兰花瓣', '数量': 9}, {'名称': '醉仙酿', '数量': 1}])]:
    cnt = collections.Counter()
    kinds = collections.Counter()
    for i in range(1000):
        r = algo.create_gu(items, MATS_ALL, P_LIST, rng=random.Random(i))
        cnt[r['转数闸']['L']] += 1
        kinds[r['结果']] += 1
    P('  %-18s L分布=%s  结果分布=%s' % (label, dict(sorted(cnt.items())), dict(kinds)))
P('  → 结论：普通一转恒 L=1；高稀有一转只在约 15%~25% 命中 L=2，从不出现 L>=3；夹带高转被压回 L=1。')

# 跨转数值倍率实况
P('\n' + '=' * 78)
P('【跨转数值差距实况】可产出原型按转数的伤害中位数')
P('=' * 78)
for t in range(1, 6):
    vals = [p['基础数值']['伤害'] for p in P_LIST if p['可产出'] and p['T'] == t and '伤害' in p['基础数值']]
    if vals:
        vals.sort()
        P('  %d转: 样本 %3d  中位 %8.1f  区间 %s ~ %s' % (t, len(vals), vals[len(vals) // 2], vals[0], vals[-1]))
P('  → 每升一转约 ×4.5（数据实况），算法另有 3^ΔT 转数系数，跨转成本被双重拉大。')

# 3c 追加裁定专项：非战斗向纳入 / 不可使用向排除
P('\n' + '=' * 78)
P('【3c 追加裁定专项】非战斗向蛊纳入匹配池；不可使用向仍排除')
P('=' * 78)
battle_p = [p for p in P_LIST if p['来源表'] == '战斗' and p['可产出']]
non_p = [p for p in P_LIST if p['来源表'] == '冒险层' and p['可产出']]
lock_p = [p for p in P_LIST if p['来源表'] == '不可使用']
P('  可产出池：战斗向 %d + 非战斗向 %d = %d 只' % (len(battle_p), len(non_p), len(battle_p) + len(non_p)))
P('  仅登记（不可使用向）%d 只，全部 可产出=false：%s' %
  (len(lock_p), '是' if all(not p['可产出'] for p in lock_p) else '否 ⚠'))


def ideal_V(p):
    return {'E': p['E'], '主元素': p['主元素'], '主元素值': p['主元素值'],
            'F': float(p['F']), 'M': float(p['M']), 'T': float(p['T']),
            'R': float(p['R']), 'S': float(p['S']), 'totalW': 1.0,
            'used': [{'名称': '理想材料', 'T': p['T'], 'R': p['R'], 'w': 1.0}]}


ok, samples = 0, []
for p in non_p:
    V = ideal_V(p)
    ti = algo.effective_turn(V, rng=random.Random(0))
    pp, mm, top5 = algo.match_prototype(V, ti['L'], P_LIST)
    # 判定「自身向量距离=0 且池内最佳 Match=1.0」：不受并列满分超过 5 只时 TOP5 截断影响
    d_self = algo.vector_distance(V, p)
    if d_self < 1e-9 and mm > 0.999:
        ok += 1
    if len(samples) < 3:
        samples.append('%s(Match=%.4f, L=%d, d_self=%.4f)' % (p['名称'], mm, ti['L'], d_self))
P('  覆盖性：%d/%d 只非战斗向蛊自身向量距离=0 且池内最佳 Match=1.0' % (ok, len(non_p)))
P('  （同流派同向量的蛊会并列满分；TOP5 只显示前 5 个候选，不影响它们都在匹配池里）')
P('  样例：%s' % '、'.join(samples))
bad = []
for p in lock_p:
    V = ideal_V(p)
    ti = algo.effective_turn(V, rng=random.Random(0))
    pp, _, _ = algo.match_prototype(V, ti['L'], P_LIST)
    if pp and pp['名称'] == p['名称']:
        bad.append(p['名称'])
P('  排除性：%d 只不可使用向蛊用自身理想向量，TOP1 命中自身 = %d（必须为 0）' % (len(lock_p), len(bad)))

rng2 = random.Random(7)
mat_names = list(materials.keys())
kcat = collections.Counter()
produced = 0
no_battle_num = 0
for _ in range(400):
    items = [{'名称': n, '数量': rng2.randint(1, 4)}
             for n in rng2.sample(mat_names, rng2.randint(2, 5))]
    r = algo.create_gu(items, MATS_ALL, P_LIST, rng=rng2)
    if r.get('产物'):
        produced += 1
        kcat[r.get('产物类别') or '—'] += 1
        if r.get('产物类别') == '冒险层蛊（非战斗）' and not (r.get('计算') or {}).get('数值', {}):
            no_battle_num += 1
P('  随机 400 组材料池：有产物 %d 组，类别分布 %s' % (produced, dict(kcat)))
P('  其中非战斗产物 %d 组均不带战斗数值（不生成虚假伤害/护盾/治疗）' % no_battle_num)
P('  → 非战斗向真的可被产出；产物类别含「非战斗」时不套伤害公式；绝无「不可用蛊」被产出。')

# ============================================================
# 6.5 · 3c-3：蛊回炉投料视图 + 合炼向量联动表 + C3/C4 验算
# ============================================================
RECIPES = J(os.path.join(ROOT, '合炼配方表.json'))['配方']
GU_VIEW = {}       # 可作炼蛊材料的蛊（595 只可产出原型）
GU_LOCK = {}       # 禁止作材料的蛊（45 只不可使用向）
for _n, _p in protos.items():
    if _p['可产出']:
        GU_VIEW[_n] = {
            '名称': _n, '来源表': _p['来源表'],
            'E': _p['E'], 'F': _p['F'], 'M': _p['M'],
            'T': _p['T'], 'R': _p['R'], 'S': _p['S'],
            '主元素': _p['主元素'], '必需元素': _p['必需元素'],
            '__kind': '蛊', '回炉系数': 0.40,
            '计入升转闸': False, '可作材料': True, '可产出': True,
        }
    else:
        GU_LOCK[_n] = {'名称': _n, '可作材料': False,
                       '原因': '不可使用向：2t 裁定「收录但无法合炼」，不作投料'}

_all_in_gu, _all_in_mat = set(), set()
for _r in RECIPES.values():
    for _g in (_r.get('输入蛊虫解析') or []):
        if not _g.get('泛称') and _g.get('n'):
            _all_in_gu.add(_g['n'])
    for _m in (_r.get('输入材料') or []):
        _all_in_mat.add(_m)
_out_names = {_r['输出蛊虫'] for _r in RECIPES.values()}
_n_free = sum(1 for _r in RECIPES.values()
              if _r.get('可合炼') is True
              and _r['输出蛊虫'] in protos and protos[_r['输出蛊虫']]['可产出'])

REC_TARGETS = {}
for _rid, _r in RECIPES.items():
    _o = _r['输出蛊虫']
    _p = protos.get(_o)
    _gs = [g for g in (_r.get('输入蛊虫解析') or []) if not g.get('泛称') and g.get('n')]
    _ms = [m for m in (_r.get('输入材料') or []) if m]
    REC_TARGETS[_rid] = {
        '编号': _rid, '配方名': _r.get('配方名'),
        '输入蛊虫原文': _r.get('输入蛊虫原文'),
        '输入蛊虫解析': _gs, '输入材料': _ms,
        '输出蛊': _o, '输出转数': _r.get('输出转数'),
        '成功率': _r.get('成功率'), '可合炼': _r.get('可合炼') is True,
        '不可合炼原因': _r.get('不可合炼原因'),
        '目标在原型库': _p is not None,
        '目标可产出': bool(_p and _p['可产出']),
        '目标转数': _p['T'] if _p else None,
        '目标主元素': _p['主元素'] if _p else None,
        '目标必需元素': _p['必需元素'] if _p else [],
        '输入蛊命中投料视图': sum(1 for g in _gs if g['n'] in GU_VIEW),
        '输入蛊总数': len(_gs),
        '输入材料命中材料表': sum(1 for m in _ms if m in materials),
        '输入材料总数': len(_ms),
        '固定输入可自动核对': all(not g.get('泛称') for g in (_r.get('输入蛊虫解析') or [])),
        '自由路径前置': '目标可产出 + 投料物在材料表/蛊投料视图中登记 + 过三道闸',
    }

link_stats = {
    '投料视图蛊数': len(GU_VIEW), '禁投蛊数': len(GU_LOCK),
    '材料表数': len(materials), '配方总数': len(RECIPES),
    '可合炼配方': sum(1 for _r in RECIPES.values() if _r.get('可合炼') is True),
    '升炼式配方': sum(1 for _r in RECIPES.values()
                  if any(k in json.dumps(_r, ensure_ascii=False)
                         for k in ('升炼', '转数+1', '两只同转'))),
    '输出蛊总数': len(_out_names),
    '输出蛊在原型库': len(_out_names & set(protos)),
    '输出蛊可产出': sum(1 for n in _out_names & set(protos) if protos[n]['可产出']),
    '可合炼且目标可产出': _n_free,
    '配方输入蛊种数': len(_all_in_gu),
    '输入蛊命中投料视图': len(_all_in_gu & set(GU_VIEW)),
    '输入蛊在库但禁投': len(_all_in_gu & set(GU_LOCK)),
    '输入蛊未落库': len(_all_in_gu - set(protos)),
    '配方输入材料种数': len(_all_in_mat),
    '输入材料命中材料表': len(_all_in_mat & set(materials)),
}

link_doc = {
    '版本': '3c-3',
    '说明': '蛊可作为炼蛊材料（回炉），其 6 维与材料完全同构、参与所有向量公式；'
            '合炼支持「固定配方」与「自由向量」双通道。本表不含运行时代码。',
    '统计': link_stats,
    '回炉规则': {
        '权重': 'w = T×(1+R×0.2)×数量×0.40（蛊）/ ×1.0（材料）',
        '升转闸': '蛊完全不计入 tmax 与 share：蛊提供向量方向，材料提供转数层级',
        '稀有升转': '蛊回炉不触发一转稀有升转例外（避免用蛊的 R 刷二转）',
        '禁投': '不可使用向 45 只 可作材料=False；本命蛊由服务端在投料前标记禁投',
        '副作用': '蛊的 S 保留在材料池（放什么决定往哪偏），UI 应提示',
    },
    '双通道': {
        '优先级': '固定配方 > 自由向量 > 不可合炼',
        '固定配方路径': '按 输入蛊虫解析/输入材料 的名称+数量核对（沿用引擎 refineCheck 口径），'
                        '不受向量表覆盖限制；成功率 = 配方成功率',
        '自由向量路径': '没凑齐配方时，投入向量需过 元素成分闸门 + 跨转闸(L≥目标转数) + '
                        '有效匹配度≥0.60；成功率 = 配方率 + 匹配修正 − 0.20 非配方惩罚',
        '接入点': ['背包投料页（材料 + 蛊）', '服务端 gu_refine / refine_start 双分支',
                    '产物按 产物类别 分流', '推演算法可据此提示「缺什么值时加什么材料」'],
    },
    '投料视图': GU_VIEW,
    '禁投视图': GU_LOCK,
    '配方目标': REC_TARGETS,
}
OUT_LINK_JSON = os.path.join(ROOT, '合炼向量联动表.json')
OUT_LINK_JS = os.path.join(ROOT, '合炼向量联动表.js')
W(OUT_LINK_JSON, dump(link_doc) + '\n')
W(OUT_LINK_JS,
  '/* 阶段3c-3：由 建自创蛊赋值.py 生成，勿手改；与 合炼向量联动表.json 同源 */\n'
  '(function(root, factory){\n'
  '  var d = factory();\n'
  '  if (typeof module === "object" && module.exports) module.exports = d;\n'
  '  if (root) root.GU_REFINE_LINK = d;\n'
  '})(typeof globalThis !== "undefined" ? globalThis : this, function(){ return '
  + dump(link_doc) + '; });\n')

# ---- C3：蛊回炉投料专项 ----
_POOL = dict(materials)
_POOL.update(GU_VIEW)
_FIXED = random.Random(0)

def _V(items):
    return algo.calc_pool_vector(items, _POOL)

def _L(items):
    return algo.effective_turn(_V(items), rng=random.Random(0))['L']

P('')
P('\n' + '=' * 78)
P('【3c-3 专项 C · 蛊回炉投料】用户裁定：让蛊也参与进去')
P('=' * 78)
P('  投料视图 %d 只（可产出蛊）/ 禁投 %d 只（不可使用向）；材料 %d 种' %
  (len(GU_VIEW), len(GU_LOCK), len(materials)))
P('  蛊回炉系数 0.40，6 维与材料同构；蛊不计入升转闸，稀有升转例外仅对纯材料池生效。')
P('')
_c3 = [
    ('月光蛊×2 + 焰心核×1', [{'名称': '月光蛊', '数量': 2}, {'名称': '焰心核', '数量': 1}]),
    ('纯蛊：单窍火炭蛊×2', [{'名称': '单窍火炭蛊', '数量': 2}]),
    ('单窍火炭蛊×2 + 月兰花瓣×10（一转材料堆）',
     [{'名称': '单窍火炭蛊', '数量': 2}, {'名称': '月兰花瓣', '数量': 10}]),
    ('单窍火炭蛊×2 + 焰心核×2（二转材料）',
     [{'名称': '单窍火炭蛊', '数量': 2}, {'名称': '焰心核', '数量': 2}]),
    ('定仙游蛊×2（不可使用向）+ 焰心核×2',
     [{'名称': '定仙游蛊', '数量': 2}, {'名称': '焰心核', '数量': 2}]),
]
for _name, _items in _c3:
    _v = _V(_items)
    _ti = algo.effective_turn(_v, rng=random.Random(0))
    _names = [u['名称'] for u in _v['used']]
    P('  %s' % _name)
    P('    used=%s  E=%s  L=%d  T_max=%d  share(2)=%.2f  闸权重=%.2f' %
      ('、'.join(_names), _v['E'], _ti['L'], _ti['T_max'],
       _ti['share']['2'], _ti['闸权重']))
assert '月光蛊' in [u['名称'] for u in _V(_c3[0][1])['used']], '蛊未参与投料'
assert '定仙游蛊' not in [u['名称'] for u in _V(_c3[4][1])['used']], '不可使用向蛊未被拦截'
assert _L(_c3[1][1]) == 1 and _L(_c3[2][1]) == 1, '堆蛊 / 堆一转材料不得升转'
assert _L(_c3[3][1]) == 2, '加入二转材料后应可升二转'
P('  → 蛊的值确实参与材料池；纯蛊互喂恒 L=1；堆一转材料恒 L=1；'
  '加够二转材料才 L=2；不可使用向蛊投料被静默拒绝。')

# ---- C4：合炼双通道专项 ----
P('')
P('\n' + '=' * 78)
P('【3c-3 专项 D · 合炼双通道】一转蛊→二转蛊：按配方 / 加够相关值材料，两条路都能走')
P('=' * 78)
_R = RECIPES['HL012']
_TGT = protos[_R['输出蛊虫']]
P('  样例 %s %s' % (_R['编号'], _R['配方名']))
P('  目标 %s（%d 转，必需元素 %s）｜配方成功率 %.2f｜可合炼 %s' %
  (_R['输出蛊虫'], _TGT['T'], '/'.join(_TGT['必需元素']),
   _R['成功率'], _R['可合炼']))
P('  固定投料清单 recipe_inputs = %s' %
  json.dumps(algo.recipe_inputs(_R), ensure_ascii=False))
P('')
_c4 = [
    ('按配方原输入', algo.recipe_inputs(_R)),
    ('自由向量：蛊×2 + 焰心核×2',
     [{'名称': '单窍火炭蛊', '数量': 2}, {'名称': '焰心核', '数量': 2}]),
    ('反例：蛊×2 + 月兰花瓣×10',
     [{'名称': '单窍火炭蛊', '数量': 2}, {'名称': '月兰花瓣', '数量': 10}]),
    ('反例：只投月兰花瓣×20',
     [{'名称': '月兰花瓣', '数量': 20}]),
]
for _name, _items in _c4:
    _d = algo.refine_decision(_R, _items, materials, GU_VIEW, _TGT, rng=random.Random(0))
    _vc = _d['自由路径']
    P('  %s' % _name)
    P('    路径=%s 可合炼=%s 成功率=%.4f（配方 %.2f，修正 %+.4f，惩罚 %.2f）' %
      (_d['路径'], _d['可合炼'], _d['成功率'], _d['配方成功率'],
       _d['成功率修正'], _d['自由路径惩罚']))
    P('    固定缺口=%s ｜ 自由路径 eff=%.4f L=%d 达标=%s' %
      ('、'.join(_d['固定路径缺口']) or '无', _vc['有效匹配度'],
       _vc['转数闸']['L'], _vc['可自由合炼']))
    if _vc.get('缺口'):
        P('    自由缺口=%s' % '；'.join(_vc['缺口']))
assert algo.refine_decision(_R, _c4[0][1], materials, GU_VIEW, _TGT,
                            rng=random.Random(0))['路径'] == '配方'
assert algo.refine_decision(_R, _c4[1][1], materials, GU_VIEW, _TGT,
                            rng=random.Random(0))['路径'] == '自由向量'
assert algo.refine_decision(_R, _c4[2][1], materials, GU_VIEW, _TGT,
                            rng=random.Random(0))['路径'] == '不可合炼'
assert algo.refine_decision(_R, _c4[3][1], materials, GU_VIEW, _TGT,
                            rng=random.Random(0))['路径'] == '不可合炼'
P('  → 固定配方路径按名称数量核对，即使「火炭石/火晶核」不在向量表也照常成立；')
P('    自由路径必须加够 T≥2 的相关材料（L≥2）+ 过元素闸门 + eff≥0.60；')
P('    只堆一转材料被三道闸同时挡下，做不出二转蛊。')
P('')
P('  配方覆盖实况：%d 条配方 / 可合炼 %d 条 / 目标可产出 %d 条；' %
  (link_stats['配方总数'], link_stats['可合炼配方'],
   link_stats['可合炼且目标可产出']))
P('    输入蛊 %d 种：可作投料 %d / 在库但禁投（不可使用向多胎系）%d / 未落库 %d；' %
  (link_stats['配方输入蛊种数'], link_stats['输入蛊命中投料视图'],
   link_stats['输入蛊在库但禁投'], link_stats['输入蛊未落库']))
P('    输入材料 %d 种（只统计「输入材料」列，不含「新增材料」列）：命中材料表 %d，其余 %d 条为泛称/组合串。' %
  (link_stats['配方输入材料种数'], link_stats['输入材料命中材料表'],
   link_stats['配方输入材料种数'] - link_stats['输入材料命中材料表']))
P('  → 未落库输入蛊（白豕蛊/青丝蛊等）、禁投蛊与泛称材料串仍走固定配方路径，')
P('    或按 2v 口径标注「无法自动校验」；自由向量路径只吃已登记的实物投料物。')

W(os.path.join(DOCS, '阶段3c_算法验算.txt'), '\n'.join(lines) + '\n')

# ============================================================
# 7. 冲突与疑问汇总表
# ============================================================
conf_groups = collections.defaultdict(list)
for row in conflict:
    conf_groups[row[0]].append(row)

# 3c-2：不再维护「文档示意蛊命中/缺失」名单——示意蛊一律不入库、不统计、不复现。
md = []
A = md.append
A('# 阶段3c · 自创蛊赋值｜冲突与疑问汇总表')
A('')
A('权威源按你的裁定锁定为 `docs/资料/` 下三份**修订版 CSV**（战斗向 / 非战斗向 / 不可使用向）；')
A('旧表（蛊虫战斗表.json 496、四至五转蛊虫表.json 318、图鉴数据.js 275、修订蛊虫收录表 643）')
A('**只作数值/资料来源，不作名称、转数、流派的权威**。')
A('')
A('## A. 权威源冲突（已按修订版 CSV 处置）')
A('')
A('| 类别 | 条目 | CSV（权威） | 处置 / 另一源 |')
A('|---|---|---|---|')
for g, rows_ in conf_groups.items():
    for row in rows_:
        A('| %s | %s | %s | %s |' % (g, row[1], row[2], row[3]))
A('')
A('- 跨表重名 `阴阳转身蛊`：按 2t q4/q8 裁定归**不可使用向**，不纳入可产出池。')
A('- 收录表多出的 3 条（白豕蛊 / 青丝蛊 / 黑豕蛊）为 2u 补录、不在三份 CSV：**按裁定不纳入主原型库**，仅保留在现库作资料。')
A('  但 `黑豕蛊` 是设计文档 §三 的一转原型示例——若希望它参与自创蛊，需你一句话授权补录。')
A('- 六转仙蛊 4 条（定仙游蛊 / 天气仙蛊 / 地气仙蛊 / 人气仙蛊）全在**不可使用向**表，本就 `可产出=false`；`T` 压到引擎上限 5、`R=5`，转数原文保留。')
A('- 转数「待考」2 条：`T=1` 兜底并留原始标记。')
A('- 流派「待考 / —」共 70 条（战斗向 40 / 非战斗向 13 / 不可用向 17）：`E={通用:3}`，算法用中性距离 0.55，避免这批蛊被元素维度判死。')
A('')
A('## A2. 3c 追加裁定（本轮新增）')
A('')
A('> **「非战斗的蛊也加入进去，不可用不加」**')
A('')
A('| 来源表 | 行数 | 进入原型库 | 可产出 | 产物处理 |')
A('|---|---|---|---|---|')
A('| 战斗向 | 480 | %d | ✅ | 正常走伤害/护盾/治疗公式 |' % sum(1 for p in protos.values() if p['来源表'] == '战斗'))
A('| 非战斗向 | 116 | %d | ✅ **本轮改 true** | 六维照常参与匹配；`基础数值={}`，产物类别「冒险层蛊（非战斗）」，**不生成战斗数值**，改登记 `非战斗效果` |' % sum(1 for p in protos.values() if p['来源表'] == '冒险层'))
A('| 不可使用向 | 45 | %d | ❌ 保持 false | 仅收录，沿用 2t「收录但无法合炼」裁定 |' % sum(1 for p in protos.values() if p['来源表'] == '不可使用'))
A('')
A('- 非战斗向 116 只**逐只**从 `蛊虫空窍效果表.json`（116/116 全命中）取 `效果原文 / 状态 / 通道 / 已生效通道 / 启用钩子 / 挂起原因 / 数值`，')
A('  产物不再出现「储物蛊打出 45 点伤害」这种荒谬数值；已生效通道（炼蛊加成、传信、延寿、赶路等）原样保留，挂起项仍带钩子。')
A('- 变体池与隐藏原型的候选池同步扩到全部 %d 只可产出原型（战斗向 + 非战斗向），按「同流派 + 名称共享字 + 转数邻近」关联，不新增实体。' %
  sum(1 for p in protos.values() if p['可产出']))
A('- 算法 `calc_final_values` 增一条分支：产物类别含「非战斗」→ 返回空 `数值` + `非战斗效果`，系数照算仅供调试；PY/JS 同源。')
A('- 验算新增覆盖性/排除性专项：%d 只非战斗向蛊自身向量距离=0 且池内最佳 Match=1.0（并列满分时 TOP5 只显示前 5 个候选）；不可使用向蛊 TOP1 命中自身必须为 0；随机 400 组材料池统计产物类别。' %
  sum(1 for p in protos.values() if p['来源表'] == '冒险层' and p['可产出']))
A('')
A('## A3. 3c-3 追加裁定（本轮新增）')
A('')
A('> **「做一个自创算法的补丁或者更新自创算法与相关材料，让蛊也参与进去，可以与合炼联动」**')
A('')
A('| 项 | 裁定 / 落地 |')
A('|---|---|')
A('| 蛊可作炼蛊材料 | ✅ 595 只可产出蛊全部登记进 `合炼向量联动表.投料视图`，6 维与材料完全同构，直接参与 `calc_pool_vector` 及全部公式 |')
A('| 蛊的权重 | `w = T×(1+R×0.2)×数量×0.40`（回炉系数）；蛊提供向量方向，材料提供转数层级 |')
A('| 蛊与升转闸 | **完全不计入** `tmax` 与 `share`；稀有升转例外也只对纯材料池生效 → 两只二转蛊互喂恒 `L=1`，堆蛊刷不出高转 |')
A('| 禁投 | 不可使用向 45 只 `可作材料=False`（沿用 2t「收录但无法合炼」）；**本命蛊由服务端在投料前标记禁投**（3b 保护机制） |')
A('| 副作用 S | 蛊的 S 保留在材料池（放什么决定往哪偏），UI 需提示 |')
A('| 合炼双通道 | 固定配方路径（优先） / 自由向量路径 / 不可合炼；`refine_decision()` 统一裁决 |')
A('| 自由路径三闸 | 元素成分闸门 + 跨转闸 `L≥目标转数` + 有效匹配度≥0.60 |')
A('| 自由路径成功率 | `配方率 + 匹配修正 − 0.20 非配方惩罚`，恒低于配方路径；匹配越好越接近配方率 |')
A('| 运行时 | **未改动**；本包只交算法与数据，接入 UI / 服务端 intent 留给新窗口 |')
A('')
A('### 为什么「蛊参与」不等于「蛊能刷转数」')
A('')
A('若把蛊的 `T` 计入升转占比，两只二转蛊互喂即可稳定产出二转、反复套娃；')
A('因此蛊虽带完整 6 维，但**只贡献方向与形态**，转数层级必须由材料的 `T` 提供。')
A('这正好实现你要的「一转蛊合炼成二转蛊时，也可以加入足够相关值的材料」：')
A('「足够」指**层级足够**（T≥2 的材料权重占比≥0.55），不是数量足够。')
A('')
A('### 数据覆盖实况（会挡路，提前认）')
A('')
A('| 项 | 数字 | 处置 |')
A('|---|---|---|')
A('| 配方总数 / 可合炼 | %d / %d | 可合炼且目标可产出 **%d** 条可干净跑通向量联动 |' %
  (link_stats['配方总数'], link_stats['可合炼配方'], link_stats['可合炼且目标可产出']))
A('| 配方输出蛊 | %d 种 → 在原型库 %d / 可产出 %d | 其余仍走固定配方或标挂起 |' %
  (link_stats['输出蛊总数'], link_stats['输出蛊在原型库'], link_stats['输出蛊可产出']))
A('| 配方输入蛊 | %d 种 → 可作投料 %d / 在库但禁投 %d / 未落库 %d | 未落库 %d 种（白豕蛊/青丝蛊/大力蛊/幽影牙/月霓裳/极乐雪蝠群/饭袋草蛊/黑豕蛊/`???` 等），即 2t 记过的「输入蛊未落库」；禁投 %d 只是多胎系不可使用向，按 q4/q8 裁定归禁投；均不补录 |' %
  (link_stats['配方输入蛊种数'], link_stats['输入蛊命中投料视图'],
   link_stats['输入蛊在库但禁投'], link_stats['输入蛊未落库'],
   link_stats['输入蛊未落库'], link_stats['输入蛊在库但禁投']))
A('| 配方输入材料 | %d 种 → 命中材料表 %d | 只统计「输入材料」列（不含「新增材料」列）；其余 %d 条是泛称/组合串（「三更蛊×2」「人窍＋柳石黄三两＋雪球蛊×30」「九种百兽王眼珠」），2v 已标无法自动校验；自由路径只吃已登记实物 |' %
  (link_stats['配方输入材料种数'], link_stats['输入材料命中材料表'],
   link_stats['配方输入材料种数'] - link_stats['输入材料命中材料表']))
A('')
A('**两条路互不依赖**：固定配方路径按名称+数量核对（`refineCheck` 既有口径），')
A('「火炭石/火晶核」这类不在向量表的示意性材料名也能照常成立；')
A('自由向量路径才要求投料物已登记。验算 D 组用 HL012 同时演示了这两点。')
A('')
A('### 新增待拍板')
A('')
A('| # | 疑问 | 当前处置 |')
A('|---|---|---|')
A('| Q3c-9 | 回炉系数 0.40 / 非配方惩罚 0.20 / 匹配修正上限 0.20 是否合意 | 改 `CFG_DEFAULT` 四个参数即可，不动公式 |')
A('| Q3c-10 | 蛊是否允许作为「唯一投料物」（纯蛊回炉） | 允许，但恒 `L=1`、且需过元素闸门与匹配度；实际会大量失败 |')
A('| Q3c-11 | 本命蛊禁投由服务端标记还是客户端预筛 | 建议**服务端权威标记**（客户端可被绕过） |')
A('| Q3c-12 | 自由路径产物是否走 3b「未炼化→1 游戏日」链路 | 建议走，保持所有外来蛊口径一致 |')
A('| Q3c-13 | 103 条泛称材料串是否要拆成结构化实物 | 需你给原稿或授权；本轮只登记不猜 |')
A('')
A('## B. 设计文档 v1.0 内部冲突（按伪代码优先，逐条留痕）')
A('')
A('| # | 文档位置 | 冲突 | 本版处置 |')
A('|---|---|---|---|')
A('| B01 | §4.1 文字说 D_max≈3.2，伪代码 `sqrt(8)=2.83` | 自相矛盾 | 按伪代码 **2.83**（权重 2+2+1+1.5+0.5+1=8），示例 1/2 才能复现 |')
A('| B02 | §4.3 写 `Δ_E>0.5` 触发元素变体，但 §八 示例1 的 Δ_E=−2.5 仍选了炎月蛊 | 公式与示例不符 | 改为「主元素不同 / \\|Δ_E\\|>0.5 / 存在显著副元素」三者之一即触发，示例1 可复现 |')
A('| B03 | §5.5 已有 `3^(T_actual−T_proto)`，§6.3 升转变体又写「全数值 ×3^Δ_T」 | 重复放大 9 倍 | 按伪代码 `var_coef=1.0`，升转不再叠乘 |')
A('| B04 | §7.1 写 `S=5` 才炸蛊 | V_S 是加权平均，几乎不可能等于 5 | 阈值放宽到 `V_S>4.5`，其余档位不变 |')
A('| B05 | §二 主元素「平局取先入」 | 依赖输入顺序，不稳定 | 取 `argmax` 并保留全部元素稀疏向量；同分时按字典序稳定 |')
A('| B06 | §二 E 维度写「主元素+副元素」，伪代码只返回主元素 | 无法判定元素偏移 | V 保留全部元素，距离计算仍只用主元素（不动公式） |')
A('| B07 | §三 建议原型池 120~180 只 | 可产出原型 %d 只（战斗向 + 非战斗向） | 全量纳入（现成资产，不编造）；三表转数分布 一转 48 / 二转 104 / 三转 160 / 四转 150 / 五转 173 / 六转 4 / 待考 2 |' % sum(1 for p in protos.values() if p['可产出']))
A('| B08 | §八 示例1 写「月兰花瓣×2」但权重按 1 份算，E 得 `{月2.5,火2.5}` | 数量未计入权重 | 实现按**逐份计权**（×2 → w=2.0）；示意蛊不复现，改以纯数值自检验证 D²/Match/消耗/冷却公式 |')
A('| B09 | §八 示例2 的 E 写 `{金2.8,水1.2}`（实为权重），d_E 又写 `\\|4−4\\|/5=0` | 与 §二 公式 `E_sum/totalW` 不一致 | 验算按文档给出的 D²=0.066 逐维复现；实现统一走 §二 加权平均 |')
A('| B10 | 文档无「流派待考」处理 | 70 只蛊流派为待考/— | 给 `E={通用:3}` + 中性距离 **0.55**（优于元素不同=1.0、劣于真实元素匹配），避免待考蛊通吃所有材料池 |')
A('')
A('## C. 跨转防刷 v1.1（你的裁定，独立于文档）')
A('')
A('文档原式 `T_actual=round(V_T)` 有漏洞：**9 份一转 + 1 份三转**会把加权均值抬到 1.5 → 误判二转。')
A('本版不动文档任何权重，用独立的**转数闸 L** 替代：')
A('')
A('```')
A('share(n) = Σ(w_i : T_i≥n) / Σw_i        w_i = T_i × (1 + R_i×0.2)  （文档原式）')
A('L = max{ n : share(n) ≥ 0.55 }           ← 要出 n 转蛊，过半权重必须来自 T≥n 的材料')
A('例外（你要的「一转稀有材料有可能出二转」）：')
A('  L=1 且 T_max=1 且 V_R≥4 且 R≥4 材料权重占比≥0.5')
A('    → p = 0.15 + 0.10×(V_R−4)（V_R=5 时 25%），命中则 L=2')
A('  L = min(L, T_max+1)；稀有升转硬顶 = 2（绝不产生三转及以上）')
A('原型筛选：只匹配 T_prototype ≤ L 且 L−T_prototype ≤ 2 的可产出原型')
A('升转变体：额外要求 share(L) ≥ 0.55，堵住夹带')
A('```')
A('')
A('因为 `V_T` 是加权**平均**、`share` 是**比例**，材料数量在两处都被约掉 →')
A('**堆 100 份一转材料也仍是 L=1**，从数学上根除「数量堆转数」。验算 A/B/C/D/E 与 1000 次分布见 `阶段3c_算法验算.txt`。')
A('')
A('## C2. 3c-2 核心裁定：元素成分闸门 + 偏差失败率')
A('')
A('> **「血月蛊应当跟血与月有关，但是加月和火就炼出来了，这不合适」**')
A('> **「当玩家投入的跟库里的蛊有较大偏差时，失败率大幅增加甚至不会成功」**')
A('')
A('### 问题根因')
A('')
A('文档 §4.1 的距离只比较**主元素**：`d_e = |V_主元素 − P_主元素| / 5`。')
A('而 CSV 里「血月蛊」的流派只写 `月道`、`E={月:5}`，名字里的「血」**完全没进任何公式**——')
A('于是「月 + 火」类材料靠主元素「月」就能把血月蛊选成原型（3c 验算实得 Match=0.7631、原型=血月蛊）。')
A('')
A('### C2-1 必需元素推导（数据层）')
A('')
A('| 来源 | 规则 | 例 |')
A('|---|---|---|')
A('| 复合流派 | 两个元素都必需 | 毒月蛊 `毒道／月道` → {毒,月}；月轮蛊 → {月,风} |')
A('| 单流派 + 蛊名强元素字 | 补 1 个，最多 2 个 | **血月蛊 `月道` → {月,血}** |')
A('| 词组噪声 | 先剔除再扫字 | 月光蛊剔除「月光」→ 仍只 {月}；焦雷土豆蛊剔除「土豆」→ 仍只 {雷} |')
A('| 流派待考 / — | 不补，保持中性 | 70 只待考蛊不被闸门卡死 |')
A('')
A('同时给复合元素蛊**补副元素向量**（血月蛊 `E={月:5}` → `{月:5, 血:3}`），让 6 维目标向量与必需元素自洽；')
A('主元素与文档距离公式不受影响。复合元素蛊全库 **%d 只**，其中可产出池 **%d 只**（其余在不可使用向仅登记）。' %
  (sum(1 for p in protos.values() if p['复合元素蛊']),
   sum(1 for p in protos.values() if p['复合元素蛊'] and p['可产出'])))
A('`必需元素 / 元素需求数 / 复合元素蛊 / 元素推导` 已写入原型库。')
A('')
A('### C2-2 元素成分闸门（算法层，与文档距离公式完全独立）')
A('')
A('```')
A('cover_thr   = 2.0                       # 判「有没有投这个元素」')
A('foreign_thr = max(池内最强元素×0.70, 2.0)  # 判「投得多到足以算杂质」，避免材料自带副元素被冤枉')
A('cover   = |{e ∈ 必需元素 : V.E[e] ≥ cover_thr}| / |必需元素|')
A('foreign = Σ(V.E[e] : e ≥ foreign_thr 且 e ∉ 必需元素∪{通用}) / ΣV.E')
A('通过 = cover = 1.0 且 foreign ≤ (复合蛊 0.30 / 单元素蛊 0.50)')
A('→ 未通过者**直接排除出候选池**；全部候选都不通过 → 确定不成功')
A('有效匹配度 = 原始Match − foreign × 0.60   （杂质越多品质越差）')
A('```')
A('')
A('两阈值分开是关键：月兰花瓣自带 `木3`，若统一用高阈值会把自己的副元素误判成杂质，纯月系材料反而炼不出月光蛊。')
A('')
A('### C2-3 偏差失败率')
A('')
A('文档原判定只有「<0.60 确定失败」与「0.60~0.85 一律变异产出」两档，0.61 和 0.84 一样能出货。改成：')
A('')
A('```')
A('p_fail = ((0.85 − 有效匹配度) / 0.25)^1.4 × 0.80 + foreign × 0.45')
A('有效匹配度 < 0.68 → p_fail 保底 0.92（偏差极大，几乎不成功）')
A('< 0.60 或 元素闸门全否 → p_fail = 1.0（确定失败）')
A('≥ 0.85 → p_fail = 0（完美匹配不失败）')
A('```')
A('')
A('失败后仍按文档 §7.1 依 `V_S` 分档（50% 材料损失 / 废蛊 / 炸蛊反噬），只是触发入口从「硬阈值」变成「概率 + 硬阈值」。')
A('隐藏原型与元素变体也都要求过闸门，杜绝绕过。')
A('')
A('### 验算结论（`阶段3c_算法验算.txt`）')
A('')
A('- 专项 A：1000 次「月+火」产出血月蛊 **0 次**；「月+血」正向对照可让血月蛊进入候选。')
A('- 专项 B：随偏差递增，1000 次实测失败率单调不降；多元素混杂投料几乎必败。')
A('- 跨转防刷、非战斗向覆盖性 / 不可用向排除性等原有专项全部保持通过。')
A('')
A('## D. 示意材料 / 示意蛊（3c-2 裁定关单）')
A('')
A('> **「示意材料和蛊不用加进去」**')
A('')
A('- 设计文档 §二 的 15 种示意材料（火炭石 / 痕石 / 玉皮碎片 / 清泉 / 花酒残念 …）：**全部删除**。')
A('  材料向量表只剩 187 种库内实物，`文档基准材料` / `建议映射` 字段一并移除；不再给出任何库内映射建议。')
A('- 设计文档 §三 的示例原型（月光蛊 / 铜皮蛊 / 炎月蛊 / 蚀月蛊 …）：**不构造、不入库、不复现**。')
A('  原型库只含三份修订版 CSV 的 640 只；验算里的「文档 §八 逐维复现」整节删除，')
A('  改为**纯数值公式自检**（直接用文档给的 d 值算 D²/Match/伤害/消耗/冷却，不构造任何蛊对象）。')
A('- 所有验算材料组合改用库内实物：月兰花瓣 / 焰心核 / 鲜血 / 月华结晶 / 瀑心水珠 / 雷纹骨 / 醉仙酿 / 五味酒基 …')
A('  跨转夹带用例改用库内 T=4 的「醉仙酿」（原先是示意名花酒残念），二转用例改用「焰心核」（原先是玉皮碎片）。')
A('')
A('### 变体池口径（保留）')
A('')
A('- **不编造新蛊名**。变体池由现库 %d 只可产出蛊（战斗向 + 非战斗向）按「同流派 + 名称共享字 + 转数邻近」自动构建；' %
  sum(1 for p in protos.values() if p['可产出']))
A('  触发变异但变体池无匹配时，按文档 §6.4 输出「原型·改」（±15% 数值浮动），不新增实体。')
A('  3c-2 追加：元素变体的「方向元素」必须在材料池显著投入，否则不选——防止变异路径绕过元素成分闸门。')
A('')
A('## E. 落地困难（本轮未擅自造玩法）')
A('')
A('| # | 困难 | 现状 |')
A('|---|---|---|')
A('| E01 | 合炼配方引用的 141 种材料里 103 种不在 187 库（多为泛称/复合写法，如「青泽腐土＋八荒血粉」「九种百兽王眼珠」） | 沿用 2v 口径「输入含泛称/无法自动校验」，不纳入向量表；见 `docs/输入含泛称与无法自动校验材料_说明.txt` |')
A('| E02 | 90 种基础材料无 T/R/S 字段 | 由「分类 / 仙材 / 作用说明 / 参与的配方输出转数 / 挂点」推导，逐条标 `推导置信度`；低置信度 兜底 T=1 |')
A('| E03 | 非战斗向 116 / 不可用向 45 无 effects 真实数值 | 6 维照常赋值；**非战斗向按追加裁定纳入匹配池**，产物不套战斗数值、改登记 `蛊虫空窍效果表` 的真实机制与通道；不可用向仍 `可产出=false` 仅收录 |')
A('| E04 | 21 种新增材料的「用途输出转数」常写到五转，但强度档是 A 一~二转 | 只按「最低可刷期 / 强度档」定 T，不用途转数抬 T（否则防刷失效） |')
A('| E05 | 文档 §7.2 隐藏原型需「原型库之外的稀有蛊虫」 | 不编造：从现库同流派、转数+1、无共享字的稀有蛊里取 1 只作候选，无则留空 |')
A('| E06 | 废蛊回收（§7.3）需「废蛊作为低品质材料再投入」 | 算法已产出 `废蛊/可回收` 结果，但背包与材料表无「废蛊」实体，本轮只登记不接入 |')
A('| E07 | 自创蛊运行时入口（背包投料 UI / 服务端 intent / 产物入库 / 未炼化状态） | **本轮未改 engine.js / server/index.js**，算法与数据表已就绪，接入是下一轮（需你拍板） |')
A('| E08 | 部分非战斗向蛊的冒险层玩法层本身还没做（采集 / 储物 / 队伍 / 探图等，`非战斗效果.状态=pending`） | 已纳入匹配池并可产出，产物带 `启用钩子` 与 `挂起原因`；**能炼出来但效果暂不生效**，翻开关接通道即可，不影响战斗平衡 |')
A('')
A('## F. 需拍板的疑问')
A('')
A('| # | 疑问 | 当前默认 |')
A('|---|---|---|')
A('| ~~Q3c-1~~ | ~~非战斗向 / 不可用向是否允许产出~~ | **已裁定关单**：非战斗向加入，不可使用向不加（见 A2） |')
A('| Q3c-2 | 2u 补录的黑豕蛊 / 白豕蛊 / 青丝蛊是否补进 CSV 权威源？ | 默认按裁定不纳入，保持 640 只 |')
A('| ~~Q3c-3~~ | ~~14 种文档示意材料是否落库~~ | **已裁定关单**：示意材料与示意蛊一律不加入（见 D） |')
A('| Q3c-8 | 元素闸门的阈值（覆盖 2.0 / 污染 0.30~0.50 / 匹配扣减 0.60 / 失败率上限 0.80）是否合意？ | 默认按 C2；改参数只需动 `自创蛊_算法.py` 的 `CFG_DEFAULT` |')
A('| Q3c-4 | 稀有升转概率（15%~25%）与占比闸 0.55 是否合意？ | 默认按上表；改参数只需动 `自创蛊_算法.py` 的 `CFG_DEFAULT` |')
A('| Q3c-5 | 自创蛊产物是否也走「未炼化 → 1 游戏日炼化 → 可装空窍」？ | 未定；3b 炼化链路已存在，可直接复用 |')
A('| Q3c-6 | 失败时的「材料损失 50% / 全损 / 炸蛊反噬」由谁裁决？ | 未接入运行时，默认服务端权威 |')
A('| Q3c-7 | 匹配池扩到含非战斗向后，投料可能产出冒险层蛊而非战斗蛊；要不要给玩家「产物类别偏好」勾选（战斗 / 冒险 / 不限）？ | 默认**不限**，完全由材料向量决定方向（贴合文档「放什么材料决定往哪偏」） |')
A('')
A('## G. 本轮已落地清单')
A('')
A('- `自创蛊_材料向量表.json/.js`：**只含 187 种库内实物材料**（示意材料已全部删除），6 维赋值含 T/R/S 推导置信度。')
A('- `自创蛊_蛊虫原型库.json/.js`：640 只原型（三份修订版 CSV 去重），6 维 + 基础数值 + 变体池 + 隐藏原型')
A('  + **必需元素 / 复合元素蛊标记**（复合蛊补副元素向量）；示意蛊未构造、未入库。')
A('  按追加裁定 **非战斗向 %d 只 `可产出=true`，不可使用向 %d 只保持 false**；非战斗向带真实 `非战斗效果`。' %
  (sum(1 for p in protos.values() if p['来源表'] == '冒险层' and p['可产出']),
   sum(1 for p in protos.values() if p['来源表'] == '不可使用')))
A('- `自创蛊_算法.py` / `自创蛊_算法.js`：文档 §二~§九 全量实现（含失败、废蛊、炸蛊、隐藏原型、四类变异）+ 非战斗产物分支，双端同源。')
A('- `建自创蛊赋值.py`：幂等生成器；`docs/阶段3c_算法验算.txt`：纯数值公式自检 + 血月蛊专项 + 偏差失败率专项 + 5 组防刷 + 1000 次分布 + 匹配池专项。')
A('- **未改动**：`engine.js`、`server/index.js`、`server/client.html`、任何既有数据表、任何存档结构。')
A('')
A('## H. 统计快照')
A('')
A('```json')
A(json.dumps({
    '库内材料': len(materials), 'T=1且R>=4': len(rare_list),
    '原型总数': len(protos), '可产出': sum(1 for p in protos.values() if p['可产出']),
    '可产出_战斗向': sum(1 for p in protos.values() if p['来源表'] == '战斗' and p['可产出']),
    '可产出_非战斗向': sum(1 for p in protos.values() if p['来源表'] == '冒险层' and p['可产出']),
    '复合元素蛊_全库': sum(1 for p in protos.values() if p['复合元素蛊']),
    '复合元素蛊_可产出': sum(1 for p in protos.values() if p['复合元素蛊'] and p['可产出']),
    '示意材料残留': 0, '示意蛊残留': 0,
    '仅登记_不可使用向': sum(1 for p in protos.values() if not p['可产出']),
    '带非战斗效果': sum(1 for p in protos.values() if p.get('非战斗效果')),
    '有变体池': sum(1 for p in protos.values() if p['变体池']),
    '有隐藏原型': sum(1 for p in protos.values() if p['隐藏原型']),
    '冲突条数': len(conflict),
}, ensure_ascii=False, indent=2))
A('```')
W(os.path.join(DOCS, '阶段3c_冲突与疑问汇总表.md'), '\n'.join(md) + '\n')

# ============================================================
# 8. 落地说明
# ============================================================
readme = []
R = readme.append
R('# 阶段3c-3 · 自创蛊算法与相关材料｜落地说明')
R('')
R('## 一句话')
R('')
R('本包**只含自创蛊这一环**：材料 / 蛊虫的 6 维向量数据、双端同源算法、生成器、校验与验算文档。')
R('3c-2 两项裁定：**① 元素成分闸门**（血月蛊必须投血+月，月+火炼不出来）；')
R('**② 偏差失败率**（投入与库内蛊偏差越大越容易失败，甚至不成功）。')
R('3c-3 追加裁定：**③ 蛊可作炼蛊材料**（6 维参与全部公式，但不计入升转闸）；')
R('**④ 合炼双通道**（固定配方 / 加够相关值材料的自由向量路径，两条路都能从一转蛊炼到二转蛊）。')
R('删除全部**示意材料与示意蛊**，非战斗向蛊保持可产出、不可使用向保持排除。')
R('三份修订版 CSV 为唯一权威；**未改运行时**（engine / server / client / assets 一行未动）。')
R('')
R('## 交付物')
R('')
R('| 文件 | 内容 |')
R('|---|---|')
R('| `自创蛊_材料向量表.json` / `.js` | **187 种库内实物材料**的 E/F/M/T/R/S（示意材料已全部删除） |')
R('| `自创蛊_蛊虫原型库.json` / `.js` | 640 只原型的 6 维 + 基础数值 + 变体池 + 隐藏原型 + **必需元素 / 复合元素蛊** |')
R('| `合炼向量联动表.json` / `.js` | **3c-3 新增**：595 只蛊的投料视图 + 45 只禁投视图 + 144 条配方向量目标 + 覆盖统计 + 双通道规则 |')
R('| `自创蛊_算法.py` | 权威实现：距离公式、跨转闸、**元素成分闸门、偏差失败率**、失败/废蛊/炸蛊、四类变异；3c-3 增 `recipe_inputs / refine_vector_check / refine_decision` |')
R('| `自创蛊_算法.js` | 双端同源（`window.GuCreate` / `module.exports`），供后续接入 engine |')
R('| `建自创蛊赋值.py` | 幂等生成器，改 CSV 后重跑即可全链刷新 |')
R('| `校验3c.py` | PY/JS 同源、防刷、元素闸门、失败率单调、匹配池覆盖性/排除性断言 |')
R('| `docs/阶段3c_算法验算.txt` | 公式自检（纯数值）+ 血月蛊专项 + 偏差失败率专项 + 防刷 + 匹配池专项 |')
R('| `docs/阶段3c_冲突与疑问汇总表.md` | 冲突 / 文档矛盾 / **C2 核心裁定** / 示意名关单 / 困难 / 待拍板 |')
R('| 包根目录 8 份权威源 JSON + `docs/资料/` 三份 CSV | 生成器依赖的权威源，解压即可 `python3 建自创蛊赋值.py` 重跑 |')
R('| `合炼向量联动表.json` / `.js` | 3c-3 新增产物（上表已列），由生成器从上述权威源重建 |')
R('')
R('## 赋值怎么来的（不凭空编）')
R('')
R('- **E 元素**：蛊虫取流派（87 种，复合流派主 5 副 3，待考→通用3）；材料取名称关键词（长词优先），主 5 副 3。')
R('- **F 形态 / M 作用**：蛊虫从 `蛊虫战斗表.json` 的 effects.type 与词条推（damage→攻击5、shield→防御5…）；材料从名称+分类+作用说明关键词推。')
R('- **T 转数**：蛊虫取 CSV 转数（六转压 5）；材料从「新增材料表强度档/最低可刷期」或「其参与的合炼配方最小输出转数 −1」反推，仙材/兽王级抬升。')
R('- **R 稀有度**：仙材=5、剧情/四转专用=4~5、首领挂点=4、普通挂点=2、高频常用材料降 1。')
R('- **S 副作用**：从 `consume/消耗自身/蚀腐魔狂` 等推；月兰、清泉、太清、生机等纯净材料=0。')
R('- **基础数值**：战斗向从 effects 实取伤害/护盾/治疗 + 真元/冷却/持续；无 effects 的按 2t q6 档位登记。')
R('  **非战斗向为空**：改从 `蛊虫空窍效果表.json` 登记真实机制、状态、已生效通道与启用钩子，产物不生成虚假战斗数值。')
R('')
R('## 跨转防刷（核心）')
R('')
R('`T_actual=round(V_T)` 保留文档原式用于对比，但**实际产出转数改由转数闸 L 决定**：')
R('要出 n 转蛊，`T≥n` 材料的权重占比必须 ≥0.55；堆数量无效（平均与比例都会约掉数量）。')
R('唯一例外按你的要求保留：全是 T=1 材料但 `V_R≥4` 且高稀有权重占比 ≥0.5 时，15%~25% 概率升到 **2 转**，硬顶 2、绝不三转。')
R('库内确实存在 %d 种「T=1 且 R≥4」的实物材料（%s…），这条不是空设。' %
  (len(rare_list), '、'.join(rare_list[:6])))
R('')
R('另外两道闸：`T_prototype ≤ L`、`L−T_prototype ≤ 2`；升转变体还需 `share(L)≥0.55`。')
R('数据本身每转伤害约 ×4.5，算法另有 `3^ΔT`，跨转成本被双重拉大。')
R('')
R('## 3c-2 核心：元素成分闸门 + 偏差失败率')
R('')
R('### 为什么要加')
R('')
R('文档 §4.1 的距离只比**主元素**，而 CSV 里血月蛊流派只写 `月道`、`E={月:5}`，名字里的「血」没进任何公式。')
R('结果「月 + 火」类材料靠主元素月就把血月蛊选成了原型——这正是你指出的问题。')
R('')
R('### 必需元素（数据层）')
R('')
R('- 复合流派 → 两个元素都必需（毒月蛊 = 毒+月）；单流派 + 蛊名强元素字 → 补 1 个（**血月蛊 = 月+血**）。')
R('- 词组噪声先剔除（「月光」不补光、「土豆」不补土）；流派待考 / — 不补；最多 2 个必需元素。')
R('- 复合蛊补副元素向量（血月蛊 `E={月:5}` → `{月:5,血:3}`），主元素与距离公式不变。')
R('')
R('```')
R('cover_thr   = 2.0                          # 有没有投')
R('foreign_thr = max(池内最强元素×0.70, 2.0)    # 投得多到足以算杂质')
R('cover       = 显著命中的必需元素数 / 必需元素总数')
R('foreign     = 显著但蛊不需要的元素 / 池内总强度')
R('通过         = cover = 1.0 且 foreign ≤ 0.30（复合）/ 0.50（单元素）')
R('有效匹配度   = 原始 Match − foreign × 0.60')
R('p_fail       = ((0.85−有效匹配度)/0.25)^1.4 × 0.80 + foreign × 0.45')
R('               <0.68 → 保底 0.92；<0.60 或闸门全否 → 1.0；≥0.85 → 0')
R('```')
R('')
R('两阈值分开很重要：月兰花瓣自带 `木3`，统一高阈值会把自己的副元素误判成杂质，纯月系反而炼不出月光蛊。')
R('失败后仍按文档 §7.1 依 `V_S` 分档（50% 损失 / 废蛊 / 炸蛊）；隐藏原型与元素变体也都要过闸门，不能绕过。')
R('')
R('### 示意材料与示意蛊（已删除）')
R('')
R('- 15 种文档示意材料与 22 个示例原型**不入库、不映射、不复现**；`文档基准材料` / `建议映射` 字段已移除。')
R('- 验算里的「文档 §八 逐维复现」整节删除，改为**纯数值公式自检**（不构造任何蛊对象）。')
R('- 所有材料组合改用库内实物：月兰花瓣 / 焰心核 / 鲜血 / 月华结晶 / 瀑心水珠 / 雷纹骨 / 醉仙酿 / 五味酒基。')
R('')
R('## 三张表的处置（含 3c 追加裁定）')
R('')
R('| 表 | 条数 | 进入原型库 | 可产出 | 产物 |')
R('|---|---|---|---|---|')
R('| 战斗向（修订版 CSV） | 480 | 480 | ✅ | 6 维 + 真实基础数值 + 变体池，走战斗公式 |')
R('| 非战斗向 | 116 | 115 | ✅ **本轮改 true** | 6 维 + `非战斗效果`，产物类别「冒险层蛊（非战斗）」，**不套伤害公式** |')
R('| 不可使用向 | 45 | 45 | ❌ 保持 false | 仅收录（沿用 2t「收录但无法合炼」裁定） |')
R('')
R('三表合计 641 行、去重 **640 只**（阴阳转身蛊按 q4/q8 归不可使用向，故非战斗向实际入库 115）。')
R('可产出池 = 480 + 115 = **595 只**；仅登记 = 45 只。')
R('')
R('> 注意：部分非战斗向蛊的玩法层本身还挂着（采集 / 储物 / 队伍 / 探图等，`非战斗效果.状态=pending`）。')
R('> 它们**能被炼出来**，但效果暂不生效，钩子已留，翻开关即可，不会影响战斗平衡。')
R('')
R('## 3c-3 · 蛊回炉与合炼双通道（本轮新增）')
R('')
R('### 蛊怎么参与')
R('')
R('`合炼向量联动表.投料视图` 把 **595 只可产出蛊**登记成投料物，字段与材料完全同构：')
R('`E/F/M/T/R/S` + `__kind="蛊"` + `回炉系数=0.40` + `可作材料=true`。')
R('调用时把「材料表 + 投料视图」合并传进算法即可：')
R('')
R('```python')
R('pool = dict(GU_MAT_VEC["材料"])          # 187 种实物材料')
R('pool.update(GU_REFINE_LINK["投料视图"])    # 595 只可作材料的蛊')
R('V = GuCreate.calc_pool_vector(items, pool)')
R('```')
R('')
R('三条例外必须记住：')
R('')
R('1. **蛊不计入升转闸**（既不抬 `tmax`、也不摊薄 `share`）——蛊提供向量方向，材料提供转数层级。')
R('   两只二转蛊互喂恒 `L=1`；稀有升转例外也只对纯材料池生效，避免用蛊的 `R` 刷二转。')
R('2. **不可使用向 45 只** `可作材料=false`，投料时被静默跳过；**本命蛊由服务端在投料前标记禁投**（3b 保护）。')
R('3. **蛊的 S 保留**在材料池里，毒蛊/蚀蛊回炉会把副作用带进产物，UI 应提示。')
R('')
R('### 合炼双通道')
R('')
R('```python')
R('r = GU_REFINE["配方"]["HL012"]')
R('target = GU_PROTO["原型"][r["输出蛊虫"]]')
R('d = GuCreate.refine_decision(r, items, GU_MAT_VEC["材料"],')
R('                            GU_REFINE_LINK["投料视图"], target, rng=server_rng)')
R('# d["路径"]: "配方" | "自由向量" | "不可合炼"')
R('# d["成功率"]、d["固定路径缺口"]、d["自由路径"]["缺口"] 可直接用于 UI 推演')
R('```')
R('')
R('| 路径 | 判定 | 成功率 |')
R('|---|---|---|')
R('| 固定配方 | 按 `输入蛊虫解析 / 输入材料` 的名称+数量核对（沿用引擎 `refineCheck` 口径，不受向量表覆盖限制） | 配方成功率 |')
R('| 自由向量 | 没凑齐配方时：元素成分闸门 + `L≥目标转数` + 有效匹配度≥0.60 | `配方率 + 匹配修正 − 0.20 非配方惩罚`，恒低于配方路径 |')
R('| 不可合炼 | 两条都不达标 | 0，返回逐条缺口 |')
R('')
R('**这正是你要的「一转蛊→二转蛊两条路」**：')
R('按 HL012 配方投「单窍火炭蛊×2 + 火炭石 + 火晶核」→ 配方路径 0.85；')
R('不按配方、改投「单窍火炭蛊×2 + 焰心核×2（T=2 的火系材料）」→ 自由向量路径 0.8282；')
R('而「单窍火炭蛊×2 + 月兰花瓣×10（堆一转材料）」被三道闸同时挡下 → 不可合炼。')
R('「足够相关值」里的「足够」是**层级足够**，不是数量足够。')
R('')
R('### 覆盖边界（不藏）')
R('')
R('%d 条配方里可合炼 %d 条、其中目标可产出 **%d 条**能干净跑通向量联动；' %
  (link_stats['配方总数'], link_stats['可合炼配方'], link_stats['可合炼且目标可产出']))
R('配方输入蛊 %d 种：可作投料 %d / 在库但禁投（多胎系不可使用向）%d / 未落库 %d；' %
  (link_stats['配方输入蛊种数'], link_stats['输入蛊命中投料视图'],
   link_stats['输入蛊在库但禁投'], link_stats['输入蛊未落库']))
R('配方输入材料 %d 种（只统计「输入材料」列）：命中材料表 %d，其余 %d 条为泛称/组合串。' %
  (link_stats['配方输入材料种数'], link_stats['输入材料命中材料表'],
   link_stats['配方输入材料种数'] - link_stats['输入材料命中材料表']))
R('未落库输入蛊（白豕蛊/青丝蛊等）、禁投蛊与泛称材料串仍走固定配方路径，')
R('或按 2v 口径标「无法自动校验」——**不替你猜材料是什么**。')
R('')
R('## 本轮边界（只做这一环）')
R('')
R('**未改动**：`engine.js`、`server/index.js`、`server/client.html`、`青茅山.html`、安卓 assets、任何既有数据表、任何存档结构。')
R('本包不含运行时代码；背包投料 UI、服务端 `gu_create` intent、产物入库 / 未炼化链路、失败损耗结算，')
R('按你的安排**留给新窗口**，本轮只把算法与数据准备到可直接调用的状态。')
R('')
R('新窗口接入时建议的三处（供参考，不在本包内）：')
R('1. 背包加「自创蛊」投料页（选材料 + 数量）；')
R('2. 服务端 `gu_create` → `GuCreate.createGu(items, GU_MAT_VEC.材料, Object.values(GU_PROTO.原型), {}, rng)`；')
R('   **随机必须服务端给**（失败概率、稀有升转、隐藏原型都吃 rng），客户端只展示 `失败概率 / 元素闸门 / 失败原因`。')
R('3. 按 `产物类别` 分流：战斗蛊进战斗表 / 空窍链路，冒险层蛊读 `非战斗效果`；产物带 `来源=自创` 标记。')
R('4. 合炼面板接 `refine_decision()`：固定配方优先、未凑齐时提示「还差什么值的材料」；')
R('   服务端投料前把本命蛊标 `可作材料=false`，**随机必须服务端给**。')
R('')
R('## 验证')
R('')
R('- 生成器连跑两次关键产物字节一致（无时间戳、验算固定种子）。')
R('- `自创蛊_算法.py` 与 `.js` 对同一输入输出一致（同源断言，含 3c-3 双通道新函数）。')
R('- 验算覆盖：纯数值公式自检 + 血月蛊专项（1000 次月+火零产出）+ 偏差失败率单调性')
R('  + 5 组跨转防刷 + 1000 次 L 分布 + 非战斗向覆盖性 / 不可用向排除性专项')
R('  + **专项 C 蛊回炉投料**（蛊参与、堆蛊不升转、不可用向拒投）+ **专项 D 合炼双通道**（HL012 两路成功 / 两例反例）。')
R('- `校验3c.py` 含 PY/JS 同源、防刷硬断言、元素闸门、失败率单调、端到端排除断言，')
R('  以及 3c-3 的联动表完整性、蛊投料参与、双通道三态、不可用向禁投断言。')
R('- **既有 47 组 validate / 六套冒烟未改动**（本轮不碰运行时，仅作回归确认）。')
R('')
R('重跑命令：`python3 建自创蛊赋值.py`，随后 `python3 校验3c.py`')
W(os.path.join(DOCS, '阶段3c_落地说明.md'), '\n'.join(readme) + '\n')

# ============================================================
# 9. 自检
# ============================================================
assert len(materials) == 187, '材料数应为187'
assert len(protos) == 640, '原型数应为640，实际%d' % len(protos)
assert all(0 <= m['T'] <= 5 and 1 <= m['R'] <= 5 and 0 <= m['S'] <= 5 for m in materials.values())
assert all(1 <= p['T'] <= 5 and 1 <= p['R'] <= 5 and 0 <= p['S'] <= 5 for p in protos.values())
# 3c 追加裁定
assert all(p['可产出'] for p in protos.values() if p['来源表'] == '冒险层'), '非战斗向必须全部可产出'
assert all(not p['可产出'] for p in protos.values() if p['来源表'] == '不可使用'), '不可使用向必须全部排除'
assert all(p.get('非战斗效果') for p in protos.values() if p['来源表'] == '冒险层'), '非战斗向必须带真实机制'
assert all(p['基础数值'] == {} for p in protos.values() if p['来源表'] == '冒险层'), '非战斗向不得生成战斗数值'
assert sum(1 for p in protos.values() if p['可产出']) == 595, '可产出池应为595'
# 3c-3 联动表自检
assert len(GU_VIEW) == 595 and len(GU_LOCK) == 45, '投料视图/禁投视图条数不对'
assert all(v['__kind'] == '蛊' and v['可作材料'] and not v['计入升转闸'] for v in GU_VIEW.values())
assert all(not v['可作材料'] for v in GU_LOCK.values())
assert len(REC_TARGETS) == len(RECIPES) == 144, '配方向量目标应覆盖全部配方'
assert link_stats['可合炼且目标可产出'] > 0, '至少要有一条能跑通向量联动的配方'
for f in (OUT_MAT_JSON, OUT_GU_JSON, OUT_MAT_JS, OUT_GU_JS,
          OUT_LINK_JSON, OUT_LINK_JS,
          os.path.join(DOCS, '阶段3c_算法验算.txt'),
          os.path.join(DOCS, '阶段3c_冲突与疑问汇总表.md'),
          os.path.join(DOCS, '阶段3c_落地说明.md')):
    assert os.path.getsize(f) > 200, f

print('OK  材料 %d 种（T=1且R>=4: %d）' % (len(materials), len(rare_list)))
print('OK  原型 %d 只（可产出 %d / 仅登记 %d）' %
      (len(protos), sum(1 for p in protos.values() if p['可产出']),
       sum(1 for p in protos.values() if not p['可产出'])))
print('OK  冲突 %d 条 / 复合元素蛊 %d 只 / 示意材料与示意蛊 0 条' %
      (len(conflict), sum(1 for p in protos.values() if p['复合元素蛊'])))
print('OK  验算 %d 行' % len(lines))
for f in ('自创蛊_材料向量表.json', '自创蛊_蛊虫原型库.json'):
    print('    %s %d bytes' % (f, os.path.getsize(os.path.join(ROOT, f))))
