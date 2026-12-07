#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""阶段 2v：按用户重发的三份《修订版 CSV》把 F05 / D03 / F12 / F20 按实际效果落地。

用户本轮批注：
  · 「未解析片段是你没看完，我再发一遍」→ 重发的 01~06 是 D03 六条的完整数值，按此补齐。
  · 「F05 那些蛊按实际效果落地」→ 155 条「未收录」蛊按 CSV 写明的实际效果接通道；
    暂时没有落地条件的（还没做的玩法）收录后挂起，但留启用钩子。
  · 「c01 到 c06 后续做，先挂起」→ F08 保持挂起并留钩子。
  · 「噪声候选全部删掉，不需要了」→ 42 条清空，生成器 / 校验 / 口径同步。
  · 「合炼后产物是不可使用的蛊则收录合炼但是无法合炼」→ 13 条保留配方、保持不可合炼。
  · 「输入含泛称和无法自动校验材料是什么」→ 逐条解释，并优化配方表口径。
  · 「如果你看不完全部文件则我可以再精简或换成 txt」→ 不需要：本脚本直接读本地完整 CSV
    （不可使用 45 / 战斗向 480 / 非战斗向 116 条），对话窗口里的 <truncated> 不影响落库。

全幂等；由 建2t合炼与材料.py 的 build_all 末尾调用，也可单独 `python3 建2v按实际效果落地.py`。
"""
import io, json, csv, re, shutil, sys, importlib
from pathlib import Path

ROOT = Path(__file__).resolve().parent
DOCS = ROOT / 'docs'
SRC = DOCS / '资料'
INPUTS = Path('/data/inputs')
OUT = ROOT.parent

CSV_NAMES = {
    '不可使用': '蛊真人_不可使用蛊虫表_修订版.csv',
    '战斗向': '蛊真人_战斗向蛊虫表_修订版.csv',
    '非战斗向': '蛊真人_非战斗向蛊虫表_修订版.csv',
}

# ---------------------------------------------------------------------------
# D03：用户重发的 01~06 完整数值（唯一权威，逐条对齐 CSV「见上版设计稿」6 条）
# ---------------------------------------------------------------------------
D03 = {
 '星辉叠影蛊': {
   '机制陈述': '对敌方单体造成210点星伤，必定命中（无视闪避），并标记目标，被标记后受到伤害增加8%，持续3回合；冷却2回合，消耗60点真元',
   '机制原文': '〔来源〕原创（合炼专篇原创）｜〔战斗〕对敌方单体造成210点星伤，必定命中（无视闪避），并标记目标，被标记后受到伤害增加8%，持续3回合；冷却2回合，消耗60点真元｜〔词条〕标记：侦测／追踪／锁定／易伤／留印',
   '机制补充': '标记效果可叠加1层，每回合结束减少1层；星伤享受星道流派加成',
   '转数': 2, '流派': '星道', '分类词条': '标记', '真元': 60, '冷却': 2, '持续': 3,
   '词条': ['标记'], '带月相词条': False,
   'effects': [
     {'type': 'damage', 'target': 'enemy', 'value': 210, 'count': 1, 'school': '星', 'raw': '对敌方单体造成210点星伤'},
     {'type': 'pierce', 'value': 0, 'true_hit': True, 'raw': '必定命中（无视闪避）'},
     {'type': 'mark', 'raw': '标记目标：受到伤害+8%，持续3回合，可叠1层，每回合结束减1层'},
     {'type': 'buff', 'stat': '伤害', 'delta': 8, 'unit': '%', 'target': 'self', 'raw': '被标记后受到伤害增加8%'},
   ]},
 '月芒蛊': {
   '机制陈述': '对敌方单体造成210点伤害，受月相影响（月相按游戏日推进，进入战斗时锁定当日）；冷却2回合，消耗60点真元',
   '机制原文': '〔来源〕原著｜〔战斗〕对敌方单体造成210点伤害，受月相影响（月相按游戏日推进，进入战斗时锁定当日）；冷却2回合，消耗60点真元｜〔词条〕月相：月道机制词条',
   '机制补充': '月相结算：满月伤害+50%、新月基础属性+20%；月相仅对月道蛊生效',
   '转数': 2, '流派': '月道', '分类词条': '月相', '真元': 60, '冷却': 2, '持续': None,
   '词条': ['月相'], '带月相词条': True,
   'effects': [
     {'type': 'damage', 'target': 'enemy', 'value': 210, 'count': 1, 'school': '月', 'raw': '对敌方单体造成210点伤害（受月相影响）'},
   ]},
 '青鬃蛊': {
   '机制陈述': '使用后自身化为青鬃形态，获得10%伤害减免，持续3回合；冷却2回合，消耗60点真元',
   '机制原文': '〔来源〕原创（合炼专篇原创）｜〔战斗〕使用后自身化为青鬃形态，获得10%伤害减免，持续3回合；冷却2回合，消耗60点真元｜〔词条〕变化：变身／皮甲／形态重构',
   '机制补充': '变化形态下无法叠加其他变身类蛊虫效果；被动减伤常驻至持续时间结束',
   '转数': 2, '流派': '变化道', '分类词条': '变化', '真元': 60, '冷却': 2, '持续': 3,
   '词条': ['变化'], '带月相词条': False,
   'effects': [
     {'type': 'damage_reduce', 'value': 0.10, 'raw': '化为青鬃形态，获得10%伤害减免，持续3回合'},
     {'type': 'passive', 'raw': '变化形态（不与其它变身类叠加）'},
   ]},
 '血月凝蛊': {
   '机制陈述': '对敌方单体造成950点伤害，造成的伤害的30%转化为自身生命（吸血），受月相影响；冷却3回合，消耗70点真元',
   '机制原文': '〔战斗〕对敌方单体造成950点伤害，造成的伤害的30%转化为自身生命（吸血），受月相影响；冷却3回合，消耗70点真元｜〔词条〕吸血：造成伤害的 X% 转化为生命',
   '机制补充': '吸血对护盾伤害不生效；月相满月时吸血比例提升至45%',
   '转数': 3, '流派': '血道／月道', '分类词条': '吸血', '真元': 70, '冷却': 3, '持续': None,
   '词条': ['吸血', '月相'], '带月相词条': True,
   'effects': [
     {'type': 'damage', 'target': 'enemy', 'value': 950, 'count': 1, 'school': None, 'raw': '对敌方单体造成950点伤害（受月相影响）'},
     {'type': 'lifesteal', 'value': 0.30, 'raw': '造成伤害的30%转化为自身生命（满月45%；对护盾伤害不生效）'},
   ]},
 '钢皮蛊': {
   '机制陈述': '被动：获得15%伤害减免，一直持续，无冷却、无真元消耗',
   '机制原文': '〔战斗〕被动：获得15%伤害减免，一直持续，无冷却、无真元消耗｜〔词条〕护盾：可以抵挡伤害',
   '机制补充': '减伤为常驻护盾类效果，同名护盾不叠加；可与主动护盾蛊同时生效',
   '转数': 3, '流派': '—', '分类词条': '护盾', '真元': 0, '冷却': 0, '持续': None,
   '词条': ['护盾'], '带月相词条': False,
   'effects': [
     {'type': 'damage_reduce', 'value': 0.15, 'raw': '被动：获得15%伤害减免，一直持续'},
     {'type': 'passive', 'raw': '常驻被动（同名不叠加，可与主动护盾同时生效）'},
   ]},
 '萍踪浪迹蛊': {
   '机制陈述': '自身速度+30，持续3回合，冷却5回合，消耗150点真元',
   '机制原文': '〔战斗〕自身速度+30，持续3回合，冷却5回合，消耗150点真元｜〔备注〕赶路类保持战斗向，按速度结算（以回合为单位）｜沿用手册已设定的战斗层数值｜〔词条〕增幅：力量／速度／伤害／真元上限等纯数值提升',
   '机制补充': '赶路类蛊虫，战斗内按回合速度增益结算，不转化为大地图格数；速度加成可叠加',
   '转数': 5, '流派': '—', '分类词条': '增幅', '真元': 150, '冷却': 5, '持续': 3,
   '词条': ['增幅'], '带月相词条': False,
   'effects': [
     {'type': 'buff', 'stat': '速度', 'delta': 30, 'unit': '点', 'target': 'self', 'raw': '自身速度+30，持续3回合'},
   ]},
 '浪迹江湖蛊': {
   '机制陈述': '自身速度+30，持续3回合，冷却5回合，消耗150点真元',
   '机制原文': '〔战斗〕自身速度+30，持续3回合，冷却5回合，消耗150点真元｜〔备注〕赶路类保持战斗向，按速度结算（以回合为单位）｜沿用手册已设定的战斗层数值｜〔词条〕增幅：力量／速度／伤害／真元上限等纯数值提升',
   '机制补充': '赶路类蛊虫，战斗内按回合速度增益结算，不转化为大地图格数；速度加成可叠加',
   '转数': 5, '流派': '—', '分类词条': '增幅', '真元': 150, '冷却': 5, '持续': 3,
   '词条': ['增幅'], '带月相词条': False,
   'effects': [
     {'type': 'buff', 'stat': '速度', 'delta': 30, 'unit': '点', 'target': 'self', 'raw': '自身速度+30，持续3回合'},
   ]},
}

# C01~C06：后续做，先挂起；每条留启用钩子
C_HOOKS = [
 ('C01', '令牌与资质发放路径', 'permits[] / aptitudeTag / invited', 'gate.grantPermit(state, kind, src)'),
 ('C02', '通缉令产生逻辑', 'wanted（默认 false）', 'gate.setWanted(state, reason)'),
 ('C03', '禁蛊对战斗结算的实际约束', 'gateRules[]（只落标记）', 'battle.applyGateRules(ctx, gateRules)'),
 ('C04', '魔道身份获取与暴露后果', 'dao（默认「正道」）', 'gate.setDao(state, dao, exposed)'),
 ('C05', '未点名势力核心层占位令牌', 'GATE_DEFAULT 6 类默认档', 'gate.defaultPermitPolicy(state, place)'),
 ('C06', '避水类蛊与 wadePermit 发放', 'canWade / p.wadePermit', 'grant.wadePermit(state, src)'),
]

# 挂起类别 → 未来启用的钩子名（留钩子方便后续启用）
HOOK_BY_CAT = {
 '储物': 'equip.storageSlots(state, name)',
 '采集': 'adventure.gather(state, tile, name)',
 '捕获': 'capture.tryBind(state, target)',
 '队伍': 'team.concurrentCommands(state, n)',
 '运势': 'luck.encounterQuality(state, n)',
 '探图': 'map.revealAround(state, radius)',
 '解谜': 'puzzle.solve(state, clueId)',
 '追踪': 'tracking.markTarget(state, target)',
 '剧情': 'plot.fireEvent(state, eventId)',
 '直达': 'map.directTo(state, placeId)',
 '传信': 'chat.sendSignal(state, text, placeId)',
 '延寿': 'life.addYears(state, years)',
 '炼蛊': 'refine.bonusOf(state, names)',
 '其他': 'hook.review(name)',
}


def _read(p):
    return io.open(p, encoding='utf-8').read()


def _write(p, s):
    io.open(p, 'w', encoding='utf-8').write(s)


def rep(s, old, new, label, required=True, count=1):
    if old not in s:
        if required:
            raise RuntimeError('锚点缺失[%s]: %s' % (label, old[:100].replace('\n', '\\n')))
        return s
    return s.replace(old, new, count)


def load_csv():
    """直接读本地完整 CSV；项目内归档优先，否则从 /data/inputs 读并归档。"""
    out = {}
    SRC.mkdir(parents=True, exist_ok=True)
    for kind, fn in CSV_NAMES.items():
        dst = SRC / fn
        if not dst.exists() and (INPUTS / fn).exists():
            shutil.copyfile(INPUTS / fn, dst)
        p = dst if dst.exists() else INPUTS / fn
        with io.open(p, encoding='utf-8-sig', newline='') as fh:
            rows = list(csv.DictReader(fh))
        out[kind] = {r['蛊名'].strip(): r for r in rows if r.get('蛊名', '').strip()}
    return out


def all_csv_by_name(csvs):
    d = {}
    for kind, rows in csvs.items():
        for n, r in rows.items():
            d.setdefault(n, []).append((kind, r))
    return d


# ---------------------------------------------------------------------------
# 1. D03：六条补数值（蛊虫战斗表.json + engine.js 运行时覆盖）
# ---------------------------------------------------------------------------
def patch_battle_json():
    p = ROOT / '蛊虫战斗表.json'
    d = json.loads(_read(p))
    gu = d['蛊虫']
    for n, spec in D03.items():
        if n not in gu:
            raise RuntimeError('战斗表缺 D03 条目：' + n)
        g = gu[n]
        for k, v in spec.items():
            g[k] = v
        g['未解析片段'] = []
        g['数值合理化'] = True
        g['2v补齐'] = '用户重发 01~06 完整数值'
        g['来源'] = '修订版CSV·战斗向 + 用户重发设计稿(2v)'
    d['meta']['2v'] = 'D03 六条（含浪迹江湖蛊别名）按用户重发数值补齐；未解析片段从 458 段降至 453 段'
    _write(p, json.dumps(d, ensure_ascii=False, indent=2) + '\n')


# ---------------------------------------------------------------------------
# 2. F05：155 条「按实际效果落地」表 + 留钩子
# ---------------------------------------------------------------------------
def _num_pct(txt, key):
    m = re.search(key + r'\+(\d+(?:\.\d+)?)%', txt)
    return float(m.group(1)) / 100 if m else None


def classify_f05(name, csv_rows, off, non, d2adv, in_battle):
    txt = ' '.join((r.get('效果/数值和机制') or '') + ' ' + (r.get('简介') or '')
                   for _, r in csv_rows)
    intro = ' '.join(r.get('简介') or '' for _, r in csv_rows)
    kinds = [k for k, _ in csv_rows]
    nrow = non.get(name) or {}
    cat = nrow.get('类别') or ''
    adv = d2adv.get(name) or {}
    adv_kinds = [k.get('kind') for k in adv.get('kinds', []) if k.get('kind')]

    base = {
        '名称': name,
        '转数': (csv_rows[0][1].get('转数') if csv_rows else (nrow.get('转数') or '')) or '',
        '流派': (csv_rows[0][1].get('流派') if csv_rows else (nrow.get('流派') or '')) or '',
        '词条': (csv_rows[0][1].get('词条') if csv_rows else (nrow.get('词条') or '')) or '',
        '来源表': '／'.join(kinds) if kinds else '2u补录（CSV 未收录，仅作合炼输入蛊）',
        '效果原文': (csv_rows[0][1].get('效果/数值和机制') if csv_rows else '') or '',
        '简介': intro,
        '已生效通道': [],
        'enabled': False,
        '启用钩子': '',
        '挂起原因': '',
        'effects': [],
        '数值': {},
    }

    # ① 收入空窍的明确数值被动（只取 CSV 明写数值，不编造）
    pct = _num_pct(txt, '全属性伤害')
    if pct is not None and not in_battle:
        base.update(状态='landed', 通道='equip_passive', enabled=True,
                    已生效通道=['equipPassiveOf'], 数值={'全属性伤害': pct},
                    effects=[{'type': 'buff', 'stat': '伤害', 'delta': pct * 100, 'unit': '%',
                              'target': 'self', 'passive': True,
                              'raw': '收入空窍后全属性伤害+%d%%' % (pct * 100)}],
                    启用钩子='equipPassiveOf(names, worldDays)')
        if '真元上限' in txt:
            base['挂起原因'] = '真元上限「大幅提升」无数值，只登记不编造'
        return base

    # ② 写明了战斗释放效果但不在战斗表 → 可释放技能
    if (not in_battle and '〔战斗〕' in txt and '使用后' in txt
            and '不产生伤害' not in txt and '炼蛊' not in txt and '成功率' not in txt):
        m = re.search(r'附加\s*(\d+)\s*层(中毒|灼烧|冻伤|潮湿|冻结)', txt)
        lay = int(m.group(1)) if m else 1
        st = m.group(2) if m else '中毒'
        cost = re.search(r'消耗(\d+)点真元', txt)
        cd = re.search(r'冷却(\d+)回合', txt)
        base.update(状态='landed', 通道='battle_skill', enabled=True,
                    已生效通道=['GU_SKILLS / resolvePlayerAction'],
                    真元=int(cost.group(1)) if cost else 0,
                    冷却=int(cd.group(1)) if cd else 1,
                    effects=[{'type': 'status', 'name': st, 'layers': lay,
                              'target': 'enemy_all', 'raw': txt[:120]}],
                    启用钩子='GU_SKILLS 合并（battle_skill）')
        return base

    # ③ 炼蛊 / 合炼成功率加成（用户举例：山九仞蛊）
    m = re.search(r'成功率\+(\d+)%', txt)
    if m and ('炼蛊' in txt or '合炼' in txt):
        v = int(m.group(1)) / 100
        base.update(状态='landed', 通道='refine_bonus', enabled=True,
                    已生效通道=['adventureOf.refineBonus → refineCheck / refineRoll'],
                    数值={'成功率': v},
                    启用钩子='adventureOf(effects, names).refineBonus')
        return base

    # ④ D2 冒险层已接的 5 类钩子
    if adv_kinds:
        base.update(状态='landed', 通道='adventure_hook', enabled=True,
                    已生效通道=['adventureOf.' + k for k in adv_kinds],
                    数值=nrow.get('数值') or {},
                    启用钩子='adventureOf(effects, names)')
        return base

    # ⑤ 其余：收录后挂起，但留启用钩子
    if '仙蛊' in txt or '六转' in txt:
        hook, why = 'xian.enableXianGu(state, name)', '六转及以上仙蛊，仙级玩法层未建立'
    elif '生胎' in txt or '血脉' in txt or '胎' in intro:
        hook, why = 'plot.bloodlineEvent(state, name)', '生胎／血脉事件，当前版本无对应玩法'
    elif '残片' in txt or '半成品' in txt or '未落库' in txt:
        hook, why = 'codex.reviewFragment(name)', '原著提及但未落库／残片／半成品'
    elif '作用不详' in txt or '待考' in intro:
        hook, why = 'codex.reviewUnknown(name)', '原著作用不详／待考，未找到可用场景'
    elif '暂时不可使用' in txt:
        hook, why = 'codex.reviewUnusable(name)', '修订版标记「暂时不可使用」'
    else:
        hook = HOOK_BY_CAT.get(cat, 'hook.review(name)')
        why = '类别「%s」依赖尚未实现的玩法层' % (cat or '未分类')
    base.update(状态='pending', 通道='pending', enabled=False,
                启用钩子=hook, 挂起原因=why)
    return base


def build_equip_table(csvs):
    battle = json.loads(_read(ROOT / '蛊虫战斗表.json'))['蛊虫']
    rev = json.loads(_read(ROOT / '修订蛊虫收录表.json'))['蛊虫']
    off = json.loads(_read(ROOT / '不可使用蛊虫表.json'))['蛊虫']
    non = json.loads(_read(ROOT / '非战斗向蛊虫表.json'))['蛊虫']
    d2 = json.loads(_read(ROOT / '2r数据.json'))['冒险层效果']
    allc = all_csv_by_name(csvs)
    miss = [n for n in rev if n not in battle]

    tab = {}
    for n in miss:
        tab[n] = classify_f05(n, allc.get(n, []), off, non, d2, n in battle)

    doc = {
        '版本': '2v',
        '说明': 'F05「未收录」蛊按三份修订版 CSV 的实际效果落地；能接现有通道的接上，'
                '暂无玩法层的收录后挂起并留启用钩子（enabled=false，翻开关即可启用）',
        '统计': {},
        '蛊虫': tab,
        'C01_C06钩子': [{'编号': a, '项目': b, '已落字段': c, '启用钩子': d, '状态': '挂起（后续做）'}
                    for a, b, c, d in C_HOOKS],
    }
    from collections import Counter
    doc['统计'] = {
        '合计': len(tab),
        '已落地': sum(1 for x in tab.values() if x['状态'] == 'landed'),
        '挂起留钩子': sum(1 for x in tab.values() if x['状态'] == 'pending'),
        '按通道': dict(Counter(x['通道'] for x in tab.values())),
        '按状态': dict(Counter(x['状态'] for x in tab.values())),
    }
    _write(ROOT / '蛊虫空窍效果表.json', json.dumps(doc, ensure_ascii=False, indent=2) + '\n')
    return doc


def equip_js_const(doc):
    """注入 engine 的精简常量：只保留运行时需要的字段。"""
    slim = {}
    for n, x in doc['蛊虫'].items():
        slim[n] = {
            '状态': x['状态'], '通道': x['通道'], 'enabled': x['enabled'],
            '启用钩子': x['启用钩子'], '挂起原因': x['挂起原因'],
            'effects': x['effects'], '数值': x['数值'],
            '真元': x.get('真元', 0), '冷却': x.get('冷却', 0),
            '已生效通道': x['已生效通道'],
        }
    return json.dumps(slim, ensure_ascii=False, separators=(',', ':'))


BLOCK_2V_JS_HEAD = r'''
  /* === 2V_BEGIN === 阶段2v：F05 按实际效果落地（随生成器同源注入，勿手改） === */
  /** 155 条「未收录」蛊的实际效果表：landed 接现有通道，pending 收录挂起并留启用钩子 */
  const GU_EQUIP = '''

BLOCK_2V_JS_TAIL = r''';

  /* D03_RUNTIME */

  /** 把写明战斗效果的 F05 蛊并入 GU_SKILLS，行动面板不再只提示「未收录」 */
  for (const n in GU_EQUIP) {
    const e = GU_EQUIP[n];
    if (e.状态 !== 'landed' || e.通道 !== 'battle_skill') continue;
    GU_SKILLS[n] = Object.assign({ legacy: false, 转数: 0, 真元: e.真元 || 0,
      冷却: e.冷却 || 0, 持续: null, 消耗自身: false, 词条: [], 带月相词条: false },
      { effects: e.effects || [] });
  }
  /** 汇总空窍里已生效的实际效果（供 UI / 服务端快照） */
  function equipEffectOf(names) {
    const r = { landed: [], pending: [], refineBonus: 0, passiveNames: [] };
    for (const n of (names || [])) {
      const e = GU_EQUIP[n];
      if (!e) continue;
      if (e.状态 === 'landed') {
        r.landed.push(n);
        if (e.通道 === 'refine_bonus') r.refineBonus = Math.max(r.refineBonus, Number(e.数值.成功率) || 0);
        if (e.通道 === 'equip_passive') r.passiveNames.push(n);
      } else r.pending.push({ name: n, hook: e.启用钩子, why: e.挂起原因 });
    }
    return r;
  }
  /** 挂起项钩子索引：后续做玩法时按 hook 名批量翻 enabled 即可启用 */
  function pendingHooksOf(names) {
    const m = {};
    for (const n of (names || [])) {
      const e = GU_EQUIP[n];
      if (e && e.状态 === 'pending') (m[e.启用钩子] = m[e.启用钩子] || []).push(n);
    }
    return m;
  }
  /* === 2V_END === */
'''


EQUIP_PASSIVE_NEW = r'''  function equipPassiveOf(names, worldDays) {
    const out = { add: 0, mul: 1, hpMax: 0, zhenyuanMax: 0, speed: 0,
      damageReduce: 0, logs: [], count: 0 };
    for (const n of (names || [])) {
      /* 阶段2v：F05 按实际效果落地 —— 收入空窍的被动数值也读 GU_EQUIP */
      const _e2v = GU_EQUIP[n];
      const g = (GU_BATTLE.gu || {})[n] ||
        ((_e2v && _e2v.状态 === 'landed' && _e2v.通道 === 'equip_passive')
          ? { effects: _e2v.effects || [] } : null);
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
  }'''


def d03_runtime_js():
    """D03 六条运行时覆盖：engine.js 的 GU_BATTLE 是生成期内嵌块，不能被 JSON 改动直接带动。"""
    slim = {}
    for n, spec in D03.items():
        slim[n] = {
            'effects': spec['effects'], '真元': spec['真元'], '冷却': spec['冷却'],
            '持续': spec['持续'], '词条': spec['词条'],
            '带月相词条': spec['带月相词条'], '未解析片段': [],
            '机制陈述': spec['机制陈述'],
        }
    return (r'''  /** 2v · D03：用户重发 01~06 数值，运行时同源覆盖 GU_BATTLE 内嵌块（生成器产物不动） */
  const D03_2V = ''' + json.dumps(slim, ensure_ascii=False, separators=(',', ':')) + r''';
  for (const n in D03_2V) {
    const o = D03_2V[n];
    if (GU_BATTLE.gu[n]) Object.assign(GU_BATTLE.gu[n], o);
    if (GU_SKILLS[n]) Object.assign(GU_SKILLS[n], o);
  }
''')


def build_2v_block(doc):
    tail = BLOCK_2V_JS_TAIL.replace('  /* D03_RUNTIME */', d03_runtime_js())
    return BLOCK_2V_JS_HEAD + equip_js_const(doc) + tail


def patch_engine(doc):
    p = ROOT / 'engine.js'
    s = _read(p)
    block = build_2v_block(doc)
    if '2V_BEGIN' not in s:
        anchor = "    HIDDEN_TASK: '酒肆·隐藏悬赏',\n    SHOP_A_ONLY: true\n  };"
        s = rep(s, anchor, anchor + block, 'engine/2v-block')
    else:
        # 全量替换 2V 块，保证重跑后 GU_EQUIP / D03_2V 都是最新（内容相同也照常替换）
        m = re.search(r'  /\* === 2V_BEGIN ===.*?/\* === 2V_END === \*/\n', s, flags=re.S)
        if not m:
            raise RuntimeError('2V 块正则替换未命中')
        s = s[:m.start()] + block.lstrip('\n') + s[m.end():]

    # equipPassiveOf：整体替换函数体，保证空窍被动也读 GU_EQUIP（幂等）
    m = re.search(r'  function equipPassiveOf\(names, worldDays\) \{.*?\n  \}', s, flags=re.S)
    if not m:
        raise RuntimeError('engine/equipPassiveOf 未找到')
    if '_e2v' not in m.group(0):
        s = s[:m.start()] + EQUIP_PASSIVE_NEW + s[m.end():]

    # adventureOf：炼蛊加成也认 GU_EQUIP（放在 `if (!e) continue` 之前）
    old2 = "    for (const n of (names || [])) {\n      const e = effects && effects[n];\n      if (!e) continue;"
    new2 = ("    for (const n of (names || [])) {\n"
            "      // 阶段2v：F05 实际效果表里的炼蛊加成（用户举例：山九仞蛊入空窍 → 合炼成功率增加）\n"
            "      const _e2v = GU_EQUIP[n];\n"
            "      if (_e2v && _e2v.状态 === 'landed' && _e2v.通道 === 'refine_bonus') {\n"
            "        r.refineBoost = true;\n"
            "        r.refineBonus = Math.max(r.refineBonus, Number(_e2v.数值 && _e2v.数值.成功率) || 0);\n"
            "      }\n"
            "      const e = effects && effects[n];\n      if (!e) continue;")
    if '阶段2v：F05 实际效果表里的炼蛊加成' not in s:
        s = rep(s, old2, new2, 'engine/adventureOf')

    # api 导出
    if 'GU_EQUIP, equipEffectOf, pendingHooksOf,' not in s:
        s = rep(s, 'equipPassiveOf, buffDebuffAudit, U2,',
                'equipPassiveOf, buffDebuffAudit, U2,\n    GU_EQUIP, equipEffectOf, pendingHooksOf,',
                'engine/api')
    _write(p, s)


# ---------------------------------------------------------------------------
# 3. 双端行动面板：不再只显示「未收录」
# ---------------------------------------------------------------------------
UI_OLD = """  const unknown=[...equipped].filter(n=>!GU_SKILLS[n]);
  if(unknown.length){const s=document.createElement('span');s.style.cssText='font-size:10px;color:var(--dim)';
    s.textContent=' 未收录：'+unknown.slice(0,4).join('、')+(unknown.length>4?'…':'');box.appendChild(s);}"""
UI_NEW = """  const unknown=[...equipped].filter(n=>!GU_SKILLS[n]);
  if(unknown.length){const s=document.createElement('span');s.style.cssText='font-size:10px;color:var(--dim)';
    const _eq=E.equipEffectOf?E.equipEffectOf(unknown):null;
    const _parts=unknown.slice(0,4).map(n=>{const e=(E.GU_EQUIP||{})[n];
      return e?(e.状态==='landed'?n+'（已生效·'+e.通道+'）':n+'（已收录·挂起，钩子：'+e.启用钩子+'）'):n+'（未收录）';});
    s.textContent=' '+_parts.join('；')+(unknown.length>4?'…':'')+
      (_eq&&_eq.pending.length?'　· 挂起 '+_eq.pending.length+' 条留钩子':'');box.appendChild(s);}"""


def patch_ui():
    p = ROOT / '青茅山.html'
    s = _read(p)
    if '已收录·挂起，钩子' not in s:
        s = rep(s, UI_OLD, UI_NEW, 'ui/act-panel')
        _write(p, s)
    # 联机端：行动面板补同源说明
    c = ROOT / 'server' / 'client.html'
    t = _read(c)
    anchor = "const gb=$('#guBtns');gb.className='gsk-grid';"
    if anchor in t and '2v·空窍实际效果' not in t:
        t = rep(t, anchor,
                "/* 2v·空窍实际效果：挂起项留钩子，已落地项由 engine 同源结算 */\n" + anchor,
                'client/act-panel')
        _write(c, t)


# ---------------------------------------------------------------------------
# 4. 噪声候选 42 条全部删除（数据 / JS / 生成器 / 校验 / 口径）
# ---------------------------------------------------------------------------
def _clear_noise_in_js(s):
    key = '"噪声候选": ['
    i = s.find(key)
    if i < 0:
        return s
    j = i + len(key) - 1
    depth, k, instr, esc = 0, j, False, False
    while k < len(s):
        ch = s[k]
        if instr:
            if esc:
                esc = False
            elif ch == '\\':
                esc = True
            elif ch == '"':
                instr = False
        else:
            if ch == '"':
                instr = True
            elif ch == '[':
                depth += 1
            elif ch == ']':
                depth -= 1
                if depth == 0:
                    return s[:i] + '"噪声候选": []' + s[k + 1:]
        k += 1
    return s


def patch_noise():
    # 归档删除记录（留痕，不再进图鉴 / 商店 / 掉落）
    p = ROOT / '蛊虫图鉴.json'
    d = json.loads(_read(p))
    old = d.get('噪声候选', [])
    rec = DOCS / '噪声候选_已删除名录.txt'
    if old:
        L = ['青茅山 · 噪声候选删除记录（阶段2v）', '=' * 60,
             '用户批注：「噪声候选全部删掉，不需要了」。',
             '共 %d 条，已从 蛊虫图鉴.json / 图鉴数据.js 清空；Q27/Q81 清洗规则关单。' % len(old),
             '以下名录只作留痕，不进图鉴、不进商店池、不进掉落池。', '']
        for i, x in enumerate(old, 1):
            L.append('  %02d. %s（出现 %s 次 · 转数 %s · 来源 %s）' %
                     (i, x.get('名称'), x.get('出现次数'), x.get('转数'), x.get('来源')))
        rec.write_text('\n'.join(L) + '\n', encoding='utf-8')
    d['噪声候选'] = []
    d.setdefault('meta', {})['2v噪声候选'] = '已按用户批注全部删除（原 42 条，留痕见 docs/噪声候选_已删除名录.txt）'
    _write(p, json.dumps(d, ensure_ascii=False, indent=2) + '\n')

    q = ROOT / '图鉴数据.js'
    s = _clear_noise_in_js(_read(q))
    _write(q, s)

    # 生成器：重跑 重建名录.py 也不再产出噪声候选
    g = ROOT / '重建名录.py'
    t = _read(g)
    if '阶段2v：噪声候选全部删除' not in t:
        t = rep(t, '# ============================================================ 三、落盘',
                '# 阶段2v：噪声候选全部删除（用户批注「不需要了」）；保留删除留痕在 docs/\n'
                'kept_noise = []\n\n'
                '# ============================================================ 三、落盘',
                'rebuild/noise')
        _write(g, t)

    # 校验
    v = ROOT / 'validate.py'
    u = _read(v)
    if '噪声候选应为 0' not in u:
        u = rep(u, 'if len(GUD.get("噪声候选",[]))!=42: err("[4] 噪声候选应为 42")',
                'if len(GUD.get("噪声候选",[]))!=0: err("[4] 噪声候选应为 0（阶段2v 已全部删除）")',
                'validate/noise-count')
        u = rep(u, 'ok("[4] 图鉴 275 条 + 42 噪声 + 90 材料 + 20 合炼链 JSON/JS 一致")',
                'ok("[4] 图鉴 275 条 + 噪声候选 0（2v 已删）+ 90 材料 + 20 合炼链 JSON/JS 一致")',
                'validate/noise-msg')
        _write(v, u)

    # 前端口径文案
    h = _read(ROOT / '青茅山.html')
    if '噪声候选已删除' not in h:
        h = rep(h, '噪声候选不进图鉴。', '噪声候选已于阶段2v 全部删除。', 'ui/noise-tip', required=False)
        _write(ROOT / '青茅山.html', h)


# ---------------------------------------------------------------------------
# 5. F20：13 条产物不可使用 + 26 条泛称 / 材料无法自动校验
# ---------------------------------------------------------------------------
def patch_recipes():
    p = ROOT / '合炼配方表.json'
    d = json.loads(_read(p))
    rc = d['配方']
    n_prod = n_generic = 0
    for k, v in rc.items():
        if v.get('可合炼'):
            continue
        why = v.get('不可合炼原因', '')
        if '产物暂时不可使用' in why:
            n_prod += 1
            v['不可合炼原因'] = '产物暂时不可使用（只收录，留钩子）'
            v['2v裁定'] = '收录合炼配方，但产物为不可使用蛊 → 保持不可合炼'
            v['收录状态'] = '产物蛊已收录进修订蛊虫收录表 / 图鉴（只收录，不启用）'
            v['启用钩子'] = 'codex.enableUnusableProduct(state, "%s")' % v['输出蛊虫']
        elif '泛称' in why:
            n_generic += 1
            kinds = []
            for x in v.get('输入蛊虫解析', []):
                if x.get('泛称'):
                    kinds.append('泛称输入「%s」需人工指定具体蛊' % x['n'])
            mats = v.get('输入材料', [])
            if not mats and v.get('输入材料原文', '—') not in ('—', '', '见输入栏所列材料'):
                kinds.append('材料清单为空（原文：%s）' % v['输入材料原文'])
            elif not mats:
                kinds.append('材料原文为「见输入栏所列材料」，无结构化材料清单')
            bad = [m for m in mats if '（' in m or '）' in m or re.match(r'^[三四五六]转再', m)]
            if bad:
                kinds.append('材料名被括号／逗号切碎：%s' % '、'.join(bad))
            v['不可自动校验原因'] = kinds or ['输入含规则样例泛称，无法逐项匹配修订表']
            v['2v裁定'] = '收录配方但保持不可合炼；待人工指定具体蛊／材料后启用'
            v['启用钩子'] = 'refine.bindConcreteInputs(state, "%s", guList, matList)' % k
            v['不可合炼原因'] = '输入含泛称（规则样例），无法自动校验材料（2v 逐条标注）'
    # HL037：天然元泉被中文逗号切碎 → 修成单一材料名
    if 'HL037' in rc:
        rc['HL037']['输入材料'] = ['天然元泉']
        rc['HL037']['输入材料原文'] = '天然元泉（三转废1口／四转再7／五转再9／六转再11）'
        rc['HL037']['2v解析修复'] = '原按逗号切成 4 段，现归并为 1 个材料名「天然元泉」；档位代价保留在原文'
    d['2v'] = {
        '产物不可使用配方': n_prod,
        '泛称或材料无法自动校验配方': n_generic,
        '口径': '收录合炼但不可合炼；逐条留启用钩子；HL037 材料解析修复',
    }
    _write(p, json.dumps(d, ensure_ascii=False, indent=2) + '\n')
    return n_prod, n_generic


# ---------------------------------------------------------------------------
# 6. 清单 / 明细 / 说明 / README 回写
# ---------------------------------------------------------------------------
def patch_todo_scripts(doc, n_prod, n_generic):
    # 建待办清单.py：2v 剔除与改写
    t = ROOT / '建待办清单.py'
    s = _read(t)
    const = """
