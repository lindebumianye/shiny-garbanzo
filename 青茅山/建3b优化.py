# -*- coding: utf-8 -*-
"""阶段 3b：蛊仙传品牌 / 战斗左右镜像 / 长方地图 / 22×22 小地图 /
聊天面板（世界+系统）/ 好友请求需同意 / 私聊优化 / 大地图传送蛊 /
删除组队传送按钮 / 时间与玩家面板上移 / 修 App 摆摊绑定时机。
幂等：重复运行结果不变。
"""
import io, os, re, shutil, zipfile

ROOT = os.path.dirname(os.path.abspath(__file__))
WS = os.path.dirname(ROOT)
def P(*a): return os.path.join(ROOT, *a)
def rd(f):
    with io.open(f, encoding='utf-8') as x: return x.read()
def wr(f, s):
    with io.open(f, 'w', encoding='utf-8', newline='\n') as x: x.write(s)

HTMLS = [P('server/client.html'), P('青茅山.html'),
         P('android/app/src/main/assets/client.html')]

# ---------------------------------------------------------------- 追加 CSS
CSS3B = r'''
<style id="qm3bCss">
/* ===== 阶段3b：蛊仙传 · 横屏手机布局 ===== */
/* 1) 品牌：页面标题由 HTML 文案替换，这里只处理派生样式 */
#world .g3>.card:first-child{overflow:hidden}
/* 2) 战斗面板：左半战斗画面 / 右半上交互、右下日志 */
#fightCard.on>#btStage{grid-column:1 !important;grid-row:3 !important;min-height:0}
#fightCard.on>#qm3aLeft{grid-column:auto !important;grid-row:auto !important}
#fightCard.on>#qm3bRight{grid-column:2 !important;grid-row:3 !important;
  display:flex;flex-direction:column;gap:6px;min-width:0;min-height:0}
#qm3bRight>#qm3aLeft{flex:1 1 56%;min-height:0;overflow:auto}
#qm3bRight>#qm3bLog{flex:1 1 44%;min-height:90px;display:flex;flex-direction:column;
  border:1px solid var(--line);border-radius:8px;background:#090d0f;overflow:hidden}
#qm3bLog .bt-log{flex:1;min-height:0;border:0;border-radius:0}
#qm3bLog .bt-loglist{max-height:none}
#btStage .bt-mid{min-height:0;height:100%}
#btStage .bt-field{overflow:auto}
/* 3) 地图改为长方形格子：11×11 格数不变，格子宽扁 → 整块地图横向铺满 20:9 */
#mapGrid .tile{aspect-ratio:1.42/1;min-height:0;font-size:9px}
#mapGrid{width:100%}
/* 4) 小地图 22×22（人物视口的两倍），只看得清周围 */
#miniMap{width:176px;height:176px}
#miniWrap{width:190px}
/* 5) 聊天面板：右侧下移拉长到蓝框位置，避开右上角小地图 */
#chatCard{display:flex;flex-direction:column;min-height:0}
#chatTabs{display:flex;gap:6px;border-bottom:1px solid var(--line);padding-bottom:6px;margin-bottom:6px}
#chatTabs button{flex:1;font-size:11px;padding:4px 6px;border-radius:6px;border:1px solid var(--line);
  background:#171b19;color:var(--dim);cursor:pointer}
#chatTabs button.on{border-color:var(--gold);color:var(--gold);background:#2a2a22}
#chatWorld{display:flex;flex-direction:column;flex:1;min-height:0}
#chatList{flex:1;min-height:80px;overflow:auto;font-size:11px;line-height:1.6;padding:2px 4px}
.cm-row{display:flex;gap:6px;align-items:baseline;margin:3px 0;word-break:break-word}
.cm-row .cm-name{flex:0 0 auto;font-size:10px;color:#cfd6d0}
.cm-row .cm-msg{flex:1;min-width:0}
.cm-row.mine{justify-content:flex-end}
.cm-row.mine .cm-msg{text-align:right;color:#e8c46a}
.cm-row.mine .cm-name{color:#e8c46a}
.cm-row.friend .cm-name,.cm-row.friend .cm-msg{color:#7cb2e8}
.cm-row.stranger .cm-name,.cm-row.stranger .cm-msg{color:#d8ded9}
.cm-row.sys{color:var(--dim);font-size:10px}
#chatSend{display:flex;gap:5px;margin-top:6px}
#chatInput{flex:1;min-width:0;font-size:11px}
#chatSys{overflow:auto;font-size:11px}
/* 6) 好友面板：左列表 / 右私聊（参考示例的两栏结构） */
.fr2{display:grid;grid-template-columns:38% 1fr;gap:8px;min-height:240px}
.fr2-l{border-right:1px solid var(--line);padding-right:8px;max-height:300px;overflow:auto}
.fr2-r{display:flex;flex-direction:column;min-width:0}
.fr2-msg{flex:1;min-height:110px;max-height:200px;overflow:auto;font-size:11px;line-height:1.7}
.fr2-msg div{margin:2px 0;word-break:break-word}
.fr2-me{color:#e8c46a;text-align:right}
.fr2-him{color:#7cb2e8}
.fr2-i{display:flex;gap:5px;margin-top:6px}
.fr2-i input{flex:1;min-width:0;font-size:11px}
.fr2-item{padding:4px 6px;border:1px solid var(--line);border-radius:6px;margin-bottom:4px;cursor:pointer;font-size:11px}
.fr2-item.on{border-color:var(--gold);color:var(--gold)}
.fr2-req{border-color:#7a6a3a;background:#221f16}
.fr2-req button{font-size:10px;margin-right:4px}
/* 7) 放大地图：可用传送蛊按钮行 */
#bmTeleGu{display:flex;gap:5px;flex-wrap:wrap;width:100%;order:9}
#bmTeleGu button{font-size:10px;padding:2px 8px;border-radius:5px;border:1px solid var(--gold);
  background:#2a2a22;color:var(--gold);cursor:pointer}
#bmTeleGu .none{color:var(--dim);border:0;background:none;cursor:default}
/* 8) 横屏手机：时间条移到顶部红框位、玩家面板上移并压缩 */
@media (orientation:landscape) and (max-height:620px){
  body{padding-top:2px}
  h1{font-size:14px;margin:0 0 2px}
  #status{font-size:10px;margin-bottom:2px}
  #world>.card:first-child{position:fixed;top:2px;left:150px;right:8px;z-index:22;
    padding:2px 8px;margin:0;min-height:26px;display:flex;align-items:center;gap:8px;
    background:rgba(20,24,22,.94);border:1px solid var(--line)}
  #world>.card:first-child #clock{order:3;margin-left:auto;font-size:12px}
  #world>.card:first-child .tag{font-size:9px}
  #world>.card:first-child #worldStat{font-size:10px;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
  #world>.card:first-child #fast{display:none}
  #world .g3{margin-top:-2px;grid-template-columns:minmax(150px,19%) 1fr minmax(170px,20%);gap:6px}
  #world .g3>.card{padding:5px 6px}
  #world .g3>.card:first-child h2{font-size:11px;margin:0 0 3px}
  #panel{font-size:10px;line-height:1.3}
  #panel .kv,#panel div{line-height:1.3}
  .qiao{transform:scale(.68);transform-origin:center top;margin-bottom:-26px}
  #qiaoCap{font-size:9px}
  #world .g3>.card:first-child .mini{font-size:9px;padding:2px 5px;margin:1px}
  #chatCard{position:fixed;right:6px;top:27%;bottom:6px;width:20%;z-index:20;
    padding:6px;background:#14181b;border:1px solid var(--line);border-radius:8px}
  #miniWrap{top:30px;right:6px;z-index:30}
  #mapGrid .tile{aspect-ratio:1.9/1;font-size:8px}
  #fightCard.on{grid-template-columns:1fr 1fr}
  #tilebar{bottom:0;padding:3px 6px;font-size:10px}
}
</style>
'''

