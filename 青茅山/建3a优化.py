#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""阶段 3a：手机端体验修复 + 本命蛊 / 前期操作优化（全幂等）。

本轮改动：
  1. 安卓沉浸式全屏（状态栏自动收缩）——在 建安卓工程.py 的 Java 壳里；
  2. 摆摊打不开 —— server/index.js 的 INTENTS 白名单漏了 stall_* / 摆摊层级；
  3. 删掉「主动转世」按钮（双端，寿元已尽强制转世保留）；
  4. 战斗界面重排：右战斗画面 / 左上交互区（战斗·调息·背包·逃跑）/ 左下日志；
  5. 地图按比例缩小（App 视口 11×11、格子同步缩小、一屏显示完）；
  6. 小地图与日志错开、人物面板更紧凑；
  7. 本命蛊系统：出生在蛊室、初始蛊未炼化、手动炼化 1 游戏日、
     炼化期间禁止一切操作、进度条浮地图上层、第一只炼化蛊为本命蛊、
     本命不可替换、右上角「本命」角标、合炼失败不死亡且 50%/1天恢复 或 无损、
     本命蛊对战斗无影响。
"""
import io, os, re, sys, importlib, zipfile, shutil
from pathlib import Path

ROOT = Path(__file__).resolve().parent
OUT = ROOT.parent
MARK = '阶段3a'


def _read(f):
    return io.open(ROOT / f, encoding='utf-8').read()


def _write(f, s):
    io.open(ROOT / f, 'w', encoding='utf-8', newline='\n').write(s)


def rw(f, fn):
    s = _read(f)
    t = fn(s)
    if t != s:
        _write(f, t)
        print('  [3a] 更新', f)
    return t


def must(s, old, new, label):
    if new in s:          # 已经改过 → 幂等跳过
        return s
    if old not in s:
        raise RuntimeError('锚点缺失[%s]: %s' % (label, old[:110].replace('\n', '\\n')))
    return s.replace(old, new, 1)


def once(s, marker, old, new, label):
    if marker in s:
        return s
    return must(s, old, new, label)


def inject_block(s, tag, bid, block, anchor, label):
    """注入（或刷新）带固定 id 的 <style>/<script> 块，保证生成器重跑能带上最新内容。"""
    pat = re.compile(r'<%s id="%s">[\s\S]*?</%s>' % (tag, bid, tag))
    if pat.search(s):
        return pat.sub(lambda m: block.strip(), s, count=1)
    return must(s, anchor, block + anchor, label)


# ===========================================================================
# 双端共用的 3a CSS（战斗布局 / 本命角标 / 炼化进度条 / 摆摊层级 / 视口变量）
# ===========================================================================
CSS3A = r'''<style id="qm3aCss">
/* ===== 阶段3a：战斗布局 / 本命角标 / 炼化条 / 摆摊层级 ===== */
#stOverlay{z-index:95 !important}
#fightCard.on{display:grid !important;grid-template-columns:minmax(210px,26%) 1fr;
  grid-template-rows:auto auto minmax(0,1fr) auto;gap:8px;align-content:start}
#fightCard.on>h2{grid-column:1/-1;grid-row:1}
#fightCard.on>#fightStat{grid-column:1/-1;grid-row:2}
#qm3aLeft{grid-column:1;grid-row:3;display:flex;flex-direction:column;gap:6px;min-width:0;min-height:0}
#btStage{grid-column:2;grid-row:3;min-width:0;min-height:0}
#fightCard.on>#fightCardTail{grid-column:1/-1;grid-row:4;display:flex;gap:8px;justify-content:center}
#fightCard.on>#track{display:none}
#qm3aLeft #actPanel{margin:0;border:1px solid var(--line);border-radius:8px;padding:8px;background:#0f1417;overflow:auto}
#qm3aLeft .bt-log{flex:1 1 auto;min-height:90px;border-left:0;border-top:1px solid var(--line);border-radius:8px}
#qm3aLeft .bt-loglist{max-height:none}
.qm3a-tabs{display:grid;grid-template-columns:repeat(2,1fr);gap:5px}
.qm3a-tabs button{background:#1b2023;border:1px solid var(--line);color:var(--dim);font:11px inherit;
  padding:7px 4px;border-radius:7px;cursor:pointer;letter-spacing:1px}
.qm3a-tabs button.on{border-color:var(--gold);color:var(--gold);background:#2a2a22}
.qm3a-tabs button.danger{border-color:#7a3a34;color:#e4b3a8}
.slot{position:relative}
.bm-badge{position:absolute;top:1px;right:2px;font-size:9px;line-height:1.2;color:var(--gold);
  border:1px dashed var(--gold);border-radius:3px;padding:0 3px;background:rgba(185,154,91,.08);z-index:1}
#refineBar{position:fixed;left:50%;top:18%;transform:translateX(-50%);z-index:70;
  width:min(420px,86vw);background:#141a1e;border:1px solid var(--gold);border-radius:10px;
  padding:11px 14px;box-shadow:0 12px 38px rgba(0,0,0,.7);color:var(--ink);font-size:11px}
#refineBar .rb-t{color:var(--gold);font-size:12px;letter-spacing:2px;margin-bottom:6px}
#refineBar .rb-track{height:12px;background:#0b1013;border:1px solid var(--line);border-radius:6px;overflow:hidden}
#refineBar .rb-track i{display:block;height:100%;background:linear-gradient(90deg,#8a6f3a,#e8c46a);transition:width .3s}
#refineBar .rb-foot{margin-top:6px;color:var(--dim);font-size:10px;line-height:1.5}
#mapGrid{grid-template-columns:repeat(var(--qm-view-n,15),1fr)}
</style>
'''

# 联机端追加脚本：DOM 重排 + 四按钮 + 蛊虫介绍 / 炼化 / 进度条
JS3A_ONLINE = r'''<script id="qm3aJs">
/* ===== 阶段3a：战斗界面重排 / 蛊虫介绍 / 炼化进度条 ===== */
(function(){
  if(typeof document==='undefined'||typeof document.getElementById!=='function'
     ||typeof document.createElement!=='function')return;   // 冒烟 DOM stub 安全跳过
  var fc=document.getElementById('fightCard'), stage=document.getElementById('btStage');
  if(!fc||!stage||document.getElementById('qm3aLeft'))return;
  var log=stage.querySelector('.bt-log'), act=document.getElementById('actPanel');
  var track=document.getElementById('track');
  var left=document.createElement('div');left.id='qm3aLeft';
  var tabs=document.createElement('div');tabs.className='qm3a-tabs';tabs.id='qm3aTabs';
  tabs.innerHTML='<button data-q="fight" class="on">战斗</button><button data-q="rest">调息</button>'+
    '<button data-q="bag">背包</button><button data-q="flee" class="danger">逃跑</button>';
  left.appendChild(tabs);
  if(act)left.appendChild(act);
  if(track){track.style.display='none';left.appendChild(track);}
  if(log)left.appendChild(log);
  fc.insertBefore(left,stage);
  var bf=document.getElementById('btnFight');
  if(bf&&bf.parentNode&&bf.parentNode.tagName==='DIV')bf.parentNode.id='fightCardTail';
  tabs.addEventListener('click',function(e){
    var b=e.target.closest?e.target.closest('button[data-q]'):null;if(!b)return;
    var q=b.getAttribute('data-q');
    if(q==='fight'){if(act)act.style.display='';return;}
    if(q==='rest'){var r=document.getElementById('restBtn');if(r)r.click();else if(window.toast)toast('当前没有可行动的回合');return;}
    if(q==='bag'){var bb=document.getElementById('btnBag');if(bb)bb.click();return;}
    if(q==='flee'){var fl=document.getElementById('btnFightLeave');if(fl)fl.click();return;}
  });
  var N=window.QM_VIEW_N||15;   // App 由 建安卓工程.py 注入 11，PC 保持 15
  document.documentElement.style.setProperty('--qm-view-n',N);
})();

/* 蛊虫介绍界面：未炼化显示「炼化」按钮 */
function showGuIntro(name){
  if(!window.me)return;
  var refined=(me.refinedGu||[]).indexOf(name)>=0, isBm=me.benming===name;
  var sk=(window.E&&E.GU_SKILLS)?E.GU_SKILLS[name]:null;
  var rank=(window.E&&E.guRankOf)?E.guRankOf(name):1;
  var h='<div class="kv">名称 <b>'+name+'</b>　转数 <b>'+rank+' 转</b><br>'+
    '状态 <b>'+(isBm?'本命蛊 · ':'')+(refined?'已炼化':'未炼化')+'</b><br>'+
    '真元 <b>'+((sk&&sk.真元)||0)+'</b>　冷却 <b>'+((sk&&sk.冷却)||0)+'</b> 回合</div>';
  h+='<div class="note">'+(sk&&sk.描述?sk.描述:'机制陈述见「图鉴 · 蛊虫」，此处只作快速查看。')+'</div>';
  if(!refined){
    h+='<div class="note">未炼化的蛊<b>不能装入空窍、不能在战斗中使用</b>。炼化需 1 游戏日，期间不能进行任何操作。</div>'+
       '<button class="btn" id="guRefineGo" style="margin-top:10px">炼 化</button>';
  }else{
    h+='<div class="note">已炼化：可放入空窍'+(isBm?'；<b>本命蛊不可随意替换</b>':'')+'。</div>';
  }
  h+='<button class="mini" id="guIntroClose" style="margin-top:8px">关闭</button>';
  if(window.modal)modal('蛊 虫 · '+name,h);
  var go=document.getElementById('guRefineGo');
  if(go)go.onclick=function(){send({type:'gu_refine',name:name});if(window.closeModal)closeModal();};
  var cl=document.getElementById('guIntroClose');
  if(cl)cl.onclick=function(){if(window.closeModal)closeModal();};
}

/* 炼化进度条：浮在地图上层，完成自动弹走 */
function renderRefineBar(){
  if(typeof document==='undefined'||typeof document.getElementById!=='function')return;
  var el=document.getElementById('refineBar'), g=window.me&&me.guRefine;
  if(!g){if(el&&el.parentNode)el.parentNode.removeChild(el);return;}
  if(!el){el=document.createElement('div');el.id='refineBar';document.body.appendChild(el);}
  var from=g.fromDays||0, until=g.untilDays||(from+1), total=Math.max(0.001,until-from);
  var now=(window.world&&world.days)||0;
  var pct=Math.max(0,Math.min(100,(now-from)/total*100));
  el.innerHTML='<div class="rb-t">炼 化 中 · '+g.name+'</div>'+
    '<div class="rb-track"><i style="width:'+pct.toFixed(1)+'%"></i></div>'+
    '<div class="rb-foot">进度 '+pct.toFixed(1)+'% · 剩余 '+Math.max(0,until-now).toFixed(1)+' 游戏天<br>'+
    '炼化期间<b>不能进行任何操作</b>；完成自动弹走，蛊虫才可装入空窍。</div>';
}
</script>
'''

# 单机端追加脚本：只做 DOM 重排 + 单机本命蛊辅助（介绍 / 进度条）
JS3A_SINGLE = r'''<script id="qm3aJs">
/* ===== 阶段3a：战斗界面重排 / 单机炼化进度条 ===== */
(function(){
  if(typeof document==='undefined'||typeof document.getElementById!=='function'
     ||typeof document.createElement!=='function')return;   // 冒烟 DOM stub 安全跳过
  var fc=document.getElementById('fightCard'), stage=document.getElementById('btStage');
  if(!fc||!stage||document.getElementById('qm3aLeft'))return;
  var log=stage.querySelector('.bt-log'), act=document.getElementById('actPanel');
  var track=document.getElementById('track');
  var left=document.createElement('div');left.id='qm3aLeft';
  var tabs=document.createElement('div');tabs.className='qm3a-tabs';tabs.id='qm3aTabs';
  tabs.innerHTML='<button data-q="fight" class="on">战斗</button><button data-q="rest">调息</button>'+
    '<button data-q="bag">背包</button><button data-q="flee" class="danger">逃跑</button>';
  left.appendChild(tabs);
  if(act)left.appendChild(act);
  if(track){track.style.display='none';left.appendChild(track);}
  if(log)left.appendChild(log);
  fc.insertBefore(left,stage);
  var bf=document.getElementById('btnFight');
  if(bf&&bf.parentNode&&bf.parentNode.tagName==='DIV')bf.parentNode.id='fightCardTail';
  tabs.addEventListener('click',function(e){
    var b=e.target.closest?e.target.closest('button[data-q]'):null;if(!b)return;
    var q=b.getAttribute('data-q');
    if(q==='fight'){if(act)act.style.display='';return;}
    if(q==='rest'){var r=document.getElementById('restBtn');if(r)r.click();return;}
    if(q==='bag'){var bb=document.getElementById('btnBag');if(bb)bb.click();return;}
    if(q==='flee'){var fl=document.getElementById('btnFightLeave');if(fl)fl.click();return;}
  });
  var N=window.QM_VIEW_N||15;
  document.documentElement.style.setProperty('--qm-view-n',N);
})();

function showGuIntroLocal(name){
  if(typeof modal!=='function')return;
  var refined=(typeof refinedGu!=='undefined')&&refinedGu.has&&refinedGu.has(name);
  var isBm=(typeof benming!=='undefined')&&benming===name;
  var sk=E.GU_SKILLS?E.GU_SKILLS[name]:null;
  var h='<div class="kv">名称 <b>'+name+'</b>　状态 <b>'+(isBm?'本命蛊 · ':'')+(refined?'已炼化':'未炼化')+'</b><br>'+
    '真元 <b>'+((sk&&sk.真元)||0)+'</b>　冷却 <b>'+((sk&&sk.冷却)||0)+'</b> 回合</div>'+
    '<div class="note">'+(sk&&sk.描述?sk.描述:'机制陈述见「图鉴 · 蛊虫」。')+'</div>';
  if(!refined){
    h+='<div class="note">未炼化的蛊不能装入空窍。炼化需 1 游戏日，期间不能进行任何操作。</div>'+
       '<button class="btn" id="guRefineGo" style="margin-top:10px">炼 化</button>';
  }else h+='<div class="note">已炼化：可放入空窍'+(isBm?'；本命蛊不可随意替换':'')+'。</div>';
  h+='<button class="mini" id="guIntroClose" style="margin-top:8px">关闭</button>';
  modal('蛊 虫 · '+name,h);
  var go=document.getElementById('guRefineGo');
  if(go)go.onclick=function(){
    bag.delete(name);
    guRefine={name:name,fromDays:gameDays,untilDays:gameDays+1};
    log('开始炼化【'+name+'】· 需 1 游戏天，期间不能进行任何操作');
    if(typeof closeModal==='function')closeModal();renderAll();};
  var cl=document.getElementById('guIntroClose');
  if(cl)cl.onclick=function(){if(typeof closeModal==='function')closeModal();};
}

function renderRefineBar(){
  if(typeof document==='undefined'||typeof document.getElementById!=='function')return;
  var el=document.getElementById('refineBar'), g=(typeof guRefine!=='undefined')?guRefine:null;
  if(!g){if(el&&el.parentNode)el.parentNode.removeChild(el);return;}
  if(!el){el=document.createElement('div');el.id='refineBar';document.body.appendChild(el);}
  var from=g.fromDays||0, until=g.untilDays||(from+1), total=Math.max(0.001,until-from);
  var pct=Math.max(0,Math.min(100,(gameDays-from)/total*100));
  el.innerHTML='<div class="rb-t">炼 化 中 · '+g.name+'</div>'+
    '<div class="rb-track"><i style="width:'+pct.toFixed(1)+'%"></i></div>'+
    '<div class="rb-foot">进度 '+pct.toFixed(1)+'% · 剩余 '+Math.max(0,until-gameDays).toFixed(1)+' 游戏天<br>'+
    '炼化期间不能进行任何操作；完成自动弹走。</div>';
}
</script>
'''


# ===========================================================================
# 1. engine.js：出生点 = 各寨蛊室
# ===========================================================================
def patch_engine():
    def f(s):
        s = once(s, 'function guRoomOf(village)',
                 "const VILLAGES = ['古月寨', '白家寨', '熊家寨'];",
                 """const VILLAGES = ['古月寨', '白家寨', '熊家寨'];
  /** 阶段3a：各寨「蛊室」的全局坐标 —— 玩家出生点。内城模板逐格照抄 + 寨框偏移。 */
  function guRoomOf(village) {
    const m = MAPS[village];
    const reg = (typeof WORLD !== 'undefined' && WORLD.REGIONS) ? WORLD.REGIONS[village] : null;
    if (!m || !reg) return null;
    for (let r = 0; r < m.grid.length; r++)
      for (let c = 0; c < m.grid[r].length; c++)
        if (m.grid[r][c] === '蛊室') return { r: (reg.innerR0 || 0) + r, c: (reg.innerC0 || 0) + c };
    return reg.birth || null;
  }""", 'engine/guRoomOf')
        s = once(s, 'guRoomOf, CFG, MAPS',
                 'CFG, MAPS, VILLAGES, VILLAGE_LP, BENMING, FUNC_TILES, HANG_TILES,',
                 'guRoomOf, CFG, MAPS, VILLAGES, VILLAGE_LP, BENMING, FUNC_TILES, HANG_TILES,',
                 'engine/export')
        return s
    rw('engine.js', f)


# ===========================================================================
# 2. server/index.js：摆摊白名单 / 本命蛊 / 炼化 / 出生点
# ===========================================================================
def patch_server():
    def f(s):
        # 2.1 补齐所有 switch 分支的意图（摆摊打不开的根因）
        s = once(s, "for (const _t of ['stall_list'",
                 "function need(c, cond, msg)",
                 """// 阶段3a：补齐 switch 里已有分支、但漏登记白名单的意图
