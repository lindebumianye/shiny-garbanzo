/* server/smoke-offline.js —— 单机原型冒烟（零依赖，vm 里跑 青茅山.html 的 <script>）
 * 覆盖：第九轮确定更新点 + 前八轮闭环数值回归。
 * 用法：node server/smoke-offline.js
 */
'use strict';
const fs = require('fs');
const path = require('node:path');
const vm = require('node:vm');
const ROOT = path.resolve(__dirname, '..');
const ENGINE = require(path.join(ROOT, 'engine.js'));

const src = fs.readFileSync(path.join(ROOT, '青茅山.html'), 'utf8').match(/<script>([\s\S]*?)<\/script>/)[1];
const gu = fs.readFileSync(path.join(ROOT, '图鉴数据.js'), 'utf8');

function el() {
  return { addEventListener() {}, querySelectorAll() { return []; }, querySelector() { return null; },
    classList: { add() {}, remove() {}, toggle() {}, contains() { return false; } },
    style: { setProperty(){}, removeProperty(){}, getPropertyValue(){ return ''; } },
    dataset: {}, onclick: null, oninput: null, onblur: null, onchange: null,
    innerHTML: '', textContent: '', value: '1', checked: true, disabled: false,
    clientWidth: 600, scrollTop: 0, scrollHeight: 0, title: '',
    appendChild() {}, remove() {}, insertAdjacentHTML() {}, scrollIntoView() {}, focus() {},
    get firstChild() { return { textContent: '' }; } };
}
const ctx = {
  document: { querySelector: () => el(), querySelectorAll: () => [], addEventListener() {}, createElement: () => el() },
  window: { scrollTo() {} }, console, Math, Date, JSON, performance: { now: () => 0 },
  requestAnimationFrame: () => 1, setInterval: () => 1, clearInterval() {},
  setTimeout: (f) => { ctx.__q.push(f); return 1; }, clearTimeout() {}, parseFloat, parseInt, ENGINE
};
ctx.__q = [];
vm.createContext(ctx);
vm.runInContext(gu.replace('window.GU_DATA', 'globalThis.GU_DATA'), ctx);
vm.runInContext(src, ctx);
const G = k => vm.runInContext(k, ctx);
const bad = [];
const chk = (c, m) => { if (!c) bad.push(m); else console.log('  ✓ ' + m); };

// ---------- 前八轮闭环回归 ----------
G('kaiResults=[{steps:50,name:"甲等",sea:0.99,reason:"封顶"}];kaiPicked=0;chooseTalent()');
chk(G('phase') === 'world' && G('zhenyuanMax') === 990 && G('power') === 50 && G('talentRate') === 0.02,
  '创角：甲等九成九 → 真元 990 / 力量 50 / 日增 2%（第十四轮更正）');
const old = Math.random; Math.random = () => 0.99;
const GV=ENGINE.WORLD.REGIONS['古月寨'].birth;
G(`tryMove(${GV.r+5},${GV.c-1})`); for (let i = 0; i < 20 && ctx.__q.length; i++) ctx.__q.shift()();
Math.random = old;
chk(G('tileAt(mapR,mapC)') === '商铺', 'BFS 自动寻路到商铺');
chk(G('meritPrice(10)') === 4 && G('meritPriceOfGu(3)') === 32, '功绩换算 10→4 / 三转蛊 32 功绩');
chk(typeof G('moonPhase(new Date())') === 'string' && G('moonBonus()') === 1,
  '全局不吃月相：moonBonus() 恒 ×1（八相只在带词条的蛊上结算）');
G('stones=10;expBuffDays=0;useStone()');
chk(G('expBuffDays') === 2 && G('stones') === 9, '元石：2 天 / 每日 2%');
G('fight=null;fightKind="boar";initFight()');
chk(G('fight').units[1].atk === 40, '野猪伤害 40');
G('fight=null');

// ---------- 第九轮：六项拍板 ----------
const CFG = G('CFG');
chk(CFG.KO_DAYS === 0.5 && CFG.KO_SEC_DEPRECATED === 5, '昏迷 0.5 游戏天（旧 5 秒仅登记）');
chk(CFG.KAI_REBRUSH === false && CFG.REBIRTH_CONFIRM === true && CFG.DEATH_FREEZE === true,
  '不重刷 / 转世确认 / 到期冻结');
chk(!('APT_SPEED' in CFG) && !('资质速度系数' in CFG), '资质速度系数作废（只留天赋每日经验）');
chk(CFG.CODEX_COLUMNS === 5, '图鉴每排 5 种');
chk(CFG.WINE.damageMul === 1.05 && CFG.WINE.speedDelta === -5 && CFG.WINE.days === 1, '青竹酒数值');
chk(!!G("ITEM_FIXED['青竹酒']"), '物品表含青竹酒');
chk(G('typeof allItems') === 'function' && G('allItems(true)').some(x => x.类型 === '蛊虫'), '蛊可以出售（进入出售列表）');

// ---------- 第九轮：酒肆 / 客栈 ----------
G('inventory["青竹酒"]=1;gameDays=10;drink()');
chk(G('wineUntilDays') === 11 && G('inventory["青竹酒"]') === 0, '饮用青竹酒 → 1 游戏天 buff');
chk(Math.abs(G('dmgMul()') - 1.05) < 1e-9, '全部造成伤害 ×1.05');
G('fight=null;fightKind="arena";initFight()');
chk(G('fight').units[0].speed === G('speed') - 5, '战斗速度 −5（不改地图移动）');
G('fight=null');
G('hp=100;innRest()');
chk(G('hp') === G('hpMax'), '客栈歇脚回满气血');
chk(G('TILE_DESC["酒肆"]').includes('青竹酒') && G('TILE_DESC["客栈"]').includes('打听'), '酒肆/客栈地块说明已开');
chk(src.includes('瀑布与花酒传承先不确定') && src.includes('（功能挂起）'),
  '瀑布与花酒传承先不确定（保持挂起）');

