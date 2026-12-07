/* server/smoke-stall.js —— 摆摊面板【交互层】冒烟
 * 用 vm + 极简 DOM stub 跑 摆摊面板.js 的 demo 模式：
 * 打开面板 → 渲染购买列表 / 筛选 chips → 打开购买确认 → 结算 → 切出售页 →
 * 背包选物 → 上架 → 下架 → 关闭。协议冒烟与渲染冒烟都测不到这一层。
 * 用法：node server/smoke-stall.js
 */
'use strict';
const fs = require('node:fs');
const path = require('node:path');
const vm = require('node:vm');
const ROOT = path.resolve(__dirname, '..');

const bad = [];
const chk = (c, m) => { if (!c) bad.push(m); else console.log('  ✓ ' + m); };

let bodyHTML = '';
const els = new Map();

function el(id) {
  const e = {
    id: id || '', _html: '', _cls: new Set(), _attrs: {}, _ev: {},
    style: {}, dataset: {}, value: '', disabled: false, textContent: '', title: '',
    max: '',
    parentNode: { removeChild(x) { x._cls.add('st-hidden'); } },  // 模拟 DOM 移除
    classList: {
      add(c) { e._cls.add(c); }, remove(c) { e._cls.delete(c); },
      toggle(c, f) { if (f === undefined) f = !e._cls.has(c); f ? e._cls.add(c) : e._cls.delete(c); },
      contains(c) { return e._cls.has(c); }
    },
    getAttribute(k) { return Object.prototype.hasOwnProperty.call(e._attrs, k) ? e._attrs[k] : null; },
    setAttribute(k, v) { e._attrs[k] = String(v); },
    addEventListener(ev, fn) { e._ev[ev] = fn; },
    querySelectorAll() { return []; }, querySelector() { return null; },
    closest() { return null; }, insertAdjacentHTML() {}, focus() {}, remove() {}
  };
  Object.defineProperty(e, 'innerHTML', {
    get() { return e._html; }, set(v) { e._html = String(v); }
  });
  return e;
}
function get(id) {
  if (!els.has(id)) els.set(id, el(id));
  return els.get(id);
}
const tabBuy = el('tab-buy'), tabSell = el('tab-sell');
tabBuy.setAttribute('data-st-tab', 'buy');
tabSell.setAttribute('data-st-tab', 'sell');

const document = {
  body: { insertAdjacentHTML(pos, html) { bodyHTML += html; } },
  getElementById(id) { return bodyHTML ? get(id) : null; },  // 未注入 DOM 前返回 null
  querySelector(sel) { return sel && sel.charAt(0) === '#' ? get(sel.slice(1)) : el('tmp'); },
  querySelectorAll(sel) { return sel === '.st-tab' ? [tabBuy, tabSell] : []; },
  addEventListener() {}
};
const ctx = {
  document, console, Math, Date, JSON, parseInt, parseFloat, String, Number, Array, Object, Set,
  setTimeout: () => 1, clearTimeout: () => {}, window: {}
};
vm.createContext(ctx);
ctx.window = ctx;   // 浏览器里 window === globalThis，vm 里需显式对齐
vm.runInContext(fs.readFileSync(path.join(ROOT, '摆摊面板.js'), 'utf8'), ctx);

function fire(id, target) { const e = els.get(id); if (e && e._ev.click) e._ev.click({ target: target || e }); }
function hit(sel, attr, val) {
  return { closest(s) { return s === sel ? { getAttribute: () => val } : null; } };
}
function countItem(html) { return (html.match(/class="st-item"/g) || []).length; }

const listings = [
  { id:'l01', name:'月光蛊', school:'月道', turn:1, price:12, stock:8, seller:'白家·醉肆', desc:'夜里发白光。', kind:'蛊虫' },
  { id:'l02', name:'风刃蛊', school:'风道', turn:1, price:14, stock:12, seller:'古月·商铺', desc:'一道口子。', kind:'蛊虫' },
  { id:'l03', name:'兽骨', school:'通用', turn:0, price:5, stock:120, seller:'古月·商铺', desc:'打怪剩下的。', kind:'物品' }
];
const bag = [
  { id:'b01', name:'铁甲蛊', school:'金道', turn:1, q:3, kind:'蛊虫', tradable:true, desc:'硬皮。' },
  { id:'b02', name:'灵涎蛊', school:'木道', turn:1, q:1, kind:'蛊虫', tradable:false, lock:'已装备，需先卸下', desc:'回血蛊。' }
];

ctx.__opt = { demo:true, closable:true, balance:1280, fee:0.01, listings:listings, bag:bag, slots:[] };
vm.runInContext('ST.open(__opt);', ctx);

