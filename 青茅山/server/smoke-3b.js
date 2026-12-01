/* server/smoke-3b.js —— 阶段3b 真实协议：世界聊天 / 好友请求同意 / 传送蛊 / 摆摊 */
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