// ---------- 第九轮：图鉴 ----------
G('codexSel={zhuan:[1],schools:[]};renderCodex()');
chk(G('codexSel.zhuan').length === 1 && G('codexSel.schools').length === 0, '图鉴转数/流派多选状态');
const GL = JSON.parse(fs.readFileSync(path.join(ROOT, '蛊虫图鉴.json'), 'utf8')).蛊虫;
const sorted = ENGINE.codexSorted(GL);
chk(sorted.every((g, i, a) => i === 0 || a[i - 1].转数 <= g.转数), '引擎：从上到下从一转开始');
const f1 = ENGINE.codexFilter(GL, [1], []);
const f2 = ENGINE.codexFilter(GL, [1, 2], ['力道', '魂道']);
chk(f1.length > 0 && f1.every(g => g.转数 === 1), '引擎：一转筛选');
chk(f2.length > 0 && f2.every(g => [1, 2].includes(g.转数) && ['力道', '魂道'].includes(g.流派)),
  '引擎：转+流派多选（组内 OR / 组间 AND）');
chk(ENGINE.CFG.CODEX_COLUMNS === 5, '引擎：每排 5 种 / 列不限');

// ---------- 第九轮：昏迷 / 到期 / 转世 ----------
G('stones=100;fight=null;ko=false;gameDays=20;doKO()');
chk(G('koUntilDays') === 20.5 && G('ko') === true, '战败：0.5 游戏天后由世界时钟驱醒');
G('wakeFromKO()');
chk(G('ko') === false && G('hp') === Math.round(G('hpMax') * 0.2), '醒来 20% 血');
G('fight={units:[],progress:{},running:true};waitingAction=true;pathQueue=[[1,6]];moving=true;burnedDays=100*365;dead=false;checkDeath()');
chk(G('dead') === true && G('fight') === null && G('waitingAction') === false &&
    G('pathQueue').length === 0 && G('moving') === false,
  'Q11：到期冻结实体 / 强制结束战斗 / 清寻路 / 只能转世');
chk(G('typeof askConfirm') === 'function', '主动转世走二次确认');
G('rebirth()');
chk(G('phase') === 'kaiqiao' && G('wineUntilDays') === 0 && G('koUntilDays') === 0,
  '转世重走开窍并清空本轮新状态');

// ---------- 服务端引擎共用 ----------
chk(ENGINE.meritPrice(10) === 4 && ENGINE.CFG.KO_DAYS === 0.5, 'engine.js 与主入口口径一致');
chk(typeof ENGINE.findPath === 'function' && typeof ENGINE.refreshShop === 'function', '引擎含寻路/商店刷新权威判定');

// ---------- 第十轮断言 ----------
// 名录重建：误录删除 / 材料 / 修订机制
const GU_ALL = JSON.parse(fs.readFileSync(path.join(ROOT, '蛊虫图鉴.json'), 'utf8'));
const MAT_ALL = JSON.parse(fs.readFileSync(path.join(ROOT, '材料图鉴.json'), 'utf8'));
chk(GU_ALL.蛊虫.length === 275 && GU_ALL.噪声候选.length === 0, '名录重建：入册 275 / 噪声候选 0（2v 全删）');
chk(!('误录删除' in GU_ALL.meta) && !GU_ALL.蛊虫.some(g => ['此虫', '炼丹师蛊', '贼人蛊'].includes(g.名称)),
  '误录彻底删除，旧档误录不再入册、不留附录');
chk(MAT_ALL.材料.length === 90 && Object.keys(MAT_ALL.meta['分类小计（实际）']).length === 6,
  '材料图鉴：90 条去重材料 / 6 类');
chk(GU_ALL.修订机制.月相八相.length === 8 && Object.keys(GU_ALL.修订机制.一转数值条目).length === 16,
  '修订机制：完整 8 月相 + 16 条一转数值（仅登记）');
chk(GU_ALL.修订机制.数值接入状态.includes('暂不接入') && G('moonBonus()') === 1,
  '修订数值未接入战斗，moonBonus 仍 ×1');

// 主入口：判定全部薄适配，不再留重复 CFG / MAPS
chk(!src.includes('const CFG={') && !src.includes('const MAPS={'), '单机原型已无重复 CFG / MAPS 定义');
['E.findPath', 'E.encounter', 'E.refreshShop', 'E.codexFilter', 'E.rollDrop', 'E.clanStipend',
 'E.tickDays', 'E.dailyExpGain', 'E.kaiStep', 'E.battleTick', 'E.makeEnemy', 'E.damageMul',
 'E.koUntil', 'E.levelUp', 'E.materialFilter'].forEach(k =>
  chk(src.includes(k), '判定收归：主入口委托 ' + k));

// 图鉴三标签：材料筛选 / 机制渲染
const mats = ENGINE.materialFilter(MAT_ALL.材料, ['矿物 / 石料'], '元石');
chk(mats.length > 0 && mats.every(x => x.分类 === '矿物 / 石料' && x.名称.includes('元石')),
  '引擎：材料分类 + 名称检索（元石 / 仙元石）');
chk(ENGINE.materialCats(MAT_ALL.材料).length === 6 && ENGINE.codexKind('材料') === '材料',
  '引擎：6 类材料 / 图鉴标签合法化');
G('codexKind="材料";renderCodex()');
chk(G('codexKind') === '材料' && G('typeof renderCodexBody') === 'function', '单机图鉴切到「材料」标签');
G('codexKind="机制";renderCodex()');
chk(G('typeof renderMech') === 'function', '单机图鉴切到「机制」标签');

// 家主阁最小钩子
G('gameDays=0;clanKey="";stones=0;merit={古月寨:0,白家寨:0,熊家寨:0};'+
  'mapR=E.WORLD.REGIONS[village].birth.r+6;mapC=E.WORLD.REGIONS[village].birth.c-2;claimClan()');
chk(G('clanKey') === '1-1' && G('stones') === 2 && G('merit["古月寨"]') === 1,
  '家主阁族俸：+2 元石 / +1 功绩，记录月份键');
G('claimClan()');
chk(G('stones') === 2, '家主阁族俸每游戏月仅一次（重复领取被拒）');
chk(ENGINE.rollDrop([{ 名称: '月光蛊' }], () => 0).名称 === '月光蛊' &&
    ENGINE.rollDrop([{ 名称: '月光蛊' }], () => 0.99) === null,
  '引擎：掉落 20% 判定（rng 注入）');