chk(typeof ctx.window.ST === 'object' && vm.runInContext('ST.isOpen()', ctx), 'ST.open 打开面板');
chk(bodyHTML.includes('摆 摊') && bodyHTML.includes('st-exchange') && bodyHTML.includes('购 买'),
    '面板 DOM 含摆摊品牌 / 购买与出售双页签');
const buyList = get('stBuyList').innerHTML;
chk(countItem(buyList) === 3, '购买列表渲染 3 件在售');
chk(buyList.includes('月光蛊') && buyList.includes('12<small>元石</small>'), '商品行含名称与单价');
chk(get('stListMeta').textContent.includes('摆摊 · 在售 3 件'), '列表前缀为「摆摊」');
chk(get('stSchoolChips').innerHTML.includes('月道') && get('stTurnChips').innerHTML.includes('1转'),
    '流派 / 转数筛选 chips 渲染');
chk(get('stBalanceVal').textContent === '1,280', '元石余额千分位显示');

// 筛选：勾 1 转 → 材料（兽骨）不参与，剩 2 件；再点一次取消
fire('stTurnChips', hit('[data-st-turn]', 'data-st-turn', '1'));
chk(countItem(get('stBuyList').innerHTML) === 2 && !get('stBuyList').innerHTML.includes('兽骨'),
    '勾 1 转后材料不参与转数筛选');
fire('stTurnChips', hit('[data-st-turn]', 'data-st-turn', '1'));

// 搜索
const si = get('stSearchInput'); si.value = '风刃'; si._ev.input({ target: si });
chk(countItem(get('stBuyList').innerHTML) === 1 && get('stBuyList').innerHTML.includes('风刃蛊'),
    '关键词搜索命中名称');
si.value = ''; si._ev.input({ target: si });

// 购买确认 + 结算
fire('stBuyList', hit('[data-st-buy]', 'data-st-buy', 'l01'));
chk(get('stBuyCard').innerHTML.includes('月光蛊') && get('stBuyCard').innerHTML.includes('12 元石'),
    '购买确认弹窗含商品与合计');
fire('stConfirmBuyBtn');
chk(get('stBalanceVal').textContent === '1,268' && get('stBuyList').innerHTML.includes('库存 7'),
    'demo 结算扣元石并减库存');
chk(get('stBuyModal')._cls.has('st-hidden'), '结算后购买弹窗关闭');

// 切到出售页
tabSell._ev.click();
chk(!get('stSellPane')._cls.has('st-hidden') && get('stBuyPane')._cls.has('st-hidden'),
    '切到出售页后购买页隐藏');
chk((get('stSlots').innerHTML.match(/class="st-slot"/g) || []).length === 6, '出售货架 6 格');
chk(get('stSlots').innerHTML.includes('上架物品'), '空位提示渲染');

// 点空位 → 背包弹窗 → 选中可交易物品 → 上架
fire('stSlots', hit('[data-st-slot]', 'data-st-slot', '0'));
chk(!get('stBagModal')._cls.has('st-hidden') && get('stBagList').innerHTML.includes('铁甲蛊') &&
    get('stBagList').innerHTML.includes('已装备，需先卸下'), '背包弹窗含可交易与不可交易置灰项');
fire('stBagList', { closest(s) { return s === '[data-st-bag]'
  ? { getAttribute: k => k === 'data-st-locked' ? '0' : 'b01' } : null; } });
chk(get('stConfirmListBtn').disabled === true, '未填单价时上架按钮禁用');
const pi = get('stPriceInput'); pi.value = '30'; pi._ev.input({ target: pi });
chk(get('stConfirmListBtn').disabled === false, '填单价后上架按钮可用');
fire('stConfirmListBtn');
chk(get('stSlots').innerHTML.includes('铁甲蛊') && get('stSlots').innerHTML.includes('30<small>元石</small>') &&
    String(get('stSlotUsed').textContent) === '1', '上架后货架显示物品 / 单价 / 数量');

// 下架
const m = get('stSlots').innerHTML.match(/data-st-unlist="([^"]+)"/);
if (m) {
  fire('stSlots', { closest(s) { return s === '[data-st-unlist]' ? { getAttribute: () => m[1] } : null; } });
  chk(String(get('stSlotUsed').textContent) === '0', '下架后货架计数归零');
} else chk(false, '下架按钮 id 未渲染');

// 关闭
vm.runInContext('ST.close();', ctx);
chk(!vm.runInContext('ST.isOpen()', ctx), 'ST.close 后面板关闭');

console.log('----------------------------------------');
if (bad.length) {
  console.log('STALL_SMOKE_FAIL');
  bad.forEach(x => console.log('  ✗ ' + x));
  process.exit(1);
}
console.log('STALL_SMOKE_OK — 摆摊面板交互层全流程通过');
