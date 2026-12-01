/* server/smoke-render.js —— 联机客户端【渲染层】冒烟
 * 用 vm 加载 client.html 的 <script>，模拟一条真实 snapshot 走 sock.onmessage，
 * 检查地图是否真的画出 15×15 = 225 格、玩家中心格是否标 me。
 * 这一层是协议冒烟（smoke.js）测不到的：服务端字段对、客户端没接住 → 页面空白。
 * 用法：node server/smoke-render.js
 */
'use strict';
const fs = require('node:fs');
const path = require('node:path');
const vm = require('node:vm');
const ROOT = path.resolve(__dirname, '..');
const ENGINE = require(path.join(ROOT, 'engine.js'));

const html = fs.readFileSync(path.join(ROOT, 'server/client.html'), 'utf8');
const blocks = [...html.matchAll(/<script(?:\s[^>]*)?>([\s\S]*?)<\/script>/g)];
// 阶段3a：客户端追加了多个内联脚本，加载全部（无 src 的），不再只取最后一个
const src = blocks.filter(b => !/\ssrc=/.test(b[0])).map(b => b[1]).join('\n;\n');

const bad = [];
const chk = (c, m) => { if (!c) bad.push(m); else console.log('  ✓ ' + m); };

// —— DOM stub：querySelector 按选择器缓存同一对象，createElement 每次新建 ——
const cache = new Map();
function el(tag) {
  const e = {
    tag: tag || 'div', _children: [], _cls: '', _html: '',
    style: { setProperty() {}, removeProperty() {}, getPropertyValue() { return ''; } },
    classList: { add() {}, remove() {}, toggle() {}, contains() { return false; } },
    dataset: {}, _attrs: {},
    getAttribute(k) { return Object.prototype.hasOwnProperty.call(this._attrs, k) ? this._attrs[k] : null; },
    setAttribute(k, v) { this._attrs[k] = String(v); },
    removeAttribute(k) { delete this._attrs[k]; },
    value: 'ws://127.0.0.1:8787', checked: true, disabled: false,
    textContent: '', title: '', onclick: null, oninput: null, onchange: null,
    onblur: null, addEventListener() {}, removeEventListener() {},
    clientWidth: 560, clientHeight: 220, scrollTop: 0, scrollHeight: 0,
    appendChild(c) { this._children.push(c); return c; },
    removeChild(c) { this._children = this._children.filter(x => x !== c); },
    remove() {}, insertAdjacentHTML() {}, scrollIntoView() {}, focus() {},
    querySelectorAll() { return []; }, querySelector() { return null; },
    getContext() { this._ctxCalls = (this._ctxCalls || 0) + 1;
      this._ctx = makeCtx2d(); return this._ctx; },
    getBoundingClientRect() { return { left: 0, top: 0 }; },
    get firstChild() { return { textContent: '' }; }
  };
  Object.defineProperty(e, 'innerHTML', {
    get() { return this._html; },
    set(v) { this._html = String(v); if (v === '') this._children = []; }
  });
  return e;
}
function makeCtx2d() {
  const rec = { _ops: 0 };
  return new Proxy(rec, {
    get(t, k) { if (k in t) return t[k]; return () => { t._ops++; }; },
    set(t, k, v) { t[k] = v; return true; }
  });
}
const document = {
  querySelector(sel) { if (!cache.has(sel)) cache.set(sel, el()); return cache.get(sel); },
  querySelectorAll() { return []; },
  createElement(t) { return el(t); },
  addEventListener() {}
};
let lastWS = null;
class FakeWebSocket {
  constructor(url) { this.url = url; this.readyState = 1; lastWS = this; }
  send() {} close() {} addEventListener() {}
}
const ctx = {
  document, console, Math, Date, JSON, ENGINE,
  window: { scrollTo() {}, addEventListener() {} },
  location: { href: 'http://127.0.0.1:8787/client.html' },
  WebSocket: FakeWebSocket,
  performance: { now: () => 0 },
  requestAnimationFrame: () => 1, cancelAnimationFrame() {},
  setInterval: () => 1, clearInterval() {}, setTimeout: () => 1, clearTimeout() {},
  parseInt, parseFloat, encodeURIComponent, decodeURIComponent,
  alert() {}, confirm: () => true
};
vm.createContext(ctx);
vm.runInContext(src, ctx);