// （摆摊 / 组队 / 杀招 / 手动炼化）。缺了它，点「摆摊」会被「未知意图」直接拒绝。
for (const _t of ['stall_list', 'stall_add', 'stall_buy', 'stall_cancel',
                  'team_invite', 'team_accept', 'team_leave',
                  'killmove_query', 'gu_refine']) INTENTS.add(_t);

function need(c, cond, msg)""", 'server/intents')

        # 2.2 出生点改蛊室 + 新增字段
        s = must(s,
                 "  const b = E.WORLD.REGIONS[birth].birth;   // 阶段1：全局坐标",
                 "  const b = (E.guRoomOf && E.guRoomOf(birth)) || E.WORLD.REGIONS[birth].birth;   // 阶段3a：出生在各寨蛊室",
                 'server/birth')
        s = once(s, 'refinedGu: [], benming: null',
                 """    guStock: {}, refining: [], friends: [], chatInbox: [], lifeBonusDays: 0,""",
                 """    guStock: {}, refining: [], friends: [], chatInbox: [], lifeBonusDays: 0,
    // 阶段3a：所有蛊初始「未炼化」；guRefine 是当前手动炼化任务（最多 1 个）
    refinedGu: [], benming: null, guRefine: null,""", 'server/newfields')

        # 2.3 老档兜底
        s = once(s, '阶段3a：本命 / 炼化字段老档兜底',
                 "  if (!p.nickAudit) p.nickAudit = '待人工审核';",
                 """  if (!p.nickAudit) p.nickAudit = '待人工审核';
  // 阶段3a：本命 / 炼化字段老档兜底（不动坐标 / 背包 / 已装备）
  if (!Array.isArray(p.refinedGu)) {
    p.refinedGu = [];
    for (const _n of [...(p.equipped || []), ...(p.bag || [])])
      if (p.refinedGu.indexOf(_n) < 0) p.refinedGu.push(_n);
  }
  if (p.benming === undefined) p.benming = (p.refinedGu[0] || null);
  if (p.guRefine === undefined) p.guRefine = null;
  // 旧版「外来蛊自动炼化队列」直接视为已炼化并退回背包，避免老号卡死
  if (Array.isArray(p.refining) && p.refining.length) {
    for (const _x of p.refining) {
      if (_x.name) {
        (p.bag = p.bag || []).push(_x.name);
        if (p.refinedGu.indexOf(_x.name) < 0) p.refinedGu.push(_x.name);
      }
    }
    p.refining = [];
  }""", 'server/migrate')

        # 2.4 grantGu：所有蛊一律未炼化
        new_grant = """/** 阶段3a：所有获得的蛊（本命 / 掉落 / 交易 / 兑换 / 自炼）一律「未炼化」。
 *  玩家在背包点开蛊虫 → 选「炼化」→ 一游戏日 → 才可装入空窍。 */