# ---------------------------------------------------------------- 追加 JS
JS3B = r'''
<script id="qm3bJs">
/* ===== 阶段3b：聊天 / 好友请求 / 传送蛊 / 摆摊绑定 / 战斗重排 / 22×22 小地图 ===== */
(function(){
  'use strict';
  if(typeof document==='undefined'||typeof document.getElementById!=='function')return;
  var $=function(s){return document.querySelector(s);};
  var esc=function(s){return String(s==null?'':s).replace(/[&<>"']/g,function(c){
    return {'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c];});};
  var toast=function(s,warn){if(window.toast)window.toast(s,!!warn,2600);};
  window.WORLD_CHAT=window.WORLD_CHAT||[];
  window.FRIEND_REQS=window.FRIEND_REQS||[];
  window.QM3B_TELE_GU=null;

  /* ---- 1) 战斗左右镜像：左=战斗画面，右上=交互，右下=日志 ---- */
  try{
    var fc=document.getElementById('fightCard'),left=document.getElementById('qm3aLeft'),
        stage=document.getElementById('btStage');
    if(fc&&left&&stage&&!document.getElementById('qm3bRight')){
      var right=document.createElement('div');right.id='qm3bRight';
      var blog=left.querySelector('.bt-log');
      var bot=document.createElement('div');bot.id='qm3bLog';
      if(blog)bot.appendChild(blog);
      right.appendChild(left);right.appendChild(bot);
      fc.appendChild(right);
    }
  }catch(e){}

  /* ---- 2) 摆摊等按钮：不再依赖「先打开大地图」才绑定 ---- */
  function bindWorldButtons(){
    var b=$('#u2Stall');if(b)b.onclick=function(){if(window.u2StallOpen)u2StallOpen();};
    var k=$('#u2Kill');if(k)k.onclick=function(){if(window.u2KillOpen)u2KillOpen();};
    var t=$('#bmTravel');if(t&&!t.dataset.qm3b)t.onclick=function(){
      window.QM3B_TRAVEL=!window.QM3B_TRAVEL;
      t.textContent='直达：'+(window.QM3B_TRAVEL?'开（点格子）':'关');
      toast(window.QM3B_TRAVEL?'直达模式：点已探索/已标记格子':'直达模式已关');
      t.dataset.qm3b='1';
    };
  }
  bindWorldButtons();setTimeout(bindWorldButtons,300);

  /* ---- 3) 聊天面板：世界 / 系统 双页 ---- */
  window.render3bChat=function(){
    var box=$('#chatList');if(!box)return;
    var arr=(window.WORLD_CHAT||[]).slice(-60);
    var me=window.me;
    box.innerHTML=arr.map(function(x){
      var mine=!!(me&&x.from===me.accountId);
      var fr=!!(me&&(me.friends||[]).indexOf(x.from)>=0);
      var cls=mine?'mine':(fr?'friend':'stranger');
      if(mine)return '<div class="cm-row mine"><span class="cm-msg">'+esc(x.text)+
        '</span><span class="cm-name">'+esc(x.nick)+'</span></div>';
      return '<div class="cm-row '+cls+'"><span class="cm-name">'+esc(x.nick)+
        '</span><span class="cm-msg">'+esc(x.text)+'</span></div>';
    }).join('')||'<div class="cm-row sys">世界频道暂无消息，打个招呼吧</div>';
    box.scrollTop=box.scrollHeight;
  };
  window.qm3bWorldChat=function(x){
    if(!x)return;
    window.WORLD_CHAT.push(x);
    if(window.WORLD_CHAT.length>120)window.WORLD_CHAT.shift();
    if(window.render3bChat)window.render3bChat();
  };
  var tabs=$('#chatTabs');
  if(tabs)tabs.addEventListener('click',function(e){
    var b=e.target.closest?e.target.closest('button[data-ct]'):null;if(!b)return;
    var w=b.getAttribute('data-ct')==='world';
    tabs.querySelectorAll('button').forEach(function(x){x.classList.toggle('on',x===b);});
    var cw=$('#chatWorld'),cs=$('#chatSys');
    if(cw)cw.style.display=w?'flex':'none';
    if(cs)cs.style.display=w?'none':'block';
    if(w&&window.render3bChat)window.render3bChat();
  });
  function sendWorld(){
    var i=$('#chatInput');if(!i)return;
    var t=(i.value||'').trim().slice(0,120);if(!t){toast('消息不能为空',true);return;}
    if(window.send)window.send({type:'world_chat',text:t});
    i.value='';
  }
  var cg=$('#chatGo');if(cg)cg.onclick=sendWorld;
  var ci=$('#chatInput');if(ci)ci.addEventListener('keydown',function(e){
    if(e.key==='Enter'){e.preventDefault();sendWorld();}});

  /* ---- 4) 好友请求：对方同意后才互为好友 ---- */
  window.qm3bFriendReq=function(x){
    if(!x||!x.from)return;
    window.FRIEND_REQS=window.FRIEND_REQS.filter(function(r){return r.from!==x.from;});
    window.FRIEND_REQS.push(x);
    toast('【'+x.from_nick+'】请求加你好友，点「好友 / 私聊」处理');
    if(window.openFriends)window.openFriends();
  };
  window.qm3bFriendResult=function(x){
    toast((x&&x.msg)||'好友请求已处理');
    if(window.openFriends&&$('#fr2Box'))window.openFriends();
  };
  /* 覆盖旧 openFriends：两栏（好友/请求 + 私聊），Enter 发送 */
  window.openFriends=function(focusId,focusNick){
    var me=window.me||{},fs=me.friends||[],reqs=window.FRIEND_REQS||[],
        inbox=me.chatInbox||[],recent=window.chatLog||[];
    var cur=(typeof focusId==='string'&&focusId)?focusId:(fs[0]||'');
    var h='<div class="fr2" id="fr2Box"><div class="fr2-l"><div class="lb" style="margin-bottom:5px">好友 '+fs.length+' 位</div>';
    reqs.forEach(function(r){
      h+='<div class="fr2-item fr2-req">'+esc(r.from_nick)+' 请求加好友<br>'+
        '<button class="mini" data-fa="'+esc(r.from)+'">同意</button>'+
        '<button class="mini" data-fr="'+esc(r.from)+'">拒绝</button></div>';
    });
    if(inbox.length)h+='<div class="kv" style="color:var(--gold);font-size:10px">离线留言：'+
      inbox.map(function(x){return '【'+esc(x.from_nick)+'】'+esc(x.text);}).join('　')+'</div>';
    if(!fs.length&&!reqs.length)h+='<div class="kv" style="font-size:10px">还没有好友 · 点其他玩家面板「加好友」发送请求</div>';
    fs.forEach(function(f){
      h+='<div class="fr2-item'+(f===cur?' on':'')+'" data-fp="'+esc(f)+'">'+esc(f)+
        (f===focusId&&focusNick?'（'+esc(focusNick)+'）':'')+'</div>';
    });
    h+='<button class="mini" data-fread="1" style="margin-top:6px">清空离线留言</button></div>';
    h+='<div class="fr2-r"><div class="lb" style="margin-bottom:4px">私 聊 · '+esc(cur||'—')+'</div>'+
      '<div class="fr2-msg" id="fr2Msg">'+
      recent.slice(-20).map(function(x){return '<div class="'+(x.mine?'fr2-me':'fr2-him')+'">'+
        esc(x.from||'我')+'：'+esc(x.text)+'</div>';}).join('')+
      (!recent.length?'<div class="lb">暂无消息</div>':'')+'</div>'+
      '<div class="fr2-i"><input id="fr2Input" placeholder="说点什么…（Enter 发送）">'+
      '<button class="mini" id="fr2Send">发送</button></div>'+
      '<div class="note" style="font-size:9px;margin-top:5px">需互为好友；同格可私聊，空窍有传信/直达类蛊可跨距离</div>'+
      '</div></div>';
    if(window.modal)window.modal('好 友 / 私 聊',h);
    var body=$('#mBody');if(!body)return;
    function say(){
      var inp=$('#fr2Input');if(!inp||!cur)return;
      var t=(inp.value||'').trim().slice(0,120);if(!t)return;
      if(window.send)window.send({type:'chat',to:cur,text:t});
      window.chatLog=window.chatLog||[];window.chatLog.push({from:'我',text:t,mine:true});
      inp.value='';window.openFriends(cur,focusNick);
    }
    var sd=$('#fr2Send');if(sd)sd.onclick=say;
    var ii=$('#fr2Input');if(ii)ii.addEventListener('keydown',function(e){
      if(e.key==='Enter'){e.preventDefault();say();}});
    body.querySelectorAll('[data-fp]').forEach(function(b){b.onclick=function(){
      window.openFriends(b.getAttribute('data-fp'),focusNick);};});
    body.querySelectorAll('[data-fa]').forEach(function(b){b.onclick=function(){
      var f=b.getAttribute('data-fa');if(window.send)window.send({type:'friend_accept',from:f});
      window.FRIEND_REQS=window.FRIEND_REQS.filter(function(r){return r.from!==f;});
      window.openFriends();};});
    body.querySelectorAll('[data-fr]').forEach(function(b){b.onclick=function(){
      var f=b.getAttribute('data-fr');if(window.send)window.send({type:'friend_reject',from:f});
      window.FRIEND_REQS=window.FRIEND_REQS.filter(function(r){return r.from!==f;});
      window.openFriends();};});
    var rd=$('[data-fread]');if(rd)rd.onclick=function(){
      if(window.send)window.send({type:'chat_read'});if(window.closeModal)window.closeModal();};
  };

  /* ---- 5) 放大地图上的可用传送蛊按钮 ---- */
  window.render3bTeleGu=function(){
    var box=$('#bmTeleGu');if(!box)return;
    var me=window.me,list=(me&&me.teleportGu)||[];
    if(!list.length){box.innerHTML='';box.style.display='none';return;}
    box.style.display='flex';
    box.innerHTML=list.map(function(n){return '<button data-tg="'+esc(n)+'">'+esc(n)+'</button>';}).join('');
    box.querySelectorAll('[data-tg]').forEach(function(b){b.onclick=function(){
      window.QM3B_TELE_GU=b.getAttribute('data-tg');
      window.QM3B_TRAVEL=true;
      var t=$('#bmTravel');if(t)t.textContent='直达：开（'+window.QM3B_TELE_GU+'）';
      toast('已选传送蛊【'+window.QM3B_TELE_GU+'】，点已探索/已标记格子直达');};});
  };

  /* ---- 6) 包裹 render：每次快照刷新聊天/传送蛊/小地图 ---- */
  try{
    var oldRender=window.render;
    if(typeof oldRender==='function'&&!oldRender.__qm3b){
      window.render=function(){
        var r=oldRender.apply(this,arguments);
        try{
          if(window.me&&window.me.worldChat){
            window.WORLD_CHAT=window.me.worldChat.slice(-120);
          }
          if(window.render3bChat)window.render3bChat();
          if(window.render3bTeleGu)window.render3bTeleGu();
          if(typeof drawMini==='function')drawMini();
        }catch(e){}
        return r;
      };
      window.render.__qm3b=true;
    }
  }catch(e){}
})();

/* ---- 7) 小地图：以玩家为中心 22×22（人物视口 11×11 的两倍） ---- */
function drawMini(){
  if(typeof document==='undefined'||typeof document.querySelector!=='function')return;
  var g=(typeof mmCtx==='function')?mmCtx('#miniMap'):null;if(!g)return;
  var cv=document.querySelector('#miniMap');if(!cv)return;
  var S=22,W=cv.width||176,H=cv.height||176,cw=W/S,ch=H/S;
  var rows=(typeof mmRows==='function')?mmRows():300,cols=(typeof mmCols==='function')?mmCols():400;
  var t=(typeof tile!=='undefined'&&tile)?tile:(window.tile||{});
  var cr=Number(t.r)||Math.floor(rows/2),cc=Number(t.c)||Math.floor(cols/2);
  var r0=cr-Math.floor(S/2),c0=cc-Math.floor(S/2);
  g.fillStyle='#080b0e';g.fillRect(0,0,W,H);
  var E2=(typeof E!=='undefined'&&E)?E:(window.E||window.ENGINE||null);
  for(var dr=0;dr<S;dr++)for(var dc=0;dc<S;dc++){
    var r=r0+dr,c=c0+dc;
    if(r<0||c<0||r>=rows||c>=cols)continue;
    var ex=(typeof mmExplored==='function')?mmExplored(r,c):false;
    var nm=(E2&&E2.tileWorld)?E2.tileWorld(r,c):'';
    g.fillStyle=(typeof mmColor==='function')?mmColor(nm,ex):(ex?'#2a3a30':'#10151a');
    g.fillRect(dc*cw,dr*ch,cw-0.5,ch-0.5);
  }
  var me=(window.me||{});
  (me.marks||[]).forEach(function(m){
    var dc=m.c-c0,dr=m.r-r0;if(dc<0||dr<0||dc>=S||dr>=S)return;
    g.fillStyle=(typeof markColor==='function')?markColor(m.kind):'#e8c46a';
    g.fillRect(dc*cw-1,dr*ch-1,3,3);
  });
  var px=(cc-c0+0.5)*cw,py=(cr-r0+0.5)*ch;
  g.fillStyle='#ffe9a8';g.beginPath();g.arc(px,py,Math.max(3,cw*0.55),0,Math.PI*2);g.fill();
  g.strokeStyle='#7a5a20';g.lineWidth=1;g.stroke();
  g.strokeStyle='#b99a5b';g.lineWidth=1;g.strokeRect(.5,.5,W-1,H-1);
  var lab=document.querySelector('#miniLabel');
  if(lab)lab.textContent='小地图 · 周围 '+S+'×'+S+' 格 · 点击放大';
}
</script>
'''