// —— 构造一条与服务端 snapshot 同形的消息 ——
const R = ENGINE.WORLD.REGIONS['古月寨'];
const vp = ENGINE.viewportOf(R.birth.r, R.birth.c);
const snap = {
  type: 'snapshot', serverTime: Date.now(),
  world: { days: 1, date: '第 1 年 1 月 1 日', moon: '新月', moonBonus: 1,
    refreshKey: '1-1', nextRefreshDay: 5, shops: [], currentFaction: '古月寨',
    regionId: 'guyue', currentMerit: 0, villageMerit: 0, onlineCount: 1 },
  viewport: vp,
  tile: { r: R.birth.r, c: R.birth.c, name: '寨门', players: [], boarCd: 0, boarMiss: 0 },
  player: {
    accountId: 'render_test', nick: '渲染测试', gender: '男', birth: '古月寨',
    village: '古月寨', regionFaction: '古月寨', lp: ['月道','光道'], phase: 'world',
    aptitude: '乙等', seaRatio: 0.742, talentRate: 0.016,
    kai: { step: 0, round: 3, results: [], picked: 0, done: true, settled: true, holding: false },
    zhuan: 1, xiao: 0, realm: '一转初阶', exp: 11, expNeed: 500,
    hp: 300, hpMax: 300, zhenyuan: 742, zhenyuanMax: 742, qiaoCap: 1000,
    speed: 10, power: 50, stones: 0, merit: 0, inventory: {}, bag: ['月光蛊'],
    equipped: [], codexSeen: ['月光蛊'], expBuffDays: 0, canLevel: false,
    levelManual: true, wineActive: false, winExp: 50, burnedDays: 15*365,
    leftYears: 85, dead: false, task: null, koPending: false, idle: false,
    qiaoSlots: 3, waitingAction: false, fight: null, spar: null, logs: ['> 测试快照'],
    clanKey: '', regionId: 'guyue'
  },
  cfg: { koDays: 0.5, columns: 5, kaiDotSize: 14, kaiVisionRange: 120,
    places: { '月下竹林': { 类别:'危险', 危险:true, 说明:'酒虫与青竹酒坊所酿。' },
              '黄金山': { 类别:'资源', 危险:false, 说明:'露天金矿。' },
              '轰雷山·禁地': { 类别:'禁地', 危险:true, 说明:'三寨禁地。' } },
    mobPlaces: { '月下竹林': { 点位:'月下竹林', 档位:'2转档', 普通怪:['竹节虫','竹叶青'], 首领:'青竹老狐' } },
    encounterRates: { normal: 0.40, boss: 0.15, bamboo: { '竹林': 0.25, '竹林深处': 0.40 } },
    kaiVisionAngle: 90, kaiDotAdvancePerStep: 0.12, kaiDotAdvanceMax: 6,
    viewRadius: 7, pathMaxSteps: 30, dangerCost: { 竹林: 8, 竹林深处: 16 } }
};

// —— 模拟：点连接 → onopen → 收到 snapshot ——
vm.runInContext("$('#connect').onclick();", ctx);
chk(!!lastWS, '客户端 connect 建立 WebSocket');
vm.runInContext('sock.onopen();', ctx);
ctx.__snap = JSON.stringify(snap);
vm.runInContext('sock.onmessage({ data: __snap });', ctx);
ctx.__evr = vp.r0 + 7; ctx.__evc = vp.c0 + 7;

