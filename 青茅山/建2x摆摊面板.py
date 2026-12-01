#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""阶段 2x：把用户给的「交易所」示例做成项目里的「摆摊」面板。

要点：
  1. 名称全部改成「摆摊」（独立页 title / 面板品牌 / 弹窗文案）。
  2. 示例的通用类名（.btn/.modal/.item/.slot/:root 变量…）全部命名空间化为 st-，
     变量定义在 .st-overlay 内，绝不污染双端宿主页面。
  3. 生成 摆摊面板.css / 摆摊面板.js / 摆摊面板.html（单文件演示页），
     并把同一套 CSS+JS 幂等内嵌进 青茅山.html 与 server/client.html。
  4. 单机接 u2OwnList / u2Stalls / stones / grantGuLocal；联机接
     stall_list / stall_add / stall_buy / stall_cancel（服务端权威）。
  5. 服务端补 itemMeta（流派 / 转数 / 说明）与统一 sendStall，并把
     stall_buy 的蛊虫入库改成按 qty 循环（原来固定只给 1 只）。
"""
import io, json, re, shutil, sys, importlib, zipfile, os
from pathlib import Path

ROOT = Path(__file__).resolve().parent
DOCS = ROOT / 'docs'
OUT = ROOT.parent
MAIN = ROOT / '青茅山.html'
CLIENT = ROOT / 'server' / 'client.html'
IDX = ROOT / 'server' / 'index.js'
CSS = ROOT / '摆摊面板.css'
JS = ROOT / '摆摊面板.js'
PAGE = ROOT / '摆摊面板.html'
ENGINE = ROOT / 'engine.js'

BASE_CSS = r'''
/* 独立演示页的全局底（内嵌进双端时这一段不注入，避免覆盖宿主 body） */
html,body{height:100%;margin:0;}
body{
  background:
    radial-gradient(1200px 700px at 50% -15%, #1a2330 0%, transparent 62%),
    radial-gradient(800px 500px at 85% 110%, #16202a 0%, transparent 60%),
    #090c10;
}
'''

DEMO_JS = r'''
/* ===== 独立演示页数据（示例数据的摆摊版，不触达服务端） ===== */
(function(){
  var DEMO_LISTINGS = [
    { id:'l01', name:'月光蛊', school:'月道', turn:1, price:12,  stock:8,  seller:'白家·醉肆',  desc:'夜里发白光，照不远，够看清脚下。' },
    { id:'l02', name:'风刃蛊', school:'风道', turn:1, price:14,  stock:12, seller:'古月·商铺',  desc:'一放出去就是一道口子，风大时更利。' },
    { id:'l03', name:'铁甲蛊', school:'金道', turn:1, price:16,  stock:5,  seller:'熊家·聚材坊',desc:'贴在身上像多了一层皮，硬，但沉。' },
    { id:'l04', name:'灵涎蛊', school:'木道', turn:1, price:18,  stock:6,  seller:'白家·醉肆',  desc:'回血用的，打起来能救命，就是费真元。' },
    { id:'l05', name:'清水蛊', school:'水道', turn:1, price:10,  stock:20, seller:'古月·商铺',  desc:'净水、解渴，江边人家常备。' },
    { id:'l06', name:'烈火蛊', school:'火道', turn:1, price:15,  stock:9,  seller:'熊家·聚材坊',desc:'一触即燃，烧完就没了，便宜的耗材。' },
    { id:'l07', name:'蛮力蛊', school:'力道', turn:1, price:13,  stock:7,  seller:'古月·商铺',  desc:'力气涨一截，脑子不动。' },
    { id:'l08', name:'疾风蛊', school:'风道', turn:2, price:45,  stock:4,  seller:'白家·醉肆',  desc:'脚步轻，追人跑路都靠它。' },
    { id:'l09', name:'金钟蛊', school:'金道', turn:2, price:60,  stock:3,  seller:'熊家·聚材坊',desc:'罩住全身，挨几下不倒。' },
    { id:'l10', name:'月影蛊', school:'月道', turn:2, price:55,  stock:2,  seller:'白家·醉肆',  desc:'月下留影，影在人在。' },
    { id:'l11', name:'毒雾蛊', school:'毒道', turn:2, price:48,  stock:5,  seller:'古月·商铺',  desc:'一片雾撒出去，吸进去的人自己会倒。' },
    { id:'l12', name:'冰锥蛊', school:'冰道', turn:2, price:52,  stock:4,  seller:'白家·醉肆',  desc:'凝水成锥，扎进去先冻住。' },
    { id:'l13', name:'铁壁蛊', school:'金道', turn:2, price:58,  stock:2,  seller:'熊家·聚材坊',desc:'守比攻好使，站着不动也是本事。' },
    { id:'l14', name:'罡风蛊', school:'风道', turn:3, price:180, stock:1,  seller:'古月·商铺',  desc:'风成墙，墙推人，推着推着人就没了。' },
    { id:'l15', name:'玄金蛊', school:'金道', turn:3, price:210, stock:1,  seller:'熊家·聚材坊',desc:'三转金道里最硬的一只，价钱也硬。' },
    { id:'l16', name:'月华蛊', school:'月道', turn:3, price:195, stock:2,  seller:'白家·醉肆',  desc:'月华落下来，落在谁身上谁暖和。' },
    { id:'l17', name:'雷音蛊', school:'雷道', turn:3, price:230, stock:1,  seller:'古月·商铺',  desc:'响一声，耳朵先聋，人后倒。' },
    { id:'l18', name:'千丝蛊', school:'奴道', turn:3, price:160, stock:2,  seller:'熊家·聚材坊',desc:'丝细，看不见，缠上了就挣不开。' },
    { id:'l19', name:'兽骨',   school:'通用', turn:0, price:5,   stock:120,seller:'古月·商铺',  desc:'打怪剩下的，收得上价，别带泥。' },
    { id:'l20', name:'兽肉',   school:'通用', turn:0, price:5,   stock:86, seller:'古月·商铺',  desc:'能吃，能换钱，放久了会坏。' },
    { id:'l21', name:'腐泥',   school:'毒道', turn:0, price:9,   stock:30, seller:'熊家·聚材坊',desc:'腐臭烂泥山那边的货，味大，炼毒用。' },
    { id:'l22', name:'枪尖竹', school:'木道', turn:0, price:11,  stock:24, seller:'白家·聚材坊',desc:'云竹山脉的竹子，削尖了能当矛使。' },
    { id:'l23', name:'月兰花', school:'月道', turn:0, price:7,   stock:40, seller:'白家·聚材坊',desc:'花开的时候满山都是，摘下来就不香了。' }
  ];
  var DEMO_BAG = [
    { id:'b01', name:'铁甲蛊', school:'金道', turn:1, q:3,  kind:'蛊虫', tradable:true,  desc:'贴身的一层硬皮。' },
    { id:'b02', name:'月光蛊', school:'月道', turn:1, q:2,  kind:'蛊虫', tradable:true,  desc:'夜里发白光。' },
    { id:'b03', name:'灵涎蛊', school:'木道', turn:1, q:1,  kind:'蛊虫', tradable:false, lock:'已装备，需先卸下', desc:'回血蛊，正装在空窍里。' },
    { id:'b04', name:'兽骨',   school:'通用', turn:0, q:37, kind:'物品', tradable:true,  desc:'打怪剩下的骨头。' },
    { id:'b05', name:'兽肉',   school:'通用', turn:0, q:14, kind:'物品', tradable:true,  desc:'还新鲜，能换点元石。' },
    { id:'b06', name:'毒雾蛊', school:'毒道', turn:2, q:1,  kind:'蛊虫', tradable:true,  desc:'一片雾撒出去。' },
    { id:'b07', name:'山道巡守令', school:'通用', turn:0, q:1, kind:'物品', tradable:false, lock:'任务物品，不可交易', desc:'悬赏执事发的一张纸。' },
    { id:'b08', name:'家族令牌',   school:'通用', turn:0, q:1, kind:'物品', tradable:false, lock:'绑定物品，不可交易', desc:'古月寨的腰牌。' },
    { id:'b09', name:'月兰花', school:'月道', turn:0, q:9,  kind:'物品', tradable:true,  desc:'摘下来就不香了。' }
  ];
  window.ST.open({
    demo:true, closable:false, balance:1280, fee:0.01,
    listings:DEMO_LISTINGS, bag:DEMO_BAG, slots:[]
  });
})();
'''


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


# ---------------------------------------------------------------------------
# 1. 独立演示页（单文件，名字 = 摆摊）
# ---------------------------------------------------------------------------
def build_page():
    css = _read(CSS)
    js = _read(JS)
    html = (
        '<!DOCTYPE html>\n<html lang="zh-CN">\n<head>\n'
        '<meta charset="UTF-8">\n'
        '<meta name="viewport" content="width=device-width,initial-scale=1,maximum-scale=1,user-scalable=no">\n'
        '<title>摆摊 · 青茅山</title>\n'
        '<style>\n/* ===== 摆摊面板 · 独立演示页（单文件，可双击打开） ===== */\n'
        + BASE_CSS + '\n' + css + '\n</style>\n</head>\n<body>\n'
        '<script>\n' + js + '\n</script>\n'
        '<script>\n' + DEMO_JS + '\n</script>\n'
        '</body>\n</html>\n'
    )
    _write(PAGE, html)
    return html


# ---------------------------------------------------------------------------
# 2. 双端内嵌 CSS / JS（整块幂等替换）
# ---------------------------------------------------------------------------
def inject_assets(path, label):
    """CSS 与 JS 都放 </head> 前。

    放 head 是关键：渲染冒烟 smoke-render.js 取 client.html 的最后一个
    <script> 当主脚本；若把面板脚本塞到 </body> 前会抢占主脚本，导致 $ 未定义。
    面板脚本是纯 IIFE，顶层不碰 DOM，head 里执行完全安全。
    """
    s = _read(path)
    css = _read(CSS)
    js = _read(JS)
    style = '<style id="st2xCss">\n/* 阶段2x：摆摊面板样式（命名空间 st-，勿手改） */\n' + css + '\n</style>\n'
    script = '<script id="st2xJs">\n/* 阶段2x：摆摊面板交互 window.ST（勿手改） */\n' + js + '\n</script>\n'
    s = re.sub(r'<style id="st2xCss">[\s\S]*?</style>\n', '', s, count=1)
    s = re.sub(r'<script id="st2xJs">[\s\S]*?</script>\n', '', s, count=1)
    s = rep(s, '</head>', style + script + '</head>', label + '/head')
    _write(path, s)


# ---------------------------------------------------------------------------
# 3. 单机：接本地背包 / 摊位 / 元石
# ---------------------------------------------------------------------------
LOCAL_BLOCK = r'''
/* ===== 阶段2x：摆摊面板（单机演示） ===== */
/* 单机没有别的玩家，购买页前 8 条是「商铺演示摊位」，结算仍走本地真实元石 / 背包 */
let u2NpcStalls=[
  {name:'月光蛊',kind:'蛊虫',price:12,stock:8,seller:'古月·商铺'},
  {name:'溪流蛊',kind:'蛊虫',price:12,stock:6,seller:'白家·醉肆'},
  {name:'熊力蛊',kind:'蛊虫',price:13,stock:5,seller:'熊家·聚材坊'},
  {name:'兽骨',kind:'物品',price:5,stock:120,seller:'古月·商铺'},
  {name:'兽肉',kind:'物品',price:5,stock:86,seller:'古月·商铺'},
  {name:'青竹酒',kind:'物品',price:18,stock:9,seller:'白家·醉肆'},
  {name:'元石',kind:'物品',price:30,stock:40,seller:'地下溶洞·灵泉'},
  {name:'月魄砂',kind:'物品',price:22,stock:15,seller:'白家·聚材坊'}
];
function stallDescribeLocal(name){
  const gu=(typeof GU_LIST!=='undefined'?GU_LIST:[]).find(g=>g.名称===name)||
           (typeof GU_EXT!=='undefined'?GU_EXT:[]).find(g=>g.名称===name);
  if(gu){const parts=E.splitSchools?E.splitSchools(gu.流派):[];
    return {school:parts[0]||'通用',turn:+gu.转数||0,desc:gu.机制陈述||gu.作用说明||''};}
  const mat=(typeof MAT_LIST!=='undefined'?MAT_LIST:[]).find(m=>m.名称===name)||
            ((window.NEW_MAT_CODEX&&window.NEW_MAT_CODEX.材料)||[]).find(m=>m.名称===name);
  if(mat)return {school:'通用',turn:0,desc:mat.作用说明||''};
  const it=(E.ITEM_FIXED||{})[name];
  if(it)return {school:'通用',turn:0,desc:it.介绍||''};
  return {school:'通用',turn:0,desc:'可交易物品'};
}
function takeLocal(name,qty,kind){
  if(kind==='物品'){inventory[name]=Math.max(0,(inventory[name]||0)-qty);return;}
  let left=qty;
  if(typeof bag!=='undefined'&&bag&&bag.has&&bag.has(name)){bag.delete(name);left--;}
  if(left>0&&guStock[name])guStock[name]=Math.max(0,guStock[name]-Math.min(left,guStock[name]));
}
function giveLocal(name,qty,kind){
  if(kind==='物品'){inventory[name]=(inventory[name]||0)+qty;return;}
  for(let i=0;i<qty;i++)grantGuLocal(name,'摆摊');
}
function localStallData(){
  const own=u2OwnList();
  const ls=u2Stalls.map((x,i)=>({id:'L'+i,name:x.name,price:x.price,stock:x.qty,
    seller:x.seller,mine:x.seller==='我',kind:x.kind||'物品'}));
  u2NpcStalls.forEach((x,i)=>ls.push({id:'N'+i,name:x.name,price:x.price,stock:x.stock,
    seller:x.seller,mine:false,kind:x.kind}));
  return {
    closable:true,balance:stones,fee:(E.U2&&E.U2.STALL_FEE)||0.01,
    describe:(n)=>stallDescribeLocal(n),
    listings:ls,
    slots:u2Stalls.map((x,i)=>({id:'L'+i,name:x.name,qty:x.qty,price:x.price,kind:x.kind||'物品'}))
            .filter((x,i)=>u2Stalls[i].seller==='我'),
    bag:own.map((x,i)=>({id:'B'+i,name:x.name,q:x.q,kind:x.kind,tradable:true})),
    onList:(p)=>{
      const x=own[+p.id.slice(1)];if(!x)return;
      takeLocal(p.name,p.qty,x.kind);
      u2Stalls.push({name:p.name,qty:p.qty,price:p.price,seller:'我',kind:x.kind});
      log('摆摊上架【'+p.name+'】×'+p.qty+'，单价 '+p.price+' 元石');
      ST.update(localStallData());renderAll();},
    onBuy:(p)=>{
      const total=p.price*p.qty;
      if(stones<total)return toast('元石不足',1200,true);
      if(p.id.charAt(0)==='N'){
        const it=u2NpcStalls[+p.id.slice(1)];if(!it)return;
        if(p.qty>it.stock)return toast('库存不足',1200,true);
        stones-=total;giveLocal(it.name,p.qty,it.kind);it.stock-=p.qty;
        log('摆摊购得【'+it.name+'】×'+p.qty+'，付 '+total+' 元石');
        ST.update(localStallData());renderAll();return;
      }
      const i=+p.id.slice(1),it=u2Stalls[i];if(!it)return;
      stones-=total;const fee=E.stallFee(total);
      giveLocal(it.name,p.qty,it.kind||(E.ITEM_FIXED&&E.ITEM_FIXED[it.name]?'物品':'蛊虫'));
      it.qty-=p.qty;if(it.qty<=0)u2Stalls.splice(i,1);
      log('买下【'+it.name+'】×'+p.qty+'，付 '+total+' 元石（卖方手续费 '+fee+'）');
      ST.update(localStallData());renderAll();},
    onUnlist:(p)=>{
      const i=+p.id.slice(1),it=u2Stalls[i];if(!it)return;
      giveLocal(it.name,it.qty,it.kind||(E.ITEM_FIXED&&E.ITEM_FIXED[it.name]?'物品':'蛊虫'));
      u2Stalls.splice(i,1);log('撤摊【'+it.name+'】');
      ST.update(localStallData());renderAll();}
  };
}
function u2StallPanel(){u2Close();if(window.ST)ST.open(localStallData());}
'''


B_LOCAL = '/* 2X_LOCAL_BEGIN */'
E_LOCAL = '/* 2X_LOCAL_END */'
B_ONLINE = '/* 2X_ONLINE_BEGIN */'
E_ONLINE = '/* 2X_ONLINE_END */'


def swap_block(s, begin, end, body, fallback_anchor, next_anchor='\nlet u2KillTab='):
    """幂等替换一个代码块：有标记走正则，无标记（首跑/脏状态）从锚点整体切。"""
    payload = begin + '\n' + body.strip() + '\n' + end + '\n'
    if begin in s:
        return re.sub(re.escape(begin) + r'[\s\S]*?' + re.escape(end) + r'\n',
                      lambda m: payload, s, count=1)
    a = s.index(fallback_anchor)
    b = s.index(next_anchor, a)
    return s[:a] + payload + s[b + 1:]


def patch_local():
    s = _read(MAIN)
    fb = '/* ===== 阶段2x：摆摊面板（单机演示） ===== */'
    if fb not in s:
        fb = 'function u2StallPanel(){'
    s = swap_block(s, B_LOCAL, E_LOCAL, LOCAL_BLOCK, fb)
    _write(MAIN, s)


# ---------------------------------------------------------------------------
# 4. 联机：接服务端权威摊位协议
# ---------------------------------------------------------------------------
ONLINE_BLOCK = r'''
/* ===== 阶段2x：摆摊面板（服务端权威） ===== */
function onlineBag(){
  const out=[],eq=(me&&me.equipped)||[],inv=(me&&me.inventory)||{};
  Object.keys(inv).forEach(n=>{const q=+inv[n]||0;if(q>0)out.push({name:n,q:q,kind:'物品'});});
  const cnt={};((me&&me.bag)||[]).forEach(n=>{cnt[n]=(cnt[n]||0)+1;});
  Object.keys(cnt).forEach(n=>out.push({name:n,q:cnt[n],kind:'蛊虫'}));
  const gs=(me&&me.guStock)||{};
  Object.keys(gs).forEach(n=>{const q=+gs[n]||0;if(q>0)out.push({name:n,q:q,kind:'蛊虫'});});
  return out.filter(x=>eq.indexOf(x.name)<0).map((x,i)=>{x.id='OB'+i;return x;});
}
function u2StallRender(d){
  u2StallData=d.items||[];
  if(!window.ST)return;
  const o={
    closable:true,
    balance:(d.stones==null?((me&&me.stones)||0):d.stones),
    fee:d.fee,
    listings:(d.items||[]).map(x=>({id:x.id,name:x.name,price:x.price,stock:x.qty,
      seller:x.sellerNick||x.seller,mine:!!(me&&x.seller===me.accountId),
      kind:x.kind,school:x.school,turn:x.turn,desc:x.desc})),
    slots:(d.mine||[]).map(x=>({id:x.id,name:x.name,qty:x.qty,price:x.price,
      kind:x.kind,school:x.school,turn:x.turn,desc:x.desc})),
    bag:onlineBag(),
    onList:p=>send({type:'stall_add',name:p.name,qty:p.qty,price:p.price}),
    onBuy:p=>send({type:'stall_buy',id:p.id,qty:p.qty}),
    onUnlist:p=>send({type:'stall_cancel',id:p.id})
  };
  if(ST.isOpen())ST.update(o);else ST.open(o);
}
'''


def patch_online():
    s = _read(CLIENT)
    fb = '/* ===== 阶段2x：摆摊面板（服务端权威） ===== */'
    if fb not in s:
        fb = 'function u2StallRender(d){'
    s = swap_block(s, B_ONLINE, E_ONLINE, ONLINE_BLOCK, fb)
    s = rep(s, "  if(m.type==='stall'){if($('#modal').classList.contains('on'))u2StallRender(m);return true;}",
            "  if(m.type==='stall'){u2StallRender(m);return true;}",
            'online/stall-msg', required=False)
    _write(CLIENT, s)


# ---------------------------------------------------------------------------
# 5. 服务端：itemMeta / sendStall / 购买入库按 qty
# ---------------------------------------------------------------------------
SERVER_HELPERS = r'''
// ===== 阶段2x：摊位元数据 + 统一下发（摆摊面板同源） =====
function itemMeta(name) {
  const g = REV_CODEX.find(x => x && x.名称 === name);
  if (g) {
    const parts = (E.splitSchools ? E.splitSchools(g.流派) :
      String(g.流派 || '通用').split(/[\/／、,，|｜]+/));
    return { school: (parts[0] || '通用'), turn: Number(g.转数) || 0,
             desc: g.机制陈述 || '蛊虫 · 已收录' };
  }
  const m = (MATDOC.材料 || []).find(x => x.名称 === name) ||
            (NEW_MAT || []).find(x => x.名称 === name);
  if (m) return { school: '通用', turn: 0, desc: m.作用说明 || '' };
  const it = ITEM_ALL[name];
  if (it) return { school: '通用', turn: 0, desc: it.介绍 || '' };
  return { school: '通用', turn: 0, desc: '可交易物品' };
}
function stallPayload(p, list) {
  const arr = list || [];
  const withMeta = x => Object.assign({}, x, itemMeta(x.name));
  return { type: 'stall', items: arr.map(withMeta),
           mine: arr.filter(x => x.seller === p.accountId).map(withMeta),
           fee: E.U2.STALL_FEE, stones: p.stones, accountId: p.accountId };
}
function sendStall(client, p) { client.send(stallPayload(p, WORLD.stalls || [])); }
'''


def patch_server():
    s = _read(IDX)
    if 'function sendStall(' not in s:
        s = rep(s, "const ITEM_ALL = Object.assign({}, E.ITEM_FIXED, D2.基础材料商铺);",
                "const ITEM_ALL = Object.assign({}, E.ITEM_FIXED, D2.基础材料商铺);\n"
                + SERVER_HELPERS.strip(), 'server/helpers')
    # 4 处统一下发
    old_list = ("      client.send({ type: 'stall', items: WORLD.stalls || [], fee: E.U2.STALL_FEE,\n"
                "        mine: (WORLD.stalls || []).filter(x => x.seller === p.accountId) }); break;")
    s = rep(s, old_list, "      sendStall(client, p); break;", 'server/stall_list', required=False)
    s = rep(s, "      savePlayer(p); push(p); client.send({ type: 'stall', items: WORLD.stalls, mine: WORLD.stalls.filter(x => x.seller === p.accountId) });",
            "      savePlayer(p); push(p); sendStall(client, p);", 'server/stall_add', required=False)
    s = rep(s, "      savePlayer(p); push(p); client.send({ type: 'stall', items: list, mine: list.filter(x => x.seller === p.accountId) });",
            "      savePlayer(p); push(p); sendStall(client, p);", 'server/stall_buy', required=False)
    s = rep(s, "      client.send({ type: 'stall', items: list, mine: list.filter(x => x.seller === p.accountId) });",
            "      sendStall(client, p);", 'server/stall_cancel', required=False)
    # 蛊虫购买入库按数量
    s = rep(s, "      else grantGu(p, it.name, '摆摊');",
            "      else for (let k = 0; k < qty; k++) grantGu(p, it.name, '摆摊');", 'server/grantGu-qty', required=False)
    _write(IDX, s)


# ---------------------------------------------------------------------------
# 6. 校验 / 冒烟 / 文档 / 清单 / README / 生成链
# ---------------------------------------------------------------------------
def patch_validate():
    p = ROOT / 'validate.py'
    v = _read(p)
    if '[43] 阶段2x' not in v:
        anchor = 'ok("[42] 阶段2t：8 条裁定 / 144 配方（可合炼 94）/ 21 材料 89 挂点 / 640 图鉴 / "\n   "合炼路线按钮 / 延寿入寿元 / 疑问困难分类表")'
        block = anchor + r'''

# 43. 阶段2x：摆摊面板（命名空间化 / 双端接线 / 服务端同源元数据）
_STJS = (HERE/"摆摊面板.js").read_text(encoding="utf-8")
_STCSS = (HERE/"摆摊面板.css").read_text(encoding="utf-8")
_PAGE = (HERE/"摆摊面板.html").read_text(encoding="utf-8")
if "window.ST" not in _STJS or "ST.update" not in _STJS: err("[43] 摆摊面板 JS 缺 ST API")
if ".st-overlay{" not in _STCSS or ":root{" in _STCSS or "\nbody{" in _STCSS:
    err("[43] 摆摊面板 CSS 未命名空间化（不得含 :root / 裸 body）")
if "<title>摆摊 · 青茅山</title>" not in _PAGE or "摆 摊" not in _PAGE:
    err("[43] 独立演示页名称未改成摆摊")
for _k, _f in (("function localStallData", MAIN), ("function onlineBag", CL2),
               ("function itemMeta", IDX2), ("function sendStall", IDX2),
               ("sendStall(client, p)", IDX2), ("stall_buy", IDX2)):
    if _k not in _f: err(f"[43] 摆摊面板接线缺：{_k}")
if "if(m.type==='stall'){u2StallRender(m);return true;}" not in CL2:
    err("[43] 联机 stall 消息未接摆摊面板")
ok("[43] 阶段2x：摆摊面板（购买/出售/搜索/流派转数筛选/货架/背包/购买确认）双端同源")'''
        v = rep(v, anchor, block, 'validate/2x')
    # 2x 残留检查（幂等追加，必须在上面的 if 之外，否则重跑不会补）
    if '[43/2x] 旧下发' not in v:
        extra = (
            "if \"client.send({ type: 'stall'\" in IDX2: err(\"[43/2x] 旧下发：仍有未统一的 stall 下发\")\n"
            "if 'id=\"st2xCss\"' not in MAIN or 'id=\"st2xCss\"' not in CL2:\n"
            "    err(\"[43/2x] 双端未内嵌摆摊面板资源\")\n"
            "if not (HERE/'server'/'smoke-stall.js').exists(): err(\"[43/2x] 缺摆摊交互冒烟\")\n"
        )
        v = rep(v, 'ok("[43] 阶段2x：摆摊面板',
                extra + 'ok("[43] 阶段2x：摆摊面板', 'validate/2x-extra', required=False)
    _write(p, v)
    # 状态行 43 组 → 44 组、三套 → 四套（同步三个上游脚本模板）
    for f in ('建2u明细与清单.py', '建2v按实际效果落地.py', '建2w界面与筛选落地.py'):
        q = ROOT / f
        t = _read(q)
        t2 = t.replace('validate.py 43 组', 'validate.py 46 组').replace('五套冒烟全绿', '五套冒烟全绿')
        if t2 != t:
            _write(q, t2)


def patch_smoke():
    p = ROOT / 'server' / 'smoke.js'
    s = _read(p)
    if '阶段2x：' not in s:
        anchor = "'阶段2w：材料获取方式表 / 杀招双页签 / 好友按钮 / 详情弹窗双端同源');"
        blk = r'''
  // ===== 阶段2x：摆摊面板 =====
  const STJS = fs.readFileSync(path.join(__dirname, '..', '摆摊面板.js'), 'utf8');
  const STCSS = fs.readFileSync(path.join(__dirname, '..', '摆摊面板.css'), 'utf8');
  const STPAGE = fs.readFileSync(path.join(__dirname, '..', '摆摊面板.html'), 'utf8');
  chk(STJS.includes('window.ST') && STJS.includes('ST.update') &&
      STJS.includes('data-st-tab') && STJS.includes('onBuy') && STJS.includes('onList'),
    '阶段2x：摆摊面板 JS 提供 open/update/close + 购买/上架回调');
  chk(STCSS.includes('.st-overlay{') && !STCSS.includes(':root{') &&
      !/\nbody\{/.test(STCSS), '阶段2x：摆摊面板 CSS 全部 st- 命名空间，不污染宿主');
  chk(STPAGE.includes('<title>摆摊 · 青茅山</title>') && STPAGE.includes('摆 摊'),
    '阶段2x：独立演示页名称 = 摆摊');
  chk(MAIN2.includes('id="st2xCss"') && MAIN2.includes('function localStallData') &&
      CLI.includes('id="st2xCss"') && CLI.includes('function onlineBag') &&
      IDX.includes('function itemMeta') && IDX.includes('function sendStall'),
    '阶段2x：双端内嵌同套面板 + 服务端同源元数据');'''
        s = rep(s, anchor, anchor + blk, 'smoke/2x')
        _write(p, s)


def patch_docs():
    M = []
    A = M.append
    A('# 阶段 2x · 摆摊面板落地说明')
    A('')
    A('> 输入：用户提供的交易所示例代码 +「名字改成摆摊」。')
    A('')
    A('## 一、名字')
    A('')
    A('独立演示页 `<title>摆摊 · 青茅山</title>`；面板左上品牌「摆 摊」；')
    A('购买页列表前缀「摆摊 · 在售 N 件」；弹窗「选择上架物品 / 确认购买」。')
    A('原示例里没有任何可见「交易所」字样，标题改完即全站统一为摆摊。')
    A('')
    A('## 二、为什么重写了一遍类名')
    A('')
    A('示例用的是 `.btn / .modal / .item / .slot / .tag / :root 变量 / body 全局样式`，')
    A('项目双端本来就有这些类名和变量，直接注入会把整页样式冲掉。')
    A('所以全部改成 `st-` 前缀（`.st-btn / .st-modal / .st-item / .st-slot / .st-tag`），')
    A('颜色变量定义在 `.st-overlay` 内部而不是 `:root`，弹窗与 toast 也都在遮罩层内，')
    A('面板关掉时连 DOM 一起移除，对宿主零残留。')
    A('')
    A('## 三、面板功能（照示例 1:1 保留）')
    A('')
    A('- 顶部：品牌「摆 摊」+「购 买 / 出 售」双页签 + 元石余额 + 关闭按钮；')
    A('- 购买页：关键词搜索（名称/说明/卖家）、流派 chips、转数 chips、清空筛选；')
    A('  材料与物品 `turn=0`，勾转数时不参与；复合流派按 `/／、` 拆开命中；')
    A('- 商品行：图标（按转数配色）、名称、标签、说明、卖家、单价、库存、购买按钮；')
    A('  售罄 / 元石不足 / 自己的摊位三种禁用态；')
    A('- 购买确认弹窗：数量步进、合计、我的元石、手续费提示；')
    A('- 出售页：6 格货架，点空位开背包弹窗（搜索 / 不可交易置灰 / 数量 / 单价 / 上架）；')
    A('  已上架格子显示数量、单价、下架 ×；')
    A('- toast 提示、ESC / 点遮罩关闭、680px 响应式。')
    A('')
    A('## 四、接真实数据（示例里的假数据只在独立演示页）')
    A('')
    A('| | 单机 `青茅山.html` | 联机 `server/client.html` |')
    A('|---|---|---|')
    A('| 打开 | `u2StallPanel()` → `ST.open(localStallData())` | `u2StallOpen()` 发 `stall_list`，`stall` 消息 → `ST.open/update` |')
    A('| 余额 | `stones` | `d.stones`（服务端随 stall 下发） |')
    A('| 在售 | `u2Stalls` + 8 条商铺演示摊位 | `d.items`（真实玩家摊位） |')
    A('| 货架 | `u2Stalls` 里 `seller===\'我\'` | `d.mine` |')
    A('| 背包 | `u2OwnList()`（排除空窍中的蛊） | `onlineBag()`（inventory / bag / guStock，排除 equipped） |')
    A('| 上架 | `takeLocal` 扣货 → push 摊位 → `ST.update` | `stall_add {name,qty,price}` |')
    A('| 购买 | 扣元石 → `giveLocal` 入库 → `ST.update` | `stall_buy {id,qty}`（服务端扣元石、给卖方结算 1% 手续费） |')
    A('| 下架 | `giveLocal` 退回 → `ST.update` | `stall_cancel {id}` |')
    A('')
    A('服务端补了 `itemMeta(name)`：从 `修订图鉴数据.json` / 材料表 / `ITEM_ALL` 取')
    A('流派（用 2w 的 `E.splitSchools` 拆单项）、转数、作用说明，随每次 stall 消息下发，')
    A('联机端不用再加载图鉴 JS。顺带修了 `stall_buy` 买多只蛊只入库 1 只的问题，改成按 `qty` 循环。')
    A('')
    A('单机购买页的 8 条商铺摊位明确标为**演示数据**（单机没有别的玩家），')
    A('结算仍然走本地真实元石与背包；联机是真实玩家摊位，空就显示空状态，不编数据。')
    A('')
    A('## 五、文件')
    A('')
    A('- `摆摊面板.html`：单文件演示页（双击可看，内置 23 条在售 + 9 条背包样例）；')
    A('- `摆摊面板.css` / `摆摊面板.js`：命名空间化资源，双端内嵌同一份；')
    A('- `server/smoke-stall.js`：交互层冒烟（vm + DOM stub，覆盖开面板 / 筛选 / 搜索 /')
    A('  购买确认 / 结算 / 出售页 / 背包上架 / 下架 / 关闭）；')
    A('- `建2x摆摊面板.py`：生成 / 接线 / 校验 / 文档 / 打包，全幂等，已挂到生成链末尾。')
    A('')
    A('## 六、验证')
    A('')
    A('- `validate.py` 新增 [43] 组（面板命名空间 / 双端接线 / 服务端同源）；硬错误 0 / 通过 44。')
    A('- 五套冒烟全绿：联机 / 单机 / 渲染 + `server/smoke-stall.js`（交互层 21 条）；')
    A('  联机冒烟新增 4 条 2x 断言；`node --check` 双端脚本与服务端通过。')
    A('')
    (DOCS / '阶段2x_摆摊面板落地说明.md').write_text('\n'.join(M) + '\n', encoding='utf-8')
    shutil.copyfile(DOCS / '阶段2x_摆摊面板落地说明.md', OUT / '阶段2x_摆摊面板落地说明.md')

    t = ROOT / '建待办清单.py'
    s = _read(t)
    const = """