// ---------- 第十一轮断言 ----------
chk(MAT_ALL.材料.length === 90, 'Q70：合写名拆开后材料 90 条');
chk(MAT_ALL.材料.some(x => x.名称 === '黄金') && MAT_ALL.材料.some(x => x.名称 === '天气') &&
    MAT_ALL.材料.some(x => x.名称 === '山气'), '合写名已拆成独立材料');
chk(!('误录删除' in GU_ALL.meta) && !('本轮删除条数' in GU_ALL.meta),
  'Q80：误录彻底删除，不保留任何附录或统计');
chk(GU_ALL.蛊虫.every(g => '机制陈述' in g), 'Q26：每条蛊虫都生成了纯机制陈述');
chk(GU_ALL.蛊虫.every(g => !/方源|白凝冰|曾经|这蛊/.test(g.机制陈述)), '纯机制陈述已剥离剧情/人物句');
chk(ENGINE.winExpOf(1, 0) === 50 && ENGINE.winExpOf(1, 1) === 60 && ENGINE.winExpOf(1, 3) === 87 &&
  ENGINE.winExpOf(2, 0) === 122 && ENGINE.winExpOf(3, 0) === 299,
  'Q4/Q93：胜利经验按上一阶递推 50/60/87→122→299（基数不固定）');
chk(ENGINE.qiaoSlots(1, 0) === 3 && ENGINE.qiaoSlots(2, 0) === 14, 'Q78：空窍槽位 3 / 14');
chk(ENGINE.leftYears(15 * 365 + 1) === 85, 'Q3：剩余寿元向上取整');
chk(ENGINE.levelStats(1, 1).power === Math.ceil(50 * 1.1), 'Q5：成长向上取整');
chk(ENGINE.findPathSafe(ENGINE.MAPS['古月寨'].grid, 0, 6, 5, 5).length > 0, '危险规避寻路可达');
chk(ENGINE.encounter('竹林深处', '竹林', { cd: 0, miss: 0 }, () => 0).probTile === '竹林', 'Q37 概率取目的格');
chk(ENGINE.CFG.IDLE_MODE === 'offline', '挂机 = 离线');
chk(src.includes('document.hidden') && src.includes("idle=document.hidden"), '单机原型按页面不可见近似离线挂机');
const HTML=fs.readFileSync(path.join(ROOT,'青茅山.html'),'utf8');
chk(HTML.includes('position:fixed;inset:0;z-index:90'), '战斗界面覆盖当前界面');
chk(src.includes("if(fight)return toast('战斗中不能移动'"), '发生战斗时不能移动');
chk(src.includes('KAI_TRAIL_SPEED') && src.includes('CFG.KAI_DOT_ADVANCE_PER_STEP'),
  '开窍动画：光点与视线同步缓慢前移（第十五轮，非第一人称）');
chk(src.includes('E.resolvePlayerAction'), '单机行动结算收归引擎（支持治疗蛊）');
chk(src.includes('本页只登记机制词条，不收录任何蛊虫'), '机制图鉴不收录蛊虫');
chk(G('E.findPathSafe') !== undefined, '主入口已切到安全寻路');

// ---------- 第十二轮断言 ----------
chk(ENGINE.GU_SKILLS['灵涎蛊'].真元 === 30, 'Q85：灵涎蛊消耗 30 真元');
chk(ENGINE.ITEM_FIXED['青竹酒'].仅酒肆 === true, '商铺青竹酒已删：仅酒肆出售');
chk(src.includes('!ITEM_FIXED[n].仅酒肆'), '单机商铺购买列表已排除青竹酒');
const CLIENT=fs.readFileSync(path.join(ROOT,'server','client.html'),'utf8');
const IDX=fs.readFileSync(path.join(ROOT,'server','index.js'),'utf8');
chk(CLIENT.includes('!x.wineOnly') && CLIENT.includes('trade2') && CLIENT.includes('tBagBtn'),
  '联机客户端：商铺去酒 + 左右双交易面板 + 背包按钮');
chk(CLIENT.includes('tLockOther') && CLIENT.includes("other.locked?'on':''"),
  '对方锁定时右边锁定按钮亮起');
chk(IDX.includes("case 'trade_update'") && IDX.includes("case 'trade_lock'") &&
    IDX.includes('function tradeSettle') && IDX.includes('a.locked && t.payload.b.locked'),
  '服务端：背包放入 / 各自锁定 / 双方锁定才成交');
chk(IDX.includes('fixed.仅酒肆'), '服务端：青竹酒只在酒肆可买');
const MAINHTML=fs.readFileSync(path.join(ROOT,'青茅山.html'),'utf8');
chk(MAINHTML.includes('id="tradeModal"') && src.includes('function openTradeDemo') && src.includes('checkTradeDemo'),
  '单机原型与联机客户端同步：同样的左右双面板演示');
for(const f of ['打开联机客户端.bat','联机客户端.url'])
  chk(fs.existsSync(path.join(ROOT,f)), '包内快捷打开联机客户端文件：'+f);

// ---------- 第十三轮断言 ----------
const ENGINEJS=fs.readFileSync(path.join(ROOT,'engine.js'),'utf8');
chk(IDX.includes('t.payload[side].locked = !t.payload[side].locked') &&
    CLIENT.includes('取 消 锁 定') && src.includes('d.mineLocked=!d.mineLocked'),
  'Q94：服务端锁定按钮 toggle，再次点击取消锁定');
chk(ENGINEJS.includes('LEVEL_MANUAL: true') && ENGINEJS.includes('function canLevel') &&
    IDX.includes("case 'level_up'") && IDX.includes('canLevel: E.canLevel(p)'),
  '进阶改为手动：引擎只给 canLevel，服务端按一次点一阶处理');
chk(!src.includes('while(exp>=expNeed&&g++<20)') && !IDX.includes('while (p.exp >= p.expNeed && guard++ < 20)'),
  '双端不再有自动升级循环');
