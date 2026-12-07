/* server/store.js —— node:sqlite 持久化（零 npm 依赖）
 * 分 scope：accounts / players / world / once / audit / trades
 *
 * 双后端（自动探测，不需要配置）：
 *  A. 文件模式：SQLite 文件 + WAL，原生持久化；
 *  B. 内存模式：某些沙盒/网络文件系统不支持 SQLite 文件锁（disk I/O error），
 *     自动退回 :memory: 数据库 + 原子 JSON 快照（snapshot 每 3 秒 / 退出时落盘，
 *     启动时自动恢复）。运行时仍然是真实 SQLite 表与 SQL 查询。
 * 所有写操作都经单线程命令队列调用，故不需要额外锁。
 */
'use strict';
const { DatabaseSync } = require('node:sqlite');
const path = require('node:path');
const fs = require('node:fs');

const DDL = `
  CREATE TABLE IF NOT EXISTS accounts(
    account_id TEXT PRIMARY KEY, code TEXT NOT NULL, state TEXT NOT NULL,
    created_at INTEGER, approved_at INTEGER,
    pass TEXT NOT NULL DEFAULT '');
  CREATE TABLE IF NOT EXISTS players(
    account_id TEXT PRIMARY KEY, snapshot TEXT NOT NULL, updated_at INTEGER);
  CREATE TABLE IF NOT EXISTS world(k TEXT PRIMARY KEY, v TEXT NOT NULL);
  CREATE TABLE IF NOT EXISTS once(
    event_id TEXT PRIMARY KEY, account_id TEXT, intent TEXT, ts INTEGER);
  CREATE TABLE IF NOT EXISTS audit(
    id INTEGER PRIMARY KEY AUTOINCREMENT, ts INTEGER, account_id TEXT,
    intent TEXT, payload TEXT, result TEXT);
  CREATE TABLE IF NOT EXISTS trades(
    trade_id TEXT PRIMARY KEY, from_id TEXT, to_id TEXT,
    payload TEXT, state TEXT, ts INTEGER);
  /* 阶段1e：昵称唯一注册表。nick 存【归一化值】，一端唯一；account_id 也唯一（一人一名）。 */
  CREATE TABLE IF NOT EXISTS nicks(
    nick TEXT PRIMARY KEY, account_id TEXT NOT NULL UNIQUE);
`;
const TABLES = ['accounts', 'players', 'world', 'once', 'audit', 'trades', 'nicks'];

