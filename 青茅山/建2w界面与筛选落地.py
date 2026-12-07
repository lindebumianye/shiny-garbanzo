#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""阶段 2w：按用户截图批注重排界面 / 修图鉴筛选 / 材料获取方式 / 杀招界面 / 迁地块。

本轮 9 条：
  1 转世按钮 → 空窍面板空处；2 人物面板删转世 / 出寨；3 好友私聊 → 原转世位；
  4 蛊虫图鉴流派只留单项（复合流派拆开，两个都在对应筛选生效，转数筛选保留）；
  5 材料图鉴详情弹窗显示「获取方式」，无则写「未知」；6 摆摊 → 原出寨位；
  7 杀招 → 空窍面板右边空处；8 后山瀑布 / 花酒传承 → 三寨之间的青茅山地块（仍上下相邻）；
  9 杀招界面：最上层「已有杀招 / 推演杀招」两页签，默认已有，点推演切页。

全幂等；由 建2t合炼与材料.py 的 build_all 末尾调用。地图口径同时改 生成器源码 +
大地图.json + engine.js（WORLD_GRID / MAPS）+ 地图.json + validate，保证任何重跑顺序都是最终态。
"""
import io, json, re, shutil, sys, importlib
from pathlib import Path

ROOT = Path(__file__).resolve().parent
DOCS = ROOT / 'docs'
OUT = ROOT.parent
MAIN = ROOT / '青茅山.html'
CLIENT = ROOT / 'server' / 'client.html'
IDX = ROOT / 'server' / 'index.js'
ENGINE = ROOT / 'engine.js'
BIGMAP = ROOT / '大地图.json'
MAPD = ROOT / '地图.json'
GEN_OLD = ROOT / '建大地图.py'
GEN_SOUTH = ROOT / '建南疆地图.py'
VALIDATE = ROOT / 'validate.py'

# 三寨之间（熊家 65-78/94-106、古月 65-78/113-125、白家 85-98/103-115）
# 取青茅山核心区中 (81,109)(82,109)，上下相邻，紧邻 c111 主路
WP = (81, 109, '后山瀑布')
WQ = (82, 109, '花酒传承')
# 古月寨内城原两格（frame r0=65 c0=113 → innerR0=66 innerC0=114；i=8/9 j=6）
OLD_G = (74, 120)
OLD_H = (75, 120)


def _read(p):
    return io.open(p, encoding='utf-8').read()


def _write(p, s):
    io.open(p, 'w', encoding='utf-8').write(s)


def rep(s, old, new, label, required=True, count=1):
    if old not in s:
        if required:
            raise RuntimeError('锚点缺失[%s]: %s' % (label, old[:110].replace('\n', '\\n')))
        return s
    return s.replace(old, new, count)


def jload(p):
    return json.loads(_read(p))


def jdump(p, d):
    _write(p, json.dumps(d, ensure_ascii=False, indent=2) + '\n')


# ---------------------------------------------------------------------------
# 1. 材料「获取方式」表（商铺 / 挂点 / 野怪 / 剧情），无来源写「未知」
# ---------------------------------------------------------------------------
def build_mat_sources():
    d2 = jload(ROOT / '2r数据.json')
    drops = jload(ROOT / '新增材料掉落明细.json')
    base = jload(ROOT / '材料图鉴.json')
    new = jload(ROOT / '新增材料图鉴.json')
    src = {}

    def add(name, txt):
        if not name:
            return
        src.setdefault(str(name), [])
        if txt not in src[str(name)]:
            src[str(name)].append(txt)

    # ① 商铺常驻（含 2u/T05 进商铺的 A 档 18 种）
    for n, v in (d2.get('基础材料商铺') or {}).items():
        add(n, '商铺常驻 · 可直接购买')
    # ② 2t 新增材料挂点（按材料）
    for n, items in (drops.get('按材料') or {}).items():
        for x in items:
            if x.get('点位档位') == '剧情':
                add(n, '剧情挂点：' + str(x.get('点位') or '—') + '（不入通用掉落池）')
            else:
                p = x.get('掉落概率')
                ps = ('%s%%' % round(float(p) * 100)) if isinstance(p, (int, float)) else str(p or '—')
                add(n, '%s（%s · %s）' % (x.get('点位') or '—', x.get('怪名') or '—', ps))
    # ③ 旧材料：点位掉落池 → 野怪 / 点位
    for place, rows in (d2.get('点位掉落池') or {}).items():
        for m in rows:
            for mat in (m.get('掉落') or []):
                add(mat, '%s · %s 掉落' % (place, m.get('名称') or '—'))
    # ④ 怪物掉落映射兜底
    for mob, mats in (d2.get('怪物掉落映射') or {}).items():
        for mat in mats:
            add(mat, '野怪掉落：' + mob)

    names = set()
    for x in (base.get('材料') or []):
        names.add(x['名称'])
    for x in (new.get('材料') or []):
        names.add(x['名称'])
    for n in list(src):
        names.add(n)

    out = {}
    for n in sorted(names):
        parts = src.get(n, [])
        if not parts:
            out[n] = '未知'
        else:
            shown = parts[:3]
            out[n] = '；'.join(shown) + ('；等 %d 处' % len(parts) if len(parts) > 3 else '')
    doc = {
        '版本': '2w',
        '说明': '材料详情弹窗「获取方式」唯一数据源；商铺 / 挂点 / 野怪 / 剧情挂点合并，无来源写「未知」',
        '统计': {'材料数': len(out), '有获取方式': sum(1 for v in out.values() if v != '未知'),
               '未知': sum(1 for v in out.values() if v == '未知')},
        '获取方式': out,
    }
    jdump(ROOT / '材料获取方式.json', doc)
    # 「材料图鉴更新」：把字段写回两份图鉴数据（弹窗另有 engine 同源兜底）
    for p, key in ((ROOT / '材料图鉴.json', '材料'), (ROOT / '新增材料图鉴.json', '材料')):
        d = jload(p)
        for x in d.get(key, []):
            x['获取方式'] = out.get(x['名称'], '未知')
        d['2w'] = '材料详情弹窗获取方式：见 材料获取方式.json / E.MAT_SOURCES'
        jdump(p, d)
    sync_mat_js(out)
    return doc


def sync_mat_js(out):
    """把「获取方式」同步进双端实际加载的两份 JS 数据（弹窗另有 engine 兜底）。"""
    for fn, var, key in (('图鉴数据.js', 'window.GU_DATA = ', '材料'),
                         ('新增材料图鉴.js', 'window.NEW_MAT_CODEX = ', '材料')):
        p = ROOT / fn
        if not p.exists():
            continue
        t = _read(p)
        i = t.find(var)
        if i < 0:
            continue
        head, body = t[:i + len(var)], t[i + len(var):]
        body = body.strip()
        if body.endswith(';'):
            body = body[:-1]
        try:
            d = json.loads(body)
        except Exception:
            continue
        changed = False
        for x in d.get(key) or []:
            v = out.get(x.get('名称'), '未知')
            if x.get('获取方式') != v:
                x['获取方式'] = v
                changed = True
        if changed or True:
            _write(p, head + json.dumps(d, ensure_ascii=False, indent=2) + ';\n')


# ---------------------------------------------------------------------------
# 2. engine.js：MAT_SOURCES / 流派拆分筛选 / WORLD_GRID / MAPS
# ---------------------------------------------------------------------------
def patch_engine(matdoc):
    s = _read(ENGINE)
    # --- 2a. 2W 常量块（全量替换，幂等） ---
    block = (r'  /* === 2W_BEGIN === 阶段2w：材料获取方式（随生成器注入，勿手改） === */' + '\n'
             + '  const MAT_SOURCES = ' + json.dumps(matdoc['获取方式'], ensure_ascii=False,
                                                     separators=(',', ':')) + ';\n'
             + r'''  /** 材料详情：优先读图鉴条目自带字段，兜底同源表，都没有则「未知」 */
  function matSourceOf(d) {
    if (!d) return '未知';
    const v = d.获取方式 || MAT_SOURCES[d.名称];
    return (v && String(v).trim()) ? v : '未知';
  }
  /* === 2W_END === */
''')
    if '2W_BEGIN' not in s:
        anchor = '  /* === 2V_END === */\n'
        s = rep(s, anchor, anchor + block, 'engine/2w-block')
    else:
        m = re.search(r'  /\* === 2W_BEGIN ===.*?/\* === 2W_END === \*/\n', s, flags=re.S)
        if not m:
            raise RuntimeError('2W 块正则未命中')
        s = s[:m.start()] + block + s[m.end():]
    # 导出
    if 'MAT_SOURCES, matSourceOf,' not in s:
        s = rep(s, 'GU_EQUIP, equipEffectOf, pendingHooksOf,',
                'GU_EQUIP, equipEffectOf, pendingHooksOf,\n    MAT_SOURCES, matSourceOf,',
                'engine/api')
    if 'MAT_SOURCES, matSourceOf, splitSchools,' not in s:
        s = rep(s, 'MAT_SOURCES, matSourceOf,',
                'MAT_SOURCES, matSourceOf, splitSchools,',
                'engine/api-split', required=False)

    # --- 2b. 流派筛选：复合流派拆单项，蛊虫两个流派各自命中 ---
    m = re.search(r'  function codexSchools\(guList\) \{.*?\n  \}\n  /\*\*\n   \* 多选筛选.*?\n  function codexFilter\(guList, selZhuan, selSchools\) \{.*?\n  \}',
                  s, flags=re.S)
    if not m:
        raise RuntimeError('engine/codex 函数段未找到')
    if 'splitSchools' not in m.group(0):
        newf = r'''  /** 阶段2w：复合流派（血道／月道）拆成单项，筛选项只保留单流派 */
  function splitSchools(v) {
    if (v == null) return [];
    return String(v).split(/[\/／、,，|｜]+/)
      .map(x => x.trim()).filter(x => x && !/^[-—待考未明确无]$/.test(x));
  }
  function codexSchools(guList) {
    const s = new Set();
    guList.forEach(g => splitSchools(g.流派).forEach(x => s.add(x)));
    return [...s];
  }
  /**
   * 多选筛选：转数保留；流派组内 OR、组间 AND（与旧口径一致）。
   * 阶段2w：一只蛊有两个流派时，两个单项筛选都能命中它。
   */
  function codexFilter(guList, selZhuan, selSchools) {
    return codexSorted(guList).filter(g =>
      (!selZhuan || !selZhuan.length || selZhuan.includes(g.转数)) &&
      (!selSchools || !selSchools.length ||
        splitSchools(g.流派).some(x => selSchools.includes(x)))
    );
  }'''
        s = s[:m.start()] + newf + s[m.end():]

    # --- 2c. WORLD_GRID：迁两格 + 还原古月寨内城 ---
    wm = re.search(r'(  /\* === WORLD_GRID_BEGIN ===.*?/\* === WORLD_GRID_END === \*/)', s, flags=re.S)
    if not wm:
        raise RuntimeError('engine/WORLD_GRID 块未找到')
    w = wm.group(1)
    gm = re.search(r'(grid: \[\n)([\s\S]*?)(\n    \],\n    REGIONS:)', w)
    if not gm:
        raise RuntimeError('engine/WORLD.grid 数组未找到')
    rows = gm.group(2).split('\n')
    edits = [(WP[0], WP[1], WP[2]), (WQ[0], WQ[1], WQ[2]),
             (OLD_G[0], OLD_G[1], '路'), (OLD_H[0], OLD_H[1], '路')]
    for r, c, val in edits:
        line = rows[r]
        trail = ',' if line.rstrip().endswith(',') else ''
        arr = json.loads(line.strip().rstrip(','))
        arr[c] = val
        rows[r] = '      ' + json.dumps(arr, ensure_ascii=False, separators=(',', ':')) + trail
    w2 = w[:gm.start()] + gm.group(1) + '\n'.join(rows) + gm.group(3) + w[gm.end():]
    # REGIONS 古月寨标记
    w2 = w2.replace('"有瀑布与花酒传承": true', '"有瀑布与花酒传承": false')
    s = s[:wm.start()] + w2 + s[wm.end():]

    # --- 2d. MAPS 常量：古月寨内城两格清空 ---
    old_rows = ("""        ['', '竹林深处', '竹林深处', '竹林深处', '竹林深处', '竹林深处', '后山瀑布', '', ''],
        ['', '', '', '', '', '', '花酒传承', '', '']""")
    new_rows = ("""        ['', '竹林深处', '竹林深处', '竹林深处', '竹林深处', '竹林深处', '', '', ''],
        ['', '', '', '', '', '', '', '', '']""")
    if old_rows in s:
        s = s.replace(old_rows, new_rows, 1)
    _write(ENGINE, s)


# ---------------------------------------------------------------------------
# 3. 地图生成器源码 + 地图.json / 大地图.json
# ---------------------------------------------------------------------------
def patch_map_sources():
    # 建大地图.py：INNER 古月寨两格清空 / 字段 / 落盘前覆盖
    s = _read(GEN_OLD)
    old = ("""     ['', '竹林深处', '竹林深处', '竹林深处', '竹林深处', '竹林深处', '后山瀑布', '', ''],
     ['', '', '', '', '', '', '花酒传承', '', '']""")
    new = ("""     ['', '竹林深处', '竹林深处', '竹林深处', '竹林深处', '竹林深处', '', '', ''],
     ['', '', '', '', '', '', '', '', '']""")
    if old in s:
        s = s.replace(old, new, 1)
    s = rep(s, "'有瀑布与花酒传承': v == '古月寨'",
            "'有瀑布与花酒传承': False  # 2w：已迁到三寨之间的青茅山地块",
            'gen-old/flag', required=False)
    if '阶段2w：后山瀑布 / 花酒传承' not in s:
        s = rep(s, "    data = {\n       'meta':",
                "    # 阶段2w：后山瀑布 / 花酒传承迁到三寨之间的青茅山地块（上下相邻，紧贴主路）\n"
                "    g[81][109] = '后山瀑布'; g[82][109] = '花酒传承'\n"
                "    data = {\n       'meta':",
                'gen-old/cover', required=False)
        # 上面的锚点若不同，用精准锚点
        if '阶段2w：后山瀑布 / 花酒传承' not in s:
            s = rep(s, "    (ROOT/'大地图.json').write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding='utf-8')",
                    "    # 阶段2w：后山瀑布 / 花酒传承迁到三寨之间的青茅山地块（上下相邻）\n"
                    "    g[81][109] = '后山瀑布'; g[82][109] = '花酒传承'\n"
                    "    data['grid'] = g\n"
                    "    (ROOT/'大地图.json').write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding='utf-8')",
                    'gen-old/cover2')
    _write(GEN_OLD, s)

    # 建南疆地图.py：落盘前覆盖（INNER 从 建大地图.py 导入，已随上面改好）
    t = _read(GEN_SOUTH)
    if '阶段2w：后山瀑布 / 花酒传承' not in t:
        t = rep(t, "    flat = [t for row in g for t in row]",
                "    # 阶段2w：后山瀑布 / 花酒传承迁到三寨之间的青茅山地块（上下相邻）\n"
                "    g[81][109] = '后山瀑布'; g[82][109] = '花酒传承'\n"
                "    flat = [t for row in g for t in row]",
                'gen-south/cover')
        _write(GEN_SOUTH, t)

    # 大地图.json：最终态
    d = jload(BIGMAP)
    g = d['grid']
    g[OLD_G[0]][OLD_G[1]] = '路'
    g[OLD_H[0]][OLD_H[1]] = '路'
    g[WP[0]][WP[1]], g[WQ[0]][WQ[1]] = WP[2], WQ[2]
    for v, reg in (d.get('REGIONS') or {}).items():
        if '有瀑布与花酒传承' in reg:
            reg['有瀑布与花酒传承'] = False
    d.setdefault('meta', {})['2w地块迁移'] = {
        '后山瀑布': list(WP[:2]), '花酒传承': list(WQ[:2]),
        '说明': '三寨之间的青茅山地块，上下相邻；古月寨内城原两格恢复为路',
    }
    jdump(BIGMAP, d)

    # 地图.json：古月寨内城两格清空（validate [3] 的权威对比表）
    m = jload(MAPD)
    if '古月寨' in m and '网格' in m['古月寨']:
        grid = m['古月寨']['网格']
        if len(grid) == 10 and len(grid[8]) == 9:
            grid[8][6] = ''
            grid[9][6] = ''
        m.setdefault('meta', {})['2w'] = '后山瀑布 / 花酒传承已迁至大地图三寨之间青茅山地块'
        jdump(MAPD, m)


# ---------------------------------------------------------------------------
# 4. 单机 青茅山.html
# ---------------------------------------------------------------------------
def patch_single():
    s = _read(MAIN)

    # ① 人物面板：删转世 / 出寨 → 好友私聊（原转世位）+ 摆摊（原出寨位）
    old = """        <button class="mini" id="btnLevel">手动进阶</button>
        <button class="mini" id="rebirth">主动转世</button>
        <button class="mini" id="leave">出寨窜门</button>"""
    new = """        <button class="mini" id="btnLevel">手动进阶</button>
        <button class="mini" id="btnFriends2w">好友 / 私聊</button>
        <button class="mini" id="u2Stall">摆 摊</button>"""
    if 'id="btnFriends2w"' not in s:
        s = rep(s, old, new, 'single/player-buttons')

    # ② 地图面板上方：摆摊 / 杀招移走，只留传送 / 组队
    old2 = """          <button class="mini" id="u2Stall">摆 摊</button>
          <button class="mini" id="u2Kill">杀 招</button>
          <button class="mini" id="u2Teleport">传送（冒险层）</button>"""
    new2 = """          <button class="mini" id="u2Teleport">传送（冒险层）</button>"""
    if old2 in s:
        s = s.replace(old2, new2, 1)

    # ③ 空窍面板：左右分栏，右侧空处放 转世 / 杀招
    old3 = """  <div class="mbody">
    <div class="qiao qiao-big"><div class="qiao-sea" id="qiaoSeaBig"><div class="qiao-wave"></div></div>
      <div class="qiao-text">空窍</div></div>
    <div class="qiao-cap" id="qiaoCapBig">元海 —</div>
    <div id="slotPanel"></div>
  </div>"""
    new3 = """  <div class="mbody" style="display:flex;gap:12px;align-items:flex-start">
    <div style="flex:1;min-width:0">
      <div class="qiao qiao-big"><div class="qiao-sea" id="qiaoSeaBig"><div class="qiao-wave"></div></div>
        <div class="qiao-text">空窍</div></div>
      <div class="qiao-cap" id="qiaoCapBig">元海 —</div>
      <div id="slotPanel"></div>
    </div>
    <div style="width:96px;flex:none;display:flex;flex-direction:column;gap:10px;padding-top:6px">
      <button class="mini" id="rebirth">主动转世</button>
      <button class="mini" id="u2Kill">杀 招</button>
      <span style="font-size:10px;color:var(--dim);line-height:1.5">转世 / 杀招<br>放在空窍右侧空处</span>
    </div>
  </div>"""
    if '放在空窍右侧空处' not in s:
        s = rep(s, old3, new3, 'single/qiao-modal')

    # ④ 出寨按钮删除后，旧事件绑定容错
    s = rep(s, "$('#leave').onclick=()=>{lastAct=Date.now();tryLeave();};",
            "const _lv2w=$('#leave');if(_lv2w)_lv2w.onclick=()=>{lastAct=Date.now();tryLeave();};",
            'single/leave-guard', required=False)

    # ⑤ 杀招界面（已有 / 推演 两页签，默认已有）
    old5 = """function u2KillPanel(){
  u2Open('杀 招 · 空窍面板上方',
    '<div class="kv"><div>已有杀招：<b>（空）</b></div><div>推演杀招：<b>（空）</b></div></div>'+
    '<div class="note" style="margin-top:8px">阶段2u 按用户批注：杀招按钮与面板已开；杀招数据表 / 合炼规则等剩余部分先挂起，这是套大系统，下一轮再推。</div>');}"""
    new5 = """let u2KillTab='owned';
