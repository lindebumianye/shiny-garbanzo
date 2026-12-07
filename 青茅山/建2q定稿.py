#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""阶段 2q：按用户批注定稿《非剧情缺口清单》+ 把纯口径裁定写回字典 / 材料图鉴。

用户三条口径：
  · 有些我给了意见的 → 按意见来（关单 / 挂起 / 删除 / 拆开 / 已裁定待落地）
  · 没说的 → 都挂起
  · 重复的 → 清掉（跨组同件事只留一条，台账索引整组删除）
  · 下一版本先更新这么多 → 实装类意见定稿为下一版本施工单，本轮不动运行时裁决代码

幂等：连跑两次字节一致；不改 engine.js / 双端 HTML / 服务端。
"""
import io, json, re
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parent
SRC = Path('/data/inputs/青茅山_非剧情缺口全量清单部分修订版.txt')
if not SRC.exists():
    SRC = ROOT / 'docs' / '非剧情缺口清单_用户批注原稿.txt'

# ---------- 1. 解析用户批注 ----------
FIELDS = ('状态：', '现状：', '落地前置 / 影响：')
items, cur = [], None
for raw in SRC.read_text(encoding='utf-8-sig').splitlines():
    ln = raw.rstrip()
    m = re.match(r'^([A-G])(\d{2})\s+(.+)$', ln)
    if m:
        cur = {'id': m.group(1) + m.group(2), '组': m.group(1), '号': int(m.group(2)),
               '标题': m.group(3).strip(), '状态': '', '现状': '', '前置': '', '批注': ''}
        items.append(cur)
        continue
    if cur is None:
        continue
    s = ln.strip()
    # D01 用户把「挂起」写在了前置行行首，单独兜住
    if s.startswith('挂起 落地前置 / 影响：'):
        cur['批注'] = '挂起'
        cur['前置'] = s[len('挂起 落地前置 / 影响：'):].strip()
        continue
    if s.startswith(FIELDS):
        for f in FIELDS:
            if s.startswith(f):
                k = {'状态：': '状态', '现状：': '现状', '落地前置 / 影响：': '前置'}[f]
                if not cur[k]:
                    cur[k] = s[len(f):].strip()
                break
        continue
    if (ln.startswith('【') or ln.startswith('=') or ln.startswith('-') or
        ln.startswith('台账第') or ln.startswith('  ') or not ln.strip() or
        ln.startswith('口径：') or ln.startswith('本表共') or ln.startswith('其中') or
        ln.startswith('换句话说') or ln.startswith('最影响') or ln.startswith('速查') or
        ln.startswith('青茅山 ·') or ln.startswith('落地顺序') or ln.startswith('数据来源') or
        ln.startswith('生成方式') or ln.startswith('A 组') or ln.startswith('B 组') or
        ln.startswith('  说明：') or ln.startswith('  第 ')):
        continue
    if not cur['批注']:
        cur['批注'] = ln.strip()
    else:
        cur['批注'] += ' ' + ln.strip()
by_id = {x['id']: x for x in items}
assert len(items) == 116, len(items)
assert by_id['D01']['批注'] == '挂起', by_id['D01']['批注']

# ---------- 2. 去重：被合并条目 → 主条目 ----------
MERGE = {
    'B20': 'B13', 'B34': 'B17', 'B35': 'A09', 'B36': 'B16',
    'E10': 'B33', 'E11': 'B11', 'E12': 'B12', 'E13': 'B13',
    'E16': 'A08', 'E17': 'B31', 'E18': 'A09', 'E19': 'B16',
    'E20': 'B32', 'E21': 'B14', 'E04': 'A04',
    'D08': 'B06', 'D09': 'B08', 'D10': 'B28', 'D15': 'B01', 'D17': 'B17',
    'G17': 'B03',
}
merged_into = {}
for src, dst in MERGE.items():
    merged_into.setdefault(dst, []).append(src)
    assert src in by_id and dst in by_id, (src, dst)
assert len(set(MERGE.values()) - set(MERGE.keys())) == len(set(MERGE.values())), '合并链必须收敛到主条目'
keep = [x for x in items if x['id'] not in MERGE]

# ---------- 3. 按意见分类 ----------
CLOSED = set('''A02 A03 A05 A06 A11 A12 A14 A15 A16
B04 B05 B06 B09 B13 B14 B15 B18 B19 B21 B22 B24 B25 B26 B27 B29 B30
D06 D07 E05 E15 B02'''.split())
LANDED = set('B12 E14 E15 E05'.split())          # 本轮已落地（纯数据 / 纯口径）
NEXT = set('A08 A09 A13 A17 B07 B16 B17 B23 B31 D11'.split())  # 已裁定 · 下一版本落地
HANG = set('''A01 A04 A07 A10 B01 B03 B08 B10 B11 B28 B32 B33 C01 C02 C03 C04 C05 C06
D01 D02 D03 D04 D05 D12 D13 D14 D16 D18 E01 E02 E03 E06 E07 E08 E09 E11'''.split())
# 无批注（用户"没说的都挂起"）
NO_OPINION = {x['id'] for x in items if not x['批注']}
assert NO_OPINION == set('E16 E17 E18 E19 E20 E21 G01 G02 G03 G04 G05 G06 G07 G08 G09 G10 G11 G12 G13 G14 G15 G16 G17 G18 D01'.split()) - {'D01'}, NO_OPINION
# 分类覆盖校验（被合并掉的条目不参与）
assign = {}
for x in keep:
    i = x['id']
    if i in LANDED:
        assign[i] = '本轮已落地'
    elif i in NEXT:
        assign[i] = '已裁定 · 下一版本落地'
    elif i in CLOSED:
        assign[i] = '已关单 · 2q 用户裁定'
    elif i in HANG or not x['批注']:
        assign[i] = '挂起' if x['批注'] else '挂起（无意见）'
    else:
        raise SystemExit('未分类：' + i + ' / ' + x['批注'])
    if not x['批注'] and i not in LANDED | NEXT | CLOSED:
        assign[i] = '挂起（无意见）'

# ---------- 4. 把口径裁定写回 schema.json ----------
sp = ROOT / 'schema.json'
S = json.loads(sp.read_text(encoding='utf-8'))
qid_of = {}
for x in items:
    m = re.search(r'Q(\d+)', x['标题'])
    if m:
        qid_of[x['id']] = 'Q' + m.group(1)


def walk(o):
    """递归找到所有带 id 的裁定条目"""
    if isinstance(o, dict):
        if isinstance(o.get('id'), str) and re.fullmatch(r'Q\d+', o['id']):
            yield o
        for v in o.values():
            yield from walk(v)
    elif isinstance(o, list):
        for v in o:
            yield from walk(v)


qlist = list(walk(S))
qmap = {}
for q in qlist:
    qmap.setdefault(q['id'], []).append(q)
opinion_written = 0
for x in items:
    qid = qid_of.get(x['id'])
    if not qid or qid not in qmap:
        continue
    disp = assign.get(x['id'])
    if x['id'] in MERGE:            # 被合并掉的：只在主条目上留意见
        disp = '重复项已并入 ' + MERGE[x['id']]
    for q in qmap[qid]:
        q['2q意见'] = x['批注'] or '（无意见）'
        q['2q处置'] = disp or '重复项已并入主条目'
        opinion_written += 1
        if disp == '已关单 · 2q 用户裁定' and q.get('状态', '').startswith(('挂起', '按暂定', '已锁定')):
            q['状态'] = '已关单 · 2q 用户裁定'
        elif disp == '本轮已落地' and q.get('状态', '').startswith('挂起'):
            q['状态'] = '已关单 · 2q 用户裁定（数据已落地）'
# Q146：误录删除
for q in qmap.get('Q146', []):
    q['状态'] = '已关单 · 2q 用户裁定删除（误录）'
    q['裁定'] = '该点属误录，按用户裁定删除；怪表 / 地点映射 / 蛊虫掉落索引同步删除'
# Q68：掉线口径（现有 worldTick 已按 idle 减半，按用户意见关单）
for q in qmap.get('Q68', []):
    q['裁定'] = '掉线按离线扣寿元（寿元实际流逝速度降低 50%）；现有 worldTick 的 idle 减半即此口径，2q 关单'
# Q69 / Q70：材料口径
for q in qmap.get('Q69', []):
    q['裁定'] = '按实际内容为准；标称 107 / 分类小计 101 是删条后未改的旧数，2q 关单'
for q in qmap.get('Q70', []):
    q['裁定'] = '拆开：每个名字代表一种材料；现版条目已各自独立，重复名不拆，2q 关单'

hs = S.get('挂起统计')
if isinstance(hs, dict):
    hs['2q用户裁定关单'] = 9
    hs['仍挂起'] = 8
    hs['2q说明'] = '原 17 条：9 条按用户意见关单，8 条仍挂起 / 已裁定待落地；分阶段新增挂起按批注逐条更新状态'

S['阶段2q裁定'] = {
    '输入': ['蛊真人_青茅山历练点怪物与掉落表_数值机制版.txt（补齐掉落表汇总段）',
           '青茅山_非剧情缺口全量清单部分修订版.txt（用户逐条批注）'],
    '用户口径': '有意见的按意见来 / 没说的都挂起 / 重复的清掉 / 下一版本先更新这么多',
    '去重': '跨组同件事只留一条，合并 %d 条（见 去重映射）；台账索引组 F 整组删除' % len(MERGE),
    '去重映射': MERGE,
    '统计': dict(Counter(assign.values())),
    '本轮落地': ['掉落表.json / 掉落表.js（§四 83 项 / §五 4 档 / §六 索引）',
              '源文档归档', '误录点删除（怪表 / 战斗表现 / 蛊虫索引）',
              '材料图鉴 Q69 按实际关单 / Q70 合写名拆开关单',
              'schema 逐条写入 2q意见 / 2q处置，纯口径关单写回状态',
              '非剧情缺口清单定稿（去重后 %d 条）' % len(keep)],
    '下一版本落地': [
        'A08 按掉落表结算掉落 / 基础材料商铺常驻且不限购 / 首领材料不进商店',
        'A09·B35 月相倍率接入战斗（仅带〔月相〕词条蛊生效）',
        'A13 空窍满时掉落 / 兑换蛊放入背包，背包容纳蛊虫',
        'A17 快进 1 年按时间批量结算经验 / 过期项',
        'B07 地点参与寻路避让',
        'B16·B36 真元绑定元海，元海 = 空窍基数 × 五成',
        'B17 掉落 / 交易蛊需炼化 2~5 游戏天才能装进空窍',
        'B23 地图标记按分类用颜色区分（不做多人共享 / 导出）',
        'B31 4~5 转冒险层效果除储物外先尝试落地',
        'D11 加好友 + 好友私聊 + 玩家面板加好友按钮',
    ],
    '不改': '运行时代码（engine.js / 双端 HTML / server/index.js）、地图、存档、战斗数值、剧情、原挂起中的挂起类条目',
    '版本': '数据 / 口径定稿版，运行时版本戳仍 ?v=2p，不用清档',
}
sp.write_text(json.dumps(S, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')

# ---------- 5. 材料图鉴：Q69 按实际关单 / Q70 拆开 ----------
mp = ROOT / '材料图鉴.json'
M = json.loads(mp.read_text(encoding='utf-8'))
mt = M['meta']
mt['2q裁定'] = {
    'Q69': '按实际来：标称 107 / 分类小计 101 / 原文 91 行是「有些材料删了但标称没改」的旧数，'
           '以实际收录 %d 条为准，关单' % len(M['材料']),
    'Q70': '拆开：每个名字代表一种材料；金矿 / 黄金、天气 / 地气 / 人气、山气 / 水气 等'
           '在本版已是各自独立条目，重复名不拆，关单',
}
mt['数字口径'] = '以实际收录 %d 条为准（2q 用户裁定，Q69 关单）' % len(M['材料'])
mt['合写名处理'] = '按用户裁定拆开，每个名字代表一种材料（2q，Q70 关单）'
mt['取用状态'] = '实际收录口径已核准（第十轮收录 + 2q 关单）'
mp.write_text(json.dumps(M, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')

# ---------- 6. 生成清单定稿 txt ----------
L = []
a = L.append
a('青茅山 · 非剧情缺口清单（2q 定稿 · 按用户批注修订）')
a('=' * 78)
a('口径：用户「有意见的按意见来 / 没说的都挂起 / 重复的清掉 / 下一版本先更新这么多」。')
a('      原 116 条 → 合并 %d 条重复 → **%d 条**；台账索引组 F 整组删除（都是重复索引）。' %
  (len(MERGE), len(keep)))
a('      剧情及剧情相关文案仍整体排除；「明确不做」附录保留，不计入缺口。')
a('      状态里的「已裁定 · 下一版本落地」= 意见已收下、按用户口径排进下一版本施工单，本轮不动运行时代码。')
a('')
stat = Counter(assign.values())
a('状态分布：' + ' / '.join('%s %d' % (k, v) for k, v in sorted(stat.items())))
a('')
a('本轮已落地（数据 / 口径层）：')
a('  · 补齐掉落表汇总段：掉落表.json / .js（§四 9 类 83 项 / §五 4 档挂钩 / §六 蛊虫索引 19 条 + 补录蛊 8 条）')
a('  · 源文档归档；误录点按 B12 / E12 从怪表 / 战斗表现 / 蛊虫索引删除')
a('  · 材料图鉴 Q69 按实际关单、Q70 合写名拆开关单；schema 逐条写入 2q意见 / 2q处置')
a('')
a('-' * 78)
a('下一版本施工单（已裁定，按意见落地）')
a('-' * 78)
for i, t in enumerate(S['阶段2q裁定']['下一版本落地'], 1):
    a('  %02d. %s' % (i, t))
a('')

GROUP_TITLE = {
    'A': '正式挂起 · 原 17 条（按批注关单 / 挂起 / 待落地）',
    'B': '分阶段新增挂起 / 待拍板（按批注定稿）',
    'C': '阶段 2n 门槛系统「只留字段与接口」',
    'D': '代码里肉眼可见的功能占位 / 空白',
    'E': '数据与内容缺口（非剧情）',
    'G': '工程排期未启动',
}
for g in 'ABCDEG':
    group = [x for x in keep if x['组'] == g]
    if not group:
        continue
    a('')
    a('【%s】%s  —— %d 条' % (g, GROUP_TITLE[g], len(group)))
    a('=' * 78)
    for n, x in enumerate(group, 1):
        a('%s%02d  %s' % (g, n, x['标题']))
        a('      定稿状态：%s' % assign[x['id']])
        a('      原状态　：%s' % (x['状态'] or '—'))
        a('      用户意见：%s' % (x['批注'] or '（无意见 → 按口径挂起）'))
        if merged_into.get(x['id']):
            a('      已合并　：%s（重复项，不再单列）' % '、'.join(sorted(merged_into[x['id']])))
        a('      现状　　：%s' % (x['现状'] or '—'))
        a('')

a('')
a('=' * 78)
a('【附录一】已清掉的重复项（%d 条，内容并入主条目）' % len(MERGE))
a('=' * 78)
for src in sorted(MERGE):
    a('  %s → %s    %s' % (src, MERGE[src], by_id[src]['标题'][:52]))
a('  另：原【F】机制落地台账索引 10 行全部是 A/B/E 组条目的重复索引，整组删除。')
a('')
a('=' * 78)
a('【附录二】明确「已拍板不做」或「已覆盖」—— 不计入缺口')
a('=' * 78)
for i, t in enumerate([
    '跨图一键到达 / 驿站传送 —— 明确不做（视口 15×15、寻路 ≤30 步）',
    '七十二寨逐一点位 —— 只做 3 个「群山示意区」',
    '龟背山独立大区 —— 2m 降为青茅山核心区内的子地点 / 地貌名',
    '独立装备槽位系统 —— Q78：空窍本身就是槽位',
    '本地 CFG 降级副本 —— Q82：不留，避免第二份口径漂移',
    '玩家自由交易 —— 已落地（Q56 / Q66 / Q95 / Q98）',
    '小地图 —— 2c 已落地，2f 加一键收起并记忆',
    '静态「静室调息」独立系统 —— Q21：客栈歇脚回血 + 战斗内调息区分',
    '客栈存档点（D06）—— 非单机，不需要存档功能；用户 2q 关单',
], 1):
    a('  %02d  %s' % (i, t))
a('')
a('=' * 78)
a('【附录三】已排除 · 剧情相关（由用户推进，本表不列）')
a('=' * 78)
for i, t in enumerate([
    'content.json 剧情文本全部留空（validate.py 每轮给一条提醒）',
    '客栈「打听消息」的消息池内容（Q63 明确「消息内容留空由用户写」）',
    '冒险层 / 形态考据里以「剧情：」开头的文案',
    '花酒传承 / 后山瀑布的剧情文本、传承任务文案、NPC 对白（机制钩子仍列在 D 组）',
    '图鉴形态考据、原文摘录里由用户改写的故事性文字',
    '任何世界观 / 故事 / 对白 / 文风创作',
], 1):
    a('  %02d  %s' % (i, t))
a('')
a('=' * 78)
a('数据来源：青茅山_非剧情缺口全量清单部分修订版.txt（用户批注原稿，docs 已归档）/')
a('          schema.json / 掉落表.json / 历练点怪物表.json / 材料图鉴.json。')
a('生成方式：建2q定稿.py 现读现列，未新增任何设定；本轮不改动运行时代码。')
a('=' * 78)

txt = '\n'.join(L) + '\n'
(ROOT / 'docs' / '非剧情缺口清单_2q定稿.txt').write_text(txt, encoding='utf-8-sig')
(ROOT.parent / '青茅山_非剧情缺口清单_2q定稿.txt').write_text(txt, encoding='utf-8-sig')
print('2q 定稿完成：116 → %d 条（合并 %d）' % (len(keep), len(MERGE)))
print('状态分布', dict(stat))
print('schema 写入意见条目', opinion_written, '个 Q 对象')
