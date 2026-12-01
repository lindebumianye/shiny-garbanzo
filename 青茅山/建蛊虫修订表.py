#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""阶段 2s：三份「修订版 CSV」落地（幂等，可单独跑，也会被两个旧生成器末尾自动调用）

输入（项目内归档，勿改）：
  docs/资料/蛊真人_战斗向蛊虫表_修订版.csv      480 条 → 战斗表 / engine 内嵌块（正常更新落地）
  docs/资料/蛊真人_非战斗向蛊虫表_修订版.csv    116 条 → 非战斗向表 + 冒险层 5 类钩子（正常更新落地）
  docs/资料/蛊真人_不可使用蛊虫表_修订版.csv     45 条 → 只收录，不进战斗表、不进冒险裁决
  docs/资料/蛊真人_战斗向蛊虫表_修订版.csv 与 蛊虫战斗表_2e原版.json 用于冲突比对

口径：新文件优先。同名冲突一律以 CSV 为准；旧表独有且三表都未收录的 8 条保留（含
      4 只 LEGACY 原稿蛊，引擎硬编码依赖），列入「疑问」表等待拍板，不擅自删。

产出：
  蛊虫战斗表.json / engine.js 内嵌 GU_BATTLE 块（定点替换，保留 2r 月相函数）
  修订蛊虫收录表.json / .js（三表 641 条统一索引）
  不可使用蛊虫表.json / .js（45 条，只收录）
  非战斗向蛊虫表.json / .js（116 条，含类别 / 钩子 / 数值）
  2r数据.json / .js 的「冒险层效果 / 冒险层储物_不实装」（按非战斗向覆盖）
  docs/阶段2s_疑问冲突落地困难汇总表.md / 阶段2s_汇总表.json（分类明细）