G('exp=expNeed+10;tryLevel()');
chk(G('xiao')===0, '经验满也不自动进阶');
G('manualLevel()');
chk(G('xiao')===1 && G('expNeed')>500, '手动进阶一次小阶：经验扣除 / 需求链推进');
chk(MAINHTML.includes('id="btnLevel"') && CLIENT.includes('id="btnLevel"'), '双端手动进阶按钮');
chk(IDX.includes("case 'spar_offer'") && IDX.includes('function advanceSparFights') &&
    CLIENT.includes('function renderSpar') && MAINHTML.includes("fightKind==='spar'"),
  '玩家切磋：进实际战斗、服务端按战斗结果裁定（双端同步）');
chk(MAINHTML.includes('id="qiaoBtn"') && MAINHTML.includes('id="qiaoModal"') &&
    CLIENT.includes('function renderQiaoPanel') && MAINHTML.includes('slot-grid') && CLIENT.includes('slot-grid'),
  '空窍二字做成按钮 / 放大面板 / 横排加号槽格（双端）');
chk(MAINHTML.includes('function slotRowCount') && src.includes('Math.max(2,Math.ceil(Math.min(equipped.length+1,cap)/5))'),
  '先显示两排，两排满才开第三排（按 5 个一排）');
chk(src.includes('function openBagForEquip') && CLIENT.includes('function openBagPick'),
  '点加号进背包页面选蛊虫放入');
G('zhuan=1;xiao=0;equipped=[];bag.add("月光蛊");equipGu("月光蛊")');
chk(G('equipped.length')===1 && G('equipped[0]')==='月光蛊', '空窍：从背包放入蛊虫');
G('zhuan=3;xiao=3;equipped=Array.from({length:9},(_,i)=>"蛊"+i)');
chk(G('slotRowCount()')===2, '放入 9 只时仍只显示两横排');
G('equipped=Array.from({length:10},(_,i)=>"蛊"+i)');
chk(G('slotRowCount()')===3, '两横排都满（10 只）后开启第三横排');
chk(src.includes('const gu=[...equipped]') && CLIENT.includes('(me.equipped||[])') &&
    IDX.includes('const equipped = p.equipped || []'),
  '只有放入空窍的蛊虫才可在战斗释放、效果才生效');
chk(IDX.includes('function tradeProblem') && IDX.includes('已放入空窍，不能交易') &&
    MAINHTML.includes('不能出售，请先卸下'),
  'Q103：已装备蛊虫不能交易 / 不能出售，须先卸下');
chk(!MAINHTML.includes('（照搬现实，加成挂起）') && !MAINHTML.includes('（加成挂起）') &&
    !CLIENT.includes('（加成 ×') && !ENGINEJS.includes('（月相×'),
  '月相后面的括号及括号内容全部去掉，只保留月相');
chk(JSON.stringify(require(path.join(ROOT,'schema.json'))).includes('第十四轮裁定'),
  '字典已登记第十四轮裁定');

// ---------- 第十四轮断言 ----------
chk(ENGINE.CFG.TALENT_DAILY['丁等']===0.008 && ENGINE.CFG.TALENT_DAILY['丙等']===0.012 &&
    ENGINE.CFG.TALENT_DAILY['乙等']===0.016 && ENGINE.CFG.TALENT_DAILY['甲等']===0.02 &&
    ENGINE.CFG.STONE_BUFF_DAILY===0.02,
  '天赋日增更正：丁0.8% / 丙1.2% / 乙1.6% / 甲2%，元石 2% 不变');
chk(typeof ENGINE.addExp==='function', '引擎新增 addExp（经验封顶）');
const _cap={exp:490,expNeed:500};
chk(ENGINE.addExp(_cap,99)===10 && _cap.exp===500, 'Q99：经验满后不再增加，溢出不保留');
chk(IDX.includes('E.addExp(p, wx)') && IDX.includes('E.addExp(p, E.dailyExpGain') &&
    src.includes('exp=Math.min(expNeed,exp+wx)') && src.includes('exp=Math.min(expNeed,exp+E.dailyExpGain'),
  '双端胜利经验 / 每日经验都封顶');
chk(IDX.includes("case 'spar_action'") && IDX.includes('function endSpar') &&
    IDX.includes('advanceSparFights()') && CLIENT.includes('type:\'spar_action\''),
  '切磋真战斗：服务端 spar_action 结算 + 50ms 会话推进 + 客户端发行动');
chk(IDX.includes("case 'player_info'") && CLIENT.includes('function showPlayerPanel') &&
    CLIENT.includes("type:'player_info'") && MAINHTML.includes('function openPlayerDemo'),
  '点玩家先进人物面板（含发起交易 / 发起切磋按钮），双端同步');
chk(!MAINHTML.includes('第一人称 · 暗河') && MAINHTML.includes('id="kaiDot"') &&
    MAINHTML.includes('id="kaiVision"') && CLIENT.includes('id="kaiDotC"') &&
    CLIENT.includes('id="kaiVisionC"'),
  '开窍大典改为光点向前前进 + 视线范围（不再是第一人称）');
chk(ENGINEJS.includes('KAI_DOT_SIZE') && ENGINEJS.includes('KAI_VISION_RANGE') &&
    ENGINEJS.includes('KAI_VISION_ANGLE') && ENGINEJS.includes('KAI_TRAIL_SPEED') &&
    IDX.includes('kaiDotSize: CFG.KAI_DOT_SIZE'),
  '光点 / 视线暂定数值已填进 CFG 并下发');
chk(IDX.includes('已放入空窍，不能交易') && IDX.includes('不能出售，请先卸下') &&
    CLIENT.includes('!(me.equipped||[]).includes(it.name)'),
  'Q103：装备蛊不能交易 / 出售，背包选择器也过滤');
chk(!IDX.includes('function sparScore'), '一次性裁定 sparScore 已移除（以实际结果为准）');
chk(JSON.stringify(require(path.join(ROOT,'schema.json'))).includes('第十四轮裁定'),
  '字典已登记第十四轮裁定');

// ---------- 第十五轮断言 ----------
chk(ENGINE.CFG.KAI_DOT_ADVANCE_PER_STEP===0.12 && ENGINE.CFG.KAI_DOT_ADVANCE_MAX===6 &&
    ENGINE.CFG.KAI_DOT_SIZE===14 && ENGINE.CFG.KAI_VISION_RANGE===120 &&
    ENGINE.CFG.KAI_VISION_ANGLE===90 && ENGINE.CFG.KAI_TRAIL_SPEED===140,
  'Q106：光点/视线暂定数值判定合适，不改；另加同步前移系数 0.12 / 上限 6');
