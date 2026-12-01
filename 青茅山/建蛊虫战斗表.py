#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""青茅山 · 四至五转蛊虫收录 + 蛊虫/野怪战斗表现编译（阶段 2e）

产出（全部可由本脚本幂等重建）：
  · 四至五转蛊虫表.json   —— 手册 318 条原始结构化收录（四转 148 / 五转 170）
  · 蛊虫战斗表.json       —— 1~3 转 251 条 + 4~5 转 318 条 = 569 条，
                              「效果原文 / 战斗：」编译为可结算 effects
  · 怪物战斗表现.json     —— 20 历练点 / 40 普通怪 / 20 首领，共 80 条
                              「特点 / 首领特性 / 附带」编译为可结算 traits
  · engine.js 内 GU_BATTLE 段 —— 同源内嵌，双端 + 服务端共用一份口径
  · docs/资料/            —— 原始手册留档

设计取舍（用户「优先落地已收录的蛊虫和野怪的战斗表现」）：
  · 1~3 转 251 条与 20 点野怪：本轮起在战斗里逐条结算（Q148/Q149/Q76 落地）
  · 4~5 转 318 条：收录入册 + 同样编译 effects，但加「转数门槛」，
    玩家 zhuan < 蛊虫转数时不可释放（手册 §1.1 明写 9500 伤害对一转 300 血是秒杀级）
  · 月相：按游戏日 8 相循环 + 进入战斗锁定 + 只有带〔月相〕词条的蛊虫吃加成，
    Boss 不吃；具体八相倍率仍挂起返回 ×1（Q75 数值表未给，不擅自造）
  · 原稿自带数值的 4 只（月光/溪流/熊力/灵涎）保持显式定义与旧日志不变
