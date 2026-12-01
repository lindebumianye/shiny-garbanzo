#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""阶段 2r：把「下一版本施工单」需要的数据一次性生成齐。

输入均为项目内已归档的原文 / 已有成品：
  掉落表.json · 历练点怪物表.json · 四至五转蛊虫表.json
  docs/资料/蛊真人_一至三转蛊虫手册_冒险回合双轨版_数值加强版.txt
输出：2r数据.json（服务端 require）/ 2r数据.js（单机 file:// window.D2）

幂等：连跑两次字节一致；不改运行时代码。
"""
import io, json, re
from pathlib import Path

ROOT = Path(__file__).resolve().parent
DROP = json.loads((ROOT / '掉落表.json').read_text(encoding='utf-8'))
MOB = json.loads((ROOT / '历练点怪物表.json').read_text(encoding='utf-8'))
HAND = (ROOT / 'docs' / '资料' /
        '蛊真人_一至三转蛊虫手册_冒险回合双轨版_数值加强版.txt').read_text(encoding='utf-8')
W45 = json.loads((ROOT / '四至五转蛊虫表.json').read_text(encoding='utf-8'))

# ---------- 1. 商铺：基础材料常驻 / 首领材料不进商店（A08） ----------
CAT_OF = {}
for c in DROP['材料清单']:
    for m in c['材料']:
        CAT_OF[m] = c['类别']
BASE_PRICE = {
    '通用材料': (10, 5), '兽材专属': (12, 6), '虫材 / 毒材': (12, 6),
    '植物类': (12, 6), '矿物类': (15, 7), '魂道类': (18, 9),
    '酒食类': (15, 7), '水系类': (18, 9), '骨秘 / 土材类': (18, 9),
}
shop_items = {}
for m in DROP['基础材料_商铺常驻']:
    cat = CAT_OF.get(m, '通用材料')
    buy, sell = BASE_PRICE.get(cat, (10, 5))
    shop_items[m] = {
        '分类': '食物' if m in ('兽肉', '兔肉', '鱼肉', '贝肉') else '材料',
        '买价': buy, '卖价': sell,
        '介绍': '青茅山历练点 · ' + cat + '。商铺常驻，暂不设限购。',
        '常驻': True,
    }
boss_only = DROP['首领材料_暂不进商店']
assert not (set(shop_items) & set(boss_only)), '首领材料混进商铺了'

# ---------- 2. 掉落映射：怪名 → 材料 / 点位 → 普通怪掉落池 ----------
by_gu, by_point = {}, {}
for p in MOB['历练点']:
    pool = []
    for g in (p.get('普通怪') or []):
        mats = [x for x in (g.get('掉落') or []) if x != '元石']
        by_gu[g['名称']] = mats
        pool.append({'名称': g['名称'], '掉落': mats})
    b = p.get('首领') or {}
    if b.get('名称'):
        by_gu[b['名称']] = [x for x in (b.get('掉落') or []) if x != '元石']
    by_point[p['名称']] = pool
# 地点名 → 怪表点位（复用已有映射表）
place_to_point = {r['地图地点']: r['怪表点位'] for r in MOB['地点映射'] if r.get('已挂载')}

# ---------- 3. 月相八相（手册 §三 143~150 原文） ----------
moon_raw = []
for ln in HAND.splitlines():
    m = re.match(r'^(新月|峨眉月|蛾眉月|上弦月|盈凸月|满月|亏凸月|下弦月|残月)｜(.+)$', ln.strip())
    if m:
        moon_raw.append({'相': m.group(1), '原文': m.group(2).strip()})
assert len(moon_raw) == 8, len(moon_raw)
# 结构化为可结算字段；valueMul 作用于伤害 / 护盾 / 治疗 / 增益数值
FX = {
    '新月':   dict(valueMul=1.20, costMul=1.00, cdCut=0, cdCutPct=0,    note='基础属性+20%'),
    '峨眉月': dict(valueMul=1.00, costMul=0.50, cdCut=0, cdCutPct=0,    note='真元消耗-50%'),
    '蛾眉月': dict(valueMul=1.00, costMul=0.50, cdCut=0, cdCutPct=0,    note='真元消耗-50%'),
    '上弦月': dict(valueMul=1.00, costMul=1.00, cdCut=0, cdCutPct=0.50, note='冷却-50%（降幅至少1回合）；无冷却者不生效'),
    '盈凸月': dict(valueMul=1.40, costMul=1.10, cdCut=0, cdCutPct=0,    note='真元消耗+10%，伤害/护盾/治疗+40%'),
    '满月':   dict(valueMul=1.80, costMul=1.00, cdCut=2, cdCutPct=0,    note='伤害/治疗+50% 与 基础属性+20% 两条独立乘区；有冷却者冷却-2'),
    '亏凸月': dict(valueMul=0.95, costMul=1.05, cdCut=0, cdCutPct=0,    note='真元消耗+5%、伤害-5%（仅参与月相结算的蛊）'),
    '下弦月': dict(valueMul=1.00, costMul=1.00, cdCut=0, cdCutPct=0,
                 禁疗=1, 破盾加成=0.20, note='造成伤害时赋予目标1回合禁疗；被护盾抵挡则伤害+20%'),
    '残月':   dict(valueMul=1.00, costMul=1.00, cdCut=0, cdCutPct=0,
                 最大生命附带=0.05, 吸血=0.50, note='每次攻击附带目标最大生命5%伤害；造成伤害的50%恢复自身'),
}
moon_fx = []
for x in moon_raw:
    phase = '蛾眉月' if x['相'] == '峨眉月' else x['相']   # 与 CFG.MOON_PHASES 命名对齐
    d = {'相': phase, '原文': x['原文']}
    d.update(FX[x['相']])
    moon_fx.append(d)

# ---------- 4. 冒险层效果：除「储物」外先落地 5 类最小钩子（B31） ----------
ADV = {}


def put(name, kind, value=None, raw=''):
    if not name or name in ('蛊名', '类别', '代表蛊虫', '—'):
        return
    name = name.strip()
    if name not in ADV:
        ADV[name] = {'蛊名': name, 'kinds': [], 'raw': []}
    hit = [k for k in ADV[name]['kinds'] if k['kind'] == kind]
    if hit:
        if value and (not hit[0].get('value') or value < hit[0]['value']):
            hit[0]['value'] = value       # 同名跨册按低转保守取值；多个不同赶路蛊在 adventureOf 取最高
        if raw and raw not in ADV[name]['raw']:
            ADV[name]['raw'].append(raw)
    else:
        ADV[name]['kinds'].append({'kind': kind, 'value': value})
        if raw:
            ADV[name]['raw'].append(raw)


# A 赶路表
for ln in HAND.splitlines():
    f = [x.strip() for x in ln.split('｜')]
    if len(f) == 4 and re.match(r'^(\d+) 格$', f[2]):
        put(f[0], '赶路', int(f[2][0]), ln.strip())
# B 直达表（排除「待确认 / 原著作用不详 / 非直达」）
for name in ('光虹蛊', '飞剑传书蛊'):
    put(name, '直达', 1, 'G14 直达：选择已探索 / 已标记目的地直接抵达')
# C 类别表：代表蛊虫用 ／ 分隔
C_KIND = {'延寿': '延寿', '传信／标记': '传信', '炼蛊／解谜': '炼蛊'}
for ln in HAND.splitlines():
    f = [x.strip() for x in ln.split('｜')]
    if len(f) >= 2 and f[0] in C_KIND:
        for n in re.split(r'[／/]', f[1]):
            put(n, C_KIND[f[0]], None, ln.strip())
# 四至五转表里的「冒险」字段，按关键词归类（储物类只登记，不实装）
KW = [
    ('赶路', ('赶路', '一次移动', '移动格数')),
    ('直达', ('直达', '破空', '化光遁走', '宇道空间')),
    ('传信', ('传信', '任意距离联络', '标记目的地', '送达')),
    ('炼蛊', ('炼蛊', '炼制成功率', '合炼成功率')),
    ('延寿', ('延寿', '增加角色可用年限', '寿命', '寿元')),
]
for g in W45['蛊虫']:
    a = g.get('冒险') or ''
    if not a:
        continue
    for kind, keys in KW:
        if any(k in a for k in keys):
            v = None
            m = re.search(r'一次移动\s*(\d+)\s*格', a)
            if kind == '赶路' and m:
                v = int(m.group(1))
            put(g['名称'], kind, v, a)
# 储物：明确不做，只登记清单
storage = sorted(set(
    [n for ln in HAND.splitlines() for f in [ln.split('｜')]
     if len(f) >= 2 and f[0].startswith('储物') for n in re.split(r'[／/]', f[1])] +
    [g['名称'] for g in W45['蛊虫'] if '储物' in (g.get('冒险') or '')]))
storage = [x.strip() for x in storage if x.strip() and x not in ('类别', '代表蛊虫')]

# ---------- 5. 标记分类（B23） ----------
mark_kinds = [
    {'key': '资源', '颜色': '#e8c46a', '说明': '采集点 / 商铺 / 可刷材料'},
    {'key': '危险', '颜色': '#e0685f', '说明': '历练点 / 深处 / 禁地'},
    {'key': '任务', '颜色': '#6fa8dc', '说明': '委托事件点 / 悬赏相关'},
    {'key': '其他', '颜色': '#9aa39b', '说明': '杂记'},
]

DATA = {
    '版本': '2r',
    '说明': '下一版本施工单 10 项 + 真元口径修正所需的数据；由 建2r数据.py 生成，勿手改',
    '真元口径': '真元（元海）= 空窍基数 qiaoCap × 天赋成数 seaRatio；'
              '不是固定五成。天赋六成 → 空窍1000 得 600，空窍2000 得 1200（qiaoCap 随大阶 ×2.2 增长）',
    '基础材料商铺': shop_items,
    '首领材料_不进商店': boss_only,
    '商铺口径': '基础材料 = 普通怪掉落并集，常驻、无库存、无每日限购；单次数量上限沿用 CFG.QTY_MAX_BUY 防误操作',
    '怪物掉落映射': by_gu,
    '点位掉落池': by_point,
    '地点映射': place_to_point,
    '月相八相': moon_fx,
    '月相口径': '仅带〔月相〕词条的蛊参与结算；Boss 不吃月相；进入战斗锁定当日月相',
    '冒险层效果': ADV,
    '冒险层储物_不实装': storage,
    '冒险层口径': '除储物外先落地 5 类最小钩子：赶路（取最高不叠乘）/ 直达（已探索或已标记）/ '
              '传信（好友私聊可跨距离）/ 炼蛊（缩短炼化时长）/ 延寿（增加可用天数）；其余仍只登记',
    '标记分类': mark_kinds,
    '炼化': {'外来蛊天数': [2, 5], '适用': '掉落 / 交易 / 功绩兑换所得蛊',
           '不适用': '初始本命蛊、自行合炼所得蛊'},
}
(ROOT / '2r数据.json').write_text(json.dumps(DATA, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
(ROOT / '2r数据.js').write_text(
    '/* 阶段2r：由 建2r数据.py 生成，勿手改；与 2r数据.json 同源 */\n'
    'window.D2 = ' + json.dumps(DATA, ensure_ascii=False, indent=2) + ';\n',
    encoding='utf-8')

print('2r 数据生成完成：')
print('  基础材料商铺 %d 项 / 首领材料 %d 项（不进商店）' % (len(shop_items), len(boss_only)))
print('  怪物掉落映射 %d 只 / 点位掉落池 %d 个' % (len(by_gu), len(by_point)))
print('  月相八相 %d 条 / 冒险层蛊 %d 只（储物 %d 只登记不实装）' %
      (len(moon_fx), len(ADV), len(storage)))
print('  冒险层分类', {k: sum(1 for v in ADV.values() if any(x['kind'] == k for x in v['kinds']))
                 for k in ('赶路', '直达', '传信', '炼蛊', '延寿')})

if __name__ == '__main__':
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