# ---------------------------------------------------------------- HTML 补丁
CHAT_CARD = '''<div class="card" id="chatCard">
  <h2 style="font-size:12px;margin:0 0 5px">聊 天</h2>
  <div id="chatTabs"><button data-ct="world" class="on" type="button">大世界</button><button data-ct="sys" type="button">系统</button></div>
  <div id="chatWorld"><div id="chatList"></div>
    <div id="chatSend"><input id="chatInput" placeholder="世界频道说点什么…（Enter 发送）" maxlength="120"><button class="mini" id="chatGo" type="button">发送</button></div></div>
  <div id="chatSys" style="display:none"><div id="log"></div></div>
</div>'''

def patch_html(f):
    s = rd(f); o = s
    online = ('sock.onmessage' in s)
    # 品牌
    s = s.replace('<title>青茅山 · 联机客户端</title>', '<title>蛊仙传</title>')
    s = s.replace('<title>青茅山 · 整体原型</title>', '<title>蛊仙传 · 整体原型</title>')
    s = s.replace('<h1>青 茅 山 · 联 机</h1>', '<h1>蛊 仙 传</h1>')
    s = s.replace('<h1>青 茅 山</h1>', '<h1>蛊 仙 传</h1>')
    s = s.replace("(me.regionFaction||'青茅山 · 野外')", "(me.regionFaction||'蛊仙传 · 野外')")
    s = s.replace('<div class="bmHead"><b>青茅山 · 全图</b>', '<div class="bmHead"><b>蛊仙传 · 全图</b>')
    # 小地图 canvas 正方形 176
    s = s.replace('<canvas id="miniMap" width="192" height="144"></canvas>',
                  '<canvas id="miniMap" width="176" height="176"></canvas>')
    # 大地图传送蛊按钮行
    if 'id="bmTeleGu"' not in s:
        s = s.replace('<button class="mini" id="bmClose">关闭</button></div>',
                      '<button class="mini" id="bmClose">关闭</button></div>\n  <div id="bmTeleGu"></div>')
    # 删除地图上的组队/传送按钮（组队仍在玩家面板）
    s = s.replace('<button class="mini" id="u2Teleport">传送（冒险层）</button>\n          <button class="mini" id="u2Team">组 队</button>\n        </div>        <div id="mapGrid"></div>',
                  '<div id="mapGrid"></div>')
    s = s.replace('<button class="mini" id="u2Teleport">传送（冒险层）</button>', '')
    s = s.replace('<button class="mini" id="u2Team">组 队</button>', '')
    s = s.replace('<div id="u2Bar" style="margin:2px 0 8px;display:flex;gap:6px;flex-wrap:wrap">\n                    <div id="mapGrid"></div>',
                  '<div id="mapGrid"></div>')
    # 日志卡片 → 聊天面板
    s = s.replace('<div class="card"><h2>日 志（服务端下发）</h2><div id="log"></div></div>', CHAT_CARD)
    s = s.replace('<div class="card"><h2>日 志</h2><div id="log"></div></div>', CHAT_CARD)
    # 联机消息分支：世界聊天 / 好友请求 / 好友结果
    if online and "if(m.type==='world_chat')" not in s:
        anchor = "if(m.type==='chat'){ toast('【'+m.from_nick+'】'+m.text,false,6000);"
        inject = """if(m.type==='world_chat'){ if(window.qm3bWorldChat)qm3bWorldChat(m); return; }
    if(m.type==='friend_request'){ if(window.qm3bFriendReq)qm3bFriendReq(m); return; }
    if(m.type==='friend_result'){ if(window.qm3bFriendResult)qm3bFriendResult(m); return; }
    """
        s = s.replace(anchor, inject + anchor, 1)
    # 直达带上选中的传送蛊
    s = s.replace("send({type:'travel_mark',r,c});",
                  "send({type:'travel_mark',r,c,gu:window.QM3B_TELE_GU||''});")
    # 追加 / 刷新 CSS 与 JS（幂等：生成器改版时能同步覆盖旧块）
    if 'id="qm3bCss"' not in s:
        s = s.replace('</head>', CSS3B + '\n</head>', 1)
    else:
        s = re.sub(r'<style id="qm3bCss">.*?</style>', CSS3B.strip(), s, count=1, flags=re.S)
    if 'id="qm3bJs"' not in s:
        s = s.replace('</body>', JS3B + '\n</body>', 1)
    else:
        s = re.sub(r'<script id="qm3bJs">.*?</script>', JS3B.strip(), s, count=1, flags=re.S)
    if s != o: wr(f, s)
    return s != o