"""
import json, re, shutil, collections
from pathlib import Path

ROOT = Path(__file__).resolve().parent
SRC = Path('/data/inputs/蛊真人_四至五转蛊虫手册_考据修订与数值机制版.txt')
OLD = ROOT/'蛊虫加强表.json'
MOB = ROOT/'历练点怪物表.json'

STATUS = ['威慑免疫', '灼烧', '潮湿', '中毒', '冻伤', '冻结', '禁疗',
          '护盾', '吸血', '反伤', '隐身', '净化', '闪避',
          '定身', '睡眠', '沉默', '麻痹', '封印', '失声', '侦测', '标记']
CONTROL = ['定身', '睡眠', '沉默', '麻痹', '冻结', '封印', '失声', '威慑免疫']
SKIP_SEG = re.compile(
    r'^\s*(持续\d+回合|一直持续|持续极短|冷却\d+回合|无冷却|'
    r'消耗[\d,]+点真元|无真元消耗|真元不足则效果提前结束|使用后消耗自身|'
    r'于每回合结束时行动|占用\s*\d+\s*个友方位|继承自身\d+%属性|被动|'
    r'可叠层效果每回合结束减\s*1\s*层|受月相影响|本场战斗内|'
    r'每回合结束减\s*1\s*层|无法叠层|不叠层|同名护盾不叠加|'
    r'按字面结算|使用后|无冷却|首回合不可行动|进入隐身但本回合无法行动|'
    r'战斗层[：:]|冒险层[：:]|\[并入\]|\[推·低\])\s*$')
TIERS = {
  1: {'缩放':1,'单体':50,'群体':40,'护盾':80,'治疗':40,'冷却':1,'真元':50},
  2: {'缩放':3,'单体':210,'群体':180,'护盾':360,'治疗':180,'冷却':2,'真元':60},
  3: {'缩放':10,'单体':950,'群体':800,'护盾':1600,'治疗':850,'冷却':3,'真元':70},
  4: {'缩放':30,'单体':2850,'群体':2400,'护盾':4800,'治疗':2550,'冷却':4,'真元':100},
  5: {'缩放':100,'单体':9500,'群体':8000,'护盾':16000,'治疗':8500,'冷却':5,'真元':150},
}
REGION_GU = ['涸泽蛊', '推杯换盏蛊', '金龙蛊', '金杯银盏蛊', '旁推侧引蛊', '移步换形蛊']


def num(x):
    return int(str(x).replace(',', '').strip())


# ---------------------------------------------------------------------------
# ① 手册解析：318 条原始收录
# ---------------------------------------------------------------------------
def parse_manual():
    s = SRC.read_text(encoding='utf-8')
    sec3 = s[s.index('三、四转凡蛊总表'):s.index('四、五转凡蛊总表')]
    sec4 = s[s.index('四、五转凡蛊总表'):s.index('五、残片 / 异名 / 仙蛊 处置清单')]
    out = []
    for z, sec in ((4, sec3), (5, sec4)):
        school = None
        cur = None
        for line in sec.splitlines():
            l = line.strip()
            m = re.match(r'^■\s*(.+?)\s+[\d]+\s*条', l)
            if m:
                school = m.group(1).strip(); continue
            m = re.match(r'^·\s*([^｜\n]+?)｜([^｜\n]+?)｜(.+)$', l)
            if m:
                if cur: out.append(cur)
                head2 = m.group(2).strip()
                # 标题形如「名｜流派｜标签」；若第二段是推证标签则流派取章头
                lp = school or (head2 if not head2.startswith('[') else None)
                cur = {
                    '名称': m.group(1).strip(), '转数': z,
                    '流派': lp, '标题流派栏': head2,
                    '来源标签': m.group(3).strip(), '字段': {}, '章头流派': school,
                }
                continue
            m = re.match(r'^\s*(战斗|冒险|原文|订正|来源|备注|状态|弊端|机制|特性)：\s*(.*)$', line)
            if m and cur is not None:
                cur['字段'][m.group(1)] = m.group(2).strip()
        if cur: out.append(cur)
    # 置信度 / 考据来源
    for x in out:
        src = x['字段'].get('来源', '')
        m = re.search(r'置信度[：:]\s*([^｜|]+)', src)
        x['置信度'] = m.group(1).strip() if m else '未标注'
        x['来源类型'] = src.split('｜')[0].strip() if src else x['来源标签']
        x['词条'] = [w for w in STATUS if w in (x['字段'].get('战斗', '') + x['来源标签'])]
        x['带月相词条'] = ('〔月相〕' in x['来源标签'] or '月相' in x['字段'].get('战斗', '')
                       or '〔月相〕' in x['字段'].get('战斗', ''))
        x['地域压制'] = None
        if x['名称'] in REGION_GU:
            x['地域压制'] = {
                'base_rank': 5 if x['名称'] == '推杯换盏蛊' else z,
                'origin_realm': '南疆',
                '压制': '进入非本籍地域 cur_rank = base_rank - 1，绝对数值按 cur_rank 档位重算',
                '涸泽链': x['名称'] == '推杯换盏蛊' or x['名称'] == '涸泽蛊',
            }
        x['联动回改'] = []
    return out


# ---------------------------------------------------------------------------
# ② 战斗描述 → effects（569 条共用）
# ---------------------------------------------------------------------------
CN_NUM = {'一':1,'二':2,'三':3,'四':4,'五':5,'六':6,'七':7,'八':8,'九':9,'十':10}
CNRE = r'[一二三四五六七八九十\d]+'
def cnnum(x):
    x = str(x).strip()
    return int(x) if x.isdigit() else CN_NUM.get(x, 1)
ST = '|'.join(STATUS)
CT = '|'.join(CONTROL)

# 有序：具体句式在前，通用兜底在后；同位置只取第一个命中（见 compile_effect 的 span 去重）
EFFECT_RULES = [
    # —— 伤害：统一覆盖「造成 X 点 Y 伤 / X 的伤害 / 全体 / N 个目标各 / 自动结算」——
    ('damage', r'(?:对敌方(单体|全体|\s*\d+\s*个目标各?)?\s*)?造成\s*([\d,]+)\s*(?:点|的)?\s*([\u4e00-\u9fa5]{0,3})?伤(?:害)?',
     lambda m: {'type':'damage','target':'enemy_all' if (m[1] and '全体' in m[1]) else 'enemy',
                'value':num(m[2]),'count':(int(re.search(r'\d+',m[1]).group())
                    if m[1] and re.search(r'\d+',m[1]) else 1),'school':m[3] or None}),
    ('damage', r'结算\s*([\d,]+)\s*点伤害',
     lambda m: {'type':'damage','target':'enemy','value':num(m[1]),'延迟':True}),
    # —— 护盾 / 减伤 ——
    ('shield', r'(?:为(自身|友方单体|友方全体)附加|为自身附加|获得|附加|生出|共)\s*([\d,]+)\s*点护盾(?:与(\d+)%伤害减免)?',
     lambda m: {'type':'shield','target':{'自身':'self','友方单体':'ally','友方全体':'ally_all'}.get(m[1],'self'),
                'value':num(m[2]),'减伤':int(m[3])/100 if m[3] else 0}),
    ('reduce', r'(?:获得|得到)?\s*(\d+)%伤害减免',
     lambda m: {'type':'damage_reduce','value':int(m[1])/100}),
    ('reduce', r'伤害减免\s*\+\s*(\d+)%',
     lambda m: {'type':'damage_reduce','value':int(m[1])/100}),
    # —— 治疗 / 真元 ——
    ('heal', r'为(友方单体|友方全体|自身|友方)恢复\s*([\d,]+)\s*点生命',
     lambda m: {'type':'heal','target':{'友方单体':'ally','友方全体':'ally_all','自身':'self','友方':'ally'}[m[1]],
                'value':num(m[2])}),
    ('heal_pct', r'恢复自身最大生命值\s*(\d+)%',
     lambda m: {'type':'heal_pct','value':int(m[1])/100}),
    ('regen', r'每回合(?:结束|开始)时?.{0,16}?恢复自身最大生命值\s*(\d+)%',
     lambda m: {'type':'regen','value':int(m[1])/100}),
    ('zy', r'恢复自身\s*([\d,]+)\s*点真元',
     lambda m: {'type':'zy','value':num(m[1])}),
    ('zy', r'为友方单体恢复\s*([\d,]+)\s*点真元',
     lambda m: {'type':'zy','value':num(m[1]),'target':'ally'}),
    ('zy_cost', r'每回合开始时消耗\s*([\d,]+)\s*点真元',
     lambda m: {'type':'zy_cost','value':num(m[1])}),
    # —— 状态词条（中文数字 / 阿拉伯数字都吃）——
    ('cleanse_status', r'移除\s*(' + CNRE + r')\s*层(' + ST + r')',
     lambda m: {'type':'cleanse_status','name':m[2],'layers':cnnum(m[1])}),
    ('status', r'(?:附加|叠加|获得)\s*(' + CNRE + r')\s*层?(' + ST + r')',
     lambda m: {'type':'status','name':m[2],'layers':cnnum(m[1]),'target':'enemy'}),
    ('status', r'(?:使|令)?(?:敌方单体|敌方全体)?\s*(' + CT + r')\s*(' + CNRE + r')\s*回合',
     lambda m: {'type':'status','name':m[1],'layers':cnnum(m[2]),'target':'enemy','unit':'回合'}),
    ('status', r'(?:使自身|使友方单体)?进入隐身|首回合隐身|进入1回合隐身',
     lambda m: {'type':'status','name':'隐身','layers':2,'target':'self'}),
    ('status', r'免疫\s*(' + CNRE + r')\s*次威慑类控制',
     lambda m: {'type':'status','name':'威慑免疫','layers':cnnum(m[1]),'target':'self'}),
    ('immune_hit', r'免疫\s*(' + CNRE + r')\s*次伤害',
     lambda m: {'type':'immune_hit','layers':cnnum(m[1])}),
    ('immune_status', r'(' + ST + r')免疫',
     lambda m: {'type':'immune_status','name':m[1]}),
    ('cleanse', r'净化(?:自身|友方单体|友方全体)?\s*(?:全部|(' + CNRE + r')(?:~(' + CNRE + r'))?)\s*个?减益',
     lambda m: {'type':'cleanse','count':(99 if '全部' in m[0] else cnnum(m[2] or m[1])),'target':'self'}),
    # —— 属性增减（枚举，避免误抓叙事文本）——
    ('buff', r'(所有蛊虫造成的伤害|冰道伤害|火道伤害|生命上限|真元上限|全属性|判定成功率|力量|速度|伤害|命中|闪避|减伤|防御)\s*([+-]|增加|降低|提高)\s*(\d+)\s*(%|点)?',
     lambda m: {'type':'buff','stat':m[1],'delta':(1 if m[2] in ('+','增加','提高') else -1)*int(m[3]),
                'unit':m[4] or '点','target':'enemy' if '敌方' in m[0] else 'self'}),
    # —— 吸血 / 反伤 / 分担 / 穿透 ——
    ('lifesteal', r'吸血\s*(\d+)%|造成的伤害的\s*(\d+)%转化为生命',
     lambda m: {'type':'lifesteal','value':int(m[1] or m[2])/100}),
    ('reflect', r'反弹\s*(\d+)%\s*伤害',
     lambda m: {'type':'reflect','value':int(m[1])/100}),
    ('split', r'分担自身受到的\s*(\d+)%伤害',
     lambda m: {'type':'split','value':int(m[1])/100}),
    ('pierce', r'无视护盾与\s*(\d+)%防御',
     lambda m: {'type':'pierce','value':int(m[1])/100,'ignore_shield':True}),
    ('pierce', r'无视\s*(\d+)%防御', lambda m: {'type':'pierce','value':int(m[1])/100}),
    ('pierce', r'无视闪避|必定命中（不受闪避影响）', lambda m: {'type':'pierce','value':0,'true_hit':True}),
    # —— 召唤 / 侦测 / 行动 / 标记 / 交换 ——
    ('summon', r'召唤\s*(\d+)\s*个([^，；,（(]{1,14})',
     lambda m: {'type':'summon','count':int(m[1]),'kind':m[2].replace('单位助战','').strip()}),
    ('detect', r'(?:侦测|侦察)敌方全体(?:并移除其隐身)?', lambda m: {'type':'detect'}),
    ('extra', r'指定\s*1\s*名友方本回合额外行动\s*1\s*次|本回合立即获得\s*1\s*次额外行动',
     lambda m: {'type':'extra_action'}),
    ('mark', r'标记敌方单体', lambda m: {'type':'mark'}),
    ('swap', r'与敌方单体交换位置', lambda m: {'type':'swap'}),
    ('judge', r'下一次判定成功率\s*\+\s*(\d+)%|判定成功率\s*\+\s*(\d+)%',
     lambda m: {'type':'judge','value':int(m[1] or m[2])/100}),
    ('rank_shift', r'每只使目标\s*cur_rank\s*\+1',
     lambda m: {'type':'rank_shift','value':1}),
    ('consume', r'使用后消耗自身', lambda m: {'type':'consume'}),
    ('passive', r'被动', lambda m: {'type':'passive'}),
    ('delay', r'首回合不可行动', lambda m: {'type':'delay','turns':1}),
    ('self_skip', r'进入隐身但本回合无法行动|使用当回合跳过行动进入蓄力',
     lambda m: {'type':'self_skip','turns':1}),
]


def compile_effect(text, z, name):
    """把一条战斗原文编译成 effects + 元数据。未命中的片段保留为 flavor 日志。"""
    t = (text or '').strip()
    effects, covered = [], []
    spans = []   # 已消费的字符区间；同位置只取第一个命中的规则，避免双份结算
    for _, pat, mk in EFFECT_RULES:
        for m in re.finditer(pat, t):
            a, b = m.span()
            if any(not (b <= x or a >= y) for x, y in spans): continue
            try:
                e = mk([m.group(0)] + list(m.groups()))
            except Exception:
                continue
            # mk 收到的是 [整串, g1, g2, ...]，索引从 1 开始
            e['raw'] = m.group(0)
            effects.append(e); covered.append((a, b, m.group(0))); spans.append((a, b))
    # 真元 / 冷却 / 持续（中文数字也吃）
    zy = None; cd = None; dur = None
    m = re.search(r'消耗\s*([\d,]+)\s*点真元', t)
    if m: zy = num(m[1])
    if '无真元消耗' in t: zy = 0
    if '无冷却' in t: cd = 0
    else:
        m = re.search(r'冷却\s*(' + CNRE + r')\s*回合', t)
        if m: cd = cnnum(m[1])
    m = re.search(r'持续\s*(' + CNRE + r')\s*回合', t)
    if m: dur = cnnum(m[1])
    if '一直持续' in t: dur = 99
    consume = '使用后消耗自身' in t
    # 未解析片段 → flavor（保留原文，战斗里照实写日志，不静默吞掉）
    chars = list(t)
    for a, b, _ in covered:
        for i in range(a, b): chars[i] = '，'
    left = ''.join(chars)
    flavors = []
    for seg in re.split(r'[，；;]', left):
        seg = seg.strip().strip('，；; ')
        if not seg or SKIP_SEG.match(seg): continue
        if re.fullmatch(r'[\d,]+点真元|冷却\d+回合|持续\d+回合', seg): continue
        if re.match(r'^(弊端|机制|战斗层|冒险层)[：:]', seg): continue
        if len(seg) < 3: continue
        flavors.append(seg)
    # 兜底：功能 / 叙事 / 冒险层蛊不硬造伤害，战斗里按原文写日志（忠于手册）
    ACTIVE = ('damage','shield','heal','heal_pct','regen','zy','status','summon','buff',
              'cleanse','cleanse_status','detect','extra_action','mark','swap','judge',
              'rank_shift','consume','pierce','lifesteal','reflect','split',
              'damage_reduce','immune_hit','immune_status','passive')
    if not any(e['type'] in ACTIVE for e in effects):
        effects.append({'type':'flavor',
                        'raw':'〔功能蛊 · 战斗层无数值表现，冒险层效果见收录表〕','兜底':True})
    return {
        '真元': zy if zy is not None else TIERS[z]['真元'],
        '冷却': cd if cd is not None else TIERS[z]['冷却'],
        '持续': dur, '消耗自身': consume,
        '词条': [w for w in STATUS if w in t],
        '带月相词条': ('〔月相〕' in t or '受月相影响' in t or '月相' in t),
        'effects': effects, '未解析片段': flavors,
    }


# ---------------------------------------------------------------------------
# ③ 怪物表现文本 → traits
# ---------------------------------------------------------------------------
TRAIT_RULES = [
    # —— 召唤 ——
    ('summon', r'每回合结束召唤\s*(\d+)\s*只([^（(，；]{1,14})（?场上最多\s*(\d+)\s*只）?',
     lambda m: {'type':'summon','count':int(m[1]),'kind':m[2].strip(),'max':int(m[3])}),
    ('summon', r'每回合结束召唤\s*(\d+)\s*只([^（(，；]{1,14})',
     lambda m: {'type':'summon','count':int(m[1]),'kind':m[2].strip(),'max':2}),
    ('max_summon', r'场上最多\s*(\d+)\s*只', lambda m: {'type':'max_summon','max':int(m[1])}),
    # —— 攻击 / 受击附带状态 ——
    ('on_attack_status', r'(?:每次|先手|攻击)?攻击(?:时|使目标|附加)?\s*(' + CNRE + r')\s*层(' + ST + r')',
     lambda m: {'type':'on_attack_status','layers':cnnum(m[1]),'name':m[2]}),
    ('on_attack_status', r'自身攻击附带\s*(' + CNRE + r')\s*层(' + ST + r')',
     lambda m: {'type':'on_attack_status','layers':cnnum(m[1]),'name':m[2]}),
    ('on_hit_status', r'自身受击时(?:给攻击者|反弹)\s*(' + CNRE + r')\s*层(' + ST + r')',
     lambda m: {'type':'on_hit_status','layers':cnnum(m[1]),'name':m[2]}),
    ('on_hit_status', r'受击结算时反弹\s*(' + CNRE + r')\s*层(' + ST + r')',
     lambda m: {'type':'on_hit_status','layers':cnnum(m[1]),'name':m[2]}),
    ('reflect', r'(?:受击结算时)?反弹\s*(\d+)%\s*伤害',
     lambda m: {'type':'reflect','value':int(m[1])/100}),
    ('periodic_status', r'每回合结束对敌方全体附加\s*(' + CNRE + r')\s*层(' + ST + r')',
     lambda m: {'type':'periodic_status','every':1,'layers':cnnum(m[1]),'name':m[2]}),
    ('periodic_status', r'每\s*(\d+)\s*回合对单体附加\s*(' + CNRE + r')\s*层(' + ST + r')',
     lambda m: {'type':'periodic_status','every':int(m[1]),'layers':cnnum(m[2]),'name':m[3]}),
    # —— 免疫 / 命中 / 闪避 / 减伤 ——
    ('immune', r'免疫(' + ST + r')', lambda m: {'type':'immune','name':m[1]}),
    ('immune', r'(' + ST + r')免疫', lambda m: {'type':'immune','name':m[1]}),
    ('hit_down', r'命中\s*-\s*(\d+)%', lambda m: {'type':'hit_down','value':int(m[1])/100}),
    ('evade', r'闪避\s*\+\s*(\d+)%', lambda m: {'type':'evade','value':int(m[1])/100}),
    ('damage_reduce', r'减伤\s*(\d+)%', lambda m: {'type':'damage_reduce','value':int(m[1])/100}),
    ('pierce', r'(?:攻击)?无视(?:目标)?\s*(\d+)%\s*减伤',
     lambda m: {'type':'pierce','value':int(m[1])/100}),
    # —— 护盾 / 蓄力 / 倍攻 / 群体 ——
    ('shield_every', r'每\s*(\d+)\s*回合获得\s*([\d,]+)\s*点护盾',
     lambda m: {'type':'shield_every','every':int(m[1]),'value':num(m[2])}),
    ('shield_first', r'战斗首回合获得\s*([\d,]+)\s*点护盾',
     lambda m: {'type':'shield_first','value':num(m[1])}),
    ('shield', r'获得\s*([\d,]+)\s*点护盾',
     lambda m: {'type':'shield_first','value':num(m[1])}),
    ('charge', r'首回合蓄力，下回合对单体造成\s*(\d+)\s*倍攻击伤害',
     lambda m: {'type':'charge','mul':int(m[1])}),
    ('charge', r'使用当回合蓄力，下回合对单体造成\s*(\d+)\s*倍攻击伤害',
     lambda m: {'type':'charge','mul':int(m[1])}),
    ('atk_mul', r'对单体造成\s*([\d.]+)\s*倍攻击伤害',
     lambda m: {'type':'atk_mul','mul':float(m[1])}),
    ('aoe_ratio', r'对敌方全体造成\s*(\d+)%\s*攻击力的伤害',
     lambda m: {'type':'aoe_ratio','ratio':int(m[1])/100}),
    ('aoe', r'每\s*(\d+)\s*回合对敌方全体造成\s*1\s*次',
     lambda m: {'type':'aoe','every':int(m[1])}),
    ('lifesteal', r'造成伤害的\s*(\d+)%\s*转化为生命|吸血[：:]?\s*(\d+)%',
     lambda m: {'type':'lifesteal','value':int(m[1] or m[2])/100}),
    # —— 速度 / 先手 / 伤害加成 / 侦测 / 隐身 ——
    ('speed_up', r'(?:自身)?速度\s*\+\s*(\d+)', lambda m: {'type':'speed_up','value':int(m[1])}),
    ('speed_down', r'(?:攻击使目标|使其)?速度降低\s*(\d+)',
     lambda m: {'type':'speed_down','value':int(m[1])}),
    ('first_strike', r'先于目标行动|抢得先手|抢先手', lambda m: {'type':'first_strike'}),
    ('damage_up', r'与友方单位同回合攻击时伤害\s*\+\s*(\d+)%',
     lambda m: {'type':'damage_up','value':int(m[1])/100}),
    ('hp_threshold', r'对生命值低于\s*(\d+)%\s*的目标伤害\s*\+\s*(\d+)%',
     lambda m: {'type':'hp_threshold','hp':int(m[1])/100,'value':int(m[2])/100}),
    ('detect', r'(?:侦测敌方全体|破隐身|破解隐身)', lambda m: {'type':'detect'}),
    ('stealth', r'战斗首回合进入隐身|首回合隐身', lambda m: {'type':'stealth'}),
    ('stealth_bonus', r'破隐当次攻击伤害\s*\+\s*(\d+)%',
     lambda m: {'type':'stealth_bonus','value':int(m[1])/100}),
    ('multi', r'战斗内限出场\s*(\d+)~(\d+)\s*只且每只攻击按\s*(\d+)%\s*结算',
     lambda m: {'type':'multi','min':int(m[1]),'max':int(m[2]),'ratio':int(m[3])/100}),
    ('heal_every', r'每\s*(\d+)\s*回合恢复\s*([\d,]+)\s*点',
     lambda m: {'type':'heal_every','every':int(m[1]),'value':num(m[2])}),
]

def compile_traits(text):
    t = (text or '').strip()
    traits, covered, spans = [], [], []
    for _, pat, mk in TRAIT_RULES:
        for m in re.finditer(pat, t):
            a, b = m.span()
            if any(not (b <= x or a >= y) for x, y in spans): continue
            try:
                e = mk([m.group(0)] + list(m.groups()))
            except Exception:
                continue
            e['raw'] = m.group(0); traits.append(e)
            covered.append((a, b)); spans.append((a, b))
    chars = list(t)
    for a, b in covered:
        for i in range(a, b): chars[i] = '；'
    left = ''.join(chars)
    flavor = [x.strip() for x in re.split(r'；|，', left)
              if x.strip() and not re.fullmatch(r'[\d~只\s%点回合内且每按结算]+', x.strip())]
    return {'traits': traits, '原文': t, '未解析片段': flavor[:6]}


# ---------------------------------------------------------------------------
# ④ engine.js 内嵌块
# ---------------------------------------------------------------------------
def gu_battle_js(gu_compact, mob_compact, meta):
    gj = json.dumps(gu_compact, ensure_ascii=False, separators=(',', ':'))
    mj = json.dumps(mob_compact, ensure_ascii=False, separators=(',', ':'))
    return f'''  /* === GU_BATTLE_BEGIN === 由 建蛊虫战斗表.py 生成，勿手改 === */
  // 阶段2e：569 条蛊虫（1~3 转 251 + 4~5 转 318）+ 60 只野怪的战斗表现，同源单一口径
  const GU_BATTLE = {{
    meta: {json.dumps(meta, ensure_ascii=False)},
    gu: {gj},
    mob: {mj},
    tiers: {json.dumps(TIERS, ensure_ascii=False)},
    status: {json.dumps(STATUS, ensure_ascii=False)},
    control: {json.dumps(CONTROL, ensure_ascii=False)}
  }};
  /** 蛊虫转数（用于释放门槛）；未收录返回 null */
  function guRankOf(n) {{ const g = GU_BATTLE.gu[n]; return g ? g.转数 : null; }}
  /** 转数门槛：4~5 转需达对应转数才可用（手册 §1.1 高转对低转秒杀级压制）；
   *  1~3 转沿用项目既有口径，本轮全部可释放，优先落地已收录蛊虫的战斗表现 */
  function canCastGu(n, zhuan) {{
    const z = guRankOf(n);
    if (z == null) return false;
    if (z <= 3) return true;
    return (Number(zhuan) || 1) >= z;
  }}
  /** 冒险层月相：每游戏日推进 1 相、8 日一轮；进入战斗锁定当日 */
  function moonPhaseOfDays(days) {{
    const P = ['新月','蛾眉月','上弦月','盈凸月','满月','亏凸月','下弦月','残月'];
    return P[((Math.floor(Math.max(0, days)) % 8) + 8) % 8];
  }}
  function moonCycleIndex(days) {{ return ((Math.floor(Math.max(0, days)) % 8) + 8) % 8; }}
  /** 阶段2r：八相完整效果（手册 §三 143~150）；仅带〔月相〕词条的蛊调用，Boss 不吃月相 */
  function moonEffectFor(days) {{
    const fx = (CFG.MOON_PHASE_FX || [])[moonCycleIndex(days || 0)];
    return fx || {{ valueMul: 1, costMul: 1, cdCut: 0, cdCutPct: 0 }};
  }}
  /** 月相加成：仅限带〔月相〕词条的蛊虫；返回该相的数值倍率 */
  function moonBonusFor(tags, days) {{
    if (!tags || !tags.length) return 1;
    return moonEffectFor(days).valueMul || 1;
  }}
  /** 阶段2e：把编译表并入 GU_SKILLS，4 只原稿自带数值蛊保留显式定义（只补 effects） */
  for (const k in GU_BATTLE.gu) {{
    if (!Object.prototype.hasOwnProperty.call(GU_SKILLS, k))
      GU_SKILLS[k] = Object.assign({{ legacy: false }}, GU_BATTLE.gu[k]);
    else {{
      GU_SKILLS[k].effects = GU_BATTLE.gu[k].effects;
      GU_SKILLS[k].转数 = GU_BATTLE.gu[k].转数;
      GU_SKILLS[k].词条 = GU_BATTLE.gu[k].词条;
      GU_SKILLS[k].带月相词条 = GU_BATTLE.gu[k].带月相词条;
    }}
  }}
  /* === GU_BATTLE_END === */'''


# ---------------------------------------------------------------------------
# ⑤ main
# ---------------------------------------------------------------------------
def main():
    man = parse_manual()
    assert len(man) == 318, '手册正式条目应为 318，实得 %d' % len(man)
    assert sum(1 for x in man if x['转数'] == 4) == 148
    assert sum(1 for x in man if x['转数'] == 5) == 170
    assert all('战斗' in x['字段'] for x in man), '存在缺战斗字段的条目'

    # 联动回改（第九节）登记到对应条目
    s = SRC.read_text(encoding='utf-8')
    tail = s[s.index('九、与一~三转手册的联动回改'):]
    for x in man:
        for line in tail.splitlines():
            if line.strip().startswith('· ' + x['名称'] + '：'):
                x['联动回改'].append(line.strip()[2:])

    # 收录表
    collected = {
        'meta': {
            '标题': '青茅山 · 四至五转蛊虫收录表（考据修订与数值机制版）',
            '来源文件': SRC.name,
            '整理日期': '2026-11-30',
            '原始条目': 330, '正式条目': len(man),
            '四转': 148, '五转': 170,
            '删除移出': 65, '按原型回填正名': 16,
            '流派补标': 106, '置信度': dict(collections.Counter(x['置信度'] for x in man)),
            '档位': TIERS,
            '地域压制索引': REGION_GU,
            '新增状态词条': ['定身','睡眠','沉默','麻痹','封印','失声','威慑免疫'],
            '收录口径': '原始手册 330 条 → 正式 318 条；本表按「战斗 / 冒险 / 原文 / 订正 / 来源」'
                        '逐栏结构化，不动原文与考据结论。',
            '战斗接入': '全部 318 条已编译进 蛊虫战斗表.json；受转数门槛约束，'
                        '玩家 zhuan < 蛊虫转数时不可释放（不破坏一转平衡）。',
            '未落地': '冒险层效果（赶路格数 / 直达 / 储物 / 传信 / 炼蛊 / 延寿等）、'
                      '地域压制实例（南疆籍 / 北原籍双实例与涸泽链）、合炼界面、跨转蛊卵启用',
        },
        '蛊虫': [{
            '名称': x['名称'], '转数': x['转数'], '流派': x['流派'],
            '章头流派': x['章头流派'], '标题流派栏': x['标题流派栏'],
            '来源标签': x['来源标签'], '置信度': x['置信度'], '来源类型': x['来源类型'],
            '词条': x['词条'], '带月相词条': x['带月相词条'],
            '地域压制': x['地域压制'], '联动回改': x['联动回改'],
            '战斗': x['字段'].get('战斗',''), '冒险': x['字段'].get('冒险',''),
            '原文': x['字段'].get('原文',''), '订正': x['字段'].get('订正',''),
            '来源': x['字段'].get('来源',''),
        } for x in man],
    }
    (ROOT/'四至五转蛊虫表.json').write_text(
        json.dumps(collected, ensure_ascii=False, indent=2), encoding='utf-8')

    # 编译 569 条
    old = json.loads(OLD.read_text(encoding='utf-8'))
    gu = {}
    dup = []
    for g in old['蛊虫']:
        n = g['名称']; z = int(g['转数'])
        c = compile_effect(g.get('效果原文',''), z, n)
        gu[n] = {
            '名称': n, '转数': z, '收录册': '一~三转', '流派': g.get('流派'),
            '机制陈述': g.get('效果原文',''), '冒险层': g.get('冒险层',[]),
            '原稿自带数值': bool(g.get('原稿自带数值')),
            '真元': c['真元'], '冷却': c['冷却'], '持续': c['持续'],
            '消耗自身': c['消耗自身'], '词条': c['词条'],
            '带月相词条': bool(g.get('带月相词条')) or c['带月相词条'],
            'effects': c['effects'], '未解析片段': c['未解析片段'],
        }
    # 4 只原稿自带数值蛊：显式定义优先（引擎里保留），这里补齐机制陈述
    for n, desc in (('熊力蛊','增加30点力量，持续5回合'),
                    ('灵涎蛊','使用后每回合恢复最大生命值10%+40点，持续3回合')):
        if n not in gu:
            c = compile_effect(desc, 1, n)
            gu[n] = {'名称':n,'转数':1,'收录册':'原稿显式','流派':None,
                     '机制陈述':desc,'冒险层':[],'原稿自带数值':True,
                     '真元':30,'冷却':5,'持续':3,'消耗自身':False,
                     '词条':[],'带月相词条':False,'effects':c['effects'],
                     '未解析片段':[]}
    for x in man:
        n = x['名称']; z = x['转数']
        c = compile_effect(x['字段'].get('战斗',''), z, n)
        if n in gu:
            dup.append({'名称':n,'一~三转档':gu[n]['转数'],'本册档':z,
                        '处置':'战斗表按低转优先（先接低转，高转登记在 同名异转）'})
            continue
        gu[n] = {
            '名称': n, '转数': z, '收录册': '四~五转', '流派': x['流派'],
            '机制陈述': x['字段'].get('战斗',''), '冒险层': [x['字段'].get('冒险','')],
            '原稿自带数值': False,
            '真元': c['真元'], '冷却': c['冷却'], '持续': c['持续'],
            '消耗自身': c['消耗自身'], '词条': c['词条'],
            '带月相词条': x['带月相词条'] or c['带月相词条'],
            'effects': c['effects'], '未解析片段': c['未解析片段'],
            '地域压制': x['地域压制'],
            '原文': x['字段'].get('原文',''), '订正': x['字段'].get('订正',''),
            '来源': x['字段'].get('来源',''), '置信度': x['置信度'],
        }
    # 同名不同转（4~5 转内部重复）
    seen = set(); internal_dup = []
    for x in man:
        if x['名称'] in seen: internal_dup.append(x['名称'])
        seen.add(x['名称'])

    compile_stats = {
        '条目': len(gu),
        '一~三转': sum(1 for g in gu.values() if g['转数'] <= 3),
        '四转': sum(1 for g in gu.values() if g['转数'] == 4),
        '五转': sum(1 for g in gu.values() if g['转数'] == 5),
        '带月相词条': sum(1 for g in gu.values() if g['带月相词条']),
        '含状态词条': sum(1 for g in gu.values() if g['词条']),
        'effects总数': sum(len(g['effects']) for g in gu.values()),
        '兜底条目': sum(1 for g in gu.values() if any(e.get('兜底') for e in g['effects'])),
        '同名跨册': dup, '四~五转内部重名': internal_dup,
        'effect类型': dict(collections.Counter(e['type'] for g in gu.values() for e in g['effects'])),
    }
    (ROOT/'蛊虫战斗表.json').write_text(
        json.dumps({'meta': {
            '标题': '青茅山 · 蛊虫战斗表现表（1~5 转同源）',
            '口径': '效果原文 / 战斗：→ 可结算 effects；未解析片段保留原文进战斗日志，不静默吞掉',
            '来源': ['蛊虫加强表.json（1~3 转 251 条）',
                     '四至五转蛊虫表.json（4~5 转 318 条）'],
            '转数门槛': 'canCastGu(n, zhuan)：玩家转数低于蛊虫转数不可释放',
            '档位': TIERS, '统计': compile_stats,
            '原稿显式': ['月光蛊','溪流蛊','熊力蛊','灵涎蛊'],
        }, '蛊虫': gu}, ensure_ascii=False, indent=2), encoding='utf-8')

    # 怪物战斗表现
    mobdoc = json.loads(MOB.read_text(encoding='utf-8'))
    mob, traits_n = {}, 0
    for pt in mobdoc['历练点']:
        for x in pt['普通怪']:
            c = compile_traits(x.get('特点',''))
            mob[x['名称']] = {'名称':x['名称'],'点位':pt['名称'],'类型':'普通怪',
                'HP':x['HP'],'攻':x['攻'],'减伤':x['减伤'],'速':x['速'],
                'traits':c['traits'],'原文':c['原文'],'未解析片段':c['未解析片段']}
            traits_n += len(c['traits'])
        b = pt.get('首领')
        if b:
            c1 = compile_traits(b.get('首领特性',''))
            c2 = compile_traits(b.get('附带',''))
            traits = c1['traits'] + c2['traits']
            mob[b['名称']] = {'名称':b['名称'],'点位':pt['名称'],'类型':'首领',
                '首领特性名':b.get('首领特性名'),'HP':b['HP'],'攻':b['攻'],
                '减伤':b['减伤'],'速':b['速'],
                'traits':traits,
                '原文': b.get('首领特性','')+' ／ '+b.get('附带',''),
                '未解析片段':(c1['未解析片段']+c2['未解析片段'])[:6]}
            traits_n += len(traits)
    (ROOT/'怪物战斗表现.json').write_text(
        json.dumps({'meta': {
            '标题':'青茅山 · 野怪战斗表现表',
            '来源':'历练点怪物表.json 的 特点 / 首领特性 / 附带',
            '历练点':len(mobdoc['历练点']),'怪物':len(mob),
            '编译traits':traits_n,
            'trait类型':dict(collections.Counter(t['type'] for m in mob.values() for t in m['traits'])),
            '结算位置':'engine.enemyTurn（服务端 advanceFights / 单机 fightTick 同源调用）',
        }, '怪物': mob}, ensure_ascii=False, indent=2), encoding='utf-8')

    # 原始手册留档
    (ROOT/'docs'/'资料').mkdir(parents=True, exist_ok=True)
    shutil.copyfile(SRC, ROOT/'docs'/'资料'/SRC.name)

    # 内嵌进 engine.js（精简：去掉长原文，控制体积）
    compact = {}
    for n, g in gu.items():
        compact[n] = {k: g[k] for k in ('转数','流派','真元','冷却','持续','消耗自身',
                                        '词条','带月相词条','effects','收录册','未解析片段') if k in g}
        compact[n]['机制陈述'] = (g['机制陈述'] or '')[:160]
    mobcompact = {n: {'名称':m['名称'],'类型':m['类型'],'traits':m['traits']}
                  for n, m in mob.items()}
    meta = {'条目':len(gu),'蛊虫战斗表':'蛊虫战斗表.json','怪物战斗表现':'怪物战斗表现.json',
            '收录':'四至五转蛊虫表.json','版本':'2e',
            '统计':compile_stats, '怪物':len(mob), 'traits':traits_n}
    p = ROOT/'engine.js'; eng = p.read_text(encoding='utf-8')
    block = gu_battle_js(compact, mobcompact, meta)
    pat = re.compile(r'  /\* === GU_BATTLE_BEGIN ===.*?/\* === GU_BATTLE_END === \*/', re.S)
    if pat.search(eng): eng = pat.sub(lambda m: block, eng, count=1)
    else:
        anchor = '  // ---------------- 开窍 / 元海 ----------------'
        if anchor not in eng: raise SystemExit('engine.js 缺 GU_BATTLE 插入锚点')
        eng = eng.replace(anchor, block + '\n\n' + anchor, 1)
    p.write_text(eng, encoding='utf-8')

    print('收录 4~5 转：%d 条（四转 %d / 五转 %d）' %
          (len(man), sum(1 for x in man if x['转数']==4), sum(1 for x in man if x['转数']==5)))
    print('蛊虫战斗表：%d 条（1~3转 %d / 四转 %d / 五转 %d），effects %d 条，兜底 %d 条' %
          (compile_stats['条目'], compile_stats['一~三转'], compile_stats['四转'],
           compile_stats['五转'], compile_stats['effects总数'], compile_stats['兜底条目']))
    print('effect 类型', compile_stats['effect类型'])
    print('同名跨册', len(dup), [d['名称'] for d in dup])
    print('野怪：%d 只，编译 traits %d 条，类型 %s' %
          (len(mob), traits_n, json.dumps(json.loads((ROOT/'怪物战斗表现.json').read_text(encoding='utf-8'))['meta']['trait类型'],ensure_ascii=False)))
    print('engine.js 已幂等内嵌 GU_BATTLE')



if __name__ == '__main__':
    main()

    # ---------------- 阶段2t：合炼 / 材料 / 图鉴 最终口径，跑完自动叠加，避免回退 ----------------
    try:
        import importlib.util as _ilu
        _p = Path(__file__).resolve().parent / '建2t合炼与材料.py'
        if _p.exists():
            _sp = _ilu.spec_from_file_location('gu2s_hook', _p)
            _m = _ilu.module_from_spec(_sp)
            _sp.loader.exec_module(_m)
            _m.build_all(verbose=False)
            print('阶段2t：合炼 / 材料 / 图鉴 / 裁定已叠加（新文件优先）')
    except Exception as _e:
        print('[阶段2t] 叠加跳过：', _e)