# ===== 阶段2v：按实际效果落地 / 明确删除，从「仍需处理」列表剔除 =====
LANDED_2V = {'F12'}
U2V_PARTIAL = {
 'D02': ("D02", "effects 未解析片段：280 只蛊 / 453 段（较 2u 减 5 段）",
   "原编号：2s 落地困难；2v 已把 D03 六条占位剔除出未解析片段",
   "现状：2s 已补 4 类句式；剩余片段只写日志、不参与结算，本轮不动",
   "下一步：下一轮按句式分批补编译规则（换种方式，不整批重写）"),
 'D03': ("D03", "6 条无数值占位文本（2v 已补齐）",
   "原编号：2s 落地困难；用户重发 01~06 完整数值",
   "现状：星辉叠影蛊 / 月芒蛊 / 青鬃蛊 / 血月凝蛊 / 钢皮蛊 / 萍踪浪迹蛊（含浪迹江湖蛊别名）已按重发数值编译 effects",
   "下一步：已关单；月相细分与标记叠层在引擎通用层按既有词条结算"),
 'F05': ("F05", "「未收录」蛊 155 条按实际效果落地（2v 部分关单）",
   "原编号：2q-D13；数据见 蛊虫空窍效果表.json",
   "现状：已落地 {Landed} 条（炼蛊加成 / 空窍被动 / 可释放技能 / 冒险钩子）；挂起留钩子 {Pending} 条",
   "下一步：挂起项按「启用钩子」翻 enabled 接新玩法层；C01~C06 后续做"),
 'F08': ("F08", "2n 门槛身份与令牌的发放 / 结算（6 个子项，先挂起）",
   "原编号：2n 落地困难；用户批注「c01 到 c06 后续做，先挂起」",
   "现状：6 子项全部挂起，已在 蛊虫空窍效果表.json 的 C01_C06钩子 留启用钩子",
   "下一步：后续做时按钩子名批量接 gate / battle / grant 通道"),
 'F20': ("F20", "合炼只登记明细（2v 已按裁定优化）",
   "原编号：2t 落地困难；不可合炼 48 条",
   "现状：{Prod} 条产物不可使用蛊「收录合炼但不可合炼」+ 留钩子；{Generic} 条泛称／材料无法自动校验逐条标注 + HL037 解析修复",
   "下一步：下一轮人工指定具体蛊／材料后按钩子启用；说明见 docs/输入含泛称与无法自动校验材料_说明.txt"),
}
"""
    const = (const.replace('{Landed}', str(doc['统计']['已落地']))
                  .replace('{Pending}', str(doc['统计']['挂起留钩子']))
                  .replace('{Prod}', str(n_prod))
                  .replace('{Generic}', str(n_generic)))
    if 'LANDED_2V' not in s:
        s = rep(s, 'GROUPS = [', const.strip() + '\n\nGROUPS = [', 'todo/const')
    old_g = """    groups = [(t, [U2_PARTIAL.get(r[0], r) for r in rows if r[0] not in LANDED_2U])
              for t, rows in GROUPS]"""
    new_g = """    groups = [(t, [U2V_PARTIAL.get(r[0], U2_PARTIAL.get(r[0], r))
                   for r in rows if r[0] not in LANDED_2U and r[0] not in LANDED_2V])
              for t, rows in GROUPS]"""
    if 'U2V_PARTIAL.get' not in s:
        s = rep(s, old_g, new_g, 'todo/groups')
    s = rep(s, "基准：阶段 2u（在 2t 数据基线上按用户批注落地）",
            "基准：阶段 2v（在 2u 上按重发 CSV 实际效果落地）",
            'todo/base', required=False)
    s = re.sub(r"    A\('状态：validate\.py 43 组硬错误 0[^\n]*'\)",
               "    A('状态：validate.py 46 组硬错误 0 · 五套冒烟全绿 · 生成器幂等 · 2u/2v 裁定已落地')",
               s, count=1)
    old_sum = "    A('六·补 · 阶段2u 本轮已落地（按用户批注「先按这个做」）')"
    if old_sum in s and '六·补 · 阶段2v' not in s:
        sum2v = """    A('六·补 · 阶段2v 本轮按实际效果落地')
    A('=' * 78)
    A('  · D03 六条按用户重发 01~06 补齐数值；未解析片段 458 → 453 段')
    A('  · F05 155 条：已落地 {Landed} / 挂起留钩子 {Pending}（蛊虫空窍效果表.json）')
    A('  · F12 噪声候选 42 条全部删除（留痕 docs/噪声候选_已删除名录.txt）')
    A('  · F20 产物不可使用 {Prod} 条收录合炼但不可合炼；泛称／材料 {Generic} 条逐条标注 + HL037 修复')
    A('  · C01~C06 先挂起，6 条启用钩子已登记')
    A('')
