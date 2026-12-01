# -*- coding: utf-8 -*-
"""阶段2g：图鉴机制陈述补全（可重复运行）。

问题：图鉴条目（蛊虫图鉴.json / 图鉴数据.js）的机制陈述大量是
「作用原文未给出 · 待校订」或只写了半句，而同源的 蛊虫战斗表.json /
蛊虫加强表.json / 四至五转蛊虫表.json 里其实存着完整效果原文，
只是详情面板把「未解析原文」单列在下面，看着像信息被拆散。

本脚本只做「把已有原文归位」，不造任何新数值、不改战斗结算：
  1. 1~3 转：机制陈述 ← 蛊虫战斗表.机制陈述（= 蛊虫加强表.效果原文，完整纯机制句）
  2. 旧陈述若与完整原文不同且不是空壳 → 移到「形态考据」保留，不丢信息
  3. 完全无原文的条目：机制陈述保持待校订，但补「形态考据」（原著形态/考据）
  4. 新增 机制分句 / 形态考据 / 冒险层 / 机制来源 四个展示字段
  5. 4~5 转：机制陈述本来完整，只补 原文 / 订正 / 冒险 到展示字段

输出：原地回写 蛊虫图鉴.json、图鉴数据.js；打印补全统计。
"""
import io, json, pathlib

ROOT = pathlib.Path(__file__).resolve().parent


def load_json(name):
    return json.loads((ROOT / name).read_text(encoding='utf-8'))


def load_gu_js(name):
    s = (ROOT / name).read_text(encoding='utf-8')
    assert s.startswith('window.GU_DATA = ')
    return json.loads(s.split('=', 1)[1].strip().rstrip(';'))


def is_blank(s):
    return (not s) or ('待校订' in s) or ('未给出' in s)


def norm(s):
    return (s or '').rstrip('。；;，, ')


def uniq(seq):
    out = []
    for x in seq:
        x = str(x).strip()
        if x and x not in out:
            out.append(x)
    return out


GB = load_json('蛊虫战斗表.json')['蛊虫']          # dict: 名称 -> 战斗记录
GZ = load_json('蛊虫加强表.json')['蛊虫']          # list: 1~3 转原稿数值
G45 = load_json('四至五转蛊虫表.json')['蛊虫']     # list: 4~5 转考据表
GUD = load_json('蛊虫图鉴.json')                  # 服务端数据源
GJS = load_gu_js('图鉴数据.js')                    # 单机数据源

# 按 (名称, 转数) 建索引；同名跨册按低转优先（与战斗表一致）
GBK, GZK, G45K = {}, {}, {}
for n, g in GB.items():
    GBK.setdefault((n, g.get('转数')), g)
for g in GZ:
    GZK.setdefault((g['名称'], g['转数']), g)
for g in G45:
    G45K.setdefault((g['名称'], g['转数']), g)

stat = {'total': 0, 'filled': 0, 'old_kept': 0, 'old_to_lore': 0,
        'still_blank': 0, 'with_lore': 0, 'with_frags': 0, 'with_adv': 0}


def patch_low(g):
    """1~3 转条目：把完整机制原文归位到 机制陈述。"""
    key = (g['名称'], g['转数'])
    gb, gz = GBK.get(key), GZK.get(key)
    full = (gb or {}).get('机制陈述') or (gz or {}).get('效果原文') or ''
    old = g.get('机制陈述') or ''
    # 幂等：旧口径信息由 描述原文 / 机制摘要 / 考据 三个原始字段重建，不依赖运行次数
    lore = []
    if g.get('描述原文'):
        lore.append(str(g['描述原文']))
    if gz and gz.get('考据'):
        lore.append('考据：' + str(gz['考据']))
    sm = g.get('机制摘要')
    if sm and norm(str(sm)) not in [norm(x) for x in lore] and norm(str(sm)) != norm(full):
        lore.append('第十轮补录机制摘要：' + str(sm))
        stat['old_to_lore'] += 1
    if full:
        if is_blank(old):
            stat['filled'] += 1
        else:
            stat['old_kept'] += 1
        g['机制陈述'] = full
        g['机制来源'] = '蛊虫战斗表 · 效果原文（完整）'
    else:
        g['机制陈述'] = old or '作用原文未给出 · 待校订'
        g['机制来源'] = '图鉴旧陈述' if not is_blank(old) else '待校订（原稿未给作用）'
        if is_blank(g['机制陈述']):
            stat['still_blank'] += 1
    frags = uniq((gb or {}).get('未解析片段') or [])
    adv = uniq((gz or {}).get('冒险层') or (gb or {}).get('冒险层') or [])
    g['机制分句'] = frags
    g['形态考据'] = uniq(lore)
    g['冒险层'] = adv
    stat['total'] += 1
    stat['with_lore'] += bool(g['形态考据'])
    stat['with_frags'] += bool(frags)
    stat['with_adv'] += bool(adv)


def patch_high(g):
    """4~5 转条目：机制陈述已完整，只补考据/冒险展示字段。"""
    key = (g['名称'], g['转数'])
    src = G45K.get(key)
    lore = []
    if src and src.get('原文'):
        lore.append('原文：' + str(src['原文']))
    if src and src.get('订正'):
        lore.append('订正：' + str(src['订正']))
    if not g.get('机制陈述') or is_blank(g['机制陈述']):
        g['机制陈述'] = (src or {}).get('战斗') or (src or {}).get('原文') or '作用原文未给出 · 待校订'
    g['机制来源'] = '四至五转蛊虫表 · 战斗原文'
    g['形态考据'] = uniq(lore)
    g['冒险层'] = uniq([str(src['冒险'])] if src and src.get('冒险') else [])
    g['机制分句'] = uniq((GBK.get(key) or {}).get('未解析片段') or [])


# 两份 1~3 转数据源用同一套规则，保证单机 / 联机口径完全一致
for g in GUD['蛊虫']:
    patch_low(g)
for g in GJS['蛊虫']:
    patch_low(g)
for g in GJS['四至五转蛊虫']:
    patch_high(g)

# 一致性校验：两份文件 275 条机制陈述必须逐条相同
d1 = {g['名称']: g['机制陈述'] for g in GUD['蛊虫']}
d2 = {g['名称']: g['机制陈述'] for g in GJS['蛊虫']}
assert d1 == d2, '服务端 / 单机图鉴机制陈述不一致'

(ROOT / '蛊虫图鉴.json').write_text(
    json.dumps(GUD, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
(ROOT / '图鉴数据.js').write_text(
    'window.GU_DATA = ' + json.dumps(GJS, ensure_ascii=False) + '\n', encoding='utf-8')

print('机制陈述补全完成（阶段2g）：')
for k, v in stat.items():
    print('  %-14s %d' % (k, v))
print('  4~5 转补考据 %d 条' % len(GJS['四至五转蛊虫']))
print('  仍待校订（原稿真没给作用）%d 条' % sum(
    1 for g in GUD['蛊虫'] if is_blank(g['机制陈述'])))
