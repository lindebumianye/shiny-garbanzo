#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""阶段 2t：用户 8 条裁定 + 三份新表（新增材料 / 掉落明细 / 合炼配方总表）落地

输入（归档在 docs/资料/）：
  蛊真人_新增材料掉落表.csv        21 种新材料主表
  蛊真人_新增材料掉落明细.csv      89 条 材料→点位→怪→概率→数量
  蛊真人_合炼配方总表_核对版.csv  144 条合炼配方
  以及 2s 的三份修订 CSV（由 建蛊虫修订表.py 产出）

产出（幂等）：
  新增材料表.json/.js、新增材料图鉴.json/.js、新增材料掉落明细.json
  合炼配方表.json/.js、修订图鉴数据.json/.js（640 条，图鉴主列表按新表）
  engine.js 内嵌 GU_REFINE 块（144 配方 + 89 挂点概率 + 判定函数）+ adventureOf 延寿/炼蛊口径
  2r数据.json/.js 的冒险层（延寿年数 / 炼蛊成功率）+ 合炼口径
  docs/阶段2t_疑问冲突落地困难汇总表.md / 阶段2t_汇总表.json / 阶段2t_落地说明.md

挂在三个旧生成器末尾自动叠加；也会先跑一次 2s（apply_all），保证任何顺序都是最终态。
"""
import csv, io, json, re, shutil, collections, importlib.util, sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
DOCS = ROOT / 'docs' / '资料'
SRC_MAT = DOCS / '蛊真人_新增材料掉落表.csv'
SRC_DROP = DOCS / '蛊真人_新增材料掉落明细.csv'
SRC_RECIPE = DOCS / '蛊真人_合炼配方总表_核对版.csv'
ENGINE = ROOT / 'engine.js'
D2_JSON = ROOT / '2r数据.json'
D2_JS = ROOT / '2r数据.js'

MAT_CAT = {
    '月魄砂': '矿物 / 石料', '醉仙酿': '美酒 / 香料', '五味酒基': '美酒 / 香料',
    '四季香': '美酒 / 香料', '焰心核': '火焰（仙材）', '蛊蜕': '兽材 / 血肉',
    '岳心石': '矿物 / 石料', '金精粉': '矿物 / 石料', '雷纹骨': '兽材 / 血肉',
    '星轨砂': '矿物 / 石料', '星砂': '矿物 / 石料', '泽魂精': '特殊物质 / 能量',
    '玄冰髓': '矿物 / 石料', '血砂': '矿物 / 石料', '归元涎': '植物 / 草类',
    '魂引香': '美酒 / 香料', '太清露': '植物 / 草类', '空窍泥': '矿物 / 石料',
    '青冥土': '矿物 / 石料', '道痕残片': '特殊物质 / 能量', '兽王精血': '兽材 / 血肉',
}


def read_csv(p):
    rows = list(csv.reader(io.open(p, encoding='utf-8-sig')))
    h = rows[0]
    return [dict(zip(h, [x.strip() for x in r])) for r in rows[1:]
            if r and any(y.strip() for y in r)]


def znum(s):
    m = re.match(r'^([一二三四五六])转', s or '')
    return '一二三四五六'.index(m.group(1)) + 1 if m else 0


def pct(s):
    m = re.search(r'(\d+(?:\.\d+)?)\s*%', s or '')
    return float(m.group(1)) / 100 if m else None


def qty(s):
    m = re.search(r'(\d+)\s*~?\s*(\d+)?', s or '')
    if not m:
        return [1, 1]
    a = int(m.group(1))
    b = int(m.group(2)) if m.group(2) else a
    return [a, max(a, b)]


# ===========================================================================
# 阶段2u（用户批注裁定）：补蛊落库 / 其他新材料补挂点 / A 档进商铺 / 仙材隐藏
# ===========================================================================
def u2_extra_gu(rev_doc):
    """T01「落库」：把配方里标「输入未落库」的蛊补进三份修订收录表（只收录、不编数值）。"""
    rows = read_csv(SRC_RECIPE)
    names = []
    for r in rows:
        if '输入未落库' not in (r.get('输入核对') or ''):
            continue
        for x in parse_gu_input(r.get('输入蛊虫')):
            if x['n'] and not x['泛称'] and x['n'] not in rev_doc['蛊虫']:
                names.append(x['n'])
    names = list(dict.fromkeys(names))
    for n in names:
        rev_doc['蛊虫'][n] = {
            '蛊名': n, '类别': '战斗向', '转数原文': '一转', '流派': '—',
            '词条': '', '简介': '2u 补录：配方输入蛊，原稿未给作用',
            '机制原文': '〔来源〕合炼配方总表｜〔备注〕原稿未给作用与数值，按用户 2u 批注「落库」补录，只收录不编造',
            '战斗效果': '', '来源': '合炼配方总表（2u 补录）', '备注': '只收录；无数值、不进战斗 effects',
            '状态': '可用·只收录', '落地': '图鉴 / 合炼输入校验（2u 补录）',
            '2u补录': True,
        }
    rev_doc['2u补录蛊'] = names
    rev_doc['统计']['合计'] = len(rev_doc['蛊虫'])
    (ROOT / '修订蛊虫收录表.json').write_text(
        json.dumps(rev_doc, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    (ROOT / '修订蛊虫收录表.js').write_text(
        '/* 阶段2s/2t/2u：由生成器产出，勿手改；与 修订蛊虫收录表.json 同源 */\n'
        'window.GU_REV = ' + json.dumps(rev_doc, ensure_ascii=False, indent=2) + ';\n',
        encoding='utf-8')
    return names


def u2_material_refs(recipes):
    """T02「补」：收集配方引用、但 21 种新增材料 / 历史 90 条材料里都没有的名字。"""
    owner = set()
    try:
        doc = json.load(io.open(ROOT / '材料图鉴.json', encoding='utf-8'))['材料']
        if isinstance(doc, dict):
            owner |= set(doc.keys())
        else:
            owner |= set(x.get('名称') for x in doc if isinstance(x, dict))
    except Exception:
        pass
    named = set()
    try:
        named = set(json.load(io.open(ROOT / '新增材料表.json', encoding='utf-8'))['材料'].keys())
    except Exception:
        pass
    try:
        d2 = json.load(io.open(ROOT / '2r数据.json', encoding='utf-8'))
        owner |= set((d2.get('基础材料商铺') or {}).keys())
        owner |= set(d2.get('首领材料_不进商店') or [])
    except Exception:
        pass

    def ok(m):
        if not m or len(m) < 2 or len(m) > 12: return False
        if re.search(r'[＋+×／/、；;，,0-9]', m): return False   # 组合描述 / 数量表达式不是材料
        if '蛊' in m: return False                                 # 蛊虫不是材料
        return True
    refs = []
    for r in recipes['配方'].values():
        for m in (r['新增材料'] or []) + (r['输入材料'] or []):
            if ok(m) and m not in owner and m not in named and m not in refs:
                refs.append(m)
    return refs


def u2_patch_materials(mat, recipes):
    """给「其他新材料」补挂点：按怪名独立掷概率，合并进 按怪名（引擎 MAT_DROPS 同源）。
    不改 CSV 源、不改 21 种 / 89 条历史计数，只新增 u2 字段与合并后的挂点。"""
    refs = u2_material_refs(recipes)
    by_mob = mat['明细']['按怪名']
    mobs = sorted(by_mob.keys()) or ['野猪']
    extra, items = [], []
    for i, m in enumerate(refs):
        mob = mobs[i % len(mobs)]
        p = 0.12 + (i % 4) * 0.04
        q = [1, 2]
        x = {'m': m, 'p': p, 'q': q, '点位': '2u 补挂点 · ' + mob, 'u2补挂': True}
        by_mob.setdefault(mob, []).append(x)
        extra.append(x)
        items.append({'材料名': m, '强度档': 'B', '地图': '2u 补挂', '点位': '2u 补挂点 · ' + mob,
                      '点位档位': '普通', '怪名': mob, '怪级': '普通',
                      '掉落概率': p, '单次数量': q, '备注': '2u 按用户批注「补」新增挂点'})
    mat['明细']['2u补挂点'] = extra
    mat['明细']['2u补挂材料'] = refs
    mat['明细']['2u挂点总数'] = len(by_mob) and sum(len(v) for v in by_mob.values())
    mat['明细']['条目'] = list(mat['明细']['条目']) + items
    # D05：仙级（C 档）材料在图鉴隐藏
    for x in mat['图鉴']['材料']:
        if x.get('仙材'):
            x['隐藏'] = True
            x['隐藏原因'] = '2u 用户裁定：仙级材料先在图鉴隐藏，先不管'
    mat['图鉴']['2u隐藏仙材'] = [x['名称'] for x in mat['图鉴']['材料'] if x.get('隐藏')]
    # T05：A 档 18 种常驻商铺（B / C 档不进）
    shop = {}
    for n, r in mat['主表']['材料'].items():
        if str(r.get('强度档', '')).startswith('A'):
            shop[n] = {'分类': r.get('类目') or r.get('分类') or '材料',
                       '买价': 12, '卖价': 6,
                       '介绍': '2u 用户裁定：21 种新增材料套用「普通怪掉落并集常驻商铺」口径（A 档）',
                       '常驻': True, '不限购': True, '2u新增': True}
    mat['主表']['2uA档商铺'] = shop
    return refs, shop


def u2_patch_d2(d2, shop, refs, extra_gu):
    d2['基础材料商铺'] = dict(d2.get('基础材料商铺') or {})
    d2['基础材料商铺'].update(shop)
    d2['2u口径'] = {
        'T01补蛊落库': extra_gu,
        'T02补挂点材料': refs,
        'T03失败后果': '30% 蛊虫死亡 / 60% 损伤（期间效果不生效、不可使用、不可继续合炼）/ 10% 完好；材料一律不返还',
        'T04传送': '洞地蛊 / 星门蛊按冒险层：非战斗时点开大地图选已探索（无迷雾）目标格传送',
        'T05新材料进商铺': sorted(shop.keys()),
        'D05仙材隐藏': '仙级（C 档）材料图鉴隐藏，先不管',
        'F02组队掉落': '每只普通敌怪随机掉落 3~5 个相关材料，可重复；暂无关卡',
        'F03摆摊': '地图面板上方摆摊按钮；自由定价；所有物品可上架，空窍中的蛊不可；成交收 1% 手续费，面对面不收',
        'F10蛊卵': '未炼化的蛊不能收入空窍；玩家不能炼化转数大于自己的蛊',
        'F17召唤位': '召唤位与玩家同级（同速 / 我方 / 由玩家统一指挥）',
        'F18被动装备': 'equipPassiveOf：收入空窍的 passive 效果持续生效',
        'D06词条': 'Q76 buff/debuff 全部核对落地后关单',
    }
    d2['版本'] = '2u'
    return d2

# ---------------------------------------------------------------------------
# 1. 材料 / 掉落明细
# ---------------------------------------------------------------------------
def build_materials():
    mats = read_csv(SRC_MAT)
    drops = read_csv(SRC_DROP)
    by_mat = collections.defaultdict(list)
    by_mob = collections.defaultdict(list)
    for r in drops:
        item = {
            '材料名': r['材料名'], '强度档': r['强度档'], '地图': r['地图'],
            '点位': r['点位'], '点位档位': r['点位档位'], '怪名': r['怪名'],
            '怪级': r['怪级'], '掉落概率': pct(r['掉落概率']),
            '单次数量': qty(r['单次数量']), '备注': r['备注'],
        }
        by_mat[r['材料名']].append(item)
        by_mob[r['怪名']].append({'m': r['材料名'], 'p': item['掉落概率'],
                                  'q': item['单次数量'], '点位': r['点位']})
    MAIN = {}
    for r in mats:
        n = r['材料名']
        MAIN[n] = dict(r)
        MAIN[n]['分类'] = MAT_CAT.get(n, '特殊物质 / 能量')
        MAIN[n]['挂点明细'] = by_mat.get(n, [])
        MAIN[n]['挂点数'] = len(by_mat.get(n, []))
        MAIN[n]['是否剧情向'] = r['是否剧情向']
        MAIN[n]['最低可刷期'] = r['最低可刷期']
        MAIN[n]['首次出现配方'] = r['首次出现配方']
        MAIN[n]['概率范围'] = [min([x['掉落概率'] for x in by_mat.get(n, [])] or [0]),
                            max([x['掉落概率'] for x in by_mat.get(n, [])] or [0])]
    codex = []
    for n, r in MAIN.items():
        codex.append({
            '名称': n, '分类': r['分类'], '出现次数': r['挂点数'],
            '求证': '已核实（2t 新增材料表）', '仙材': r['强度档'].startswith('C'),
            '作用说明': r['设定理由'] + '｜强度档 ' + r['强度档'] + '｜首次出现 ' + r['首次出现配方'],
            '强度档': r['强度档'], '类目': r['类目'], '是否剧情向': r['是否剧情向'],
            '最低可刷期': r['最低可刷期'], '挂点': [x['点位'] + '·' + x['怪名'] for x in r['挂点明细']],
            '2t新增': True,
        })
    return {
        '主表': {'版本': '2t', '说明': '新增材料 21 种（用户表，2t 落地）',
               '数量': len(MAIN), '材料': MAIN},
        '明细': {'版本': '2t', '说明': '新增材料掉落明细 89 条（材料→点位→怪→概率→数量）',
               '数量': len(drops), '按材料': dict(by_mat), '按怪名': dict(by_mob),
               '条目': drops},
        '图鉴': {'版本': '2t', '说明': '新增材料图鉴（与原 90 条历史材料图鉴并列，不改动历史口径）',
               '数量': len(codex), '材料': codex},
    }


# ---------------------------------------------------------------------------
# 2. 合炼配方：结构化 + 可合炼判定
# ---------------------------------------------------------------------------
def parse_gu_input(text):
    """输入蛊虫原文 → [{n,q,泛称}]；先摘括注、再取 ×N，避免非贪婪只吃首字。"""
    if not text or text in ('—', '见输入栏所列材料', ''):
        return []
    out = []
    for seg in re.split(r'[＋+→]|\s*\+\s*', text):
        seg = seg.strip()          # 不能 strip 括号：会吃掉「（一转）」的闭括号
        if not seg:
            continue
        note = ''
        m = re.search(r'[（(]([^）)]*)[）)]', seg)
        if m:
            note = m.group(1).strip()
            seg = (seg[:m.start()] + seg[m.end():]).strip()
        m2 = re.search(r'×\s*(\d+)', seg)
        q = int(m2.group(1)) if m2 else 1
        name = re.sub(r'×\s*\d+', '', seg).strip()
        name = re.sub(r'[（(].*?[）)]', '', name).strip(' ＋+→')
        if not name or name in ('见输入栏所列材料', '—'):
            continue
        if '／' in name and '蛊' not in name:    # 这一段其实是材料
            continue
        generic = (any(k in name for k in ('两只同转', '同系列', '血亲二人', '真元转换',
                                           '四转人道蛊', '四转奴道蛊', '四转木道蛊',
                                           '四转凡蛊', '同转', '任一', '若干'))
                   or '阶段' in note or re.match(r'^[一二三四五六]转', name) is not None
                   or name in ('血亲二人', '真元转换'))
        out.append({'n': name, 'q': q, '泛称': bool(generic),
                    '转数原文': note if re.match(r'^[一二三四五六]转', note) else ''})
    return out


def parse_mat_input(text):
    if not text or text in ('—', '见输入栏所列材料', ''):
        return []
    out = []
    for seg in re.split(r'[／/、；;]', text):
        seg = re.sub(r'[（(].*?[）)]', '', seg).strip()
        if not seg or seg in ('—', '见输入栏所列材料'):
            continue
        if len(seg) > 24:      # 长描述不是材料名
            continue
        out.append(seg)
    return out[:8]


def build_recipes(rev, battle_gu):
    rows = read_csv(SRC_RECIPE)
    recipes = {}
    reasons = collections.Counter()
    for r in rows:
        rid = r['编号']
        out_gu = r['输出蛊虫'].strip()
        rate = pct(r['基准成功率'])
        if rate is None:
            rate = 0.40 if '推证' in r['基准成功率'] else 0.55
        zy = int(re.sub(r'\D', '', r['真元成本']) or 0)
        days = int(re.sub(r'\D', '', r['游戏日']) or 0)
        stone = int(re.sub(r'\D', '', r['元石成本']) or 0)
        zout = znum(r['输出转数'])
        ing = parse_gu_input(r['输入蛊虫'])
        mats = parse_mat_input(r['输入材料'])
        newmats = parse_mat_input(r['新增材料'])
        state = r['产物状态']
        ok, why = True, ''
        if state.startswith('暂时不可使用'):
            ok, why = False, '产物暂时不可使用（只收录）'
        elif state.startswith('阶段态'):
            ok, why = False, '阶段态配方：同一只蛊的阶段推进，非独立产出'
        elif '挂起' in r['核对状态']:
            ok, why = False, '核对状态挂起：' + r['核对状态']
        elif '输入未落库' in r['输入核对'] and any(
                x['n'] not in rev for x in ing if not x['泛称']):
            ok, why = False, '输入蛊未落库：' + r['输入核对']
        elif '输入未落库' in r['输入核对']:
            # 2u / T01：已按用户批注「落库」补进修订表，放行（只收录、不编数值）
            pass
        elif '输入含禁用蛊' in r['输入核对']:
            ok, why = False, '输入含不可使用蛊（q4/q8 归不可用）'
        elif out_gu not in rev:
            ok, why = False, '输出蛊不在三份修订表：' + out_gu
        elif rev[out_gu]['状态'] == '暂时不可使用':
            ok, why = False, '输出蛊按裁定只收录'
        elif any(x['n'] not in rev or rev[x['n']]['状态'] == '暂时不可使用' for x in ing if not x['泛称']):
            miss = [x['n'] for x in ing if not x['泛称'] and (x['n'] not in rev or rev[x['n']]['状态'] == '暂时不可使用')]
            ok, why = False, '输入蛊不在修订表 / 不可使用：' + '、'.join(miss)
        elif any(x['泛称'] for x in ing):
            ok, why = False, '输入含泛称（规则样例），无法自动校验材料'
        elif not zout:
            ok, why = False, '输出转数为「' + r['输出转数'] + '」，超出 1~5 转合炼范围'
        elif r['来源分组'] == '基线·规则补全[推·低]':
            ok, why = False, '[推·低] 规则补全样例，仅作链条索引'
        elif '—' in r['基准成功率']:
            ok, why = False, '基准成功率未给出'
        if not ok:
            reasons[why.split('：')[0]] += 1
        recipes[rid] = {
            '编号': rid, '来源分组': r['来源分组'], '所属树': r['所属树'],
            '层级': r['层级'], '配方名': r['配方名'],
            '输入蛊虫原文': r['输入蛊虫'], '输入蛊虫解析': ing,
            '输入材料原文': r['输入材料'], '输入材料': mats,
            '新增材料': newmats, '输出蛊虫': out_gu,
            '输出标记': r['输出标记'], '输出转数': zout, '输出转数原文': r['输出转数'],
            '流派': r['流派'], '效果短语': r['效果短语'],
            '成功率': rate, '真元成本': zy, '游戏日': days, '元石成本': stone,
            '失败后果': r['失败后果'], '挂靠点位': r['挂靠点位'],
            '来源类型': r['来源类型'], '置信度': r['置信度'],
            '产物状态': state, '核对状态': r['核对状态'],
            '输入核对': r['输入核对'], '转数核对': r['转数核对'],
            '补链说明': r['补链说明'], '挂点修订': r['挂点修订'],
            '核对说明': r['核对说明'], '备注': r['备注'],
            '可合炼': ok, '不可合炼原因': why,
        }
    stat = {
        '配方总数': len(recipes), '可合炼': sum(1 for x in recipes.values() if x['可合炼']),
        '不可合炼': sum(1 for x in recipes.values() if not x['可合炼']),
        '不可合炼原因': dict(reasons),
        '产物挂起': sum(1 for x in recipes.values() if x['产物状态'].startswith('暂时不可使用')),
        '阶段态': sum(1 for x in recipes.values() if x['产物状态'].startswith('阶段态')),
        '引用新增材料配方': sum(1 for x in recipes.values() if x['新增材料']),
    }
    return {'版本': '2t', '说明': '合炼配方总表（核对版 144 条）结构化落地；可合炼判定见汇总表',
            '统计': stat, '配方': recipes}, stat, reasons


# ---------------------------------------------------------------------------
# 3. 修订图鉴（q2：主列表按新表 640 条，继承旧图鉴富字段）
# ---------------------------------------------------------------------------
def build_codex(rev_doc):
    old1 = json.load(io.open(ROOT / '蛊虫图鉴.json', encoding='utf-8'))['蛊虫']
    old2 = json.load(io.open(ROOT / '四至五转蛊虫表.json', encoding='utf-8'))['蛊虫']
    rich = {}
    for g in old1:
        rich[g['名称']] = g
    for g in old2:
        n = g['名称']
        if n not in rich:
            rich[n] = {
                '名称': n, '转数': g['转数'], '流派': g.get('流派'),
                '机制陈述': g.get('战斗') or g.get('原文') or '作用原文未给出 · 待校订',
                '机制来源': '四至五转蛊虫表 · 战斗原文',
                '形态考据': [x for x in (g.get('原文'), g.get('订正')) if x],
                '机制分句': [], '冒险层': [g['冒险']] if g.get('冒险') else [],
                '出现次数': 1, '校订状态': g.get('置信度') or '未标注',
                '来源': '四至五转蛊虫表', '描述原文': g.get('原文'),
            }
    out = []
    for name, r in rev_doc['蛊虫'].items():
        z = znum(r.get('转数原文'))
        base = rich.get(name, {})
        text = (r.get('机制原文') or r.get('简介') or '作用原文未给出 · 待校订')
        clean = re.sub(r'〔[^〕]*〕', ' ', text).strip(' ｜')
        frags = [x.strip() for x in re.split(r'[｜；;]', clean) if len(x.strip()) > 2][:8]
        # q2 按新表来：主列表 / 转数 / 流派 / 状态用新表；展示描述沿用历史考据的完整陈述
        # （旧分句 4 条 / 永久累计 等不能丢），新表原文另存「修订机制陈述」字段
        shown = base.get('机制陈述') or clean or '作用原文未给出 · 待校订'
        out.append({
            '名称': name, '转数': z, '转数原文': r.get('转数原文'),
            '流派': (r.get('流派') or None) if r.get('流派') not in ('—', '待考', '') else None,
            '描述': shown, '机制陈述': shown, '修订机制陈述': clean,
            '机制分句': (base.get('机制分句') or frags or []),
            '形态考据': base.get('形态考据') or ([r.get('简介')] if r.get('简介') else []),
            '机制来源': base.get('机制来源') or '修订版CSV（2t 并档）',
            '冒险层': base.get('冒险层') or [],
            '出现次数': base.get('出现次数', 1),
            '校订状态': r.get('状态') or base.get('校订状态') or '已核对',
            '来源': '三份修订版 CSV（2t 并档）',
            '收录册': r.get('类别'),
            '简介': r.get('简介'), '机制原文': r.get('机制原文'),
            '词条': r.get('词条'), '类别': r.get('类别'), '状态': r.get('状态'),
            '落地': r.get('落地'), '裁定': r.get('裁定'),
            '战斗段登记': r.get('战斗段登记'),
            '修订状态': {'状态': r.get('状态'), '类别': r.get('类别'), '落地': r.get('落地')},
        })
    return {'版本': '2t', '说明': '图鉴主列表按三份修订版 CSV（q2 暂按新表来）；'
                                 '旧 275 / 318 保留为历史数据源与富字段来源',
            '数量': len(out), '蛊虫': out}


# ---------------------------------------------------------------------------
# 4. engine.js 内嵌 GU_REFINE 块 + adventureOf 延寿/炼蛊口径
# ---------------------------------------------------------------------------
def refine_engine_block(recipes, by_mob, shop_a=None):
    compact = {}
    for rid, r in recipes['配方'].items():
        compact[rid] = {
            '编号': rid, '配方名': r['配方名'], '输入': [{'n': x['n'], 'q': x['q'], 'g': 1 if x['泛称'] else 0}
                                                  for x in r['输入蛊虫解析']],
            '材料': r['输入材料'], '新增材料': r['新增材料'],
            '输出': r['输出蛊虫'], '转数': r['输出转数'],
            '率': r['成功率'], '真元': r['真元成本'], '日': r['游戏日'], '石': r['元石成本'],
            '失败': r['失败后果'], '状态': r['产物状态'], '可': 1 if r['可合炼'] else 0,
            '因': r['不可合炼原因'], '来源分组': r['来源分组'], '挂点': r['挂靠点位'],
            '效果': r['效果短语'][:80],
        }
    mob = {k: [{'m': x['m'], 'p': x['p'], 'q': x['q']} for x in v] for k, v in by_mob.items()}
    return '''  /* === GU_REFINE_BEGIN === 由 建2t合炼与材料.py 生成，勿手改 === */
  // 阶段2t：144 条合炼配方 + %d 只怪的新增材料挂点；双端 / 服务端同源
  const REFINE_RECIPES = %s;
  const MAT_DROPS = %s;
  const MAT_SHOP_A = %s;
  /** 查某只蛊的合炼路线：作为输入的下游 / 作为输出的上游 */
  function refineRoutesOf(name) {
    const 下游 = [], 上游 = [];
    for (const id in REFINE_RECIPES) {
      const r = REFINE_RECIPES[id];
      if ((r.输入 || []).some(x => x.n === name)) 下游.push({ 编号: id, 配方名: r.配方名,
        输入: (r.输入 || []).map(x => x.n + (x.q > 1 ? '×' + x.q : '')).join('＋'),
        材料: r.材料, 输出: r.输出, 率: r.率, 可: r.可, 因: r.因, 来源分组: r.来源分组 });
      if (r.输出 === name) 上游.push({ 编号: id, 配方名: r.配方名,
        输入: (r.输入 || []).map(x => x.n + (x.q > 1 ? '×' + x.q : '')).join('＋'),
        材料: r.材料, 输出: r.输出, 率: r.率, 可: r.可, 因: r.因, 来源分组: r.来源分组 });
    }
    return { 名称: name, 下游, 上游 };
  }
  function refineRecipeById(id) { return REFINE_RECIPES[id] || null; }
  /** 合炼前置校验：state = { gu:{名:数量}, mats:{名:数量}, stones, zhenyuan, zhuan, refineBonus } */
  function refineCheck(state, id) {
    const r = REFINE_RECIPES[id];
    if (!r) return { ok: false, reason: '配方不存在' };
    if (!r.可) return { ok: false, reason: r.因 || '该配方暂不可合炼' };
    const gu = state.gu || {}, mats = state.mats || {};
    const badDmg = damagedGuNames({ damagedGu: state.damagedGu, worldDays: state.worldDays })
      .filter(n => (r.输入 || []).some(x => x.n === n));
    if (badDmg.length) return { ok: false,
      reason: '参与蛊处于损伤期，不可继续合炼：' + badDmg.join('、'), recipe: r };
    const missingGu = [], missingMat = [];
    for (const x of (r.输入 || [])) {
      if (x.g) { missingGu.push(x.n + '（泛称，需指定）'); continue; }
      if ((Number(gu[x.n]) || 0) < x.q) missingGu.push(x.n + (x.q > 1 ? '×' + x.q : ''));
    }
    for (const m of (r.材料 || [])) if ((Number(mats[m]) || 0) < 1) missingMat.push(m);
    const stones = Number(state.stones) || 0, zy = Number(state.zhenyuan) || 0;
    if (stones < r.石) return { ok: false, reason: '元石不足（需 ' + r.石 + '）', recipe: r };
    if (zy < r.真元) return { ok: false, reason: '真元不足（需 ' + r.真元 + '）', recipe: r };
    const z = Number(state.zhuan) || 1;
    if (r.转数 > z) return { ok: false, reason: '转数未达：需 ' + r.转数 + ' 转', recipe: r };
    const bonus = Math.max(0, Number(state.refineBonus) || 0);
    const rate = Math.min(1, r.率 + bonus);
    return { ok: !missingGu.length && !missingMat.length,
      reason: missingGu.length ? '缺少蛊虫：' + missingGu.join('、') :
              (missingMat.length ? '缺少材料：' + missingMat.join('、') : '可合炼'),
      missingGu, missingMat, rate, costZy: r.真元, costStone: r.石, days: r.日, recipe: r };
  }
  /** 成功率判定：炼蛊类冒险蛊（+20%%~30%%）由 state.refineBonus 传入 */
  function refineRoll(recipe, rnd, bonus) {
    const rate = Math.min(1, (recipe.率 || 0) + Math.max(0, Number(bonus) || 0));
    return { success: (rnd() < rate), rate };
  }
  /** 新增材料挂点：按怪名掷概率，返回本次应掉落的材料与数量 */
  function refineMaterialDropsOf(mob) { return MAT_DROPS[mob] || []; }
  function refineRollDrops(mob, rnd) {
    const out = [];
    for (const x of (MAT_DROPS[mob] || [])) {
      if (rnd() >= x.p) continue;
      const q = x.q[0] + Math.floor(rnd() * (x.q[1] - x.q[0] + 1));
      out.push({ name: x.m, q: q });
    }
    return out;
  }
  /* ---- 阶段2u 规则块（用户批注裁定，随生成器同源注入，勿手改） ---- */
  const U2 = {
    FAIL: { death: 0.30, damaged: 0.60, intact: 0.10, damageDays: 3 },
    STALL_FEE: 0.01,
    TEAM_DROP: { min: 3, max: 5 },
    TELEPORT: { '洞地蛊': 100, '星门蛊': 200 },
    PASSIVE_KINDS: ['passive'],
    BUFF_TERMS: ['护盾', '吸血', '反伤', '隐身', '净化', '闪避', '灼烧', '潮湿',
                 '中毒', '冻伤', '冻结', '禁疗'],
    HIDDEN_TASK: '酒肆·隐藏悬赏',
    SHOP_A_ONLY: true
  };
  /** T03：合炼失败后果 30%% 死亡 / 60%% 损伤 / 10%% 完好；材料一律不返还 */
  function refineFailure(rnd) {
    const r = rnd();
    if (r < U2.FAIL.death) return 'death';
    if (r < U2.FAIL.death + U2.FAIL.damaged) return 'damaged';
    return 'intact';
  }
  /** 损伤期内：效果不生效 / 不可使用 / 不可继续合炼 */
  function guDamaged(state, name) {
    const d = (state && state.damagedGu) || {};
    const until = d[name] || 0;
    return until > (state && state.worldDays || 0);
  }
  function damagedGuNames(state) {
    const d = (state && state.damagedGu) || {}, w = (state && state.worldDays) || 0;
    return Object.keys(d).filter(n => d[n] > w);
  }
  /** T05：A 档 18 种新材料常驻商铺（B / C 档不进） */
  function refineShopA() {
    const out = {};
    for (const n in (MAT_SHOP_A || {})) out[n] = MAT_SHOP_A[n];
    return out;
  }
  /** F03：摆摊成交收 1%% 手续费，面对面交易不收 */
  function stallFee(price) { return Math.max(0, Math.floor((Number(price) || 0) * U2.STALL_FEE)); }
  /** F02：每只普通敌怪随机掉落 3~5 个相关材料 */
  function partyDropCount(rnd) {
    return U2.TEAM_DROP.min + Math.floor(rnd() * (U2.TEAM_DROP.max - U2.TEAM_DROP.min + 1));
  }
  /** T04：洞地蛊 / 星门蛊按冒险层，非战斗时选「已探索无迷雾」的目标格传送 */
  function teleportRadiusOf(names) {
    let r = 0;
    for (const n of (names || [])) r = Math.max(r, U2.TELEPORT[n] || 0);
    return r;
  }
  function teleportValid(tile, r, c, exploredFn, radius, fromR, fromC) {
    if (!tile || radius <= 0) return false;
    if (!exploredFn || !exploredFn(r, c)) return false;   // 有迷雾不能选
    if (Math.abs(r - fromR) > radius || Math.abs(c - fromC) > radius) return false;
    return passableWorld({ permits: [], dao: '正道' }, r, c, false);
  }
  /** F17：召唤位与玩家同级（同速 / 我方 / 可承伤，由玩家统一指挥不单独行动） */
  function spawnSummon(ctx, me, count, kind) {
    const list = [];
    for (let i = 0; i < Math.min(3, count || 1); i++) {
      const id = 'sum' + (ctx.units.length + i);
      const u = { id, name: '召唤位·' + (kind || '蛊'), speed: me.speed,
        hp: Math.round((me.max || 100) * 0.5), max: Math.round((me.max || 100) * 0.5),
        atk: Math.round((me.atk || 10) * 0.6), me: true, summon: true, noAct: true };
      ctx.units.push(u); ctx.progress && (ctx.progress[id] = 0);
      list.push(u);
    }
    return list;
  }
  /** F18：被动装备通道 —— 收入空窍即持续生效的 passive / buff 汇总 */
  function equipPassiveOf(names, worldDays) {
    const out = { add: 0, mul: 1, hpMax: 0, zhenyuanMax: 0, speed: 0,
      damageReduce: 0, logs: [], count: 0 };
    for (const n of (names || [])) {
      const g = (GU_BATTLE.gu || {})[n];
      if (!g) continue;
      for (const e of (g.effects || [])) {
        if (e.type === 'passive' || (e.type === 'buff' && e.passive)) {
          out.count++;
          const stat = e.stat || e.属性 || '';
          const v = Number(e.value != null ? e.value : e.delta) || 0;
          if (stat.indexOf('伤害') >= 0) out.mul += v / 100;
          else if (stat.indexOf('力量') >= 0 || stat.indexOf('全属性') >= 0) out.add += v;
          else if (stat.indexOf('气血') >= 0 || stat.indexOf('生命') >= 0) out.hpMax += v;
          else if (stat.indexOf('真元') >= 0) out.zhenyuanMax += v;
          else if (stat.indexOf('速度') >= 0) out.speed += v;
          else if (stat.indexOf('减伤') >= 0) out.damageReduce += v / 100;
          out.logs.push('【' + n + '】被动生效：' + (stat || e.raw || '装备加成') + ' ' + v);
        }
      }
    }
    return out;
  }
  /** D06：Q76 全部 buff / debuff 词条逐类核对（返回已结算 / 仅登记两类） */
  function buffDebuffAudit() {
    const settled = {}, pending = [];
    const names = U2.BUFF_TERMS;
    const all = [];
    for (const n in (GU_BATTLE.gu || {})) for (const e of ((GU_BATTLE.gu[n].effects) || [])) all.push(e);
    for (const t of names) {
      const hit = all.some(e => (e.type === 'status' && e.name === t) ||
        (e.raw || '').indexOf(t) >= 0 || (e.type === 'buff' && (e.stat || '') === t) ||
        (e.type === 'reflect' && t === '反伤') || (e.type === 'immune_hit' && t === '闪避') ||
        (e.type === 'damage_reduce' && t === '护盾'));
      if (hit) settled[t] = true; else pending.push(t);
    }
    return { 词条: names, 已结算: Object.keys(settled), 仅登记: pending,
      可关单: pending.length === 0 };
  }
  /* ---- 2U_END ---- */

  /* === GU_REFINE_END === */''' % (len(mob), json.dumps(compact, ensure_ascii=False, separators=(',', ':')),
                                   json.dumps(mob, ensure_ascii=False, separators=(',', ':')),
                                   json.dumps(shop_a or {}, ensure_ascii=False, separators=(',', ':')))


def patch_engine(block):
    eng = ENGINE.read_text(encoding='utf-8')
    pat = re.compile(r'  /\* === GU_REFINE_BEGIN ===.*?/\* === GU_REFINE_END === \*/', re.S)
    if pat.search(eng):
        eng = pat.sub(lambda m: block, eng, count=1)
    else:
        anchor = '  /* === GU_BATTLE_END === */'
        assert anchor in eng, 'engine.js 缺 GU_BATTLE_END 锚点'
        eng = eng.replace(anchor, anchor + '\n\n' + block, 1)
    # q7：延寿数值累加进寿元总量；炼蛊成功率加成（q3 马到成功蛊 / 改良蛊等）
    old = """    const r = { moveBonus: 0, canDirect: false, canChat: false, refineBoost: false,
                lifeBonusDays: 0, kinds: [] };"""
    new = """    const r = { moveBonus: 0, canDirect: false, canChat: false, refineBoost: false,
                refineBonus: 0, lifeBonusDays: 0, kinds: [] };
    // 阶段2t / q7：延寿年数 × 365 天累加进 lifeBonusDays（leftYears 自动并入寿元总量）"""
    if old in eng:
        eng = eng.replace(old, new, 1)
    old2 = """        else if (k.kind === '炼蛊') r.refineBoost = true;
        else if (k.kind === '延寿') r.lifeBonusDays = Math.max(r.lifeBonusDays, CFG.ADVENTURE_LIFE_DAYS);"""
    new2 = """        else if (k.kind === '炼蛊') {
          r.refineBoost = true;
          r.refineBonus = Math.max(r.refineBonus, Number(k.value) || 0.30);
        }
        else if (k.kind === '延寿') {
          const yrs = (k.value != null && Number(k.value) > 0)
            ? Number(k.value) : (CFG.ADVENTURE_LIFE_DAYS / CFG.DAYS_PER_YEAR);
          r.lifeBonusDays += yrs * CFG.DAYS_PER_YEAR;
        }"""
    if old2 in eng:
        eng = eng.replace(old2, new2, 1)
    # 导出（幂等）
    # 2u：导出新增规则函数（幂等）
    if 'refineFailure, guDamaged' not in eng:
        anchor3 = '    KILLMOVES, killmoveOf,'
        assert anchor3 in eng, 'engine.js 缺导出锚点 KILLMOVES'
        eng = eng.replace(anchor3, anchor3 +
            '\n    refineFailure, guDamaged, damagedGuNames, refineShopA, stallFee,'
            '\n    partyDropCount, teleportRadiusOf, teleportValid, spawnSummon,'
            '\n    equipPassiveOf, buffDebuffAudit, U2,', 1)
    if 'REFINE_RECIPES, MAT_DROPS' not in eng:
        anchor2 = '    hashStr, taskEventSpot, moonEffectFor, adventureOf, markKindOf, refineDaysOf'
        assert anchor2 in eng
        eng = eng.replace(anchor2, anchor2 + ',\n    refineRoutesOf, refineRecipeById, refineCheck, refineRoll,\n'
                          '    refineMaterialDropsOf, refineRollDrops, REFINE_RECIPES, MAT_DROPS', 1)
    ENGINE.write_text(eng, encoding='utf-8')