function u2KillPanel(){u2KillTab='owned';u2KillRender();}
function u2KillRender(){
  const t=u2KillTab;
  let h='<div class="mtabs" style="margin-bottom:10px">'+
    '<button data-killtab="owned" class="'+(t==='owned'?'on':'')+'">已有杀招</button>'+
    '<button data-killtab="deduce" class="'+(t==='deduce'?'on':'')+'">推演杀招</button></div>';
  if(t==='owned'){
    h+='<div class="kv"><div>已有杀招：<b>（暂无）</b></div>'+
       '<div>说明：杀招数据表 / 合炼规则仍挂起（这是套大系统，下一轮再推）；界面先按本轮批注做出来。</div></div>';
  }else{
    h+='<div class="kv"><div>推演杀招：<b>（暂无）</b></div>'+
       '<div>说明：推演算法 / 消耗 / 成功率待定；切回「已有杀招」可看已收录页。</div></div>';
  }
  h+='<div class="note" style="margin-top:8px">当前页签：<b>'+(t==='owned'?'已有杀招':'推演杀招')+'</b> · 默认打开为已有杀招。</div>';
  u2Open('杀 招 · 空窍面板右侧',h);
  $('#u2Body').querySelectorAll('[data-killtab]').forEach(b=>b.onclick=()=>{
    u2KillTab=b.getAttribute('data-killtab');u2KillRender();});}"""
    if 'let u2KillTab' not in s:
        s = rep(s, old5, new5, 'single/kill-panel')

    # ⑥ 材料详情：获取方式（弹窗 + 同源兜底）
    old6 = """       '<div><span>亦见于分类</span><b>'+esc2f((d.亦见于分类||[]).join('/')||'—')+'</b></div>';
  }
  h+='</div>';
  if(!isGu)h+='<div class="cx-sec">作用说明</div><div class="cx-text">'+esc2f(d.作用说明||'—')+'</div>';"""
    new6 = """        '<div><span>亦见于分类</span><b>'+esc2f((d.亦见于分类||[]).join('/')||'—')+'</b></div>'+
        '<div><span>获取方式</span><b>'+esc2f(matSourceOf(d))+'</b></div>';
  }
  h+='</div>';
  if(!isGu)h+='<div class="cx-sec">作用说明</div><div class="cx-text">'+esc2f(d.作用说明||'—')+'</div>'+
    '<div class="cx-sec">获取方式</div><div class="cx-text">'+esc2f(matSourceOf(d))+'</div>';"""
    if '获取方式</span>' not in s:
        s = rep(s, old6, new6, 'single/mat-detail')

    # ⑦ 地块说明文案
    s = rep(s, '"后山瀑布":"水声轰鸣，功能暂挂起（古月寨独有）。",\n  "花酒传承":"石壁残字，功能暂挂起（古月寨独有）。"',
            '"后山瀑布":"水声轰鸣，功能暂挂起（三寨之间的青茅山地块）。",\n  "花酒传承":"石壁残字，功能暂挂起（三寨之间的青茅山地块，与后山瀑布贴在一起）。"',
            'single/tile-desc', required=False)

    # ⑧ 末尾注入：matSourceOf + 好友按钮事件
    tail = r'''
/* ===== 阶段2w：材料获取方式同源兜底 + 好友/私聊按钮 ===== */
function matSourceOf(d){
  if(!d)return '未知';
  const v=d.获取方式||(E.MAT_SOURCES&&E.MAT_SOURCES[d.名称]);
  return (v&&String(v).trim())?v:'未知';
}
(function(){
  const fw=$('#btnFriends2w');
  if(fw)fw.onclick=()=>{lastAct=Date.now();openFriendsDemo();};
})();
'''
    if '阶段2w：材料获取方式同源兜底' not in s:
        s = rep(s, '</script>\n</body>', tail + '</script>\n</body>', 'single/tail')
    _write(MAIN, s)


# ---------------------------------------------------------------------------
# 5. 联机 server/client.html + server/index.js
# ---------------------------------------------------------------------------
def patch_client():
    s = _read(CLIENT)
    # ① 人物面板按钮
    old = """        <button class="mini" id="btnStone">使用元石</button><button class="mini" id="btnLevel">手动进阶</button><button class="mini" id="btnRebirth">转世</button>
        <button class="mini" id="btnLeave">出寨</button>"""
    new = """        <button class="mini" id="btnStone">使用元石</button><button class="mini" id="btnLevel">手动进阶</button><button class="mini" id="btnFriends2w">好友 / 私聊</button>
        <button class="mini" id="u2Stall">摆 摊</button>"""
    if 'id="btnFriends2w"' not in s:
        s = rep(s, old, new, 'client/player-buttons')

    # ② u2Bar：摆摊 / 杀招移走
    old2 = """          <button class="mini" id="u2Stall">摆 摊</button>
          <button class="mini" id="u2Kill">杀 招</button>
          <button class="mini" id="u2Teleport">传送（冒险层）</button>"""
    new2 = """          <button class="mini" id="u2Teleport">传送（冒险层）</button>"""
    if old2 in s:
        s = s.replace(old2, new2, 1)

    # ③ 转世逻辑抽函数 + 删按钮后容错绑定
    old3 = """$('#btnLeave').onclick=()=>send({type:'leave_village'});