function open(file) {
  const dir = path.dirname(file);
  if (!fs.existsSync(dir)) fs.mkdirSync(dir, { recursive: true });
  const snapFile = path.join(dir, path.basename(file) + '.snapshot.json');

  let db = null, fileMode = false, why = '';
  try {
    // STORE_FORCE_MEMORY=1：显式强制「内存 SQLite + 原子快照」，用于让预置脚本与
    // 服务端落在同一后端（某些文件系统对 SQLite 文件锁时好时坏，两边不一致会读不到档）
    if (process.env.STORE_FORCE_MEMORY === '1') throw new Error('forced memory by env');
    db = new DatabaseSync(file);
    db.exec('PRAGMA journal_mode = WAL; PRAGMA synchronous = NORMAL;');
    db.exec('SELECT count(*) FROM sqlite_master;');   // 触发一次真实读
    fileMode = true;
  } catch (e) {
    why = e.message;
    try { if (db) db.close(); } catch (x) {}
    db = new DatabaseSync(':memory:');
    fileMode = false;
  }
  db.exec(DDL);
  // 3m：老库 accounts 没有 pass 列 —— 在线补列，不重建、不丢档
  try { db.exec("ALTER TABLE accounts ADD COLUMN pass TEXT NOT NULL DEFAULT ''"); }
  catch (e) { /* 新库已有该列 */ }

  // 内存模式：从原子快照恢复
  if (!fileMode && fs.existsSync(snapFile)) {
    try {
      const data = JSON.parse(fs.readFileSync(snapFile, 'utf8'));
      for (const t of TABLES) {
        const rows = data[t] || [];
        if (!rows.length) continue;
        const cols = Object.keys(rows[0]);
        const sql = `INSERT OR REPLACE INTO ${t}(${cols.join(',')}) VALUES(${cols.map(() => '?').join(',')})`;
        const st = db.prepare(sql);
        for (const r of rows) st.run(...cols.map(k => r[k]));
      }
    } catch (e) { console.error('[store] 快照恢复失败：' + e.message); }
  }

  const now = () => Date.now();
  function flush() {
    if (fileMode) return true;
    const data = {};
    for (const t of TABLES) data[t] = db.prepare('SELECT * FROM ' + t).all();
    const tmp = snapFile + '.tmp';
    try { fs.writeFileSync(tmp, JSON.stringify(data)); fs.renameSync(tmp, snapFile); return true; }
    catch (e) { console.error('[store] 快照落盘失败：' + e.message); return false; }
  }
  const timer = setInterval(flush, 3000);
  if (timer.unref) timer.unref();

  const api = {
    db, fileMode, snapFile, why, flush,
    // ---- 账号与审核 ----
    account(id) { return db.prepare('SELECT * FROM accounts WHERE account_id=?').get(id) || null; },
    // 3m：注册即 approved（审核机制暂时移除），并登记密码散列
    ensureAccount(id, code, passHash) {
      const a = this.account(id);
      if (a) return a;
      db.prepare('INSERT INTO accounts(account_id,code,state,created_at,approved_at,pass) '
        + 'VALUES(?,?,?,?,?,?)')
        .run(id, code || '', 'approved', now(), now(), String(passHash || ''));
      return this.account(id);
    },
    setPass(id, passHash) {
      db.prepare('UPDATE accounts SET pass=? WHERE account_id=?').run(String(passHash||''), id);
      return this.account(id);
    },
    approve(id) {
      db.prepare("UPDATE accounts SET state='approved',approved_at=? WHERE account_id=?").run(now(), id);
      return this.account(id);
    },
    pending() { return db.prepare("SELECT * FROM accounts WHERE state='pending'").all(); },
    accounts() { return db.prepare('SELECT * FROM accounts').all(); },
    // ---- 阶段1e：昵称唯一 ----
    nickOwner(nick) {
      const r = db.prepare('SELECT account_id FROM nicks WHERE nick=?').get(nick);
      return r ? r.account_id : null;
    },
    nickOf(accountId) {
      const r = db.prepare('SELECT nick FROM nicks WHERE account_id=?').get(accountId);
      return r ? r.nick : null;
    },
    /** 占用 / 改名：单线程命令队列内调用，先释放自己旧名再插新名，天然原子 */
    nickClaim(nick, accountId) {
      const owner = this.nickOwner(nick);
      if (owner && owner !== accountId) return false;
      if (owner === accountId) return true;
      db.prepare('DELETE FROM nicks WHERE account_id=?').run(accountId);
      db.prepare('INSERT INTO nicks(nick,account_id) VALUES(?,?)').run(nick, accountId);
      return true;
    },
    nickRelease(accountId) { db.prepare('DELETE FROM nicks WHERE account_id=?').run(accountId); },
    nickList() { return db.prepare('SELECT * FROM nicks ORDER BY nick').all(); },
    /** 删账号：账号 / 角色档 / 昵称 / 幂等记录 / 相关交易单一并清掉，保留 world 与邀请码 */
    deleteAccount(id) {
      const had = !!this.account(id);
      db.prepare('DELETE FROM accounts WHERE account_id=?').run(id);
      db.prepare('DELETE FROM players WHERE account_id=?').run(id);
      db.prepare('DELETE FROM nicks WHERE account_id=?').run(id);
      db.prepare('DELETE FROM once WHERE account_id=?').run(id);
      db.prepare('DELETE FROM trades WHERE from_id=? OR to_id=?').run(id, id);
      return had;
    },
    purgeAccounts() {
      const n = db.prepare('SELECT count(*) AS n FROM accounts').get().n;
      for (const t of ['accounts','players','nicks','once','trades']) db.prepare('DELETE FROM ' + t).run();
      return n;
    },
    // ---- 玩家快照 ----
    player(id) {
      const r = db.prepare('SELECT snapshot FROM players WHERE account_id=?').get(id);
      return r ? JSON.parse(r.snapshot) : null;
    },
    savePlayer(id, snap) {
      db.prepare(`INSERT INTO players(account_id,snapshot,updated_at) VALUES(?,?,?)
        ON CONFLICT(account_id) DO UPDATE SET snapshot=excluded.snapshot,updated_at=excluded.updated_at`)
        .run(id, JSON.stringify(snap), now());
    },
    allPlayers() {
      return db.prepare('SELECT account_id,snapshot FROM players').all()
        .map(r => ({ account_id: r.account_id, snap: JSON.parse(r.snapshot) }));
    },
    // ---- world ----
    worldGet(k, def) {
      const r = db.prepare('SELECT v FROM world WHERE k=?').get(k);
      return r ? JSON.parse(r.v) : def;
    },
    worldSet(k, v) {
      db.prepare(`INSERT INTO world(k,v) VALUES(?,?) ON CONFLICT(k) DO UPDATE SET v=excluded.v`)
        .run(k, JSON.stringify(v));
    },
    // ---- 幂等 ----
    once(eventId, accountId, intent) {
      const exists = db.prepare('SELECT 1 FROM once WHERE event_id=?').get(eventId);
      if (exists) return false;
      db.prepare('INSERT INTO once(event_id,account_id,intent,ts) VALUES(?,?,?,?)')
        .run(eventId, accountId, intent, now());
      return true;
    },
    // ---- 审计 ----
    audit(accountId, intent, payload, result) {
      db.prepare('INSERT INTO audit(ts,account_id,intent,payload,result) VALUES(?,?,?,?,?)')
        .run(now(), accountId || '', intent, JSON.stringify(payload || {}), String(result || ''));
    },
    auditTail(n) { return db.prepare('SELECT * FROM audit ORDER BY id DESC LIMIT ?').all(n || 20); },
    // ---- 交易单 ----
    tradeNew(id, fromId, toId, payload) {
      db.prepare('INSERT INTO trades(trade_id,from_id,to_id,payload,state,ts) VALUES(?,?,?,?,?,?)')
        .run(id, fromId, toId, JSON.stringify(payload), 'pending', now());
    },
    tradeGet(id) {
      const r = db.prepare('SELECT * FROM trades WHERE trade_id=?').get(id);
      return r ? { ...r, payload: JSON.parse(r.payload) } : null;
    },
    tradeState(id, state) { db.prepare('UPDATE trades SET state=? WHERE trade_id=?').run(state, id); },
    // 第十二轮：双方面板各自的交易物与锁定状态存在 payload 里，可逐步更新
    tradeSave(id, payload) { db.prepare('UPDATE trades SET payload=? WHERE trade_id=?').run(JSON.stringify(payload), id); },
    close() { flush(); clearInterval(timer); try { db.close(); } catch (e) {} }
  };
  if (!fileMode) console.log('[store] 文件 SQLite 不可用（' + why + '），已启用「内存 SQLite + 原子快照」：' + snapFile);
  return api;
}

module.exports = { open };