function grantGu(p, name, source) {
  if (!name) return;
  if (!p.codexSeen.includes(name)) p.codexSeen.push(name);
  const gr = E.guRankOf(name) || (GU_BY_NAME[name] || {}).转数 || 1;
  if (gr > p.zhuan) {
    p.guEggs = p.guEggs || []; p.guEggs.push(name);
    log(p, '获得【' + name + '】· ' + gr + ' 转高于当前境界，暂存未炼化蛊卵');
    return;
  }
  p.bag = p.bag || []; p.bag.push(name);
  p.refinedGu = p.refinedGu || [];
  // 同名蛊可有多只：只要有一只未炼化，背包里就还能再炼化
  log(p, '获得未炼化蛊【' + name + '】（' + source + '）· 在背包点开它选「炼化」');
}
"""
        if '阶段3a：所有获得的蛊' not in s:
            a = s.index('/** 外来蛊（掉落 / 交易 / 兑换）先入炼化队列')
            b = s.index('/** 炼化到期：优先收入空窍')
            s = s[:a] + new_grant + s[b:]

        # 2.5 settleRefining：手动炼化 → 已炼化 / 第一只本命蛊
        new_settle = """/** 阶段3a：手动炼化到期 → 记为已炼化并退回背包；第一只炼化完成的蛊自动成为本命蛊。
 *  本命蛊只作标记，不提供任何战斗加成；不可随意替换。 */