"""
import csv, io, json, re, shutil, collections, importlib.util
from pathlib import Path

ROOT = Path(__file__).resolve().parent
DOCS = ROOT / 'docs' / '资料'
BATTLE_CSV = DOCS / '蛊真人_战斗向蛊虫表_修订版.csv'
NON_CSV = DOCS / '蛊真人_非战斗向蛊虫表_修订版.csv'
OFF_CSV = DOCS / '蛊真人_不可使用蛊虫表_修订版.csv'
BASE_FILE = ROOT / '蛊虫战斗表_2e原版.json'
ENGINE = ROOT / 'engine.js'
BATTLE_JSON = ROOT / '蛊虫战斗表.json'
D2_JSON = ROOT / '2r数据.json'
D2_JS = ROOT / '2r数据.js'

# 旧表独有、三份修订表都未收录：保留（含 LEGACY 4 只里的熊力蛊 / 灵涎蛊）
KEEP = ['三气仙蛊', '乞丐蛾（五转档）', '传奇蛊', '力气仙蛊',
        '木魅蛊（四转档）', '灵涎蛊', '熊力蛊', '阴阳转生蛊']
LEGACY = ['月光蛊', '溪流蛊', '熊力蛊', '灵涎蛊']

# 非战斗向类别 → 2r 冒险层 5 类钩子（储物等其余类别只登记，不实装）
HOOK_KEYS = {
    '直达': ('直达／开路', '直达', '返回已标记', '空间直达', '破空', '传送至'),
    '传信': ('传信', '任意距离送达', '任意距离传信', '远程联络',
             '远程传信', '发送 1 条信号', '送达并标记', '标记 1 处目的地'),
    '炼蛊': ('炼蛊', '炼制成功率', '合炼成功率', '升炼成功率', '关键判定', '稳定.*合炼'),
    '延寿': ('延寿', '增加.*寿命', '增加角色可用年限', '可用年限', '游戏日上限',
             '缩短工序耗时', '可用天数'),
    '赶路': ('一次移动', '移动格数'),
}
CATS = {
    '直达': ('直达／开路', '直达', '开路', '返回已标记', '空间直达'),
    '传信': ('传信', '送达', '远程联络', '信号'),
    '延寿': ('延寿', '增加.*寿命', '可用年限', '可用天数'),
    '解谜': ('解谜', '推算', '谜题', '合炼配方'),
    '炼蛊': ('炼蛊', '炼制成功率', '合炼成功率', '升炼', '关键判定', '稳定.*合炼'),
    '储物': ('储物', '物品栏', '收纳', '封存', '保鲜', '收容'),
    '采集': ('采集', '蛊材', '放养', '饲养'),
    '捕获': ('捕获', '活捉', '捆缚'),
    '队伍': ('队伍', '队伍指令', '群体治疗', '持续治疗'),
    '剧情': ('剧情', '线索', '盟约', '身份', '记录', '记忆', '誓'),
    '探图': ('探图', '迷雾', '侦测', '破隐', '隐身敌人', '测谎'),
    '追踪': ('追踪', '沿痕迹', '以血寻人'),
    '运势': ('运势', '遭遇品质', '掉落运气'),
    '易容': ('易容', '变身', '伪装身份', '混入据点'),
    '物流': ('物流', '转运', '交接', '传送物品'),
    '饲养': ('饲养', '肥料'),
    '增幅': ('增幅', '真元上限提升', '全属性伤害'),
}


def load_compiler():
    """只 import 旧编译器的常量与 compile_effect，不执行它的 main。"""
    spec = importlib.util.spec_from_file_location('gu2e_mod', ROOT / '建蛊虫战斗表.py')
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


C = load_compiler()


def read_csv(p):
    rows = list(csv.reader(io.open(p, encoding='utf-8-sig')))
    assert rows[0][:6] == ['蛊名', '转数', '流派', '词条', '简介', '效果/数值和机制'], p
    out = {}
    for r in rows[1:]:
        if not r or not any(x.strip() for x in r):
            continue
        assert len(r) == 6, (p, r[:2])
        d = dict(zip(['蛊名', '转数', '流派', '词条', '简介', '机制原文'], [x.strip() for x in r]))
        out[d['蛊名']] = d
    return out


def znum(s):
    m = re.match(r'^([一二三四五六])转', s)
    if m:
        return '一二三四五六'.index(m.group(1)) + 1
    return None


def seg(fx, tag):
    """取 〔tag〕 段（到下一个 ｜〔 或结尾）。"""
    m = re.search(r'〔' + tag + r'〕(.+?)(?=\s*｜\s*〔|$)', fx)
    return m.group(1).strip(' ｜') if m else ''


def battle_text(row):
    """优先 〔战斗〕 段；没有则用简介；再退化为去掉所有 〔...〕 标签的正文。"""
    t = seg(row['机制原文'], '战斗')
    if t:
        return t
    if row['简介'] and '原著作用不详' not in row['简介']:
        return row['简介']
    return re.sub(r'〔[^〕]*〕', ' ', row['机制原文']).strip(' ｜')


# 阶段2s：新表里常见、旧 EFFECT_RULES 没覆盖的句式（只对兜底条目二次编译，不动 2e 口径）
EXTRA_RULES = [
    ('regen', r'每回合(?:结束|开始)时?.{0,20}?恢复自身最大生命(?:值)?\s*(\d+)%',
     lambda m: {'type': 'regen', 'value': int(m[1]) / 100}),
    ('pierce', r'必定命中(?!（)|无视闪避',
     lambda m: {'type': 'pierce', 'value': 0, 'true_hit': True}),
    ('buff', r'(全属性伤害|冰道伤害|火道伤害|月道伤害|所有蛊虫造成的伤害)\s*\+\s*(\d+)%',
     lambda m: {'type': 'buff', 'stat': m[1], 'delta': int(m[2]), 'unit': '%', 'target': 'self'}),
    ('buff', r'速度(?:降低|-)\s*(\d+)',
     lambda m: {'type': 'buff', 'stat': '速度', 'delta': -int(m[1]), 'unit': '点', 'target': 'enemy'}),
    ('status', r'附加\s*(\d+)\s*层(灼烧|中毒|冻伤|潮湿|冻结|禁疗)',
     lambda m: {'type': 'status', 'name': m[2], 'layers': int(m[1]), 'target': 'enemy'}),
]


def extra_compile(text):
    out = []
    for _, pat, mk in EXTRA_RULES:
        for m in re.finditer(pat, text):
            try:
                e = mk([m.group(0)] + list(m.groups()))
            except Exception:
                continue
            e['raw'] = m.group(0)
            out.append(e)
    return out


def classify_non(row):
    """返回 (类别, 钩子列表, 数值字典)。"""
    # 去掉 〔来源〕〔辅助/剧情〕〔词条〕 等标签再分类，避免把标签词当成玩法类别
    txt = row['简介'] + '｜' + re.sub(r'〔[^〕]*〕', ' ', row['机制原文'])
    hooks, vals = [], {}
    for k, keys in HOOK_KEYS.items():
        if any(re.search(x, txt) for x in keys):
            hooks.append(k)
    cat = ''
    for k, keys in CATS.items():
        if any(re.search(x, txt) for x in keys):
            cat = k
            break
    if not cat:
        cat = '其他'
    # 数值登记（不擅自折算进裁决，见汇总表「疑问」）
    m = re.search(r'增加\s*(\d+)\s*(?:~\d+\s*)?年', txt) or re.search(r'增加\s*(\d+)\s*年', txt)
    if m:
        vals['延寿年数'] = int(m.group(1))
    m = re.search(r'成功率\s*\+\s*(\d+)%', txt) or re.search(r'成功率\+(\d+)%', txt)
    if m:
        vals['成功率'] = int(m.group(1)) / 100
    m = re.search(r'一次移动\s*(\d+)\s*格|移动\s*(\d+)\s*格', txt)
    if m:
        vals['移动格数'] = int(m.group(1) or m.group(2))
    m = re.search(r'全属性伤害\s*\+\s*(\d+)%', txt)
    if m:
        vals['全属性伤害'] = int(m.group(1)) / 100
    return cat, hooks, vals


# 阶段2t 用户裁定（2026-12-01），由 build_all 填充，供汇总表渲染
RULING = {}
RATIONALIZE_LOG = []
MOVE_LOG = {'战斗向': [], '非战斗向': []}


def stat_meta(base_meta, gu):
    eff = [e for g in gu.values() for e in (g.get('effects') or [])]
    cnt = collections.Counter(e.get('type') for e in eff)
    return {
        '条目': len(gu),
        '一~三转': sum(1 for g in gu.values() if (g.get('转数') or 0) <= 3),
        '四转': sum(1 for g in gu.values() if g.get('转数') == 4),
        '五转': sum(1 for g in gu.values() if g.get('转数') == 5),
        '带月相词条': sum(1 for g in gu.values() if g.get('带月相词条')),
        '含状态词条': sum(1 for g in gu.values() if (g.get('词条') or [])),
        'effects总数': len(eff),
        '兜底条目': sum(1 for g in gu.values()
                    if any(e.get('兜底') for e in (g.get('effects') or []))),
        'effect类型': dict(cnt),
        '同名跨册': base_meta.get('统计', {}).get('同名跨册', []),
        '档位': base_meta.get('档位'),
        '来源': '三份修订版 CSV（阶段2s，新文件优先）',
        '口径': '战斗向 480 条按 〔战斗〕 段编译；旧表独有 8 条保留；'
                '非战斗向 / 不可使用蛊不进战斗表',
    }


def build_all(verbose=True):
    B0, N0, O0 = read_csv(BATTLE_CSV), read_csv(NON_CSV), read_csv(OFF_CSV)
    base = json.load(io.open(BASE_FILE, encoding='utf-8'))
    base_gu, base_meta = base['蛊虫'], base['meta']

    # ---------- 阶段2t 裁定：q3 按表移动 / q4+q8 阴阳转身蛊归不可用 ----------
    global RULING, RATIONALIZE_LOG, MOVE_LOG
    RULING = {
        'q1': '暂定保留：旧表独有 8 条继续保留（含 LEGACY 熊力蛊 / 灵涎蛊），不清理',
        'q2': '暂按新表来：图鉴主列表以三份修订 CSV 为准（640 条），旧 275 / 318 保留为历史数据源',
        'q3': '按表移动：不可使用表内 9 条原创设计按备注目标落位（8 条→战斗向，马到成功蛊→非战斗向）',
        'q4': '阴阳转身蛊归入不可使用（只收录）',
        'q5': '按推荐：沿用上轮推荐处置，3 条混合条目以表归属（非战斗向）为准，'
              '〔战斗〕 段原文登记但不进战斗表',
        'q6': '数值填错了，按合理化来：异常伤害 / 真元 / 冷却按同转档位基准修正',
        'q7': '延寿的数值加进寿元总量：延寿蛊年数 × 365 天累加进 lifeBonusDays',
        'q8': '跨表重名归不可用：阴阳转身蛊不进非战斗向落地集合',
    }
    MOVE_LOG = {'战斗向': [], '非战斗向': []}
    RATIONALIZE_LOG = []
    MOVE_B = [n for n, r in O0.items() if '移入战斗向' in r['机制原文']]
    MOVE_N = [n for n, r in O0.items() if '移入非战斗向' in r['机制原文']]
    B = dict(B0)
    for n in MOVE_B:
        B[n] = dict(O0[n]); B[n]['来源表'] = '不可使用表→战斗向（q3 按表移动）'
        MOVE_LOG['战斗向'].append(n)
    N = {n: dict(r) for n, r in N0.items() if n != '阴阳转身蛊'}
    for n in MOVE_N:
        N[n] = dict(O0[n]); N[n]['来源表'] = '不可使用表→非战斗向（q3 按表移动）'
        MOVE_LOG['非战斗向'].append(n)
    O = {n: r for n, r in O0.items() if n not in MOVE_B and n not in MOVE_N}

    # ---------- 1. 战斗表：以战斗向 CSV 为唯一权威 ----------
    gu = {}
    for name, row in B.items():
        z = znum(row['转数']) or (base_gu.get(name) or {}).get('转数') or 4
        text = battle_text(row)
        c = C.compile_effect(text, z, name)
        # 阶段2s：兜底条目再用 2s 专属句式补一次，能补出真效果就不留 flavor
        if any(e.get('兜底') for e in c['effects']):
            ex = extra_compile(text)
            if ex:
                c['effects'] = ex + [e for e in c['effects'] if not e.get('兜底')]
        # 阶段2t / q6：数值填错了按合理化来 —— 伤害 / 护盾 / 治疗按同转档位基准修正
        tier = C.TIERS.get(z, C.TIERS[5])
        fixed = False
        for e in c['effects']:
            if e.get('type') == 'damage' and e.get('value'):
                cap = tier['群体' if e.get('target') == 'enemy_all' else '单体']
                if e['value'] > cap * 1.5:
                    old, oldstr = e['value'], None
                    m = re.search(r'([\d,]+)', e.get('raw', ''))
                    oldstr = m.group(1) if m else str(old)
                    e['value'] = cap
                    e['raw'] = (e.get('raw') or '').replace(oldstr, str(cap))
                    text = text.replace(oldstr, str(cap))
                    fixed = True
                    RATIONALIZE_LOG.append({'蛊名': name, '转数': z,
                                           '旧伤害': old, '新伤害': cap, '原文数字': oldstr})
            elif e.get('type') == 'shield' and e.get('value') and e['value'] > tier['护盾'] * 1.5:
                old = e['value']; e['value'] = tier['护盾']; fixed = True
                RATIONALIZE_LOG.append({'蛊名': name, '转数': z, '旧护盾': old,
                                       '新护盾': tier['护盾']})
        if fixed:
            old_zy, old_cd = c['真元'], c['冷却']
            c['真元'] = tier['真元']; c['冷却'] = tier['冷却']
            text = text.replace(str(old_zy) + '点真元', str(c['真元']) + '点真元')
            text = text.replace('冷却' + str(old_cd) + '回合', '冷却' + str(c['冷却']) + '回合')
            for x in RATIONALIZE_LOG[-3:]:
                if x.get('蛊名') == name:
                    x.update({'旧真元': old_zy, '新真元': c['真元'],
                              '旧冷却': old_cd, '新冷却': c['冷却'],
                              '合理化后机制': text[:120]})
        gu[name] = {
            '名称': name, '转数': z, '收录册': ('一~三转' if z <= 3 else '四~五转'),
            '流派': row['流派'] or None,
            '机制陈述': text, '简介': row['简介'], '机制原文': row['机制原文'],
            '分类词条': row['词条'],
            '来源': row.get('来源表') or '修订版CSV·战斗向', '修订版本': '2t',
            '数值合理化': bool(fixed),
            '真元': c['真元'], '冷却': c['冷却'], '持续': c['持续'],
            '消耗自身': c['消耗自身'], '词条': c['词条'],
            '带月相词条': bool(c['带月相词条'] or row['词条'] == '月相'),
            'effects': c['effects'], '未解析片段': c['未解析片段'],
        }
    for n in KEEP:                         # 旧表独有保留，不擅自删
        if n in base_gu:
            gu[n] = dict(base_gu[n])
            gu[n]['来源'] = '2e 原版（修订表未收录，保留）'

    # ---------- 2. engine.js 内嵌块：定点替换 meta / gu，保留 2r 月相函数 ----------
    compact = {}
    for n, g in gu.items():
        compact[n] = {k: g[k] for k in ('转数', '流派', '真元', '冷却', '持续', '消耗自身',
                                        '词条', '带月相词条', 'effects', '收录册', '未解析片段')
                      if k in g}
        compact[n]['机制陈述'] = (g.get('机制陈述') or '')[:160]
    meta = dict(base_meta)
    meta['版本'] = '2s'
    meta['统计'] = stat_meta(base_meta, gu)
    meta['条目'] = len(gu)
    eng = ENGINE.read_text(encoding='utf-8')
    blk = re.search(r'  /\* === GU_BATTLE_BEGIN ===.*?/\* === GU_BATTLE_END === \*/', eng, re.S)
    assert blk, 'engine.js 缺 GU_BATTLE 块'
    b = blk.group(0)
    _meta_line = '    meta: ' + json.dumps(meta, ensure_ascii=False) + ','
    _gu_line = '    gu: ' + json.dumps(compact, ensure_ascii=False, separators=(',', ':')) + ','
    b2, n1 = re.subn(r'(?m)^    meta: \{.*\},$', lambda _m: _meta_line, b, count=1)
    assert n1 == 1, 'meta 行替换失败'
    b3, n2 = re.subn(r'(?m)^    gu: \{.*\},$', lambda _m: _gu_line, b2, count=1)
    assert n2 == 1, 'gu 行替换失败'
    b3 = b3.replace('// 阶段2e：569 条蛊虫（1~3 转 251 + 4~5 转 318）+ 60 只野怪的战斗表现，同源单一口径',
                    '// 阶段2s：三份修订版 CSV 为最终口径（战斗向 %d 条 + 旧表保留 %d 条）+ 57 只野怪' % (len(B), len(KEEP)))
    # 自愈：旧版 GU_BATTLE 模板若抹掉 2r 的 moonEffectFor，定点补回（幂等）
    if 'function moonEffectFor(' not in b3:
        _old = '''  /** 月相加成：仅限带〔月相〕词条的蛊虫；Boss 不吃月相；Q75 八相倍率表仍挂起 → ×1 */
  function moonBonusFor(tags, days) {
    if (!tags || !tags.length) return 1;
    return (CFG.MOON_PHASE_MUL || [1,1,1,1,1,1,1,1])[moonCycleIndex(days || 0)] || 1;
  }
'''
        _new = '''  /** 阶段2r：八相完整效果（手册 §三 143~150）；仅带〔月相〕词条的蛊调用，Boss 不吃月相 */
  function moonEffectFor(days) {
    const fx = (CFG.MOON_PHASE_FX || [])[moonCycleIndex(days || 0)];
    return fx || { valueMul: 1, costMul: 1, cdCut: 0, cdCutPct: 0 };
  }
  /** 月相加成：仅限带〔月相〕词条的蛊虫；返回该相的数值倍率 */
  function moonBonusFor(tags, days) {
    if (!tags || !tags.length) return 1;
    return moonEffectFor(days).valueMul || 1;
  }
'''
        assert _old in b3, 'engine 块缺可识别的旧月相函数，无法自愈'
        b3 = b3.replace(_old, _new, 1)
    # LEGACY 4 只：新文件的伤害 / 真元覆盖引擎显式定义（冲突按新文件优先）
    sync = """      const _dm = (GU_BATTLE.gu[k].effects || []).find(e => e.type === 'damage' && e.value);
      if (_dm) GU_SKILLS[k].伤害 = _dm.value;                    // 阶段2s：新文件数值优先
      if (typeof GU_BATTLE.gu[k].真元 === 'number') GU_SKILLS[k].真元 = GU_BATTLE.gu[k].真元;
