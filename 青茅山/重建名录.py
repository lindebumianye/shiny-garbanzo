#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""第十轮 · 名录重建（可复跑）

以 /data/inputs/ 下两份文档为唯一权威：
  蛊真人_材料总表.txt          → 材料图鉴.json + 图鉴数据.js 的「材料」段
  蛊真人_一至三转蛊虫手册.txt  → 蛊虫图鉴.json（删误录 / 补修订机制）

口径：
  · 用户裁定「之前有的现在没有的就是误录的，需要删掉」——
    旧图鉴里凡名称不在新手册全文出现过的，登记进「误录删除」并不再收录。
  · 合炼路线速查里出现的产物名，手册确实有 → 不算误录。
  · 手册新增的月相八相 / buff-debuff / 收入空窍=装备 / 一转数值条目，
    原样摘录进「修订机制」段，不擅自改写，也不擅自接入战斗数值。
  · 剧情文本留空，运行时不调模型。
"""
import json, re
from pathlib import Path

ROOT = Path(__file__).parent
IN = Path('/data/inputs')
MAT_SRC = IN / '蛊真人_材料总表.txt'
GU_SRC = IN / '蛊真人_一至三转蛊虫手册.txt'

# ============================================================ 一、材料
mat_lines = MAT_SRC.read_text(encoding='utf-8').splitlines()
CAT_MAP = {
    '植物 / 草类蛊材': '植物 / 草类', '矿物 / 石料类蛊材': '矿物 / 石料',
    '兽材 / 血肉类蛊材': '兽材 / 血肉', '火焰类（仙材）': '火焰（仙材）',
    '美酒 / 香料类': '美酒 / 香料', '特殊物质 / 能量类': '特殊物质 / 能量',
}
CAT_DECLARED = {}
mat_rows, cat = [], None
for ln in mat_lines:
    m = re.match(r'^[一二三四五六]、(.+?)（(\d+)\s*条）', ln)
    if m:
        cat = CAT_MAP[m.group(1).strip()]
        CAT_DECLARED[cat] = int(m.group(2))
        continue
    if not cat or ln.startswith('材料') or set(ln) <= set('- '):
        continue
    mm = re.match(r'^(.+?)\s{2,}(\S+)\s+已核实\s+(.+)$', ln)
    if mm:
        raw_name = mm.group(1).strip()
        base = {
            '分类': cat,
            '出现次数': None if mm.group(2) == '-' else int(mm.group(2)),
            '求证': '已核实',
            '作用说明': mm.group(3).strip(),
            '仙材': cat == '火焰（仙材）',
        }
        # Q70：合写名拆开，每个名字代表一种材料；重复名（光阴河水）不拆
        names = raw_name.split('/') if '/' in raw_name else [raw_name]
        for nm in names:
            row = dict(base); row['名称'] = nm.strip()
            if len(names) > 1: row['合写来源'] = raw_name
            mat_rows.append(row)

# 重复与合写名如实登记
from collections import Counter
name_counts = Counter(r['名称'] for r in mat_rows)
dup = [n for n, c in name_counts.items() if c > 1]
slash = [r['名称'] for r in mat_rows if '/' in r['名称']]
# 去重：同名的保留首次出现，登记「亦见于」字段
mat_unique, seen = [], {}
for r in mat_rows:
    if r['名称'] in seen:
        seen[r['名称']]['亦见于分类'].append(r['分类'])
        continue
    r = dict(r)
    r['亦见于分类'] = []
    seen[r['名称']] = r
    mat_unique.append(r)

MAT = {
    'meta': {
        '标题': '青茅山 · 材料图鉴',
        '来源文件': MAT_SRC.name,
        '取用状态': '暂定材料列表（用户提供，第十轮）',
        '标称总数': 107,
        '分类小计之和': sum(CAT_DECLARED.values()),
        '实际列出行数': len(mat_rows),
        '去重后收录': len(mat_unique),
        '数字口径': 'Q69：以实际内容为准（用户修订过，部分描述可能漏写）；标称 107 / 分类小计 101 / 原文 87 行为参考，合写名拆开后以去重条目收录',
        '重复名': dup,
        '合写名拆分': {'原合写名': slash, '口径': 'Q70：拆开，每个名字代表一种材料；重复名不拆'},
        '分类小计（标称）': CAT_DECLARED,
        '分类小计（实际）': dict(Counter(r['分类'] for r in mat_unique)),
        '次数口径': '「-」= 原文未给次数；仅 参须 / 灰烬 / 玉石 标 1 次',
        '求证': '全部标注已核实',
        '合写名处理': '暂按一条合写名收录，是否拆成多条待确认',
        '仙材': '火焰类整体标 仙材；地极天罡 / 冰心 说明里亦涉仙材用词，未擅自扩大标记',
        '剧情': '留空，由用户自写',
    },
    '材料': mat_unique,
}


# Q26：图鉴描述改为纯机制效果陈述（只做减法：剥离剧情/人物句，保留机制句；不新增数值）
KW = ('伤害','真元','冷却','护盾','力量','速度','概率','每回合','收入空窍','提升','减免','恢复',
      '消耗','增加','降低','持续','回合','层','奴役','治疗','闪避','净化','反伤','吸血','隐身',
      '灼烧','潮湿','中毒','冻伤','冻结','禁疗','叠加','获得','使用','立即','%','％','点','次')
PLOT = ('方源','古月一族','白凝冰','曾经','这蛊','是用来','像是一只','描述：','类别：','补录',
        '炼蛊大会','传承','商队','三王','都敏俊','宝黄天','天庭','作者','小说','原文','章节',
        '可比','而是仙蛊','在炼','出现','记载着','长成之后','草类天然','只有灌注','能散发光',
        '能赐予','专门针对','等于是偏门','这酒虫','这段','里面记载','能维持','可大量')
def mechanize(text):
    if not text: return '作用原文未给出 · 待校订'
    keep = []
    for seg in re.split(r'[。；;]+', str(text)):
        seg = seg.strip(' ，,、:：')
        if not seg or any(x in seg for x in PLOT): continue
        if any(x in seg for x in KW): keep.append(seg)
    return ('；'.join(keep) + '。') if keep else '作用原文未给出 · 待校订'

# ============================================================ 二、蛊虫
gu_text = GU_SRC.read_text(encoding='utf-8')
gu_lines = gu_text.splitlines()
old = json.loads((ROOT / '蛊虫图鉴.json').read_text(encoding='utf-8'))
old_gu, old_noise = old.get('蛊虫', []), old.get('噪声候选', [])

def in_book(name):
    return name in gu_text

mis_gu = [g for g in old_gu if not in_book(g['名称'])]
mis_noise = [g for g in old_noise if not in_book(g['名称'])]
kept_gu = [g for g in old_gu if in_book(g['名称'])]
kept_noise = [g for g in old_noise if in_book(g['名称'])]
# 可复跑：首次跑完误录已从名录里删除，登记清单要从上一版 meta 继承，不能丢
_prev = old.get('meta', {}).get('误录删除', {})
_prev_count = old.get('meta', {}).get('本轮删除条数', 0)
def _uniq(a, b):
    out, seen = [], set()
    for x in list(a) + list(b):
        if x not in seen: seen.add(x); out.append(x)
    return out
mis_gu_names = _uniq([g['名称'] for g in mis_gu], _prev.get('入册误录', []))
mis_noise_names = _uniq([g['名称'] for g in mis_noise], _prev.get('噪声误录', []))

# 手册里出现、旧图鉴两处都没有的 → 补录
old_names = {g['名称'] for g in old_gu} | {g['名称'] for g in old_noise}
z_now, added = None, []
for ln in gu_lines:
    m = re.match(r'^([一二三])转\s*共\s*\d+\s*条', ln)
    if m:
        z_now = {'一': 1, '二': 2, '三': 3}[m.group(1)]
        continue
    mm = re.match(r'^\s*·?\s*(.+?)（(\d+)次）', ln)
    if mm and z_now:
        n = mm.group(1).strip()
        if n not in old_names and len(n) <= 12 and not re.search(r'^[这和但而是将比几运令需选自从对于用还白令]', n):
            added.append({'名称': n, '转数': z_now, '流派': None, '流派原文': '未明确',
                          '出现次数': int(mm.group(2)), '类别': None, '描述原文': None,
                          '机制摘要': None, '校订状态': '待校订', '来源': GU_SRC.name,
                          '补录': '第十轮：新手册出现、旧图鉴两处均无'})
            old_names.add(n)
kept_gu.extend(added)

# 手册修订：一转带明确数值/机制的条目，原样摘录进 机制摘要
REVISED = {}
z_now = None
for i, ln in enumerate(gu_lines):
    m = re.match(r'^([一二三])转\s*共\s*\d+\s*条', ln)
    if m:
        z_now = {'一': 1, '二': 2, '三': 3}[m.group(1)]
        continue
    mm = re.match(r'^\s*·\s*(.+?)（(\d+)次）(.+)$', ln)
    if mm and z_now == 1:
        name, tail = mm.group(1).strip(), mm.group(3).strip().rstrip('，,')
        if re.search(r'(伤害|真元|冷却|护盾|力量|速度|概率|每回合|收入空窍|提升|减免|恢复|消耗|增加|降低)', tail):
            # 附后续「描述」行（若有）
            desc = None
            for j in range(i + 1, min(i + 4, len(gu_lines))):
                if gu_lines[j].strip().startswith('描述：'):
                    desc = gu_lines[j].strip()[3:].strip(); break
                if re.match(r'^\s*·', gu_lines[j]): break
            REVISED[name] = {'原文机制': tail, '原文描述': desc, '转数': 1}
for g in kept_gu:
    if g['名称'] in REVISED:
        g['机制摘要'] = REVISED[g['名称']]['原文机制']
        if REVISED[g['名称']]['原文描述'] and not g.get('描述原文'):
            g['描述原文'] = REVISED[g['名称']]['原文描述']
        g['修订状态'] = '第十轮：手册补充机制原文（数值未接入战斗）'

# Q26：为每条蛊虫生成「机制陈述」，图鉴界面只显示它（描述原文保留作校订依据）
for g in kept_gu:
    g['机制陈述'] = mechanize(g.get('机制摘要') or g.get('描述原文'))
    g['描述呈现口径'] = '纯机制效果陈述（只做减法，不新增数值）'

# 手册新增的三段权威机制（原样摘录，不改写）
MOON_RAW = next((l.strip() for l in gu_lines if l.startswith('注意，收入空窍')), '')
BUFF_RAW = next((l.strip() for l in gu_lines if l.startswith('然后是机制')), '')
DEBUFF_RAW = next((l.strip() for l in gu_lines if l.strip().startswith('灼烧')), '')
MOON_TABLE = [
    {'月相': '新月', '效果原文': '蛊虫的基础属性增加20%，比如造成的伤害，附加的防御或护盾，造成的治疗，增益效果等，消耗和冷却不受影响'},
    {'月相': '峨眉月', '效果原文': '蛊虫的真元消耗降低50%'},
    {'月相': '上弦月', '效果原文': '冷却降低50%，最少降低一回合，无冷却则不降低'},
    {'月相': '盈凸月', '效果原文': '真元消耗增加10%，造成的伤害/护盾或治疗增加40%'},
    {'月相': '满月', '效果原文': '造成的伤害或治疗增加50%，有冷却的冷却降低2回合，基础属性增加20%'},
    {'月相': '亏凸月', '效果原文': '所有的蛊虫消耗增加5%，伤害降低5%'},
    {'月相': '下弦月', '效果原文': '造成伤害时赋予目标一回合禁疗，若是伤害被护盾抵挡，则怎加20%的伤害'},
    {'月相': '残月', '效果原文': '攻击每次攻击附带目标最大生命值5%的伤害，并且造成的伤害的50%用于恢复自身'},
]
DEBUFF_TABLE = [
    {'名称': '灼烧', '原文': '每层受到最大生命值1%的火伤，可叠层'},
    {'名称': '潮湿', '原文': '每层受到水道伤害增加5%并且速度降低5%'},
    {'名称': '中毒', '原文': '每层流失3%最大生命，并且速度降低10，速度降低不受层数影响'},
    {'名称': '冻伤', '原文': '速度降低10，每层受到冰伤增加5%，超过6层时转为一层冻结'},
    {'名称': '冻结', '原文': '无法行动 1 回合'},
    {'名称': '禁疗', '原文': '受到治疗 -X% 或无法治疗'},
]
BUFF_TABLE = [
    {'名称': '叠层', '原文': '所有可叠层的效果默认每回合减一层'},
    {'名称': '护盾', '原文': '可以抵挡伤害，同名蛊虫的护盾不叠加'},
    {'名称': '吸血', '原文': '造成伤害的 X% 转化为生命，对护盾伤害可能不吸血'},
    {'名称': '反伤', '原文': '受到攻击时反弹 X% 伤害，持续伤害无效'},
    {'名称': '隐身', '原文': '敌方无法选中，被侦测/范围技能破解'},
    {'名称': '净化', '原文': '移除 1~2 个减益'},
    {'名称': '闪避', '原文': '有概率免疫伤害'},
]

MECH = {
    '来源': GU_SRC.name,
    '取用状态': '第十轮 · 部分修订，原样摘录登记；未擅自接入战斗数值',
    '装备口径': '收入空窍大致就是穿上装备的意思',
    '月相口径': '月相为完整 8 月相；月相加成仅限带有月相词条的蛊虫受到加成',
    '月相原文': MOON_RAW, '月相八相': MOON_TABLE,
    'buff原文': BUFF_RAW, 'buff词条': BUFF_TABLE,
    'debuff原文': DEBUFF_RAW, 'debuff词条': DEBUFF_TABLE,
    '一转数值条目': REVISED,
    '数值接入状态': '暂不接入：现有战斗仍用第九轮锁定的 月光蛊80/溪流蛊90/熊力蛊+30 与 moonBonus()=×1；待用户裁定',
}

# 合炼链 / 系列链沿用旧档（手册末尾「开局期合炼路线速查」一致）
GU = {
    'meta': {
        '标题': '一至三转蛊虫图鉴',
        '来源文件': GU_SRC.name,
        '取用状态': '第十轮 · 部分修订；以本手册全文为唯一权威名录',
        '手册统计': {'一转': 95, '二转': 59, '三转': 169, '合计': 323},
        '解析统计': {
            '入图鉴': len(kept_gu),
            '一转': sum(1 for g in kept_gu if g['转数'] == 1),
            '二转': sum(1 for g in kept_gu if g['转数'] == 2),
            '三转': sum(1 for g in kept_gu if g['转数'] == 3),
            '噪声候选': len(kept_noise),
            '本轮补录': len(added), '有机制摘要': sum(1 for g in kept_gu if g.get('机制摘要')),
            '流派留空待校订': sum(1 for g in kept_gu if not g.get('流派')),
        },
        '名录清洗': '以新手册全文为唯一权威；不匹配条目直接删除，不保留删除附录（Q80）',
        '取用口径': '流派「未明确」→ 留空 + 待校订，不推断；界面只显示「机制陈述」（纯机制），描述原文保留作校订依据',
        '噪声处理': '疑似切词残片单独放 噪声候选 区，不进商店池、不进掉落池，供人工复核',
        '剧情': '留空',
    },
    '蛊虫': kept_gu,
    '噪声候选': kept_noise,
    '合炼链': old.get('合炼链', []),
    '系列升级链': old.get('系列升级链', []),
    '三寨流派': old.get('三寨流派', {}),
    '修订机制': MECH,
}

# 阶段2v：噪声候选全部删除（用户批注「不需要了」）；保留删除留痕在 docs/
kept_noise = []

# ============================================================ 三、落盘
(ROOT / '材料图鉴.json').write_text(json.dumps(MAT, ensure_ascii=False, indent=2), encoding='utf-8')
(ROOT / '蛊虫图鉴.json').write_text(json.dumps(GU, ensure_ascii=False, indent=2), encoding='utf-8')

# 图鉴数据.js：双击主页面时同目录加载；含蛊虫 + 材料 + 修订机制
# 阶段2e：四至五转蛊虫收录段（单独一段，不改 1~3 转入册 275 条口径）
EXT45 = []
_p45 = ROOT / '四至五转蛊虫表.json'
if _p45.exists():
    for _x in json.loads(_p45.read_text(encoding='utf-8')).get('蛊虫', []):
        EXT45.append({'名称': _x['名称'], '转数': _x['转数'], '流派': _x.get('流派'),
                      '机制陈述': _x.get('战斗', ''), '校订状态': _x.get('置信度', ''),
                      '来源': '蛊真人_四至五转蛊虫手册_考据修订与数值机制版',
                      '收录册': '四~五转', '冒险': _x.get('冒险', ''),
                      '词条': _x.get('词条', []), '带月相词条': _x.get('带月相词条', False)})
js_payload = {'蛊虫': kept_gu, '四至五转蛊虫': EXT45,
              '噪声候选': kept_noise, '合炼链': GU['合炼链'],
              '系列升级链': GU['系列升级链'], '三寨流派': GU['三寨流派'],
              '修订机制': MECH, '材料': mat_unique, '材料分类': list(CAT_DECLARED.keys()),
              '材料meta': MAT['meta']}
(ROOT / '图鉴数据.js').write_text(
    'window.GU_DATA = ' + json.dumps(js_payload, ensure_ascii=False) + ';\n', encoding='utf-8')

print('材料：标称', MAT['meta']['标称总数'], '分类小计', MAT['meta']['分类小计之和'],
      '实际行', len(mat_rows), '去重收录', len(mat_unique), '重复', dup, '合写', slash)
print('蛊虫：旧入册', len(old_gu), '→', len(kept_gu), '（删', len(mis_gu), '补', len(added), '）')
print('      旧噪声', len(old_noise), '→', len(kept_noise), '（删', len(mis_noise), '）')
print('      误录合计', len(mis_gu_names) + len(mis_noise_names), '条：', mis_gu_names + mis_noise_names)
print('修订：月相', len(MOON_TABLE), '相 / buff', len(BUFF_TABLE), '条 / debuff', len(DEBUFF_TABLE),
      '条 / 一转数值条目', len(REVISED), '条')
