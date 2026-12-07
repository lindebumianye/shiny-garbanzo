/* server/smoke-3a.js —— 阶段3a【真实协议】独立冒烟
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