const grid = cache.get('#mapGrid');
const n = grid ? grid._children.length : 0;
chk(n === 225, '收到 snapshot 后地图渲染 15×15 = 225 格（实得 ' + n + '）');
chk(vp.grid[7][7] === '寨门', '服务端视口中心格为寨门');
const center = grid && grid._children[7 * 15 + 7];
chk(!!center && /me/.test(center.className), '中心格标注为玩家所在（.me）');
chk(!!center && center.textContent === '寨门', '中心格文字为「寨门」');
const walkable = grid ? grid._children.filter(d => d.onclick).length : 0;
chk(walkable > 0, '可通行地格绑定了点击寻路（' + walkable + ' 格）');
chk(vm.runInContext('me.viewport && me.viewport.grid.length === 15', ctx),
  'snapshot 顶层 viewport 已挂到 me.viewport（根因已修）');

// —— 阶段2a：地点格色阶 / 说明 ——
const P = ENGINE.WORLD.PLACES['月下竹林'];
vp.grid[7][7] = '月下竹林';
const snapP = JSON.parse(JSON.stringify(snap));
snapP.tile.name = '月下竹林'; snapP.viewport = vp;
ctx.__snapP = JSON.stringify(snapP);
vm.runInContext('sock.onmessage({ data: __snapP });', ctx);
const centerP = grid._children[7 * 15 + 7];
chk(!!centerP && /danger/.test(centerP.className), '地点「月下竹林」渲染为危险红色');
chk(!!centerP && centerP.textContent === '月下竹林', '地点格显示方位图原名');
chk(/2转档历练点/.test(cache.get('#tbDesc').textContent) &&
    /边缘低危/.test(cache.get('#tbDesc').textContent) &&
    /普通 40%/.test(cache.get('#tbDesc').textContent),
  '阶段2c：地点地块栏显示档位 + 边缘低危只刷普通 40%');
// 深处高危格：文案明确「只有这里才可能遇到首领」
const snapD = JSON.parse(JSON.stringify(snapP));
snapD.tile.name = '月下竹林·深处';
ctx.__snapD = JSON.stringify(snapD);
vm.runInContext('sock.onmessage({ data: __snapD });', ctx);
chk(/深处高危/.test(cache.get('#tbDesc').textContent) &&
    /只有这里才可能遇到首领/.test(cache.get('#tbDesc').textContent),
  '阶段2c：深处高危地块栏明确只有这里才可能遇首领');
// 阶段2d：寨内建筑文案（功能挂起 / 寨内不刷怪）
const snapB = JSON.parse(JSON.stringify(snapP));
snapB.tile.name = '醉肆';
// 真实服务端 cfg.places 下发全量 30 键；mock 表只列了 3 个，这里补上寨内建筑
snapB.cfg.places['醉肆'] = { 类别:'寨内建筑', 归属山寨:'白家寨', 说明:'白家酒肆，酒旗斜挑。' };
snapB.cfg.worldRows = 300; snapB.cfg.worldCols = 400;
ctx.__snapB = JSON.stringify(snapB);
vm.runInContext('sock.onmessage({ data: __snapB });', ctx);
chk(/寨内建筑/.test(cache.get('#tbDesc').textContent) &&
    /寨内不刷怪/.test(cache.get('#tbDesc').textContent),
  '阶段2d：寨内建筑地块栏明确功能挂起 / 寨内不刷怪');
// 还原成边缘格，避免影响后续兜底断言
ctx.__snapP2 = JSON.stringify(snapP);
vm.runInContext('sock.onmessage({ data: __snapP2 });', ctx);
// 阶段2c：小地图真的画了（canvas 2d 上下文被调用）
chk((cache.get('#miniMap')._ctxCalls || 0) > 0,
  '阶段2c：右上角小地图 drawMini 已执行 canvas 绘制');
// 放大地图：打开 / 缩放 / 拖拽入口都能跑通且真实绘制
vm.runInContext('openBigMap(); mmZoom(1.3, 120, 90);', ctx);
chk((cache.get('#bmCanvas')._ctxCalls || 0) > 0 && cache.get('#bmCanvas')._ctx._ops > 0,
  '阶段2c：放大地图 openBigMap / mmZoom / drawBig 已执行绘制');
