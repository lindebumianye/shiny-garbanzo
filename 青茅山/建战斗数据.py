#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""青茅山 · 战斗数据生成器（阶段 2b：蛊虫加强表 + 历练点怪物表）

从用户提供的两份原始资料解析成权威 JSON，供 engine.js / server/index.js 运行时读取：
  · 历练点怪物表.json —— 20 个点 / 40 普通怪 / 20 首领 / 掉落 / 蛊虫挂靠 / 材料清单
  · 蛊虫加强表.json   —— 251 条蛊虫的战斗层数值（×1 / ×3 / ×10 已加强）/ 档位 / 月相 / 状态词条

用法：python3 建战斗数据.py
确定性强：同一份原文跑两次结果不漂移。解析异常单独记入 meta，供人工复核。
"""
import json, re, sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
DOC_GU = Path('/data/inputs/蛊真人_一至三转蛊虫手册_冒险回合双轨版_数值加强版.txt')
DOC_MOB = Path('/data/inputs/蛊真人_青茅山历练点怪物与掉落表_数值机制版.txt')

# 若交付包内自带原文副本（docs/资料/），优先用包内的，保证离线可重建
LOCAL_GU = ROOT/'docs'/'资料'/'蛊真人_一至三转蛊虫手册_冒险回合双轨版_数值加强版.txt'
LOCAL_MOB = ROOT/'docs'/'资料'/'蛊真人_青茅山历练点怪物与掉落表_数值机制版.txt'
DOC_GU = LOCAL_GU if LOCAL_GU.exists() else DOC_GU
DOC_MOB = LOCAL_MOB if LOCAL_MOB.exists() else DOC_MOB


def num(s):
    return int(str(s).replace(',', '').strip())


# =====================================================================
# 一、蛊虫加强表
# =====================================================================
TIERS = {
    1: {'缩放系数': 1,  '单体伤害': 50,  '群体伤害': 40,  '护盾': 80,   '治疗': 40,
        '冷却回合': 1, '真元消耗': 50, '说明': '一转，原稿基准'},
    2: {'缩放系数': 3,  '单体伤害': 210, '群体伤害': 180, '护盾': 360,  '治疗': 180,
        '冷却回合': 2, '真元消耗': 60, '说明': '二转 ×3（原《数值设计版》70）'},
    3: {'缩放系数': 10, '单体伤害': 950, '群体伤害': 800, '护盾': 1600, '治疗': 850,
        '冷却回合': 3, '真元消耗': 70, '说明': '三转 ×10（原《数值设计版》95）'},
    4: {'缩放系数': 30, '单体伤害': 2850,'群体伤害': 2400,'护盾': 4800, '治疗': 2550,
        '冷却回合': 4, '真元消耗': 100,'说明': '四转参考 ×30，手册止于三转'},
}

MOON_PHASES = [
    ('新月',   '蛊虫基础属性+20%（伤害／防御／护盾／治疗／增益数值等）；消耗和冷却不受影响'),
    ('峨眉月', '真元消耗-50%'),
    ('上弦月', '冷却-50%（降幅至少1回合）；无冷却者不生效'),
    ('盈凸月', '真元消耗+10%，造成的伤害／护盾或治疗+40%'),
    ('满月',   '造成的伤害或治疗+50%；有冷却者冷却-2回合；基础属性+20%（两条独立乘区可叠加）'),
    ('亏凸月', '所有参与月相结算的蛊虫真元消耗+5%、伤害-5%'),
    ('下弦月', '造成伤害时赋予目标1回合禁疗；若伤害被护盾抵挡，则增加20%的伤害'),
    ('残月',   '每次攻击附带目标最大生命值5%的伤害；造成伤害的50%用于恢复自身（吸血）'),
]

STATUS = [
    ('护盾', '可以抵挡伤害；同名蛊虫的护盾不叠加'),
    ('吸血', '造成伤害的 X% 转化为生命；对护盾造成的伤害可能不吸血'),
    ('反伤', '受到攻击时反弹 X% 伤害；持续伤害无效'),
    ('隐身', '敌方无法选中；被侦测／范围技能破解'),
    ('净化', '移除 1~2 个减益'),
    ('闪避', '有概率免疫伤害'),
    ('灼烧', '每层受到最大生命值1%的火伤，可叠层'),
    ('潮湿', '每层受到水道伤害+5%并且速度-5%'),
    ('中毒', '每层流失3%最大生命，并且速度降低10；速度降低不受层数影响'),
    ('冻伤', '速度降低10，每层受到冰伤+5%；超过6层时转为1层冻结'),
    ('冻结', '无法行动 1 回合'),
    ('禁疗', '受到治疗 -X% 或无法治疗'),
]

G_RULES = [
    ('G1','每条蛊虫可同时拥有战斗层与冒险层两套效果，互不替代'),
    ('G2','冒险层以游戏日为单位：每移动1格／探索／采集／扎营推进1日，每场战斗结束推进1日'),
    ('G3','收入空窍 = 装备／持有：战斗层进入战斗即生效；永久成长类累计值写入存档'),
    ('G4','「每回合消耗X点真元」：战斗层回合开始扣，冒险层按每游戏日扣，不足则暂停'),
    ('G5','恢复／产出／附加层数：战斗层回合结束结算，冒险层按每游戏日结算'),
    ('G6','召唤与奴役单位：占1个友方位、每回合结束行动；冒险层转为随队随从可跨场景携带'),
    ('G7','隐身／伪装／侦测：战斗层按隐身词条；冒险层用于潜行、避开遭遇、探开地图格'),
    ('G8','冒险层原生效果：存储／运输／传信／延寿／修为／资质／炼蛊／屋舍等按原文生效'),
    ('G9','月相推进：冒险层每游戏日推进1相，8日一轮；进入战斗锁定当日月相，整场不变'),
    ('G10','X% 概率／若先手：战斗层使用瞬间判定1次；冒险层在触发事件时判定1次'),
    ('G11','跨蛊／跨道具依赖：冒险层保留原文依赖；战斗层另给自洽结算避免卡死'),
    ('G12','使用后消耗自身 + 本回合结束触发：即时消耗，延时效果挂入回合结束队列'),
    ('G13','赶路格数：速度+2~5→2格 / +8~15→3格 / +20~25→4格；飞行类另加通行权限；多个取最高不叠乘'),
    ('G14','直达目的地：破空／化光遁走／宇道空间类可直达已探索或已标记目的地，不推进途经格游戏日'),
    ('G15','战斗层与冒险层共用同一真元值与生命值；冒险层消耗写入存档，战斗结束不回滚'),
]

FLOW_SCHOOLS = ['宇道','人道','气道','奴道','智道','星道','阵道','炼道','金道','木道',
                '水道','火道','土道','风道','光道','暗道','律道','力道','食道','画道',
                '偷道','运道','云道','雷道','信道','音道','骨道','魂道','剑道','刀道',
                '血道','毒道','月道','变化道','冰道']

ORIGINAL_FIVE = ['水箭蛊','溪流蛊','旋风蛊','痕石蛊','月光蛊']   # 原稿自带数值，倍率=1 一字未动


def parse_gu():
    lines = DOC_GU.read_text(encoding='utf-8').splitlines()
    # §七 范围：'七、蛊虫总表' → '八、待考'
    try:
        s = next(i for i,l in enumerate(lines) if l.startswith('七、蛊虫总表'))
        e = next(i for i,l in enumerate(lines) if l.startswith('八、待考'))
    except StopIteration:
        raise SystemExit('蛊虫手册 §七 边界未找到')
    block = lines[s:e]
    zhuan = 0
    cur = None
    items, bad = [], []
    for raw in block:
        line = raw.rstrip()
        if line in ('一转','二转','三转'):
            zhuan = {'一转':1,'二转':2,'三转':3}[line]; continue
        if line.startswith('【'):
            continue
        if line.startswith('· '):
            if cur: items.append(cur)
            body = line[2:]
            m = re.match(r'^(.+?)（(\d+)次）｜(.+)$', body)
            if not m:
                bad.append(body[:80]); cur = None; continue
            name, times, rest = m.group(1).strip(), int(m.group(2)), m.group(3)
            parts = rest.split('｜')
            school = parts[0].strip() if parts else ''
            moon = '〔月相〕' in rest
            # 效果段 = 去掉流派 / 〔月相〕 标记后的所有内容，保留原文
            eff = '｜'.join(parts[1:]) if len(parts) > 1 else ''
            eff = eff.replace('〔月相〕', '').strip(' ｜')
            if not eff and len(parts) == 1:
                eff = ''   # 只有流派段的被动条目
            cd = 0
            mc = re.search(r'冷却(\d+)\s*回合', eff)
            if mc: cd = int(mc.group(1))
            zy = 0
            mz = re.search(r'消耗(\d+)\s*点真元', eff)
            if mz: zy = int(mz.group(1))
            # 绝对数值提取（伤害 / 护盾 / 治疗）
            dmg = [num(x) for x in re.findall(r'([\d,]+)\s*点(?:的)?[\u4e00-\u9fa5]{0,4}伤', eff)]
            dmg += [num(x) for x in re.findall(r'造成\s*([\d,]+)\s*的?伤害', eff)]
            shield = [num(x) for x in re.findall(r'([\d,]+)\s*点护盾', eff)]
            heal = [num(x) for x in re.findall(r'恢复\s*([\d,]+)\s*点生命', eff)]
            heal += [num(x) for x in re.findall(r'([\d,]+)\s*点治疗', eff)]
            cur = {
                '名称': name, '转数': zhuan, '流派': school if school in FLOW_SCHOOLS else school,
                '出现次数': times, '带月相词条': moon,
                '效果原文': eff, '冷却回合': cd, '真元消耗': zy,
                '伤害数值': sorted(set(dmg)), '护盾数值': sorted(set(shield)),
                '治疗数值': sorted(set(heal)),
                '档位': TIERS[zhuan]['缩放系数'],
                '冒险层': [], '考据': [], '描述': [],
                '原稿自带数值': name in ORIGINAL_FIVE,
            }
        elif line.startswith('↳ 冒险：') and cur:
            cur['冒险层'].append(line[len('↳ 冒险：'):].strip())
        elif line.startswith('↳ 考据：') and cur:
            cur['考据'].append(line[len('↳ 考据：'):].strip())
        elif line.startswith('↳ 描述：') and cur:
            cur['描述'].append(line[len('↳ 描述：'):].strip())
        elif line.startswith('↳ ') and cur:
            cur['冒险层'].append(line[2:].strip())
    if cur: items.append(cur)

    # 档位抽样校验：一转 50 / 二转 210 / 三转 950 必须在解析结果里出现
    tier_hit = {}
    for z, v in ((1,50),(2,210),(3,950)):
        tier_hit[z] = sum(1 for x in items if x['转数']==z and v in x['伤害数值'])
    data = {
      'meta': {
        '标题': '青茅山 · 一至三转蛊虫加强表（冒险 / 回合双轨版 · 数值加强版解析）',
        '来源文件': DOC_GU.name, '解析条目': len(items), '解析异常': bad,
        '档位': {str(k): v for k,v in TIERS.items()},
        '档位抽样命中': tier_hit,
        '缩放范围': {
          '缩放': '造成的 X 点伤害 / X 点护盾 / 恢复 X 点生命·治疗，按所在转数 ×1 / ×3 / ×10',
          '不缩放': '百分比、冷却回合、真元消耗、状态层数、持续时间、概率、力量／速度点数',
          '真元池': '随转数按 ×3 / ×10 同步放大',
          '原稿自带数值': ORIGINAL_FIVE,
        },
        '流派总表': FLOW_SCHOOLS,
        '月相机制': {
          '适用范围': '仅限带〔月相〕词条的蛊虫；本版 5 只月道蛊全部标注，当前只有月道蛊参与',
          '月相': [{'名称': a, '效果': b} for a,b in MOON_PHASES],
          '推进': '冒险层每游戏日推进1相，8日一轮；进入战斗锁定当日，整场不变',
          '歧义处理': '亏凸月「所有蛊虫」解释为「所有参与月相结算的蛊虫」；满月两条独立乘区可叠加',
        },
        '状态词条': [{'词条': a, '效果': b} for a,b in STATUS],
        '双轨结算约定': [{'编号': a, '要点': b} for a,b in G_RULES],
        '实装边界': '251 条加强数值已全部落表；战斗技能表 GU_SKILLS 现有 4 只一转蛊为项目既有实现，'
                   '与手册一转档并列保留；其余条目的逐条战斗结算留下一轮（用户：先实装，有问题后面再提）',
      },
      '蛊虫': items,
    }
    return data


# =====================================================================
# 二、历练点怪物表
# =====================================================================
MOB_TIERS = {
    '1转档': {'普通HP':'150~230','普通攻':'20~28','首领HP':'600~660','首领攻':'30~38',
              '减伤':'0~10%','速度':'4~16','对标':'一转初～中'},
    '2转档': {'普通HP':'700~950','普通攻':'80~100','首领HP':'2600~2700','首领攻':'90~110',
              '减伤':'0~18%','速度':'4~14','对标':'二转初～中'},
    '3转档': {'普通HP':'3200~4200','普通攻':'230~290','首领HP':'11800~12200','首领攻':'280~330',
              '减伤':'5~15%','速度':'5~14','对标':'三转初～中'},
    '4转档': {'普通HP':'6000~7500','普通攻':'550~650','首领HP':'13800~14200','首领攻':'420~450',
              '减伤':'5~12%','速度':'8~9','对标':'三转巅峰～四转初'},
}

# 地图 30 个地点 → 怪物表 20 个历练点的显式映射（精确优先，近似标注依据，用户后续可改）
PLACE_MAP = [
    ('东坡蜂箱',       '东坡蜂箱',         '精确'),
    ('野松林',         '野松林',           '精确'),
    ('狗熊岭',         '狗熊岭',           '精确'),
    ('白骨原',         '白骨原',           '精确'),
    ('黄金山',         '黄金山',           '精确'),
    ('月兰花海（月兰坡）','月兰花海',       '精确（去括号别名）'),
    ('地下溶洞 · 灵泉', '地下溶洞·灵泉',   '精确（去空格）'),
    ('大瀑布',         '大瀑布',           '精确'),
    ('深潭 · 黄贝',    '深潭·苦贝',        '近似：同为瀑布下深潭贝类点，地图名为「深潭·苦贝」'),
    ('山脚草甸',       '山鹿草甸',         '近似：同为草甸鹿群点，地图名为「山鹿草甸」'),
    ('月下竹林',       '月下竹林',         '精确'),
    ('狮子岭',         '狮子岭',           '精确'),
    ('黑棘林',         '黑棘林',           '精确'),
    ('猴群石林',       '猴群石林',         '精确'),
    ('刺猬岭',         '刺棘林',           '近似：同为棘刺猪／荆棘点，地图名为「刺棘林」'),
    ('豺狼领地',       '豺狼领地',         '精确'),
    ('花酒行者遗迹',   '花酒行商',         '近似：同为花酒行者线，地图为设施「花酒行商」'),
    ('月兰花田',       '月兰花田',         '精确'),
    ('溪湾分支',       '溪流分支',         '近似：同为溪流分支水系点，地图名为「溪流分支」'),
]


def parse_mob():
    lines = DOC_MOB.read_text(encoding='utf-8').splitlines()
    # §三 范围：'三、分点明细' → '四、全表材料清单'
    try:
        s = next(i for i,l in enumerate(lines) if l.startswith('三、分点明细'))
        e = next(i for i,l in enumerate(lines) if l.startswith('四、全表材料清单'))
    except StopIteration:
        raise SystemExit('怪物表 §三 边界未找到')
    block = lines[s:e]

    region, point, cur_normal, cur_boss = '', None, None, None
    points, bad = [], []

    def flush():
        nonlocal point
        if point: points.append(point)

    for raw in block:
        line = raw.strip()
        if line.startswith('■ '):
            flush(); point = None; region = line[2:].strip(); continue
        if line.startswith('◆ '):
            flush()
            m = re.match(r'^◆ (.+) · (\d)转档 · (.+)$', line)
            if not m: bad.append('点位行：'+line[:80]); point=None; continue
            left, ztier, src = m.group(1), m.group(2)+'转档', m.group(3)
            # 类型取最后一对括号
            mm = re.match(r'^(.+?)（([^（）]+)）$', left)
            if mm: name, ptype = mm.group(1).strip(), mm.group(2).strip()
            else: name, ptype = left.strip(), '未标'
            point = {'名称': name, '原名': left, '大区': region, '类型': ptype,
                     '推荐档位': ztier, '来源标注': src,
                     '地形': '', '普通怪': [], '首领': None, '备注': '', '修订': ''}
            cur_normal = cur_boss = None
            continue
        if not point: continue
        if line.startswith('地形：'): point['地形'] = line[3:].strip(); continue
        if line == '普通怪：': continue
        # 普通怪
        m = re.match(r'^· (.+?)｜HP ([\d,]+)｜攻 ([\d,]+)｜减伤 (\d+)%｜速 (\d+)｜特点：(.+)$', line)
        if m:
            cur_normal = {'名称': m.group(1).strip(), 'HP': num(m.group(2)),
                          '攻': num(m.group(3)), '减伤': int(m.group(4)),
                          '速': int(m.group(5)), '特点': m.group(6).strip(),
                          '掉落': [], '蛊虫掉落': None}
            point['普通怪'].append(cur_normal); cur_boss = None; continue
        # 首领
        m = re.match(r'^★ (.+?) ·【(.+?)】｜HP ([\d,]+)｜攻 ([\d,]+)｜减伤 (\d+)%｜速 (\d+)$', line)
        if m:
            cur_boss = {'名称': m.group(1).strip(), '首领特性名': m.group(2).strip(),
                        'HP': num(m.group(3)), '攻': num(m.group(4)),
                        '减伤': int(m.group(5)), '速': int(m.group(6)),
                        '首领特性': '', '附带': '', '掉落': [], '蛊虫掉落': None}
            point['首领'] = cur_boss; cur_normal = None; continue
        if line.startswith('掉落：'):
            items = [x.strip() for x in line[3:].strip().split('、') if x.strip()]
            (cur_normal or cur_boss)['掉落'] = items; continue
        if line.startswith('蛊虫掉落：'):
            m = re.match(r'^蛊虫掉落：(.+?) · (\d+)% —— (.+)$', line)
            if m:
                (cur_normal or cur_boss)['蛊虫掉落'] = {
                    '蛊名': m.group(1).strip(), '概率': int(m.group(2))/100,
                    '依据': m.group(3).strip()}
            else: bad.append('蛊虫掉落：'+line[:80])
            continue
        if line.startswith('首领特性：') and cur_boss:
            cur_boss['首领特性'] = line[5:].strip(); continue
        if line.startswith('附带：') and cur_boss:
            cur_boss['附带'] = line[3:].strip(); continue
        if line.startswith('备注：'): point['备注'] = line[3:].strip(); continue
        if line.startswith('▸ 修订：'): point['修订'] = line[5:].strip(); continue
    flush()

    # §四 材料清单
    materials = {}
    try:
        s4 = next(i for i,l in enumerate(lines) if l.startswith('四、全表材料清单'))
        e4 = next(i for i,l in enumerate(lines) if l.startswith('五、掉落与转数挂钩建议'))
    except StopIteration:
        s4 = e4 = len(lines)
    cat = None
    for raw in lines[s4:e4]:
        line = raw.strip()
        m = re.match(r'^\[(.+?)（(\d+)）\]$', line)
        if m: cat = m.group(1); materials[cat] = {'标称': int(m.group(2)), '条目': []}; continue
        if cat and line and not line.startswith('说明：') and not line.startswith('合计') \
           and not line.startswith('元石：') and not line.startswith('---') and not line.startswith('四、'):
            if '、' in line: materials[cat]['条目'] = [x.strip() for x in line.split('、') if x.strip()]

    # §六 蛊虫掉落索引（交叉校验）
    gu_index = []
    try:
        s6 = next(i for i,l in enumerate(lines) if l.startswith('六、蛊虫掉落索引'))
        e6 = next(i for i,l in enumerate(lines) if l.startswith('补充投放建议'))
    except StopIteration:
        s6 = e6 = len(lines)
    for raw in lines[s6:e6]:
        line = raw.strip()
        m = re.match(r'^(.+?)｜(\d+)%｜(.+?)｜(.+?)｜(.+)$', line)
        if m and not line.startswith('蛊名｜'):
            gu_index.append({'蛊名': m.group(1).strip(), '概率': int(m.group(2))/100,
                             '点位': m.group(3).strip(), '怪物': m.group(4).strip(),
                             '依据': m.group(5).strip()})

    world = json.loads((ROOT/'大地图.json').read_text(encoding='utf-8'))
    place_names = set(world['PLACES'].keys())
    mapping, unmapped = [], []
    for mob_name, map_name, basis in PLACE_MAP:
        ok = (map_name is None) or (map_name in place_names)
        if not ok: bad.append('映射目标不存在：'+str(map_name))
        row = {'怪表点位': mob_name, '地图地点': map_name,
               '依据': basis, '已挂载': bool(map_name and ok)}
        mapping.append(row)
        if not row['已挂载']: unmapped.append(mob_name)

    data = {
      'meta': {
        '标题': '青茅山 · 历练点怪物与掉落表（数值机制版 v2 · 连乘口径解析）',
        '来源文件': DOC_MOB.name,
        '统计': {'大区': len(set(p['大区'] for p in points)), '历练点': len(points),
                 '普通怪': sum(len(p['普通怪']) for p in points),
                 '首领': sum(1 for p in points if p['首领']),
                 '已挂载地图地点': sum(1 for r in mapping if r['已挂载']),
                 '未挂载': unmapped},
        '解析异常': bad,
        '怪物数值档位': MOB_TIERS,
        '难度约束': [
          '首领每回合攻击约为玩家同转初阶血量的 9%~13%，7 回合累计承伤约 75%',
          '每只首领只有 1 个首领特性 + 最多 1 条附带机制；普通怪最多 1 条特点',
          '周期性护盾统一改为每 3 回合获得一次（一转60 / 二转250 / 三转1100），同名不叠加',
          '召唤物场上上限 1~2 只，按 G6 于每回合结束时行动',
          '工蜂战斗内限出场 2~3 只且每只攻击按 60% 结算',
          '全部可叠层效果每回合结束减 1 层；反伤对持续伤害无效；吸血对护盾伤害不生效',
          '设计目标：同转初阶单人带 2~4 只同转蛊，6~9 回合通关',
        ],
        '刷怪概率': {
          '普通野怪': 0.40, '首领': 0.15,
          '口径': 'Q136 按推荐：同一次 roll 分段（0~0.40 普通 / 0.40~0.55 首领 / 其余无事），不重复遇怪',
          'Q137': '野猪王只出竹林深处；其余历练点的 15% 段出该点怪物表的首领（不是野猪王）',
          '竹林（非深处）': 0.25,
          '竹林深处': {'普通野猪': 0.40, '野猪王': 0.15},
          '野猪': {'HP': 300, '攻': 40, '速': 8},
          '野猪王': {'HP': 500, '攻': 60, '速': 12},
        },
        '材料清单': materials,
        '蛊虫掉落索引': gu_index,
        '跨转掉落': '低转点掉高转蛊时按「未炼化的蛊卵／合炼材料」入库，达到对应转数后启用',
        '实装边界': '全部 20 点数值／机制／掉落／蛊虫挂靠已落表；战斗内「首领特性 / 附带 / 怪物特点」的'
                   '逐条状态结算留下一轮，本轮只把 HP/攻/减伤/速 与掉落实装进战斗',
      },
      '历练点': points,
      '地点映射': mapping,
      '地图未挂怪表的地点': sorted(place_names - {r['地图地点'] for r in mapping if r['地图地点']}),
    }
    return data


def main():
    for p in (DOC_GU, DOC_MOB):
        if not p.exists(): raise SystemExit('缺原始资料：'+str(p))
    gu = parse_gu(); mob = parse_mob()
    (ROOT/'蛊虫加强表.json').write_text(json.dumps(gu, ensure_ascii=False, indent=2), encoding='utf-8')
    (ROOT/'历练点怪物表.json').write_text(json.dumps(mob, ensure_ascii=False, indent=2), encoding='utf-8')
    print('蛊虫加强表：%d 条，解析异常 %d，档位抽样 %s' %
          (len(gu['蛊虫']), len(gu['meta']['解析异常']), gu['meta']['档位抽样命中']))
    print('历练点怪物表：%d 点 / %d 普通怪 / %d 首领，映射 %d 个地图地点，未挂载 %s' %
          (mob['meta']['统计']['历练点'], mob['meta']['统计']['普通怪'],
           mob['meta']['统计']['首领'], mob['meta']['统计']['已挂载地图地点'],
           mob['meta']['统计']['未挂载']))
    print('材料分类 %d 类 / %d 项；蛊虫掉落索引 %d 条' %
          (len(mob['meta']['材料清单']),
           sum(len(v['条目']) for v in mob['meta']['材料清单'].values()),
           len(mob['meta']['蛊虫掉落索引'])))
    if gu['meta']['解析异常'] or mob['meta']['解析异常']:
        print('[!] 解析异常（已记入 meta，供人工复核）：')
        for x in gu['meta']['解析异常'][:5]: print('  蛊:', x)
        for x in mob['meta']['解析异常'][:5]: print('  怪:', x)

if __name__ == '__main__':
    main()
