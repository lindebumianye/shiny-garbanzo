#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""阶段3c-3 校验：PY/JS 同源 + 数据表完整性 + 跨转防刷 + 元素成分闸门 + 偏差失败率
   + 非战斗向覆盖性/不可用向排除性 + 蛊回炉/合炼双通道 + 生成器幂等。
   本文件只依赖「自创算法与相关材料」包内文件，可单独运行。"""
import json, os, sys, subprocess, hashlib, random, importlib
ROOT = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, ROOT)
algo = importlib.import_module('自创蛊_算法')

mats_doc = json.load(open(os.path.join(ROOT, '自创蛊_材料向量表.json'), encoding='utf-8'))
gu_doc = json.load(open(os.path.join(ROOT, '自创蛊_蛊虫原型库.json'), encoding='utf-8'))
MATS = dict(mats_doc['材料'])          # 3c-2：只含 187 种库内实物材料，无示意材料
PROTOS = list(gu_doc['原型'].values())

class Fixed:
    def random(self): return 0.5

# 全部为库内实物材料
CASES = [
    [{'名称': '月兰花瓣', '数量': 2}, {'名称': '焰心核', '数量': 1}],   # 月+火（血月蛊专项）
    [{'名称': '月兰花瓣', '数量': 1}, {'名称': '鲜血', '数量': 1}],     # 月+血（正向对照）
    [{'名称': '月兰花瓣', '数量': 10}],
    [{'名称': '月兰花瓣', '数量': 9}, {'名称': '醉仙酿', '数量': 1}],   # 四转夹带
    [{'名称': '焰心核', '数量': 5}],                                  # 全 T=2
    [{'名称': '五味酒基', '数量': 6}],                                # 一转高稀有
    [{'名称': '五味酒基', '数量': 2}, {'名称': '月兰花瓣', '数量': 8}],
    [{'名称': '月兰花瓣', '数量': 1}, {'名称': '焰心核', '数量': 1},
     {'名称': '鲜血', '数量': 1}, {'名称': '瀑心水珠', '数量': 1},
     {'名称': '雷纹骨', '数量': 1}],                                  # 大偏差混杂
]

def slim(r):
    """只保留可比字段；PY/JS 浮点末位差异由 norm 统一到 4 位。"""
    g = r.get('元素闸门') or {}
    return {
        '结果': r['结果'], '产物': r.get('产物'), '产物转数': r.get('产出转数'),
        '原型': r.get('原型'), '匹配度': round(float(r['匹配度']), 4),
        '有效匹配度': round(float(r.get('有效匹配度', r['匹配度'])), 4),
        '失败概率': round(float(r.get('失败概率', 0)), 4),
        '闸门通过': g.get('通过'), '覆盖率': g.get('覆盖率'),
        '污染度': g.get('污染度'), '缺失元素': g.get('缺失元素'),
        '闸门全否': r.get('候选闸门全否'),
        'L': r['转数闸']['L'], 'T_max': r['转数闸']['T_max'],
        'share': r['转数闸']['share'], 'V': {k: r['材料池'][k] for k in ('F', 'M', 'T', 'R', 'S')},
        '数值': (r.get('计算') or {}).get('数值') or r.get('数值'),
        '变体': r.get('变体类型'),
    }

py = [slim(algo.create_gu(c, MATS, PROTOS, rng=Fixed())) for c in CASES]

# ---- JS 同源 ----
js_path = os.path.join(ROOT, '自创蛊_算法.js')
probe = os.path.join(ROOT, '_3c_probe.js')
with open(probe, 'w', encoding='utf-8') as f:
    f.write('''
const G = require(%s);
const fs = require('fs');
const md = JSON.parse(fs.readFileSync(%s,'utf8'));
const gd = JSON.parse(fs.readFileSync(%s,'utf8'));
const mats = md['材料'];
const protos = Object.values(gd['原型']);
const cases = JSON.parse(fs.readFileSync(%s,'utf8'));
const rng = {random:()=>0.5};
const r4 = x => Math.round(Number(x)*10000)/10000;
const nz = x => (x === undefined ? null : x);   // 与 Python slim 的 None 键对齐
const slim = r => {
  const g = r['元素闸门'] || {};
  return {
    '结果': nz(r['结果']), '产物': nz(r['产物']), '产物转数': nz(r['产出转数']), '原型': nz(r['原型']),
    '匹配度': r4(r['匹配度']), '有效匹配度': r4(r['有效匹配度']),
    '失败概率': r4(r['失败概率']),
    '闸门通过': nz(g['通过']), '覆盖率': nz(g['覆盖率']), '污染度': nz(g['污染度']),
    '缺失元素': nz(g['缺失元素']), '闸门全否': nz(r['候选闸门全否']),
    'L': r['转数闸']['L'], 'T_max': r['转数闸']['T_max'], 'share': r['转数闸']['share'],
    'V': {F:r['材料池']['F'],M:r['材料池']['M'],T:r['材料池']['T'],R:r['材料池']['R'],S:r['材料池']['S']},
    '数值': nz((r['计算']||{})['数值'] || r['数值']), '变体': nz(r['变体类型'])
  };
};
const res = cases.map(c => slim(G.createGu(c, mats, protos, {}, rng, true)));
console.log(JSON.stringify(res));
''' % (json.dumps(js_path), json.dumps(os.path.join(ROOT, '自创蛊_材料向量表.json')),
       json.dumps(os.path.join(ROOT, '自创蛊_蛊虫原型库.json')), json.dumps(probe + '.cases')))
with open(probe + '.cases', 'w', encoding='utf-8') as f:
    json.dump(CASES, f, ensure_ascii=False)
out = subprocess.check_output(['node', probe], cwd=ROOT, text=True)
js = json.loads(out)
os.remove(probe); os.remove(probe + '.cases')

def norm(x):
    if isinstance(x, dict): return {k: norm(v) for k, v in x.items()}
    if isinstance(x, list): return [norm(v) for v in x]
    if isinstance(x, bool) or x is None: return x
    if isinstance(x, (int, float)): return round(float(x), 4)
    return x

bad = []
for i, (a, b) in enumerate(zip(py, js)):
    if json.dumps(norm(a), ensure_ascii=False, sort_keys=True) != json.dumps(norm(b), ensure_ascii=False, sort_keys=True):
        bad.append((i, a, b))
assert not bad, 'PY/JS 不同源: %s' % bad[:2]
print('OK  PY/JS 算法同源，%d 组用例逐字段一致（含元素闸门 / 有效匹配度 / 失败概率）' % len(CASES))

# ---- 跨转防刷硬断言 ----
def L(items, seed=0):
    return algo.create_gu(items, MATS, PROTOS, rng=random.Random(seed))['转数闸']['L']

assert all(L([{'名称': '月兰花瓣', '数量': n}]) == 1 for n in (1, 2, 5, 10, 50, 200)), '堆数量不得升转'
assert L([{'名称': '月兰花瓣', '数量': 9}, {'名称': '醉仙酿', '数量': 1}]) == 1, '夹带四转不得升转'
assert L([{'名称': '焰心核', '数量': 5}]) == 2, '二转材料应稳定二转'
cnt = {}
for i in range(1000):
    lv = L([{'名称': '五味酒基', '数量': 6}], i)
    cnt[lv] = cnt.get(lv, 0) + 1
assert set(cnt) <= {1, 2} and cnt.get(2, 0) > 50, '稀有升转只允许 1/2 且必须有可能命中 2: %s' % cnt
print('OK  防刷硬断言：堆 200 份一转恒 L=1；夹带四转压回；稀有升转 %s，从不 L>=3' % cnt)

# ---- 数据表完整性（示意材料/示意蛊零残留）----
assert len(mats_doc['材料']) == 187, '材料表应恰为 187 种库内实物'
assert '文档基准材料' not in mats_doc and '建议映射说明' not in mats_doc, '示意材料字段未清除'
assert len(gu_doc['原型']) == 640
assert sum(1 for p in PROTOS if p['可产出']) == 595, '可产出池应为 595（480 战斗 + 115 非战斗）'
DOC_NAMES = {'火炭石', '痕石', '旋风羽', '小光尘', '玉皮碎片', '狼牙', '龟甲', '腐泥',
             '清泉', '酒糟', '雷羽', '兽血', '月华石', '花酒残念'}
assert not (DOC_NAMES & set(MATS)), '示意材料仍在材料表中'
assert not any(n in gu_doc['原型'] for n in ('铜皮蛊', '灵涎蛊', '蚀月蛊', '花月蛊')), '示意蛊仍在原型库中'
for m in MATS.values():
    assert 1 <= m['T'] <= 5 and 1 <= m['R'] <= 5 and 0 <= m['S'] <= 5
    assert isinstance(m['E'], dict) and m['E']
for p in PROTOS:
    assert 1 <= p['T'] <= 5 and 1 <= p['R'] <= 5 and 0 <= p['S'] <= 5
    assert isinstance(p['基础数值'], dict) and isinstance(p['必需元素'], list)
    assert len(p['必需元素']) <= 2, '必需元素最多 2 个'
    # 复合元素蛊的 E 必须含全部必需元素（数据自洽）
    for e in p['必需元素']:
        assert e in p['E'], '%s 的必需元素 %s 不在 E 中' % (p['名称'], e)
COMPOUND = {p['名称'] for p in PROTOS if p['复合元素蛊']}
print('OK  数据表：187 材料 / 640 原型（可产出 595）/ 复合元素蛊 %d 只；示意材料与示意蛊 0 条' % len(COMPOUND))

# ---- 3c-2 专项 A：血月蛊不可由「月+火」炼出 ----
bm = gu_doc['原型']['血月蛊']
assert bm['必需元素'] == ['月', '血'] or set(bm['必需元素']) == {'月', '血'}, \
    '血月蛊必需元素应为 月+血，实得 %s' % bm['必需元素']
assert set(gu_doc['原型']['月光蛊']['必需元素']) <= {'月'}, '月光蛊不得被「月光」误补成 月+光'
moon_fire = [{'名称': '月兰花瓣', '数量': 2}, {'名称': '焰心核', '数量': 1}]
blood_hit, compound_hit, fail_hit = 0, 0, 0
for i in range(1000):
    r = algo.create_gu(moon_fire, MATS, PROTOS, rng=random.Random(i))
    if r.get('产物') == '血月蛊': blood_hit += 1
    if r.get('产物') in COMPOUND: compound_hit += 1
    if r['结果'] in ('失败', '废蛊', '炸蛊'): fail_hit += 1
assert blood_hit == 0, '月+火 竟然产出了血月蛊 %d 次' % blood_hit
assert compound_hit == 0, '月+火 不应产出任何复合元素蛊，实得 %d 次' % compound_hit
assert fail_hit == 1000, '月+火 应全部失败，实得 %d/1000' % fail_hit
# 正向对照：月+血 时血月蛊应能过闸门、进入候选
moon_blood = [{'名称': '月兰花瓣', '数量': 1}, {'名称': '鲜血', '数量': 1}]
V = algo.calc_pool_vector(moon_blood, MATS)
gate = algo.element_gate(V, bm)
assert gate['通过'] and gate['覆盖率'] == 1.0, '月+血 应让血月蛊通过元素闸门，实得 %s' % gate
print('OK  血月蛊专项：1000 次「月+火」产出 0 次（复合蛊 %d 次 / 失败 %d 次）；「月+血」闸门通过' %
      (compound_hit, fail_hit))

# ---- 3c-2 专项 B：偏差越大失败率越高 ----
DEV = [
    [{'名称': '月兰花瓣', '数量': 6}],
    [{'名称': '月兰花瓣', '数量': 5}, {'名称': '焰心核', '数量': 1}],
    [{'名称': '月兰花瓣', '数量': 3}, {'名称': '焰心核', '数量': 2}],
    [{'名称': '月兰花瓣', '数量': 1}, {'名称': '焰心核', '数量': 1},
     {'名称': '鲜血', '数量': 1}, {'名称': '瀑心水珠', '数量': 1},
     {'名称': '雷纹骨', '数量': 1}],
]
rows = []
for items in DEV:
    r0 = algo.create_gu(items, MATS, PROTOS, rng=Fixed())
    fails = sum(1 for i in range(1000)
                if algo.create_gu(items, MATS, PROTOS, rng=random.Random(i))['结果']
                in ('失败', '废蛊', '炸蛊'))
    rows.append((r0['有效匹配度'], fails / 1000))
rows.sort(key=lambda x: -x[0])          # 按有效匹配度降序 = 偏差递增
rates = [x[1] for x in rows]
assert all(rates[i] + 0.02 >= rates[i - 1] for i in range(1, len(rates))), \
    '失败率未随有效匹配度下降而单调不降：%s' % rates
assert rates[-1] >= 0.90, '偏差最大组应几乎必败，实得 %.2f' % rates[-1]
# 纯函数本身也单调
pvals = [algo.failure_probability(e, {'污染度': 0})[0]
         for e in (0.84, 0.80, 0.75, 0.70, 0.65, 0.61)]
assert all(pvals[i] >= pvals[i - 1] for i in range(1, len(pvals))), '理论失败率应单调递增'
print('OK  偏差失败率：1000 次实测 %s，单调不降且大偏差 %.0f%% 必败' %
      (['%.0f%%' % (r * 100) for r in rates], rates[-1] * 100))

# ---- 3c 追加裁定：非战斗向纳入 / 不可用向排除 ----
NON = [p for p in PROTOS if p['来源表'] == '冒险层']
LOCK = [p for p in PROTOS if p['来源表'] == '不可使用']
assert NON and all(p['可产出'] for p in NON), '非战斗向必须全部可产出'
assert LOCK and all(not p['可产出'] for p in LOCK), '不可使用向必须全部排除'
assert all(p.get('非战斗效果') and p['基础数值'] == {} for p in NON), '非战斗向须带机制且无战斗数值'

def ideal_V(p):
    return {'E': p['E'], '主元素': p['主元素'], '主元素值': p['主元素值'],
            'F': float(p['F']), 'M': float(p['M']), 'T': float(p['T']),
            'R': float(p['R']), 'S': float(p['S']), 'totalW': 1.0,
            'used': [{'名称': '理想材料', 'T': p['T'], 'R': p['R'], 'w': 1.0}]}

cov = 0
for p in NON:
    V = ideal_V(p)
    ti = algo.effective_turn(V, rng=Fixed())
    pp, mm, top5 = algo.match_prototype(V, ti['L'], PROTOS)
    if algo.vector_distance(V, p) < 1e-9 and mm > 0.999:
        cov += 1
assert cov == len(NON), '非战斗向覆盖性 %d/%d' % (cov, len(NON))
excl = 0
for p in LOCK:
    V = ideal_V(p)
    ti = algo.effective_turn(V, rng=Fixed())
    pp, _, _ = algo.match_prototype(V, ti['L'], PROTOS)
    if pp and pp['名称'] == p['名称']:
        excl += 1
assert excl == 0, '不可使用向蛊被产出 %d 只' % excl
print('OK  追加裁定：非战斗向 %d 只全可匹配；不可使用向 %d 只零产出' % (len(NON), len(LOCK)))

# 端到端：随机材料池产物绝不含不可用蛊
rng3 = random.Random(31)
names = list(MATS.keys())
lock_names = {p['名称'] for p in LOCK}
kinds = {}
for _ in range(300):
    items = [{'名称': n, '数量': rng3.randint(1, 4)}
             for n in rng3.sample(names, rng3.randint(2, 5))]
    r = algo.create_gu(items, MATS, PROTOS, rng=rng3)
    if r.get('产物'):
        assert r['产物'] not in lock_names, '不可使用向蛊被产出：' + r['产物']
        assert '不可用蛊' not in (r.get('产物类别') or ''), '产物类别异常'
        k = r.get('产物类别') or '—'
        kinds[k] = kinds.get(k, 0) + 1
assert '冒险层蛊（非战斗）' in kinds, '随机材料中应能产出非战斗向蛊'
print('OK  端到端 300 组随机材料：产物类别 %s，零不可用蛊' % kinds)

p_non = next(p for p in NON if p['可产出'])
fv = algo.calc_final_values(p_non, ideal_V(p_non), 1.0, p_non['T'])
assert fv['数值'] == {} and fv.get('非战斗效果'), '非战斗产物不得生成战斗数值'
print('OK  非战斗产物只登记冒险层效果，无虚假伤害/护盾/治疗')

# ---- 3c-3 专项 E：蛊回炉 / 合炼双通道 ----
link = json.load(open(os.path.join(ROOT, '合炼向量联动表.json'), encoding='utf-8'))
VIEW, LOCKV, RT = link['投料视图'], link['禁投视图'], link['配方目标']
RECIPES = json.load(open(os.path.join(ROOT, '合炼配方表.json'), encoding='utf-8'))['配方']
PMAP = gu_doc['原型']
POOL = dict(MATS); POOL.update(VIEW)
assert len(VIEW) == 595 and len(LOCKV) == 45 and len(RT) == 144, '联动表条数不对'
assert all(v['__kind'] == '蛊' and v['可作材料'] and not v['计入升转闸'] for v in VIEW.values())
assert all(not v['可作材料'] for v in LOCKV.values())
assert link['统计']['可合炼且目标可产出'] > 0
print('OK  联动表：投料视图 %d / 禁投 %d / 配方目标 %d；可合炼且目标可产出 %d 条' %
      (len(VIEW), len(LOCKV), len(RT), link['统计']['可合炼且目标可产出']))

# E1 蛊的值确实参与材料池；不可用向禁投
V_gu = algo.calc_pool_vector(
    [{'名称': '月光蛊', '数量': 2}, {'名称': '焰心核', '数量': 1}], POOL)
assert any(u['名称'] == '月光蛊' and u['kind'] == '蛊' and not u['计入闸'] for u in V_gu['used'])
assert '月' in V_gu['E'], '蛊的 E 未进入材料池'
V_lock = algo.calc_pool_vector(
    [{'名称': '定仙游蛊', '数量': 2}, {'名称': '焰心核', '数量': 2}], POOL)
assert all(u['名称'] != '定仙游蛊' for u in V_lock['used']), '不可使用向蛊未被拦截'

# E2 堆蛊 / 堆一转材料不升转，加够二转材料才升转
def L3(items):
    return algo.effective_turn(algo.calc_pool_vector(items, POOL), rng=Fixed())['L']
assert L3([{'名称': '单窍火炭蛊', '数量': 2}]) == 1, '纯蛊互喂不得升转'
assert L3([{'名称': '单窍火炭蛊', '数量': 2}, {'名称': '月兰花瓣', '数量': 50}]) == 1, '堆一转材料不得升转'
assert L3([{'名称': '单窍火炭蛊', '数量': 2}, {'名称': '焰心核', '数量': 2}]) == 2, '加够二转材料应升二转'
print('OK  蛊回炉：蛊 6 维参与投料、不可用向拒投；纯蛊/堆一转恒 L=1，二转材料 → L=2')

# E3 双通道三态
R12 = RECIPES['HL012']; T12 = PMAP[R12['输出蛊虫']]
CASE3 = [
    ('HL012', algo.recipe_inputs(R12)),
    ('HL012', [{'名称': '单窍火炭蛊', '数量': 2}, {'名称': '焰心核', '数量': 2}]),
    ('HL012', [{'名称': '单窍火炭蛊', '数量': 2}, {'名称': '月兰花瓣', '数量': 10}]),
    ('HL012', [{'名称': '月兰花瓣', '数量': 20}]),
    ('HL006', algo.recipe_inputs(RECIPES['HL006'])),
]
paths = [algo.refine_decision(RECIPES[rid], items, MATS, VIEW,
                              PMAP[RECIPES[rid]['输出蛊虫']], rng=Fixed())['路径']
         for rid, items in CASE3]
assert paths == ['配方', '自由向量', '不可合炼', '不可合炼', '配方'], '双通道三态不符：%s' % paths
d_free = algo.refine_decision(R12, CASE3[1][1], MATS, VIEW, T12, rng=Fixed())
d_fix = algo.refine_decision(R12, CASE3[0][1], MATS, VIEW, T12, rng=Fixed())
assert d_free['成功率'] < d_fix['成功率'], '自由路径成功率必须低于配方路径'
assert d_free['自由路径']['转数闸']['L'] >= T12['T'], '自由路径必须过跨转闸'
assert d_free['自由路径']['元素闸门']['通过'], '自由路径必须过元素闸门'
print('OK  合炼双通道：三态 %s；自由路径成功率 %.4f < 配方 %.4f' %
      (paths, d_free['成功率'], d_fix['成功率']))

# E4 PY/JS 同源：新增三函数 + 蛊回炉投料计算
def slim3(d):
    v = d['自由路径']
    return {
        '路径': d['路径'], '可合炼': d['可合炼'], '成功率': d['成功率'],
        '配方成功率': d['配方成功率'], '成功率修正': d['成功率修正'],
        '自由路径惩罚': d['自由路径惩罚'], '固定路径缺口': d['固定路径缺口'],
        'v': {'达标': v['可自由合炼'], 'eff': v['有效匹配度'], 'match': v['匹配度'],
              'p': v['失败概率'], 'bonus': v['成功率修正'],
              'L': v['转数闸']['L'], 'share': v['转数闸']['share'],
              '闸权重': v['转数闸']['闸权重'], '蛊投料数': v['转数闸']['蛊投料数']},
    }
py3 = [slim3(algo.refine_decision(RECIPES[rid], items, MATS, VIEW,
                                  PMAP[RECIPES[rid]['输出蛊虫']], rng=Fixed()))
       for rid, items in CASE3]

def slimV(v):
    return {'E': v['E'], 'F': v['F'], 'M': v['M'], 'T': v['T'], 'R': v['R'], 'S': v['S'],
            'totalW': v['totalW'],
            'used': [{'名称': u['名称'], 'w': u['w'], 'kind': u['kind'], '计入闸': u['计入闸']}
                     for u in v['used']]}
V_CASES = [
    [{'名称': '月光蛊', '数量': 2}, {'名称': '焰心核', '数量': 1}],
    [{'名称': '单窍火炭蛊', '数量': 2}, {'名称': '焰心核', '数量': 2}],
    [{'名称': '定仙游蛊', '数量': 2}, {'名称': '焰心核', '数量': 2}],
]
pyV = [slimV(algo.calc_pool_vector(it, POOL)) for it in V_CASES]

probe3 = os.path.join(ROOT, '_3c3_probe.js')
with open(probe3, 'w', encoding='utf-8') as f:
    f.write('''
const G = require(%s), fs = require('fs');
const mats = JSON.parse(fs.readFileSync(%s,'utf8'))['材料'];
const protos = JSON.parse(fs.readFileSync(%s,'utf8'))['原型'];
const rec = JSON.parse(fs.readFileSync(%s,'utf8'))['配方'];
const link = JSON.parse(fs.readFileSync(%s,'utf8'));
const cfg = JSON.parse(fs.readFileSync(%s,'utf8'));
const view = link['投料视图'], pool = Object.assign({}, mats, view);
const rng = {random:()=>0.5};
const slim3 = d => { const v=d['自由路径']; return {
  路径:d['路径'],可合炼:d['可合炼'],成功率:d['成功率'],配方成功率:d['配方成功率'],
  成功率修正:d['成功率修正'],自由路径惩罚:d['自由路径惩罚'],固定路径缺口:d['固定路径缺口'],
  v:{达标:v['可自由合炼'],eff:v['有效匹配度'],match:v['匹配度'],p:v['失败概率'],
     bonus:v['成功率修正'],L:v['转数闸'].L,share:v['转数闸'].share,
     闸权重:v['转数闸']['闸权重'],蛊投料数:v['转数闸']['蛊投料数']}}; };
const slimV = v => ({E:v.E,F:v.F,M:v.M,T:v.T,R:v.R,S:v.S,totalW:v.totalW,
  used:v.used.map(u=>({名称:u['名称'],w:u.w,kind:u.kind,计入闸:u['计入闸']}))});
const d = cfg.cases.map(z => slim3(G.refineDecision(rec[z.rid], z.items, mats, view,
                                    protos[rec[z.rid]['输出蛊虫']], {}, rng)));
const vv = cfg.vcases.map(it => slimV(G.calcPoolVector(it, pool, {})));
console.log(JSON.stringify({d:d, v:vv}));
''' % (json.dumps(js_path), json.dumps(os.path.join(ROOT, '自创蛊_材料向量表.json')),
       json.dumps(os.path.join(ROOT, '自创蛊_蛊虫原型库.json')),
       json.dumps(os.path.join(ROOT, '合炼配方表.json')),
       json.dumps(os.path.join(ROOT, '合炼向量联动表.json')),
       json.dumps(probe3 + '.cfg')))
with open(probe3 + '.cfg', 'w', encoding='utf-8') as f:
    json.dump({'cases': [{'rid': rid, 'items': items} for rid, items in CASE3],
               'vcases': V_CASES}, f, ensure_ascii=False)
out3 = json.loads(subprocess.check_output(['node', probe3], cwd=ROOT, text=True))
os.remove(probe3); os.remove(probe3 + '.cfg')
bad3 = [(i, a, b) for i, (a, b) in enumerate(zip(py3, out3['d']))
        if json.dumps(norm(a), ensure_ascii=False, sort_keys=True) !=
           json.dumps(norm(b), ensure_ascii=False, sort_keys=True)]
assert not bad3, '3c-3 PY/JS refineDecision 不同源: %s' % bad3[:1]
badV = [(i, a, b) for i, (a, b) in enumerate(zip(pyV, out3['v']))
        if json.dumps(norm(a), ensure_ascii=False, sort_keys=True) !=
           json.dumps(norm(b), ensure_ascii=False, sort_keys=True)]
assert not badV, '3c-3 PY/JS calcPoolVector(含蛊) 不同源: %s' % badV[:1]
print('OK  3c-3 PY/JS 同源：refineDecision %d 组 + 蛊回炉投料 %d 组逐字段一致' % (len(py3), len(pyV)))

# ---- 幂等 ----
def h(p):
    return hashlib.sha256(open(p, 'rb').read()).hexdigest()[:16]
targets = ['自创蛊_材料向量表.json', '自创蛊_蛊虫原型库.json',
           '自创蛊_材料向量表.js', '自创蛊_蛊虫原型库.js',
           '合炼向量联动表.json', '合炼向量联动表.js',
           'docs/阶段3c_算法验算.txt', 'docs/阶段3c_冲突与疑问汇总表.md', 'docs/阶段3c_落地说明.md']
before = [h(os.path.join(ROOT, t)) for t in targets]
subprocess.check_call([sys.executable, os.path.join(ROOT, '建自创蛊赋值.py')], cwd=ROOT,
                      stdout=subprocess.DEVNULL)
after = [h(os.path.join(ROOT, t)) for t in targets]
assert before == after, '生成器不幂等'
print('OK  生成器连跑两次 %d 份产物字节一致' % len(targets))
print('ALL_OK  阶段3c-3 校验通过')
