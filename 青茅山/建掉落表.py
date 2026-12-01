#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""阶段 2q：补齐「历练点怪物与掉落表」汇总段（§四 材料清单 / §五 转数挂钩 / §六 蛊虫掉落索引）
   并落地用户修订清单里属于【纯数据 / 纯口径】的裁定。

输入（用户给定，一字不改）：
  /data/inputs/蛊真人_青茅山历练点怪物与掉落表_数值机制版.txt
  /data/inputs/青茅山_非剧情缺口全量清单部分修订版.txt

输出：掉落表.json / 掉落表.js / src 文档归档 / 怪表删误录 / 材料图鉴口径关单 / schema 裁定
幂等：连跑两次字节一致；不修改任何运行时代码。
"""
import io, json, re, shutil
from pathlib import Path

ROOT = Path(__file__).resolve().parent
INPUTS = Path('/data/inputs')
SRC_MOB = INPUTS / '蛊真人_青茅山历练点怪物与掉落表_数值机制版.txt'
SRC_LIST = INPUTS / '青茅山_非剧情缺口全量清单部分修订版.txt'
if not SRC_MOB.exists():
    SRC_MOB = ROOT / SRC_MOB.name
if not SRC_LIST.exists():
    SRC_LIST = ROOT / 'docs' / '非剧情缺口清单_用户批注原稿.txt'

# ---------- 1. 源文档归档（之前只解析了 §三 分点明细，原文没留档） ----------
shutil.copyfile(SRC_MOB, ROOT / '蛊真人_青茅山历练点怪物与掉落表_数值机制版.txt')
shutil.copyfile(SRC_LIST, ROOT / 'docs' / '非剧情缺口清单_用户批注原稿.txt')

text = SRC_MOB.read_text(encoding='utf-8')
lines = text.splitlines()

# ---------- 2. 解析 §四 全表材料清单 ----------
cats, cur = [], None
for ln in lines:
    m = re.match(r'^\[(.+?)（(\d+)）\]\s*$', ln)
    if m:
        cur = {'类别': m.group(1), '标称': int(m.group(2)), '材料': [], '说明': ''}
        cats.append(cur)
        continue
    if cur is None:
        continue
    if ln.startswith('  说明：'):
        cur['说明'] = ln.strip()[4:].strip()
        continue
    if ln.strip() and not ln.startswith(' ') and not ln.startswith('[') and not ln.startswith('-'):
        if cur['类别'] and not cur['材料'] and '、' in ln and '｜' not in ln and '合计' not in ln:
            cur['材料'] = [x.strip() for x in ln.split('、') if x.strip()]
        elif cur['类别'] and cur['材料']:
            cur = None   # 开始下一节（合计 / 元石说明 / 五、…）
    if ln.startswith('四、') and cur is not None and cur['材料']:
        cur = None
# 只保留 9 类（§四 范围内）
cats = [c for c in cats if c['类别'] in (
    '通用材料', '兽材专属', '虫材 / 毒材', '植物类', '矿物类', '魂道类',
    '酒食类', '水系类', '骨秘 / 土材类')]
all_mats = [m for c in cats for m in c['材料']]
assert len(cats) == 9 and len(all_mats) == 83 and len(set(all_mats)) == 83, (
    '§四 解析异常', len(cats), len(all_mats))
for c in cats:
    assert len(c['材料']) == c['标称'], (c['类别'], len(c['材料']), c['标称'])

# ---------- 3. 解析 §五 掉落与转数挂钩 ----------
tiers = []
for ln in lines:
    if re.match(r'^(一转期|二转期|三转期|四转\+)｜', ln):
        f = [x.strip() for x in ln.split('｜')]
        tiers.append({'档位': f[0], '对应历练点': [x.strip() for x in f[1].split('、')],
                      '可出材料': [x.strip() for x in f[2].split('、')],
                      '可出蛊虫': [x.strip() for x in f[3].split('、')]})
# 用户裁定 B12/E12：误录点从转数挂钩里一并去掉（对应蛊虫索引条目也去掉）
for t in tiers:
    t['对应历练点'] = [x for x in t['对应历练点'] if x != '神秘领地']
    t['可出蛊虫'] = [x for x in t['可出蛊虫'] if x != '鬼火蛊']
assert len(tiers) == 4, len(tiers)

# ---------- 4. 解析 §六 蛊虫掉落索引 + 补录蛊 ----------
gu_index, supplements = [], []
in_main, in_supp = False, False
for ln in lines:
    if ln.startswith('六、蛊虫掉落索引'):
        in_main = True
        continue
    if ln.startswith('补充投放建议'):
        in_main, in_supp = False, True
        continue
    if ln.startswith('说明：') or ln.startswith('附：'):
        in_main = in_supp = False
        continue
    f = [x.strip() for x in ln.split('｜')]
    if in_main and len(f) == 5 and re.match(r'^\d+%$', f[1]):
        gu_index.append({'蛊名': f[0], '概率': int(f[1].rstrip('%')) / 100,
                         '点位': f[2], '怪物': f[3], '依据': f[4]})
    elif in_supp and len(f) == 4 and f[0] not in ('补录蛊', '') and '挂靠点位' not in f[0]:
        supplements.append({'补录蛊': f[0], '挂靠点位': f[1], '依据': f[2], '词条': f[3]})
assert len(gu_index) == 20 and len(supplements) == 8, (len(gu_index), len(supplements))
# 用户裁定 B12/E12：该点属误录，删掉（蛊虫索引里对应条目一并删）
gu_index = [x for x in gu_index if '神秘领地' not in x['点位']]
supplements = [x for x in supplements if '神秘领地' not in x['挂靠点位']]

# ---------- 5. §〇 修订台账 ----------
DELETED = ['断戈', '断刀', '家主令', '冰魄碎片', '白家印信', '密探腰牌',
           '粗炼元石', '黑账本', '百年窖泥', '古酒方', '羊角', '獒犬牙']
ADDED = ['古战纹', '松子', '湿泥', '犬牙', '白骨精华', '翎羽', '蛇胆', '蟹黄',
         '贝壳', '金豪鹿皮', '骨符', '骨粉', '鱼胶']
COUNT_FIX = [
    {'分类': '通用材料', '旧标': 4, '实际': 5, '本版': 5},
    {'分类': '兽材专属', '旧标': 17, '实际': 26, '本版': 34},
    {'分类': '虫材 / 毒材', '旧标': 10, '实际': 10, '本版': 10},
    {'分类': '植物类', '旧标': 8, '实际': 10, '本版': 10},
    {'分类': '矿物类', '旧标': 6, '实际': 6, '本版': 4},
    {'分类': '魂道类', '旧标': 5, '实际': 5, '本版': 6},
    {'分类': '酒食类', '旧标': 6, '实际': 7, '本版': 5},
    {'分类': '水系类', '旧标': 5, '实际': 6, '本版': 6},
    {'分类': '骨秘 / 土材类', '旧标': 0, '实际': 0, '本版': 3},
    {'分类': '杂项', '旧标': 6, '实际': 6, '本版': 0},
]

# ---------- 6. 与现有怪表校核（基础材料 / 首领材料按 A08 客观推导） ----------
mob = json.loads((ROOT / '历练点怪物表.json').read_text(encoding='utf-8'))
normal_mats, boss_mats = set(), set()
for p in mob['历练点']:
    for g in (p.get('普通怪') or []):
        normal_mats.update(g.get('掉落') or [])
    b = p.get('首领') or {}
    boss_mats.update(b.get('掉落') or [])
boss_only = sorted(x for x in boss_mats - normal_mats - {'元石'} if x)
base_mats = sorted(x for x in normal_mats if x != '元石')
unknown = sorted(set(base_mats + boss_only) - set(all_mats) - {'元石'})
# 怪表里有些名字是 §四 里的同物异写（如「瀑心水珠」等），如实登记不擅自改

# ---------- 7. 删除误录「神秘领地」 ----------
mob['历练点'] = [p for p in mob['历练点'] if p.get('名称') != '神秘领地']
mob['地点映射'] = [r for r in mob['地点映射'] if r.get('怪表点位') != '神秘领地']
mob['地图未挂怪表的地点'] = [x for x in mob.get('地图未挂怪表的地点', [])
                        if x != '神秘领地']
mt = mob['meta']
mt['统计']['历练点'] = len(mob['历练点'])
mt['统计']['普通怪'] = sum(len(p.get('普通怪') or []) for p in mob['历练点'])
mt['统计']['首领'] = sum(1 for p in mob['历练点'] if p.get('首领'))
mt['统计']['未挂载'] = [x for x in mt['统计'].get('未挂载', []) if x != '神秘领地']
mt['统计']['已挂载地图地点'] = len([r for r in mob['地点映射'] if r.get('已挂载')])
mt['2q删误录'] = '清单 B12 / E12 判定的误录点已按用户裁定删除；怪表 / 地点映射 / 蛊虫索引同步删除'
if isinstance(mt.get('蛊虫掉落索引'), list):
    mt['蛊虫掉落索引'] = [x for x in mt['蛊虫掉落索引'] if x.get('点位') != '神秘领地']
(ROOT / '历练点怪物表.json').write_text(
    json.dumps(mob, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')

# 怪物战斗表现表：同步删掉该点的 3 只怪
bf = ROOT / '怪物战斗表现.json'
if bf.exists():
    d = json.loads(bf.read_text(encoding='utf-8'))
    if isinstance(d.get('怪物'), dict):
        d['怪物'] = {k: v for k, v in d['怪物'].items()
                   if not (isinstance(v, dict) and v.get('点位') == '神秘领地')}
        _vals = [v for v in d['怪物'].values() if isinstance(v, dict)]
        d['meta']['怪物'] = len(_vals)
        d['meta']['历练点'] = len(set(v.get('点位') for v in _vals))
        d['meta']['编译traits'] = sum(len(v.get('traits', [])) for v in _vals)
        from collections import Counter
        d['meta']['trait类型'] = dict(Counter(t.get('type') for v in _vals
                                            for t in v.get('traits', [])))
        d['meta']['2q删误录'] = '误录点的 3 只怪已删（用户裁定误录）'
    bf.write_text(json.dumps(d, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')

# ---------- 8. 掉落表成品 ----------
POOL = {
    '版本': '2q',
    '标题': '青茅山 · 历练点怪物与掉落表（汇总段 · 数值机制版 v2）',
    '来源': '蛊真人_青茅山历练点怪物与掉落表_数值机制版.txt（用户给定，原文归档，一字未改）',
    '补齐说明': '此前只把 §三「分点明细」解析进 历练点怪物表.json；'
                '§四 全表材料清单 / §五 掉落与转数挂钩 / §六 蛊虫掉落索引 三段汇总未单独落地，本轮补齐。',
    '口径': {
        '材料': '9 类 83 项；元石为所有首领必掉，单列不重复计入合计',
        '删误录': '清单 B12 / E12 判定的误录点按用户裁定删除，蛊虫索引里对应条目一并删',
        '月相': '月道蛊（月光蛊 / 幻影月蛊 / 月芒蛊）带〔月相〕词条；加成仅限带该词条的蛊虫，Boss 不吃月相',
        '跨转': '低转点掉高转蛊按「未炼化的蛊卵 / 合炼材料」入库，达到对应转数后启用',
        'A08 经济口径': '基础材料 = 普通怪掉落并集（商铺常驻、暂不设限购）；'
                     '首领材料 = 仅首领掉落且不在基础材料内的部分（暂不进商店）',
    },
    '修订台账': {
        '删除 12 项': DELETED,
        '补入 13 项': ADDED,
        '另新增': ['贝肉'],
        '命名统一': '獒犬牙 → 犬牙',
        '分类计数修正': COUNT_FIX,
        '结构修正': ['总览补全为 6 大区 / 20 个点', '「[[山道沿线」格式残符已修',
                 '「熊家酒场」串档删除', '浊酒 / 陈年佳酿 / 薛家秘酿 挂回具体怪'],
        '误录删除': '清单 B12 / E12 判定的误录点（用户 2q 裁定）',
    },
    '材料清单': cats,
    '材料合计': len(all_mats),
    '元石规则': '所有首领必掉；已在各点首领掉落行内标出，不重复计入材料合计',
    '掉落与转数挂钩': tiers,
    '蛊虫掉落索引': gu_index,
    '补录蛊': supplements,
    '基础材料_商铺常驻': base_mats,
    '首领材料_暂不进商店': boss_only,
    '怪表与材料清单差异': unknown,
    '下一版本待落地': [
        'A08：服务端 / 单机按此表结算掉落，基础材料进商铺常驻且不限购，首领材料不进商店',
        'A09 / B35：月相倍率接入战斗，只影响带〔月相〕词条的蛊',
        'A13：空窍满时掉落 / 兑换的蛊放入背包，背包容纳蛊虫',
        'A17：快进 1 年按时间批量结算经验 / 过期项',
        'B02：掉线按离线扣寿元（流逝速度降低 50%）',
        'B07：地点参与寻路避让',
        'B16 / B36：真元绑定元海，元海 = 空窍基数 × 五成',
        'B17：掉落 / 交易的蛊需炼化 2~5 游戏天才能装进空窍',
        'B23：地图标记按分类用颜色区分（不做多人共享 / 导出）',
        'B31：4~5 转冒险层效果除储物外先尝试落地',
        'D11：加好友 + 好友私聊 + 玩家面板加好友按钮',
    ],
}
(ROOT / '掉落表.json').write_text(json.dumps(POOL, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
(ROOT / '掉落表.js').write_text(
    '/* 阶段2q：由 建掉落表.py 生成，勿手改；与 掉落表.json 同源 */\n'
    'window.DROP_TABLE = ' + json.dumps(POOL, ensure_ascii=False, indent=2) + ';\n',
    encoding='utf-8')

print('掉落表落地完成：9 类 %d 项 / 转数挂钩 %d 档 / 蛊虫索引 %d 条 / 补录蛊 %d 条' %
      (len(all_mats), len(tiers), len(gu_index), len(supplements)))
print('基础材料 %d 项 / 首领材料 %d 项 / 与 §四 差异 %d 项：%s' %
      (len(base_mats), len(boss_only), len(unknown), '、'.join(unknown)))
print('神秘领地已从怪表 / 映射 / 战斗表现删除；余历练点', len(mob['历练点']))