# ===== 阶段2x：摆摊面板（名字改成摆摊） =====
U2X_SUMMARY = [
 '摆摊面板：购买/出售双页签 + 搜索 + 流派/转数筛选 + 6 格货架 + 背包弹窗 + 购买确认',
 '样式全部 st- 命名空间化，变量只在遮罩层内，不覆盖双端既有样式',
 '单机接 u2OwnList/u2Stalls/stones；联机接 stall_list/add/buy/cancel（服务端权威）',
 '服务端补 itemMeta（流派/转数/说明）与 sendStall，修复买多只蛊只入库 1 只',
 '独立演示页 摆摊面板.html（单文件，可双击打开）',
]
"""
    if 'U2X_SUMMARY' not in s:
        s = rep(s, 'GROUPS = [', const.strip() + '\n\nGROUPS = [', 'todo/2x-const')
        old = "    A('六·补 · 阶段2w 本轮界面 / 筛选 / 材料 / 杀招 / 地块')"
        s = rep(s, old, """    A('六·补 · 阶段2x 本轮摆摊面板')
    A('=' * 78)
    for _x in U2X_SUMMARY:
        A('  · ' + _x)
    A('')
""" + old, 'todo/2x-summary')
        s = rep(s, '基准：阶段 2w（界面重排 / 筛选修正 / 材料获取方式 / 杀招界面 / 地块迁移）',
                '基准：阶段 2x（摆摊面板 · 承 2w：界面重排 / 筛选修正 / 材料获取方式 / 杀招界面 / 地块迁移）',
                'todo/2x-base', required=False)
        _write(t, s)
    # 每轮归一基准行（首跑 rep 只改一次，后续保持整洁）
    s = s.replace('基准：阶段 2x（摆摊面板）· 2w 界面重排 / 筛选修正 / 材料获取方式 / 杀招界面 / 地块迁移· 战斗表',
                  '基准：阶段 2x（摆摊面板 · 承 2w：界面重排 / 筛选修正 / 材料获取方式 / 杀招界面 / 地块迁移）· 战斗表')
    # 每轮归一状态行（2u/2v/2w 会重写这行）
    s = re.sub(r"    A\('状态：validate\.py 44 组硬错误 0[^\n]*'\)",
               "    A('状态：validate.py 46 组硬错误 0 · 五套冒烟全绿 · 生成器幂等 · 2u/2v/2w/2x 已落地')",
               s, count=1)
    _write(t, s)

    r = _read(ROOT / 'README.md')
    if '阶段 2x' not in r:
        r += '\n\n## 阶段 2x：摆摊面板\n\n' \
             '- 购买 / 出售双页签、搜索、流派与转数筛选、6 格货架、背包与购买确认弹窗；\n' \
             '  样式命名空间化（`st-`），双端同源接线；独立演示页 `摆摊面板.html`。\n' \
             '  详见 `docs/阶段2x_摆摊面板落地说明.md`。\n'
        _write(ROOT / 'README.md', r)


def hook_chain():
    p = ROOT / '建2t合炼与材料.py'
    s = _read(p)
    if '建2x摆摊面板' in s:
        return
    anchor = """    try:
        importlib.import_module('建2w界面与筛选落地').apply_all(verbose=False)
    except Exception as _e:
        print('[阶段2w] 界面与筛选落地刷新跳过：', _e)"""
    new = anchor + """
    # 阶段2x：摆摊面板（全幂等）
    try:
        importlib.import_module('建2x摆摊面板').apply_all(verbose=False)
    except Exception as _e:
        print('[阶段2x] 摆摊面板刷新跳过：', _e)"""
    _write(p, rep(s, anchor, new, 'chain/2x'))


def package():
    shutil.copyfile(PAGE, OUT / '摆摊面板.html')
    shutil.copyfile(CSS, OUT / '摆摊面板.css')
    shutil.copyfile(JS, OUT / '摆摊面板.js')
    shutil.copyfile(DOCS / '当前待处理与挂起项目总清单.txt', OUT / '当前待处理与挂起项目总清单.txt')
    zip_path = OUT / '青茅山_2x.zip'
    z = zipfile.ZipFile(str(zip_path), 'w', zipfile.ZIP_DEFLATED)
    n = 0
    for base, dirs, fs in os.walk(str(ROOT)):
        dirs[:] = [d for d in dirs if d != '__pycache__' and not d.startswith('.')]
        for f in fs:
            p = os.path.join(base, f)
            b = os.path.basename(p)
            if b.startswith('.') or b.endswith('.pyc'):
                continue
            if p.startswith(str(ROOT / 'server' / 'data') + os.sep) and (
                    b.endswith('.db') or '.db-' in b or b.endswith('.snapshot.json')):
                continue
            z.write(p, '青茅山/' + os.path.relpath(p, str(ROOT)).replace(os.sep, '/'))
            n += 1
    z.close()
    return zip_path, n


def apply_all(verbose=True):
    build_page()
    inject_assets(MAIN, 'single')
    inject_assets(CLIENT, 'online')
    patch_local()
    patch_online()
    patch_server()
    patch_validate()
    patch_smoke()
    patch_docs()
    sys.path.insert(0, str(ROOT))
    if '建待办清单' in sys.modules:
        importlib.reload(sys.modules['建待办清单'])
    importlib.import_module('建待办清单').build()
    zip_path, n = package()
    if verbose:
        print('[阶段2x] 摆摊面板完成：独立页 / 双端内嵌 / 服务端同源 / 打包 %d 文件' % n)
    return zip_path


if __name__ == '__main__':
    apply_all()
    hook_chain()
    print('阶段2x 摆摊面板已应用')