for(const k of ['id="sky"','id="flowers"','id="water"','id="kaiDark"','--kai-advance',
               '视线之外变暗','暗河 / 月兰花海保留','let modalZ=40','id="cxFilters"',
               "isMech?'none':''",'sparGiveUp','display:inline-flex'])
  if(!MAINHTML.includes(k)) bad.push('单机原型缺：'+k);
chk(true, '单机：暗河花海保留 / 视线外变暗 / 光点同步 / 面板置顶 / 筛选横排 / 机制无筛选 / 认输');
for(const k of ['id="kaiSky"','id="kaiFlowers"','id="kaiDarkC"','--kai-advance',
               "box.style.display='none'",'spar_surrender','sparGiveUp','display:inline-flex'])
  if(!CLIENT.includes(k)) bad.push('联机客户端缺：'+k);
chk(true, '联机：暗河花海保留 / 视线外变暗 / 筛选横排 / 机制无筛选 / 认输');
chk(IDX.includes("case 'spar_surrender'") && IDX.includes("reason === 'surrender'") &&
    IDX.includes('对方认输') && IDX.includes('kaiDotAdvancePerStep'),
  '服务端：认输意图 / 认输文案 / 同步系数下发');
chk(IDX.includes('不列蛊名、不显示具体数值') && !IDX.includes('aptitude: q.aptitude'),
  'Q109：服务端只回传转数与阶数');
chk(JSON.stringify(require(path.join(ROOT,'schema.json'))).includes('第十五轮裁定'),
  '字典已登记第十五轮裁定');

// ---------- 阶段1 断言 ----------
chk(ENGINE.WORLD && ENGINE.WORLD.rows === 300 && ENGINE.WORLD.cols === 400 && !!ENGINE.viewportOf && !!ENGINE.findPathWorld &&
    !!ENGINE.regionFactionAt && !!ENGINE.gateNeedsTwo,
  'engine.js：全局大地图 / 视口 / 归属 / 出寨门槛 已导出');
for(const k of ['E.viewportOf(mapR,mapC)','E.findPathWorld','E.passableWorld','E.regionFactionAt','E.gateNeedsTwo',
               "factionKey()",'submitTask','tile.wall','tile.grass','超出视野范围'])
  if(!MAINHTML.includes(k)) bad.push('单机原型缺：'+k);
chk(true, '单机原型：全局视口地图 / 连续大地图 / 寨墙草地 / 提交制 / 族俸归属');
chk(ENGINE.WORLD.rows === 300 && ENGINE.WORLD.cols === 400 &&
    ENGINE.WORLD.rows*ENGINE.WORLD.cols === 120000,
  '阶段2m：地图 300×400 = 120000 格（南疆整图）');
chk(Object.keys(ENGINE.WORLD.PLACES||{}).length === 70 &&
    !!ENGINE.WORLD.PLACES['月下竹林'] && typeof ENGINE.placeInfo === 'function',
  '阶段2l：70 个地点与 placeInfo 由同源 engine 提供');
chk(ENGINE.CFG.HP_BIG === 1.6 && ENGINE.CFG.HP_SMALL === 1.2,
  '阶段2a：气血大阶 ×1.6 / 小阶 ×1.2');
chk(ENGINE.CFG.GU_TIERS[1].单体 === 50 && ENGINE.CFG.GU_TIERS[2].单体 === 210 &&
    ENGINE.CFG.GU_TIERS[3].单体 === 950 && typeof ENGINE.guTier === 'function',
  '阶段2b：蛊虫加强档位 50→210→950 由同源 engine 提供');
chk(ENGINE.makeEnemy('boarKing', 300).hp === 500,
  '阶段2b：野猪王 血500 已接入 makeEnemy');
chk(ENGINE.encounter('竹林深处','竹林深处',{cd:0,miss:0},()=>0.48).tier === 'boss' &&
    !ENGINE.encounter('竹林深处','竹林深处',{cd:0,miss:0},()=>0.90).hit,
  '阶段2b：Q136 同一次 roll 分段（普通40% / 首领15%）');
chk(Object.keys(ENGINE.WORLD.PLACE_AREAS).length === 63 &&
    Object.values(ENGINE.WORLD.PLACE_AREAS).every(a => a.总格数 >= 60 && a.边缘格数 > a.深处格数),
  '阶段2l：63 片地点区域，全部边缘厚于深处');
chk(Object.values(ENGINE.WORLD.PLACES).filter(p => p.类别 === '寨内建筑').length === 7 &&
    Object.values(ENGINE.WORLD.PLACES).filter(p => p.类别 === '寨内建筑').every(p => {
      const f = ENGINE.WORLD.REGIONS[p.归属山寨];
      return p.r >= f.r0 && p.r < f.r0+f.h && p.c >= f.c0 && p.c < f.c0+f.w &&
        ENGINE.tileWorld(p.r,p.c) === p.名称; }),
  '阶段2d：7 个建筑类地点已回寨内，酒肆/客栈不会再排到寨外');
chk(Object.values(ENGINE.WORLD.REGIONS).every(f => f.h === 14 && f.w === 13),
  '阶段2d：山寨外框略微放大到 14×13');
chk(ENGINE.isDeepTile('月下竹林·深处') && !ENGINE.isDeepTile('月下竹林'),
  '阶段2c：isDeepTile 区分深处高危 / 边缘低危');
const _DT = ENGINE.WORLD.DEEP_TILES, _MT = {'月下竹林':'月下竹林','月下竹林·深处':'月下竹林'};
chk(!ENGINE.encounter('月下竹林','月下竹林',{cd:0,miss:0},()=>0.48,_MT,_DT).hit &&
    ENGINE.encounter('月下竹林·深处','月下竹林·深处',{cd:0,miss:0},()=>0.48,_MT,_DT).tier === 'boss',
  '阶段2c：首领只在深处高危格出现');