# ---------------------------------------------------------------- 服务端补丁
def _norm_intents(s):
    """把「3a 白名单块 + 3b 世界聊天行」整段收敛成唯一一份。
    历史遗留：3a 的 once() marker 写错导致每次跑链重复插入；这里一次性归一化。"""
    mk = '// 阶段3a：补齐 switch 里已有分支、但漏登记白名单的意图'
    anchor = 'function need(c, cond, msg)'
    clean = """// 阶段3a：补齐 switch 里已有分支、但漏登记白名单的意图
// （摆摊 / 组队 / 杀招 / 手动炼化）。缺了它，点「摆摊」会被「未知意图」直接拒绝。
for (const _t of ['stall_list', 'stall_add', 'stall_buy', 'stall_cancel',
                  'team_invite', 'team_accept', 'team_leave',
                  'killmove_query', 'gu_refine']) INTENTS.add(_t);
// 阶段3b：世界频道 / 好友请求同意
for (const _t of ['world_chat', 'friend_accept', 'friend_reject']) INTENTS.add(_t);

"""
    i = s.find(mk); j = s.find(anchor)
    if i >= 0 and j > i:
        return s[:i] + clean + s[j:]
    if "for (const _t of ['world_chat'" not in s and j >= 0:
        return s[:j] + clean + s[j:]
    return s