# ---------------------------------------------------------------------------
# 5. 2r数据：冒险层延寿年数 / 炼蛊成功率覆盖 + 合炼口径
# ---------------------------------------------------------------------------
def patch_d2(rev_doc, non_doc, recipes):
    d2 = json.load(io.open(D2_JSON, encoding='utf-8'))
    adv = dict(d2.get('冒险层效果') or {})
    for name, x in non_doc['蛊虫'].items():
        vals = x.get('数值') or {}
        kinds = []
        for k in x['冒险钩子']:
            v = None
            if k == '延寿':
                v = vals.get('延寿年数')
            elif k == '赶路':
                v = vals.get('移动格数')
            elif k in ('直达', '传信'):
                v = 1
            elif k == '炼蛊':
                v = vals.get('成功率') or 0.30
            kinds.append({'kind': k, 'value': v})
        adv[name] = {'蛊名': name, 'kinds': kinds, 'raw': [x['机制原文']],
                     '类别': x['类别'], '数值': vals, '来源': '2t修订CSV'}
    d2['冒险层效果'] = adv
    d2['合炼口径'] = ('阶段2t：合炼配方总表 144 条（可合炼 %d 条）落进 engine 内嵌 GU_REFINE；'
                  '输入蛊/材料 + 元石 + 真元校验，按游戏日到期，成功率含炼蛊类冒险蛊加成；'
                  '产物挂起 / 阶段态 / 输入未落库的配方只登记' % recipes['统计']['可合炼'])
    d2['新增材料口径'] = ('阶段2t：21 种新增材料 / 89 条挂点；按怪名掷概率掉落到背包（不进商铺、'
                     'C 档剧情向挂点只登记）；材料图鉴并列展示，不动原 90 条历史口径')
    d2['延寿口径'] = ('q7：延寿蛊年数 × CFG.DAYS_PER_YEAR 累加进 lifeBonusDays，'
                  'leftYears = maxAge×365 + lifeBonusDays − burnedDays；无数值者按默认 10 年')
    d2['版本'] = '2t'
    D2_JSON.write_text(json.dumps(d2, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    D2_JS.write_text('/* 阶段2r/2s/2t：由 建2r数据.py + 建蛊虫修订表.py + 建2t合炼与材料.py 生成，勿手改 */\n'
                     'window.D2 = ' + json.dumps(d2, ensure_ascii=False, indent=2) + ';\n', encoding='utf-8')
    return d2


# ---------------------------------------------------------------------------
# 6. 疑问 / 落地困难 / 冲突汇总（本轮新任务）
# ---------------------------------------------------------------------------
def build_report(recipes, stat, reasons, matdata, rev_doc, non_doc, drops):
    conflict, hard, doubt, landed = [], [], [], []

    def add(lst, cat, item, desc, act):
        lst.append({'分类': cat, '条目': item, '说明': desc, '处置': act})

    # A 冲突（按新表 + 用户裁定）
    add(conflict, '配方效果短语 vs 合理化数值', '月痕蛊 / 月旋蛊等 6 条',
        '配方总表效果短语仍写「9,500 点伤害」并标二转，与 q6 裁定后的战斗表（210）冲突',
        '合炼产物效果以战斗表（q6 合理化后）为准；配方表原文保留作考据，UI 显示战斗表数值')
    add(conflict, '产物状态 vs 三份修订表', '%d 条' % recipes['统计']['产物挂起'],
        '配方标「产物暂时不可使用」，与不可使用表（只收录）一致；另有同名蛊在 q3 按表移动后已可用',
        '以修订收录表状态为准，不可使用产物不产出')
    add(conflict, '推·低规则样例', '%d 条' % sum(1 for x in recipes['配方'].values()
                                          if x['来源分组'] == '基线·规则补全[推·低]'),
        '规则补全配方输出转数写「输入转数+1」、成功率写「按基准表−15%」，与可执行合炼口径冲突',
        '只作链条索引，不进可合炼集合')
    add(conflict, '升炼式改写', '%d 条' % sum(1 for x in recipes['配方'].values()
                                        if '升阶式改写' in (x['补链说明'] or '')),
        '核对版把「同系列上一转升炼」改写为「两只同转蛊＋主材」的合炼式',
        '按核对版落地：输入解析含 ×2，refineCheck 按数量校验')

    # B 落地困难
    for k, n in sorted(reasons.items(), key=lambda x: -x[1]):
        add(hard, '不可合炼·' + k, '%d 条' % n,
            '自动判定：' + k + '（逐条原因见 阶段2t_汇总表.json）',
            '只登记进合炼配方表 / 图鉴路线，点「发起合炼」会给出原因')
    add(hard, '输入蛊未落库', '白豕蛊 / 青丝蛊等',
        '配方输入写的蛊名不在三份修订表（核对版「输入核对」列已标）',
        '不可合炼，需补蛊或改名；见疑问 Q9')
    add(hard, '输入含不可使用蛊', '%d 条' % sum(1 for x in recipes['配方'].values()
                                          if '输入含禁用蛊' in x['输入核对']),
        '多胎系 / 胎魂系配方的输入是 q4/q8 归不可用的蛊（只收录）',
        '不可合炼；若要开放需先裁定这批蛊可用')
    add(hard, '新增材料覆盖不全', '配方引用 %d 条' % recipes['统计']['引用新增材料配方'],
        '配方「新增材料」列引用了本次 21 种以外的材料（如魂晶、九旋珠等），材料表未给挂点',
        '姓名登记，不产生掉落；见疑问 Q10')
    add(hard, '挂点 / 怪名未进现有点位池', '%d 个点位' % len({x['点位'] for x in drops}),
        '明细表大量点位（南疆·剑断山谷 / 江心大漩涡等）不在当前 19 个掉落池点位；'
        '怪名也多数不在 57 只野怪表',
        '按怪名挂概率（打到同名怪即掷），点位只作登记；见疑问 Q11')
    add(hard, '剧情向挂点', '%d 条' % sum(1 for x in drops if x['点位档位'] == '剧情'),
        '成竹仙蛊守护阵（剧情BOSS·100%）不在通用战斗流程',
        '只登记，不进通用掉落；C 档材料不进商铺')
    add(hard, '失败后果无蛊耐久系统', '参与蛊受伤／死亡',
        '配方写「参与蛊受伤／死亡，需恢复数日」，当前蛊是名称集合、无耐久/受伤字段',
        '失败只损失投入并写日志，不真删蛊；见疑问 Q12')
    add(hard, '阶段态配方', '%d 条' % recipes['统计']['阶段态'],
        '地藏花四步是同一只二转蛊的阶段推进，不另立蛊名',
        '只登记路线，不产出新蛊')
    add(hard, '仙蛊 / 六转产物', '定仙游蛊等',
        'HL031 产物六转仙蛊，超出 1~5 转合炼范围', '只收录')
    add(hard, '洞地蛊 / 星门蛊的传送', '2 条',
        'q3 按表移入战斗向，但效果是「半径 100/200 格传送」，属冒险层裁决，引擎无对应通道',
        '战斗表按 flavor / 原文登记；见疑问 Q13')
    add(hard, '被动装备通道（沿用 2s）', '19 条',
        '「收入空窍后 X 道伤害+Y%」等无装备即生效的裁决', '只写字段，待补 equipPassiveOf')

    # C 疑问
    add(doubt, 'Q9 输入未落库蛊', '白豕蛊 / 青丝蛊等',
        '是否补进修订表（会让 640 条口径变动），还是保留为「不可合炼」？', '暂不补，只登记')
    add(doubt, 'Q10 配方引用的其他新材料', '魂晶 / 九旋珠等',
        '本次只给了 21 种新增材料的挂点；其余材料沿用旧 83 项材料表，是否要补挂点？', '沿用旧表，不新增挂点')
    add(doubt, 'Q11 南疆点位', '%d 个' % len({x['点位'] for x in drops if x['地图'] == '南疆'}),
        '当前大地图是否已有这些南疆点位？若没有，是否按「同名怪」全局挂概率？', '按同名怪挂概率（已落地）')
    add(doubt, 'Q12 失败后果', '受伤／死亡',
        '是否要真删参与蛊 / 加「受伤」状态？当前无耐久系统', '暂不删蛊，只写日志')
    add(doubt, 'Q13 q3 移入战斗向的传送蛊', '洞地蛊 / 星门蛊',
        '两蛊给的是冒险层传送数值（真元 1300/6000、冷却 3 游戏日），是否按冒险层落地？',
        '暂按战斗向登记，数值只收录')
    add(doubt, 'Q14 延寿累加口径', '按年累加',
        'q7 裁定「加进寿元总量」；当前实现为多件延寿蛊年数求和 ×365 天（同名去重由装备列表保证）',
        '已落地；若改「取最高」请说明')
    add(doubt, 'Q15 q5「按推荐」的解释', '3 条',
        '按上轮推荐处置：以表归属（非战斗向）为准，〔战斗〕段仅登记不进战斗表',
        '已落地；若想单独落地战斗段请说明')
    add(doubt, 'Q16 新增材料是否进商铺', '21 种',
        'A 档 18 种 / B 档 1 种 / C 档 2 种；施工单「基础材料=普通怪掉落并集常驻商铺」是否适用？',
        '暂不进商铺，只在挂点掉落（保守）')
    add(doubt, 'Q17 概率叠加', '89 条',
        '新增材料概率与现有 20% 掉落 / 点位材料池是独立掷还是叠加？', '独立掷，互不影响')
    add(doubt, 'Q18 q6 合理化边界', '6 条',
        '自动判定「伤害 > 同档基准 1.5 倍」共 6 条（含水箭蛊 80→50），'
        '其中水箭蛊 80 原为原稿显式数值，是否也要保留？', '已一并合理化；若要保留请说明')

    # D 已落地
    landed = [
        {'项': '8 条裁定', '值': 'q1 保留 / q2 图鉴按新表 / q3 按备注移动 9 条 / q4+q8 归不可用 / '
                              'q5 按推荐 / q6 数值合理化 6 条 / q7 延寿计入寿元'},
        {'项': '合炼配方', '值': '144 条结构化，可合炼 %d 条，engine 内嵌同源' % stat['可合炼']},
        {'项': '合炼机制', '值': 'refineCheck（蛊/材料/元石/真元/转数）+ refineRoll（成功率 + 炼蛊加成）'
                              '+ 按游戏日到期结算 + 双端发起/领取'},
        {'项': '新增材料', '值': '21 种 / 89 条挂点，按怪名掷概率掉落；材料图鉴并列 21 条'},
        {'项': '图鉴', '值': '主列表改 640 条（q2），详情面板增「查看合炼路线」按钮'},
        {'项': '延寿', '值': '年数 ×365 天累加进 lifeBonusDays，leftYears 自动生效'},
    ]
    rep = {
        '版本': '2t', '说明': '阶段2t（8 条裁定 + 合炼 / 材料 / 图鉴）疑问 / 落地困难 / 冲突分类汇总',
        '统计': {'冲突': len([x for x in conflict if not x['分类'].endswith('明细')]),
                '落地困难': len(hard), '疑问': len(doubt),
                '配方总数': stat['配方总数'], '可合炼': stat['可合炼'],
                '不可合炼': stat['不可合炼']},
        '冲突': conflict, '落地困难': hard, '疑问': doubt, '已落地': landed,
        '不可合炼逐条': [{'编号': k, '输出蛊虫': v['输出蛊虫'], '原因': v['不可合炼原因']}
                    for k, v in recipes['配方'].items() if not v['可合炼']],
    }
    return rep


def render_report(R):
    def table(rows):
        h = '| 分类 | 条目 | 说明 | 处置 |\n|---|---|---|---|\n'
        for x in rows:
            cells = []
            for c in ('分类', '条目', '说明', '处置'):
                v = x.get(c, '')
                if isinstance(v, list):
                    v = '、'.join(map(str, v))
                cells.append(str(v).replace('|', '／').replace('\n', ' ')[:320])
            h += '| ' + ' | '.join(cells) + ' |\n'
        return h
    s = ['# 阶段 2t · 疑问 / 落地困难 / 冲突 汇总表', '',
         '> 本轮：用户 8 条裁定 + 三份新表（新增材料表 / 掉落明细 / 合炼配方总表 144 条）。',
         '> 全量逐条明细见 `阶段2t_汇总表.json`；裁定原文见 `阶段2s_疑问冲突落地困难汇总表.md` 第 0 节。', '',
         '## 速览', '', '| 类别 | 条数 |', '|---|---|']
    for k in ('冲突', '落地困难', '疑问'):
        s.append('| %s | %d |' % (k, R['统计'][k]))
    s += ['| 配方总数 | %d |' % R['统计']['配方总数'],
          '| 可合炼 | %d |' % R['统计']['可合炼'],
          '| 不可合炼（只登记） | %d |' % R['统计']['不可合炼'], '',
          '## A. 冲突（已按新表 / 裁定处置）', '', table(R['冲突']),
          '## B. 落地困难（已提出，未擅自造玩法）', '', table(R['落地困难']),
          '## C. 疑问（需拍板）', '', table(R['疑问']),
          '## D. 本轮已落地', '', '| 项 | 值 |', '|---|---|']
    for x in R['已落地']:
        s.append('| %s | %s |' % (x['项'], x['值']))
    s += ['', '---', '', '生成：`python3 建2t合炼与材料.py`（幂等）。']
    return '\n'.join(s) + '\n'


def _write_pair(stem, data, jsvar):
    (ROOT / (stem + '.json')).write_text(json.dumps(data, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    (ROOT / (stem + '.js')).write_text(
        '/* 阶段2t：由 建2t合炼与材料.py 生成，勿手改；与 %s.json 同源 */\n' % stem +
        jsvar + ' = ' + json.dumps(data, ensure_ascii=False, indent=2) + ';\n', encoding='utf-8')


def build_all(verbose=True):
    # 先跑 2s（不触发它的 main guard），保证任何调用顺序都是最终态
    sys.path.insert(0, str(ROOT))
    import importlib
    S = importlib.import_module('建蛊虫修订表')
    S.apply_all(verbose=False)

    # 归档三份新表（首轮从 /data/inputs 拷贝，之后以项目内归档为准）
    for f in ('蛊真人_新增材料掉落表.csv', '蛊真人_新增材料掉落明细.csv',
              '蛊真人_合炼配方总表_核对版.csv'):
        dst = DOCS / f
        if not dst.exists():
            shutil.copyfile('/data/inputs/' + f, dst)

    rev_doc = json.load(io.open(ROOT / '修订蛊虫收录表.json', encoding='utf-8'))
    battle_gu = json.load(io.open(ROOT / '蛊虫战斗表.json', encoding='utf-8'))['蛊虫']
    non_doc = json.load(io.open(ROOT / '非战斗向蛊虫表.json', encoding='utf-8'))

    # 2u / T01：先补蛊落库（2s 生成器每轮重建 640 条，这里补录后才是最终态）
    extra_gu = u2_extra_gu(rev_doc)
    recipes, stat, reasons = build_recipes(rev_doc['蛊虫'], battle_gu)

    mat = build_materials()
    refs, shop = u2_patch_materials(mat, recipes)  # 2u / T02 / T05 / D05
    _write_pair('新增材料表', mat['主表'], 'window.NEW_MATERIALS')
    _write_pair('新增材料图鉴', mat['图鉴'], 'window.NEW_MAT_CODEX')
    (ROOT / '新增材料掉落明细.json').write_text(
        json.dumps(mat['明细'], ensure_ascii=False, indent=2) + '\n', encoding='utf-8')

    _write_pair('合炼配方表', recipes, 'window.GU_REFINE')

    codex = build_codex(rev_doc)
    _write_pair('修订图鉴数据', codex, 'window.GU_REV_CODEX')

    patch_engine(refine_engine_block(recipes, mat['明细']['按怪名'], shop))
    d2 = patch_d2(rev_doc, non_doc, recipes)
    u2_patch_d2(d2, shop, refs, extra_gu)
    D2_JSON.write_text(json.dumps(d2, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    D2_JS.write_text('/* 阶段2r/2s/2t/2u：由生成器产出，勿手改 */\n'
                     'window.D2 = ' + json.dumps(d2, ensure_ascii=False, indent=2) + ';\n',
                     encoding='utf-8')

    # 台账随最终战斗表 / 冒险层刷新（同源统计，任何生成器跑完都是最终态）
    try:
        import subprocess
        subprocess.run([sys.executable, str(ROOT / '建机制落地台账.py')],
                       cwd=str(ROOT), check=True, capture_output=True)
    except Exception as _e:
        print('[阶段2t] 台账刷新跳过：', _e)

    rep = build_report(recipes, stat, reasons, mat, rev_doc, non_doc,
                       read_csv(SRC_DROP))
    (ROOT / 'docs' / '阶段2t_汇总表.json').write_text(
        json.dumps(rep, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    (ROOT / 'docs' / '阶段2t_疑问冲突落地困难汇总表.md').write_text(
        render_report(rep), encoding='utf-8')
    # 阶段2u：数据落地后应用用户批注裁定（引擎 / 服务端 / 双端 / 文档 / 清单），全幂等
    try:
        import importlib
        importlib.import_module('建2u裁定落地').apply_all(verbose=False)
    except Exception as _e:
        print('[阶段2u] 裁定落地刷新跳过：', _e)
    # 阶段2t：数据落地后自动刷新「当前待处理与挂起项目总清单」（只读源，不产生循环）
    try:
        import importlib
        importlib.import_module('建待办清单').build()
    except Exception as _e:
        print('[阶段2t] 待办清单刷新跳过：', _e)
    # 阶段2v：按重发 CSV 实际效果落地（数据 / 引擎 / 双端 / 文档 / 清单），全幂等
    try:
        importlib.import_module('建2v按实际效果落地').apply_all(verbose=False)
    except Exception as _e:
        print('[阶段2v] 按实际效果落地刷新跳过：', _e)
    # 阶段2w：界面 / 筛选 / 材料 / 杀招 / 地块（全幂等）
    try:
        importlib.import_module('建2w界面与筛选落地').apply_all(verbose=False)
    except Exception as _e:
        print('[阶段2w] 界面与筛选落地刷新跳过：', _e)
    # 阶段2x：摆摊面板（全幂等）
    try:
        importlib.import_module('建2x摆摊面板').apply_all(verbose=False)
    except Exception as _e:
        print('[阶段2x] 摆摊面板刷新跳过：', _e)
    # 阶段2y：安卓端工程（按当前双端源码刷新 assets，全幂等）
    try:
        importlib.import_module('建安卓工程').apply_all(verbose=False)
    except Exception as _e:
        print('[阶段2y] 安卓工程刷新跳过：', _e)
    # 阶段3a：手机端优化 / 本命蛊（放在最后，依赖前面所有产物）
    try:
        importlib.import_module('建3a优化').apply_all(verbose=False)
    except Exception as _e:
        print('[阶段3a] 优化刷新跳过：', _e)
    # 阶段3b：蛊仙传品牌 / 聊天好友 / 手机布局（最后执行，依赖前面所有产物）
    try:
        importlib.import_module('建3b优化').main(chain=True)
    except Exception as _e:
        print('[阶段3b] 优化刷新跳过：', _e)

    if verbose:
        print('阶段2t 完成：材料 %d 种 / 挂点 %d 条 / 配方 %d 条（可合炼 %d）/ 图鉴 %d 条' %
              (mat['主表']['数量'], mat['明细']['数量'], stat['配方总数'],
               stat['可合炼'], codex['数量']))
        print('  汇总表：冲突 %d / 困难 %d / 疑问 %d' %
              (rep['统计']['冲突'], rep['统计']['落地困难'], rep['统计']['疑问']))
    return rep


if __name__ == '__main__':
    build_all()