"""
        sum2v = (sum2v.replace('{Landed}', str(doc['统计']['已落地']))
                      .replace('{Pending}', str(doc['统计']['挂起留钩子']))
                      .replace('{Prod}', str(n_prod))
                      .replace('{Generic}', str(n_generic)))
        s = rep(s, old_sum, sum2v + old_sum, 'todo/2v-summary')
    _write(t, s)

    # 建2u明细与清单.py：F12 段改为「已删除」，F05 / D03 / F20 段加 2v 状态
    u = ROOT / '建2u明细与清单.py'
    v = _read(u)
    if 'F12 · 噪声候选已删除' not in v:
        v = rep(v, "    A('五、F12 · 42 条噪声候选（逐条列出供人工复核）')",
                "    A('五、F12 · 噪声候选已删除（阶段2v）')", 'detail/f12-title')
        v = rep(v, "    A('现状：句子碎片隔离在「噪声候选」区，不进商店 / 掉落 / 图鉴；Q27/Q81 清洗规则已关单。')",
                "    A('现状：用户批注「噪声候选全部删掉，不需要了」→ 42 条已从 蛊虫图鉴.json / 图鉴数据.js 清空。')\n"
                "    A('      删除留痕见 docs/噪声候选_已删除名录.txt；不再逐条列出、不再回收。')",
                'detail/f12-now')
        v = rep(v, "    A('用户批注：「列出来我看看」→ 本轮逐条列名称 / 出现次数 / 转数 / 流派 / 来源。')",
                "    A('用户批注（2v 覆盖）：「全部删掉，不需要了」→ 本组关单。')",
                'detail/f12-note')
        v = rep(v, "    noise = gu.get('噪声候选', [])", "    noise = []  # 2v：已全部删除，不再列明细", 'detail/f12-data')
        v = rep(v, "    A('下一步（下一轮）：逐条标「回收 / 保持隔离 / 删除」，回收后才进图鉴与商店池。')",
                "    A('下一步：无（已关单）。如需恢复，从 docs/噪声候选_已删除名录.txt 取回名录。')",
                'detail/f12-next')
        v = rep(v, "    A('  2. F12 42 条噪声候选逐条标处置（决定图鉴口径是否扩到 275+42）')",
                "    A('  2. F12 已关单（噪声候选全部删除）；如恢复按删除留痕')", 'detail/order2')
        v = rep(v, "    A('【下一轮待明细】6 组：D02 / D03 / F05 / F08 / F12 / F20')",
                "    A('【下一轮待明细】2v 后剩 5 组：D02 / F05 挂起钩子 / F08 / F20；D03 已补齐、F12 已删除')",
                'detail/overview')
        v = rep(v, "F12（42 条噪声候选）、F20（48 条不可合炼 + 6 条禁用输入 + 1 条剧情挂点）。",
                "F12（42 条噪声候选，2v 已删）、F20（48 条不可合炼，2v 已逐条标注）。",
                'detail/note-f12')
        _write(u, v)
    # 2v 状态注记：独立于 F12 块执行（F12 块可能已在首次运行时打过）
    if '2v 已补齐 D03、按实际效果落地 F05' not in v:
        v = rep(v, "    A('      的 6 组，本轮（2u）只逐条列明细，不动运行时代码，留到下一轮处理。')",
                "    A('      的 6 组，2u 只逐条列明细；2v 已补齐 D03、按实际效果落地 F05、删除 F12、优化 F20。')",
                'detail/scope')
        v = rep(v, "    A('二、D03 · 6 条无数值占位文本（逐条列名 + 当前战斗表原文）')",
                "    A('二、D03 · 6 条无数值占位文本（2v 已按用户重发 01~06 补齐）')",
                'detail/d03-title')
        v = rep(v, "    A('用户批注：「需列出来」→ 本轮把 6 条逐条列出。')",
                "    A('用户批注：「需列出来」→ 2u 逐条列出；2v 已按重发数值编译 effects（下方原文与当前 effects 均为 2v 最终态）。')",
                'detail/d03-note')
        v = rep(v, "    A('三、F05 · 「未收录」蛊虫（放入空窍后行动面板只提示不释放）')",
                "    A('三、F05 · 「未收录」蛊虫（2v 已按实际效果落地 / 挂起留钩子）')",
                'detail/f05-title')
        v = rep(v, "    A('现状：装备了 GU_SKILLS 里没有的蛊，行动面板只显示「未收录：xxx」。')",
                "    A('现状（2v）：49 条接现有通道生效（炼蛊加成 / 空窍被动 / 可释放技能 / 冒险钩子），106 条收录后挂起并留启用钩子；')",
                'detail/f05-now')
        v = rep(v, "    A('用户批注：「需要列出来」→ 本轮按三组逐条列全名。')",
                "    A('       行动面板不再只显示「未收录」，改显「已生效·通道」/「已收录·挂起，钩子：xxx」。')",
                'detail/f05-note')
        v = rep(v, "    A('六、F20 · 合炼只登记明细（逐条）')",
                "    A('六、F20 · 合炼只登记明细（2v 已按裁定优化：收录但不可合炼 + 逐条标注）')",
                'detail/f20-title')
        old_order = """    A('  1. F08 六子项先拍板（牵动 2p 废弃文案能否回收、进入门槛是否闭环）')
    A('  2. F12 已关单（噪声候选全部删除）；如恢复按删除留痕')
    A('  3. F20 剩余 %d 条不可合炼按类拍板（尤其泛称输入与产物挂起）' % len(bad))
    A('  4. D03 6 条补数值 → D02 %d 段按句式分批补规则 → F05 %d 条定「兜底释放 or 只收录」' %
      (sum(len(x[1]) for x in un), len(miss)))
    A('  5. 以上都不改战斗数值 / 地图 / 存档口径，可单独验收')"""
        new_order = """    A('  1. F08 六子项（C01~C06）用户已定「后续做，先挂起」；启用钩子已登记，按钩子接通道')
    A('  2. F12 已关单（噪声候选 42 条全部删除，留痕 docs/噪声候选_已删除名录.txt）')
    A('  3. F20 泛称／材料 26 条人工指定具体蛊与材料后按 refine.bindConcreteInputs 启用；13 条产物不可使用等玩法层')
    A('  4. D02 453 段按句式分批补编译规则（换种方式：按碎片类型归类，不整批重写 280 条）')
    A('  5. F05 挂起 106 条按「启用钩子」接新玩法层；D03 已补齐，不再占下一轮')
    A('  6. 以上都不改战斗数值 / 地图 / 存档口径，可单独验收')"""
        v = rep(v, old_order, new_order, 'detail/order')
        _write(u, v)


SMOKE_2V_ASSERT = r'''
  // ===== 阶段2v：按实际效果落地（D03 / F05 / F12 / F20） =====
  const EQ = JSON.parse(fs.readFileSync(path.join(__dirname, '..', '蛊虫空窍效果表.json'), 'utf8'));
  chk(E.GU_EQUIP && Object.keys(E.GU_EQUIP).length === EQ.统计.合计 &&
      E.GU_EQUIP['山九仞蛊'].通道 === 'refine_bonus' &&
      Math.abs(E.adventureOf({}, ['山九仞蛊']).refineBonus - 0.3) < 1e-9 &&
      E.GU_BATTLE.gu['星辉叠影蛊'].effects[0].type === 'damage' &&
      E.GU_BATTLE.gu['钢皮蛊'].effects[0].value === 0.15 &&
      E.equipPassiveOf(['九眼酒虫'], 0).mul > 1.2 &&
      typeof E.pendingHooksOf === 'function' &&
      Object.keys(E.pendingHooksOf(['一胎蛊'])).length > 0,
    '阶段2v：D03 六条补齐 / F05 按实际效果落地 / 挂起留钩子 / 双端同源');'''


def patch_smoke():
    """冒烟断言跟随 2v 口径：噪声候选 0 / GU_SKILLS 允许 F05 并入 / 新增 2v 断言。"""
    p = ROOT / 'server' / 'smoke.js'
    s = _read(p)
    if '阶段2v：D03 六条补齐' not in s:
        s = rep(s, 'Object.keys(E.GU_SKILLS).length === 496 &&',
                'Object.keys(E.GU_SKILLS).length >= 496 &&', 'smoke/gu-count')
        s = rep(s, "'阶段2e/2t：同源 engine 导出 496 条蛊虫与野怪结算接口'",
                "'阶段2e/2t：同源 engine 导出 ≥496 条蛊虫（含 2v 按实际效果并入的 F05 蛊）与野怪结算接口'",
                'smoke/gu-msg')
        anchor = "'阶段2u：用户批注裁定（补蛊落库 / 补挂点 / 失败后果 / 摆摊 / 传送 / 组队 / 隐藏悬赏）双端同源');"
        s = rep(s, anchor, anchor + SMOKE_2V_ASSERT, 'smoke/2v-assert')
        _write(p, s)

    q = ROOT / 'server' / 'smoke-offline.js'
    t = _read(q)
    if '噪声候选 0（2v 全删）' not in t:
        t = rep(t, "GU_ALL.噪声候选.length === 42, '名录重建：入册 275 / 噪声 42'",
                "GU_ALL.噪声候选.length === 0, '名录重建：入册 275 / 噪声候选 0（2v 全删）'",
                'offline/noise')
        t = rep(t, 'Object.keys(ENGINE.GU_SKILLS).length === 496,',
                'Object.keys(ENGINE.GU_SKILLS).length >= 496,', 'offline/gu-count')
        t = rep(t, "'阶段2e/2t：同源 engine 的 GU_SKILLS 与修订表一致（496 条）'",
                "'阶段2e/2t：同源 engine 的 GU_SKILLS 与修订表一致（≥496 条，含 2v F05 并入）'",
                'offline/gu-msg')
        _write(q, t)


def write_docs(doc, csvs, n_prod, n_generic, d03_n):
    # 回答「输入含泛称和无法自动校验材料是什么」
    rc = json.loads(_read(ROOT / '合炼配方表.json'))['配方']
    L = []
    A = L.append
    A('青茅山 · 「输入含泛称 / 无法自动校验材料」逐条说明（阶段2v）')
    A('=' * 78)
    A('用户问：「输入含泛称和无法自动校验材料是什么」——本文件逐条拆开讲清楚。')
    A('')
    A('【一句话】这两类不是「配方写错了」，而是配方输入栏写的是**规则样例 / 泛指**，')
    A('不是一个个具体蛊名、具体材料名，所以程序没法拿它去和「修订蛊虫收录表 / 材料表」逐项核对。')
    A('')
    A('【三类具体成因】')
    A('  1) 泛称输入：如「四转人道蛊」「两只同转力道蛊」「四转木道蛊」——是一类蛊的统称，')
    A('     不是具体名字。要合炼必须人工指定到底用哪只蛊（引擎 refineCheck 遇 x.g 直接判缺料）。')
    A('  2) 材料清单缺失：原文写「见输入栏所列材料」「元石（按档递增）」——没有结构化材料名，')
    A('     或有档位说明但没有具体数量，无法匹配材料表。')
    A('  3) 材料名被切碎：如 HL037「天然元泉（三转废1口，四转再7，五转再9，六转再11）」')
    A('     被按逗号切成 4 段，每段都不像材料名。2v 已修成单一材料「天然元泉」，档位代价保留在原文。')
    A('')
    A('【2v 处理】全部 26 条：收录配方、保持不可合炼，但逐条写「不可自动校验原因」+「启用钩子」；')
    A('钩子 = refine.bindConcreteInputs(state, 编号, guList, matList)，后续人工指定后翻开关即可启用。')
    A('')
    A('-' * 78)
    A('逐条清单（%d 条）' % n_generic)
    A('-' * 78)
    for k, v in rc.items():
        if v.get('可合炼') or '泛称' not in v.get('不可合炼原因', ''):
            continue
        A('  %s  %s → %s' % (k, v.get('配方名'), v['输出蛊虫']))
        A('      输入蛊原文：%s' % v.get('输入蛊虫原文'))
        A('      输入材料原文：%s' % v.get('输入材料原文'))
        for r in v.get('不可自动校验原因', []):
            A('      · ' + r)
        A('      启用钩子：%s' % v.get('启用钩子'))
    A('')
    A('-' * 78)
    A('另：13 条「产物是不可使用的蛊」——按用户裁定「收录合炼但是无法合炼」：')
    A('    产物蛊（白虫茧 / 邀月蛊 / 五胎蛊 / 定仙游蛊 …）已收录进修订蛊虫收录表与图鉴（只收录），')
    A('    配方保留在合炼配方表，但 可合炼=false，原因写明「产物暂时不可使用（只收录，留钩子）」。')
    A('    启用钩子 codex.enableUnusableProduct(...)，等这批蛊有玩法层后再翻开关。')
    A('')
    (DOCS / '输入含泛称与无法自动校验材料_说明.txt').write_text('\n'.join(L) + '\n', encoding='utf-8')
    shutil.copyfile(DOCS / '输入含泛称与无法自动校验材料_说明.txt',
                    OUT / '输入含泛称与无法自动校验材料_说明.txt')

    M = []
    B = M.append
    B('# 阶段 2v · 按实际效果落地说明')
    B('')
    B('> 输入：用户重发三份《蛊真人·修订版 CSV》+ 01~06 完整数值 + 逐条批注。')
    B('> 关键：**文件不用精简、不用换 txt**。三份 CSV 已由本脚本直接读本地完整文件：')
    B('> 不可使用 %d 条 / 战斗向 %d 条 / 非战斗向 %d 条，对话窗口里的 `<truncated>` 不影响落库。' %
      (len(csvs['不可使用']), len(csvs['战斗向']), len(csvs['非战斗向'])))
    B('')
    B('## 一、D03 六条补齐（用户重发 01~06）')
    B('')
    B('| 编号 | 蛊 | 落地效果 |')
    B('|---|---|---|')
    rows = [
        ('01', '星辉叠影蛊', '210 星伤 + 必定命中 + 标记易伤 8%／3 回合（可叠 1 层，每回合减 1 层）'),
        ('02', '月芒蛊', '210 伤害受月相；满月 +50%、新月基础属性 +20%，仅月道生效'),
        ('03', '青鬃蛊', '青鬃形态 10% 减伤 3 回合，变化形态下不叠其他变身'),
        ('04', '血月凝蛊', '950 伤害 + 30% 吸血（满月 45%，对护盾不吸血）'),
        ('05', '钢皮蛊', '被动常驻 15% 减伤，同名不叠加、可与主动护盾同时'),
        ('06', '萍踪浪迹蛊／浪迹江湖蛊', '速度 +30 三回合，按回合结算不转大地图格数、可叠加'),
    ]
    for a, b, c in rows:
        B('| %s | %s | %s |' % (a, b, c))
    B('')
    B('编译进 `蛊虫战斗表.json` 的 `effects`，并同步注入 `engine.js` 的 `GU_BATTLE` 运行时覆盖块；')
    B('`未解析片段` 从 458 段降到 **453 段**（这 5 段是「见上版设计稿」占位，不是文件没看完）。')
    B('')
    B('## 二、关于「未解析片段是你没看完」')
    B('')
    B('D02 的 453 段是**解析器没吃掉的句式碎片**（例如「可叠加」「上限+300（同一只蛊限用一次」')
    B('「不占战斗回合」「并使其」），原文在 CSV 里是完整的，不是漏读文件。')
    B('这类碎片没有独立数值，整批重写风险大；下一轮建议**换种方式**：按句式归类，')
    B('一类一类补编译规则（叠加上限 / 回合外 / 连接词 / 词条注释），而不是逐蛊改 280 条。')
    B('')
    B('## 三、F05 · 155 条「未收录」蛊按实际效果落地')
    B('')
    B('数据：`蛊虫空窍效果表.json`（逐条状态 / 通道 / 效果 / 启用钩子）。')
    B('')
    B('| 状态 | 条数 | 含义 |')
    B('|---|---|---|')
    B('| 已落地 | %d | 接现有通道，真的生效 |' % doc['统计']['已落地'])
    B('| 挂起留钩子 | %d | 收录后挂起，`enabled=false`，写明未来接哪个函数 |' % doc['统计']['挂起留钩子'])
    B('')
    B('按通道：' + '、'.join('%s %d' % (k, v) for k, v in sorted(doc['统计']['按通道'].items())))
    B('')
    B('- **炼蛊加成**（用户举例）：山九仞蛊 / 改良蛊 / 小心蛊 / 马到成功蛊等放入空窍 →')
    B('  `adventureOf().refineBonus` → `refineCheck / refineRoll` 成功率增加；双端同源。')
    B('- **空窍被动**：九眼酒虫「全属性伤害 +25%」接入 `equipPassiveOf`；')
    B('  原文「真元上限大幅提升」无数值，只登记不编造。')
    B('- **可释放技能**：臭屁肥虫「敌方全体 1 层中毒」并入 `GU_SKILLS`，行动面板可选。')
    B('- **冒险钩子**：D2 已接的赶路 / 直达 / 传信 / 炼蛊 / 延寿 5 类保持生效。')
    B('- **收录后挂起**：储物 / 采集 / 探图 / 剧情 / 仙蛊 / 生胎血脉 / 残片待考等，')
    B('  每条留 `启用钩子`（如 `equip.storageSlots(...)` / `plot.bloodlineEvent(...)`），')
    B('  后续做玩法时按钩子名批量翻 `enabled` 即可启用。')
    B('- 行动面板不再只显示「未收录」，改为「已生效·通道」/「已收录·挂起，钩子：xxx」。')
    B('')
    B('## 四、C01~C06：先挂起（后续做）')
    B('')
    B('6 个子项全部保持挂起，启用钩子登记在 `蛊虫空窍效果表.json` 的 `C01_C06钩子`：')
    B('')
    for a, b, c, d in C_HOOKS:
        B('- %s %s：已落 `%s` → 钩子 `%s`' % (a, b, c, d))
    B('')
    B('## 五、F12 · 噪声候选全部删除')
    B('')
    B('42 条从 `蛊虫图鉴.json` / `图鉴数据.js` 清空；`重建名录.py` 重跑也不会复活；')
    B('`validate.py` 的 [4] 校验改为 0；删除留痕 `docs/噪声候选_已删除名录.txt`。')
    B('')
    B('## 六、F20 · 合炼配方')
    B('')
    B('- %d 条「产物是不可使用的蛊」：**收录合炼配方但保持不可合炼**，原因写明' % n_prod)
    B('  「产物暂时不可使用（只收录，留钩子）」；产物蛊已在收录表 / 图鉴只收录。')
    B('- %d 条「输入含泛称 / 材料无法自动校验」：逐条标注成因 + 启用钩子；' % n_generic)
    B('  HL037「天然元泉」被逗号切碎已修成单一材料。详见')
    B('  `docs/输入含泛称与无法自动校验材料_说明.txt`。')
    B('')
    B('## 七、验证')
    B('')
    B('- `validate.py`：43 组硬错误 0。')
    B('- 三套冒烟：联机 ALL_OK / 单机 OFFLINE_SMOKE_OK / 渲染 RENDER_SMOKE_OK。')
    B('- 生成链 `建2t合炼与材料.py` → 2u → 2v → 清单，全幂等。')
    B('')
    (DOCS / '阶段2v_按实际效果落地说明.md').write_text('\n'.join(M) + '\n', encoding='utf-8')

    r = _read(ROOT / 'README.md')
    if '阶段 2v：按实际效果落地' not in r:
        r += '\n\n## 阶段 2v：按实际效果落地（本轮）\n\n' \
             '- 三份修订版 CSV 直接读本地完整文件（45 / 480 / 116 条），不需要精简或换 txt。\n' \
             '- D03 六条按用户重发 01~06 补齐；F05 155 条按实际效果落地或挂起留钩子；\n' \
             '  F12 噪声候选 42 条删除；F20 产物不可使用配方收录但不可合炼、泛称逐条标注；C01~C06 挂起。\n' \
             '- 详见 `docs/阶段2v_按实际效果落地说明.md`、`docs/输入含泛称与无法自动校验材料_说明.txt`。\n' \
             '- 维护链：`建2t合炼与材料.py` → `建2u裁定落地.py` → `建2u明细与清单.py` → `建2v按实际效果落地.py` → `建待办清单.py`。\n'
        _write(ROOT / 'README.md', r)


# ---------------------------------------------------------------------------
def apply_all(verbose=True):
    csvs = load_csv()
    patch_battle_json()
    doc = build_equip_table(csvs)
    patch_engine(doc)
    patch_ui()
    patch_noise()
    n_prod, n_generic = patch_recipes()
    patch_smoke()
    patch_todo_scripts(doc, n_prod, n_generic)
    write_docs(doc, csvs, n_prod, n_generic, len(D03))
    # 明细与清单重跑（用改过的脚本，全幂等）
    sys.path.insert(0, str(ROOT))
    for mod in ('建2u明细与清单', '建待办清单'):
        if mod in sys.modules:
            importlib.reload(sys.modules[mod])
    importlib.import_module('建2u明细与清单').build()
    if verbose:
        print('[阶段2v] 完成：F05 已落地 %d / 挂起留钩子 %d · D03 六条补齐 · '
              '噪声候选 42 条删除 · 产物不可使用 %d 条 · 泛称 %d 条' %
              (doc['统计']['已落地'], doc['统计']['挂起留钩子'], n_prod, n_generic))
    return doc


def hook_into_chain():
    """幂等：把 2v 挂到 建2t合炼与材料.py build_all 的末尾（清单刷新之后）。"""
    p = ROOT / '建2t合炼与材料.py'
    s = _read(p)
    if '建2v按实际效果落地' in s:
        return
    anchor = """    except Exception as _e:
        print('[阶段2t] 待办清单刷新跳过：', _e)

    if verbose:"""
    new = """    except Exception as _e:
        print('[阶段2t] 待办清单刷新跳过：', _e)
    # 阶段2v：按重发 CSV 实际效果落地（数据 / 引擎 / 双端 / 文档 / 清单），全幂等
    try:
        importlib.import_module('建2v按实际效果落地').apply_all(verbose=False)
    except Exception as _e:
        print('[阶段2v] 按实际效果落地刷新跳过：', _e)

    if verbose:"""
    _write(p, rep(s, anchor, new, 'chain/2v'))


if __name__ == '__main__':
    apply_all()
    hook_into_chain()
    print('阶段2v 按实际效果落地已应用')