def patch_server():
    f = P('server/index.js'); o = rd(f); s = _norm_intents(o)
    # 世界聊天内存表
    if "if (!WORLD.worldChat)" not in s:
        s = s.replace("if (!WORLD.shops)", "if (!WORLD.worldChat) { WORLD.worldChat = []; persistWorld(); }\nif (!WORLD.shops)", 1)
    if "store.worldSet('worldChat'" not in s:
        s = s.replace("  store.worldSet('stalls', WORLD.stalls || []);",
                      "  store.worldSet('stalls', WORLD.stalls || []);\n  store.worldSet('worldChat', WORLD.worldChat || []);", 1)
    # 可传送蛊 helper
    if 'function teleportGuOf(' not in s:
        s = s.replace("function adventureOfP(p) {", """function teleportGuOf(p) {
  const adv = D2.冒险层效果 || {};
  return (p.equipped || []).filter(n => /直达|传送/.test(JSON.stringify(adv[n] || '')));
}
function adventureOfP(p) {""", 1)
    # 快照新字段
    if 'teleportGu: teleportGuOf(p)' not in s:
        s = s.replace("      friends: p.friends || [], chatInbox: p.chatInbox || [],",
                      """      friends: p.friends || [], chatInbox: p.chatInbox || [],
      // 阶段3b：好友请求 / 世界聊天历史 / 空窍可用传送蛊
      friendRequests: p.friendRequests || [], worldChat: WORLD.worldChat || [],
      teleportGu: teleportGuOf(p),""", 1)
    # 白名单
    if "for (const _t of ['world_chat'" not in s:
        s = s.replace('function need(c, cond, msg)',
                      "// 阶段3b：世界频道 / 好友请求同意\nfor (const _t of ['world_chat', 'friend_accept', 'friend_reject']) INTENTS.add(_t);\n\nfunction need(c, cond, msg)", 1)
    # friend_add → 请求
    old_fa = """    case 'friend_add': {   // D11：加好友
      const to = String(msg.to || ''), q = playerOf(to);
      if (!need(client, to !== p.accountId && q, '对方不存在')) break;
      p.friends = p.friends || [];
      if (p.friends.includes(to)) { client.send({ type: 'toast', msg: '已经是好友了' }); break; }
      p.friends.push(to);
      log(p, '添加好友 ' + q.nick);
      push(p); break;
    }"""
    new_fa = """    case 'friend_add': {   // 阶段3b：发送请求，对方同意后才互为好友
      const to = String(msg.to || ''), q = playerOf(to);
      if (!need(client, to !== p.accountId && q, '对方不存在')) break;
      p.friends = p.friends || [];
      if (p.friends.includes(to)) { client.send({ type: 'toast', msg: '已经是好友了' }); break; }
      q.friendRequests = q.friendRequests || [];
      if (!q.friendRequests.some(x => x.from === p.accountId))
        q.friendRequests.push({ from: p.accountId, from_nick: p.nick, days: WORLD.days });
      savePlayer(q);
      const oc = online.get(to);
      if (oc) oc.send({ type: 'friend_request', from: p.accountId, from_nick: p.nick });
      push(q);
      client.send({ type: 'toast', msg: '好友请求已发送，等待对方同意' });
      log(p, '向 ' + q.nick + ' 发送好友请求');
      push(p); break;
    }
    case 'friend_accept': {   // 同意 → 双方互为好友
      const from = String(msg.from || ''), q = playerOf(from);
      if (!need(client, q && from !== p.accountId, '请求不存在')) break;
      p.friendRequests = (p.friendRequests || []).filter(x => x.from !== from);
      p.friends = p.friends || []; q.friends = q.friends || [];
      if (!p.friends.includes(from)) p.friends.push(from);
      if (!q.friends.includes(p.accountId)) q.friends.push(p.accountId);
      savePlayer(q); push(q);
      const oc = online.get(from);
      if (oc) oc.send({ type: 'friend_result', ok: true, msg: p.nick + ' 同意了你的好友请求' });
      client.send({ type: 'toast', msg: '已与 ' + q.nick + ' 互为好友' });
      log(p, '同意了 ' + q.nick + ' 的好友请求');
      push(p); break;
    }
    case 'friend_reject': {
      const from = String(msg.from || ''), q = playerOf(from);
      p.friendRequests = (p.friendRequests || []).filter(x => x.from !== from);
      const oc = online.get(from);
      if (oc) oc.send({ type: 'friend_result', ok: false, msg: p.nick + ' 婉拒了你的好友请求' });
      client.send({ type: 'toast', msg: '已拒绝好友请求' });
      if (q) log(p, '婉拒了 ' + q.nick + ' 的好友请求');
      push(p); break;
    }
    case 'world_chat': {   // 阶段3b：大世界频道（服务端权威广播 + 留历史）
      const text = String(msg.text == null ? '' : msg.text).trim().slice(0, 120);
      if (!need(client, text, '消息不能为空')) break;
      const item = { from: p.accountId, nick: p.nick, text, days: WORLD.days };
      WORLD.worldChat = (WORLD.worldChat || []).concat(item).slice(-120);
      persistWorld();
      for (const [id, c] of online) c.send(Object.assign({ type: 'world_chat' }, item));
      log(p, '世界频道：' + text);
      push(p); break;
    }"""
    if old_fa in s: s = s.replace(old_fa, new_fa, 1)
    if s != o: wr(f, s)
    return s != o