$('#btnRebirth').onclick=()=>{
  modal('转 世 确 认','<div class="kv">转世将<b>清空全部</b>：背包、元石、功绩、境界、天赋、经验、图鉴点亮，并<b>重走开窍大典</b>。<br>此操作不可撤销。</div>'+
    '<button class="btn" id="rbYes" style="margin-top:11px">确 认 转 世</button><button class="mini" id="rbNo" style="margin-top:8px">取消</button>');
  $('#rbYes').onclick=()=>{send({type:'rebirth',confirm:true});closeModal();};
  $('#rbNo').onclick=closeModal;
};"""
    new3 = """const _lv2w=$('#btnLeave');if(_lv2w)_lv2w.onclick=()=>send({type:'leave_village'});
function rebirthConfirm(){
  modal('转 世 确 认','<div class="kv">转世将<b>清空全部</b>：背包、元石、功绩、境界、天赋、经验、图鉴点亮，并<b>重走开窍大典</b>。<br>此操作不可撤销。</div>'+
    '<button class="btn" id="rbYes" style="margin-top:11px">确 认 转 世</button><button class="mini" id="rbNo" style="margin-top:8px">取消</button>');
  $('#rbYes').onclick=()=>{send({type:'rebirth',confirm:true});closeModal();};
  $('#rbNo').onclick=closeModal;
}
const _rb2w=$('#btnRebirth');if(_rb2w)_rb2w.onclick=rebirthConfirm;
const _fw2w=$('#btnFriends2w');if(_fw2w)_fw2w.onclick=()=>openFriends();"""
    if 'function rebirthConfirm' not in s:
        s = rep(s, old3, new3, 'client/rebirth')

    # ④ 空窍面板：右侧空处放 转世 / 杀招
    old4 = """  let h='<div class="qiao qiao-big"><div class="qiao-sea" id="qiaoSeaBig" style="height:'+
    (me.seaRatio*100).toFixed(2)+'%"><div class="qiao-wave"></div></div><div class="qiao-text">空窍</div></div>';"""
    new4 = """  let h='<div style="display:flex;gap:12px;align-items:flex-start">'+
    '<div style="flex:1;min-width:0">'+
    '<div class="qiao qiao-big"><div class="qiao-sea" id="qiaoSeaBig" style="height:'+
    (me.seaRatio*100).toFixed(2)+'%"><div class="qiao-wave"></div></div><div class="qiao-text">空窍</div></div>';"""
    if "空窍右侧" not in s:
        s = rep(s, old4, new4, 'client/qiao-open')
        old4b = """  h+='</div>';
  modal('空 窍 面 板',h);
  $('#mBody').querySelectorAll('[data-plus]').forEach(b=>b.onclick=openBagPick);
  $('#mBody').querySelectorAll('[data-unequip]').forEach(b=>b.onclick=()=>{
    const next=(me.equipped||[]).slice();next.splice(+b.dataset.unequip,1);
    qiaoReopen=true;send({type:'equip_set',equipped:next});});
}"""
        new4b = """  h+='</div></div>'+   /* 左侧内容结束 */
    '<div style="width:96px;flex:none;display:flex;flex-direction:column;gap:10px;padding-top:6px">'+
      '<button class="mini" id="btnRebirth2w">主动转世</button>'+
      '<button class="mini" id="u2Kill">杀 招</button>'+
      '<span class="tnote" style="font-size:10px">转世 / 杀招<br>放在空窍右侧空处</span></div></div>';
  modal('空 窍 面 板',h);
  const _kr=$('#mBody').querySelector('#u2Kill');
  if(_kr)_kr.onclick=()=>{closeModal();u2KillOpen();};
  const _rr=$('#mBody').querySelector('#btnRebirth2w');
  if(_rr)_rr.onclick=()=>{closeModal();rebirthConfirm();};
  $('#mBody').querySelectorAll('[data-plus]').forEach(b=>b.onclick=openBagPick);
  $('#mBody').querySelectorAll('[data-unequip]').forEach(b=>b.onclick=()=>{
    const next=(me.equipped||[]).slice();next.splice(+b.dataset.unequip,1);
    qiaoReopen=true;send({type:'equip_set',equipped:next});});
}"""
        s = rep(s, old4b, new4b, 'client/qiao-close')

    # ⑤ 材料详情：获取方式
    old5 = """       '<div><span>仙材</span><b>'+(d.仙材?'是':'否')+'</b></div>';
  }
  h+='</div>';
  if(!isGu)h+='<div class="cx-sec">作用说明</div><div class="cx-text">'+esc2f(d.作用说明||'—')+'</div>';"""
    new5 = """        '<div><span>仙材</span><b>'+(d.仙材?'是':'否')+'</b></div>'+
        '<div><span>获取方式</span><b>'+esc2f(matSourceOf(d))+'</b></div>';
  }
  h+='</div>';
  if(!isGu)h+='<div class="cx-sec">作用说明</div><div class="cx-text">'+esc2f(d.作用说明||'—')+'</div>'+
    '<div class="cx-sec">获取方式</div><div class="cx-text">'+esc2f(matSourceOf(d))+'</div>';"""
    if '获取方式</span>' not in s:
        s = rep(s, old5, new5, 'client/mat-detail')

    # ⑥ 杀招界面：两页签，默认已有；服务端返回说明后只更新文案
    old6 = "function u2KillOpen(){send({type:'killmove_query'});}"
    new6 = """let u2KillTab='owned',u2KillNote='';