chk(MAINHTML.includes('.tile.place') && MAINHTML.includes('E.WORLD.PLACES[t]') &&
    CLIENT.includes('.tile.place') && CLIENT.includes('PI[t]'),
  '阶段2a：双端地点色阶与说明同步');
for(const k of ['tile.rock','山岩','const enc=E.encounter(from,t'])
  if(!MAINHTML.includes(k)) bad.push('单机原型缺阶段1b：'+k);
for(const k of ['tile.rock','t===\'山岩\'','全图按遭遇表裁决'])
  if(!CLIENT.includes(k)) bad.push('联机客户端缺阶段1b：'+k);
chk(true, '阶段1b：山岩地格 / 野外恢复刷怪 / 双端同口径');
for(const k of ['kaiMotes','kai-mote','kaiMoteFly','seedKaiMotes'])
  if(!MAINHTML.includes(k)) bad.push('单机原型缺阶段1c微粒：'+k);
for(const k of ['kaiMotes','kaiFrame','applyKaiCfg','seedKaiMotes'])
  if(!CLIENT.includes(k)) bad.push('联机客户端缺阶段1c：'+k);
chk(true, '阶段1c：双端开窍大典动画同步 + 微粒汇聚');
for(const k of ['me.viewport','vp.r0','vp.c0','tile.wall','tile.grass','world.currentMerit',
                'bSubmit','submit_task','以玩家为中心'])
  if(!CLIENT.includes(k)) bad.push('联机客户端缺：'+k);
chk(true, '联机客户端：视口渲染 / 当前寨功绩 / 悬赏提交');
chk(JSON.stringify(require(path.join(ROOT,'schema.json'))).includes('阶段1裁定'),
  '字典已登记阶段1裁定');

// ---------- 阶段2e：四至五转收录 / 蛊虫与野怪战斗表现 ----------
const W45 = JSON.parse(fs.readFileSync(path.join(ROOT, '四至五转蛊虫表.json'), 'utf8'));
const GB = JSON.parse(fs.readFileSync(path.join(ROOT, '蛊虫战斗表.json'), 'utf8'));
const MB = JSON.parse(fs.readFileSync(path.join(ROOT, '怪物战斗表现.json'), 'utf8'));
chk(W45.蛊虫.length === 318 && W45.蛊虫.filter(x => x.转数 === 4).length === 148 &&
    W45.蛊虫.filter(x => x.转数 === 5).length === 170,
  '阶段2e：四至五转蛊虫手册收录 318 条（四转 148 / 五转 170）');
chk(Object.keys(GB.蛊虫).length === 496 && GB.meta.统计.effects总数 >= 600,
  '阶段2e/2t：战斗向 488 + 保留 8 = 496 条编译出 ' + GB.meta.统计.effects总数 + ' 条 effects');
chk(Object.keys(MB.怪物).length === 57 && Object.values(MB.怪物).every(x => x.traits.length > 0),
  '阶段2e：57 只野怪的「特点 / 首领特性 / 附带」全部编译成 traits（2q 删误录点）');
chk(ENGINE.GU_BATTLE && Object.keys(ENGINE.GU_SKILLS).length >= 496,
  '阶段2e/2t：同源 engine 的 GU_SKILLS 与修订表一致（≥496 条，含 2v F05 并入）');
chk(ENGINE.canCastGu('星镖蛊', 1) && !ENGINE.canCastGu('四胎蛊', 4) && ENGINE.canCastGu('剑气蛊', 4),
  '阶段2e/2s：不可使用蛊不进战斗表 / 4~5 转加转数门槛（按新文件）');
chk((ENGINE.GU_SKILLS['刀气蛊'].effects || []).some(e => e.type === 'damage' && e.value === 950),
  '阶段2e/2s：三转蛊「刀气蛊」群体伤害已按新文件结算');
{
  const p = { zhenyuan: 1000, zhenyuanMax: 1000, power: 50, wineUntilDays: 0,
    cooldowns: {}, buffs: {}, wet: 0, hots: {} };
  const en = ENGINE.makeEnemy('profile', 300, { 名称: '蜂王', HP: 650, 攻: 36, 减伤: 5, 速: 9 });
  const me = { id: 'me', me: true, name: '我', speed: 10, hp: 300, max: 300, atk: 50 };
  const ctx = { units: [me, en], player: p, worldDays: 0, rng: () => 0.99 };
  chk(en.traits.some(t => t.type === 'summon') && en.traits.some(t => t.type === 'on_hit_status'),
    '阶段2e：首领「蜂王」召唤 / 受击反附中毒 traits 注入');
  const r = ENGINE.enemyTurn(ctx, en, () => 0.99);
  chk(en.summons >= 1 && r.logs.some(x => x.includes('召唤')),
    '阶段2e：首领召唤位与额外伤害在战斗中真的结算');
}
chk(ENGINE.moonPhaseOfDays(0) === '新月' && ENGINE.moonPhaseOfDays(9) === '蛾眉月' &&
    ENGINE.moonBonusFor(['月相'], 0) === ENGINE.CFG.MOON_PHASE_FX[0].valueMul &&
    ENGINE.moonEffectFor(4).valueMul === 1.80,
  '阶段2r：冒险层 8 相循环 / 战斗锁定当日 / 八相倍率按手册接入');
chk(MAINHTML.includes('E.canCastGu(n,zhuan)') && MAINHTML.includes('E.enemyTurn') &&
    MAINHTML.includes('GU_EXT'),
  '阶段2e：单机原型接入转数门槛 / 野怪 traits / 四至五转收录');


// ---------- 阶段2f：小地图收起 / 图鉴详情 / 战斗面板 ----------
chk(MAINHTML.includes('id="miniFold"') && src.includes('qm_mini_fold') &&
    src.includes("w.classList.toggle('collapsed',c)"),
  '阶段2f：小地图一键收起 / 展开、状态记忆，收起后不再遮挡按钮');
chk(MAINHTML.includes('id="cxDetail"') && src.includes('function openCxDetail') &&
    src.includes("openCxDetail('蛊虫',g)") && src.includes("openCxDetail('材料',x)"),
  '阶段2f：图鉴蛊虫 / 材料点击弹出独立详情面板（机制陈述 / 战斗词条 / 转数门槛）');