"""
    if '阶段2s：新文件数值优先' not in b3:
        anchor = "      GU_SKILLS[k].带月相词条 = GU_BATTLE.gu[k].带月相词条;\n"
        assert anchor in b3
        b3 = b3.replace(anchor, anchor + sync, 1)
    eng = eng[:blk.start()] + b3 + eng[blk.end():]
    ENGINE.write_text(eng, encoding='utf-8')

    BATTLE_JSON.write_text(json.dumps({'meta': meta, '蛊虫': gu}, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')

    # ---------- 3. 三表统一收录索引 ----------
    rev = {}
    for name, row in B.items():
        rev[name] = _rev_row(row, '战斗向', '可用·战斗', '战斗表 / engine 同源')
        if row.get('来源表'):
            rev[name]['裁定'] = row['来源表']
    for name, row in N.items():
        cat, hooks, vals = classify_non(row)
        rev[name] = _rev_row(row, '非战斗向', '可用·非战斗',
                             ('冒险层钩子：' + '、'.join(hooks)) if hooks else '仅登记（类别：' + cat + '）')
        rev[name]['类别标签'] = cat
        rev[name]['冒险钩子'] = hooks
        rev[name]['数值'] = vals
        if row.get('来源表'):
            rev[name]['裁定'] = row['来源表']
        if '〔战斗〕' in row['机制原文']:
            rev[name]['战斗段登记'] = seg(row['机制原文'], '战斗')
            rev[name]['裁定'] = 'q5 按推荐：归非战斗向，〔战斗〕段仅登记，不进战斗表'
    for name, row in O.items():
        rev[name] = _rev_row(row, '不可使用', '暂时不可使用', '只收录，不进战斗表 / 冒险裁决')
        rev[name]['原因'] = seg(row['机制原文'], '原因')
        if name == '阴阳转身蛊':
            rev[name]['裁定'] = 'q4/q8：归不可使用（只收录）'
    REV = {
        '版本': '2s', '说明': '三份修订版 CSV 统一收录索引；新文件优先；不可使用蛊只收录',
        '统计': {'合计': len(rev), '战斗向': len(B), '非战斗向': len(N), '不可使用': len(O),
                 '跨表重名': sorted((set(B) | set(N)) & set(O)),
                 'q3按表移动': MOVE_LOG, 'q6合理化条数': len(RATIONALIZE_LOG)},
        '蛊虫': rev,
    }
    _write_pair('修订蛊虫收录表', REV, 'window.GU_REV')

    off = {n: {k: rev[n][k] for k in ('蛊名', '类别', '转数', '流派', '词条', '简介', '机制原文',
                                    '来源', '状态', '原因', '备注', '表内矛盾') if k in rev[n]}
           for n in O}
    _write_pair('不可使用蛊虫表', {'版本': '2s', '说明': '只收录：不进战斗表、不进冒险裁决、不可释放',
                               '数量': len(off), '蛊虫': off}, 'window.GU_DISABLED')

    non = {}
    for name, row in N.items():
        cat, hooks, vals = classify_non(row)
        non[name] = {
            '蛊名': name, '转数': row['转数'], '流派': row['流派'], '词条': row['词条'],
            '类别': cat, '简介': row['简介'], '机制原文': row['机制原文'],
            '冒险钩子': hooks, '数值': vals,
            '落地状态': ('已接入冒险层：' + '、'.join(hooks)) if hooks else
                        ('只登记（储物类按施工单不实装）' if cat == '储物' else
                         '只登记（依赖未实现玩法：' + cat + '）'),
            '来源': seg(row['机制原文'], '来源') or '修订版CSV·非战斗向',
        }
    _write_pair('非战斗向蛊虫表',
                {'版本': '2s', '说明': '正常落地：5 类冒险钩子接入裁决；其余类别登记待玩法',
                 '数量': len(non), '类别统计': dict(collections.Counter(x['类别'] for x in non.values())),
                 '蛊虫': non}, 'window.GU_NONBATTLE')

    # ---------- 4. 冒险层：以非战斗向 CSV 覆盖同名条目 ----------
    D2 = json.load(io.open(D2_JSON, encoding='utf-8'))
    ADV = dict(D2.get('冒险层效果') or {})
    for name, row in N.items():
        cat, hooks, vals = classify_non(row)
        kinds = []
        for k in hooks:
            v = None
            if k == '延寿':
                v = vals.get('延寿年数')          # 单位「年」，不擅自折算天，见汇总表疑问
            elif k == '赶路':
                v = vals.get('移动格数')
            elif k in ('直达', '传信'):
                v = 1
            elif k == '炼蛊':
                v = vals.get('成功率')
            kinds.append({'kind': k, 'value': v})
        ADV[name] = {'蛊名': name, 'kinds': kinds, 'raw': [row['机制原文']],
                     '类别': cat, '数值': vals, '来源': '2s修订CSV'}
    D2['冒险层效果'] = ADV
    storage = set(D2.get('冒险层储物_不实装') or [])
    storage |= {n for n, x in non.items() if x['类别'] == '储物'}
    D2['冒险层储物_不实装'] = sorted(x for x in storage if x and x not in ('类别', '代表蛊虫'))
    D2['冒险层口径'] = ('阶段2s：非战斗向修订表覆盖同名条目；除储物外 5 类钩子（赶路 / 直达 / 传信 / '
                    '炼蛊 / 延寿）接入裁决，其余类别只登记；延寿年数 / 炼蛊成功率数值已收录，'
                    '折算与判定口径见 docs/阶段2s_疑问冲突落地困难汇总表.md')
    D2_JSON.write_text(json.dumps(D2, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    D2_JS.write_text('/* 阶段2r/2s：由 建2r数据.py + 建蛊虫修订表.py 生成，勿手改；与 2r数据.json 同源 */\n'
                     'window.D2 = ' + json.dumps(D2, ensure_ascii=False, indent=2) + ';\n', encoding='utf-8')

    # ---------- 5. 疑问 / 冲突 / 落地困难汇总 ----------
    report = build_report(B, N, O, base_gu, gu, non, ADV, REV)
    (ROOT / 'docs' / '阶段2s_汇总表.json').write_text(
        json.dumps(report, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    (ROOT / 'docs' / '阶段2s_疑问冲突落地困难汇总表.md').write_text(
        render_report(report), encoding='utf-8')

    if verbose:
        print('阶段2s 修订完成：战斗表 %d 条 / effects %d，收录 %d 条（不可使用 %d / 非战斗 %d）'
              % (len(gu), meta['统计']['effects总数'], len(rev), len(O), len(N)))
        print('  冒险层 %d 只（5 类钩子 %d 只）/ 储物登记 %d 只'
              % (len(ADV), sum(1 for v in ADV.values() if v.get('kinds')), len(D2['冒险层储物_不实装'])))
        print('  汇总表：冲突 %d / 困难 %d / 疑问 %d / 数据质量 %d'
              % (report['统计']['冲突'], report['统计']['落地困难'],
                 report['统计']['疑问'], report['统计']['数据质量']))
    return report


def _rev_row(row, cat, status, landing):
    return {
        '蛊名': row['蛊名'], '类别': cat, '转数原文': row['转数'], '流派': row['流派'],
        '词条': row['词条'], '简介': row['简介'], '机制原文': row['机制原文'],
        '战斗效果': seg(row['机制原文'], '战斗'), '来源': seg(row['机制原文'], '来源'),
        '备注': seg(row['机制原文'], '备注'), '状态': status, '落地': landing,
    }


def _write_pair(stem, data, jsvar):
    (ROOT / (stem + '.json')).write_text(json.dumps(data, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    (ROOT / (stem + '.js')).write_text(
        '/* 阶段2s：由 建蛊虫修订表.py 生成，勿手改；与 %s.json 同源 */\n' % stem +
        jsvar + ' = ' + json.dumps(data, ensure_ascii=False, indent=2) + ';\n', encoding='utf-8')


# ---------------------------------------------------------------------------
# 汇总表：自动检测 + 分类
# ---------------------------------------------------------------------------
def build_report(B, N, O, base_gu, gu, non, ADV, REV):
    conflict, hard, doubt, quality, landed = [], [], [], [], []

    def add(lst, cat, item, detail, action=''):
        lst.append({'分类': cat, '条目': item, '说明': detail, '处置': action})

    # A. 冲突（已按新文件处置）
    zdiff, vdiff = [], []
    for n in sorted(set(B) & set(base_gu)):
        z = znum(B[n]['转数'])
        if z and base_gu[n].get('转数') != z:
            zdiff.append({'蛊名': n, '旧': base_gu[n].get('转数'), '新': z})
        old_dmg = next((e.get('value') for e in (base_gu[n].get('effects') or [])
                        if e.get('type') == 'damage' and e.get('value')), None)
        new_dmg = next((e.get('value') for e in (gu[n].get('effects') or [])
                        if e.get('type') == 'damage' and e.get('value')), None)
        if (old_dmg != new_dmg or base_gu[n].get('真元') != gu[n].get('真元')
                or base_gu[n].get('冷却') != gu[n].get('冷却')):
            vdiff.append({'蛊名': n, '旧伤害': old_dmg, '新伤害': new_dmg,
                          '旧真元': base_gu[n].get('真元'), '新真元': gu[n].get('真元'),
                          '旧冷却': base_gu[n].get('冷却'), '新冷却': gu[n].get('冷却')})
    add(conflict, '转数冲突', '%d 条' % len(zdiff),
        '新表转数与 2e 战斗表不同（一钧之力蛊 1→3、月旋蛊/月痕蛊 5→2、鬼火蛊 3→2 等）',
        '以新 CSV 覆盖，转数门槛随之改变')
    conflict.append({'分类': '转数冲突明细', '条目': zdiff, '说明': '', '处置': ''})
    add(conflict, '数值/真元/冷却冲突', '%d 条' % len(vdiff),
        '同名蛊的伤害 / 真元 / 冷却新旧不同（旧表 4~5 转大量是 2850 兜底值）',
        '以新 CSV 的 〔战斗〕 段重新编译 effects')
    conflict.append({'分类': '数值冲突明细', '条目': vdiff, '说明': '', '处置': ''})
    exit_battle = sorted((set(O) | set(N)) & set(base_gu))
    add(conflict, '退出战斗表', '%d 条' % len(exit_battle),
        '不可使用 / 非战斗向里曾在 2e 战斗表的蛊（多为兜底伤害），%d 条按新分类不再可释放' % len(exit_battle),
        '从战斗表移除；canCastGu 自动返回 false')
    conflict.append({'分类': '退出战斗表明细', '条目': exit_battle, '说明': '', '处置': ''})
    dup = sorted((set(B) | set(N)) & set(O))
    add(conflict, '跨表重名（已裁定）', '1 条',
        '阴阳转身蛊原同时出现在「非战斗向」与「不可使用」；q4/q8 裁定归不可使用',
        '已从非战斗向落地集合剔除，只在不可使用表收录（现无跨表重名）')
    add(conflict, 'LEGACY 显式定义', '4 只',
        '月光蛊 80→50 / 溪流蛊 90→50 等：引擎 LEGACY 分支原为硬编码数值，与新 CSV 冲突',
        'engine 合并循环同步新 effects 的伤害与真元，旧日志分支保留')
    add(conflict, '月相词条口径', '按词条列补齐',
        '新表「词条=月相」但 〔战斗〕 段未写「月相」的蛊，旧编译器不会标记带月相词条',
        '按新表词条列补 带月相词条=true，纳入八相结算')

    # B. 落地困难
    placeholder = [n for n, r in B.items() if '见上版设计稿' in r['机制原文']]
    add(hard, '无数值·占位文本', '%d 条' % len(placeholder),
        '、'.join(placeholder) + '：机制原文写「见上版设计稿」，没有可编译的数值',
        '战斗表按 flavor 兜底（只写日志），需补原文数值')
    passive = [n for n, r in B.items() if '被动' in r['机制原文']]
    add(hard, '被动装备效果', '%d 条' % len(passive),
        '「收入空窍后 X 道伤害 +Y% / 力量 +N / 真元上限提升」等，当前引擎只有战斗内 buff 消费点'
        '（powerBonusOf 仅认力量/全属性/伤害），没有「装备即持续生效」的被动通道',
        '已编译为 passive / buff 只登记；需新增 equipPassiveOf 裁决层')
    hard.append({'分类': '被动装备明细', '条目': passive[:40], '说明': '全量见 JSON', '处置': ''})
    nohook = collections.Counter(x['类别'] for x in non.values() if not x['冒险钩子'])
    for cat, num in sorted(nohook.items(), key=lambda x: -x[1]):
        add(hard, '依赖未实现玩法·' + cat, '%d 条' % num,
            '非战斗向「%s」类：项目里没有对应裁决（%s）' % (
                cat, '施工单明确不做' if cat == '储物' else '玩法层未建'),
            '只登记进 非战斗向蛊虫表.json / 收录表，不接裁决')
    add(hard, '炼蛊成功率无判定', '%d 条' % sum(1 for x in non.values() if x['数值'].get('成功率')),
        '「下一次炼蛊/合炼成功率 +20%~30%」：B17 炼化是 2~5 游戏天定时，没有成功率字段',
        '挂 炼蛊 钩子复用「取炼化下限」，成功率数值只登记')
    add(hard, 'B 级字段未消费', '7 类',
        'summon（我方召唤位）/ extra_action / mark / zy_cost / judge / split / rank_shift：'
        'applyGuEffects 只写字段不产生结算（上一版机制文档已列）',
        '保持登记，需逐类补结算')
    add(hard, '六转仙蛊', '4 条', '定仙游蛊 / 天气仙蛊 / 地气仙蛊 / 人气仙蛊：超出一~五转设计范围',
        '只收录，转数留「六转仙蛊」，不进战斗表')
    add(hard, '不可使用表内原创设计', '9 条',
        '冰魂蛊 / 月魂蛊 / 梦魂蛊 / 洞地蛊 / 炎瞳蛊 / 草木皆兵蛊 / 马到成功蛊 / 鬼焱蛊 / 星门蛊：'
        '备注写「从不可使用表移入战斗向」并给了完整战斗数值，却仍列在不可使用表',
        '按「不可使用的蛊只收录」不落地；见疑问 Q3')

    # C. 疑问（需拍板）
    oldsolo = sorted(set(base_gu) - set(B) - set(N) - set(O))
    add(doubt, 'Q1 旧表独有是否清理', '%d 条' % len(oldsolo), '、'.join(oldsolo) +
        '：三份修订表都未收录（含 LEGACY 熊力蛊 / 灵涎蛊，引擎硬编码依赖）',
        '本轮保留；请确认是否以三份 CSV 为全集')
    add(doubt, 'Q2 收录/图鉴口径', '275 / 318 条',
        '原 1~3 转图鉴 275 条、四至五转收录 318 条是历史考据口径；新表 641 条记录（去重后 640 只）与之不完全一致'
        '（如不可使用蛊中 32 条原在战斗表、7 条原在图鉴）',
        '新表另建「修订蛊虫收录表」，不改动 275 / 318 历史断言；请确认是否并档')
    add(doubt, 'Q3 不可使用表内 9 条原创设计（已裁定）', '%d 条' % (len(MOVE_LOG['战斗向']) + len(MOVE_LOG['非战斗向'])),
        '备注明确「移入战斗向 / 移入非战斗向」且给了完整数值，后面改的忘记移了',
        'q3：按备注目标移动 —— 战斗向 %d 条 / 非战斗向 %d 条，正常落地' %
        (len(MOVE_LOG['战斗向']), len(MOVE_LOG['非战斗向'])))
    add(doubt, 'Q4 阴阳转身蛊', '1 条',
        '非战斗向写「延寿／时间：增加可用年限」，不可使用表写「原著作用不详／待考」',
        '暂归不可使用（只收录）；请确认以哪张表为准')
    mixed = [n for n, r in N.items() if '〔战斗〕' in r['机制原文']]
    add(doubt, 'Q5 非战斗向含战斗段', '%d 条' % len(mixed), '、'.join(mixed) +
        '：归在非战斗向表，但机制原文带 〔战斗〕 段',
        '本轮按「非战斗向」处理，不进战斗表；请确认是否要单独落地战斗段')
    ab = []
    for n, r in B.items():
        z = znum(r['转数']) or 1
        for e in (gu[n].get('effects') or []):
            if e.get('type') == 'damage' and e.get('value'):
                cap = C.TIERS[z]['单体'] if z in C.TIERS else 9500
                if e['value'] > cap * 1.5:
                    ab.append({'蛊名': n, '转数': z, '伤害': e['value'], '档位单体': cap})
    add(doubt, 'Q6 数值异常（已裁定）', '%d 条已合理化' % len(RATIONALIZE_LOG),
        '月旋蛊 / 月痕蛊（二转 9,500）、鬼火蛊（二转 950）等，高于同转档位基准',
        'q6：数值填错了按合理化来 —— 按同转 TIERS 基准修正伤害 / 真元 / 冷却')
    doubt.append({'分类': '数值合理化明细', '条目': RATIONALIZE_LOG, '说明': '', '处置': ''})
    add(doubt, 'Q7 延寿折算口径（已裁定）', '按年计入寿元',
        '「增加 10~90 年 / 100 年」等非战斗向延寿蛊：1 年 = ? 游戏日、寿元总量 15~100 岁，'
        '直接折算会大幅改变寿元曲线',
        'q7：延寿年数 × 365 天累加进 lifeBonusDays，leftYears 自动并入寿元总量')
    add(doubt, 'Q8 跨表重名处置（已裁定）', '阴阳转身蛊', '见「冲突」', 'q8：归不可用（只收录）')
    add(doubt, 'Q4 阴阳转身蛊（已裁定）', '1 条', '非战斗向写延寿、不可使用表写作用不详', 'q4：归不可使用')
    add(doubt, 'Q5 非战斗向含战斗段（已裁定）', '%d 条' % len(mixed),
        '按推荐 = 沿用上轮推荐处置：以表归属（非战斗向）为准',
        '〔战斗〕段原文收录进索引登记，不进战斗表')
    add(doubt, 'Q1 旧表独有（已裁定）', '%d 条' % len(oldsolo), '暂定保留', 'q1：继续保留')
    add(doubt, 'Q2 收录/图鉴口径（已裁定）', '640 条', '暂按新表来',
        'q2：图鉴主列表改用修订收录表（阶段2t 生成 修订图鉴数据.json/.js）')

    # D. 数据质量
    trunc = [n for n, r in B.items() if re.search(r'(，|、|消耗\d+点真|冷却\d+回合，)$', r['简介'])]
    add(quality, '简介列截断', '%d 条' % len(trunc), '、'.join(trunc[:12]) + '…：简介列在逗号/半个词处被截断',
        '结算取 〔战斗〕 段完整文本，不受影响')
    comma_num = [n for n, r in B.items() if re.search(r'\d,\d{3}', r['机制原文'])]
    add(quality, '千分位数字', '%d 条' % len(comma_num), '、'.join(comma_num) + '：机制原文含 9,500 格式',
        '编译 num() 去逗号，正常结算')
    nosrc = [n for n, r in (list(B.items()) + list(N.items()) + list(O.items()))
             if '〔来源〕' not in r['机制原文']]
    add(quality, '缺 〔来源〕 标注', '%d 条' % len(nosrc), '、'.join(nosrc[:12]) + '…',
        '收录表留空，不影响落地')
    dash = [n for n, r in (list(B.items()) + list(N.items()) + list(O.items()))
            if r['流派'] in ('—', '待考', '')]
    add(quality, '流派 —/待考', '%d 条' % len(dash), '、'.join(dash[:12]) + '…',
        '按原文保留字符串，图鉴筛选不受影响')
    add(quality, '重复蛊名', '0 条', '三份 CSV 内部及互相之间（除阴阳转身蛊）无重复', '无需处理')

    # E/F. 已落地 / 保留
    def _cnt(lst):
        return len([x for x in lst if not x['分类'].endswith('明细')])

    landed = [
        {'项': '战斗节奏', '值': 'TICK_UNITS 0.2 → 1.0；TRACK_MAX=100、速度值均不变；速度10：2.5s → 0.5s'},
        {'项': '战斗表', '值': '%d 条（战斗向 %d + 旧表保留 %d），effects %d' %
                              (len(gu), len(B), len(KEEP), sum(len(g.get('effects') or []) for g in gu.values()))},
        {'项': '统一收录表', '值': '修订蛊虫收录表.json/.js，%d 条' % len(REV['蛊虫'])},
        {'项': '不可使用只收录', '值': '不可使用蛊虫表.json/.js，%d 条' % len(O)},
        {'项': '非战斗向', '值': '非战斗向蛊虫表.json/.js，%d 条；冒险层 %d 只（有钩子 %d 只）' %
                               (len(N), len(ADV), sum(1 for v in ADV.values() if v.get('kinds')))},
        {'项': 'engine 同源', '值': 'GU_BATTLE 块定点替换 gu/meta；2r 月相八相函数原样保留'},
    ]
    keep = [
        {'项': 'LEGACY 4 只', '值': '月光蛊 / 溪流蛊 / 熊力蛊 / 灵涎蛊：分支保留，数值按新文件同步'},
        {'项': '四至五转收录 318 条', '值': '四至五转蛊虫表.json / 图鉴数据.js 不动'},
        {'项': '1~3 转图鉴 275 条', '值': '蛊虫图鉴.json 不动'},
        {'项': '野怪 57 只 / 90 traits', '值': '怪物战斗表现.json 不动'},
        {'项': '月相八相 / 真元成数 / 施工单 10 项', '值': '阶段 2r 成果全部保留'},
        {'项': '旧表独有 8 条', '值': '见疑问 Q1，本轮保留'},
    ]
    return {
        '版本': '2t/2s', '说明': '阶段2t 用户裁定 + 三份修订版 CSV 落地的疑问 / 落地困难 / 冲突分类汇总',
        '裁定': [{'编号': k, '内容': v} for k, v in RULING.items()],
        '统计': {'冲突': _cnt(conflict), '落地困难': _cnt(hard),
                 '疑问': _cnt(doubt), '数据质量': _cnt(quality),
                 '转数冲突': len(zdiff), '数值冲突': len(vdiff), '退出战斗表': len(exit_battle)},
        '冲突': conflict, '落地困难': hard, '疑问': doubt, '数据质量': quality,
        '已落地': landed, '保留未动': keep,
    }


def render_report(R):
    def table(rows, cols=('分类', '条目', '说明', '处置')):
        h = '| ' + ' | '.join(cols) + ' |\n' + '|---' * len(cols) + '|\n'
        for x in rows:
            if x['分类'].endswith('明细'):
                continue
            cells = []
            for c in cols:
                v = x.get(c, '')
                if isinstance(v, list):
                    v = '、'.join(map(str, v))[:160]
                v = str(v).replace('|', '／').replace('\n', ' ')[:300]
                cells.append(v)
            h += '| ' + ' | '.join(cells) + ' |\n'
        return h

    s = ['# 阶段 2t · 用户裁定 / 疑问 / 落地困难 / 冲突 汇总表', '',
         '## 0. 本轮 8 条裁定（已落地）', '',
         '| 编号 | 裁定 |', '|---|---|']
    for x in R['裁定']:
        s.append('| %s | %s |' % (x['编号'], x['内容'].replace('|', '／')))
    s += ['',
         '> 三份修订版 CSV（战斗向 480 / 非战斗向 116 / 不可使用 45）落地时产生。',
         '> 原则：**同名冲突一律以新文件为准**；不可使用蛊只收录；其余两份正常落地。',
         '> 全量明细（逐条蛊名、数值差异）见 `阶段2s_汇总表.json`。', '',
         '## 速览', '',
         '| 类别 | 条数 |', '|---|---|']
    for k in ('冲突', '落地困难', '疑问', '数据质量'):
        s.append('| %s | %d |' % (k, R['统计'][k]))
    s += ['| 转数冲突（已覆盖） | %d |' % R['统计']['转数冲突'],
          '| 数值/真元/冷却冲突（已覆盖） | %d |' % R['统计']['数值冲突'],
          '| 退出战斗表（只收录/非战斗） | %d |' % R['统计']['退出战斗表'], '',
          '## A. 冲突（已按新文件处置）', '', table(R['冲突']),
          '## B. 落地困难（已提出，未擅自造玩法）', '', table(R['落地困难']),
          '## C. 疑问（需你拍板）', '', table(R['疑问']),
          '## D. 数据质量（不影响结算）', '', table(R['数据质量']),
          '## E. 本轮已落地', '', '| 项 | 值 |', '|---|---|']
    for x in R['已落地']:
        s.append('| %s | %s |' % (x['项'], x['值']))
    s += ['', '## F. 保留未动', '', '| 项 | 值 |', '|---|---|']
    for x in R['保留未动']:
        s.append('| %s | %s |' % (x['项'], x['值']))
    s += ['', '---', '', '生成：`python3 建蛊虫修订表.py`（幂等）。',
          '相关：`docs/游戏玩法与蛊虫效果机制.md`、`docs/阶段2r_施工单落地说明.md`。']
    return '\n'.join(s) + '\n'


def apply_all(verbose=False):
    """供两个旧生成器末尾 hook 调用。"""
    return build_all(verbose=verbose)


if __name__ == '__main__':
    build_all()
    # 阶段2t：直接跑本脚本时也自动叠加合炼 / 材料 / 图鉴（2t 内部幂等重跑 2s）
    try:
        import importlib
        importlib.import_module('建2t合炼与材料').build_all()
    except Exception as _e:
        print('[阶段2t] 叠加跳过：', _e)