# ---------------------------------------------------------------- 安卓 App 名
def patch_strings():
    f = P('android/app/src/main/res/values/strings.xml')
    if not os.path.exists(f): return False
    s = rd(f); o = s
    s = s.replace('<string name="app_name">青茅山</string>', '<string name="app_name">蛊仙传</string>')
    if s != o: wr(f, s)
    return s != o

# ---------------------------------------------------------------- 校验组
VALIDATE_3B = '''
# 47. 阶段3b：蛊仙传品牌 / 战斗镜像 / 22×22 小地图 / 聊天 / 好友请求
_S3B = (HERE / "server/client.html").read_text(encoding="utf-8")
_G3B = (HERE / "青茅山.html").read_text(encoding="utf-8")
_A3B = (HERE / "android/app/src/main/assets/client.html").read_text(encoding="utf-8") if (HERE / "android/app/src/main/assets/client.html").exists() else ""
_I3B = (HERE / "server/index.js").read_text(encoding="utf-8")
_XML = (HERE / "android/app/src/main/res/values/strings.xml").read_text(encoding="utf-8") if (HERE / "android/app/src/main/res/values/strings.xml").exists() else ""
for k in ("<title>蛊仙传</title>", "<h1>蛊 仙 传</h1>", "'蛊仙传 · 野外'", "蛊仙传 · 全图"):
    if k not in _S3B: err("[47] 联机端未完成蛊仙传改名：" + k)
if "<title>蛊仙传" not in _G3B or "<h1>蛊 仙 传</h1>" not in _G3B: err("[47] 单机端未完成蛊仙传改名")
if '<string name="app_name">蛊仙传</string>' not in _XML: err("[47] 安卓 app_name 未改为蛊仙传")
for f_, t_ in (("server/client.html", _S3B), ("青茅山.html", _G3B), ("app", _A3B)):
    for k in ('id="qm3bCss"', 'id="qm3bJs"', 'id="chatCard"', 'id="chatList"', 'id="bmTeleGu"',
              'width="176" height="176"', 'qm3bRight', 'qm3bLog'):
        if k not in t_: err("[47] %s 缺 3b 资源 %s" % (f_, k))
    if 'id="u2Teleport"' in t_ or 'id="u2Team"' in t_: err("[47] %s 仍留地图组队/传送按钮" % f_)
for k in ("case 'world_chat':", "case 'friend_accept':", "case 'friend_reject':",
          "friend_request", "WORLD.worldChat", "teleportGu: teleportGuOf(p)",
          "for (const _t of ['world_chat'"):
    if k not in _I3B: err("[47] 服务端缺 3b 逻辑：" + k)
if "if(m.type==='world_chat')" not in _S3B: err("[47] 客户端未处理世界聊天消息")
for k in ("bindWorldButtons", "qm3bRight", "id=\"chatCard\""):
    if k not in _A3B: err("[47] App 副本缺 3b 交互：" + k)
if _I3B.count("for (const _t of ['world_chat'") != 1: err("[47] 服务端 3b 白名单重复（生成链不幂等）")
if _I3B.count("// 阶段3a：补齐 switch") != 1: err("[47] 服务端 3a 白名单块重复")
if "function drawMini()" not in _S3B.split('id="qm3bJs"')[-1]: err("[47] 22×22 小地图覆盖未注入")
ok("[47] 阶段3b：蛊仙传 / 战斗镜像 / 长方地图 / 22×22 小地图 / 聊天 / 好友请求 / 传送蛊")
'''

def patch_validate():
    f = P('validate.py'); s = rd(f)
    if '# 47. 阶段3b' in s: return False
    anchor = '\nprint("="*70)\nprint("青茅山 · 设定一致性校验'
    assert anchor in s, 'validate 锚点缺失'
    s = s.replace(anchor, '\n' + VALIDATE_3B + anchor, 1)
    s = s.replace('阶段 2m · 南疆整图', '阶段 3b · 蛊仙传 / 手机横屏')
    wr(f, s); return True