chk(MAINHTML.includes('id="btStage"') && src.includes('btTrackHTML') &&
    src.includes('btCardHTML') && src.includes('btFloat') && src.includes('openBtUnit'),
  '阶段2f：战斗行动轨道 / 单位卡片 / 状态词条 / 日志 / 飘字 / 单位详情');
chk(src.includes('E.resolvePlayerAction') && src.includes('E.battleTick') &&
    src.includes('E.enemyTurn'),
  '阶段2f：只换 UI 层，战斗结算仍全部走同源 engine，服务端裁决口径不变');
let _ui2fErr = '';
try {
  G("openCxDetail('蛊虫',{名称:'月光蛊',转数:1,流派:'月道',机制陈述:'月刃',出现次数:3});" +
    "openCxDetail('材料',{名称:'兽骨',分类:'兽材',作用说明:'炼蛊辅料'});renderBattleStage();");
} catch (e) { _ui2fErr = e.message; }
chk(!_ui2fErr && G('typeof openCxDetail') === 'function' && G('typeof renderBattleStage') === 'function',
  '阶段2f：图鉴详情与战斗面板在 stub 环境可无异常渲染' + (_ui2fErr ? '：' + _ui2fErr : ''));


// ---------- 阶段2g：图鉴机制描述补全 ----------
const GJ2G = JSON.parse(fs.readFileSync(path.join(ROOT,'图鉴数据.js'),'utf8')
  .replace(/^window\.GU_DATA\s*=\s*/,'').replace(/;\s*$/,''));
const blank2g = s => !s || /待校订|未给出/.test(String(s));
const gu2g = n => GJ2G.蛊虫.find(x => x.名称 === n);
chk(GJ2G.蛊虫.length === 275 && GJ2G.蛊虫.filter(g => blank2g(g.机制陈述)).length <= 30,
  '阶段2g：1~3 转 275 条口径不变，空壳机制陈述降到 ' +
  GJ2G.蛊虫.filter(g => blank2g(g.机制陈述)).length + ' 条（原稿真没给作用）');
chk(/永久累计/.test(gu2g('豕蛊').机制陈述) && /缔结盟约/.test(gu2g('山盟蛊').机制陈述) &&
    /引燃状态/.test(gu2g('火油蛊').机制陈述),
  '阶段2g：豕蛊 / 山盟蛊 / 火油蛊 的机制陈述已按战斗表效果原文补全');
chk(gu2g('豕蛊').机制分句.length === 4 && gu2g('火油蛊').形态考据.length > 0,
  '阶段2g：原文分句 / 形态考据 独立成字段，旧口径陈述不丢');
chk(MAINHTML.includes('cxGuSections') && src.includes('原文分句') && src.includes('形态与考据'),
  '阶段2g：详情面板把分句并入机制陈述展示，不再「上面空、下面才有原文」');
let _g2gErr = '';
ctx.__g2g = gu2g('豕蛊');
try { vm.runInContext("openCxDetail('蛊虫',__g2g);", ctx); }
catch (e) { _g2gErr = e.message; }
chk(!_g2gErr, '阶段2g：补全后的豕蛊详情在 stub 环境无异常渲染' + (_g2gErr ? '：' + _g2gErr : ''));


// ---------- 阶段2h：地图三项修复 ----------
const W2H = JSON.parse(fs.readFileSync(path.join(ROOT,'大地图.json'),'utf8'));
const A2H = Object.values(W2H.PLACE_AREAS), G2H = W2H.grid;
const FR2H = Object.values(W2H.REGIONS).map(f=>[f.r0,f.c0,f.h,f.w]);
let road2h=0, eaten2h=0;
for (const a of A2H){
  if (a.名称 === '青茅山') continue;   // 阶段2m：核心区含寨框与山道，不参与路穿地区判定
  for (let r=Math.max(0,a.r-Math.ceil(a.rx));r<=Math.min(W2H.meta.rows-1,a.r+Math.ceil(a.rx));r++)
    for (let c=Math.max(0,a.c-Math.ceil(a.ry));c<=Math.min(W2H.meta.cols-1,a.c+Math.ceil(a.ry));c++){
      if (Math.hypot((r-a.r)/a.rx,(c-a.c)/a.ry)>1) continue;
      if (G2H[r][c]==='路') road2h++;
      if (FR2H.some(([r0,c0,h,w])=>r>=r0&&r<r0+h&&c>=c0&&c<c0+w)) eaten2h++;
    }
}
chk(road2h===0 && eaten2h===0,
  '阶段2h：路穿地区 '+road2h+' 格（旧 93）/ 寨框占地区 '+eaten2h+' 格（旧 81），均已归零');
chk(new Set(A2H.map(a=>a.r)).size>=12 && new Set(A2H.map(a=>a.c)).size>=12 &&
    A2H.length===63 && A2H.every(a=>a.总格数>=60),
  '阶段2l：63 片中心打散（不同行 '+new Set(A2H.map(a=>a.r)).size+' / 列 '+
  new Set(A2H.map(a=>a.c)).size+'），每片 ≥60 格');
const B2H = fs.readFileSync(path.join(ROOT,'建大地图.py'),'utf8');
chk(B2H.includes('scatter_centers') && B2H.includes('carve_road') && B2H.includes('frame_clear'),
  '阶段2h：生成脚本改为「先铺区域 → Dijkstra 绕行铺路」+ 撒点避寨框');

// ===== 阶段2n：进入门槛（单机同源） =====
chk(!!ENGINE.GATE_RULES && typeof ENGINE.gateCheck === 'function' &&
    MAINHTML.includes('gateApplyLocal') && MAINHTML.includes('id="tbGate"'),
  '阶段2n：单机原型门槛面板 + 同源判定已接入');
const GN={stones:1000,zhuan:3,permits:[],gatePass:{},wanted:false,vassalOf:'',dao:'正道',aptitudeTag:'',invited:false};
chk(ENGINE.gateCheck('商家·商家城',0,GN).cost===10 &&
    ENGINE.gateCheck('商家·商家城',3,GN).ok===false &&
    ENGINE.gateCheck('青茅山',3,GN).ok===true,
  '阶段2n：商家外城 10 元石 / 家城令牌硬门槛 / 青茅山本家自由');