chk(vm.runInContext('typeof ENGINE.placeInfo === "function" && ENGINE.placeInfo("黄金山").类别 === "资源"', ctx),
  'placeInfo 可查地点元数据');

// —— 反向验证：若服务端没带 viewport，同源引擎兜底仍画得出来 ——
const snap2 = JSON.parse(JSON.stringify(snap)); delete snap2.viewport;
ctx.__snap2 = JSON.stringify(snap2);
vm.runInContext('sock.onmessage({ data: __snap2 });', ctx);
const n2 = grid ? grid._children.length : 0;
chk(n2 === 225, '服务端未带 viewport 时，同源 engine.js 兜底仍渲染 225 格');

// 阶段2e：图鉴 4/5 转筛选 / 战斗面板转数门槛 / 版本戳
chk(html.includes('[1,2,3,4,5]') && html.includes('E.canCastGu(n,me.zhuan)'),
  '阶段2e：联机客户端图鉴放开 4/5 转、战斗面板加转数门槛');
chk(html.includes('engine.js?v=2t'), '阶段2t：客户端版本戳升 2t');

// 阶段2f：小地图收起 / 图鉴详情 / 战斗面板 / 版本戳
chk(html.includes('id="miniFold"') && html.includes('qm_mini_fold') &&
    html.includes('collapsed'),
  '阶段2f：联机小地图一键收起 / 展开且状态记忆');
chk(html.includes('id="cxDetail"') && html.includes('id="btUnit"') &&
    html.includes('id="btStage"') && html.includes('renderBattleStage'),
  '阶段2f：图鉴 / 单位详情弹层 + 战斗行动轨道面板已接线');
vm.runInContext("__d2f={名称:'月光蛊',转数:1,流派:'月道',描述:'月刃',已获得:true};", ctx);
let _r2fErr = '';
try { vm.runInContext("openCxDetail('蛊虫',__d2f);renderBattleStage();", ctx); }
catch (e) { _r2fErr = e.message; }
chk(!_r2fErr && /月光蛊/.test(cache.get('#cxDTitle').textContent || '') &&
  /月道/.test(cache.get('#cxDBody')._html || '') && /月刃/.test(cache.get('#cxDBody')._html || ''),
  '阶段2f：图鉴条目点击后弹出该蛊虫名称 / 流派 / 机制陈述' + (_r2fErr ? '：' + _r2fErr : ''));


// 阶段2g：机制描述归位 / 分句与考据区
chk(html.includes('cxMechData') && html.includes('cxGuSections') &&
    html.includes('原文分句') && html.includes('形态与考据'),
  '阶段2g：联机图鉴详情接入完整机制陈述 / 分句 / 考据 / 冒险层');
vm.runInContext("__d2g={名称:'豕蛊',转数:2,流派:'运道',描述:" +
  "'收入空窍后每5天增加1点力量，最高10点；永久累计，跨战斗保留，被动'," +
  "机制来源:'蛊虫战斗表 · 效果原文（完整）'," +
  "机制分句:['收入空窍后每5天增加1点力量','最高10点','永久累计','跨战斗保留']," +
  "形态考据:[],冒险层:[],已获得:false};", ctx);
let _r2gErr = '';
try { vm.runInContext("openCxDetail('蛊虫',__d2g);", ctx); }
catch (e) { _r2gErr = e.message; }
const _b2g = cache.get('#cxDBody')._html || '';
chk(!_r2gErr && /永久累计/.test(_b2g) && /原文分句/.test(_b2g) && /已并入上方陈述/.test(_b2g) &&
    /原文已补全/.test(_b2g),
  '阶段2g：图鉴详情首屏即完整机制陈述，分句标明已并入' + (_r2gErr ? '：' + _r2gErr : ''));


// 阶段2h：地图三项修复 + 放大评估报告登记
chk(html.includes('engine.js?v=2t') && fs.readFileSync(path.join(__dirname,'..','建大地图.py'),'utf8').includes('scatter_centers'),
  '阶段2t：联机客户端版本戳 2t / 地图生成器已换不规则撒点');