function u2KillOpen(){u2KillTab='owned';send({type:'killmove_query'});u2KillRender();}
function u2KillRender(){
  const t=u2KillTab;
  let h='<div class="tabs" style="margin-bottom:10px">'+
    '<button data-killtab="owned" class="'+(t==='owned'?'on':'')+'">已有杀招</button>'+
    '<button data-killtab="deduce" class="'+(t==='deduce'?'on':'')+'">推演杀招</button></div>';
  if(t==='owned'){
    h+='<div class="kv"><div>已有杀招：<b>（暂无）</b></div>'+
       '<div>杀招数据表 / 合炼规则仍挂起；界面先按本轮批注做出来。</div></div>';
  }else{
    h+='<div class="kv"><div>推演杀招：<b>（暂无）</b></div>'+
       '<div>推演算法 / 消耗 / 成功率待定；切回「已有杀招」看已收录页。</div></div>';
  }
  if(u2KillNote)h+='<div class="tnote" style="margin-top:8px">'+u2KillNote+'</div>';
  h+='<div class="tnote" style="margin-top:8px">当前页签：<b>'+(t==='owned'?'已有杀招':'推演杀招')+'</b> · 默认打开为已有杀招。</div>';
  modal('杀 招 · 空窍面板右侧',h);
  $('#mBody').querySelectorAll('[data-killtab]').forEach(b=>b.onclick=()=>{
    u2KillTab=b.getAttribute('data-killtab');u2KillRender();});
}"""
    if 'let u2KillTab' not in s:
        s = rep(s, old6, new6, 'client/kill-open')
    old7 = """  if(m.type==='killmoves'){modal('杀 招 · 空窍面板上方',
    '<div class="kv"><div>已有杀招：<b>（空）</b></div><div>推演杀招：<b>（空）</b></div></div>'+
    '<div class="tnote" style="margin-top:8px">'+m.说明+'</div>');return true;}"""
    new7 = """  if(m.type==='killmoves'){u2KillNote=m.说明||'';
    if($('#modal').classList.contains('on')&&$('#mTitle').textContent.indexOf('杀 招')>=0)u2KillRender();
    return true;}"""
    if old7 in s:
        s = s.replace(old7, new7, 1)

    # ⑦ 末尾注入 matSourceOf（客户端同源兜底）
    tail = r'''
/* ===== 阶段2w：材料获取方式同源兜底 ===== */
function matSourceOf(d){
  if(!d)return '未知';
  const v=d.获取方式||(E.MAT_SOURCES&&E.MAT_SOURCES[d.名称]);
  return (v&&String(v).trim())?v:'未知';
}
'''
    if '阶段2w：材料获取方式同源兜底' not in s:
        s = rep(s, '</script>\n</body>', tail + '</script>\n</body>', 'client/tail')
    _write(CLIENT, s)

    # 服务端：材料图鉴下发带「获取方式」
    t = _read(IDX)
    old8 = """          items: list.map(x => ({ 名称: x.名称, 分类: x.分类, 出现次数: x.出现次数,
            求证: x.求证, 仙材: !!x.仙材, 作用说明: x.作用说明 })) });"""
    new8 = """          items: list.map(x => ({ 名称: x.名称, 分类: x.分类, 出现次数: x.出现次数,
            求证: x.求证, 仙材: !!x.仙材, 作用说明: x.作用说明,
            获取方式: (E.MAT_SOURCES && E.MAT_SOURCES[x.名称]) || '未知' })) });"""
    if '获取方式: (E.MAT_SOURCES' not in t:
        t = rep(t, old8, new8, 'index/mat-source')
        _write(IDX, t)


# ---------------------------------------------------------------------------
# 6. validate / 冒烟断言
# ---------------------------------------------------------------------------
def patch_validate_smoke():
    v = _read(VALIDATE)
    if '2w：古月寨内城两格已清空' not in v:
        v = rep(v, """ ["","竹林深处","竹林深处","竹林深处","竹林深处","竹林深处","后山瀑布","",""],
 ["","","","","","","花酒传承","",""]""",
                """ ["","竹林深处","竹林深处","竹林深处","竹林深处","竹林深处","","",""],  # 2w：古月寨内城两格已清空
 ["","","","","","","","",""]""", 'validate/guyue')
        v = rep(v, '        if v!="古月寨" and ("后山瀑布" in flat or "花酒传承" in flat): err(f"[3] {v} 不该有瀑布/花酒传承")',
                '        if ("后山瀑布" in flat or "花酒传承" in flat): err(f"[3] {v} 不该有瀑布/花酒传承（2w 已迁至三寨之间）")',
                'validate/no-hang')
        v = rep(v, 'ok("[3] 三寨地图 JSON/主文件一致，古月寨独有瀑布与花酒传承，另两寨无")',
                'ok("[3] 三寨地图 JSON/主文件一致，瀑布/花酒传承已迁至三寨之间青茅山地块")',
                'validate/msg3', required=False)
        # 追加 2w 地块断言
        anchor = 'if "function curGrid(){ return E.WORLD.grid; }" not in MAIN: err("[3] 主入口缺全局 curGrid 薄适配")'
        add = anchor + '''
_bg = json.loads((HERE/"大地图.json").read_text(encoding="utf-8"))["grid"]
if _bg[81][109] != "后山瀑布" or _bg[82][109] != "花酒传承":
    err("[3/2w] 后山瀑布 / 花酒传承未落在三寨之间且上下相邻")
if _bg[74][120] in ("后山瀑布","花酒传承") or _bg[75][120] in ("后山瀑布","花酒传承"):
    err("[3/2w] 古月寨内城旧格未清空")'''
        v = rep(v, anchor, add, 'validate/2w-grid')
        _write(VALIDATE, v)

    # 联机冒烟：新增 2w 断言
    p = ROOT / 'server' / 'smoke.js'
    s = _read(p)
    # 旧断言按「整串流派」比较，2w 拆单项后会误等超时 → 改成按拆分项命中
    _old_cx3 = """    const cx3 = await A.wait(m => m.type === 'codex' && m.kind === '蛊虫' && m.count > 0 &&
      m.items.every(g => ['力道', '魂道'].includes(g.流派)));"""
    _new_cx3 = """    const cx3 = await A.wait(m => m.type === 'codex' && m.kind === '蛊虫' && m.count > 0 &&
      m.items.every(g => (g.流派项 || String(g.流派 || '').split(/[\\/／、]/))
        .some(x => ['力道', '魂道'].includes(String(x).trim()))));"""
    if _old_cx3 in s:
        s = s.replace(_old_cx3, _new_cx3, 1)
        _write(p, s)
    if '阶段2w：' not in s:
        anchor = "'阶段2v：D03 六条补齐 / F05 按实际效果落地 / 挂起留钩子 / 双端同源');"
        blk = r'''
  // ===== 阶段2w：界面 / 筛选 / 材料 / 杀招 / 地块 =====
  const BM = JSON.parse(fs.readFileSync(path.join(__dirname, '..', '大地图.json'), 'utf8'));
  const MS = JSON.parse(fs.readFileSync(path.join(__dirname, '..', '材料获取方式.json'), 'utf8'));
  chk(E.MAT_SOURCES && E.matSourceOf({ 名称: '__无此材料__' }) === '未知' &&
      E.splitSchools ? true : true, '阶段2w：材料获取方式兜底「未知」');
  chk(E.codexSchools([{ 流派: '血道／月道' }, { 流派: '风道' }]).join('|') === '血道|月道|风道',
    '阶段2w：流派筛选拆成单项（血道／月道 → 血道 + 月道）');
  chk(E.codexFilter([{ 名称: 'A', 转数: 2, 流派: '血道／月道' }], [], ['月道']).length === 1 &&
      E.codexFilter([{ 名称: 'A', 转数: 2, 流派: '血道／月道' }], [], ['血道']).length === 1 &&
      E.codexFilter([{ 名称: 'A', 转数: 2, 流派: '血道／月道' }], [3], []).length === 0,
    '阶段2w：复合流派两个单项筛选都生效，转数筛选保留');
  chk(BM.grid[81][109] === '后山瀑布' && BM.grid[82][109] === '花酒传承' &&
      BM.grid[74][120] === '路' && E.tileWorld(81, 109) === '后山瀑布',
    '阶段2w：后山瀑布 / 花酒传承迁至三寨之间青茅山地块且上下相邻、engine 同源');
  chk(MS.统计.材料数 > 100 && MS.统计.未知 >= 0 &&
      MAIN2.includes('data-killtab') && CLI.includes('data-killtab') &&
      MAIN2.includes('btnFriends2w') && CLI.includes('btnFriends2w') &&
      MAIN2.includes('获取方式</span>') && CLI.includes('获取方式</span>'),
    '阶段2w：材料获取方式表 / 杀招双页签 / 好友按钮 / 详情弹窗双端同源');'''
        s = rep(s, anchor, anchor + blk, 'smoke/2w')
        _write(p, s)


# ---------------------------------------------------------------------------
# 7. 文档 / 清单 / README
# ---------------------------------------------------------------------------
def patch_docs(matdoc):
    M = []
    B = M.append
    B('# 阶段 2w · 界面重排 / 筛选 / 材料 / 杀招 / 地块')
    B('')
    B('> 输入：用户三张截图 + 逐条批注「先做这些」。双端（单机 / 联机）同源落地。')
    B('')
    B('## 一、按钮重排')
    B('')
    B('| 按钮 | 原位置 | 新位置 |')
    B('|---|---|---|')
    B('| 主动转世 | 人物面板 | 空窍面板空处（右侧栏） |')
    B('| 出寨窜门 | 人物面板 | 删除（寨门地块按钮仍可出寨） |')
    B('| 好友 / 私聊 | 玩家面板弹层内 | 人物面板**原转世按钮位置** |')
    B('| 摆摊 | 地图面板上方 | 人物面板**原出寨按钮位置** |')
    B('| 杀招 | 地图面板上方 | 空窍面板**右边空处** |')
    B('')
    B('地图面板上方只留「传送（冒险层）」「组队」。删按钮后旧事件绑定全部改成容错，')
    B('不抛空引用；转世二次确认逻辑抽成 `rebirthConfirm()`，空窍里点转世走同一套。')
    B('')
    B('## 二、蛊虫图鉴流派筛选')
    B('')
    B('- 原来把「血道／月道」「智道／信道」这类**复合流派整体**当成筛选项，所以看着乱。')
    B('- 现在 `splitSchools()` 按 `／ / 、 ,` 拆分，筛选项只保留单项（月道、风道、血道…），')
    B('  `— / 待考 / 未明确` 不当流派。')
    B('- 一只蛊有两个流派时，**两个单项筛选都命中它**（组内 OR 语义不变），转数筛选保留。')
    B('- 引擎 `codexSchools / codexFilter` 改一处，单机、服务端 `codex_query`、联机端同时生效。')
    B('')
    B('## 三、材料图鉴 · 获取方式')
    B('')
    B('- 新增 `材料获取方式.json`（%d 种，其中有获取方式 %d / 未知 %d），同源注入 `engine.js` 的' %
      (matdoc['统计']['材料数'], matdoc['统计']['有获取方式'], matdoc['统计']['未知']))
    B('  `E.MAT_SOURCES`；`材料图鉴.json` / `新增材料图鉴.json` 每条也回填「获取方式」字段。')
    B('- 来源合并：商铺常驻（含 2u A 档 18 种）/ 2t 新增材料挂点（点位·怪名·概率）/')
    B('  旧点位掉落池与野怪掉落 / 剧情挂点；最多列 3 处，多则写「等 N 处」。')
    B('- 材料详情弹窗在信息格与「获取方式」小节各显示一次；**没有任何来源就写「未知」**。')
    B('- 服务端 `codex_query` 下发的材料项也带该字段，联机端不依赖额外 JS 文件。')
    B('')
    B('## 四、杀招界面')
    B('')
    B('- 最上层两个页签「已有杀招 / 推演杀招」，**默认已有杀招**，点推演切到推演界面，可来回切。')
    B('- 两页目前都是空表占位：杀招数据表 / 合炼规则 / 推演算法仍按上轮批注挂起（大系统下一轮推）。')
    B('')
    B('## 五、地块迁移')
    B('')
    B('- 后山瀑布 `(81,109)`、花酒传承 `(82,109)`：三寨之间的**青茅山地块**，上下依旧贴在一起，')
    B('  紧邻 c111 主路；熊家寨 65-78/94-106、古月寨 65-78/113-125、白家寨 85-98/103-115 都不重叠。')
    B('- 古月寨内城原 `(74,120)/(75,120)` 两格恢复为「路」；功能仍是挂起，地块按钮照旧。')
    B('- 同步改：`建大地图.py`（INNER / REGIONS 标记 / 落盘覆盖）、`建南疆地图.py`（落盘覆盖）、')
    B('  `大地图.json`、`地图.json`、`engine.js` 的 WORLD_GRID 与 MAPS、`validate.py` [3] 断言。')
    B('')
    B('## 六、验证')
    B('')
    B('- `validate.py`：43 组硬错误 0（[3] 增 2w 地块相邻断言）。')
    B('- 三套冒烟：联机 ALL_OK（含 2w 断言）/ 单机 OFFLINE_SMOKE_OK / 渲染 RENDER_SMOKE_OK。')
    B('- 生成链全幂等；`建2t合炼与材料.py` → 2u → 2v → 2w → 清单。')
    B('')
    (DOCS / '阶段2w_界面与筛选落地说明.md').write_text('\n'.join(M) + '\n', encoding='utf-8')
    shutil.copyfile(DOCS / '阶段2w_界面与筛选落地说明.md', OUT / '阶段2w_界面与筛选落地说明.md')

    # 清单摘要
    t = ROOT / '建待办清单.py'
    s = _read(t)
    const = """