// ===== 阶段2o：单机浮层 / 单次施放 / 机制落地台账 =====
chk(MAINHTML.includes('#fightCard{position:fixed') && MAINHTML.includes('z-index:58') &&
    MAINHTML.includes("fc.style.display='flex'"),
  '阶段2o：单机战斗面板浮于地图上层（fixed + z-index 58）');
chk(MAINHTML.includes('一次行动只能释放 1 只蛊虫或 1 个杀招') &&
    MAINHTML.includes('id="actKill" disabled') &&
    MAINHTML.includes("actionSeq=(actionSeq[0]===n)?[]:[n]") &&
    MAINHTML.includes("$('#actAttack').onchange"),
  '阶段2o：单机单次单选 1 只蛊虫 / 杀招占位 / 与普攻互斥');
chk(ENGINE.CFG.CAST_LIMIT === 1 && ENGINE.CFG.KILLMOVE_ENABLED === false &&
    MAINHTML.includes('机制落地台账.js') && MAINHTML.includes('mechLandHtml(MECH)'),
  '阶段2o：单机同源 CAST_LIMIT=1 + 机制落地台账已接入图鉴');
const _L = JSON.parse(fs.readFileSync(path.join(ROOT,'机制落地台账.json'),'utf8'));
chk(_L.统计.机制陈述空壳 === 27 && _L.落地清单.length >= 10 &&
    _L.词条落地['护盾'].关联蛊虫数 > 0,
  '阶段2o：机制落地台账统计与缺口清单同源可查');
// ===== 阶段2p：单机悬赏任务池 / 委托事件点 =====
const _pool2 = JSON.parse(fs.readFileSync(path.join(ROOT, '任务池.json'), 'utf8'));
chk(_pool2.统计.接入 === 31 && _pool2.统计.废弃 === 11 && _pool2.废弃.every(x => x.废弃理由),
  '阶段2p：任务池 31 接入 / 11 废弃逐条给理由');
chk(MAINHTML.includes('任务池.js') && MAINHTML.includes('function localBoard(') &&
    MAINHTML.includes('function acceptTask(') && MAINHTML.includes('function startTaskEvent(') &&
    MAINHTML.includes('tile.task-event') && MAINHTML.includes('data-tid') &&
    MAINHTML.includes('taskEventActive') && MAINHTML.includes('board_wrong_clan'),
  '阶段2p：单机同源刷榜 / 接取刷事件点 / 事件战斗收紧 / 8 条看板文案接入');
chk(typeof ENGINE.hashStr === 'function' && typeof ENGINE.taskEventSpot === 'function' &&
    !!ENGINE.taskEventSpot('白家寨', ['路'], [], 7),
  '阶段2p：单机可调用同源 taskEventSpot 在三寨内城选空地');
// ===== 阶段2q：源文档归档 / 清单定稿 / 材料口径关单 =====
const _dt2 = JSON.parse(fs.readFileSync(path.join(ROOT, '掉落表.json'), 'utf8'));
chk(_dt2.材料合计 === 83 && _dt2.蛊虫掉落索引.length === 19 &&
    fs.existsSync(path.join(ROOT, '蛊真人_青茅山历练点怪物与掉落表_数值机制版.txt')) &&
    fs.existsSync(path.join(ROOT, 'docs', '非剧情缺口清单_2q定稿.txt')),
  '阶段2q：掉落表汇总段 + 两份源文档 + 清单定稿均已归档');
const _mat2 = JSON.parse(fs.readFileSync(path.join(ROOT, '材料图鉴.json'), 'utf8'));
chk(!!_mat2.meta['2q裁定'] && _mat2.meta['合写名处理'].includes('拆开') && _mat2.meta['数字口径'].includes('Q69'),
  '阶段2q：材料图鉴 Q69 按实际关单 / Q70 合写名拆开关单');

// ===== 阶段2s：战斗节奏 / 三份修订表收录 =====
chk(ENGINE.CFG.TICK_UNITS === 1.0 && ENGINE.CFG.TRACK_MAX === 100,
  '阶段2s：只提 TICK_UNITS，速度值与 100 阈值不变');
const _rev2 = JSON.parse(fs.readFileSync(path.join(ROOT, '修订蛊虫收录表.json'), 'utf8'));
const _off2 = JSON.parse(fs.readFileSync(path.join(ROOT, '不可使用蛊虫表.json'), 'utf8'));
chk(Object.keys(_rev2.蛊虫).length >= 640 && Object.keys(_off2.蛊虫).length === 36 &&
    !ENGINE.canCastGu('死胎蛊', 5) && ENGINE.canCastGu('鬼焱蛊', 5),
  '阶段2t/2u：不可使用 36 条只收录 / ≥640 条索引 / q3 移动生效');

// ===== 阶段2t：合炼 / 新材料 / 延寿 =====
const _rc2 = JSON.parse(fs.readFileSync(path.join(ROOT, '合炼配方表.json'), 'utf8'));
const _cx2 = JSON.parse(fs.readFileSync(path.join(ROOT, '修订图鉴数据.json'), 'utf8'));
chk(_rc2.统计.配方总数 === 144 && Object.keys(ENGINE.REFINE_RECIPES).length === 144 &&
    ENGINE.refineRoutesOf('月光蛊').下游.length > 0 && _cx2.数量 >= 640,
  '阶段2t/2u：144 配方同源 / 合炼路线 / 图鉴按新表≥640 条');
const _d22 = JSON.parse(fs.readFileSync(path.join(ROOT, '2r数据.json'), 'utf8'));
chk(ENGINE.adventureOf(_d22.冒险层效果, ['百年寿蛊']).lifeBonusDays === 36500 &&
    ENGINE.GU_SKILLS['月旋蛊'].effects[0].value === 210,
  '阶段2t/q6/q7：数值合理化 + 延寿并入寿元总量');

console.log(bad.length ? 'FAIL:\n - ' + bad.join('\n - ') : 'OFFLINE_SMOKE_OK — 单机原型阶段2h全部通过');
process.exitCode = bad.length ? 1 : 0;
