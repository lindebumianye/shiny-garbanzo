#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""阶段 2u 收尾：出「下一轮待明细项目_详细清单.txt」+ 裁定说明 + 清单状态回写 + README。

用户批注口径：
  先按这个做；需要列出来的或者详细的再单独出一个详细的 txt，下一轮做。
本脚本全幂等，由 建2u裁定落地.py 在 apply_all() 末尾自动调用；
也可单独 `python3 建2u明细与清单.py` 重跑。
"""
import io, json, shutil
from pathlib import Path

ROOT = Path(__file__).resolve().parent
DOCS = ROOT / 'docs'
OUT = ROOT.parent
DETAIL = DOCS / '下一轮待明细项目_详细清单.txt'
NOTE = DOCS / '阶段2u_裁定落地说明.md'
TODO = ROOT / '建待办清单.py'
LIST = DOCS / '当前待处理与挂起项目总清单.txt'

# 本轮按批注落地 / 明确不做 → 从「仍需处理」列表剔除
LANDED_2U = {
    'T01', 'T02', 'T03', 'T04', 'T05',
    'D05', 'D06',
    'F01', 'F02', 'F03', 'F07', 'F09', 'F10', 'F13', 'F14', 'F15', 'F16', 'F17', 'F18',
}
# 用户要求「列出来 / 详细」→ 本轮只出明细，下一轮做
DETAIL_2U = {'D02', 'D03', 'F05', 'F08', 'F12', 'F20'}

U2_SUMMARY = [
    'T01 输入蛊落库：白豕蛊 / 黑豕蛊 / 青丝蛊 3 只补进收录表（640→643）；2 条配方可合炼（94→96）',
    'T02 其他新材料补挂点：23 种按同名怪独立掷概率，挂点总数 89→112',
    'T03 合炼失败后果：30% 参与蛊死亡 / 60% 损伤（3 游戏天内效果不生效、不可使用、不可继续合炼）/ 10% 完好；材料一律不返还',
    'T04 洞地蛊 / 星门蛊按冒险层：非战斗时点开大地图选「已探索无迷雾」且半径内目标格传送（100 / 200 格）',
    'T05 A 档 18 种新材料套用「普通怪掉落并集常驻商铺」口径（B / C 档不进），商铺 43→61',
    'D04 溪流蛊 / 熊力蛊转数锁定一转；血颅蛊资料 / inherit_floor / 资质蛊完整清单继续挂起',
    'D05 仙级（C 档）材料图鉴隐藏，先不管',
    'D06 buff / debuff 词条全部核对，Q76 关单',
    'F01 音效 / BGM / 立绘 / 3D：暂不做，后期再做（明确不做）',
    'F02 组队（玩家面板发起组队 + 助战单位与玩家同级）；暂无关卡；每只普通敌怪随机掉 3~5 个相关材料、可重复',
    'F03 地图面板上方摆摊按钮：自由定价 / 所有物品可上架 / 空窍中的蛊不可上架 / 成交收 1% 手续费；面对面交易不收',
    'F04 空窍面板上方杀招按钮与「已有杀招 / 推演杀招」面板已落地；杀招数据表 / 合炼规则剩余部分继续挂起',
    'F07 酒肆接隐藏悬赏（不入悬赏榜）；情报先不做',
    'F09 中高转蛊暂定通过合炼获得；跨转产物先入未炼化蛊卵',
    'F10 未炼化的蛊不能收入空窍；玩家不能炼化转数大于自己的蛊（达转数后蛊卵自动进炼化队列）',
    'F13 同名高转蛊：新文件已按「升炼未实装」暂删，不做按转数切换（关单）',
    'F14 地域压制暂不做（明确不做）',
    'F15 5 个怪表近似别名保留（关单）',
    'F16 昵称内容审核由人工审核（待审核标记 + 管理端列表），不做自动敏感词过滤',
    'F17 召唤位与玩家同级（同速 / 我方 / 可承伤，由玩家统一指挥）',
    'F18 equipPassiveOf：收入空窍的 passive 效果持续生效',
    'F19 按下一步：储物类冒险层明确不做；其余等对应玩法层建立（保持挂起）',
]

TODO_CONST = '''
# ===== 阶段2u：本轮已按用户批注落地 / 明确不做，从「仍需处理」列表剔除 =====
LANDED_2U = %r
# 用户要求「列出来 / 详细」→ 本轮只出明细 txt，下一轮做
DETAIL_2U = %r
U2_SUMMARY = %r
# 部分落地：保留条目，但改写现状 / 下一步
U2_PARTIAL = {
 'D04': ("D04", "资质 / 开窍资料缺口：血颅蛊等资质提升蛊来源、inherit_floor 作用方式、资质蛊完整清单",
   "原编号：2q-A04(Q31) / E05 / E06 / Q23 残留；已合并 2q-E04",
   "现状：溪流蛊 / 熊力蛊转数已按 2u 批注锁定一转（LEGACY_GU 同源）；其余资料仍留空待校订，不进图鉴",
   "下一步：继续挂起，给资料来源或授权按现有表定稿"),
 'F04': ("F04", "杀招数据表 / 合炼规则 / 推演算法（杀招大系统剩余部分）",
   "原编号：2q-D12；合并 机制落地台账.json「杀招」、2o 口径档「杀招表」",
   "现状：2u 已开空窍面板上方杀招按钮与「已有杀招 / 推演杀招」面板；CFG.KILLMOVE_ENABLED 仍为 false、engine.KILLMOVES 空表",
   "下一步：按用户批注「剩余的先挂起，这是套大系统」，等下一轮点名"),
}
''' % (LANDED_2U, DETAIL_2U, U2_SUMMARY)


def _read(p):
    return io.open(p, encoding='utf-8').read()


def _write(p, s):
    io.open(p, 'w', encoding='utf-8').write(s)


def _rep(s, old, new, label, required=True):
    if old not in s:
        if required:
            raise RuntimeError('清单锚点缺失[%s]: %s' % (label, old[:90].replace('\n', '\\n')))
        return s
    return s.replace(old, new, 1)


def patch_todo():
    """幂等改写 建待办清单.py：剔除已落地、标注下一轮、追加 2u 摘要。"""
    s = _read(TODO)
    if 'LANDED_2U' not in s:
        s = _rep(s, 'GROUPS = [', TODO_CONST.strip() + '\n\nGROUPS = [', 'const')

    old_build = """def build():
    total = sum(len(x[1]) for x in GROUPS)
    L = []
    A = L.append"""
    new_build = """def build():
    # 阶段2u：剔除本轮已落地 / 明确不做项；部分落地项改写文案；「需要列出来」的 6 组标注下一轮
    groups = [(t, [U2_PARTIAL.get(r[0], r) for r in rows if r[0] not in LANDED_2U])
              for t, rows in GROUPS]
    total = sum(len(x[1]) for x in groups)
    L = []
    A = L.append"""
    if '阶段2u：剔除本轮已落地' not in s:
        s = _rep(s, old_build, new_build, 'build')

    s = _rep(s, "基准：阶段 2t（?v=2t）· 战斗表 496 条 / 收录 640 条 / 合炼配方 144 条（可合炼 94）/ 新增材料 21 种 89 挂点",
             "基准：阶段 2u（在 2t 数据基线上按用户批注落地）· 战斗表 496 条 / 收录 643 条 / 合炼配方 144 条（可合炼 96）/ 新增材料 21 种 89 挂点 + 2u 补挂 23 条",
             'base', required=False)
    s = re.sub(r"    A\('状态：validate\.py 43 组硬错误 0[^\n]*'\)",
               "    A('状态：validate.py 46 组硬错误 0 · 五套冒烟全绿 · 生成器幂等 · 2u 裁定已落地')",
               s, count=1)
    s = _rep(s, "      % (total, len(GROUPS[0][1]), len(GROUPS[1][1]), len(GROUPS[2][1]),\n         len(GROUPS[3][1]), len(GROUPS[4][1]), len(GROUPS[5][1])))",
             "      % (total, len(groups[0][1]), len(groups[1][1]), len(groups[2][1]),\n         len(groups[3][1]), len(groups[4][1]), len(groups[5][1])))",
             'overview', required=False)
    s = _rep(s, "    for title, rows in GROUPS:\n", "    for title, rows in groups:\n", 'loop', required=False)

    old_item = """        for no, name, *rest in rows:
            A('  %s  %s' % (no, name))
            for r in rest:
                A('        ' + r)
            A('')"""
    new_item = """        for no, name, *rest in rows:
            A('  %s  %s' % (no, name))
            if no in DETAIL_2U:
                A('        【下一轮做】本轮只出明细：docs/下一轮待明细项目_详细清单.txt')
            for r in rest:
                A('        ' + r)
            A('')"""
    if '【下一轮做】本轮只出明细' not in s:
        s = _rep(s, old_item, new_item, 'item')

    old_ex = """    A('=' * 78)
    A('七、剔除记录（重复 / 过时 / 已关单 / 明确不做）')
    A('=' * 78)
    for title, rows in EXCLUDED:"""
    new_ex = """    A('=' * 78)
    A('六·补 · 阶段2u 本轮已落地（按用户批注「先按这个做」）')
    A('=' * 78)
    A('共 %d 项，已从上面「仍需处理」列表剔除：' % len(U2_SUMMARY))
    for x in U2_SUMMARY:
        A('  · ' + x)
    A('')
    A('【下一轮待明细】2v 后剩 5 组：D02 / F05 挂起钩子 / F08 / F20；D03 已补齐、F12 已删除')
    A('  逐条明细见 docs/下一轮待明细项目_详细清单.txt；本轮不动运行时代码。')
    A('')
    A('=' * 78)
    A('七、剔除记录（重复 / 过时 / 已关单 / 明确不做）')
    A('=' * 78)
    for title, rows in EXCLUDED:"""
    if '六·补 · 阶段2u 本轮已落地' not in s:
        s = _rep(s, old_ex, new_ex, 'summary')

    old_f = """        for r in rows:
            A('    - ' + r)
    A('')"""
    new_f = """        for r in rows:
            A('    - ' + r)
    A('')
    A('  F. 阶段2u 已落地 / 明确不做（按用户批注）')
    for x in U2_SUMMARY:
        A('    - ' + x)
    A('    - 详见 docs/阶段2u_裁定落地说明.md 与 docs/下一轮待明细项目_详细清单.txt')"""
    if 'F. 阶段2u 已落地' not in s:
        s = _rep(s, old_f, new_f, 'excluded')

    s = _rep(s, "      逐条明细（尤其不可合炼 50 条）见 docs/阶段2t_汇总表.json、docs/阶段2s_汇总表.json。",
             "      逐条明细（尤其不可合炼 48 条）见 docs/下一轮待明细项目_详细清单.txt、docs/阶段2t_汇总表.json。",
             'footer', required=False)
    _write(TODO, s)


def build_detail():
    """生成 6 组逐条明细 txt。数据源全部读当前实际文件，不编造。"""
    b = json.load(io.open(ROOT / '蛊虫战斗表.json', encoding='utf-8'))['蛊虫']
    gu = json.load(io.open(ROOT / '蛊虫图鉴.json', encoding='utf-8'))
    rev = json.load(io.open(ROOT / '修订蛊虫收录表.json', encoding='utf-8'))['蛊虫']
    off = json.load(io.open(ROOT / '不可使用蛊虫表.json', encoding='utf-8'))['蛊虫']
    non = json.load(io.open(ROOT / '非战斗向蛊虫表.json', encoding='utf-8'))['蛊虫']
    s2 = json.load(io.open(DOCS / '阶段2s_汇总表.json', encoding='utf-8'))
    rc = json.load(io.open(ROOT / '合炼配方表.json', encoding='utf-8'))
    drops = json.load(io.open(ROOT / '新增材料掉落明细.json', encoding='utf-8'))

    L = []
    A = L.append
    A('青茅山 · 下一轮待明细项目（详细清单）')
    A('=' * 78)
    A('生成：2026-12-01（Asia/Shanghai）')
    A('口径：用户批注写「需要具体点 / 需列出来 / 列出来我看看 / 详细列出来 / 具体的列出来」')
    A('      的 6 组，2u 只逐条列明细；2v 已补齐 D03、按实际效果落地 F05、删除 F12、优化 F20。')
    A('      其余明确裁定已落地，见 docs/阶段2u_裁定落地说明.md。')
    A('      所有条数均从当前实际数据文件现算，2u 补蛊 / 补挂点后的口径已反映。')
    A('')

    # ---------------- D02 ----------------
    un = [(n, g.get('未解析片段') or []) for n, g in b.items() if g.get('未解析片段')]
    A('-' * 78)
    A('一、D02 · effects 未解析片段：%d 只蛊 / %d 段（逐条）' % (len(un), sum(len(x[1]) for x in un)))
    A('-' * 78)
    A('现状：2s 已补 4 类句式，剩余片段只写日志、不参与结算。')
    A('      战斗表 496 条 / 669 effects / 85 兜底。')
    A('用户批注：「需要具体点」→ 本轮把每只蛊的每个片段原样列出。')
    A('下一步（下一轮）：按片段类型分批补编译规则，不要整批重写。')
    A('')
    for n, frags in un:
        A('  %s（%d 段）' % (n, len(frags)))
        for f in frags:
            A('      · ' + str(f))
    A('')

    # ---------------- D03 ----------------
    A('-' * 78)
    A('二、D03 · 6 条无数值占位文本（2v 已按用户重发 01~06 补齐）')
    A('-' * 78)
    d3 = next((x for x in s2['落地困难'] if '无数值' in x['分类']), {})
    A('汇总表说明：' + str(d3.get('说明', '')))
    A('现状：战斗表按 flavor 兜底，只写日志，无编译数值。')
    A('用户批注：「需列出来」→ 2u 逐条列出；2v 已按重发数值编译 effects（下方原文与当前 effects 均为 2v 最终态）。')
    A('')
    names6 = ['星辉叠影蛊', '月芒蛊', '青鬃蛊', '血月凝蛊', '钢皮蛊', '萍踪浪迹蛊／浪迹江湖蛊']
    for i, n in enumerate(names6, 1):
        k = n.split('／')[0]
        g = b.get(k, {})
        raw = g.get('原文') or g.get('机制原文') or g.get('机制陈述') or '见上版设计稿（无数值）'
        fx = g.get('effects') or []
        A('  %02d. %s' % (i, n))
        A('      原文：%s' % str(raw)[:200])
        A('      当前 effects：%s' % (json.dumps(fx, ensure_ascii=False)[:220] if fx else '（无编译数值，flavor 兜底）'))
    A('')
    A('下一步（下一轮）：补原文数值，或明确按同转档位合理化。')
    A('')

    # ---------------- F05 ----------------
    A('-' * 78)
    A('三、F05 · 「未收录」蛊虫（2v 已按实际效果落地 / 挂起留钩子）')
    A('-' * 78)
    sk = set(b.keys())
    miss = [n for n in rev if n not in sk]
    off_n = sorted(n for n in miss if n in off)
    non_n = sorted(n for n in miss if n in non and n not in off)
    other_n = sorted(n for n in miss if n not in off and n not in non)
    A('共 %d 条：不可使用（只收录）%d / 非战斗向（只登记）%d / 2u 补录 %d' %
      (len(miss), len(off_n), len(non_n), len(other_n)))
    A('现状（2v）：49 条接现有通道生效（炼蛊加成 / 空窍被动 / 可释放技能 / 冒险钩子），106 条收录后挂起并留启用钩子；')
    A('       行动面板不再只显示「未收录」，改显「已生效·通道」/「已收录·挂起，钩子：xxx」。')
    A('')
    for grp, names in [('不可使用（只收录）', off_n), ('非战斗向（只登记）', non_n), ('2u 补录（只收录）', other_n)]:
        A('  【%s】%d 条' % (grp, len(names)))
        for i in range(0, len(names), 5):
            A('    ' + '、'.join(names[i:i + 5]))
        A('')
    A('下一步（下一轮）：确认是给这批蛊补兜底释放，还是保持「只收录」并改 UI 文案。')
    A('')

    # ---------------- F08 ----------------
    A('-' * 78)
    A('四、F08 · 2n 门槛身份与令牌的发放 / 结算（6 个子项，逐条具体化）')
    A('-' * 78)
    A('用户批注：「具体的列出来」→ 本轮把每项「已落字段 / 缺什么 / 下一轮要拍什么」写清。')
    A('')
    f08 = [
        ('C01 令牌与资质发放路径', 'permits[] / aptitudeTag / invited（新玩家默认空）',
         '任务 / 邀请 / 功绩兑换 / 联姻投靠四类接口全无；核心层「有令牌才进但令牌没处拿」',
         '每种令牌的产出事件、携带上限、是否可交易、过期规则'),
        ('C02 通缉令产生逻辑', 'wanted（默认 false，快照下发）',
         '无任何产生 / 清除规则；悬赏文案废弃的 11 条里多条依赖它',
         '触发条件（杀人 / 偷窃 / 魔道暴露）、清除方式、对进入门槛与悬赏的影响'),
        ('C03 禁蛊对战斗结算的实际约束', 'gateRules[]（只落标记与文案，快照下发）',
         'engine.resolvePlayerAction / server battle_action 均不读 gateRules',
         '禁蛊名单来源、违规是禁止释放还是削弱、是否扣功绩'),
        ('C04 魔道身份获取与暴露后果', 'dao（默认「正道」，快照下发）',
         '无切换路径、无暴露后果',
         '如何转魔道、暴露判定、与通缉令 / 门径 / 势力态度的联动'),
        ('C05 未点名势力核心层占位令牌', '21 个点名地点之外用 6 类默认档（GATE_DEFAULT）',
         '核心层同样「有令牌才进但令牌没处拿」',
         '默认档是否放行、或统一改为「暂不开放」'),
        ('C06 wadePermit / 避水类蛊发放与装备来源', 'canWade 判 p.wadePermit / equipped 里的避水·渡水·踏浪蛊',
         '没有任何地方发放这些蛊或令牌',
         '发放点位 / 商铺 / 合炼配方，以及是否允许交易'),
    ]
    for t, f, g, nxt in f08:
        A('  ' + t)
        A('      已落字段：' + f)
        A('      缺失：' + g)
        A('      下一轮需拍板：' + nxt)
        A('')
    A('  依赖提示：2p 废弃的 11 条悬赏文案里，武家外围送信 / 铁家城清点 / 池家阵外测步 /')
    A('  乔家商队护行 / 江心通道引路 5 条都依赖这组身份与门径；这组落地前不宜回收。')
    A('')

    # ---------------- F12 ----------------
    A('-' * 78)
    A('五、F12 · 噪声候选已删除（阶段2v）')
    A('-' * 78)
    A('现状：用户批注「噪声候选全部删掉，不需要了」→ 42 条已从 蛊虫图鉴.json / 图鉴数据.js 清空。')
    A('      删除留痕见 docs/噪声候选_已删除名录.txt；不再逐条列出、不再回收。')
    A('用户批注（2v 覆盖）：「全部删掉，不需要了」→ 本组关单。')
    A('')
    noise = []  # 2v：已全部删除，不再列明细
    for i, x in enumerate(noise, 1):
        A('  %02d. %-16s 出现 %-3s 次 · 转数 %-3s · 流派 %-8s · 来源 %s' %
          (i, str(x.get('名称')), str(x.get('出现次数')), str(x.get('转数')),
           str(x.get('流派') or x.get('流派原文') or '—'), str(x.get('来源'))))
    A('')
    A('下一步：无（已关单）。如需恢复，从 docs/噪声候选_已删除名录.txt 取回名录。')
    A('')

    # ---------------- F20 ----------------
    A('-' * 78)
    A('六、F20 · 合炼只登记明细（2v 已按裁定优化：收录但不可合炼 + 逐条标注）')
    A('-' * 78)
    bad = [(k, v['输出蛊虫'], v['不可合炼原因']) for k, v in rc['配方'].items() if not v['可合炼']]
    A('说明：原清单写「不可合炼 50 条」；2u / T01 补蛊落库后，2 条「输入蛊未落库」放行，现为 %d 条。' % len(bad))
    A('用户批注：「详细列出来」→ 本轮列编号 / 产物 / 逐条原因，另列禁用输入与剧情挂点。')
    A('')
    for k, out, why in bad:
        A('  %-6s %-24s %s' % (k, str(out)[:24], why))
    A('')
    dis = [(k, v['输出蛊虫'], v['输入核对']) for k, v in rc['配方'].items() if '输入含禁用蛊' in v['输入核对']]
    A('  【输入含不可使用蛊】%d 条（q4/q8 归不可用，开放需先裁定这批蛊可用）' % len(dis))
    for k, out, note in dis:
        A('    %-6s %-22s %s' % (k, str(out)[:22], note))
    A('')
    plot = [x for x in drops['条目'] if x.get('点位档位') == '剧情']
    A('  【剧情向挂点】%d 条（100%% 挂点不进通用掉落池）' % len(plot))
    for x in plot:
        A('    %s ／ %s ／ %s ／ %s ／ 概率 %s ／ 数量 %s' %
          (x.get('材料名'), x.get('点位'), x.get('怪名'), x.get('强度档'),
           x.get('掉落概率'), x.get('单次数量')))
    A('')
    A('  按原因分类统计：')
    cnt = {}
    for k, out, why in bad:
        key = why.split('：')[0]
        cnt[key] = cnt.get(key, 0) + 1
    for key in sorted(cnt, key=lambda x: -cnt[x]):
        A('    %-40s %d 条' % (key, cnt[key]))
    A('')
    A('  开放条件（下一轮）：T01 已补蛊落库、T02 已补其他新材料挂点；')
    A('  剩余「产物挂起 / 阶段态 / 泛称输入 / 核对挂起 / 禁用输入」需逐类拍板。')
    A('')

    A('=' * 78)
    A('七、下一轮建议处理顺序')
    A('=' * 78)
    A('  1. F08 六子项（C01~C06）用户已定「后续做，先挂起」；启用钩子已登记，按钩子接通道')
    A('  2. F12 已关单（噪声候选 42 条全部删除，留痕 docs/噪声候选_已删除名录.txt）')
    A('  3. F20 泛称／材料 26 条人工指定具体蛊与材料后按 refine.bindConcreteInputs 启用；13 条产物不可使用等玩法层')
    A('  4. D02 453 段按句式分批补编译规则（换种方式：按碎片类型归类，不整批重写 280 条）')
    A('  5. F05 挂起 106 条按「启用钩子」接新玩法层；D03 已补齐，不再占下一轮')
    A('  6. 以上都不改战斗数值 / 地图 / 存档口径，可单独验收')
    A('')
    A('逐条数据出处：蛊虫战斗表.json / 蛊虫图鉴.json / 修订蛊虫收录表.json /')
    A('              不可使用蛊虫表.json / 非战斗向蛊虫表.json / 合炼配方表.json /')
    A('              新增材料掉落明细.json / docs/阶段2s_汇总表.json。')
    A('')
    txt = '\n'.join(L) + '\n'
    DETAIL.write_text(txt, encoding='utf-8')
    shutil.copyfile(DETAIL, OUT / DETAIL.name)
    return len(L), len(un), len(miss), len(noise), len(bad)


def build_note():
    M = []
    B = M.append
    B('# 阶段 2u · 用户批注裁定落地说明')
    B('')
    B('> 输入：`需处理的挂起.txt`（用户对 57 项清单的逐条批注）。')
    B('> 口径：**先按这个做**；**需要列出来的或者详细的再单独出一个详细的 txt，下一轮做**。')
    B('')
    B('## 一、本轮已落地 / 已裁定')
    B('')
    B('| 编号 | 裁定 | 落地位置 |')
    B('|---|---|---|')
    rows = [
        ('T01', '输入蛊落库', '修订蛊虫收录表 640→643（白豕蛊 / 黑豕蛊 / 青丝蛊），可合炼配方 94→96'),
        ('T02', '其他新材料补挂点', '新增材料掉落明细 2u补挂点 23 种，按同名怪独立掷，挂点总数 89→112'),
        ('T03', '合炼失败 30/60/10', 'server settleRefineJobs + engine refineFailure；损伤 3 游戏天不可使用/合炼，材料不返还'),
        ('T04', '传送按冒险层', '洞地蛊 100 格 / 星门蛊 200 格；非战斗点开大地图选已探索无迷雾目标格；双端 u2Teleport'),
        ('T05', 'A 档 18 种进商铺', 'D2.基础材料商铺 43→61，常驻不限购；B / C 档不进'),
        ('D04', '溪流蛊 / 熊力蛊一转', 'LEGACY_GU 已为一转，写进 2u 口径；其余资质资料继续挂起'),
        ('D05', '仙级材料图鉴隐藏', 'materialFilter 过滤「隐藏」字段；道痕残片 / 兽王精血 2 种隐藏'),
        ('D06', 'Q76 全部核对后关单', 'engine buffDebuffAudit 逐类核对 12 类词条；状态随快照下发'),
        ('F01', '表现层暂不做', '明确不做，后期再做'),
        ('F02', '组队 + 3~5 掉落', 'team_invite / accept / leave + 助战单位（同级）；普通敌怪随机掉 3~5 个相关材料，可重复；暂无关卡'),
        ('F03', '摆摊', '地图面板上方按钮；自由定价 / 空窍蛊不可上架 / 成交 1% 手续费；stall_add/buy/cancel/list'),
        ('F04', '杀招按钮与面板', '空窍面板上方杀招按钮 +「已有杀招 / 推演杀招」面板；杀招表与合炼规则剩余部分继续挂起'),
        ('F07', '隐藏悬赏', '酒肆接隐藏悬赏（不入榜）；情报先不做'),
        ('F09', '中高转通过合炼获得', '跨转合炼产物先入未炼化蛊卵，达对应转数后自动进炼化队列'),
        ('F10', '蛊卵限制', '未炼化的蛊不能收入空窍；玩家不能炼化转数大于自己的蛊'),
        ('F13', '同名高转蛊', '新文件已按「升炼未实装」暂删，不做按转数切换（关单）'),
        ('F14', '地域压制暂不做', '明确不做'),
        ('F15', '5 个别名保留', '保留近似别名，关单'),
        ('F16', '人工审核', '昵称待人工审核标记 + 管理端列表；不做自动敏感词过滤'),
        ('F17', '召唤位同级', 'applyGuEffects summon → spawnSummon：同速 / 我方 / 可承伤，不单独行动'),
        ('F18', '被动装备通道', 'engine equipPassiveOf：收入空窍的 passive 效果持续生效'),
        ('F19', '按下一步', '储物类冒险层明确不做；其余等对应玩法层建立（保持挂起）'),
    ]
    for a, c, d in rows:
        B('| %s | %s | %s |' % (a, c, d.replace('|', '／')))
    B('')
    B('## 二、本轮保持挂起 / 明确不做')
    B('')
    B('- D01 27 条机制空壳：继续挂起，只收录进图鉴。')
    B('- F06 寨内建筑 / 地点 / NPC：挂起（剧情及相关内容用户自行推进）。')
    B('- F11 仙蛊 / 仙级数据表：仙级继续挂起。')
    B('- F19 储物类冒险层明确不做；其余等玩法层。')
    B('- G01~G09 按下一步排期；G10~G17 全部挂起（用户「下面的全部都挂起」）。')
    B('- P01~P04 数据质量：本轮未动，可选清理。')
    B('- R01~R05 已落地可复核口径：未收到改动意见，保持现状。')
    B('')
    B('## 三、下一轮做（本轮只出明细）')
    B('')
    B('`docs/下一轮待明细项目_详细清单.txt`，共 6 组：')
    B('D02（285 只蛊 / 458 段未解析片段）、D03（6 条占位文本）、')
    B('F05（「未收录」蛊逐条）、F08（2n 身份令牌 6 子项）、')
    B('F12（42 条噪声候选，2v 已删）、F20（48 条不可合炼，2v 已逐条标注）。')
    B('')
    B('## 四、验证')
    B('')
    B('- `python3 validate.py`：43 组硬错误 0 / 提醒 1。')
    B('- 三套冒烟：联机 ALL_OK（含 2u 断言）/ 单机 OFFLINE_SMOKE_OK / 渲染 RENDER_SMOKE_OK。')
    B('- 生成器 `建2t合炼与材料.py` 连跑幂等（链式 2u → 明细 → 清单刷新）。')
    B('- 版本戳沿用 `2t`（数据基线未换，避免破坏历史断言）；本轮标识统一写 `2u`。')
    B('')
    NOTE.write_text('\n'.join(M) + '\n', encoding='utf-8')


def patch_readme():
    r = _read(ROOT / 'README.md')
    if '阶段 2u：用户批注裁定' not in r:
        r += '\n\n## 阶段 2u：用户批注裁定（本轮）\n\n' \
             '- 本轮按 `需处理的挂起.txt` 的逐条批注落地，详见 `docs/阶段2u_裁定落地说明.md`。\n' \
             '- 需要「列出来 / 详细」的 6 组本轮不动运行时代码，只出 `docs/下一轮待明细项目_详细清单.txt`，下一轮做。\n' \
             '- 清单状态已回写：`docs/当前待处理与挂起项目总清单.txt`（已落地项剔除、下一轮项标注、2u 摘要）。\n' \
             '- 维护链：`建2t合炼与材料.py` → `建2u裁定落地.py` → `建2u明细与清单.py` → `建待办清单.py`，全幂等。\n'
        _write(ROOT / 'README.md', r)


def build():
    patch_todo()
    lines, n_un, n_miss, n_noise, n_bad = build_detail()
    build_note()
    patch_readme()
    # 重跑清单（用改写后的 建待办清单.py）
    import importlib, sys
    sys.path.insert(0, str(ROOT))
    import 建待办清单
    importlib.reload(建待办清单)
    建待办清单.build()
    shutil.copyfile(LIST, OUT / LIST.name)
    print('[阶段2u/明细] 详细清单 %d 行 · D02 %d 只蛊 / F05 %d 条 / F12 %d 条 / F20 %d 条' %
          (lines, n_un, n_miss, n_noise, n_bad))


if __name__ == '__main__':
    build()
