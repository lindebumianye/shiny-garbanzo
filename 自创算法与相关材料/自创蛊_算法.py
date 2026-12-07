#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""蛊仙传 · 自创蛊算法（权威实现，阶段3c）
基准：《蛊虫自创系统 · 设计文档 v1.0》；跨转部分按用户裁定做「防刷修订 v1.1」。
本文件由 建自创蛊赋值.py 同源生成/校验，勿手改；另有 自创蛊_算法.js 供双端使用。
"""
import math
import random

VERSION = '3c-3'
ALGO_VERSION = 'v1.0 + 跨转防刷v1.1 + 元素成分闸门/偏差失败率v1.2 + 蛊回炉/合炼联动v1.3'

# ---- 文档 §4.1 权重（保持原值，不做改动；跨转防刷靠独立转数闸实现） ----
W = {'E': 2.0, 'F': 2.0, 'M': 1.0, 'T': 1.5, 'R': 0.5, 'S': 1.0}
D_MAX = math.sqrt(sum(W.values()))          # = sqrt(8) ≈ 2.8284（按文档伪代码）
MATCH_PERFECT = 0.85
MATCH_VARIANT = 0.60

# ---- 跨转防刷 v1.1 参数 ----
TAU_SHARE = 0.55        # 产出 n 转：T>=n 材料的权重占比须 >= 0.55
RARE_T_V = 4.0          # 稀有一转升转：材料池 V_R 下限
RARE_T_SHARE = 0.50     # 稀有一转升转：R>=4 材料权重占比下限
RARE_T_BASE_P = 0.15    # 稀有一转升转基础概率
RARE_T_P_PER_R = 0.10   # 每 +1 V_R 追加概率（V_R=5 → 0.25）
RARE_T_HARD_CAP = 2     # 稀有升转硬顶：只能到二转，绝不产生三转及以上
MAX_PROTO_GAP = 2       # 允许 L - proto.T 的最大差（防 3^4 数值爆炸）
NEUTRAL_ELEM_D = 0.55   # 原型流派「待考/—」时的中性元素距离：优于「元素不同=1.0」，但劣于真实元素匹配，避免通吃
BLAST_S = 4.5           # 文档 §7.1 写 S=5 才炸蛊，V_S 为加权平均几乎达不到，放宽到此阈值

# ---- 3c-2：元素成分闸门（用户裁定「血月蛊应跟血与月有关，月+火不该炼出来」） ----
# 文档 §4.1 只比较「主元素」，复合元素蛊（血月蛊/毒月蛊/冰血蛊…）会被单元素材料池骗过。
# 本层与文档距离公式完全独立：必需元素覆盖率 + 无关元素污染度，作为候选硬过滤 + 匹配度惩罚。
ELEM_MIN_FLOOR = 2.0       # 「显著投入」的绝对下限
ELEM_MIN_RATIO = 0.70      # 「显著投入」= max(池内最强元素×0.70, 2.0)，避免材料自带副元素被误判为杂质
MAIN_ELEM_MIN = 2.0        # 池内最强元素低于此值 = 投料过度分散、无主导元素 → 确定不成功
COVER_MIN = 1.0            # 必需元素必须全部显著命中
FOREIGN_MAX_COMPOUND = 0.30  # 复合元素蛊允许的最大无关元素占比
FOREIGN_MAX_SINGLE = 0.50   # 单元素蛊允许的最大无关元素占比
FOREIGN_MATCH_PENALTY = 0.60 # 无关元素对有效匹配度的扣减系数
FOREIGN_FAIL_BONUS = 0.45    # 无关元素对失败概率的追加系数

# ---- 3c-2：偏差失败率（用户裁定「偏差较大时失败率大幅增加甚至不会成功」） ----
FAIL_MAX = 0.80            # 落在 0.60 附近时的基础失败率上限
FAIL_CURVE = 1.4           # 曲线陡度：>1 表示越接近下限失败率涨得越快
HARD_DEVIATION_MATCH = 0.68  # 低于此有效匹配度视为「投入与库内蛊偏差极大」
HARD_DEVIATION_P = 0.92      # 偏差极大时的保底失败率（仍留极小成可能）

# ---- 3c-3：蛊作为炼蛊材料（回炉）+ 合炼双通道联动 ----
# 用户裁定：「让蛊也参与进去，可以与合炼联动」。
# 设计口子：蛊提供向量方向（E/F/M/S），材料提供转数层级（T）；
# 因此蛊的权重打折、且完全不计入升转闸，避免「两只二转蛊互喂刷出三转」。
RECYCLE_W = 0.40            # 蛊回炉系数：单份权重 = T×(1+R×0.2)×RECYCLE_W
REFINE_BONUS_SCALE = 0.60   # 有效匹配度 → 合炼成功率修正：(eff − 0.60) × 0.60
REFINE_BONUS_CAP = 0.20     # 修正上限
REFINE_BONUS_FLOOR = -0.20  # 修正下限
REFINE_FREE_PENALTY = 0.20  # 未按固定配方的额外风险：自由路径成功率 = 配方率 + 修正 − 惩罚
REFINE_RATE_FLOOR = 0.05    # 自由路径成功率下限（配方成功率 + 修正 − 惩罚后）

CFG_DEFAULT = {
    'tauShare': TAU_SHARE, 'rareV_R': RARE_T_V, 'rareShare': RARE_T_SHARE,
    'rareBaseP': RARE_T_BASE_P, 'rarePPerR': RARE_T_P_PER_R,
    'rareHardCap': RARE_T_HARD_CAP, 'maxProtoGap': MAX_PROTO_GAP,
    'matchPerfect': MATCH_PERFECT, 'matchVariant': MATCH_VARIANT,
    'elemMinFloor': ELEM_MIN_FLOOR, 'elemMinRatio': ELEM_MIN_RATIO,
    'mainElemMin': MAIN_ELEM_MIN,
    'coverMin': COVER_MIN, 'foreignMaxCompound': FOREIGN_MAX_COMPOUND,
    'foreignMaxSingle': FOREIGN_MAX_SINGLE, 'foreignMatchPenalty': FOREIGN_MATCH_PENALTY,
    'foreignFailBonus': FOREIGN_FAIL_BONUS,
    'failMax': FAIL_MAX, 'failCurve': FAIL_CURVE,
    'hardDeviationMatch': HARD_DEVIATION_MATCH, 'hardDeviationP': HARD_DEVIATION_P,
    'recycleW': RECYCLE_W, 'refineBonusScale': REFINE_BONUS_SCALE,
    'refineBonusCap': REFINE_BONUS_CAP, 'refineBonusFloor': REFINE_BONUS_FLOOR,
    'refineFreePenalty': REFINE_FREE_PENALTY,
    'refineRateFloor': REFINE_RATE_FLOOR,
}


def material_weight(m):
    """文档 §二：w_i = T_i × (1 + R_i × 0.2)"""
    return m['T'] * (1.0 + m['R'] * 0.2)


def calc_pool_vector(items, mats, cfg=None):
    """items: [{'名称':名,'数量':n}] → 材料池总向量 V（文档 §二 + 伪代码 calc_pool_vector）
    V['E'] 保留全部元素稀疏向量（文档只留主元素，这里额外保留以便判定元素偏移/变体方向）。

    3c-3：`mats` 可以是「187 材料 + 蛊投料视图」的合并字典。条目若带
    `__kind='蛊'` → 权重乘 `recycleW`、`计入升转闸=False`；`可作材料=False` 一律跳过
    （不可使用向蛊 / 服务端标记的本命蛊）。蛊的 6 维与材料完全同构，故直接参与所有公式。
    """
    c = dict(CFG_DEFAULT); c.update(cfg or {})
    total_w = 0.0
    E_sum, F_sum, M_sum, T_sum, R_sum, S_sum = {}, 0.0, 0.0, 0.0, 0.0, 0.0
    used = []
    for it in items:
        name = it.get('名称') or it.get('name')
        qty = int(it.get('数量') or it.get('qty') or 1)
        m = mats.get(name)
        if not m or qty <= 0 or m.get('可作材料') is False:
            continue
        kind = m.get('__kind') or '材料'
        # 数量按「每份」计入：w 是单份权重，qty 份即 qty 个相同投料物
        w = material_weight(m) * qty * (c['recycleW'] if kind == '蛊' else 1.0)
        total_w += w
        for el, val in (m.get('E') or {}).items():
            E_sum[el] = E_sum.get(el, 0.0) + float(val) * w
        F_sum += float(m['F']) * w
        M_sum += float(m['M']) * w
        T_sum += float(m['T']) * w
        R_sum += float(m['R']) * w
        S_sum += float(m['S']) * w
        used.append({'名称': name, '数量': qty, 'T': m['T'], 'R': m['R'],
                     'w': w, 'kind': kind, '计入闸': kind != '蛊'})
    if total_w <= 0:
        return None
    E = {k: round(v / total_w, 4) for k, v in E_sum.items()}
    main = max(E, key=E.get) if E else '通用'
    return {
        'E': E, '主元素': main, '主元素值': E.get(main, 0.0),
        'F': round(F_sum / total_w, 4), 'M': round(M_sum / total_w, 4),
        'T': round(T_sum / total_w, 4), 'R': round(R_sum / total_w, 4),
        'S': round(S_sum / total_w, 4),
        'totalW': round(total_w, 4), 'used': used,
    }


def effective_turn(V, cfg=None, rng=None):
    """【跨转防刷 v1.1 · 核心】产出转数 L。
    文档原式 T_actual=round(V_T) 有漏洞：少量高转材料夹带大量一转材料会把均值抬上去。
    本函数用「高转权重占比闸」替代；并保留用户要求的「一转稀有材料可小概率出二转」例外。
    """
    c = dict(CFG_DEFAULT); c.update(cfg or {})
    rng = rng or random.Random(0)
    used, total_w = V['used'], V['totalW']
    # 3c-3：蛊提供向量方向、材料提供转数层级。蛊完全不参与升转闸（不抬 tmax、不摊薄 share）。
    gate_used = [x for x in used if x.get('计入闸', True)]
    gate_w = sum(x['w'] for x in gate_used)
    tmax = max((x['T'] for x in gate_used), default=1)

    def share(n):
        if gate_w <= 0:
            return 0.0
        return sum(x['w'] for x in gate_used if x['T'] >= n) / gate_w

    # 基础 L：满足占比闸的最高转数（L>=1 恒成立；share(1) 在纯材料池恒为 1）
    L = 1
    for n in range(2, 6):
        if share(n) >= c['tauShare']:
            L = n
    rare_triggered = False
    rare_p = 0.0
    # 例外：纯材料池、完全无 T>=2 材料时，高稀有一转材料允许「有可能」升一次到二转。
    # 蛊回炉不触发此例外，避免用蛊的 R 刷稀有升转。
    has_gu = any(x.get('kind') == '蛊' for x in used)
    if L == 1 and tmax == 1 and not has_gu and gate_w > 0:
        highR_share = sum(x['w'] for x in gate_used if x['R'] >= 4) / gate_w
        if V['R'] >= c['rareV_R'] and highR_share >= c['rareShare']:
            rare_p = min(0.5, c['rareBaseP'] + c['rarePPerR'] * (V['R'] - c['rareV_R']))
            if rng.random() < rare_p:
                L = c['rareHardCap']
                rare_triggered = True
    # 双保险硬顶：绝不超过「最高材料转数 + 1」，且稀有升转绝不超过二转
    L = min(L, min(5, tmax + 1))
    if rare_triggered:
        L = min(L, c['rareHardCap'])
    return {
        'L': L, 'T_max': tmax, 'share': {str(n): round(share(n), 4) for n in range(1, 6)},
        'docRoundVt': int(math.floor(V['T'] + 0.5)),  # 文档原式结果，用于对比展示
        'rareTriggered': rare_triggered, 'rareP': round(rare_p, 4),
        'V_T': V['T'], 'V_R': V['R'],
        '闸权重': round(gate_w, 4), '蛊投料数': sum(1 for x in used if x.get('kind') == '蛊'),
    }


def vector_distance(V, P):
    """文档 §4.1 / 伪代码 vector_distance：加权欧氏距离（权重与 D_MAX 保持原值）"""
    v_elem, p_elem = V['主元素'], P.get('主元素') or '通用'
    v_val, p_val = V['主元素值'], float(P.get('主元素值') or 0)
    if v_elem == p_elem:
        d_e = abs(v_val - p_val) / 5.0
    elif v_elem == '通用' or p_elem == '通用':
        d_e = NEUTRAL_ELEM_D
    else:
        d_e = 1.0
    d2 = W['E'] * d_e ** 2
    for k in ('F', 'M', 'T', 'R', 'S'):
        d2 += W[k] * (abs(float(V[k]) - float(P[k])) / 5.0) ** 2
    return math.sqrt(d2)


def element_gate(V, P, cfg=None):
    """【3c-2 元素成分闸门】与文档距离公式完全独立的硬约束。

    P['必需元素'] 由「流派（含复合流派）+ 蛊名里的强元素字」推导，见 建自创蛊赋值.py。
    - 覆盖率 cover：必需元素里有多少在材料池达到「显著投入」
      显著阈值 = max(池内最强元素×ratio, floor)，避免材料自带副元素被误判成玩家投的杂质
    - 污染度 foreign：材料池里「显著但蛊不需要」的元素占总强度比例
    - 复合元素蛊（>=2 个必需元素）：cover 必须满、foreign 更严，否则**直接不进候选池**
    """
    c = dict(CFG_DEFAULT); c.update(cfg or {})
    E = V.get('E') or {}
    total = sum(E.values()) or 1.0
    top = max(E.values()) if E else 0.0
    # 3c-2：投料过度分散时，每种元素都低于阈值，foreign 判不出来，
    # 「流派待考/通用」的蛊（必需元素为空）反而会变成万能兜底 → 必须先短路掉。
    empty = {
        '通过': False, '必需元素': [e for e in (P.get('必需元素') or []) if e and e != '通用'],
        '命中元素': [], '缺失元素': [], '无关元素': {}, '覆盖率': 0.0, '污染度': 0.0,
        '污染度上限': 0.0, '复合元素蛊': False, '覆盖阈值': 0.0, '污染阈值': 0.0,
        '原因': '材料池无主导元素（投料过度分散，与库内任何蛊偏差过大）',
    }
    if top < c['mainElemMin']:
        empty['缺失元素'] = list(empty['必需元素'])
        return empty
    # 两个阈值分工：cover_thr 判「有没有投这个元素」；foreign_thr 判「投得多到足以算杂质/主方向」。
    # 后者要更高，否则材料自带的副元素（如月兰花瓣的木3）会被误当成玩家掺的杂质。
    cover_thr = c['elemMinFloor']
    foreign_thr = max(top * c['elemMinRatio'], c['elemMinFloor'])
    need = [e for e in (P.get('必需元素') or []) if e and e != '通用']
    allow = set(need) | {'通用'}
    hit = [e for e in need if E.get(e, 0) >= cover_thr]
    missing = [e for e in need if e not in hit]
    foreign_elems = {e: round(s / total, 4)
                     for e, s in E.items() if s >= foreign_thr and e not in allow}
    foreign = round(sum(foreign_elems.values()), 4)
    cover = round(len(hit) / len(need), 4) if need else 1.0
    compound = len(need) >= 2
    fmax = c['foreignMaxCompound'] if compound else c['foreignMaxSingle']
    passed = (cover >= c['coverMin'] - 1e-9) and (foreign <= fmax + 1e-9)
    return {
        '通过': passed, '必需元素': need, '命中元素': hit, '缺失元素': missing,
        '无关元素': foreign_elems, '覆盖率': cover, '污染度': foreign,
        '污染度上限': fmax, '复合元素蛊': compound,
        '覆盖阈值': round(cover_thr, 4), '污染阈值': round(foreign_thr, 4),
    }


def effective_match(raw_match, gate, cfg=None):
    """无关元素污染扣减有效匹配度；原始 Match 仍按文档 §4.1 保留。"""
    c = dict(CFG_DEFAULT); c.update(cfg or {})
    eff = raw_match - gate['污染度'] * c['foreignMatchPenalty']
    return max(0.0, min(1.0, eff))


def failure_probability(eff_match, gate, cfg=None):
    """【3c-2】偏差越大失败率越高；偏差极大时保底接近必败。

    文档原判定只有 Match<0.60「确定失败」/ 0.60~0.85「一律变异产出」两档，
    导致 0.61 和 0.84 一样能出货。本函数在中间区间插入单调递增的失败概率。
    """
    c = dict(CFG_DEFAULT); c.update(cfg or {})
    if eff_match < c['matchVariant']:
        return 1.0, '低于下限·确定失败'
    if eff_match >= c['matchPerfect']:
        return 0.0, '完美匹配·不失败'
    span = c['matchPerfect'] - c['matchVariant']
    base = ((c['matchPerfect'] - eff_match) / span) ** c['failCurve'] * c['failMax']
    p = base + gate['污染度'] * c['foreignFailBonus']
    reason = '偏差失败率'
    if eff_match < c['hardDeviationMatch']:
        p = max(p, c['hardDeviationP'])
        reason = '偏差极大·几乎不成功'
    return min(1.0, round(p, 4)), reason


def match_prototype(V, L, protos, cfg=None, return_gates=False):
    """找最接近原型；【跨转防刷】+【元素成分闸门】双重过滤。

    复合元素蛊必需元素未全部命中、或无关元素污染超标 → 直接排除出候选池。
    若全部候选都被元素闸门挡掉，返回 gate_blocked=True，由 create_gu 走失败判定。
    """
    c = dict(CFG_DEFAULT); c.update(cfg or {})
    pool = [p for p in protos if p.get('可产出')
            and p['T'] <= L and (L - p['T']) <= c['maxProtoGap']]
    if not pool:
        pool = [p for p in protos if p.get('可产出') and p['T'] <= L]
    if not pool:
        return (None, 0.0, [], True, {}) if return_gates else (None, 0.0, [])

    gates = {p['名称']: element_gate(V, p, c) for p in pool}
    allowed = [p for p in pool if gates[p['名称']]['通过']]
    blocked = not allowed
    ranked_src = allowed if allowed else pool  # 全被挡时仍算一个「最接近」用于失败说明
    ranked = []
    for p in ranked_src:
        D = vector_distance(V, p)
        g = gates[p['名称']]
        raw = 1.0 - D / D_MAX
        eff = effective_match(raw, g, c)
        ranked.append((eff, raw, p, D))
    ranked.sort(key=lambda x: -x[0])
    top = [(round(eff, 4), p['名称']) for eff, raw, p, D in ranked[:5]]
    best = ranked[0][2]
    if return_gates:
        return best, ranked[0][1], top, blocked, gates
    return best, ranked[0][1], top


def pick_variant(V, P, L, turn_info, cfg=None):
    """文档 §4.3 / §4.4 变异判定 + 防刷闸 + 元素闸门。
    修订点：文档写 Δ_E>0.5 触发元素变体，但文档示例1 的 Δ_E=-2.5 仍选了炎月蛊；
    故改为「主元素不同 / |Δ_E|>0.5 / 存在显著副元素」三者之一即触发。
    升转变体额外要求 share(L) 达标，避免夹带升转。
    3c-2：元素变体的「方向元素」必须在材料池显著存在，否则不选——防止变异路径绕过复合元素闸门。
    """
    c = dict(CFG_DEFAULT); c.update(cfg or {})
    pool = P.get('变体池') or []
    by = lambda t: [v for v in pool if v.get('类型') == t]
    v_elem, p_elem = V['主元素'], P.get('主元素') or '通用'
    delta_e = V['主元素值'] - float(P.get('主元素值') or 0)
    E = V.get('E') or {}
    top = max(E.values()) if E else 0.0
    thr = max(top * c['elemMinRatio'], c['elemMinFloor'])
    extra = {k: v for k, v in E.items() if k != v_elem and v >= thr}
    elem_shift = (v_elem != p_elem and p_elem != '通用') or abs(delta_e) > 0.5 or bool(extra)
    delta_s = V['S'] - float(P['S'])
    delta_t = L - int(P['T'])

    # 变体方向：优先与副元素/主元素最接近的；方向元素未显著投入则淘汰
    def elem_dist(v):
        want = v.get('方向元素') or ''
        if not want:
            return 9.0
        score = E.get(want, 0.0)
        if score < thr:
            return 9.0
        return 0.0 if want == v_elem else (5.0 - min(5.0, score)) / 5.0

    if elem_shift:
        cand = sorted(by('element'), key=elem_dist)
        if cand and elem_dist(cand[0]) < 9.0:
            return cand[0], 'element', {'deltaE': round(delta_e, 3), '副元素': extra}
    if delta_s > 0.8:
        cand = by('side_effect')
        if cand:
            return cand[0], 'side_effect', {'deltaS': round(delta_s, 3)}
    if delta_t > 0.5 and turn_info['share'].get(str(L), 0) >= CFG_DEFAULT['tauShare']:
        cand = by('upgrade')
        if cand:
            return cand[0], 'upgrade', {'deltaT': delta_t}
    return None, 'generic', {'deltaE': round(delta_e, 3), 'deltaS': round(delta_s, 3), 'deltaT': delta_t}


def calc_final_values(P, V, match, L, variant=None, variant_type='none'):
    """文档 §5.5 完整数值公式。
    修订点：§6.3 写升转变体再 ×3^Δ_T，但 §5.5 的 turn_coef 已含 3^(T_actual-T_proto)，
    按伪代码去重，升转变体不再叠加（否则数值翻 9 倍）。
    """
    T_actual = L
    T_proto = int(P['T'])
    turn_coef = 3.0 ** (T_actual - T_proto)
    match_coef = 0.7 + 0.6 * match
    rarity_coef = 1.0 + (V['R'] - float(P['R'])) * 0.1
    var_coef = float((variant or {}).get('修正') or 1.0)
    base = P.get('基础数值') or {}
    # 非战斗向蛊：不生成战斗伤害/护盾/治疗，产物只登记冒险层效果（3c 追加裁定）
    if '非战斗' in (P.get('产物类别') or ''):
        return {
            '数值': {}, '非战斗效果': P.get('非战斗效果'),
            '转数系数': round(turn_coef, 4), '匹配系数': round(match_coef, 4),
            '稀有度修正': round(rarity_coef, 4), '变异修正': var_coef,
            'T_actual': T_actual, 'T_prototype': T_proto,
        }
    out = {}
    for key, val in base.items():
        if val is None:
            continue
        if key == '消耗':
            out[key] = round(val * turn_coef * (0.9 + 0.2 * (1 - match)), 2)
        elif key == '冷却':
            out[key] = round(val * (1 + (1 - match) * 0.5), 2)
        else:
            out[key] = round(val * turn_coef * match_coef * rarity_coef * var_coef, 2)
    return {
        '数值': out, '转数系数': round(turn_coef, 4), '匹配系数': round(match_coef, 4),
        '稀有度修正': round(rarity_coef, 4), '变异修正': var_coef,
        'T_actual': T_actual, 'T_prototype': T_proto,
    }


def create_gu(items, mats, protos, cfg=None, rng=None, allow_hidden=True):
    """主流程（文档 §九 create_gu 的完整实现 + 跨转防刷 + §7 失败/隐藏原型）"""
    c = dict(CFG_DEFAULT); c.update(cfg or {})
    rng = rng or random.Random(0)
    V = calc_pool_vector(items, mats, c)
    if V is None:
        return {'结果': '失败', '原因': '材料池为空或材料名未在向量表登记'}
    ti = effective_turn(V, c, rng)
    L = ti['L']
    pmap = {p['名称']: p for p in protos}
    P, match, top5, gate_blocked, gates = match_prototype(V, L, protos, c, return_gates=True)
    gate = gates.get(P['名称']) if P else None
    if gate is None and P:
        gate = element_gate(V, P, c)
    eff = effective_match(match, gate, c) if gate else match
    p_fail, fail_reason = failure_probability(eff, gate, c) if gate else (1.0, '无可用原型')
    if gate_blocked:
        # 全部候选都被元素成分闸门挡掉 → 投入与库内任何蛊都不符，确定不成功
        p_fail, fail_reason = 1.0, '元素成分闸门·全部候选不合格'
    res = {
        '版本': ALGO_VERSION, '材料池': V, '转数闸': ti,
        '匹配度': round(match, 4), '有效匹配度': round(eff, 4),
        '元素闸门': gate, '候选闸门全否': gate_blocked,
        '失败概率': p_fail, '失败判定依据': fail_reason,
        '候选TOP5': top5, '产出转数': L, '原型': P['名称'] if P else None,
    }
    if P is None:
        res.update({'结果': '失败', '原因': f'材料等级 L={L} 无可用原型'})
        return res

    def failed(reason):
        s = V['S']
        if s > BLAST_S:
            res.update({'结果': '炸蛊', '反噬': True, '材料损失': '全损', '失败原因': reason})
        elif s >= 3:
            res.update({'结果': '废蛊', '可回收': True, '材料损失': '全损', '失败原因': reason})
        else:
            res.update({'结果': '失败', '材料损失': '50%', '失败原因': reason})
        return res

    # §7.1 低匹配确定失败
    if eff < c['matchVariant']:
        return failed('有效匹配度低于下限（投入与库内蛊偏差过大）')

    # 3c-2 偏差失败率：0.60~0.85 区间不再「一律出货」，偏差越大越容易失败
    if rng.random() < p_fail:
        return failed(fail_reason + '（p=%.2f）' % p_fail)

    # §7.2 隐藏原型（稀有度≥4 时，即便未完美匹配也有概率；仍需过元素闸门）
    if allow_hidden and V['R'] >= 4 and eff < c['matchPerfect'] and gate and gate['通过']:
        hp = (V['R'] - 3) * 0.10 + (1 - eff) * 0.20
        hidden = [h for h in (P.get('隐藏原型') or []) if h and h in pmap
                  and (gates.get(h) or element_gate(V, pmap[h], c))['通过']]
        if hidden and rng.random() < hp:
            hv = calc_final_values(P, V, eff, L)
            res.update({'结果': '隐藏原型', '产物': hidden[0], '隐藏概率': round(hp, 4),
                        '数值': hv['数值'], '非战斗效果': hv.get('非战斗效果'),
                        '产物类别': P.get('产物类别')})
            return res
        res['隐藏概率'] = round(hp, 4)

    # 完美匹配（用有效匹配度，杂质会拉低品质）
    if eff >= c['matchPerfect']:
        fv = calc_final_values(P, V, eff, L)
        res.update({'结果': '完美匹配', '产物': P['名称'], '产物转数': L,
                    '产物类别': P.get('产物类别'), '变体类型': 'none', '计算': fv})
        return res

    # 0.60 ~ 0.85 → 变异判定
    variant, vtype, vinfo = pick_variant(V, P, L, ti, c)
    fv = calc_final_values(P, V, eff, L, variant, vtype)
    if variant:
        name, typ = variant['名称'], vtype
    else:
        # §6.4 通用变体兜底：±15% 浮动，不编造新蛊名
        jitter = 0.85 + rng.random() * 0.30
        name = P['名称'] + '·改'
        typ = 'generic'
        fv['数值'] = {k: round(v * jitter, 2) for k, v in fv['数值'].items()}
        fv['兜底浮动'] = round(jitter, 4)
    res.update({'结果': '变异产出', '产物': name, '产物转数': L,
                '产物类别': P.get('产物类别'), '变体类型': typ,
                '变体判定': vinfo, '计算': fv})
    return res


# ============================================================
# 3c-3 · 蛊回炉 / 合炼双通道联动
# ============================================================

def recipe_inputs(recipe):
    """把合炼配方的固定输入转成投料清单，供 UI 预填 / 推演算法使用。
    泛称输入（「四转人道蛊」之类）不产出具体条目，由调用方指定。"""
    out = []
    for x in (recipe.get('输入蛊虫解析') or []):
        if not x.get('泛称') and x.get('n'):
            out.append({'名称': x['n'], '数量': int(x.get('q') or 1)})
    for m in (recipe.get('输入材料') or []):
        if m:
            out.append({'名称': m, '数量': 1})
    return out


def refine_vector_check(items, target_proto, mats, gu_mat=None, cfg=None, rng=None):
    """自由向量路径：固定配方之外，判断「投入的蛊 + 材料」是否足够相关到可炼出目标蛊。

    三道闸沿用自创算法：元素成分闸门 → 跨转闸（L≥目标转数）→ 偏差失败率。
    蛊的值参与投料（6 维同构），但不计入升转闸 —— 必须「加够相关值的材料」才能跨转。
    """
    c = dict(CFG_DEFAULT); c.update(cfg or {})
    rng = rng or random.Random(0)
    pool = dict(mats)
    pool.update(gu_mat or {})
    V = calc_pool_vector(items, pool, c)
    if V is None or not target_proto:
        return {'可自由合炼': False, '原因': '材料池为空或目标蛊未登记',
                '材料池': V, '缺口': ['材料池为空' if V is None else '目标蛊未登记'],
                '成功率修正': 0.0, '匹配度': 0.0, '有效匹配度': 0.0, '失败概率': 1.0}
    P = target_proto
    gate = element_gate(V, P, c)
    raw = 1.0 - vector_distance(V, P) / D_MAX
    eff = effective_match(raw, gate, c)
    ti = effective_turn(V, c, rng)
    L = ti['L']
    p_fail, fail_reason = failure_probability(eff, gate, c)
    gaps = []
    if not gate['通过']:
        gaps.append('元素成分闸门未过（缺 %s / 污染 %.2f）' %
                    ('、'.join(gate.get('缺失元素') or []) or '无', float(gate.get('污染度') or 0)))
    if L < int(P['T']):
        gaps.append('转数层级不足：目标 %d 转，当前 L=%d（需 T≥%d 的材料权重占比≥%.2f，当前 %.2f）' %
                    (int(P['T']), L, int(P['T']), c['tauShare'],
                     float(ti['share'].get(str(int(P['T'])), 0.0))))
    if eff < c['matchVariant']:
        gaps.append('有效匹配度 %.4f < %.2f（投入与库内蛊偏差过大）' % (eff, c['matchVariant']))
    ok = bool(gate['通过']) and L >= int(P['T']) and eff >= c['matchVariant']
    bonus = 0.0
    if ok:
        bonus = max(c['refineBonusFloor'],
                    min(c['refineBonusCap'], (eff - c['matchVariant']) * c['refineBonusScale']))
    return {
        '可自由合炼': ok, '目标': P['名称'], '目标转数': int(P['T']),
        '材料池': V, '转数闸': ti, '元素闸门': gate,
        '匹配度': round(raw, 4), '有效匹配度': round(eff, 4),
        '失败概率': p_fail, '失败判定依据': fail_reason,
        '成功率修正': round(bonus, 4), '缺口': gaps,
        '原因': '达标' if ok else ('；'.join(gaps) or '不达标'),
    }


def refine_decision(recipe, items, mats, gu_mat, target_proto, cfg=None, rng=None):
    """合炼双通道总入口：① 固定配方路径（按输入蛊 + 材料名称数量核对，优先）；
    ② 自由向量路径（没凑齐配方，但加够相关值的材料/蛊也能合炼）。

    固定路径沿用既有引擎的字符串核对口径，不受向量表覆盖限制；
    自由路径才需要投料物在向量表 / 蛊投料视图中登记。
    """
    c = dict(CFG_DEFAULT); c.update(cfg or {})
    rng = rng or random.Random(0)
    have = {}
    for it in items:
        n = it.get('名称') or it.get('name')
        if n:
            have[n] = have.get(n, 0) + int(it.get('数量') or it.get('qty') or 1)
    missing = []
    for x in (recipe.get('输入蛊虫解析') or []):
        if x.get('泛称'):
            missing.append(str(x.get('n') or '泛称蛊') + '（泛称，需指定）')
            continue
        n, q = x.get('n'), int(x.get('q') or 1)
        if have.get(n, 0) < q:
            missing.append(n + ('×%d' % q if q > 1 else ''))
    for m in (recipe.get('输入材料') or []):
        if have.get(m, 0) < 1:
            missing.append(m)
    fixed_ok = bool(recipe.get('可合炼')) and not missing
    vec = refine_vector_check(items, target_proto, mats, gu_mat, c, rng)
    base_rate = float(recipe.get('成功率') or 0)
    if fixed_ok:
        path, rate = '配方', min(1.0, base_rate)
        reason = '固定配方输入齐备，走既有 refineCheck / refineRoll'
    elif vec['可自由合炼']:
        path = '自由向量'
        rate = max(c['refineRateFloor'],
                   min(1.0, base_rate + vec['成功率修正'] - c['refineFreePenalty']))
        reason = '未凑齐固定配方，但投入向量与目标蛊足够相关（成功率低于配方路径）'
    else:
        path, rate = '不可合炼', 0.0
        reason = '固定配方缺：%s；自由路径：%s' % ('、'.join(missing) or '无', vec['原因'])
    return {
        '配方编号': recipe.get('编号'), '配方名': recipe.get('配方名'),
        '目标蛊': recipe.get('输出蛊虫'), '路径': path,
        '可合炼': path != '不可合炼', '成功率': round(rate, 4),
        '配方成功率': round(base_rate, 4), '成功率修正': vec['成功率修正'],
        '自由路径惩罚': c['refineFreePenalty'],
        '固定路径缺口': missing, '自由路径': vec, '说明': reason,
    }


if __name__ == '__main__':
    import json, sys, os
    root = os.path.dirname(os.path.abspath(__file__))
    mats = json.load(open(os.path.join(root, '自创蛊_材料向量表.json'), encoding='utf-8'))['材料']
    protos = json.load(open(os.path.join(root, '自创蛊_蛊虫原型库.json'), encoding='utf-8'))['原型']
    if len(sys.argv) > 1:
        items = json.loads(sys.argv[1])
    else:
        # 库内实物材料：月 + 火（用于验证复合元素蛊不会被骗出来）
        items = [{'名称': '月兰花瓣', '数量': 2}, {'名称': '焰心核', '数量': 1}]
    print(json.dumps(create_gu(items, mats, protos), ensure_ascii=False, indent=2))
