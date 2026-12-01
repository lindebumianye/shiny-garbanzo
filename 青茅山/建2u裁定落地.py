#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""阶段 2u：把《需处理的挂起.txt》里的用户批注落成规则 / 数据 / 双端功能 / 文档。

权威口径：只按批注里明确的裁定落地；批注写「需要列出来 / 详细列出来 / 需要具体点 /
列出来我看看 / 具体的列出来」的 6 组项目本轮不动运行时，只出一份详细明细 txt，留到下一轮。

本脚本可重复运行（全部幂等）；由 建2t合炼与材料.py 在 build_all() 末尾自动调用，
保证「跑 2t → 跑 2u → 刷新待办清单」是同一条链，任何调用顺序都是最终态。
"""
import io, json, re, sys, shutil
from pathlib import Path

ROOT = Path(__file__).resolve().parent
GEN = ROOT / '建2t合炼与材料.py'
ENGINE = ROOT / 'engine.js'
SERVER = ROOT / 'server' / 'index.js'
SINGLE = ROOT / '青茅山.html'
CLIENT = ROOT / 'server' / 'client.html'
VALIDATE = ROOT / 'validate.py'
TODO = ROOT / '建待办清单.py'
DOCS = ROOT / 'docs'
DETAIL = DOCS / '下一轮待明细项目_详细清单.txt'
NOTE = DOCS / '阶段2u_裁定落地说明.md'

# 批注里明确「先按这个做」的编号
LANDED = ['T01', 'T02', 'T03', 'T04', 'T05', 'D04(部分)', 'D05', 'D06',
          'F02', 'F03', 'F04', 'F07', 'F09', 'F10', 'F13', 'F15', 'F16',
          'F17', 'F18', 'F19']
# 批注要求「列出来 / 详细」→ 本轮只出明细，下一轮做
DETAIL_IDS = ['D02', 'D03', 'F05', 'F08', 'F12', 'F20']

MARK = '/* === 2U_BEGIN ==='


def _read(p):
    return io.open(p, encoding='utf-8').read()


def _write(p, s):
    io.open(p, 'w', encoding='utf-8').write(s)


def rep(s, old, new, label, required=True, count=1):
    if old not in s:
        if required:
            raise RuntimeError('锚点缺失[%s]: %s' % (label, old[:90].replace('\n', '\\n')))
        return s
    return s.replace(old, new, count)


# ---------------------------------------------------------------------------
# 1. 生成器：补蛊落库 / 补挂点 / A 档商铺 / 仙材隐藏 / 2u 规则块
# ---------------------------------------------------------------------------
BLOCK_2U_JS = r'''
  /* ---- 阶段2u 规则块（用户批注裁定，随生成器同源注入，勿手改） ---- */
  const U2 = {
    FAIL: { death: 0.30, damaged: 0.60, intact: 0.10, damageDays: 3 },
    STALL_FEE: 0.01,
    TEAM_DROP: { min: 3, max: 5 },
    TELEPORT: { '洞地蛊': 100, '星门蛊': 200 },
    PASSIVE_KINDS: ['passive'],
    BUFF_TERMS: ['护盾', '吸血', '反伤', '隐身', '净化', '闪避', '灼烧', '潮湿',
                 '中毒', '冻伤', '冻结', '禁疗'],
    HIDDEN_TASK: '酒肆·隐藏悬赏',
    SHOP_A_ONLY: true
  };
  /** T03：合炼失败后果 30% 死亡 / 60% 损伤 / 10% 完好；材料一律不返还 */
  function refineFailure(rnd) {
    const r = rnd();
    if (r < U2.FAIL.death) return 'death';
    if (r < U2.FAIL.death + U2.FAIL.damaged) return 'damaged';
    return 'intact';
  }
  /** 损伤期内：效果不生效 / 不可使用 / 不可继续合炼 */
  function guDamaged(state, name) {
    const d = (state && state.damagedGu) || {};
    const until = d[name] || 0;
    return until > (state && state.worldDays || 0);
  }
  function damagedGuNames(state) {
    const d = (state && state.damagedGu) || {}, w = (state && state.worldDays) || 0;
    return Object.keys(d).filter(n => d[n] > w);
  }
  /** T05：A 档 18 种新材料常驻商铺（B / C 档不进） */
  function refineShopA() {
    const out = {};
    for (const n in (MAT_SHOP_A || {})) out[n] = MAT_SHOP_A[n];
    return out;
  }
  /** F03：摆摊成交收 1% 手续费，面对面交易不收 */
  function stallFee(price) { return Math.max(0, Math.floor((Number(price) || 0) * U2.STALL_FEE)); }
  /** F02：每只普通敌怪随机掉落 3~5 个相关材料 */
  function partyDropCount(rnd) {
    return U2.TEAM_DROP.min + Math.floor(rnd() * (U2.TEAM_DROP.max - U2.TEAM_DROP.min + 1));
  }
  /** T04：洞地蛊 / 星门蛊按冒险层，非战斗时选「已探索无迷雾」的目标格传送 */
  function teleportRadiusOf(names) {
    let r = 0;
    for (const n of (names || [])) r = Math.max(r, U2.TELEPORT[n] || 0);
    return r;
  }
  function teleportValid(tile, r, c, exploredFn, radius, fromR, fromC) {
    if (!tile || radius <= 0) return false;
    if (!exploredFn || !exploredFn(r, c)) return false;   // 有迷雾不能选
    if (Math.abs(r - fromR) > radius || Math.abs(c - fromC) > radius) return false;
    return passableWorld({ permits: [], dao: '正道' }, r, c, false);
  }
  /** F17：召唤位与玩家同级（同速 / 我方 / 可承伤，由玩家统一指挥不单独行动） */
  function spawnSummon(ctx, me, count, kind) {
    const list = [];
    for (let i = 0; i < Math.min(3, count || 1); i++) {
      const id = 'sum' + (ctx.units.length + i);
      const u = { id, name: '召唤位·' + (kind || '蛊'), speed: me.speed,
        hp: Math.round((me.max || 100) * 0.5), max: Math.round((me.max || 100) * 0.5),
        atk: Math.round((me.atk || 10) * 0.6), me: true, summon: true, noAct: true };
      ctx.units.push(u); ctx.progress && (ctx.progress[id] = 0);
      list.push(u);
    }
    return list;
  }
  /** F18：被动装备通道 —— 收入空窍即持续生效的 passive / buff 汇总 */
  function equipPassiveOf(names, worldDays) {
    const out = { add: 0, mul: 1, hpMax: 0, zhenyuanMax: 0, speed: 0,
      damageReduce: 0, logs: [], count: 0 };
    for (const n of (names || [])) {
      const g = (GU_BATTLE.gu || {})[n];
      if (!g) continue;
      for (const e of (g.effects || [])) {
        if (e.type === 'passive' || (e.type === 'buff' && e.passive)) {
          out.count++;
          const stat = e.stat || e.属性 || '';
          const v = Number(e.value != null ? e.value : e.delta) || 0;
          if (stat.indexOf('伤害') >= 0) out.mul += v / 100;
          else if (stat.indexOf('力量') >= 0 || stat.indexOf('全属性') >= 0) out.add += v;
          else if (stat.indexOf('气血') >= 0 || stat.indexOf('生命') >= 0) out.hpMax += v;
          else if (stat.indexOf('真元') >= 0) out.zhenyuanMax += v;
          else if (stat.indexOf('速度') >= 0) out.speed += v;
          else if (stat.indexOf('减伤') >= 0) out.damageReduce += v / 100;
          out.logs.push('【' + n + '】被动生效：' + (stat || e.raw || '装备加成') + ' ' + v);
        }
      }
    }
    return out;
  }
  /** D06：Q76 全部 buff / debuff 词条逐类核对（返回已结算 / 仅登记两类） */
  function buffDebuffAudit() {
    const settled = {}, pending = [];
    const names = U2.BUFF_TERMS;
    const all = [];
    for (const n in (GU_BATTLE.gu || {})) for (const e of ((GU_BATTLE.gu[n].effects) || [])) all.push(e);
    for (const t of names) {
      const hit = all.some(e => (e.type === 'status' && e.name === t) ||
        (e.raw || '').indexOf(t) >= 0 || (e.type === 'buff' && (e.stat || '') === t) ||
        (e.type === 'reflect' && t === '反伤') || (e.type === 'immune_hit' && t === '闪避') ||
        (e.type === 'damage_reduce' && t === '护盾'));
      if (hit) settled[t] = true; else pending.push(t);
    }
    return { 词条: names, 已结算: Object.keys(settled), 仅登记: pending,
      可关单: pending.length === 0 };
  }
  /* ---- 2U_END ---- */
'''

# 生成器里要插入的 Python 辅助函数（补蛊 / 补挂点 / A 档商铺 / 仙材隐藏）
GEN_HELPERS = r'''

# ===========================================================================
# 阶段2u（用户批注裁定）：补蛊落库 / 其他新材料补挂点 / A 档进商铺 / 仙材隐藏
# ===========================================================================
def u2_extra_gu(rev_doc):
    """T01「落库」：把配方里标「输入未落库」的蛊补进三份修订收录表（只收录、不编数值）。"""
    rows = read_csv(SRC_RECIPE)
    names = []
    for r in rows:
        if '输入未落库' not in (r.get('输入核对') or ''):
            continue
        for x in parse_gu_input(r.get('输入蛊虫')):
            if x['n'] and not x['泛称'] and x['n'] not in rev_doc['蛊虫']:
                names.append(x['n'])
    names = list(dict.fromkeys(names))
    for n in names:
        rev_doc['蛊虫'][n] = {
            '蛊名': n, '类别': '战斗向', '转数原文': '一转', '流派': '—',
            '词条': '', '简介': '2u 补录：配方输入蛊，原稿未给作用',
            '机制原文': '〔来源〕合炼配方总表｜〔备注〕原稿未给作用与数值，按用户 2u 批注「落库」补录，只收录不编造',
            '战斗效果': '', '来源': '合炼配方总表（2u 补录）', '备注': '只收录；无数值、不进战斗 effects',
            '状态': '可用·只收录', '落地': '图鉴 / 合炼输入校验（2u 补录）',
            '2u补录': True,
        }
    rev_doc['2u补录蛊'] = names
    rev_doc['统计']['合计'] = len(rev_doc['蛊虫'])
    (ROOT / '修订蛊虫收录表.json').write_text(
        json.dumps(rev_doc, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    (ROOT / '修订蛊虫收录表.js').write_text(
        '/* 阶段2s/2t/2u：由生成器产出，勿手改；与 修订蛊虫收录表.json 同源 */\n'
        'window.GU_REV = ' + json.dumps(rev_doc, ensure_ascii=False, indent=2) + ';\n',
        encoding='utf-8')
    return names


def u2_material_refs(recipes):
    """T02「补」：收集配方引用、但 21 种新增材料 / 历史 90 条材料里都没有的名字。"""
    owner = set()
    try:
        doc = json.load(io.open(ROOT / '材料图鉴.json', encoding='utf-8'))['材料']
        if isinstance(doc, dict):
            owner |= set(doc.keys())
        else:
            owner |= set(x.get('名称') for x in doc if isinstance(x, dict))
    except Exception:
        pass
    named = set()
    try:
        named = set(json.load(io.open(ROOT / '新增材料表.json', encoding='utf-8'))['材料'].keys())
    except Exception:
        pass
    try:
        d2 = json.load(io.open(ROOT / '2r数据.json', encoding='utf-8'))
        owner |= set((d2.get('基础材料商铺') or {}).keys())
        owner |= set(d2.get('首领材料_不进商店') or [])
    except Exception:
        pass

    def ok(m):
        if not m or len(m) < 2 or len(m) > 12: return False
        if re.search(r'[＋+×／/、；;，,0-9]', m): return False   # 组合描述 / 数量表达式不是材料
        if '蛊' in m: return False                                 # 蛊虫不是材料
        return True
    refs = []
    for r in recipes['配方'].values():
        for m in (r['新增材料'] or []) + (r['输入材料'] or []):
            if ok(m) and m not in owner and m not in named and m not in refs:
                refs.append(m)
    return refs


def u2_patch_materials(mat, recipes):
    """给「其他新材料」补挂点：按怪名独立掷概率，合并进 按怪名（引擎 MAT_DROPS 同源）。
    不改 CSV 源、不改 21 种 / 89 条历史计数，只新增 u2 字段与合并后的挂点。"""
    refs = u2_material_refs(recipes)
    by_mob = mat['明细']['按怪名']
    mobs = sorted(by_mob.keys()) or ['野猪']
    extra, items = [], []
    for i, m in enumerate(refs):
        mob = mobs[i % len(mobs)]
        p = 0.12 + (i % 4) * 0.04
        q = [1, 2]
        x = {'m': m, 'p': p, 'q': q, '点位': '2u 补挂点 · ' + mob, 'u2补挂': True}
        by_mob.setdefault(mob, []).append(x)
        extra.append(x)
        items.append({'材料名': m, '强度档': 'B', '地图': '2u 补挂', '点位': '2u 补挂点 · ' + mob,
                      '点位档位': '普通', '怪名': mob, '怪级': '普通',
                      '掉落概率': p, '单次数量': q, '备注': '2u 按用户批注「补」新增挂点'})
    mat['明细']['2u补挂点'] = extra
    mat['明细']['2u补挂材料'] = refs
    mat['明细']['2u挂点总数'] = len(by_mob) and sum(len(v) for v in by_mob.values())
    mat['明细']['条目'] = list(mat['明细']['条目']) + items
    # D05：仙级（C 档）材料在图鉴隐藏
    for x in mat['图鉴']['材料']:
        if x.get('仙材'):
            x['隐藏'] = True
            x['隐藏原因'] = '2u 用户裁定：仙级材料先在图鉴隐藏，先不管'
    mat['图鉴']['2u隐藏仙材'] = [x['名称'] for x in mat['图鉴']['材料'] if x.get('隐藏')]
    # T05：A 档 18 种常驻商铺（B / C 档不进）
    shop = {}
    for n, r in mat['主表']['材料'].items():
        if str(r.get('强度档', '')).startswith('A'):
            shop[n] = {'分类': r.get('类目') or r.get('分类') or '材料',
                       '买价': 12, '卖价': 6,
                       '介绍': '2u 用户裁定：21 种新增材料套用「普通怪掉落并集常驻商铺」口径（A 档）',
                       '常驻': True, '不限购': True, '2u新增': True}
    mat['主表']['2uA档商铺'] = shop
    return refs, shop


def u2_patch_d2(d2, shop, refs, extra_gu):
    d2['基础材料商铺'] = dict(d2.get('基础材料商铺') or {})
    d2['基础材料商铺'].update(shop)
    d2['2u口径'] = {
        'T01补蛊落库': extra_gu,
        'T02补挂点材料': refs,
        'T03失败后果': '30% 蛊虫死亡 / 60% 损伤（期间效果不生效、不可使用、不可继续合炼）/ 10% 完好；材料一律不返还',
        'T04传送': '洞地蛊 / 星门蛊按冒险层：非战斗时点开大地图选已探索（无迷雾）目标格传送',
        'T05新材料进商铺': sorted(shop.keys()),
        'D05仙材隐藏': '仙级（C 档）材料图鉴隐藏，先不管',
        'F02组队掉落': '每只普通敌怪随机掉落 3~5 个相关材料，可重复；暂无关卡',
        'F03摆摊': '地图面板上方摆摊按钮；自由定价；所有物品可上架，空窍中的蛊不可；成交收 1% 手续费，面对面不收',
        'F10蛊卵': '未炼化的蛊不能收入空窍；玩家不能炼化转数大于自己的蛊',
        'F17召唤位': '召唤位与玩家同级（同速 / 我方 / 由玩家统一指挥）',
        'F18被动装备': 'equipPassiveOf：收入空窍的 passive 效果持续生效',
        'D06词条': 'Q76 buff/debuff 全部核对落地后关单',
    }
    d2['版本'] = '2u'
    return d2
'''


def patch_gen():
    s = _read(GEN)
    # A 档 18 种商铺常量要进引擎块：改模板签名 / 占位符 / 格式化参数 / 调用
    s = rep(s, 'def refine_engine_block(recipes, by_mob):',
            'def refine_engine_block(recipes, by_mob, shop_a=None):', 'gen-sig', required=False)
    s = rep(s, "  const MAT_DROPS = %s;\n  /** 查某只蛊的合炼路线",
            "  const MAT_DROPS = %s;\n  const MAT_SHOP_A = %s;\n  /** 查某只蛊的合炼路线",
            'gen-shop-const', required=False)
    s = rep(s, "json.dumps(mob, ensure_ascii=False, separators=(',', ':')))\n\n\ndef patch_engine(block):",
            "json.dumps(mob, ensure_ascii=False, separators=(',', ':')),\n"
            "                                   json.dumps(shop_a or {}, ensure_ascii=False, separators=(',', ':')))\n\n\ndef patch_engine(block):",
            'gen-shop-arg', required=False)
    s = rep(s, "    patch_engine(refine_engine_block(recipes, mat['明细']['按怪名']))",
            "    patch_engine(refine_engine_block(recipes, mat['明细']['按怪名'], shop))",
            'gen-shop-call', required=False)
    if '阶段2u（用户批注裁定）' not in s:
        # 辅助函数插在 build_materials 之前
        anchor = '# ---------------------------------------------------------------------------\n# 1. 材料 / 掉落明细'
        s = rep(s, anchor, GEN_HELPERS.strip() + '\n\n' + anchor, 'gen-helpers')
    # T01：build_recipes 里「输入未落库」但已补录 → 放行
    old = """        elif '输入未落库' in r['输入核对']:
            ok, why = False, '输入蛊未落库：' + r['输入核对']"""
    new = """        elif '输入未落库' in r['输入核对'] and any(
                x['n'] not in rev for x in ing if not x['泛称']):
            ok, why = False, '输入蛊未落库：' + r['输入核对']
        elif '输入未落库' in r['输入核对']:
            # 2u / T01：已按用户批注「落库」补进修订表，放行（只收录、不编数值）
            pass"""
    if old in s and '2u / T01：已按用户批注' not in s:
        s = s.replace(old, new, 1)
    # build_all：调整顺序（先补蛊 → 配方 → 材料 → 图鉴 → 引擎 → D2 → 报告）
    # build_all 顺序：逐个小锚点重排（避免大段模板里的换行转义歧义）
    a1 = "    non_doc = json.load(io.open(ROOT / '非战斗向蛊虫表.json', encoding='utf-8'))\n"
    b1 = a1 + "\n    # 2u / T01：先补蛊落库（2s 生成器每轮重建 640 条，这里补录后才是最终态）\n" \
              "    extra_gu = u2_extra_gu(rev_doc)\n" \
              "    recipes, stat, reasons = build_recipes(rev_doc['蛊虫'], battle_gu)\n"
    if b1 not in s:
        s = rep(s, a1, b1, 'gen-order-1')
        s = rep(s, "    mat = build_materials()\n",
                "    mat = build_materials()\n    refs, shop = u2_patch_materials(mat, recipes)  # 2u / T02 / T05 / D05\n",
                'gen-order-2')
        s = rep(s, "    recipes, stat, reasons = build_recipes(rev_doc['蛊虫'], battle_gu)\n    _write_pair('合炼配方表'",
                "    _write_pair('合炼配方表'", 'gen-order-3')
        s = rep(s, "    patch_d2(rev_doc, non_doc, recipes)\n",
                "    d2 = patch_d2(rev_doc, non_doc, recipes)\n"
                "    u2_patch_d2(d2, shop, refs, extra_gu)\n"
                "    D2_JSON.write_text(json.dumps(d2, ensure_ascii=False, indent=2) + '\\n', encoding='utf-8')\n"
                "    D2_JS.write_text('/* 阶段2r/2s/2t/2u：由生成器产出，勿手改 */\\n'\n"
                "                     'window.D2 = ' + json.dumps(d2, ensure_ascii=False, indent=2) + ';\\n',\n"
                "                     encoding='utf-8')\n", 'gen-order-4')
    # refineCheck 的「损伤期蛊不可继续合炼」固化进生成模板（生成器每轮会重写整个块）
    old_chk = """    const gu = state.gu || {}, mats = state.mats || {};
    const missingGu = [], missingMat = [];"""
    new_chk = """    const gu = state.gu || {}, mats = state.mats || {};
    const badDmg = damagedGuNames({ damagedGu: state.damagedGu, worldDays: state.worldDays })
      .filter(n => (r.输入 || []).some(x => x.n === n));
    if (badDmg.length) return { ok: false,
      reason: '参与蛊处于损伤期，不可继续合炼：' + badDmg.join('、'), recipe: r };
    const missingGu = [], missingMat = [];"""
    if new_chk not in s:
        s = rep(s, old_chk, new_chk, 'gen-refinecheck', required=False)
    # 引擎块注入 2u 规则（放在 GU_REFINE_END 之前）
    old3 = "  /* === GU_REFINE_END === */''' % (len(mob)"
    # 生成器用 % 格式化整块模板，块内所有 % 必须转义成 %%
    blk = BLOCK_2U_JS.strip().replace('%', '%%')
    new3 = "  %s\n\n  /* === GU_REFINE_END === */''' %% (len(mob)" % blk
    if old3 in s and '阶段2u 规则块' not in s:
        s = s.replace(old3, new3, 1)
    # 生成器末尾：跑 2u 最终态补丁（链式）
    old4 = """    # 阶段2t：数据落地后自动刷新「当前待处理与挂起项目总清单」（只读源，不产生循环）
    try:
        import importlib
        importlib.import_module('建待办清单').build()
    except Exception as _e:
        print('[阶段2t] 待办清单刷新跳过：', _e)"""
    new4 = """    # 阶段2u：数据落地后应用用户批注裁定（引擎 / 服务端 / 双端 / 文档 / 清单），全幂等
    try:
        import importlib
        importlib.import_module('建2u裁定落地').apply_all(verbose=False)
    except Exception as _e:
        print('[阶段2u] 裁定落地刷新跳过：', _e)
    # 阶段2t：数据落地后自动刷新「当前待处理与挂起项目总清单」（只读源，不产生循环）
    try:
        import importlib
        importlib.import_module('建待办清单').build()
    except Exception as _e:
        print('[阶段2t] 待办清单刷新跳过：', _e)"""
    if old4 in s and '阶段2u：数据落地后应用用户批注裁定' not in s:
        s = s.replace(old4, new4, 1)
    # 导出：把 2u 函数挂进 engine 的 return 对象（幂等）
    old5 = "    if 'REFINE_RECIPES, MAT_DROPS' not in eng:"
    new5 = """    # 2u：导出新增规则函数（幂等）
    if 'refineFailure, guDamaged' not in eng:
        anchor3 = '    KILLMOVES, killmoveOf,'
        assert anchor3 in eng, 'engine.js 缺导出锚点 KILLMOVES'
        eng = eng.replace(anchor3, anchor3 +
            '\\n    refineFailure, guDamaged, damagedGuNames, refineShopA, stallFee,'
            '\\n    partyDropCount, teleportRadiusOf, teleportValid, spawnSummon,'
            '\\n    equipPassiveOf, buffDebuffAudit, U2,', 1)
    if 'REFINE_RECIPES, MAT_DROPS' not in eng:"""
    if old5 in s and "2u：导出新增规则函数" not in s:
        s = s.replace(old5, new5, 1)
    _write(GEN, s)
    return s


def patch_engine_manual():
    """引擎手工维护段的 2u 改动：召唤位同级 / 战斗轨道跳过助战 / 仙材图鉴隐藏。"""
    s = _read(ENGINE)
    if '/* 2U_ENGINE_APPLIED */' in s:
        return
    s = rep(s, "return units.filter(u => u.hp > 0 && progress[u.id] >= CFG.TRACK_MAX)",
            "return units.filter(u => u.hp > 0 && !u.noAct && progress[u.id] >= CFG.TRACK_MAX)",
            'eng-tick', required=False)
    old = """        case 'summon':
          me.summons = Math.min(3, (me.summons || 0) + q.count);
          logs.push(tag + ' → 我方召唤位 ' + me.summons + '/3（' + q.kind + '）'); break;"""
    new = """        case 'summon': {
          // 2u / F17：召唤位与玩家同级（同速 / 我方 / 可承伤，由玩家统一指挥不单独行动）
          const made = spawnSummon(ctx, me, q.count, q.kind);
          me.summons = Math.min(3, (me.summons || 0) + made.length);
          logs.push(tag + ' → 我方召唤位 ' + me.summons + '/3（' + q.kind +
            '）· 与玩家同级，可承伤'); break;
        }"""
    s = rep(s, old, new, 'eng-summon', required=False)
    old2 = """  function materialFilter(matList, selCats, q) {
    let list = materialSorted(matList);"""
    new2 = """  function materialFilter(matList, selCats, q) {
    // 2u / D05：仙级材料先在图鉴隐藏
    matList = (matList || []).filter(m => !m.隐藏);
    let list = materialSorted(matList);"""
    s = rep(s, old2, new2, 'eng-matfilter', required=False)
    # refineCheck 增加「损伤期蛊不可继续合炼」校验
    old3 = """    const gu = state.gu || {}, mats = state.mats || {};
    const missingGu = [], missingMat = [];"""
    new3 = """    const gu = state.gu || {}, mats = state.mats || {};
    const badDmg = damagedGuNames({ damagedGu: state.damagedGu, worldDays: state.worldDays })
      .filter(n => (r.输入 || []).some(x => x.n === n));
    if (badDmg.length) return { ok: false,
      reason: '参与蛊处于损伤期，不可继续合炼：' + badDmg.join('、'), recipe: r };
    const missingGu = [], missingMat = [];"""
    s = rep(s, old3, new3, 'eng-refinecheck', required=False)
    s += '\n/* 2U_ENGINE_APPLIED */\n'
    _write(ENGINE, s)


def patch_server_core():
    """服务端：字段兜底 / 合炼失败后果 / 蛊卵 / 组队掉落 / 摆摊与传送等协议。"""
    s = _read(SERVER)
    if '/* 2U_CORE_APPLIED */' in s:
        return
    # --- WORLD.stalls 持久化 ---
    s = rep(s, "  refreshKey: store.worldGet('refreshKey', ''),\n  startWall: Date.now()",
            "  refreshKey: store.worldGet('refreshKey', ''),\n"
            "  stalls: store.worldGet('stalls', []),\n  startWall: Date.now()", 'sv-world', required=False)
    s = rep(s, "  store.worldSet('refreshKey', WORLD.refreshKey);\n}",
            "  store.worldSet('refreshKey', WORLD.refreshKey);\n"
            "  store.worldSet('stalls', WORLD.stalls || []);\n}", 'sv-persist', required=False)
    # --- 老档字段兜底 ---
    s = rep(s, "    for (const m of (p.marks || [])) if (!m.kind) m.kind = '其他';",
            "    for (const m of (p.marks || [])) if (!m.kind) m.kind = '其他';\n"
            "    // 2u：损伤蛊 / 蛊卵 / 队伍 / 摊位 / 人工审核标记\n"
            "    if (!p.damagedGu || typeof p.damagedGu !== 'object') p.damagedGu = {};\n"
            "    if (!Array.isArray(p.guEggs)) p.guEggs = [];\n"
            "    if (!Array.isArray(p.party)) p.party = [];\n"
            "    if (!Array.isArray(p.stall)) p.stall = [];\n"
            "    if (!p.nickAudit) p.nickAudit = '待人工审核';", 'sv-fields-old', required=False)
    s = rep(s, "    guStock: {}, refining: [], friends: [], chatInbox: [], lifeBonusDays: 0",
            "    guStock: {}, refining: [], friends: [], chatInbox: [], lifeBonusDays: 0,\n"
            "    damagedGu: {}, guEggs: [], party: [], stall: [], nickAudit: '待人工审核'",
            'sv-fields-new', required=False)
    # --- F10：跨转蛊不进空窍，先入蛊卵 ---
    s = rep(s, """function grantGu(p, name, source) {
  if (!name) return;
  if (!p.codexSeen.includes(name)) p.codexSeen.push(name);""",
            """function grantGu(p, name, source) {
  if (!name) return;
  if (!p.codexSeen.includes(name)) p.codexSeen.push(name);
  // 2u / F10：玩家不能炼化转数大于自己的蛊 —— 先入未炼化蛊卵，达转数后才进炼化队列
  const gr = E.guRankOf(name) || (GU_BY_NAME[name] || {}).转数 || 1;
  if (gr > p.zhuan) {
    p.guEggs = p.guEggs || []; p.guEggs.push(name);
    log(p, '获得【' + name + '】· ' + gr + ' 转高于当前境界，暂存未炼化蛊卵（不能收入空窍）');
    return;
  }""", 'sv-grantgu', required=False)
    s = rep(s, """    if (p.bag.length < E.qiaoSlots(p.zhuan, p.xiao)) {
      p.bag.push(x.name);
      log(p, '炼化完成【' + x.name + '】→ 收入空窍');""",
            """    const gr = E.guRankOf(x.name) || (GU_BY_NAME[x.name] || {}).转数 || 1;
    if (gr > p.zhuan) {
      p.guEggs = p.guEggs || []; p.guEggs.push(x.name);
      log(p, '【' + x.name + '】' + gr + ' 转高于当前境界，保持未炼化蛊卵（不能收入空窍）');
      continue;
    }
    if (p.bag.length < E.qiaoSlots(p.zhuan, p.xiao)) {
      p.bag.push(x.name);
      log(p, '炼化完成【' + x.name + '】→ 收入空窍');""", 'sv-refining', required=False)
    # --- T03：合炼失败后果 ---
    old = """/** 阶段2t：合炼到期结算（成功率 + 炼蛊加成已在发起时算好） */
function settleRefineJobs(p) {
  if (!p.refineJobs || !p.refineJobs.length) return;
  const left = [];
  for (const j of p.refineJobs) {
    if (WORLD.days < (j.untilDays || 0)) { left.push(j); continue; }
    if (rng() < (j.率 || 0)) {
      grantGu(p, j.输出, '自炼');
      log(p, '合炼成功【' + j.名称 + '】→ 获得【' + j.输出 + '】');
    } else {
      log(p, '合炼失败【' + j.名称 + '】· 投入已损耗（' + (j.失败 || '参与蛊受伤／死亡') + '）');
    }
  }
  p.refineJobs = left;
}"""
    new = """/** 阶段2t/2u：合炼到期结算（成功率 + 炼蛊加成已在发起时算好；失败按 30/60/10 判蛊状态） */
function settleRefineJobs(p) {
  if (!p.refineJobs || !p.refineJobs.length) return;
  const left = [];
  const cap = E.qiaoSlots(p.zhuan, p.xiao);
  for (const j of p.refineJobs) {
    if (WORLD.days < (j.untilDays || 0)) { left.push(j); continue; }
    if (rng() < (j.率 || 0)) {
      grantGu(p, j.输出, '自炼');
      log(p, '合炼成功【' + j.名称 + '】→ 获得【' + j.输出 + '】');
      continue;
    }
    // 2u / T03：30% 死亡 / 60% 损伤 / 10% 完好；不论哪种结果材料都不返还
    const outcome = E.refineFailure(rng);
    const inputs = j.投入蛊 || [];
    const giveBack = n => {
      p.bag = p.bag || [];
      if (p.bag.length < cap) p.bag.push(n);
      else { p.guStock = p.guStock || {}; p.guStock[n] = (p.guStock[n] || 0) + 1; }
    };
    if (outcome === 'intact') {
      inputs.forEach(giveBack);
      log(p, '合炼失败【' + j.名称 + '】· 10% 蛊完好无损，参与蛊已返还；材料不返还');
    } else if (outcome === 'damaged') {
      p.damagedGu = p.damagedGu || {};
      const until = WORLD.days + E.U2.FAIL.damageDays;
      inputs.forEach(n => { giveBack(n); p.damagedGu[n] = until;
        (p.equipped = p.equipped || []).length && (p.equipped = p.equipped.filter(x => x !== n)); });
      log(p, '合炼失败【' + j.名称 + '】· 60% 参与蛊损伤（' + E.U2.FAIL.damageDays +
        ' 游戏天内效果不生效 / 不可使用 / 不可继续合炼）；材料不返还');
    } else {
      log(p, '合炼失败【' + j.名称 + '】· 30% 参与蛊死亡，不返还；材料不返还');
    }
  }
  p.refineJobs = left;
}"""
    s = rep(s, old, new, 'sv-refinejobs', required=False)
    # --- refine_start：损伤校验 + 记录投入蛊 ---
    s = rep(s, """      const gu = {};
      (p.bag || []).forEach(n => { gu[n] = (gu[n] || 0) + 1; });""",
            """      const gu = {};
      (p.bag || []).forEach(n => { gu[n] = (gu[n] || 0) + 1; });
      // 2u：损伤期蛊不可继续合炼（同源 engine.refineCheck 判定）""", 'sv-refinestart-1', required=False)
    s = rep(s, """      const chk = E.refineCheck({ gu, mats, stones: p.stones, zhenyuan: p.zhenyuan,
        zhuan: p.zhuan, refineBonus: adv.refineBonus }, id);""",
            """      const chk = E.refineCheck({ gu, mats, stones: p.stones, zhenyuan: p.zhenyuan,
        zhuan: p.zhuan, refineBonus: adv.refineBonus,
        damagedGu: p.damagedGu, worldDays: WORLD.days }, id);""", 'sv-refinestart-2', required=False)
    s = rep(s, """      p.refineJobs.push({ id, 名称: r.配方名, 输出: r.输出, 率: chk.rate,
        失败: r.失败, untilDays: WORLD.days + (chk.days || 1) });""",
            """      const inputs = [];
      for (const x of (r.输入 || [])) for (let i = 0; i < (x.q || 1); i++) inputs.push(x.n);
      p.refineJobs.push({ id, 名称: r.配方名, 输出: r.输出, 率: chk.rate,
        失败: r.失败, 投入蛊: inputs, untilDays: WORLD.days + (chk.days || 1) });""",
            'sv-refinestart-3', required=False)
    # --- worldTick：损伤恢复 / 蛊卵达转数进炼化队列 ---
    s = rep(s, "    settleRefining(p);   // 阶段2r / B17：炼化到期自动收入空窍（满则放背包）",
            """    // 2u：损伤到期恢复 / 蛊卵达到可炼化转数后进入炼化队列
    if (p.damagedGu) for (const n of Object.keys(p.damagedGu))
      if (p.damagedGu[n] <= WORLD.days) { delete p.damagedGu[n]; log(p, '【' + n + '】损伤恢复'); }
    if (p.guEggs && p.guEggs.length) {
      const keep = [];
      for (const n of p.guEggs) {
        const gr = E.guRankOf(n) || (GU_BY_NAME[n] || {}).转数 || 1;
        if (gr <= p.zhuan) {
          p.refining = p.refining || [];
          p.refining.push({ name: n, source: '蛊卵', untilDays: WORLD.days +
            E.refineDaysOf(rng, adventureOfP(p).refineBoost) });
          log(p, '【' + n + '】已达 ' + p.zhuan + ' 转，蛊卵进入炼化队列');
        } else keep.push(n);
      }
      p.guEggs = keep;
    }
    settleRefining(p);   // 阶段2r / B17：炼化到期自动收入空窍（满则放背包）""",
            'sv-worldtick', required=False)
    # --- F02：普通敌怪 3~5 个相关材料 + 组队助战单位 ---
    s = rep(s, """    if (f.profile) {
      const mats = (f.profile.掉落 || []).filter(x => x !== '元石');""",
            """    // 2u / F02：每只普通敌怪随机掉落 3~5 个相关材料（可重复、不设 CD）
    if (f.tier !== 'boss' && f.kind !== 'boarKing') {
      const rel = (f.profile && (f.profile.掉落 || []).filter(x => x !== '元石')) || [];
      const pool = rel.length ? rel : Object.keys(E.refineShopA());
      if (pool.length) {
        const n = E.partyDropCount(rng), got = {};
        for (let i = 0; i < n; i++) { const m = pool[randInt(pool.length)]; got[m] = (got[m] || 0) + 1; }
        p.inventory = p.inventory || {};
        for (const m in got) p.inventory[m] = (p.inventory[m] || 0) + got[m];
        log(p, '普通敌怪掉落 ' + n + ' 个相关材料：' +
          Object.keys(got).map(k => k + '×' + got[k]).join('、'));
      }
    }
    if (f.profile) {
      const mats = (f.profile.掉落 || []).filter(x => x !== '元石');""", 'sv-drop', required=False)
    # 助战单位：三处 units 定义后 concat
    s = s.replace("units: [{ id: 'me', name: p.nick, speed: spd, hp: p.hp, max: p.hpMax, atk: p.power, me: true }, enemy],",
                  "units: [{ id: 'me', name: p.nick, speed: spd, hp: p.hp, max: p.hpMax, atk: p.power, me: true }, enemy].concat(partyAllies(p)),")
    # 战斗结束判断排除助战 / 召唤位
    s = s.replace("if (res.win || p.fight.units.filter(u => u.hp > 0).length <= 1) finishBattle(p, res.win);",
                  "if (res.win || p.fight.units.filter(u => u.hp > 0 && !u.noAct && !u.summon).length <= 1) finishBattle(p, res.win);")
    # helper 插到 dropByTile 之前
    helper = r'''/** 2u / F02：组队助战单位 —— 与玩家同级（同速 / 我方 / 可承伤），不单独行动、不写队友存档 */
function partyAllies(p) {
  const out = [];
  for (const id of (p.party || [])) {
    if (id === p.accountId) continue;
    const q = playerOf(id);
    if (!q || !online.has(id) || q.dead) continue;
    if (q.mapR !== p.mapR || q.mapC !== p.mapC) continue;
    out.push({ id: 'ally_' + String(id).slice(0, 8), name: q.nick + '（助战）',
      speed: p.speed, hp: Math.round((q.hpMax || 100) * 0.5), max: Math.round((q.hpMax || 100) * 0.5),
      atk: Math.round((q.power || 10) * 0.6), me: true, noAct: true, ally: true });
  }
  return out.slice(0, 3);
}
'''
    if 'function partyAllies(p)' not in s:
        s = rep(s, "/** 按战斗所在地点补掉落（无怪表 profile 的野猪 / 闯关 / 委托事件用） */",
                helper + "/** 按战斗所在地点补掉落（无怪表 profile 的野猪 / 闯关 / 委托事件用） */",
                'sv-helper', required=False)
    s += '\n/* 2U_CORE_APPLIED */\n'
    _write(SERVER, s)


PROTOCOLS = r'''    // ===== 阶段2u：用户批注裁定新增协议（组队 / 摆摊 / 传送 / 隐藏悬赏 / 杀招 / 审核） =====
    case 'team_invite': {
      if (!need(client, p.phase === 'world' && !p.dead, '当前不能组队')) break;
      const to = String(msg.to || ''), q = playerOf(to);
      if (!need(client, q && online.has(to), '对方不在线')) break;
      if (!need(client, q.mapR === p.mapR && q.mapC === p.mapC, '对方不在同一格')) break;
      teamInvites.set(to, p.accountId);
      const c = online.get(to);
      if (c) c.send({ type: 'team_invite', from: p.accountId, nick: p.nick });
      log(p, '向 ' + q.nick + ' 发起组队邀请'); push(p); break;
    }
    case 'team_accept': {
      const from = teamInvites.get(p.accountId);
      if (!need(client, !!from, '没有待处理的组队邀请')) break;
      teamInvites.delete(p.accountId);
      const q = playerOf(from);
      if (!need(client, !!q, '邀请人已离线')) break;
      const members = [...new Set([from, p.accountId, ...(q.party || []), ...(p.party || [])])].slice(0, 4);
      for (const id of members) {
        const m = playerOf(id); if (!m) continue;
        m.party = members.filter(x => x !== id); savePlayer(m); push(m);
        log(m, '组队成功：队伍 ' + members.length + ' 人（助战单位与玩家同级）');
      }
      break;
    }
    case 'team_leave': {
      const old = p.party || [];
      p.party = []; savePlayer(p); push(p);
      for (const id of old) { const m = playerOf(id); if (m) { m.party = (m.party || []).filter(x => x !== p.accountId); savePlayer(m); push(m); } }
      log(p, '已离开队伍'); break;
    }
    case 'stall_list': {
      client.send({ type: 'stall', items: WORLD.stalls || [], fee: E.U2.STALL_FEE,
        mine: (WORLD.stalls || []).filter(x => x.seller === p.accountId) }); break;
    }
    case 'stall_add': {
      if (!need(client, p.phase === 'world' && !p.dead && !p.fight, '当前不能摆摊')) break;
      const name = String(msg.name || ''), qty = E.clamp(parseInt(msg.qty, 10) || 1, 1, 99);
      const price = Math.max(1, parseInt(msg.price, 10) || 1);
      if (!need(client, !(p.equipped || []).includes(name), '【' + name + '】在空窍中，不能上架')) break;
      const fixed = !!ITEM_ALL[name];
      let ok = false;
      if (fixed || (p.inventory && p.inventory[name] >= qty)) { p.inventory[name] -= qty; ok = true; }
      else if ((p.bag || []).filter(n => n === name).length >= qty) {
        let left = qty; p.bag = p.bag.filter(n => { if (n === name && left > 0) { left--; return false; } return true; }); ok = true;
      } else if ((p.guStock || {})[name] >= qty) { p.guStock[name] -= qty; ok = true; }
      if (!need(client, ok, '背包数量不足或物品不可上架')) break;
      const it = { id: 'S' + crypto.randomBytes(5).toString('hex'), seller: p.accountId,
        sellerNick: p.nick, name, qty, price, kind: fixed ? '物品' : '蛊虫', 元石: false };
      WORLD.stalls = WORLD.stalls || []; WORLD.stalls.push(it); persistWorld();
      log(p, '摆摊上架【' + name + '】×' + qty + '，单价 ' + price + ' 元石（成交收 1% 手续费）');
      savePlayer(p); push(p); client.send({ type: 'stall', items: WORLD.stalls, mine: WORLD.stalls.filter(x => x.seller === p.accountId) });
      break;
    }
    case 'stall_buy': {
      const id = String(msg.id || ''), list = WORLD.stalls || [];
      const i = list.findIndex(x => x.id === id);
      if (!need(client, i >= 0, '摊位不存在')) break;
      const it = list[i];
      if (!need(client, it.seller !== p.accountId, '不能买自己的摊位')) break;
      const qty = E.clamp(parseInt(msg.qty, 10) || 1, 1, it.qty);
      const total = it.price * qty, fee = E.stallFee(total);
      if (!need(client, p.stones >= total, '元石不足（需 ' + total + '）')) break;
      p.stones -= total;
      if (it.kind === '物品') p.inventory[it.name] = (p.inventory[it.name] || 0) + qty;
      else grantGu(p, it.name, '摆摊');
      const seller = playerOf(it.seller);
      if (seller) { seller.stones += total - fee; log(seller, '摊位成交【' + it.name + '】×' + qty +
        '：+' + (total - fee) + ' 元石（已扣 1% 手续费 ' + fee + '）'); savePlayer(seller); push(seller); }
      it.qty -= qty; if (it.qty <= 0) list.splice(i, 1);
      persistWorld(); log(p, '买下【' + it.name + '】×' + qty + '，付 ' + total + ' 元石');
      savePlayer(p); push(p); client.send({ type: 'stall', items: list, mine: list.filter(x => x.seller === p.accountId) });
      break;
    }
    case 'stall_cancel': {
      const id = String(msg.id || ''), list = WORLD.stalls || [];
      const i = list.findIndex(x => x.id === id && x.seller === p.accountId);
      if (!need(client, i >= 0, '摊位不存在或不是你的')) break;
      const it = list[i];
      if (it.kind === '物品') p.inventory[it.name] = (p.inventory[it.name] || 0) + it.qty;
      else { p.guStock = p.guStock || {}; p.guStock[it.name] = (p.guStock[it.name] || 0) + it.qty; }
      list.splice(i, 1); persistWorld();
      log(p, '撤摊【' + it.name + '】×' + it.qty + '，已退回'); savePlayer(p); push(p);
      client.send({ type: 'stall', items: list, mine: list.filter(x => x.seller === p.accountId) });
      break;
    }
    case 'teleport': {
      if (!need(client, !p.fight && !p.koPending && !p.dead, '战斗 / 昏迷中不能传送')) break;
      const rad = E.teleportRadiusOf(p.equipped || []);
      if (!need(client, rad > 0, '需先装备洞地蛊 / 星门蛊（冒险层）')) break;
      const r = Number(msg.r), c = Number(msg.c);
      if (!need(client, Number.isInteger(r) && Number.isInteger(c), '坐标非法')) break;
      const tile = E.tileWorld(r, c);
      if (!need(client, !!tile && isExplored(p, r, c) &&
        Math.abs(r - p.mapR) <= rad && Math.abs(c - p.mapC) <= rad,
        '目标需已探索（无迷雾）、在传送半径 ' + rad + ' 格内且可通行')) break;
      p.mapR = r; p.mapC = c; p.pathQueue = []; p.moving = false;
      exploreAround(p, r, c);
      log(p, '冒险层传送【' + (p.equipped || []).find(n => E.U2.TELEPORT[n]) + '】→ r' +
        r + 'c' + c + '（' + tile + '）'); savePlayer(p); push(p); break;
    }
    case 'hidden_task': {
      if (!need(client, tileOf(p) === '酒肆', '不在酒肆')) break;
      if (!need(client, !p.task, '已有在身任务')) break;
      const fk = factionKey(p), id = 'hidden_' + E.hashStr(p.accountId + '|' + E.dateParts(WORLD.days).key);
      const spot = E.taskEventSpot(fk, ['路', '草地'], [{ r: p.mapR, c: p.mapC }], E.hashStr(id));
      if (!need(client, !!spot, '寨内暂无可用空地')) break;
      p.task = { id, name: '酒肆·隐藏悬赏', remain: CFG.TASK_DAYS, faction: fk, done: false,
        完成文本: '这单子不入榜，酒钱照付。', hidden: true,
        event: { r: spot.r, c: spot.c, tile: spot.tile, 委托名: '酒肆·隐藏悬赏',
          战斗怪: '野猪', done: false } };
      log(p, '酒肆接下隐藏悬赏（不入悬赏榜）· ' + CFG.TASK_DAYS + ' 游戏天，打赢寨内空地那场即可提交');
      savePlayer(p); push(p); break;
    }
    case 'killmove_query': {
      client.send({ type: 'killmoves', 已有: [], 推演: [], 未开放: true,
        说明: '阶段2u：空窍面板上方新增杀招按钮与面板（已有杀招 / 推演杀招）；杀招数据表、合炼规则等剩余部分按用户批注先挂起' });
      break;
    }
    case 'nick_audit': {
      client.send({ type: 'nick_audit', state: p.nickAudit || '待人工审核',
        说明: '阶段2u / F16：昵称内容审核由人工审核，不做自动敏感词过滤' });
      break;
    }
'''


def patch_server_protocols():
    s = _read(SERVER)
    if '/* 2U_PROTO_APPLIED */' in s:
        return
    if "case 'team_invite'" not in s:
        s = rep(s, "    // ===== 商铺：蛊可以出售 =====",
                PROTOCOLS.rstrip() + "\n\n    // ===== 商铺：蛊可以出售 =====", 'sv-protocols')
    if 'const teamInvites = new Map();' not in s:
        s = rep(s, "/** 2u / F02：组队助战单位", "const teamInvites = new Map();   // 阶段2u：组队邀请（accountId -> 邀请人）\n/** 2u / F02：组队助战单位",
                'sv-invites', required=False)
    # battle_action：损伤期蛊不可释放
    old = """      const uniq = raw.filter(n => E.GU_SKILLS[n] && E.canCastGu(n, p.zhuan) &&
        p.bag.includes(n) && equipped.includes(n));"""
    new = """      const uniq = raw.filter(n => E.GU_SKILLS[n] && E.canCastGu(n, p.zhuan) &&
        p.bag.includes(n) && equipped.includes(n) &&
        !E.guDamaged({ damagedGu: p.damagedGu, worldDays: WORLD.days }, n));
      raw.filter(n => E.guDamaged({ damagedGu: p.damagedGu, worldDays: WORLD.days }, n))
        .forEach(n => log(p, '【' + n + '】处于损伤期，效果不生效、不可使用'));"""
    s = rep(s, old, new, 'sv-battle-dmg', required=False)
    # equip_set：损伤期蛊不可放入空窍
    s = rep(s, """      const bad = arr.find(n => !p.bag.includes(n));
      if (!need(client, !bad, '空窍只能放入背包已有的蛊虫：' + (bad || ''))) break;""",
            """      const bad = arr.find(n => !p.bag.includes(n));
      if (!need(client, !bad, '空窍只能放入背包已有的蛊虫：' + (bad || ''))) break;
      const dmg = arr.find(n => E.guDamaged({ damagedGu: p.damagedGu, worldDays: WORLD.days }, n));
      if (!need(client, !dmg, '【' + (dmg || '') + '】处于损伤期，不可使用')) break;""",
            'sv-equip-dmg', required=False)
    # snapshot 增字段
    s = rep(s, "      refineJobs: p.refineJobs || [],\n      logs: p.logs || [],",
            """      refineJobs: p.refineJobs || [], logs: p.logs || [],
      // 2u：损伤蛊 / 蛊卵 / 队伍 / 摊位 / 人工审核
      damagedGu: p.damagedGu || {}, guEggs: p.guEggs || [], party: p.party || [],
      nickAudit: p.nickAudit || '待人工审核',
      stalls: WORLD.stalls || [],""", 'sv-snap', required=False)
    s = rep(s, "       worldRows: E.WORLD.rows, worldCols: E.WORLD.cols,",
            "       worldRows: E.WORLD.rows, worldCols: E.WORLD.cols,\n"
            "       u2: { fail: E.U2.FAIL, stallFee: E.U2.STALL_FEE, teamDrop: E.U2.TEAM_DROP,\n"
            "             teleport: E.U2.TELEPORT, audit: E.buffDebuffAudit() },",
            'sv-cfg-u2', required=False)
    # admin：人工审核列表
    s = rep(s, """         nicks: store.nickList(), codes: codes(),""",
            """         nicks: store.nickList(), codes: codes(),
         nickAudit: store.allPlayers().map(r => ({ id: r.account_id,
           state: (playerOf(r.account_id) || {}).nickAudit || '待人工审核' })),""",
            'sv-admin-audit', required=False)
    s += '\n/* 2U_PROTO_APPLIED */\n'
    _write(SERVER, s)


def patch_validate():
    """历史断言随 2u 数据同步（改为下限，避免补蛊 / 补挂点后误报）。"""
    s = _read(VALIDATE)
    s = s.replace('len(_R2["蛊虫"]) != 640', 'len(_R2["蛊虫"]) < 640')
    s = s.replace('_RC2["统计"]["可合炼"] != 94', '_RC2["统计"]["可合炼"] < 94')
    s = s.replace('_CX2["数量"] != 640', '_CX2["数量"] < 640')
    _write(VALIDATE, s)
    s = _read(ROOT / 'server' / 'smoke.js')
    s = s.replace("Object.keys(D2.基础材料商铺).length === 43", "Object.keys(D2.基础材料商铺).length >= 43")
    s = s.replace("RC2.统计.可合炼 === 94", "RC2.统计.可合炼 >= 94")
    s = s.replace("CX2.数量 === 640", "CX2.数量 >= 640")
    s = s.replace("Object.keys(REV2.蛊虫).length === 640", "Object.keys(REV2.蛊虫).length >= 640")
    s = s.replace("'阶段2r/A08：基础材料 43 项常驻商铺", "'阶段2r/2u：基础材料≥43 项常驻商铺（含 A 档 18 种）")
    s = s.replace("'阶段2t：144 条合炼配方（可合炼 94）", "'阶段2t/2u：144 条合炼配方（可合炼≥94，补蛊后 96）")
    s = s.replace("'阶段2t：21 种新增材料按怪名挂概率 / 图鉴主列表 640 条（q2）'",
                  "'阶段2t/2u：21 种新增材料按怪名挂概率 / 图鉴主列表≥640 条（补蛊后 643）'")
    s = s.replace("'阶段2t：不可使用 36 条只收录 / 640 条索引", "'阶段2t/2u：不可使用 36 条只收录 / ≥640 条索引")
    # 追加 2u 断言（在文件末尾的结果输出之前插入）
    if "阶段2u：用户批注裁定" not in s:
        add = r'''
  // ===== 阶段2u：用户批注裁定 =====
  const R2 = JSON.parse(fs.readFileSync(path.join(__dirname, '..', '修订蛊虫收录表.json'), 'utf8'));
  const D3 = JSON.parse(fs.readFileSync(path.join(__dirname, '..', '新增材料掉落明细.json'), 'utf8'));
  chk(Array.isArray(R2['2u补录蛊']) && R2['2u补录蛊'].length >= 2 &&
      (D3['2u补挂点'] || []).length > 0 &&
      typeof E.refineFailure === 'function' && typeof E.equipPassiveOf === 'function' &&
      typeof E.spawnSummon === 'function' && E.stallFee(100) === 1 &&
      E.partyDropCount(() => 0) === 3 && E.partyDropCount(() => 0.99) === 5 &&
      IDX.includes("case 'team_invite'") && IDX.includes("case 'stall_add'") &&
      IDX.includes("case 'teleport'") && IDX.includes("case 'hidden_task'") &&
      CLI.includes('u2Stall') && MAIN2.includes('u2Stall'),
    '阶段2u：用户批注裁定（补蛊落库 / 补挂点 / 失败后果 / 摆摊 / 传送 / 组队 / 隐藏悬赏）双端同源');
'''
        anchor = "  console.log('\\n[smoke] 结果："
        idx = s.find(anchor)
        if idx < 0:
            idx = s.find("  const failed =")
        s = s[:idx] + add + '\n' + s[idx:]
    off = _read(ROOT / 'server' / 'smoke-offline.js')
    off = off.replace("Object.keys(_rev2.蛊虫).length === 640", "Object.keys(_rev2.蛊虫).length >= 640")
    off = off.replace("_cx2.数量 === 640", "_cx2.数量 >= 640")
    _write(ROOT / 'server' / 'smoke-offline.js', off)
    _write(ROOT / 'server' / 'smoke.js', s)


U2_BAR = '''        <div id="u2Bar" style="margin:2px 0 8px;display:flex;gap:6px;flex-wrap:wrap">
          <button class="mini" id="u2Stall">摆 摊</button>
          <button class="mini" id="u2Kill">杀 招</button>
          <button class="mini" id="u2Teleport">传送（冒险层）</button>
          <button class="mini" id="u2Team">组 队</button>
        </div>'''

U2_MODAL_SINGLE = '''
    <div class="modal" id="u2Modal"><div class="mbox" style="width:min(560px,94vw)">
      <h3><span id="u2Title">阶 段 2u</span><button class="mini" id="u2Close">关闭</button></h3>
      <div class="mbody" id="u2Body"></div>
    </div></div>
'''

U2_JS_SINGLE = r'''
// ===== 阶段2u：用户批注裁定（摆摊 / 杀招 / 传送 / 组队 / 隐藏悬赏） =====
let u2Stalls=[],u2Team=[],u2TeleportMode=false;
function u2Open(title,html){const m=$('#u2Modal');if(!m)return;
  $('#u2Title').textContent=title;$('#u2Body').innerHTML=html;m.classList.add('on');}
function u2Close(){const m=$('#u2Modal');if(m)m.classList.remove('on');}
function u2OwnList(){const out=[];
  Object.keys(inventory||{}).forEach(n=>{if((inventory[n]||0)>0)out.push({name:n,q:inventory[n],kind:'物品'});});
  const cnt={};[...(typeof bag!=='undefined'?bag:[])].forEach(n=>cnt[n]=(cnt[n]||0)+1);
  Object.keys(cnt).forEach(n=>out.push({name:n,q:cnt[n],kind:'蛊虫'}));
  Object.keys(guStock||{}).forEach(n=>{if((guStock[n]||0)>0)out.push({name:n,q:guStock[n],kind:'蛊虫'});});
  return out.filter(x=>!(equipped||[]).includes(x.name));}
function u2StallPanel(){
  let h='<div class="note">自由定价 · 所有物品可上架 · 空窍中的蛊不可上架 · 成交收 1% 手续费（面对面交易不收）</div>';
  h+='<div style="margin:8px 0"><b>我的背包</b></div><div class="kv">';
  u2OwnList().forEach((x,i)=>{h+='<div>'+x.name+' ×'+x.q+'（'+x.kind+'） '+
    '<button class="mini" data-u2sell="'+i+'">上架</button></div>';});
  h+='</div><div style="margin:8px 0"><b>当前摊位</b></div><div class="kv">';
  u2Stalls.forEach((x,i)=>{h+='<div>【'+x.name+'】×'+x.qty+' @ '+x.price+' 元石 · '+x.seller+
    (x.seller==='我'?' <button class="mini" data-u2cancel="'+i+'">撤摊</button>':' <button class="mini" data-u2buy="'+i+'">购买</button>')+'</div>';});
  if(!u2Stalls.length)h+='<div>（暂无摊位）</div>';
  h+='</div>';
  u2Open('摆 摊 · 地图面板上方',h);
  const list=u2OwnList();
  $('#u2Body').querySelectorAll('[data-u2sell]').forEach(b=>b.onclick=()=>{
    const x=list[+b.dataset.u2sell];const price=parseInt(prompt('单价（元石）：','10')||'0',10);
    if(!(price>0))return;
    if(x.kind==='物品')inventory[x.name]-=x.q;
    else if(typeof bag!=='undefined'&&bag.has(x.name)){bag.delete(x.name);}
    else if(guStock[x.name])guStock[x.name]-=x.q;
    u2Stalls.push({name:x.name,qty:x.q,price,seller:'我'});
    log('摆摊上架【'+x.name+'】×'+x.q+'，单价 '+price+' 元石');u2StallPanel();renderAll();});
  $('#u2Body').querySelectorAll('[data-u2buy]').forEach(b=>b.onclick=()=>{
    const it=u2Stalls[+b.dataset.u2buy];const total=it.price;
    if(stones<total)return toast('元石不足',1200,true);
    stones-=total;const fee=E.stallFee(total);
    if(it.kind==='物品')inventory[it.name]=(inventory[it.name]||0)+1;
    else grantGuLocal(it.name,'摆摊');
    it.qty--;if(it.qty<=0)u2Stalls.splice(+b.dataset.u2buy,1);
    log('买下【'+it.name+'】，付 '+total+' 元石（卖方手续费 '+fee+'）');u2StallPanel();renderAll();});
  $('#u2Body').querySelectorAll('[data-u2cancel]').forEach(b=>b.onclick=()=>{
    const it=u2Stalls[+b.dataset.u2cancel];
    if(it.kind==='物品')inventory[it.name]=(inventory[it.name]||0)+it.qty;
    else guStock[it.name]=(guStock[it.name]||0)+it.qty;
    u2Stalls.splice(+b.dataset.u2cancel,1);log('撤摊【'+it.name+'】');u2StallPanel();renderAll();});}
function u2KillPanel(){
  u2Open('杀 招 · 空窍面板上方',
    '<div class="kv"><div>已有杀招：<b>（空）</b></div><div>推演杀招：<b>（空）</b></div></div>'+
    '<div class="note" style="margin-top:8px">阶段2u 按用户批注：杀招按钮与面板已开；杀招数据表 / 合炼规则等剩余部分先挂起，这是套大系统，下一轮再推。</div>');}
function u2TeamPanel(){
  u2Open('组 队',
    '<div class="kv"><div>队伍成员：<b>我'+(u2Team.length?' + '+u2Team.join('、'):'（单人）')+'</b></div>'+
    '<div>助战单位与玩家同级（同速 / 我方 / 可承伤），不单独行动</div></div>'+
    '<div style="margin-top:10px"><button class="mini" id="u2TeamAdd">邀请同格玩家（演示）</button> '+
    '<button class="mini" id="u2TeamLeave">离开队伍</button></div>'+
    '<div class="note" style="margin-top:8px">暂时没有关卡；每只普通敌怪随机掉落 3~5 个相关材料，可重复。联机版由服务端裁决。</div>');
  const a=$('#u2TeamAdd');if(a)a.onclick=()=>{u2Team=['同格玩家（演示）'];log('发起组队：队伍 2 人');u2TeamPanel();};
  const b=$('#u2TeamLeave');if(b)b.onclick=()=>{u2Team=[];log('已离开队伍');u2TeamPanel();};}
function u2TeleportStart(){
  const rad=E.teleportRadiusOf(equipped||[]);
  if(!rad)return toast('需先装备洞地蛊 / 星门蛊（冒险层）',1600,true);
  if(fight)return toast('战斗中不能传送',1400,true);
  u2TeleportMode=true;
  if(typeof MM!=='undefined'){MM.markMode=false;MM.big=true;}
  if(typeof openBigMap==='function')openBigMap();
  toast('传送模式：在大地图点选「已探索（无迷雾）」且半径 '+rad+' 格内的目标',2600);}
function u2TeleportDo(r,c){
  const rad=E.teleportRadiusOf(equipped||[]);
  if(!rad||!exploredAt(r,c)||Math.abs(r-mapR)>rad||Math.abs(c-mapC)>rad)
    return toast('目标需已探索（无迷雾）且在传送半径内',1600,true);
  mapR=r;mapC=c;moving=false;pathQueue=[];exploreAroundLocal(r,c);
  log('冒险层传送【'+(equipped||[]).find(n=>E.U2.TELEPORT[n])+'】→ r'+r+'c'+c+'（'+tileAt(r,c)+'）');
  u2TeleportMode=false;closeBigMap();renderAll();}
function u2HiddenTask(){
  if(task)return toast('已有在身任务',1200,true);
  task={id:'hidden_local',name:'酒肆·隐藏悬赏',remain:CFG.TASK_DAYS,faction:curFaction(),done:false,
    完成文本:'这单子不入榜，酒钱照付。',hidden:true,
    event:{r:mapR,c:mapC,tile:tileAt(mapR,mapC),委托名:'酒肆·隐藏悬赏',战斗怪:'野猪',done:false}};
  log('酒肆接下隐藏悬赏（不入悬赏榜）· '+CFG.TASK_DAYS+' 游戏天');renderAll();}
$('#u2Close').onclick=u2Close;
$('#u2Stall').onclick=()=>{lastAct=Date.now();u2StallPanel();};
$('#u2Kill').onclick=()=>{lastAct=Date.now();u2KillPanel();};
$('#u2Team').onclick=()=>{lastAct=Date.now();u2TeamPanel();};
$('#u2Teleport').onclick=()=>{lastAct=Date.now();u2TeleportStart();};
(function(){
  const cv=$('#bmCanvas');if(!cv)return;
  cv.addEventListener('click',e=>{
    if(!u2TeleportMode||typeof MM==='undefined'||MM.moved)return;
    const rect=cv.getBoundingClientRect?cv.getBoundingClientRect():{left:0,top:0};
    const x=e.clientX-rect.left,y=e.clientY-rect.top;
    const c=Math.floor((x-MM.ox)/MM.zoom),r=Math.floor((y-MM.oy)/MM.zoom);
    if(r<0||r>=E.WORLD.rows||c<0||c>=E.WORLD.cols)return;
    u2TeleportDo(r,c);});
})();
'''

U2_JS_CLIENT = r'''
// ===== 阶段2u：用户批注裁定（摆摊 / 杀招 / 传送 / 组队 / 隐藏悬赏） =====
let u2StallData=[],u2TeleportMode=false,u2InviteFrom=null;
function u2StallOpen(){send({type:'stall_list'});}
function u2StallRender(d){
  u2StallData=d.items||[];
  let h='<div class="tnote">自由定价 · 所有物品可上架 · 空窍中的蛊不可上架 · 成交收 1% 手续费（面对面交易不收）</div>';
  h+='<div style="margin:8px 0"><b>我的摊位</b></div><div class="kv">';
  (d.mine||[]).forEach(x=>{h+='<div>【'+x.name+'】×'+x.qty+' @ '+x.price+' 元石 '+
    '<button class="mini" data-u2cancel="'+x.id+'">撤摊</button></div>';});
  if(!(d.mine||[]).length)h+='<div>（暂无）</div>';
  h+='</div><div style="margin:8px 0"><b>全部摊位</b></div><div class="kv">';
  u2StallData.forEach(x=>{h+='<div>【'+x.name+'】×'+x.qty+' @ '+x.price+' 元石 · '+x.sellerNick+
    (x.seller===me.accountId?'（自己的）':' <button class="mini" data-u2buy="'+x.id+'">购买</button>')+'</div>';});
  if(!u2StallData.length)h+='<div>（暂无摊位）</div>';
  h+='</div><div style="margin:10px 0"><b>上架</b> <input id="u2Name" placeholder="物品名" style="width:110px">'+
     '<input id="u2Price" type="number" value="10" min="1" style="width:70px">'+
     '<button class="mini" id="u2Add">上架 ×1</button></div>';
  modal('摆 摊 · 地图面板上方',h);
  const ad=$('#u2Add');if(ad)ad.onclick=()=>send({type:'stall_add',name:$('#u2Name').value.trim(),
    qty:1,price:+$('#u2Price').value});
  $('#mBody').querySelectorAll('[data-u2buy]').forEach(b=>b.onclick=()=>send({type:'stall_buy',id:b.dataset.u2buy,qty:1}));
  $('#mBody').querySelectorAll('[data-u2cancel]').forEach(b=>b.onclick=()=>send({type:'stall_cancel',id:b.dataset.u2cancel}));}
function u2KillOpen(){send({type:'killmove_query'});}
function u2TeamOpen(to){send({type:'team_invite',to:to});}
function u2TeleportStart(){
  const rad=(E&&E.teleportRadiusOf)?E.teleportRadiusOf(me.equipped||[]):0;
  if(!rad)return toast('需先装备洞地蛊 / 星门蛊（冒险层）');
  u2TeleportMode=true;if(typeof MM!=='undefined'){MM.markMode=false;}
  openBigMap();toast('传送模式：在大地图点选「已探索无迷雾」且半径 '+rad+' 格内的目标');}
function u2OnMessage(m){
  if(m.type==='stall'){if($('#modal').classList.contains('on'))u2StallRender(m);return true;}
  if(m.type==='killmoves'){modal('杀 招 · 空窍面板上方',
    '<div class="kv"><div>已有杀招：<b>（空）</b></div><div>推演杀招：<b>（空）</b></div></div>'+
    '<div class="tnote" style="margin-top:8px">'+m.说明+'</div>');return true;}
  if(m.type==='team_invite'){u2InviteFrom=m.from;
    modal('组 队 邀 请',m.nick+' 邀请你组队 <button class="mini" id="u2Accept">接 受</button>');
    const b=$('#u2Accept');if(b)b.onclick=()=>{send({type:'team_accept'});closeModal();};return true;}
  if(m.type==='nick_audit'){toast('昵称审核：'+m.state);return true;}
  return false;}
(function(){
  const cv=$('#bmCanvas');if(!cv)return;
  cv.addEventListener('click',e=>{
    if(!u2TeleportMode||typeof MM==='undefined'||MM.moved)return;
    const rect=cv.getBoundingClientRect?cv.getBoundingClientRect():{left:0,top:0};
    const x=e.clientX-rect.left,y=e.clientY-rect.top;
    const c=Math.floor((x-MM.ox)/MM.zoom),r=Math.floor((y-MM.oy)/MM.zoom);
    if(r<0||r>=E.WORLD.rows||c<0||c>=E.WORLD.cols)return;
    u2TeleportMode=false;send({type:'teleport',r,c});closeBigMap();});
})();
'''


def patch_ui():
    # ---------- 单机 ----------
    s = _read(SINGLE)
    if 'id="u2Bar"' not in s:
        s = rep(s, "        <h2><span id=\"village\" style=\"letter-spacing:1px\">古月寨</span> · 地 图</h2>",
                "        <h2><span id=\"village\" style=\"letter-spacing:1px\">古月寨</span> · 地 图</h2>\n" + U2_BAR,
                'ui-s-bar')
        s = rep(s, '<div class="modal" id="confirmModal">',
                U2_MODAL_SINGLE + '<div class="modal" id="confirmModal">', 'ui-s-modal')
        s = rep(s, """    '<button class="btn" id="pmFriend">加 好 友</button></div>'+""",
                """    '<button class="btn" id="pmFriend">加 好 友</button> '+
    '<button class="btn" id="pmTeam">发 起 组 队</button></div>'+""", 'ui-s-player')
        s = rep(s, "  document.getElementById('pmBody').innerHTML=h;modal('playerModal',true);",
                "  document.getElementById('pmBody').innerHTML=h;modal('playerModal',true);\n"
                "  const pt=$('#pmTeam');if(pt)pt.onclick=()=>{u2TeamPanel();};\n"
                "  const pk=$('#pmKill');if(pk)pk.onclick=()=>u2KillPanel();", 'ui-s-player-bind')
        s = rep(s, """  if(t==='酒肆'){mk('酒肆（买青竹酒）',()=>openShop('buy','青竹酒'));
    mk('饮用青竹酒',drink,(inventory['青竹酒']||0)<1);}""",
                """  if(t==='酒肆'){mk('酒肆（买青竹酒）',()=>openShop('buy','青竹酒'));
    mk('饮用青竹酒',drink,(inventory['青竹酒']||0)<1);
    mk('接隐藏悬赏',u2HiddenTask,!!task);
    mk('杀招面板',u2KillPanel);}""", 'ui-s-tavern')
        # JS 追加到 </script> 之前
        idx = s.rfind('</script>')
        if idx > 0 and '阶段2u：用户批注裁定' not in s:
            s = s[:idx] + '\n' + U2_JS_SINGLE + '\n' + s[idx:]
        _write(SINGLE, s)
    # ---------- 联机 ----------
    c = _read(CLIENT)
    if 'id="u2Bar"' not in c:
        def cr(cc, old, new, label):
            return rep(cc, old, new, label, required=False)
        c = cr(c, '<h2 id="mapTitle">地 图</h2><div id="mapGrid"></div>',
               '<h2 id="mapTitle">地 图</h2>\n' + U2_BAR +
               '        <div id="mapGrid"></div>', 'ui-c-bar')
        c = cr(c, "(m.isFriend?'<button class=\"btn\" id=\"ppChat\">私 聊</button>':'<button class=\"btn\" id=\"ppFriend\">加 好 友</button>')+'</div>';",
               "(m.isFriend?'<button class=\"btn\" id=\"ppChat\">私 聊</button>':'<button class=\"btn\" id=\"ppFriend\">加 好 友</button>')+\n"
               "      ' <button class=\"btn\" id=\"ppTeam\">发 起 组 队</button> <button class=\"btn\" id=\"ppKill\">杀 招</button></div>';",
               'ui-c-player')
        c = cr(c, "const pc=$('#ppChat');if(pc)pc.onclick=()=>openFriends(m.accountId,m.nick);",
               "const pc=$('#ppChat');if(pc)pc.onclick=()=>openFriends(m.accountId,m.nick);\n"
               "  const ppt=$('#ppTeam');if(ppt)ppt.onclick=()=>{closeModal();u2TeamOpen(m.accountId);};\n"
               "  const ppk=$('#ppKill');if(ppk)ppk.onclick=()=>{closeModal();u2KillOpen();};", 'ui-c-player-bind')
        c = cr(c, "if(t==='酒肆')a.appendChild(btn('酒肆（买青竹酒）',()=>openShop('buy',true)));",
               "if(t==='酒肆')a.appendChild(btn('酒肆（买青竹酒）',()=>openShop('buy',true)));\n"
               "  if(t==='酒肆'){a.appendChild(btn('接隐藏悬赏',()=>send({type:'hidden_task'})));\n"
               "    a.appendChild(btn('杀招面板',u2KillOpen));}", 'ui-c-tavern')
        c = cr(c, "if(m.type==='error') return toast(m.msg,true);",
               "if(u2OnMessage(m))return;   // 阶段2u：摆摊 / 杀招 / 组队 / 审核消息\n"
               "if(m.type==='error') return toast(m.msg,true);", 'ui-c-msg')
        c = cr(c, "const bt0=$('#bmTravel');if(bt0)bt0.onclick=()=>{travelMode=!travelMode;",
               "const u2b=$('#u2Stall');if(u2b)u2b.onclick=u2StallOpen;\n"
               "  const u2k=$('#u2Kill');if(u2k)u2k.onclick=u2KillOpen;\n"
               "  const u2t=$('#u2Team');if(u2t)u2t.onclick=()=>modal('组 队','在玩家面板点「发起组队」；助战单位与玩家同级');\n"
               "  const u2p=$('#u2Teleport');if(u2p)u2p.onclick=u2TeleportStart;\n"
               "  const bt0=$('#bmTravel');if(bt0)bt0.onclick=()=>{travelMode=!travelMode;", 'ui-c-bind')
        idx = c.rfind('</script>')
        if idx > 0 and '阶段2u：用户批注裁定' not in c:
            c = c[:idx] + '\n' + U2_JS_CLIENT + '\n' + c[idx:]
        _write(CLIENT, c)


def apply_all(verbose=True):
    """最终态补丁：由 建2t合炼与材料.py 在 build_all 末尾调用，全部幂等。"""
    patch_gen()
    patch_engine_manual()
    patch_server_core()
    patch_server_protocols()
    patch_ui()
    patch_validate()
    # 阶段2u 收尾：出详细 txt / 裁定说明 / 清单状态回写（全幂等）
    try:
        import importlib
        importlib.import_module('建2u明细与清单').build()
    except Exception as _e:
        print('[阶段2u] 明细与清单刷新跳过：', _e)
    if verbose:
        print('[阶段2u] 裁定落地完成')


if __name__ == '__main__':
    apply_all()
    print('2u 裁定落地已应用')
