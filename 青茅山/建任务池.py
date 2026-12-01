#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""青茅山 · 阶段 2p：悬赏任务池生成器

输入：任务与悬赏文本·第一辑.txt（用户给的纯文案，不改一个字）
输出：任务池.json（服务端读）/ 任务池.js（单机 file:// 读）/
      docs/悬赏任务接入与废弃说明.txt（筛选与合理化台账）

口径（用户裁定）：
  · 选适合的填进悬赏榜；守夜 / 守护 / 轮值 / 巡查 / 探查 / 采集这类统一合理化为
    「接任务 → 发榜寨内某处空地刷一个战斗事件 → 打赢就算完成」，不做夜晚判定。
  · 实在跟内容不符、或找不到合理化的，废弃并逐条写理由。
  · 剧情暂且放弃：不接 content.json、不写新剧情、不做影宗 / 传闻层事件链；
    文案里已有的「委托文本 / 完成文本」照搬展示，不新增故事内容。
  · 敌怪名仅作委托文本用；实际战斗怪以 历练点怪物表.json 为准，未挂表的地点回退野猪 / 野猪王。
  · 「适合」只作展示，不做硬门槛（用户明确不写门槛编号）。

幂等：连跑两次字节一致；不修改任何运行时代码与原始文案。
"""
import io, json, re
from pathlib import Path

ROOT = Path(__file__).resolve().parent
SRC = ROOT / '任务与悬赏文本·第一辑.txt'

# ---------- 1. 解析原始文案 ----------
FIELDS = ('委托名', '发布人', '地点', '目标', '适合', '委托文本', '完成文本')


def parse():
    board, tasks, section = {}, [], ''
    board_id = None
    for raw in SRC.read_text(encoding='utf-8').splitlines():
        line = raw.rstrip()
        if not line or line.startswith('# 口径自注') or line.startswith('# 任务与悬赏文本'):
            continue
        if line.startswith('## '):
            section = line[3:].strip()
            board_id = None
            continue
        if line.startswith('### '):
            id_ = line[4:].strip().replace(' ', '')   # 源里有 "f_ guyue" 这种空格
            if section.startswith('悬赏榜刷新与提交'):
                board_id = id_
                board[board_id] = ''
            else:
                tasks.append({'id': id_, 'section': section, '_lines': []})
            continue
        if line.startswith('#'):
            continue
        if board_id is not None:
            if board[board_id]:
                board[board_id] += ' ' + line.strip()
            else:
                board[board_id] = line.strip()
            continue
        if not tasks:
            continue
        cur = tasks[-1]
        hit = False
        for f in FIELDS:
            if line.startswith(f + '：'):
                cur[f] = line[len(f) + 1:].strip()
                hit = True
                break
        if not hit:
            cur['_lines'].append(line.strip())
    for t in tasks:
        t.pop('_lines', None)
    return board, tasks


# ---------- 2. 人工筛选表（显式列出，便于复核 / 翻案） ----------
# 合理化：清理战斗 / 巡查守护 / 采集 / 首领
# 偏好格：事件点在发榜寨内城优先找这些格（寨内确有竹林 / 路 / 草地 / 青茅山）
ACCEPT = {
    # ===== 常规委托 · 按地点 =====
    't_zhulin_01':      ('清理战斗', ['竹林', '路', '草地'],        'normal'),
    't_zhulin_02':      ('首领',     ['竹林深处', '竹林', '路'],     'boss'),
    't_gouxiong_01':    ('清理战斗', ['路', '草地', '青茅山'],      'normal'),
    't_gouxiong_02':    ('巡查守护', ['路', '草地', '青茅山'],      'normal'),
    't_yesonglin_01':   ('采集',     ['草地', '路', '青茅山'],      'normal'),
    't_yesonglin_02':   ('巡查守护', ['草地', '路', '青茅山'],      'normal'),
    't_shilin_01':      ('清理战斗', ['路', '草地', '青茅山'],      'normal'),
    't_shilin_02':      ('首领',     ['路', '草地', '青茅山'],      'boss'),
    't_duchong_01':     ('清理战斗', ['路', '草地', '青茅山'],      'normal'),
    't_duchong_02':     ('采集',     ['草地', '路', '青茅山'],      'normal'),
    't_chailang_01':    ('清理战斗', ['路', '草地', '青茅山'],      'normal'),
    't_hantan_01':      ('巡查守护', ['路', '草地', '青茅山'],      'normal'),
    't_tielin_01':      ('清理战斗', ['路', '草地', '青茅山'],      'normal'),
    't_chiyan_01':      ('采集',     ['草地', '路', '青茅山'],      'normal'),
    't_rongdong_01':    ('清理战斗', ['路', '草地', '青茅山'],      'normal'),
    't_baigu_01':       ('采集',     ['草地', '路', '青茅山'],      'normal'),
    't_huangjin_01':    ('采集',     ['草地', '路', '青茅山'],      'normal'),
    't_lucaodian_01':   ('巡查守护', ['草地', '路', '青茅山'],      'normal'),
    't_heiji_01':       ('清理战斗', ['草地', '路', '青茅山'],      'normal'),
    't_ciji_01':        ('采集',     ['草地', '路', '青茅山'],      'normal'),
    't_shizi_01':       ('巡查守护', ['路', '草地', '青茅山'],      'normal'),
    't_pubu_01':        ('清理战斗', ['路', '草地', '青茅山'],      'normal'),
    't_honglei_01':     ('巡查守护', ['路', '草地', '青茅山'],      'normal'),
    't_jiangbian_01':   ('巡查守护', ['路', '草地', '青茅山'],      'normal'),
    # ===== 首领狩猎 =====
    'boss_yezhuwang':   ('首领',     ['竹林深处', '竹林', '路'],     'boss'),
    'boss_duchongmu':   ('首领',     ['路', '草地', '青茅山'],      'boss'),
    'boss_hantan':      ('首领',     ['路', '草地', '青茅山'],      'boss'),
    # ===== 三寨特色（守护 / 轮值，用户点名要合理化） =====
    'f_guyue':          ('巡查守护', ['路', '草地', '青茅山'],      'normal'),  # 源 id 为 "f_ guyue"
    'f_xiongjia':       ('巡查守护', ['路', '草地', '青茅山'],      'normal'),
    # ===== 三寨基础悬赏（原有两条名字，扩写文案） =====
    't_shandao':        ('巡查守护', ['路', '草地', '青茅山'],      'normal'),
    't_shougu':         ('采集',     ['草地', '路', '青茅山'],      'normal'),
}

REJECT = {
    't_guibei_01': '纯描摹山体纹路，既非守护巡查、也非清理或采集，找不到「刷一个战斗事件打赢即完成」的合理化；按裁定废弃。',
    'f_baijia':    '酒肆跑堂搬酒是纯跑腿，没有守护 / 清场 / 巡查语义，硬加战斗事件会与委托文本冲突；按裁定废弃。',
    'f_wujia':     '武家外围送信：非三寨悬赏体系，且「持门径者 / 传闻层非正式接取」依赖 2n 门槛身份，令牌与资质发放路径尚未实装；纯送信也无战斗合理化。',
    'f_tiejia':    '铁家城清点：非三寨；「持参观或述职身份」未实装，目标是纯点数，无战斗合理化。',
    'f_shangjia':  '商家城押货：非三寨；「持令牌或缴足入城元石」依赖令牌发放（缺口 C01），纯押送无战斗语义。',
    'f_chijia':    '池家阵外测步：非三寨；「受邀或附庸身份」未实装，目标只是沿路线走一圈，无战斗合理化。',
    'f_yingzong':  '纯剧情钩子（无名无发布人、纸条「往东走」、没有人接收）；用户明确「剧情什么的暂时先放弃」，整条废弃。',
    'f_jiajia':    '贾家寨塘边守夜：虽是守护类，但发布人属外部势力、「进城后接 / 别在城里亮蛊」依赖非三寨门槛，不出现在三寨悬赏榜；随势力特色一并废弃。',
    'f_qiaojia':   '乔家商队护行：非三寨；「武家体系关系或商队身份」未实装，纯护送无战斗合理化。',
    'f_bailianshan': '百炼山验货：非三寨；目标是给一句真假判断，纯观察无战斗语义。',
    'f_jiangxin':  '江心通道引路：非三寨；「持各势力认可的门径」未实装，纯带路无战斗合理化。',
}

# 地点 → 怪表点位（精确 / 近似一律按 地点映射 表自动取，见下）
MOB = json.loads((ROOT / '历练点怪物表.json').read_text(encoding='utf-8'))
PLACE_TO_POINT = {r['地图地点']: r['怪表点位'] for r in MOB['地点映射'] if r.get('已挂载')}
POINTS = {p['名称']: p for p in MOB['历练点']}

# 任务地点文案 → 实际地图地点（只做去后缀 / 别名归一，不改文案本身）
PLACE_ALIAS = {
    '月下竹林深处': '月下竹林', '月下竹林·深处': '月下竹林',
    '地下溶洞·灵泉外围': '地下溶洞·灵泉', '轰雷山·禁地外围': '轰雷山·禁地',
    '青茅山山道': '青茅山', '青茅山各刷怪点': '青茅山',
    '古月寨门': '古月寨', '白家醉肆': '醉肆',
}


def point_of(place):
    p = PLACE_ALIAS.get(place, place)
    return PLACE_TO_POINT.get(p)


def mob_name(point, tier):
    """战斗实际用的怪：怪表点位优先；未挂表 / 无对应档位回退野猪 / 野猪王。"""
    if point and point in POINTS:
        pt = POINTS[point]
        if tier == 'boss' and pt.get('首领'):
            return pt['首领']['名称'], point
        pool = pt.get('普通怪') or []
        if tier != 'boss' and pool:
            return pool[0]['名称'], point
        if pt.get('首领'):
            return pt['首领']['名称'], point
    return ('野猪王' if tier == 'boss' else '野猪'), None


def faction_of(publisher):
    for k, v in (('古月', '古月寨'), ('熊家', '熊家寨'), ('白家', '白家寨')):
        if k in publisher:
            return v
    return None


def build():
    board, tasks = parse()
    accepted, rejected = [], []
    for t in tasks:
        tid = t['id']
        if tid in ACCEPT:
            mode, pref, tier = ACCEPT[tid]
            faction = faction_of(t.get('发布人', ''))
            assert faction, (tid, t.get('发布人'))
            place = t.get('地点', '')
            pt = point_of(place)
            mob, pt_used = mob_name(pt, tier)
            goal = t.get('目标', '')
            # 用户口径 3：野猪 / 野猪王为资料给定（真名），其余怪名仅作委托文本用。
            # 故目标里明写野猪的委托，战斗就刷野猪；其余按怪表点位，未挂表回退野猪。
            if '野猪王' in goal:
                kind, mob, pt_used = 'boarKing', '野猪王', None
            elif '野猪' in goal:
                kind, mob, pt_used = 'boar', '野猪', None
            elif pt_used:
                kind = 'profile'
            else:
                kind = 'boarKing' if tier == 'boss' else 'boar'
            d = dict(t)
            d.update({
                '发榜寨': faction,
                '合理化': mode,
                '事件点': '发榜寨内城空地',
                '偏好格': pref,
                '战斗档': tier,
                '战斗种类': kind,
                '单机战斗种类': 'boarKing' if tier == 'boss' else 'boar',
                '怪表点位': pt_used,
                '战斗怪': mob,
                '文案地点': place,
                '文案目标': t.get('目标', ''),
                '接入说明': {
                    '清理战斗': '接取后寨内空地刷战斗事件，打赢即完成；委托里的击杀 / 驱赶 / 清理目标由这一场战斗承载。',
                    '巡查守护': '守夜 / 轮值 / 巡查 / 探查统一合理化：不做夜晚判定，接取后寨内空地刷战斗事件，打赢即完成。',
                    '采集': '拾骨 / 取石 / 采样本统一合理化：不做采集判定，接取后寨内空地刷战斗事件，打赢即算取得。',
                    '首领': '接取后寨内空地刷首领战斗事件，打赢即完成。',
                }[mode],
            })
            accepted.append(d)
        elif tid in REJECT:
            d = dict(t)
            d['废弃理由'] = REJECT[tid]
            rejected.append(d)
        else:
            raise SystemExit('未分类条目：' + tid + '（请补 ACCEPT / REJECT）')

    assert len(accepted) + len(rejected) == len(tasks), '条目数对不上'
    assert all(k in board for k in ('board_refresh_01', 'board_refresh_02', 'board_refresh_03',
                                    'board_refresh_empty', 'board_accept', 'board_submit',
                                    'board_timeout', 'board_wrong_clan')), '看板文案不齐'

    stat = {
        '原始条目': len(tasks), '接入': len(accepted), '废弃': len(rejected),
        '看板文案': len(board),
        '按发榜寨': {v: sum(1 for x in accepted if x['发榜寨'] == v)
                 for v in ('古月寨', '熊家寨', '白家寨')},
        '按合理化': {v: sum(1 for x in accepted if x['合理化'] == v)
                 for v in ('清理战斗', '巡查守护', '采集', '首领')},
        '首领档': sum(1 for x in accepted if x['战斗档'] == 'boss'),
        '挂怪表': sum(1 for x in accepted if x['怪表点位']),
        '回退野猪': sum(1 for x in accepted if not x['怪表点位']),
    }
    POOL = {
        '版本': '2p',
        '来源': '任务与悬赏文本·第一辑.txt（用户给定，文案未改一字）',
        '口径': {
            '完成条件': '接取 → 发榜寨内城空地刷一个战斗事件 → 打赢即标记完成 → 回发榜寨悬赏榜提交才发奖（现行 P3 口径不变）',
            '不做': '不做夜晚判定、不做采集 / 探查 / 描图判定、不做组队、不写门槛编号、不写奖励数值、不接剧情线',
            '敌怪名': '委托文本里的怪名仅作展示；实际战斗怪以 历练点怪物表.json 为准，未挂表地点回退野猪 / 野猪王',
            '适合': '境界说法只作展示，不做硬门槛',
            '发榜': '按发布人归三寨；古月领的不能在白家提交',
            '事件点': '一律刷在【发榜寨内城可走空地】，保证可达，不做跨图寻路；委托里的地点只作文案',
        },
        '统计': stat,
        '看板': board,
        '接入': accepted,
        '废弃': rejected,
    }
    (ROOT / '任务池.json').write_text(json.dumps(POOL, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    (ROOT / '任务池.js').write_text(
        '/* 阶段2p：由 建任务池.py 生成，勿手改；与 任务池.json 同源 */\n'
        'window.TASK_POOL = ' + json.dumps(POOL, ensure_ascii=False, indent=2) + ';\n',
        encoding='utf-8')
    write_report(POOL)
    return POOL


def write_report(P):
    L = []
    a = L.append
    a('青茅山 · 悬赏任务接入与废弃说明（阶段 2p）')
    a('=' * 78)
    a('来源：任务与悬赏文本·第一辑.txt（用户给定文案，未改一字）')
    a('口径：' + P['口径']['完成条件'])
    a('      ' + P['口径']['不做'])
    a('      ' + P['口径']['敌怪名'])
    a('      ' + P['口径']['事件点'])
    a('')
    s = P['统计']
    a('合计 %d 条：接入 %d / 废弃 %d；看板文案 %d 条。' %
      (s['原始条目'], s['接入'], s['废弃'], s['看板文案']))
    a('按发榜寨：古月 %d · 熊家 %d · 白家 %d' %
      (s['按发榜寨']['古月寨'], s['按发榜寨']['熊家寨'], s['按发榜寨']['白家寨']))
    a('按合理化：清理战斗 %d · 巡查守护 %d · 采集 %d · 首领 %d' %
      (s['按合理化']['清理战斗'], s['按合理化']['巡查守护'],
       s['按合理化']['采集'], s['按合理化']['首领']))
    a('战斗怪：%d 条挂怪表 / %d 条未挂表回退野猪或野猪王；首领档 %d 条。' %
      (s['挂怪表'], s['回退野猪'], s['首领档']))
    a('')
    a('-' * 78)
    a('一、合理化规则（用户裁定：不做夜晚判定）')
    a('-' * 78)
    a('  所有接入任务统一走同一套机制，不再为「守夜 / 守护一晚 / 描图 / 送信」分别做判定：')
    a('    1. 在悬赏榜接取 → 服务端在【发榜寨内城】挑一处可走空地，生成任务事件点；')
    a('    2. 地图上出现「委托事件」标记，走到该格 / 点地块栏按钮触发一场战斗；')
    a('    3. 打赢即标记完成，回发榜寨悬赏榜提交才发奖（P3 不变）；')
    a('    4. 没有昼夜、没有采集 / 探查 / 描图判定、没有组队、没有门槛编号。')
    a('  委托里的「地点 / 目标 / 适合」全部只作展示文案，不改战斗裁决口径。')
    a('  事件点固定在寨内城，是为了保证可达：整图 300×400，不做跨图一键到达。')
    a('')
    a('-' * 78)
    a('二、接入清单（%d 条）' % s['接入'])
    a('-' * 78)
    for f in ('古月寨', '熊家寨', '白家寨'):
        group = [x for x in P['接入'] if x['发榜寨'] == f]
        a('')
        a('【%s】%d 条' % (f, len(group)))
        for x in group:
            a('  %-20s %s' % (x['id'], x['委托名']))
            a('      地点 %s ｜ 目标 %s' % (x['地点'], x['目标']))
            a('      %s ｜ 战斗档 %s ｜ 实际怪 %s%s' %
              (x['合理化'], x['战斗档'], x['战斗怪'],
               ('（怪表点位 ' + x['怪表点位'] + '）') if x['怪表点位'] else '（回退）'))
    a('')
    a('-' * 78)
    a('三、废弃清单（%d 条）—— 逐条给理由，便于你翻案' % s['废弃'])
    a('-' * 78)
    for i, x in enumerate(P['废弃'], 1):
        a('  %02d. %-18s %s' % (i, x['id'], x.get('委托名', '')))
        a('      理由：%s' % x['废弃理由'])
    a('')
    a('-' * 78)
    a('四、看板文案（%d 条，照搬不改）' % s['看板文案'])
    a('-' * 78)
    for k, v in P['看板'].items():
        a('  %-22s %s' % (k, v))
    a('')
    a('  接入位置：')
    a('    board_refresh_01/02/03 → 悬赏榜顶部按刷新键轮换；empty → 该寨池抽空时显示')
    a('    board_accept → 接取日志；board_submit → 提交日志；board_timeout → 超时日志')
    a('    board_wrong_clan → 错寨提交提示（原文作 flavor，前面附动态「X 领的去 X 交」）')
    a('')
    a('=' * 78)
    a('本说明由 建任务池.py 生成；任务池.json / 任务池.js 同源，改文案请改源文件后重跑。')
    a('=' * 78)
    (ROOT / 'docs' / '悬赏任务接入与废弃说明.txt').write_text(
        '\n'.join(L) + '\n', encoding='utf-8-sig')


if __name__ == '__main__':
    P = build()
    print('阶段2p 任务池生成完成：')
    print(json.dumps(P['统计'], ensure_ascii=False))