// ===== 阶段2n：进入门槛（同源判定 + 联机面板） =====
chk(html.includes('id="tbGate"') && typeof ENGINE.gateCheck === 'function' &&
    typeof ENGINE.passableWorldFor === 'function',
  '阶段2n：联机客户端门槛面板 + 同源判定函数已接入');
const G0={stones:1000,zhuan:3,permits:[],gatePass:{},wanted:false,vassalOf:'',dao:'正道',aptitudeTag:'',invited:false};
chk(ENGINE.gateCheck('商家·商家城',0,G0).cost===10 &&
    ENGINE.gateCheck('商家·商家城',2,G0).cost===600 &&
    ENGINE.gateCheck('商家·商家城',3,G0).ok===false &&
    ENGINE.GATE_RULES['江心大漩涡·尸皇芋顶天'].占据===true,
  '阶段2n：商家城 10/600/令牌硬门槛 + 江心占据非进入（同源 engine）');
// ===== 阶段2o：战斗面板浮层 / 单次施放 / 选择态跨快照保持 / 机制落地台账 =====
chk(html.includes('#fightCard{position:fixed') && html.includes('z-index:58') &&
    html.includes("style.display=f?'flex':'none'"),
  '阶段2o：联机战斗面板 fixed 浮于地图上层，不再排在地图卡片下方');
chk(html.includes('function actRound(') && html.includes('function actPanelBuild(') &&
    html.includes('function actSync(') && html.includes("setAttribute('data-act'") &&
    !html.includes('单次可多只 + 普攻'),
  '阶段2o：行动选择态提升到模块级，高频快照只同步不重建');
chk(ENGINE.CFG.CAST_LIMIT === 1 && ENGINE.CFG.KILLMOVE_ENABLED === false &&
    typeof ENGINE.killmoveOf === 'function' && ENGINE.killmoveOf('任意杀招') === null,
  '阶段2o：同源 CAST_LIMIT=1 / 杀招表未开放、接口已留');
const LAND = JSON.parse(fs.readFileSync(path.join(ROOT, '机制落地台账.json'), 'utf8'));
chk(LAND.统计.机制陈述空壳 === 27 && LAND.统计.战斗表条目 === 496 &&
    LAND.落地清单.length >= 10 && LAND.词条落地['护盾'].关联蛊虫数 > 0 &&
    html.includes('mechLandHtml(') && html.includes('还差哪些才能落地'),
  '阶段2o/2s：机制落地台账同源生成（496 条 / 27 空壳 / 缺口清单）+ 联机图鉴渲染');

// —— 真交互：轮到行动 → 选蛊 → 再推一条同轮快照，选择不能被冲掉 ——
try {
  // 直接驱动 renderFight 连续两次（等价于服务端每 50ms 推一条 snapshot）
  ctx.__meF = {
    accountId: 'fight_test', nick: '战斗测试', phase: 'world', zhuan: 1, xiao: 0,
    stones: 100, hp: 300, hpMax: 300, zhenyuan: 500, zhenyuanMax: 742,
    equipped: ['月光蛊', '溪流蛊'], bag: ['月光蛊', '溪流蛊'],
    waitingAction: true, spar: null, logs: [],
    fight: { kind: 'arena', running: true,
      units: [{ id: 'me', name: '我', speed: 10, hp: 300, max: 300, me: true },
              { id: 'e1', name: '野猪', speed: 8, hp: 300, max: 300 }],
      progress: { me: 100, e1: 0 }, logs: [] }
  };
  vm.runInContext('me = __meF; cfg = Object.assign({}, cfg||{}, {guSkills: Object.keys(E.GU_SKILLS)}); renderFight();', ctx);
  const ap = cache.get('#actPanel'), k1 = ap.getAttribute('data-act');
  const gb = cache.get('#guBtns');
  const btns = (gb._children || []).filter(x => x.getAttribute && x.getAttribute('data-gu'));
  chk(!!k1 && btns.length >= 2, '阶段2o：轮到行动时构建行动面板并生成蛊虫按钮');
  btns[0].onclick();
  const s1 = cache.get('#seq').textContent || '';
  btns[1].onclick();
  const s2 = cache.get('#seq').textContent || '';
  chk(/本次释放：月光蛊/.test(s1) && /本次释放：溪流蛊/.test(s2) && !/→/.test(s2),
    '阶段2o：一次行动单选 1 只蛊虫，点第二只替换第一只而非累加');
  // 模拟服务端每 50ms 推一次同轮快照
  vm.runInContext('renderFight();', ctx);
  chk(ap.getAttribute('data-act') === k1 &&
      /本次释放：溪流蛊/.test(cache.get('#seq').textContent || ''),
    '阶段2o：连续快照不重建面板、已选蛊虫保持（修复自动取消选择）');
} catch (e) {
  bad.push('阶段2o 真交互异常：' + e.message);
}