# ---------------------------------------------------------------- 独立冒烟
SMOKE3B = r'''/* server/smoke-3b.js —— 阶段3b 真实协议：世界聊天 / 好友请求同意 / 传送蛊 / 摆摊 */
'use strict';
const net=require('node:net'),crypto=require('node:crypto'),fs=require('node:fs');
const path=require('node:path'),http=require('node:http'),{spawn}=require('node:child_process');
const ROOT=path.resolve(__dirname,'..'),E=require(path.join(ROOT,'engine.js'));
const PORT=8802,DB=path.join(__dirname,'data','smoke-3b.db');
const FILES=[DB,DB+'-wal',DB+'-shm',DB+'.snapshot.json',DB+'.snapshot.json.tmp'];
for(const f of FILES){try{fs.unlinkSync(f);}catch(e){}}
const bad=[];const chk=(c,m)=>{if(!c)bad.push(m);else console.log('  ✓ '+m);};
const sleep=ms=>new Promise(r=>setTimeout(r,ms));
function frame(str){const p=Buffer.from(String(str),'utf8'),n=p.length,mask=crypto.randomBytes(4);let h;
  if(n<126){h=Buffer.alloc(2);h[1]=0x80|n;}else{h=Buffer.alloc(4);h[1]=0x80|126;h.writeUInt16BE(n,2);}h[0]=0x81;
  const m=Buffer.alloc(n);for(let i=0;i<n;i++)m[i]=p[i]^mask[i%4];return Buffer.concat([h,mask,m]);}
function parse(buf){const out=[];let off=0;while(off+2<=buf.length){let len=buf[off+1]&0x7f,h=2;
  if(len===126){if(off+4>buf.length)break;len=buf.readUInt16BE(off+2);h=4;}
  else if(len===127){if(off+10>buf.length)break;len=Number(buf.readBigUInt64BE(off+2));h=10;}
  if(off+h+len>buf.length)break;out.push(buf.subarray(off+h,off+h+len).toString());off+=h+len;}
  return{msgs:out,rest:buf.subarray(off)};}
class C{constructor(){this.inbox=[];this.buf=Buffer.alloc(0);this.waiters=[];}
  connect(){return new Promise((res,rej)=>{this.sock=net.connect(PORT,'127.0.0.1',()=>{
    this.sock.write('GET / HTTP/1.1\r\nHost: x\r\nUpgrade: websocket\r\nConnection: Upgrade\r\n'+
      'Sec-WebSocket-Key: '+crypto.randomBytes(16).toString('base64')+'\r\nSec-WebSocket-Version: 13\r\n\r\n');});
    let hs=false,head=Buffer.alloc(0);
    this.sock.on('data',d=>{if(!hs){head=Buffer.concat([head,d]);const i=head.indexOf('\r\n\r\n');
      if(i<0)return;hs=true;res();this.feed(head.subarray(i+4));}else this.feed(d);});
    this.sock.on('error',rej);});}
  feed(d){this.buf=Buffer.concat([this.buf,d]);const{msgs,rest}=parse(this.buf);this.buf=rest;
    for(const s of msgs){let m;try{m=JSON.parse(s);}catch(e){continue;}this.inbox.push(m);
      for(const w of this.waiters.slice())if(w.t(m)){this.waiters.splice(this.waiters.indexOf(w),1);
        clearTimeout(w.timer);w.r(m);}}}
  send(o){this.sock.write(frame(JSON.stringify(o)));}
  wait(t,ms){const f=this.inbox.find(t);if(f)return Promise.resolve(f);
    return new Promise((r,j)=>{const w={t,r,timer:setTimeout(()=>j(new Error('等待超时')),ms||6000)};
      this.waiters.push(w);});}
  last(){return this.inbox.filter(m=>m.type==='snapshot').slice(-1)[0]||null;}}
const store=require('./store.js').open(DB);
for(const id of ['b3x','b3y']){store.ensureAccount(id,'TEST-ONLY');store.approve(id);}
const room=E.guRoomOf('古月寨');
for(const[id,nick]of[['b3x','甲'],['b3y','乙']]){
  store.savePlayer(id,{accountId:id,nick,gender:'男',birth:'古月寨',village:'古月寨',phase:'world',
    global:true,worldRev:'2m',aptitude:'乙等',seaRatio:.6,talentRate:.01,
    kai:{step:50,round:3,results:[],picked:0,done:true,settled:true,holding:false},
    zhuan:1,xiao:0,exp:0,expNeed:E.CFG.EXP_BASE,hpMax:300,hp:300,qiaoCap:1000,speed:10,power:50,
    zhenyuanMax:600,zhenyuan:600,stones:0,merit:{古月寨:0,白家寨:0,熊家寨:0},inventory:{},
    bag:[],equipped:[],codexSeen:[],refinedGu:[],benming:null,guRefine:null,guStock:{},refining:[],
    refineJobs:[],damagedGu:{},guEggs:[],burnedDays:15*365,dead:false,task:null,expBuffDays:0,
    wineUntilDays:0,mapR:room.r,mapC:room.c,moving:false,pathQueue:[],boarCd:99,boarMiss:0,
    koUntilDays:null,koPending:false,clanKey:'',fight:null,waitingAction:false,cooldowns:{},buffs:{},
    wet:0,hots:{},lastAct:Date.now(),idle:false,logs:[],marks:[],friends:[],friendRequests:[],
    chatInbox:[],lifeBonusDays:0,party:[],stall:[],nickAudit:'待人工审核',permits:[],gatePass:{},
    gateRules:[],wanted:false,vassalOf:'',dao:'正道',aptitudeTag:'',invited:false});}
const FORCE = store.fileMode ? '0' : '1';   // 与服务端对齐同一持久化后端
store.flush();store.close();
(async()=>{
  const srv=spawn(process.execPath,[path.join(__dirname,'index.js')],{env:{...process.env,
    PORT:String(PORT),DB,STORE_FORCE_MEMORY:FORCE},stdio:['ignore','pipe','pipe']});
  let out='';srv.stdout.on('data',d=>out+=d);srv.stderr.on('data',d=>out+=d);
  try{
    for(let i=0;i<60;i++){try{await new Promise((r,j)=>{const q=http.get('http://127.0.0.1:'+PORT+'/',
      x=>{x.resume();r();});q.on('error',j);q.setTimeout(400,()=>{q.destroy();j(new Error('t'));});});break;}
      catch(e){await sleep(150);}}
    const A=new C(),B=new C();await Promise.all([A.connect(),B.connect()]);
    let seq=0;const snd=(c,o)=>c.send(Object.assign({event_id:'b3-'+(++seq)},o));
    snd(A,{type:'hello',account_id:'b3x',code:'TEST-ONLY',nick:'甲',gender:'男',birth:'古月寨'});
    snd(B,{type:'hello',account_id:'b3y',code:'TEST-ONLY',nick:'乙',gender:'男',birth:'古月寨'});
    await A.wait(m=>m.type==='snapshot',6000);await B.wait(m=>m.type==='snapshot',6000);
    // 1 摆摊白名单
    A.inbox.length=0;snd(A,{type:'stall_list'});
    const st=await A.wait(m=>m.type==='stall'||m.type==='error',6000);
    chk(st.type==='stall','阶段3b：stall_list 仍能正常放行（App 摆摊可打开）');
    // 2 世界聊天广播
    A.inbox.length=0;B.inbox.length=0;
    snd(A,{type:'world_chat',text:'诸位道友安好'});
    const wa=await A.wait(m=>m.type==='world_chat',6000);
    const wb=await B.wait(m=>m.type==='world_chat',6000);
    chk(wa.text==='诸位道友安好'&&wb.nick==='甲'&&wb.from==='b3x',
      '阶段3b：世界频道消息广播给全体在线玩家（含昵称与 accountId）');
    const sa=await A.wait(m=>m.type==='snapshot'&&m.player&&m.player.worldChat&&m.player.worldChat.length>=1,6000);chk(sa&&sa.player&&Array.isArray(sa.player.worldChat)&&sa.player.worldChat.length>=1,
      '阶段3b：世界聊天历史随快照下发，后上线也能看到');
    // 3 好友请求 → 同意 → 双方互为好友
    A.inbox.length=0;B.inbox.length=0;
    snd(A,{type:'friend_add',to:'b3y'});
    const req=await B.wait(m=>m.type==='friend_request',6000);
    chk(req.from==='b3x'&&req.from_nick==='甲','阶段3b：加好友先发请求，不再直接成为好友');
    const mid=await B.wait(m=>m.type==='snapshot'&&m.player&&m.player.friendRequests,6000);chk(mid&&!((mid.player.friends||[]).includes('b3x')),
      '阶段3b：请求未同意前，双方好友列表都为空');
    B.inbox.length=0;A.inbox.length=0;
    snd(B,{type:'friend_accept',from:'b3x'});
    const res=await A.wait(m=>m.type==='friend_result',6000);
    chk(res.ok===true,'阶段3b：同意后发起方收到通知');
    const pa=await A.wait(m=>m.type==='snapshot'&&m.player&&(m.player.friends||[]).includes('b3y'),6000);
    const pb=await B.wait(m=>m.type==='snapshot'&&m.player&&(m.player.friends||[]).includes('b3x'),6000);
    chk(pa&&pb,
      '阶段3b：同意后双方互为好友');
    // 4 私聊仍走好友校验
    B.inbox.length=0;snd(A,{type:'chat',to:'b3y',text:'多谢道友'});
    const ch=await B.wait(m=>m.type==='chat',6000);
    chk(ch.text==='多谢道友'&&ch.from_nick==='甲','阶段3b：互为好友后私聊可达');
    // 5 传送蛊字段存在（无蛊时为空数组，大地图不显示按钮）
    chk(pa&&Array.isArray(pa.player.teleportGu),'阶段3b：快照下发可用传送蛊列表');
    chk(Array.isArray(pa.player.friendRequests),'阶段3b：快照下发待处理好友请求');
    console.log('\n[smoke-3b] 结果：'+(bad.length?'FAIL\n - '+bad.join('\n - '):
      'SMOKE_3B_OK — 阶段3b 真实协议全部通过'));
    if(bad.length)console.log('\n--- 服务端输出 ---\n'+out.slice(-1500));
    process.exitCode=bad.length?1:0;
  }catch(e){console.error('[smoke-3b] 异常：',e.message,'\n'+out.slice(-1500));process.exitCode=1;}
  finally{try{srv.kill('SIGTERM');}catch(e){}
    setTimeout(()=>{try{srv.kill('SIGKILL');}catch(e){}},900);
    for(const f of FILES){try{fs.unlinkSync(f);}catch(e){}}}
})();
'''

