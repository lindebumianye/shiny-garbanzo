/* ============================================================
 * 摆摊面板 · 交互层（window.ST）
 * 由 建2x摆摊面板.py 生成 / 同步，供双端内嵌与独立演示页共用。
 *
 * 两种模式：
 *  - demo:true   —— 独立演示页，内置结算（示例数据自洽，不触达服务端）
 *  - 宿主模式    —— 传 balance / listings / bag / slots 与 onList / onBuy /
 *                   onUnlist 回调；结算由宿主发起，服务端/单机回刷 ST.update()
 *
 * 数据字段（宿主可只给最小集，其余由 describe 补齐）：
 *  listings : [{id,name,price,stock,seller,mine,kind,school?,turn?,desc?}]
 *  bag      : [{id,name,q,kind,tradable?,lock?,school?,turn?,desc?}]
 *  slots    : [{id,name,qty,price,kind,school?,turn?,desc?}]   // 最多 6 格
 *  describe(name,kind) -> {school,turn,desc}                  // 可选，同源元数据
 * ============================================================ */
(function(){
'use strict';

var SCHOOLS_BASE = ['风道','金道','月道','木道','水道','火道','雷道','冰道','毒道',
                    '力道','奴道','剑道','骨道','魂道','通用'];
var TURNS = [1,2,3,4,5];

var o = null, listings = [], bag = [], slots = [], balance = 0;
var demo = false, closable = true, docBound = false;
var state = {
  tab:'buy', keyword:'', schools:new Set(), turns:new Set(),
  bagPick:null, buyTarget:null, buyQty:1, slotTarget:-1
};

function $(s){ return document.querySelector(s); }
function $$(s){ return Array.prototype.slice.call(document.querySelectorAll(s)); }
function esc(s){
  return String(s == null ? '' : s).replace(/[&<>"']/g, function(c){
    return {'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c];
  });
}
function fmt(n){ return String(n).replace(/\B(?=(\d{3})+(?!\d))/g, ','); }
function iconChar(name){ return name ? String(name).charAt(0) : '·'; }
function turnLabel(t, kind){
  if(!t) return kind === '物品' ? '物品' : (kind === '蛊虫' ? '蛊虫' : '材料');
  return t + '转';
}
function toast(msg){
  var el = document.getElementById('stToast');
  if(!el) return;
  el.textContent = msg;
  el.classList.add('show');
  clearTimeout(el._t);
  el._t = setTimeout(function(){ el.classList.remove('show'); }, 1800);
}

/* ------------------------- DOM 模板 ------------------------- */
var TEMPLATE = [
'<div class="st-overlay st-hidden" id="stOverlay">',
'  <div class="st-exchange" id="stExchange">',
'    <div class="st-head">',
'      <div class="st-head-left">',
'        <div class="st-brand">摆 摊</div>',
'        <div class="st-tabs">',
'          <button class="st-tab active" data-st-tab="buy">购 买</button>',
'          <button class="st-tab" data-st-tab="sell">出 售</button>',
'        </div>',
'      </div>',
'      <div class="st-head-right">',
'        <div class="st-balance"><span class="st-lbl">元石</span><span class="st-val" id="stBalanceVal">0</span></div>',
'        <button class="st-close" id="stPanelClose" title="关闭摆摊">×</button>',
'      </div>',
'    </div>',
'    <div class="st-search" id="stSearchBar">',
'      <svg viewBox="0 0 24 24" fill="none" stroke-width="2" stroke-linecap="round">',
'        <circle cx="11" cy="11" r="7"></circle><path d="M20 20l-3.5-3.5"></path>',
'      </svg>',
'      <input id="stSearchInput" type="text" placeholder="搜索蛊虫、材料…" autocomplete="off">',
'      <button class="st-clear" id="stClearSearch" aria-label="清空">×</button>',
'    </div>',
'    <div class="st-filters" id="stFilterBar">',
'      <div class="st-row"><span class="st-label">流派</span><div class="st-chips" id="stSchoolChips"></div></div>',
'      <div class="st-row"><span class="st-label">转数</span><div class="st-chips" id="stTurnChips"></div></div>',
'      <div class="st-actions st-hidden" id="stFilterActions">',
'        <button class="st-link" id="stResetFilter">清空筛选</button>',
'      </div>',
'    </div>',
'    <div class="st-body" id="stBuyPane">',
'      <div class="st-meta" id="stListMeta"></div>',
'      <div id="stBuyList"></div>',
'    </div>',
'    <div class="st-body st-hidden" id="stSellPane">',
'      <div class="st-sellhead">',
'        <span class="st-selltip" id="stSellTip">点击空位，从背包选择可交易物品上架</span>',
'        <span class="st-sellcount">货架 <b id="stSlotUsed">0</b> / 6</span>',
'      </div>',
'      <div class="st-slots" id="stSlots"></div>',
'    </div>',
'  </div>',
'  <div class="st-mask st-hidden" id="stBagModal">',
'    <div class="st-modal">',
'      <div class="st-modal-head">',
'        <span class="st-modal-title">选择上架物品</span>',
'        <button class="st-modal-close" data-st-close="stBagModal">×</button>',
'      </div>',
'      <div class="st-modal-body">',
'        <div class="st-bagsearch">',
'          <svg viewBox="0 0 24 24" width="15" height="15" fill="none" stroke="#77828f" stroke-width="2" stroke-linecap="round">',
'            <circle cx="11" cy="11" r="7"></circle><path d="M20 20l-3.5-3.5"></path>',
'          </svg>',
'          <input id="stBagSearch" type="text" placeholder="搜索背包…" autocomplete="off">',
'        </div>',
'        <div class="st-baglist" id="stBagList"></div>',
'      </div>',
'      <div class="st-modal-foot" id="stBagFoot">',
'        <div class="st-field"><span class="st-foot-label">数量</span>',
'          <div class="st-stepper">',
'            <button id="stQtyMinus">−</button><input id="stQtyInput" type="number" value="1" min="1">',
'            <button id="stQtyPlus">+</button>',
'          </div>',
'        </div>',
'        <div class="st-field"><span class="st-foot-label">单价</span>',
'          <div class="st-pricefield"><input id="stPriceInput" type="number" min="1" placeholder="0"><span>元石</span></div>',
'        </div>',
'        <div class="st-foot-spacer"></div>',
'        <button class="st-btn primary" id="stConfirmListBtn" disabled>上 架</button>',
'      </div>',
'    </div>',
'  </div>',
'  <div class="st-mask st-hidden" id="stBuyModal">',
'    <div class="st-modal" style="max-width:420px;">',
'      <div class="st-modal-head">',
'        <span class="st-modal-title">确认购买</span>',
'        <button class="st-modal-close" data-st-close="stBuyModal">×</button>',
'      </div>',
'      <div class="st-modal-body"><div class="st-buycard" id="stBuyCard"></div></div>',
'      <div class="st-modal-foot">',
'        <div class="st-field"><span class="st-foot-label">数量</span>',
'          <div class="st-stepper">',
'            <button id="stBuyMinus">−</button><input id="stBuyQty" type="number" value="1" min="1">',
'            <button id="stBuyPlus">+</button>',
'          </div>',
'        </div>',
'        <div class="st-foot-spacer"></div>',
'        <button class="st-btn primary" id="stConfirmBuyBtn">购 买</button>',
'      </div>',
'    </div>',
'  </div>',
'  <div id="stToast"></div>',
'</div>'
].join('\n');

/* ------------------------- 数据规范化 ------------------------- */
function fill(x){
  var d = (o && o.describe) ? (o.describe(x.name, x.kind || '') || {}) : {};
  return {
    school: (x.school != null && x.school !== '') ? String(x.school) : (d.school || '通用'),
    turn:   (x.turn != null && x.turn !== '') ? Number(x.turn) : (d.turn != null ? Number(d.turn) : 0),
    desc:   x.desc || d.desc || ''
  };
}
function normListing(x){
  var m = fill(x);
  return { id:String(x.id), name:x.name, school:m.school, turn:m.turn,
           price:+x.price || 0, stock:+x.stock || 0, seller:x.seller || '—',
           desc:m.desc, mine:!!x.mine, kind:x.kind || '' };
}
function normBag(x){
  var m = fill(x);
  return { id:String(x.id), name:x.name, school:m.school, turn:m.turn,
           q:+x.q || 0, kind:x.kind || '', desc:m.desc,
           tradable:x.tradable !== false, lock:x.lock || '' };
}
function normSlot(x){
  var m = fill(x);
  return { id:String(x.id), name:x.name, school:m.school, turn:m.turn,
           qty:+x.qty || 0, price:+x.price || 0, kind:x.kind || '', desc:m.desc };
}
function absorb(n){
  if(!n) return;
  o = n;
  balance = (n.balance == null ? balance : (Number(n.balance) || 0));
  demo = !!n.demo;
  closable = n.closable !== false;
  listings = (n.listings || []).map(normListing);
  bag = (n.bag || []).map(normBag);
  slots = (n.slots || []).slice(0, 6).map(normSlot);
}

/* ------------------------- 渲染 ------------------------- */
function schoolPool(){
  var seen = {}, out = [];
  SCHOOLS_BASE.forEach(function(s){ if(!seen[s]){ seen[s] = 1; out.push(s); } });
  listings.concat(bag).forEach(function(x){
    String(x.school || '').split(/[\/／、,，|｜]+/).forEach(function(s){
      s = s.trim();
      if(s && !seen[s]){ seen[s] = 1; out.push(s); }
    });
  });
  return out;
}
function renderChips(){
  var sb = $('#stSchoolChips');
  if(sb) sb.innerHTML = schoolPool().map(function(s){
    return '<button class="st-chip' + (state.schools.has(s) ? ' on' : '') +
           '" data-st-school="' + esc(s) + '">' + esc(s) + '</button>';
  }).join('');
  var tb = $('#stTurnChips');
  if(tb) tb.innerHTML = TURNS.map(function(t){
    return '<button class="st-chip' + (state.turns.has(t) ? ' on' : '') +
           '" data-st-turn="' + t + '">' + t + '转</button>';
  }).join('');
  var act = $('#stFilterActions');
  if(act) act.classList.toggle('st-hidden', !(state.schools.size || state.turns.size));
}
function getFilteredListings(){
  var kw = state.keyword.trim().toLowerCase();
  return listings.filter(function(it){
    if(kw){
      var hay = (it.name + ' ' + it.desc + ' ' + it.seller).toLowerCase();
      if(hay.indexOf(kw) === -1) return false;
    }
    if(state.schools.size){
      var parts = String(it.school || '').split(/[\/／、,，|｜]+/).map(function(s){ return s.trim(); });
      if(!parts.some(function(s){ return state.schools.has(s); })) return false;
    }
    if(state.turns.size){
      if(!it.turn) return false;              // 材料 / 物品不参与转数筛选
      if(!state.turns.has(it.turn)) return false;
    }
    return true;
  });
}
function renderBuyList(){
  var list = getFilteredListings(), box = $('#stBuyList');
  if(!box) return;
  var meta = $('#stListMeta');
  if(meta) meta.textContent = '摆摊 · 在售 ' + list.length + ' 件' +
    ((state.keyword || state.schools.size || state.turns.size) ? '（已筛选）' : '') +
    '　·　点击「购买」选择数量';
  if(!list.length){
    box.innerHTML = '<div class="st-empty"><div class="st-big">没有找到符合条件的物品</div>换个关键词，或清空筛选</div>';
    return;
  }
  box.innerHTML = list.map(function(it){
    var soldOut = it.stock <= 0, afford = balance >= it.price;
    var label = soldOut ? '售罄' : (it.mine ? '自己的摊位' : (afford ? '购买' : '元石不足'));
    var dis = soldOut || it.mine || !afford;
    return '<div class="st-item" data-st-id="' + esc(it.id) + '">' +
      '<div class="st-icon turn-' + (it.turn || 0) + '">' + esc(iconChar(it.name)) + '</div>' +
      '<div class="st-main">' +
        '<div class="st-title">' + esc(it.name) +
          '<span class="st-tag">' + esc(turnLabel(it.turn, it.kind)) + ' · ' + esc(it.school) + '</span>' +
        '</div>' +
        '<div class="st-desc">' + esc(it.desc) + '</div>' +
        '<div class="st-seller">' + esc(it.seller) + '</div>' +
      '</div>' +
      '<div class="st-item-actions">' +
        '<div class="st-pricebox"><div class="st-price">' + fmt(it.price) + '<small>元石</small></div>' +
          '<div class="st-stock">' + (soldOut ? '已售罄' : '库存 ' + fmt(it.stock)) + '</div></div>' +
        '<button class="st-btn" ' + (dis ? 'disabled' : '') + ' data-st-buy="' + esc(it.id) + '">' + label + '</button>' +
      '</div></div>';
  }).join('');
}
function renderSlots(){
  var box = $('#stSlots'); if(!box) return;
  var html = '';
  for(var i = 0; i < 6; i++){
    var s = slots[i];
    if(!s){
      html += '<div class="st-slot" data-st-slot="' + i + '">' +
              '<div class="st-plus">＋</div><div class="st-slot-hint">上架物品</div></div>';
    }else{
      html += '<div class="st-slot filled" data-st-slot="' + i + '">' +
        '<button class="st-s-del" data-st-unlist="' + esc(s.id) + '" title="下架">×</button>' +
        '<span class="st-s-qty">×' + fmt(s.qty) + '</span>' +
        '<div class="st-icon st-s-icon turn-' + (s.turn || 0) + '">' + esc(iconChar(s.name)) + '</div>' +
        '<div class="st-s-name">' + esc(s.name) + '</div>' +
        '<div class="st-s-meta">' + esc(turnLabel(s.turn, s.kind)) + ' · ' + esc(s.school) + '</div>' +
        '<div class="st-s-price">' + fmt(s.price) + '<small>元石</small></div>' +
      '</div>';
    }
  }
  box.innerHTML = html;
  var used = $('#stSlotUsed'); if(used) used.textContent = slots.length;
  var tip = $('#stSellTip');
  if(tip) tip.textContent = (o && o.slots && o.slots.length > 6)
    ? '货架只显示前 6 件，更多摊位可在购买页查看' : '点击空位，从背包选择可交易物品上架';
}
function renderBag(){
  var box = $('#stBagList'); if(!box) return;
  var kw = (($('#stBagSearch') && $('#stBagSearch').value) || '').trim().toLowerCase();
  var list = bag.filter(function(it){
    if(it.q <= 0) return false;
    if(!kw) return true;
    return (it.name + ' ' + it.desc + ' ' + it.school).toLowerCase().indexOf(kw) !== -1;
  });
  if(!list.length){
    box.innerHTML = '<div class="st-empty"><div class="st-big">背包里没有可显示的东西</div></div>';
    return;
  }
  box.innerHTML = list.map(function(it){
    var locked = !it.tradable, selected = state.bagPick === it.id;
    return '<div class="st-bagitem' + (locked ? ' disabled' : '') + (selected ? ' selected' : '') +
      '" data-st-bag="' + esc(it.id) + '" data-st-locked="' + (locked ? 1 : 0) + '">' +
      '<div class="st-icon turn-' + (it.turn || 0) + '">' + esc(iconChar(it.name)) + '</div>' +
      '<div class="st-baginfo"><div class="st-bagname">' + esc(it.name) +
        '<span class="st-tag">' + esc(turnLabel(it.turn, it.kind)) + ' · ' + esc(it.school) + '</span></div>' +
        '<div class="st-bagsub' + (locked ? ' warn' : '') + '">' +
          esc(locked ? (it.lock || '不可交易') : it.desc) + '</div></div>' +
      '<div class="st-bagqty">×' + fmt(it.q) + '</div></div>';
  }).join('');
}
function syncBalance(){
  var el = $('#stBalanceVal'); if(el) el.textContent = fmt(balance);
}
function syncTabs(){
  var isBuy = state.tab === 'buy';
  $$('.st-tab').forEach(function(b){ b.classList.toggle('active', b.getAttribute('data-st-tab') === state.tab); });
  [['stSearchBar',isBuy],['stFilterBar',isBuy],['stBuyPane',isBuy],['stSellPane',!isBuy]].forEach(function(p){
    var el = document.getElementById(p[0]); if(el) el.classList.toggle('st-hidden', !p[1]);
  });
}
function syncUI(){
  syncBalance(); syncTabs(); renderChips(); renderBuyList(); renderSlots(); refreshBagFoot();
}

/* ------------------------- 弹窗 ------------------------- */
function openModal(id){ var el = document.getElementById(id); if(el) el.classList.remove('st-hidden'); }
function closeModal(id){ var el = document.getElementById(id); if(el) el.classList.add('st-hidden'); }
function closeAllModals(){ closeModal('stBagModal'); closeModal('stBuyModal'); }

function refreshBagFoot(){
  var pick = state.bagPick ? bag.find(function(b){ return b.id === state.bagPick; }) : null;
  var q = $('#stQtyInput'), p = $('#stPriceInput'), btn = $('#stConfirmListBtn');
  if(!q || !p || !btn) return;
  if(!pick){
    q.value = 1; q.max = 1; q.disabled = true;
    $('#stQtyMinus').disabled = true; $('#stQtyPlus').disabled = true;
    p.value = ''; btn.disabled = true; return;
  }
  q.max = pick.q; q.disabled = false;
  q.value = Math.min(Math.max(1, parseInt(q.value, 10) || 1), pick.q);
  $('#stQtyMinus').disabled = pick.q <= 1;
  $('#stQtyPlus').disabled = pick.q <= 1;
  validateListForm();
}
function validateListForm(){
  var pick = state.bagPick ? bag.find(function(b){ return b.id === state.bagPick; }) : null;
  var q = parseInt($('#stQtyInput').value, 10) || 0;
  var price = parseInt($('#stPriceInput').value, 10) || 0;
  var btn = $('#stConfirmListBtn');
  if(btn) btn.disabled = !(pick && q >= 1 && q <= pick.q && price >= 1);
}
function stepQty(delta){
  var pick = state.bagPick ? bag.find(function(b){ return b.id === state.bagPick; }) : null;
  if(!pick) return;
  var cur = parseInt($('#stQtyInput').value, 10) || 1;
  $('#stQtyInput').value = Math.min(Math.max(1, cur + delta), pick.q);
  validateListForm();
}

/* ------------------------- 购买 ------------------------- */
function findListing(id){ return listings.find(function(l){ return l.id === id; }); }
function updateBuyTotal(){
  var it = findListing(state.buyTarget); if(!it) return;
  var el = document.getElementById('stBuyTotal');
  if(el) el.textContent = fmt(it.price * state.buyQty) + ' 元石';
}
function clampBuyQty(){
  var it = findListing(state.buyTarget); if(!it) return;
  var maxAfford = Math.max(1, Math.floor(balance / it.price));
  var maxQty = Math.max(1, Math.min(it.stock, maxAfford));
  state.buyQty = Math.min(Math.max(1, state.buyQty), maxQty);
  var q = $('#stBuyQty'); if(q) q.value = state.buyQty;
  updateBuyTotal();
}
function openBuyModal(id){
  var it = findListing(id); if(!it) return;
  state.buyTarget = id; state.buyQty = 1;
  var maxAfford = Math.max(1, Math.floor(balance / it.price));
  var maxQty = Math.max(1, Math.min(it.stock, maxAfford));
  var card = $('#stBuyCard');
  if(card) card.innerHTML =
    '<div class="st-buyrow">' +
      '<div class="st-icon turn-' + (it.turn || 0) + '">' + esc(iconChar(it.name)) + '</div>' +
      '<div style="min-width:0;"><div class="st-title">' + esc(it.name) +
        '<span class="st-tag">' + esc(turnLabel(it.turn, it.kind)) + ' · ' + esc(it.school) + '</span></div>' +
        '<div class="st-seller">卖家：' + esc(it.seller) + '</div></div>' +
    '</div>' +
    '<div class="st-buyline"><span class="k">单价</span><span class="v">' + fmt(it.price) + ' 元石</span></div>' +
    '<div class="st-buyline"><span class="k">库存</span><span class="v">' + fmt(it.stock) + '</span></div>' +
    '<div class="st-buyline"><span class="k">我的元石</span><span class="v">' + fmt(balance) + '</span></div>' +
    (o && o.fee ? '<div class="st-buyline"><span class="k">卖方手续费</span><span class="v">' +
      Math.round(o.fee * 100) + '%（成交后从卖方所得扣）</span></div>' : '') +
    '<div class="st-buyline total"><span class="k">合计</span><span class="v" id="stBuyTotal">' +
      fmt(it.price) + ' 元石</span></div>';
  var q = $('#stBuyQty'); if(q){ q.value = 1; q.max = maxQty; }
  clampBuyQty();
  openModal('stBuyModal');
}
function confirmBuy(){
  var it = findListing(state.buyTarget); if(!it) return;
  clampBuyQty();
  var total = it.price * state.buyQty;
  if(total > balance){ toast('元石不足'); return; }
  if(state.buyQty > it.stock){ toast('库存不足'); return; }
  if(demo){
    balance -= total; it.stock -= state.buyQty;
    addToBag(it, state.buyQty);
    closeModal('stBuyModal'); syncUI();
    toast('购得 ' + it.name + ' ×' + state.buyQty);
  }else{
    closeModal('stBuyModal');
    if(o && o.onBuy) o.onBuy({ id:it.id, qty:state.buyQty, name:it.name, price:it.price });
    toast('已提交购买 ' + it.name + ' ×' + state.buyQty + '，等待结算');
  }
}
function addToBag(item, qty){
  var exist = bag.find(function(b){ return b.name === item.name && b.turn === item.turn; });
  if(exist){ exist.q += qty; return; }
  bag.push({ id:'b_' + Date.now().toString(36) + Math.random().toString(36).slice(2,6),
             name:item.name, school:item.school, turn:item.turn, q:qty,
             kind:item.kind, desc:item.desc, tradable:true, lock:'' });
}

/* ------------------------- 上架 / 下架 ------------------------- */
function openBagModal(idx){
  if(slots.length >= 6){ toast('货架已满，先下架一件'); return; }
  state.slotTarget = idx;
  state.bagPick = null;
  var s = $('#stBagSearch'); if(s) s.value = '';
  $('#stQtyInput').value = 1; $('#stPriceInput').value = '';
  renderBag(); refreshBagFoot(); openModal('stBagModal');
}
function confirmList(){
  var pick = state.bagPick ? bag.find(function(b){ return b.id === state.bagPick; }) : null;
  if(!pick) return;
  var qty = parseInt($('#stQtyInput').value, 10) || 0;
  var price = parseInt($('#stPriceInput').value, 10) || 0;
  if(qty < 1 || qty > pick.q){ toast('数量不正确'); return; }
  if(price < 1){ toast('请填写单价'); return; }
  if(slots.length >= 6){ toast('货架已满'); return; }
  if(demo){
    var idx = (state.slotTarget >= 0 && !slots[state.slotTarget]) ? state.slotTarget : slots.length;
    slots[idx] = { id:'S' + Date.now().toString(36), name:pick.name, school:pick.school,
                   turn:pick.turn, qty:qty, price:price, kind:pick.kind, desc:pick.desc };
    pick.q -= qty;
    if(pick.q <= 0) bag = bag.filter(function(b){ return b.id !== pick.id; });
    state.bagPick = null; closeModal('stBagModal'); syncUI();
    toast('已上架 ' + pick.name + ' ×' + qty + '，单价 ' + price + ' 元石');
  }else{
    closeModal('stBagModal');
    if(o && o.onList) o.onList({ id:pick.id, name:pick.name, kind:pick.kind, qty:qty, price:price });
    toast('已提交上架 ' + pick.name + ' ×' + qty);
  }
}
function unlist(id){
  var s = slots.find(function(x){ return x.id === id; });
  if(!s) return;
  if(demo){
    var exist = bag.find(function(b){ return b.name === s.name && b.turn === s.turn; });
    if(exist) exist.q += s.qty;
    else bag.push({ id:'b_' + Date.now().toString(36), name:s.name, school:s.school, turn:s.turn,
                    q:s.qty, kind:s.kind, desc:s.desc, tradable:true, lock:'' });
    slots = slots.filter(function(x){ return x.id !== id; });
    renderSlots(); refreshBagFoot();
    toast('已下架 ' + s.name);
  }else{
    if(o && o.onUnlist) o.onUnlist({ id:s.id, name:s.name });
    toast('已提交下架 ' + s.name);
  }
}

/* ------------------------- 事件绑定 ------------------------- */
function bindPanel(){
  $$('.st-tab').forEach(function(b){
    b.addEventListener('click', function(){
      var t = b.getAttribute('data-st-tab');
      if(t === state.tab) return;
      state.tab = t; syncTabs();
      if(t === 'buy') renderBuyList(); else renderSlots();
    });
  });
  $('#stSearchInput').addEventListener('input', function(e){
    state.keyword = e.target.value;
    $('#stSearchBar').classList.toggle('has-value', e.target.value.length > 0);
    renderBuyList();
  });
  $('#stClearSearch').addEventListener('click', function(){
    $('#stSearchInput').value = ''; state.keyword = '';
    $('#stSearchBar').classList.remove('has-value');
    renderBuyList(); $('#stSearchInput').focus();
  });
  $('#stSchoolChips').addEventListener('click', function(e){
    var c = e.target.closest('[data-st-school]'); if(!c) return;
    var s = c.getAttribute('data-st-school');
    state.schools.has(s) ? state.schools.delete(s) : state.schools.add(s);
    renderChips(); renderBuyList();
  });
  $('#stTurnChips').addEventListener('click', function(e){
    var c = e.target.closest('[data-st-turn]'); if(!c) return;
    var t = parseInt(c.getAttribute('data-st-turn'), 10);
    state.turns.has(t) ? state.turns.delete(t) : state.turns.add(t);
    renderChips(); renderBuyList();
  });
  $('#stResetFilter').addEventListener('click', function(){
    state.schools.clear(); state.turns.clear(); renderChips(); renderBuyList();
  });
  $('#stBuyList').addEventListener('click', function(e){
    var b = e.target.closest('[data-st-buy]'); if(!b || b.disabled) return;
    openBuyModal(b.getAttribute('data-st-buy'));
  });
  $('#stBuyMinus').addEventListener('click', function(){ state.buyQty--; clampBuyQty(); });
  $('#stBuyPlus').addEventListener('click', function(){ state.buyQty++; clampBuyQty(); });
  $('#stBuyQty').addEventListener('input', function(e){
    state.buyQty = parseInt(e.target.value, 10) || 1; clampBuyQty();
  });
  $('#stConfirmBuyBtn').addEventListener('click', confirmBuy);
  $('#stSlots').addEventListener('click', function(e){
    var del = e.target.closest('[data-st-unlist]');
    if(del){ unlist(del.getAttribute('data-st-unlist')); return; }
    var sl = e.target.closest('[data-st-slot]'); if(!sl) return;
    var idx = parseInt(sl.getAttribute('data-st-slot'), 10);
    if(slots[idx]) return;
    openBagModal(idx);
  });
  $('#stBagSearch').addEventListener('input', renderBag);
  $('#stBagList').addEventListener('click', function(e){
    var row = e.target.closest('[data-st-bag]'); if(!row) return;
    if(row.getAttribute('data-st-locked') === '1'){ toast('这件物品不可交易'); return; }
    var id = row.getAttribute('data-st-bag');
    state.bagPick = (state.bagPick === id) ? null : id;
    renderBag(); refreshBagFoot();
  });
  $('#stQtyMinus').addEventListener('click', function(){ stepQty(-1); });
  $('#stQtyPlus').addEventListener('click', function(){ stepQty(1); });
  $('#stQtyInput').addEventListener('input', validateListForm);
  $('#stPriceInput').addEventListener('input', validateListForm);
  $('#stConfirmListBtn').addEventListener('click', confirmList);
  $('#stPanelClose').addEventListener('click', function(){ if(closable) close(); });
}
function bindDoc(){
  if(docBound) return; docBound = true;
  document.addEventListener('click', function(e){
    var b = e.target.closest('[data-st-close]');
    if(b){ closeModal(b.getAttribute('data-st-close')); return; }
    if(e.target.classList && e.target.classList.contains('st-mask')){
      e.target.classList.add('st-hidden'); return;
    }
    if(e.target && e.target.id === 'stOverlay' && closable) close();
  });
  document.addEventListener('keydown', function(e){
    if(e.key !== 'Escape') return;
    if(!$('#stBagModal').classList.contains('st-hidden')){ closeModal('stBagModal'); return; }
    if(!$('#stBuyModal').classList.contains('st-hidden')){ closeModal('stBuyModal'); return; }
    if(closable) close();
  });
}
function buildDOM(){
  if(document.getElementById('stOverlay')) return;
  document.body.insertAdjacentHTML('beforeend', TEMPLATE);
  bindPanel(); bindDoc();
}

/* ------------------------- 对外 API ------------------------- */
function isOpen(){ var el = document.getElementById('stOverlay'); return !!(el && !el.classList.contains('st-hidden')); }
function open(n){
  buildDOM();
  absorb(n);
  var ov = $('#stOverlay');
  ov.classList.remove('st-hidden');
  $('#stPanelClose').style.display = closable ? '' : 'none';
  state.tab = 'buy'; state.keyword = '';
  state.schools.clear(); state.turns.clear();
  state.bagPick = null; state.buyTarget = null; state.buyQty = 1; state.slotTarget = -1;
  $('#stSearchInput').value = ''; $('#stSearchBar').classList.remove('has-value');
  closeAllModals();
  syncUI();
}
function update(n){
  if(!isOpen()){ open(n); return; }
  absorb(n);
  closeAllModals();
  syncUI();
}
function close(){
  var el = document.getElementById('stOverlay');
  if(el) el.parentNode.removeChild(el);
}

window.ST = { open:open, update:update, close:close, isOpen:isOpen, version:'2x' };
})();
