#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""青茅山 · 阶段 2o：图鉴「机制」落地台账生成器

用户问「图鉴的机制还差哪些才能落地，能直接落地就落地」。本脚本把答案做成数据：

  · 只做同源统计与状态标注，不改任何战斗数值、不擅自把挂起项接进裁决层。
  · 台账 = 现状统计 + 词条落地状态 + 关联蛊虫 + 月相倍率状态 + 「还差什么」清单。
  · 产出 机制落地台账.json（服务端读）与 机制落地台账.js（单机 file:// 读），两份同源。
  · 幂等：连跑两次字节一致；不修改 蛊虫图鉴.json / 图鉴数据.js 原文。

真正「直接落地」的是三件展示层能力：机制图鉴从「纯原文登记」升级为「落地状态台账」、
每个词条标出已接入战斗与关联蛊虫、把待补缺口写进图鉴本身。需要拍板 / 原稿的部分
如实标「否」，不编造。
"""
import json, io
from pathlib import Path
from collections import Counter

ROOT = Path(__file__).resolve().parent


def load(name):
    return json.loads((ROOT / name).read_text(encoding='utf-8'))


# ---------- 同源统计 ----------
doc = load('蛊虫图鉴.json')
gu = doc.get('蛊虫', [])
mech = doc.get('修订机制', {})
battle = load('蛊虫战斗表.json')
bgu = battle.get('蛊虫', {})
bmeta = battle.get('meta', {})
ext = load('四至五转蛊虫表.json').get('蛊虫', [])

blank = [x['名称'] for x in gu if '待校订' in (x.get('机制陈述') or '') or '作用原文未给出' in (x.get('机制陈述') or '')]
adventure = [x['名称'] for x in gu if (x.get('冒险层') or [])]
effects = sum(len(v.get('effects') or []) for v in bgu.values())
status_names = Counter()
status_links = {}
for name, v in bgu.items():
    for t in (v.get('词条') or []):
        status_names[t] += 1
        status_links.setdefault(t, []).append(name)
moon_gu = [k for k, v in bgu.items() if v.get('带月相词条')]

phases = [x.get('月相', '') for x in (mech.get('月相八相') or [])]
buffs = [x.get('名称', '') for x in (mech.get('buff词条') or [])]
debuffs = [x.get('名称', '') for x in (mech.get('debuff词条') or [])]

STAT = {
    '图鉴蛊虫': len(gu),
    '四至五转收录': len(ext),
    '战斗表条目': len(bgu),
    'effects': effects or (bmeta.get('统计', {}) or {}).get('effects总数', 0),
    '机制陈述空壳': len(blank),
    '冒险层条目': len(adventure),
    '含状态词条蛊虫': sum(1 for v in bgu.values() if (v.get('词条') or [])),
    '状态词条种类': len(status_names),
    '带月相词条蛊虫': len(moon_gu),
    '月相八相': len(phases),
    'buff词条': len(buffs), 'debuff词条': len(debuffs),
}

# ---------- 词条落地状态（同源算关联蛊虫，不手写） ----------
TERMS = {}
for t in sorted(status_names):
    names = sorted(status_links[t])
    TERMS[t] = {
        '状态': '已接入战斗（2e 状态结算）',
        '关联蛊虫数': len(names),
        '关联蛊虫': names[:8],
        '关联蛊虫全量': '共 %d 只，图鉴内可搜名称' % len(names),
        '分类': 'buff / 通用' if t in buffs else ('debuff' if t in debuffs else '战斗表扩展词条'),
    }
for t in sorted(set(buffs + debuffs) - set(TERMS)):
    TERMS[t] = {'状态': '已接入战斗（2e 状态结算）', '关联蛊虫数': 0,
                '关联蛊虫': [], '关联蛊虫全量': '机制图鉴登记词条，战斗表暂无蛊虫挂该词条',
                '分类': 'buff / 通用' if t in buffs else 'debuff'}

# ---------- 月相八相：2r 已按手册原文接入战斗（仅带〔月相〕词条的蛊）----------
MOON_FX = {
    '新月': '数值 ×1.20（伤害/护盾/治疗/增益）；消耗与冷却不变',
    '峨眉月': '真元消耗 ×0.50',
    '上弦月': '冷却 −50%（降幅至少 1 回合）；无冷却者不生效',
    '盈凸月': '真元消耗 ×1.10，数值 ×1.40',
    '满月': '数值 ×1.80（伤害/治疗 +50% 与基础属性 +20% 两乘区），有冷却者冷却 −2',
    '亏凸月': '真元消耗 ×1.05、数值 ×0.95（仅参与月相结算的蛊）',
    '下弦月': '造成伤害赋予 1 回合禁疗；被护盾抵挡则伤害 +20%',
    '残月': '附带目标最大生命 5% 伤害；造成伤害的 50% 恢复自身',
}
MOON = []
for x in (mech.get('月相八相') or []):
    ph = x.get('月相', '')
    MOON.append({'月相': ph, '效果原文': x.get('效果原文', ''),
                 '倍率状态': '已落地（2r）',
                 '说明': MOON_FX.get(ph, '已按手册结算') +
                         '；engine.CFG.MOON_PHASE_FX / moonEffectFor()，仅带〔月相〕词条的蛊生效，Boss 不吃月相'})

# ---------- 还差哪些才能落地（用户问的就是这张表） ----------
GAPS = [
    {'项': '机制图鉴落地台账', '数量': 1, '状态': '已落地（2o）',
     '缺口': '原来只有原文登记，没有落地状态', '能否直接落地': '是 · 本轮已落地',
     '说明': '同源统计 + 状态标注 + 关联查询，不改战斗数值'},
    {'项': '词条落地状态 / 关联蛊虫', '数量': len(TERMS), '状态': '已落地（2o）',
     '缺口': '原表只有词条名称与原文', '能否直接落地': '是 · 本轮已落地',
     '说明': '关联蛊虫由蛊虫战斗表.json 现算，不手写第二份'},
    {'项': '月相八相倍率状态标注', '数量': len(phases), '状态': '已落地（2r 接入）',
     '缺口': '原表未标倍率是否生效', '能否直接落地': '是 · 本轮已落地',
     '说明': '八相倍率与真元/冷却/禁疗/吸血效果已接入，状态同步为「已落地」'},
    {'项': '机制陈述空壳', '数量': len(blank), '状态': '缺原稿',
     '缺口': '原稿未给作用，不能编造', '能否直接落地': '否',
     '说明': '示例：' + '、'.join(blank[:4]) + '；需你补作用原文或授权按战斗表推导'},
    {'项': '月相八相倍率表接入战斗', '数量': len(phases), '状态': '已落地（2r）',
     '缺口': '已无缺口', '能否直接落地': '是 · 已落地',
     '说明': 'engine.CFG.MOON_PHASE_FX 八相表 + applyGuEffects / resolvePlayerAction；'
             '仅带〔月相〕词条的蛊结算，进入战斗锁定当日，Boss 不吃月相'},
    {'项': '冒险层效果（赶路 / 直达 / 储物 / 传信 / 炼蛊 / 延寿）', '数量': len(adventure),
     '状态': '已落地（2r，除储物外 5 类）', '缺口': '储物类 23 只蛊仍不做',
     '能否直接落地': '是 · 除储物外已落地',
     '说明': '2r 数据.js 冒险层效果 117 只；赶路取最高不叠乘、直达已探索/已标记、传信跨距离私聊、'
             '炼蛊取炼化下限、延寿加可用天数'},
    {'项': '合炼界面 / 跨转蛊卵启用', '数量': 0, '状态': 'Q168 挂起',
     '缺口': '合炼配方与界面未建', '能否直接落地': '否 · 需拍板', '说明': '依赖炼道玩法设计'},
    {'项': '同名跨册蛊按转数切换高转版本', '数量': 12, '状态': 'Q167 挂起',
     '缺口': '当前战斗表按低转优先', '能否直接落地': '否 · 需拍板', '说明': '会改战斗取值口径'},
    {'项': '真元池随转数 ×3 / ×10 / ×30 / ×100', '数量': 0, '状态': '已裁定（2r 成数口径）',
     '缺口': '已按用户更正关单', '能否直接落地': '是 · 已落地',
     '说明': '真元=空窍基数 qiaoCap × 天赋成数 seaRatio（非固定五成）；qiaoCap 随大阶 ×2.2 增长'},
    {'项': '地域压制 / 涸泽八只链 / 裂痕递进', '数量': 0, '状态': 'Q166 挂起',
     '缺口': '只在收录表登记', '能否直接落地': '否 · 需拍板', '说明': '需做成结算字段'},
    {'项': '杀招', '数量': 0, '状态': '未建表',
     '缺口': '无杀招数据表与合炼规则', '能否直接落地': '否 · 本轮只留接口',
     '说明': '2o 已在 UI 放禁用占位、engine 留 KILLMOVES/killmoveOf、CFG.KILLMOVE_ENABLED=false'},
    {'项': '材料进商店池 / 掉落池 / 合炼配方', '数量': 0, '状态': '已落地（2r / A08，合炼仍挂起）',
     '缺口': '合炼配方未建', '能否直接落地': '部分',
     '说明': '基础材料 43 项商铺常驻、首领材料 34 项不进商店、掉落按历练点怪表结算'},
    {'项': '血颅蛊等资质提升蛊', '数量': 0, '状态': 'Q31 挂起',
     '缺口': '不在一至三转手册，资料来源未定', '能否直接落地': '否 · 需资料', '说明': '单独开资料文件，不混进 275 图鉴'},
    {'项': '阶段2s 三份修订版 CSV 收录', '数量': len(json.loads(
        (ROOT / '修订蛊虫收录表.json').read_text(encoding='utf-8')).get('蛊虫', {})),
     '状态': '已落地（2s）',
     '缺口': '无', '能否直接落地': '是 · 已落地',
     '说明': '战斗向 480 / 非战斗向 116 / 不可使用 45（只收录）；疑问 / 困难 / 冲突分类见 '
             'docs/阶段2s_疑问冲突落地困难汇总表.md'},
    {'项': '蛊虫 effects 未解析片段补全', '数量': sum(
        1 for g in bgu.values() if (g.get('未解析片段') or [])),
     '状态': '待完善', '缺口': '部分蛊含未解析原文片段，只写日志不参与结算（2s 已补 4 类句式）',
     '能否直接落地': '是 · 需逐条补规则',
     '说明': '改 建蛊虫战斗表.py 的 EFFECT_RULES / compile_effect 加句式，重跑生成 蛊虫战斗表.json 与 engine.js 内嵌块；'
             '或直接在战斗表给对应蛊补 effects 条目（见 docs/游戏玩法与蛊虫效果机制.md）'},
]

LAND = {
    '版本': '2r',
    '说明': '图鉴机制落地台账：同源统计与状态标注；2r 同步月相八相 / 冒险层 / 真元口径的落地状态，不改战斗数值',
    '统计': STAT,
    '落地状态': [
        {'层': '战斗层', '状态': '已落地（2e / 2r）',
         '说明': '状态词条结算、蛊虫 effects 编译、野怪 traits 已接入；月相八相倍率 2r 起按手册结算'},
        {'层': '图鉴层', '状态': '已落地（2g / 2o）',
         '说明': '机制陈述按战斗表效果原文补全，空壳 229→27；2o 补落地台账与关联查询'},
        {'层': '冒险层', '状态': '已落地（2r，除储物外）',
         '说明': '赶路 / 直达 / 传信 / 炼蛊 / 延寿 5 类接入裁决；储物类只登记'},
        {'层': '杀招层', '状态': '未建表（2o 留接口）',
         '说明': 'UI 禁用占位 + engine.KILLMOVES 空表 + CFG.KILLMOVE_ENABLED=false'},
    ],
    '词条落地': TERMS,
    '月相倍率': MOON,
    '落地清单': GAPS,
    '空壳示例': blank[:6],
}


def esc(s):
    return json.dumps(s, ensure_ascii=False)


def main():
    (ROOT / '机制落地台账.json').write_text(
        json.dumps(LAND, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    (ROOT / '机制落地台账.js').write_text(
        '/* 阶段2r：由 建机制落地台账.py 生成，勿手改；与 机制落地台账.json 同源 */\n'
        'window.MECH_LAND = ' + json.dumps(LAND, ensure_ascii=False, indent=2) + ';\n',
        encoding='utf-8')
    print('阶段2r 机制落地台账生成完成：')
    print('  统计:', json.dumps(STAT, ensure_ascii=False))
    print('  词条落地:', len(TERMS), '种 / 落地清单:', len(GAPS), '项 / 已直接落地:',
          len([x for x in GAPS if x['状态'].startswith('已落地')]))


if __name__ == '__main__':
    main()