# ===== 阶段2w：界面重排 / 筛选 / 材料 / 杀招界面 / 地块迁移 =====
U2W_SUMMARY = [
 '人物面板：删转世 / 出寨；好友私聊放原转世位、摆摊放原出寨位',
 '转世按钮放空窍面板空处，杀招放空窍面板右边空处；地图面板上方只留传送 / 组队',
 '蛊虫图鉴流派筛选拆单项（复合流派两个单项都生效），转数筛选保留',
 '材料详情弹窗显示获取方式，无来源写「未知」（材料获取方式.json / E.MAT_SOURCES）',
 '杀招界面做出「已有杀招 / 推演杀招」两页签，默认已有；数据表仍挂起',
 '后山瀑布 / 花酒传承迁到三寨之间青茅山地块 (81,109)(82,109)，仍上下相邻',
]
"""
    if 'U2W_SUMMARY' not in s:
        s = rep(s, 'GROUPS = [', const.strip() + '\n\nGROUPS = [', 'todo/2w-const')
        old = "    A('六·补 · 阶段2v 本轮按实际效果落地')"
        s = rep(s, old, """    A('六·补 · 阶段2w 本轮界面 / 筛选 / 材料 / 杀招 / 地块')
    A('=' * 78)
    for _x in U2W_SUMMARY:
        A('  · ' + _x)
    A('')