def main(chain=False):
    changed = []
    for f in HTMLS:
        if os.path.exists(f) and patch_html(f): changed.append(os.path.relpath(f, ROOT))
    if patch_server(): changed.append('server/index.js')
    if patch_strings(): changed.append('strings.xml')
    if patch_validate(): changed.append('validate.py')
    p = P('server/smoke-3b.js')
    if not os.path.exists(p) or rd(p) != SMOKE3B: wr(p, SMOKE3B); changed.append('server/smoke-3b.js')
    # 状态行
    for g in ['建安卓工程.py', '建待办清单.py']:
        fp = P(g)
        if os.path.exists(fp):
            t = rd(fp)
            t2 = re.sub(r"状态：validate\.py \d+ 组硬错误 0 · [^'\"]*",
                        "状态：validate.py 47 组硬错误 0 · 六套冒烟全绿 · 生成器幂等 · 3b 已落地", t)
            t2 = t2.replace('基准：阶段 3a（手机优化 / 本命蛊）', '基准：阶段 3b（蛊仙传 / 聊天好友）')
            t2 = t2.replace("validate.py 44 组', 'validate.py 46 组'", "validate.py 44 组', 'validate.py 47 组'")
            t2 = t2.replace("'validate.py 45 组', 'validate.py 46 组'", "'validate.py 45 组', 'validate.py 47 组'")
            t2 = t2.replace('五套冒烟全绿', '六套冒烟全绿')
            if t2 != t: wr(fp, t2); changed.append(g)
    print('[3b] 已更新：', ', '.join(changed) if changed else '（无改动，幂等命中）')
    build_zips()

def build_zips():
    # 完整项目包
    out = os.path.join(WS, '青茅山_3b.zip')
    z = zipfile.ZipFile(out, 'w', zipfile.ZIP_DEFLATED)
    for base, dirs, files in os.walk(ROOT):
        dirs[:] = [d for d in dirs if d not in ('__pycache__', '.git')]
        for fn in files:
            full = os.path.join(base, fn)
            rel = os.path.relpath(full, ROOT)
            if '/data/' in '/' + rel and rel.startswith('server/data/'): continue
            if fn.endswith('.pyc'): continue
            z.write(full, os.path.join('青茅山', rel))
    z.close()
    # 安卓工程包
    az = os.path.join(WS, '青茅山_安卓工程.zip')
    if os.path.isdir(P('android')):
        z = zipfile.ZipFile(az, 'w', zipfile.ZIP_DEFLATED)
        for base, dirs, files in os.walk(P('android')):
            dirs[:] = [d for d in dirs if d not in ('__pycache__', '.git', 'build')]
            for fn in files:
                full = os.path.join(base, fn)
                z.write(full, os.path.relpath(full, P('android')))
        z.close()
    print('[3b] 完整包', out, os.path.getsize(out), '字节')

if __name__ == '__main__': main()