// ===== 阶段2p：悬赏榜任务卡 / 委托事件点（联机渲染层） =====
const _pool = JSON.parse(fs.readFileSync(path.join(ROOT, '任务池.json'), 'utf8'));
chk(html.includes('board=m.board') && html.includes('function openBounty(') &&
    html.includes('data-tid') && html.includes('task-event') && html.includes('task_event_start'),
  '阶段2p：联机悬赏榜接任务池 / 地图事件点标记 / 触发意图已接入');
try {
  const items = _pool.接入.filter(x => x.发榜寨 === '古月寨').slice(0, 4).map(x => ({
    id: x.id, 委托名: x.委托名, 发布人: x.发布人, 地点: x.地点, 目标: x.目标,
    适合: x.适合, 委托文本: x.委托文本, 完成文本: x.完成文本,
    合理化: x.合理化, 战斗档: x.战斗档, 战斗怪: x.战斗怪 }));
  vm.runInContext('board = ' + JSON.stringify({
    key: 'x', faction: '古月寨', refresh: _pool.看板.board_refresh_02,
    total: 18, items: items }) + '; me.task = null; openBounty();', ctx);
  const mh = cache.get('#mBody')._html || '';
  chk(/揭榜接取/.test(mh) && /data-tid=/.test(mh) && /执事把一叠纸往榜上按/.test(mh) &&
      (mh.match(/class="bcard"/g) || []).length === 4,
    '阶段2p：悬赏榜真渲染 4 张委托卡 + 刷新文案 + 接取按钮');
  vm.runInContext('me.task = {name:"寨门轮值",faction:"古月寨",remain:20,done:true,' +
    '完成文本:"记完了？字丑了点，能看。",event:{r:71,c:122,tile:"路",done:true}}; openBounty();', ctx);
  const mh2 = cache.get('#mBody')._html || '';
  chk(/字丑了点/.test(mh2) && /bSubmit/.test(mh2), '阶段2p：完成后展示完成文本与提交按钮');
  // 地图事件点：把 me.task.event 放到视口中心，渲染后应出现 task-event 标记
  vm.runInContext('me.task = {name:"寨门轮值",done:false,event:{r:__evr,c:__evc,tile:"路",done:false}}; renderMap();', ctx);
  const tiles = (cache.get('#mapGrid')._children || []);
  chk(tiles.some(d => /task-event/.test(d.className || '')),
    '阶段2p：renderMap 真画出委托事件点（◆ / task-event 标记）');
} catch (e) { bad.push('阶段2p 渲染异常：' + e.message); }

chk(html.includes('cxRefineRoute') && html.includes('refine_start') &&
    html.includes('查看合炼路线') && html.includes('新增材料'),
  '阶段2t：联机图鉴详情「查看合炼路线」按钮 / 合炼协议 / 新增材料分区');

console.log(bad.length ? 'RENDER_SMOKE_FAIL:\n - ' + bad.join('\n - ')
                       : 'RENDER_SMOKE_OK — 联机客户端渲染层阶段2h全部通过');

process.exit(bad.length ? 1 : 0);