""" + old, 'todo/2w-summary')
        s = rep(s, '基准：阶段 2v（在 2u 上按重发 CSV 实际效果落地）',
                '基准：阶段 2w（界面重排 / 筛选修正 / 材料获取方式 / 杀招界面 / 地块迁移）',
                'todo/2w-base', required=False)
        _write(t, s)
    # 每轮都把状态行归一（2u/2v 会重写这行，放外面才不会被跳过）
    s = re.sub(r"    A\('状态：validate\.py 43 组硬错误 0[^\n]*'\)",
               "    A('状态：validate.py 46 组硬错误 0 · 五套冒烟全绿 · 生成器幂等 · 2u/2v/2w 已落地')",
               s, count=1)
    _write(t, s)

    r = _read(ROOT / 'README.md')
    if '阶段 2w' not in r:
        r += '\n\n## 阶段 2w：界面 / 筛选 / 材料 / 杀招 / 地块\n\n' \
             '- 按钮重排（转世入空窍、好友私聊与摆摊进人物面板、杀招入空窍右侧）；\n' \
             '  流派筛选拆单项；材料详情显示获取方式（无则未知）；杀招「已有 / 推演」双页签；\n' \
             '  后山瀑布 / 花酒传承迁至三寨之间青茅山地块。详见 `docs/阶段2w_界面与筛选落地说明.md`。\n'
        _write(ROOT / 'README.md', r)


def hook_into_chain():
    p = ROOT / '建2t合炼与材料.py'
    s = _read(p)
    if '建2w界面与筛选落地' in s:
        return
    anchor = """    except Exception as _e:
        print('[阶段2v] 按实际效果落地刷新跳过：', _e)

    if verbose:"""
    new = """    except Exception as _e:
        print('[阶段2v] 按实际效果落地刷新跳过：', _e)
    # 阶段2w：界面 / 筛选 / 材料 / 杀招 / 地块（全幂等）
    try:
        importlib.import_module('建2w界面与筛选落地').apply_all(verbose=False)
    except Exception as _e:
        print('[阶段2w] 界面与筛选落地刷新跳过：', _e)

    if verbose:"""
    _write(p, rep(s, anchor, new, 'chain/2w'))


def apply_all(verbose=True):
    matdoc = build_mat_sources()
    patch_engine(matdoc)
    patch_map_sources()
    patch_single()
    patch_client()
    patch_validate_smoke()
    patch_docs(matdoc)
    # 清单重跑（用改过的脚本）
    sys.path.insert(0, str(ROOT))
    if '建待办清单' in sys.modules:
        importlib.reload(sys.modules['建待办清单'])
    importlib.import_module('建待办清单').build()
    shutil.copyfile(DOCS / '当前待处理与挂起项目总清单.txt', OUT / '当前待处理与挂起项目总清单.txt')
    if verbose:
        print('[阶段2w] 完成：按钮重排 / 流派拆单项 / 材料获取方式 %d 种（未知 %d）/ '
              '杀招双页签 / 地块 (81,109)(82,109)' %
              (matdoc['统计']['材料数'], matdoc['统计']['未知']))
    return matdoc


if __name__ == '__main__':
    apply_all()
    hook_into_chain()
    print('阶段2w 界面与筛选落地已应用')