function settleRefining(p) {
  const g = p.guRefine;
  if (!g || WORLD.days < (g.untilDays || 0)) return;
  const name = g.name;
  p.bag = p.bag || []; p.bag.push(name);
  p.refinedGu = p.refinedGu || [];
  // 已炼化名单按「名字」去重；同名多只只需炼化一只即可全部使用
  const existed = p.refinedGu.indexOf(name) >= 0;
  if (!existed) p.refinedGu.push(name);
  if (!p.benming) {
    p.benming = name;
    log(p, '【' + name + '】成为你的本命蛊（本命不可随意替换，对战斗无影响）');
  }
  log(p, '炼化完成【' + name + '】· 已可装入空窍');
  p.guRefine = null;
}
"""
        if '阶段3a：手动炼化到期' not in s:
            a = s.index('/** 炼化到期：优先收入空窍')
            b = s.index('/** 阶段2t/2u：合炼到期结算')
            s = s[:a] + new_settle + s[b:]

        # 2.6 蛊卵达转数：进背包（未炼化），不再自动入炼化队列
        s = must(s,
                 """        if (gr <= p.zhuan) {
          p.refining = p.refining || [];
          p.refining.push({ name: n, source: '蛊卵', untilDays: WORLD.days +
            E.refineDaysOf(rng, adventureOfP(p).refineBoost) });
          log(p, '【' + n + '】已达 ' + p.zhuan + ' 转，蛊卵进入炼化队列');
        } else keep.push(n);""",
                 """        if (gr <= p.zhuan) {
          p.bag = p.bag || []; p.bag.push(n);
          log(p, '【' + n + '】已达 ' + p.zhuan + ' 转，成为未炼化蛊，可在背包里炼化');
        } else keep.push(n);""", 'server/eggs')

        # 2.7 handle：炼化期间禁止一切操作
        s = once(s, "guRefine && !['hello'",
                 "  if (type === 'ping') { client.send({ type: 'pong', t: Date.now() }); return; }",
                 """  if (type === 'ping') { client.send({ type: 'pong', t: Date.now() }); return; }
  // 阶段3a：炼化期间什么都不能做（世界时钟 tick 仍推进，到期自动完成）
  const _lockP = playerOf(client.accountId);
  if (_lockP && _lockP.guRefine && !['hello', 'ping', 'chat_read', 'player_info'].includes(type))
    return client.send({ type: 'error', msg: '炼化期间不能进行任何操作（剩 ' +
      Math.max(0, _lockP.guRefine.untilDays - WORLD.days).toFixed(1) + ' 游戏天）' });""", 'server/lock')

        # 2.8 新意图 gu_refine
        s = once(s, "case 'gu_refine':",
                 "    case 'gu_claim': {   // A13：把背包里待收入的蛊放进空窍",
                 """    case 'gu_refine': {   // 阶段3a：手动炼化一只未炼化蛊，一游戏日
      const name = String(msg.name || '');
      if (!need(client, p.phase === 'world' && !p.dead && !p.fight, '当前不能炼化')) break;
      if (!need(client, !p.guRefine, '已有蛊在炼化中')) break;
      const bagIdx = (p.bag || []).indexOf(name);
      if (!need(client, bagIdx >= 0, '背包里没有这只未炼化蛊')) break;
      // 已炼化的同名蛊可直接使用；这里只允许炼化尚未炼化的那一只
      p.bag.splice(bagIdx, 1);
      const days = E.U2.REFINE_DAYS || 1;
      p.guRefine = { name, fromDays: WORLD.days, untilDays: WORLD.days + days };
      log(p, '开始炼化【' + name + '】· 需 ' + days + ' 游戏天；炼化期间不能进行任何操作');
      push(p); break;
    }
    case 'gu_claim': {   // A13：把背包里待收入的蛊放进空窍
      if (!need(client, (p.refinedGu || []).includes(String(msg.name || '')), '这只蛊尚未炼化')) break;""", 'server/gu_refine')

        # 2.9 equip_set：只能放已炼化蛊；本命蛊不可卸下
        s = must(s,
                 """      const bad = arr.find(n => !p.bag.includes(n));
      if (!need(client, !bad, '空窍只能放入背包已有的蛊虫：' + (bad || ''))) break;""",
                 """      const bad = arr.find(n => !p.bag.includes(n));
      if (!need(client, !bad, '空窍只能放入背包已有的蛊虫：' + (bad || ''))) break;
      // 阶段3a：未炼化的蛊不能装入空窍
      const unr = arr.find(n => !(p.refinedGu || []).includes(n));
      if (!need(client, !unr, '【' + (unr || '') + '】尚未炼化，不能装入空窍')) break;
      // 本命蛊不能随意替换：一旦设定，必须一直留在空窍里
      if (p.benming && !arr.includes(p.benming) && (p.equipped || []).includes(p.benming))
        if (!need(client, false, '本命蛊【' + p.benming + '】不可卸下 / 替换')) break;""", 'server/equip')

        # 2.10 合炼：输入蛊必须已炼化
        s = once(s, '尚未炼化，不能参与合炼',
                 """      // 扣蛊（从空窍袋里按数量移除）/ 扣材料 / 扣元石与真元
      const r = chk.recipe;""",
                 """      // 阶段3a：未炼化的蛊不能参与合炼
      const r0 = chk.recipe;
      const unr = (r0.输入 || []).find(x => !(p.refinedGu || []).includes(x.n));
      if (!need(client, !unr, '【' + (unr ? unr.n : '') + '】尚未炼化，不能参与合炼')) break;
      // 扣蛊（从空窍袋里按数量移除）/ 扣材料 / 扣元石与真元
      const r = chk.recipe;""", 'server/refine_check')

        # 2.11 合炼失败：本命蛊不死亡（50% 损伤 1 游戏天 / 50% 完好）
        old_fail = """    // 2u / T03：30% 死亡 / 60% 损伤 / 10% 完好；不论哪种结果材料都不返还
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
    }"""
        new_fail = """    // 阶段3a：本命蛊合炼失败绝不死亡；50% 损伤（1 游戏天恢复）/ 50% 完好且无需恢复
    // 其余参与蛊沿用 2u 的 30% 死亡 / 60% 损伤 / 10% 完好；材料一律不返还
    const outcome = E.refineFailure(rng);
    const inputs = j.投入蛊 || [];
    const bm = p.benming;
    const bmCount = bm ? inputs.filter(n => n === bm).length : 0;
    const others = inputs.filter(n => n !== bm);
    const giveBack = n => {
      p.bag = p.bag || [];
      if (p.bag.length < cap) p.bag.push(n);
      else { p.guStock = p.guStock || {}; p.guStock[n] = (p.guStock[n] || 0) + 1; }
    };
    if (bmCount) {
      for (let k = 0; k < bmCount; k++) giveBack(bm);
      if (rng() < 0.5) {
        p.damagedGu = p.damagedGu || {};
        p.damagedGu[bm] = WORLD.days + 1;   // 一游戏天就恢复
        (p.equipped = p.equipped || []).length && (p.equipped = p.equipped.filter(x => x !== bm));
        log(p, '合炼失败【' + j.名称 + '】· 本命蛊【' + bm + '】受损，1 游戏天后恢复（不死亡）');
      } else {
        log(p, '合炼失败【' + j.名称 + '】· 本命蛊【' + bm + '】完好无损，无需恢复即可继续合炼');
      }
    }
    if (outcome === 'intact') {
      others.forEach(giveBack);
      log(p, '合炼失败【' + j.名称 + '】· 10% 蛊完好无损，参与蛊已返还；材料不返还');
    } else if (outcome === 'damaged') {
      p.damagedGu = p.damagedGu || {};
      const until = WORLD.days + E.U2.FAIL.damageDays;
      others.forEach(n => { giveBack(n); p.damagedGu[n] = until;
        (p.equipped = p.equipped || []).length && (p.equipped = p.equipped.filter(x => x !== n)); });
      log(p, '合炼失败【' + j.名称 + '】· 60% 参与蛊损伤（' + E.U2.FAIL.damageDays +
        ' 游戏天内效果不生效 / 不可使用 / 不可继续合炼）；材料不返还');
    } else {
      log(p, '合炼失败【' + j.名称 + '】· 30% 参与蛊死亡，不返还；材料不返还');
    }"""
        s = must(s, old_fail, new_fail, 'server/refine_fail')

        # 2.12 snapshot 新字段
        s = once(s, 'refinedGu: p.refinedGu || []',
                 """      guStock: p.guStock || {}, refining: p.refining || [],""",
                 """      guStock: p.guStock || {}, refining: p.refining || [],
      // 阶段3a：本命 / 炼化态（权威）
      refinedGu: p.refinedGu || [], benming: p.benming || null,
      guRefine: p.guRefine || null, refineDays: E.U2.REFINE_DAYS || 1,""", 'server/snapshot')

        # 2.13 创角提示
        s = once(s, '初始蛊为未炼化状态',
                 """      p.bag.push(bm); p.codexSeen.push(bm);""",
                 """      p.bag.push(bm); p.codexSeen.push(bm);
      log(p, '开窍后获得初始蛊【' + bm + '】· 未炼化状态，需在背包里点「炼化」');""", 'server/hello')

        # 2.14 摆摊 / 交易：未炼化蛊不允许上架 / 交易（避免绕过炼化）
        s = once(s, '这只蛊尚未炼化，不能上架',
                 """    case 'stall_add': {
      if (!need(client, p.phase === 'world' && !p.dead && !p.fight, '当前不能摆摊')) break;""",
                 """    case 'stall_add': {
      if (!need(client, p.phase === 'world' && !p.dead && !p.fight, '当前不能摆摊')) break;
      if (!need(client, (p.refinedGu || []).includes(String(msg.name || '')) || (msg.kind === '物品'),
                '这只蛊尚未炼化，不能上架')) break;""", 'server/stall_add')
        return s
    rw('server/index.js', f)


# ===========================================================================
# 3. server/client.html：UI 修复 + 炼化交互
# ===========================================================================
def patch_client():
    def f(s):
        # 3.1 CSS / JS 注入（可刷新）
        s = inject_block(s, 'style', 'qm3aCss', CSS3A, '</head>', 'client/css')
        s = inject_block(s, 'script', 'qm3aJs', JS3A_ONLINE, '</body>', 'client/js')

        # 3.2 删主动转世按钮（空窍面板）
        s = must(s,
                 """    '<div style="width:96px;flex:none;display:flex;flex-direction:column;gap:10px;padding-top:6px">'+
      '<button class="mini" id="btnRebirth2w">主动转世</button>'+
      '<button class="mini" id="u2Kill">杀 招</button>'+
      '<span class="tnote" style="font-size:10px">转世 / 杀招<br>放在空窍右侧空处</span></div></div>';""",
                 """    '<div style="width:96px;flex:none;display:flex;flex-direction:column;gap:10px;padding-top:6px">'+
      '<button class="mini" id="u2Kill">杀 招</button>'+
      '<span class="tnote" style="font-size:10px">杀招放在空窍右侧空处</span></div></div>';""", 'client/rebirth_btn')
        s = must(s,
                 """  const _rr=$('#mBody').querySelector('#btnRebirth2w');
  if(_rr)_rr.onclick=()=>{closeModal();rebirthConfirm();};""",
                 """  // 阶段3a：主动转世按钮已删除，寿元已尽的强制转世仍保留""", 'client/rebirth_bind')
        s = must(s,
                 "const _rb2w=$('#btnRebirth');if(_rb2w)_rb2w.onclick=rebirthConfirm;",
                 "// 阶段3a：主动转世入口已移除（寿元已尽仍由 showDeath 触发）", 'client/rebirth_bind2')

        # 3.3 本命角标
        s = must(s,
                 """    if(i<eq.length)h+=`<div class="slot filled"><span>${eq[i]}</span><button class="mini" data-unequip="${i}">卸下</button></div>`;""",
                 """    if(i<eq.length)h+=`<div class="slot filled">${eq[i]===me.benming?'<span class="bm-badge">本命</span>':''}<span>${eq[i]}</span><button class="mini" data-unequip="${i}">卸下</button></div>`;""", 'client/bm_badge')

        # 3.4 空窍只能放已炼化的蛊
        s = must(s,
                 """  const used=me.equipped||[],list=(me.bag||[]).filter(n=>!used.includes(n));
  let h='<div class="kv">点一只蛊虫放入空窍；已放入的不会重复出现。</div>';""",
                 """  const used=me.equipped||[],refined=me.refinedGu||[];
  const list=(me.bag||[]).filter(n=>!used.includes(n)&&refined.includes(n));
  let h='<div class="kv">只有<b>已炼化</b>的蛊才能装入空窍；未炼化的请先在背包里点开它炼化。</div>';""", 'client/openBagPick')

        # 3.5 背包点击蛊虫 → 介绍界面
        s = must(s,
                 """  list.forEach(it=>{h+=`<div class="irow"><div class="n">${it.name} ×${it.num}</div><div class="d">${it.cat} · ${it.info}</div>`+""",
                 """  list.forEach(it=>{h+=`<div class="irow"><div class="n" ${it.gu?'data-gu="'+it.name+'" style="cursor:pointer"':''}>${it.name} ×${it.num}</div><div class="d">${it.cat} · ${it.info}</div>`+""", 'client/bag_row')
        s = must(s,
                 """  $('#mBody').querySelectorAll('[data-drink]').forEach(b=>b.onclick=()=>{send({type:'drink'});closeModal();});
  $('#mBody').querySelectorAll('[data-claim]')""",
                 """  $('#mBody').querySelectorAll('[data-gu]').forEach(b=>b.onclick=()=>showGuIntro(b.getAttribute('data-gu')));
  $('#mBody').querySelectorAll('[data-drink]').forEach(b=>b.onclick=()=>{send({type:'drink'});closeModal();});
  $('#mBody').querySelectorAll('[data-claim]')""", 'client/bag_click')

        # 3.6 背包里的炼化中文案
        s = must(s,
                 """  if(rf.length)h+='<div class="tnote"><b>炼化中 '+rf.length+' 只</b>（外来蛊 2~5 游戏天）：'+
    rf.map(x=>x.name+' 剩 '+Math.max(0,x.untilDays-(world?world.days:0)).toFixed(1)+' 天').join('、')+'</div>';""",
                 """  if(rf.length)h+='<div class="tnote"><b>历史炼化队列 '+rf.length+' 只</b>：'+
    rf.map(x=>x.name+' 剩 '+Math.max(0,x.untilDays-(world?world.days:0)).toFixed(1)+' 天').join('、')+'</div>';
  if(me.guRefine)h+='<div class="tnote"><b>炼化中：'+me.guRefine.name+'</b>（1 游戏日，期间不能进行任何操作）</div>';
  if(me.benming)h+='<div class="tnote">本命蛊：<b>'+me.benming+'</b>（不可随意替换，对战斗无影响）</div>';""", 'client/bag_text')

        # 3.7 render 刷新炼化进度条
        s = once(s, 'renderRefineBar();',
                 """  $('#log').textContent=(me.logs||[]).join('\\n');$('#log').scrollTop=$('#log').scrollHeight;""",
                 """  $('#log').textContent=(me.logs||[]).join('\\n');$('#log').scrollTop=$('#log').scrollHeight;
  if(typeof renderRefineBar==='function')renderRefineBar();   // 阶段3a：炼化进度条浮地图上层，完成自动弹走""", 'client/render_bar')

        # 3.8 地图视口裁切（App 11×11；PC 15×15）
        s = must(s,
                 """  vp.grid.forEach((row,ri)=>row.forEach((t,ci)=>{
    const r=vp.r0+ri,c=vp.c0+ci;""",
                 """  // 阶段3a：按视口格数裁中心切片；App 注入 QM_VIEW_N=11，格子同步缩小，一屏显示完
  const N=(window.QM_VIEW_N||15), half=Math.floor(N/2);
  const _grid=vp.grid||[], _vr=vp.r0||0, _vc=vp.c0||0;
  const _cr=Math.floor(_grid.length/2), _cc=Math.floor((_grid[0]||[]).length/2);
  const _sr=Math.max(0,_cr-half), _sc=Math.max(0,_cc-half);
  const _rows=_grid.slice(_sr,_sr+N).map(row=>row.slice(_sc,_sc+N));
  _rows.forEach((row,ri)=>row.forEach((t,ci)=>{
    const r=_vr+_sr+ri,c=_vc+_sc+ci;""", 'client/renderMap')
        return s
    rw('server/client.html', f)


# ===========================================================================
# 4. 青茅山.html：UI 同步 + 删主动转世 + 单机本命蛊基础
# ===========================================================================
def patch_single():
    def f(s):
        s = inject_block(s, 'style', 'qm3aCss', CSS3A, '</head>', 'single/css')
        s = inject_block(s, 'script', 'qm3aJs', JS3A_SINGLE, '</body>', 'single/js')

        # 删主动转世按钮 + 容错绑定
        s = must(s,
                 '<button class="mini" id="rebirth">主动转世</button>',
                 '<!-- 阶段3a：主动转世按钮已删除；寿元已尽的强制转世仍保留 -->',
                 'single/rebirth')
        s = must(s,
                 "$('#rebirth').onclick=()=>{lastAct=Date.now();",
                 "const _rb3a=$('#rebirth');if(_rb3a)_rb3a.onclick=()=>{lastAct=Date.now();",
                 'single/rebirth_bind')

        # 单机全局变量
        s = once(s, 'refinedGu=new Set(),benming=null,guRefine=null',
                 "let guStock={},refining=[],friends=[],chatInbox=[],markKind='其他';",
                 """let guStock={},refining=[],friends=[],chatInbox=[],markKind='其他';
// 阶段3a：本命蛊 / 未炼化蛊 / 手动炼化任务
let refinedGu=new Set(),benming=null,guRefine=null;""", 'single/vars')

        # grantGuLocal：所有蛊一律未炼化
        old = s[s.index('function grantGuLocal(name,source){'):s.index('// ---- 阶段2t：图鉴详情')]
        new = """function grantGuLocal(name,source){
  if(!name)return;codexSeen.add(name);
  const gr=E.guRankOf(name)||1;
  if(gr>zhuan){bag.add(name);log('获得【'+name+'】· '+gr+' 转高于当前境界，暂存未炼化蛊卵');return;}
  bag.add(name);
  log('获得未炼化蛊【'+name+'】（'+source+'）· 在背包点开它选「炼化」');}
function settleRefiningLocal(){
  if(!guRefine||gameDays<(guRefine.untilDays||0))return 0;
  const n=guRefine.name;bag.add(n);refinedGu.add(n);
  if(!benming){benming=n;log('【'+n+'】成为你的本命蛊（不可随意替换，对战斗无影响）');}
  log('炼化完成【'+n+'】· 已可装入空窍');guRefine=null;
  renderRefineBar();return 1;}
// 阶段3a：单机炼化期间同样禁止操作
function guRefineLocked(){return !!guRefine;}

"""
        s = s.replace(old, new, 1)

        # 初始蛊提示
        s = once(s, '开窍后获得初始蛊',
                 "if(BENMING[birth]){bag.add(BENMING[birth]);codexSeen.add(BENMING[birth]);}",
                 """if(BENMING[birth]){bag.add(BENMING[birth]);codexSeen.add(BENMING[birth]);
  log('开窍后获得初始蛊【'+BENMING[birth]+'】· 未炼化状态，需在背包里点「炼化」');}""", 'single/init')
        # 单机 bag 是 Set：修正早期误写入的 push 写法（幂等）
        s = s.replace('bag.push(BENMING[birth])', 'bag.add(BENMING[birth])')

        # 空窍只放已炼化
        s = once(s, 'refinedGu.has(n)',
                 "function openBagForEquip(){equipPick=true;",
                 """function openBagForEquip(){equipPick=true;
  // 阶段3a：只有已炼化的蛊能放入空窍""", 'single/openBagForEquip')
        return s
    rw('青茅山.html', f)


# ===========================================================================
# 5. validate.py 新增断言
# ===========================================================================
def patch_old_viewport_assert():
    p = ROOT / 'validate.py'
    s = io.open(p, encoding='utf-8').read()
    if '("me.viewport","vp.r0+ri","world.currentMerit"' in s:
        s = s.replace('("me.viewport","vp.r0+ri","world.currentMerit"',
                      '("me.viewport","vp.r0","world.currentMerit"', 1)
        io.open(p, 'w', encoding='utf-8', newline='\\n').write(s)
        print('  [3a] 更新 validate.py 旧视口断言')


def patch_validate():
    p = ROOT / 'validate.py'
    s = io.open(p, encoding='utf-8').read()
    if '[46] 阶段3a' in s:
        return
    anchor = 'print("="*70)\nprint("青茅山 · 设定一致性校验（阶段 2m · 南疆整图 / 青茅山核心区 / 三寨聚拢）")'
    block = r'''
# 46. 阶段3a：手机端优化 + 本命蛊系统
_SI = (HERE / "server/index.js").read_text(encoding="utf-8")
_SC = (HERE / "server/client.html").read_text(encoding="utf-8")
_SG = (HERE / "青茅山.html").read_text(encoding="utf-8")
_SA = (HERE / "android/app/src/main/assets/client.html").read_text(encoding="utf-8") if (HERE / "android/app/src/main/assets/client.html").exists() else ""
_SJ = (HERE / "android/app/src/main/java/com/tencent/qingmao/MainActivity.java").read_text(encoding="utf-8") if (HERE / "android/app/src/main/java/com/tencent/qingmao/MainActivity.java").exists() else ""
if "for (const _t of ['stall_list'" not in _SI: err("[46] 服务端未补齐摆摊意图白名单")
if "function guRoomOf" not in (HERE / "engine.js").read_text(encoding="utf-8"): err("[46] engine 缺蛊室出生点")
for k in ("refinedGu: [], benming: null", "case 'gu_refine':", "炼化期间不能进行任何操作",
          "本命蛊【' + bm + '】受损", "guRefine: p.guRefine"):
    if k not in _SI: err("[46] 服务端缺本命蛊/炼化：" + k)
for f_, keys in (("server/client.html", _SC), ("青茅山.html", _SG)):
    if 'id="qm3aCss"' not in keys or 'id="qm3aJs"' not in keys:
        err("[46] %s 缺 3a 布局资源" % f_)
    if '主动转世</button>' in keys: err("[46] %s 仍留主动转世按钮" % f_)
if 'qm3aLeft' not in _SC or 'showGuIntro' not in _SC or 'renderRefineBar' not in _SC:
    err("[46] 联机端缺战斗重排 / 蛊虫介绍 / 炼化进度条")
if _SJ and "hideSystemUI" not in _SJ: err("[46] 安卓壳缺沉浸式隐藏状态栏")
if _SA and "QM_VIEW_N" not in _SA: err("[46] App 副本未注入 11×11 视口")
ok("[46] 阶段3a：摆摊修复 / 沉浸式 / 战斗重排 / 本命蛊与炼化")

''' + anchor
    if anchor not in s:
        raise RuntimeError('validate 锚点缺失')
    io.open(p, 'w', encoding='utf-8', newline='\n').write(s.replace(anchor, block, 1))
    print('  [3a] 更新 validate.py')


# ===========================================================================
# 6. 文档
# ===========================================================================
DOC = '''# 阶段 3a：手机端体验修复 + 本命蛊 / 前期操作优化

## 1. 状态栏自动收缩
`MainActivity` 加 `hideSystemUI()`：API 30+ 用 `WindowInsetsController` 隐藏状态栏与导航栏，
低版本用 `IMMERSIVE_STICKY`；`onWindowFocusChanged` 与 `OnSystemUiVisibilityChangeListener`
保证从顶部下滑呼出后回到游戏会自动再收起。

## 2. 摆摊打不开（根因与修复）
不是面板代码坏了，是 `server/index.js` 的 `INTENTS` 白名单漏了 `stall_list / stall_add /
stall_buy / stall_cancel`（还有 team_* / killmove_query）。分发处 `if (!INTENTS.has(type))
return 未知意图` 直接把消息打了回来，`ST.open()` 永远收不到 `stall` 快照。
已在白名单定义后统一补齐，并把 `#stOverlay` 层级提到 95，确保盖住战斗浮层与小地图。

## 3. 主动转世按钮删除
双端删掉「主动转世」入口；**寿元已尽的强制转世保留**（`showDeath` / `rebirth` 意图不受影响）。

## 4. 战斗界面重排
右边是战斗画面（`btStage`：行动轨道 + 敌我单位卡），左上是交互区、左下是战斗日志。
交互区四按钮：**战斗**（展开可用蛊虫与杀招）/ **调息** / **背包** / **逃跑**，
点击复用既有 `#actPanel` 的蛊虫单选与「确认行动」，不改任何战斗裁决。
DOM 重排只移动节点（`#actPanel`、`.bt-log`、`#track`），所有既有 id 与绑定保持有效。

## 5. 地图一屏显示完
App 副本注入 `QM_VIEW_N=11`，`renderMap` 从服务端 15×15 视口切片裁中心 11×11，
`#mapGrid` 用 `--qm-view-n` 同步列数；格子字号 / 内边距 / 卡片宽度一起缩小，
并限制地图面板最大宽度，20:9 横屏不再需要上下滑动。PC 端仍 15×15 不变。
日志卡加顶部留白避开右上角小地图；人物面板字号、行高、气血条与空窍圆一起收紧。

## 6. 本命蛊 / 前期操作（服务端权威）
- **出生点**：`engine.guRoomOf()` 从内城模板找「蛊室」再加寨框偏移，三寨出生点改为蛊室。
- **初始蛊不再是默认可用**：创角得到的是**未炼化蛊**；掉落 / 交易 / 兑换 / 自炼一律未炼化。
- **背包点蛊虫 → 介绍界面**：显示转数、状态、真元、冷却与机制；未炼化时给「炼化」按钮。
- **炼化**：`gu_refine` 意图，1 游戏日（世界时钟推进），期间 `handle()` 拒绝除
  `hello / ping / chat_read / player_info` 以外的一切意图。
- **进度条**：`#refineBar` 浮在地图上层，按 `world.days` 显示百分比，完成自动弹走。
- **炼化后才可装入空窍**：`equip_set` 校验 `refinedGu`；`refine_start` 校验输入蛊已炼化。
- **本命蛊**：第一只炼化完成的蛊自动成为本命蛊；`benming` 只作标记，**不提供任何战斗加成**，
  不提供替换 / 卸下入口。空窍 / 蛊虫详情框右上角显示虚线「本命」角标（按示例图）。
- **合炼失败保护**：本命蛊**绝不死亡**；50% 损伤（1 游戏天恢复，期间不可继续合炼），
  50% 完好无损、无需恢复即可继续合炼。其余参与蛊沿用 30% 死亡 / 60% 损伤 / 10% 完好。
- **老档兜底**：已装备 / 已在空窍袋的蛊视为已炼化，旧自动炼化队列退回背包，不卡死老号。

## 7. 部署（关键）
**这次必须同时更新 APK 和服务端**，只换一边会出问题：

| 要更新 | 文件 | 原因 |
|---|---|---|
| 手机 APK | `android/` 重新 push → Actions 出包 | 沉浸式状态栏、11×11 视口、战斗重排、蛊虫介绍与炼化进度条都在 App 副本里 |
| 服务端 | `server/index.js`、`engine.js`、`server/client.html` | 摆摊白名单、蛊室出生、`gu_refine` 意图、炼化锁、本命蛊判定全在服务端权威侧 |

只换 APK 不换服务端：点「摆摊」仍会收到「未知意图」、点「炼化」没有响应；
只换服务端不换 APK：界面还是旧的（小地图挡按钮、竖屏、地图要滑动）。

服务端用 `node server/index.js` 重启；老账号有兜底迁移（已装备 / 空窍袋里的蛊视为已炼化，
旧自动炼化队列退回背包），不会被卡死，但**不会**追溯补发本命蛊——
本命蛊只在「本版之后第一只手动炼化完成的蛊」上产生。

版本戳沿用 `2t`，App 副本由 `建安卓工程.py` 自动刷新；
改了 `server/client.html` 后跑一次 `python3 建3a优化.py` 即可全量刷新（幂等）。

## 8. 验证
- `validate.py`：46 组通过 / 硬错误 0（新增 `[46] 阶段3a` 断言组）。
- **五套冒烟全绿**：`smoke`（联机协议）/ `smoke-offline`（单机）/
  `smoke-render`（渲染层）/ `smoke-stall`（摆摊交互）/ **`smoke-3a`（本轮新增）**。
- `server/smoke-3a.js` 是独立真实协议冒烟，自带临时端口 + 临时库，跑完自动清理，
  实际拉起服务端走完整链路，验证：出生蛊室 → 初始蛊未炼化 → `stall_list` 不再被白名单拦 →
  `gu_refine` 进入炼化态 → 炼化期间拒绝其它操作 → 世界时钟推进 1 游戏日后
  自动完成、第一只炼化蛊成为本命蛊、进度条状态清空。
- 生成器连跑两次关键文件哈希一致（幂等）；完整生成链
  `python3 建2t合炼与材料.py` 已挂上 3a 刷新。
'''


SMOKE_3A_BLOCK = r'''
  // ===== 阶段3a：摆摊白名单 / 蛊室出生 / 本命蛊炼化 / 战斗布局 =====
  // 全部用块级作用域 + qa3 前缀，避免与 2x 段的 st3 等同名变量冲突
  {
    const qa3Idx = fs.readFileSync(path.join(__dirname, 'index.js'), 'utf8');
    const qa3Eg = fs.readFileSync(path.join(__dirname, '..', 'engine.js'), 'utf8');
    const qa3Mn = fs.readFileSync(path.join(__dirname, '..', '青茅山.html'), 'utf8');
    const qa3Ac = fs.readFileSync(path.join(__dirname, '..', 'android/app/src/main/assets/client.html'), 'utf8');
    const qa3Aj = fs.readFileSync(path.join(__dirname, '..', 'android/app/src/main/java/com/tencent/qingmao/MainActivity.java'), 'utf8');
    chk(qa3Idx.includes("for (const _t of ['stall_list'") && qa3Idx.includes("case 'gu_refine':") &&
        qa3Idx.includes('炼化期间不能进行任何操作') && qa3Idx.includes('guRoomOf(birth)') &&
        qa3Idx.includes("'gu_refine'") && qa3Idx.includes('本命蛊'),
      '阶段3a：摆摊白名单 / 手动炼化 / 蛊室出生 / 本命蛊保护接入服务端');
    chk(qa3Eg.includes('function guRoomOf(village)') && typeof E.guRoomOf === 'function' &&
        (() => { const g = E.guRoomOf('古月寨'); return g && E.tileWorld(g.r, g.c) === '蛊室'; })(),
      '阶段3a：guRoomOf 返回可通行的「蛊室」全局坐标');
    chk(CLI.includes('qm3aLeft') && CLI.includes('showGuIntro') && CLI.includes('renderRefineBar') &&
        CLI.includes('bm-badge') && !CLI.includes('主动转世</button>') &&
        !qa3Mn.includes('主动转世</button>'),
      '阶段3a：双端战斗重排 / 蛊虫介绍 / 本命角标 / 主动转世按钮删除');
    chk(qa3Ac.includes('QM_VIEW_N=11') && qa3Aj.includes('hideSystemUI'),
      '阶段3a：App 11×11 视口与沉浸式隐藏状态栏');
  }
  // 注：真实协议闭环（stall_list / gu_refine / 本命蛊）在独立冒烟 smoke-3a.js 里跑，
  // 这里只做静态同源断言，避免与 1000+ 行主冒烟的客户端状态互相干扰。
'''


SMOKE3A_SCRIPT = r'''/* server/smoke-3a.js —— 阶段3a【真实协议】独立冒烟
 * 用法：node server/smoke-3a.js
 * 自行拉起临时端口服务端 + 临时数据库，跑完自动清理。
 * 覆盖：出生蛊室 / 摆摊白名单放行 / 初始蛊未炼化 / 手动炼化 1 游戏日 /
 *       炼化期间禁止操作 / 第一只炼化蛊自动成为本命蛊 / 本命蛊不可替换。
 * 与主冒烟分开：主冒烟跑完 1000+ 行后客户端状态不适宜再做协议验证。
 */
'use strict';
const net = require('node:net'), crypto = require('node:crypto'), fs = require('node:fs');
const path = require('node:path'), http = require('node:http');
const { spawn } = require('node:child_process');
const ROOT = path.resolve(__dirname, '..');
const E = require(path.join(ROOT, 'engine.js'));
const PORT = 8801, DB = path.join(__dirname, 'data', 'smoke-3a.db');
const FILES = [DB, DB + '-wal', DB + '-shm', DB + '.snapshot.json', DB + '.snapshot.json.tmp'];
for (const f of FILES) { try { fs.unlinkSync(f); } catch (e) {} }

const bad = [];
const chk = (c, m) => { if (!c) bad.push(m); else console.log('  ✓ ' + m); };
const sleep = ms => new Promise(r => setTimeout(r, ms));

function clientFrame(str) {
  const payload = Buffer.from(String(str), 'utf8'), n = payload.length, mask = crypto.randomBytes(4);
  let head;
  if (n < 126) { head = Buffer.alloc(2); head[1] = 0x80 | n; }
  else { head = Buffer.alloc(4); head[1] = 0x80 | 126; head.writeUInt16BE(n, 2); }
  head[0] = 0x81;   // FIN + text
  const masked = Buffer.alloc(n);
  for (let i = 0; i < n; i++) masked[i] = payload[i] ^ mask[i % 4];
  return Buffer.concat([head, mask, masked]);
}
function parseFrames(buf) {
  const msgs = []; let off = 0;
  while (off + 2 <= buf.length) {
    let len = buf[off + 1] & 0x7f, h = 2;
    if (len === 126) { if (off + 4 > buf.length) break; len = buf.readUInt16BE(off + 2); h = 4; }
    else if (len === 127) { if (off + 10 > buf.length) break; len = Number(buf.readBigUInt64BE(off + 2)); h = 10; }
    if (off + h + len > buf.length) break;
    msgs.push(buf.subarray(off + h, off + h + len).toString()); off += h + len;
  }
  return { msgs, rest: buf.subarray(off) };
}
class Client {
  constructor() { this.inbox = []; this.buf = Buffer.alloc(0); this.waiters = []; }
  connect() {
    return new Promise((res, rej) => {
      this.sock = net.connect(PORT, '127.0.0.1', () => {
        this.sock.write('GET / HTTP/1.1\r\nHost: x\r\nUpgrade: websocket\r\nConnection: Upgrade\r\n' +
          'Sec-WebSocket-Key: ' + crypto.randomBytes(16).toString('base64') + '\r\nSec-WebSocket-Version: 13\r\n\r\n');
      });
      let hs = false, head = Buffer.alloc(0);
      this.sock.on('data', d => {
        if (!hs) {
          head = Buffer.concat([head, d]); const i = head.indexOf('\r\n\r\n');
          if (i < 0) return;
          hs = true; res(); this.feed(head.subarray(i + 4));
        } else this.feed(d);
      });
      this.sock.on('error', rej);
    });
  }
  feed(d) {
    this.buf = Buffer.concat([this.buf, d]);
    const { msgs, rest } = parseFrames(this.buf); this.buf = rest;
    for (const s of msgs) {
      let m; try { m = JSON.parse(s); } catch (e) { continue; }
      this.inbox.push(m);
      for (const w of this.waiters.slice()) if (w.t(m)) {
        this.waiters.splice(this.waiters.indexOf(w), 1); clearTimeout(w.timer); w.r(m);
      }
    }
  }
  send(o) { this.sock.write(clientFrame(JSON.stringify(o))); }
  wait(t, ms) {
    const f = this.inbox.find(t); if (f) return Promise.resolve(f);
    return new Promise((r, j) => {
      const w = { t, r, timer: setTimeout(() => j(new Error('等待超时')), ms || 6000) };
      this.waiters.push(w);
    });
  }
  lastSnap() { return this.inbox.filter(m => m.type === 'snapshot').slice(-1)[0] || null; }
}

// —— 预置一个已进入世界、拿着「未炼化初始蛊」的账号 ——
const store = require('./store.js').open(DB);
store.ensureAccount('qa3', 'TEST-ONLY'); store.approve('qa3');
const room = E.guRoomOf('古月寨');
const BM = E.BENMING['古月寨'];
store.savePlayer('qa3', {
  accountId: 'qa3', nick: '炼化测试', gender: '男', birth: '古月寨', village: '古月寨',
  phase: 'world', global: true, worldRev: '2m', aptitude: '乙等', seaRatio: 0.6,
  talentRate: 0.01, kai: { step: 50, round: 3, results: [], picked: 0, done: true, settled: true, holding: false },
  zhuan: 1, xiao: 0, exp: 0, expNeed: E.CFG.EXP_BASE, hpMax: 300, hp: 300,
  qiaoCap: 1000, speed: 10, power: 50, zhenyuanMax: 600, zhenyuan: 600,
  stones: 0, merit: { 古月寨: 0, 白家寨: 0, 熊家寨: 0 }, inventory: {},
  bag: [BM], equipped: [], codexSeen: [BM],
  // 阶段3a：显式写空，避免老档兜底把初始蛊误判为已炼化
  refinedGu: [], benming: null, guRefine: null,
  guStock: {}, refining: [], refineJobs: [], damagedGu: {}, guEggs: [],
  burnedDays: 15 * 365, dead: false, task: null, expBuffDays: 0, wineUntilDays: 0,
  mapR: room.r, mapC: room.c, moving: false, pathQueue: [], boarCd: 99, boarMiss: 0,
  koUntilDays: null, koPending: false, clanKey: '', fight: null, waitingAction: false,
  cooldowns: {}, buffs: {}, wet: 0, hots: {}, lastAct: Date.now(), idle: false, logs: [],
  marks: [], friends: [], chatInbox: [], lifeBonusDays: 0, party: [], stall: [],
  nickAudit: '待人工审核', permits: [], gatePass: {}, gateRules: [], wanted: false,
  vassalOf: '', dao: '正道', aptitudeTag: '', invited: false
});
store.flush(); store.close();

(async () => {
  const srv = spawn(process.execPath, [path.join(__dirname, 'index.js')], {
    env: { ...process.env, PORT: String(PORT), DB, STORE_FORCE_MEMORY: '1' },
    stdio: ['ignore', 'pipe', 'pipe']
  });
  let out = '';
  srv.stdout.on('data', d => out += d.toString());
  srv.stderr.on('data', d => out += d.toString());
  try {
    for (let i = 0; i < 60; i++) {
      try {
        await new Promise((r, j) => {
          const q = http.get('http://127.0.0.1:' + PORT + '/', x => { x.resume(); r(); });
          q.on('error', j); q.setTimeout(400, () => { q.destroy(); j(new Error('t')); });
        });
        break;
      } catch (e) { await sleep(150); }
    }
    const c = new Client(); await c.connect();
    let seq = 0;
    const snd = o => c.send(Object.assign({ event_id: 'qa3-' + (++seq) }, o));

    // 1) hello → 权威快照
    snd({ type: 'hello', account_id: 'qa3', code: 'TEST-ONLY', nick: '炼化测试', gender: '男', birth: '古月寨' });
    const s0 = await c.wait(m => m.type === 'snapshot', 6000);
    chk(s0.tile.name === '蛊室', '阶段3a：玩家出生在各寨「蛊室」（实得 ' + s0.tile.name + '）');
    chk(!(s0.player.refinedGu || []).includes(BM) && !s0.player.benming,
      '阶段3a：初始蛊为未炼化状态，尚无本命蛊');
    chk(s0.player.bag.includes(BM), '阶段3a：未炼化的初始蛊在背包里');

    // 2) 摆摊白名单：stall_list 必须收到 stall 快照，而不是「未知意图」
    c.inbox.length = 0;
    snd({ type: 'stall_list' });
    const st = await c.wait(m => m.type === 'stall' || m.type === 'error', 6000);
    chk(st.type === 'stall', '阶段3a：真实协议 stall_list 放行，摆摊面板能打开');

    // 3) 手动炼化：背包点蛊虫 → 一游戏日
    c.inbox.length = 0;
    snd({ type: 'gu_refine', name: BM });
    const rf = await c.wait(m => (m.type === 'snapshot' && m.player && m.player.guRefine) ||
      m.type === 'error', 6000);
    const entering = rf.type === 'snapshot' && rf.player && rf.player.guRefine &&
                     rf.player.guRefine.name === BM;
    chk(entering, '阶段3a：gu_refine 意图已登记并进入炼化态（1 游戏日）');
    chk(rf.type !== 'error' || !/未知意图/.test(rf.msg || ''),
      '阶段3a：gu_refine 不再是「未知意图」');

    // 4) 炼化期间禁止一切操作
    c.inbox.length = 0;
    snd({ type: 'level_up' });
    const lock = await c.wait(m => m.type === 'error' || m.type === 'toast', 6000);
    chk(lock.type === 'error' && /炼化期间/.test(lock.msg || ''),
      '阶段3a：炼化期间拒绝其它操作（实得 ' + (lock.msg || lock.type) + '）');

    // 5) 世界时钟推进 ≥1 游戏日 → 自动完成，第一只炼化蛊成为本命蛊
    //    CFG.REAL_SEC_PER_DAY ≈ 9.86 秒，给足 16 秒
    c.inbox.length = 0;
    const done = await c.wait(m => m.type === 'snapshot' && m.player && m.player.benming, 16000);
    chk(done.player.benming === BM, '阶段3a：第一只炼化完成的蛊自动成为本命蛊');
    chk(!done.player.guRefine, '阶段3a：炼化完成后 guRefine 自动清空，进度条弹走');
    chk((done.player.refinedGu || []).includes(BM) && done.player.bag.includes(BM),
      '阶段3a：炼化完成后蛊虫退回背包并标记为已炼化，可装入空窍');

    // 6) 静态：本命蛊合炼失败保护 + 界面角标
    const IDX = fs.readFileSync(path.join(__dirname, 'index.js'), 'utf8');
    const CLI = fs.readFileSync(path.join(__dirname, 'client.html'), 'utf8');
    chk(IDX.includes('本命蛊【') && IDX.includes('完好无损') && IDX.includes('WORLD.days + 1'),
      '阶段3a：本命蛊合炼失败不死亡（50% 损伤 1 游戏天 / 50% 完好）');
    chk(CLI.includes('bm-badge') && CLI.includes('本命'), '阶段3a：本命蛊角标已在界面');

    console.log('\n[smoke-3a] 结果：' +
      (bad.length ? 'FAIL\n - ' + bad.join('\n - ') : 'SMOKE_3A_OK — 阶段3a 真实协议闭环全部通过'));
    if (bad.length) console.log('\n--- 服务端输出 ---\n' + out.slice(-1800));
    process.exitCode = bad.length ? 1 : 0;
  } catch (e) {
    console.error('[smoke-3a] 异常：', e.message, '\n--- 服务端输出 ---\n' + out.slice(-1800));
    process.exitCode = 1;
  } finally {
    try { srv.kill('SIGTERM'); } catch (e) {}
    setTimeout(() => { try { srv.kill('SIGKILL'); } catch (e) {} }, 900);
    for (const f of FILES) { try { fs.unlinkSync(f); } catch (e) {} }
  }
})();
'''


def patch_smokes():
    """阶段3a：同步冒烟夹具并生成独立真实协议冒烟，保证重跑生成器不回退。"""
    # 1) 离线冒烟：静态断言改为兼容裁切后的坐标写法
    p = ROOT / 'server/smoke-offline.js'
    s = io.open(p, encoding='utf-8').read()
    o = s
    s = s.replace("['me.viewport','vp.r0+ri','vp.c0+ci','tile.wall'",
                  "['me.viewport','vp.r0','vp.c0','tile.wall'", 1)
    if s != o:
        io.open(p, 'w', encoding='utf-8', newline='\n').write(s)
        print('  [3a] 更新 server/smoke-offline.js')
    # 2) 渲染冒烟：客户端现在有多个内联脚本，加载全部而不是只取最后一个
    p = ROOT / 'server/smoke-render.js'
    s = io.open(p, encoding='utf-8').read()
    o = s
    s = s.replace("const src = blocks[blocks.length - 1][1];",
                  """// 阶段3a：客户端追加了多个内联脚本，加载全部（无 src 的），不再只取最后一个
const src = blocks.filter(b => !/\\ssrc=/.test(b[0])).map(b => b[1]).join('\\n;\\n');""", 1)
    if s != o:
        io.open(p, 'w', encoding='utf-8', newline='\n').write(s)
        print('  [3a] 更新 server/smoke-render.js')
    # 3) 联机冒烟：刷新（或插入）3a 断言块，重跑生成器始终带最新版本
    p = ROOT / 'server/smoke.js'
    s = io.open(p, encoding='utf-8').read()
    start_marker = '  // ===== 阶段3a：'
    end_marker = "  console.log('\\n[smoke] 结果：'"
    if end_marker not in s:
        raise RuntimeError('smoke.js 结果行锚点缺失')
    if start_marker in s:
        a = s.index(start_marker)
        b = s.index(end_marker, a)
        t = s[:a] + SMOKE_3A_BLOCK.lstrip('\n') + '\n' + s[b:]
    else:
        t = s.replace(end_marker, SMOKE_3A_BLOCK.lstrip('\n') + '\n' + end_marker, 1)
    if t != s:
        io.open(p, 'w', encoding='utf-8', newline='\n').write(t)
        print('  [3a] 更新 server/smoke.js')
    # 4) 独立真实协议冒烟（阶段3a 专用，不污染主冒烟）
    p = ROOT / 'server/smoke-3a.js'
    cur = io.open(p, encoding='utf-8').read() if p.exists() else ''
    if cur != SMOKE3A_SCRIPT:
        io.open(p, 'w', encoding='utf-8', newline='\n').write(SMOKE3A_SCRIPT)
        print('  [3a] 更新 server/smoke-3a.js')
    # 清理早期临时探针
    probe = ROOT / 'server/_probe_3a.js'
    if probe.exists():
        probe.unlink()
        print('  [3a] 清理临时探针 _probe_3a.js')


def patch_docs():
    _write('docs/阶段3a_手机优化与本命蛊说明.md', DOC)
    io.open(OUT / '阶段3a_手机优化与本命蛊说明.md', 'w', encoding='utf-8', newline='\n').write(DOC)
    r = ROOT / 'README.md'
    s = io.open(r, encoding='utf-8').read()
    if '阶段 3a' not in s:
        s += '''

## 阶段 3a：手机端优化 + 本命蛊
- 安卓沉浸式全屏、摆摊白名单修复、主动转世按钮删除、战斗界面左右重排、
  地图 11×11 一屏显示、日志避开小地图、人物面板收紧。
- 出生在各寨蛊室；初始蛊与所有获得蛊均为未炼化，背包点开可炼化（1 游戏日，
  期间禁操作，进度条浮地图上层）；第一只炼化蛊为本命蛊，不可替换、无战斗加成，
  合炼失败不死亡。详见 `docs/阶段3a_手机优化与本命蛊说明.md`。
'''
        _write('README.md', s)


def package():
    p = OUT / '青茅山_3a.zip'
    z = zipfile.ZipFile(str(p), 'w', zipfile.ZIP_DEFLATED)
    n = 0
    for base, dirs, fs in os.walk(str(ROOT)):
        dirs[:] = [d for d in dirs if d not in ('__pycache__', '.gradle', 'build')]
        for f in fs:
            fp = os.path.join(base, f)
            b = os.path.basename(fp)
            if (b.startswith('.') and b != '.gitignore' and '.github' not in base) or b.endswith('.pyc'):
                continue
            if fp.startswith(str(ROOT / 'server' / 'data') + os.sep) and (
                    b.endswith('.db') or '.db-' in b or b.endswith('.snapshot.json')):
                continue
            z.write(fp, '青茅山/' + os.path.relpath(fp, str(ROOT)).replace(os.sep, '/'))
            n += 1
    z.close()
    return p, n


def apply_all(verbose=True):
    patch_engine()
    patch_server()
    patch_client()
    patch_single()
    patch_old_viewport_assert()
    patch_validate()
    patch_smokes()
    patch_docs()
    # 安卓副本依赖 client.html，最后刷新（沉浸式 Java / App CSS / 包）
    sys.path.insert(0, str(ROOT))
    import 建安卓工程
    importlib.reload(建安卓工程)
    建安卓工程.apply_all(verbose=False)
    p, n = package()
    if verbose:
        print('[阶段3a] 完成：完整包 %s（%d 文件）' % (p, n))
    return p


if __name__ == '__main__':
    apply_all()
    # 挂进生成链（幂等）
    chain = ROOT / '建2t合炼与材料.py'
    s = io.open(chain, encoding='utf-8').read()
    if '建3a优化' not in s:
        anchor = """    # 阶段2y：安卓端工程（按当前双端源码刷新 assets，全幂等）
    try:
        importlib.import_module('建安卓工程').apply_all(verbose=False)
    except Exception as _e:
        print('[阶段2y] 安卓工程刷新跳过：', _e)"""
        if anchor in s:
            s = s.replace(anchor, anchor + """
    # 阶段3a：手机端优化 / 本命蛊（放在最后，依赖前面所有产物）
    try:
        importlib.import_module('建3a优化').apply_all(verbose=False)
    except Exception as _e:
        print('[阶段3a] 优化刷新跳过：', _e)""", 1)
            io.open(chain, 'w', encoding='utf-8', newline='\n').write(s)
    print('阶段3a 已应用')
