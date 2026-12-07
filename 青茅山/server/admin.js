/* server/admin.js —— 账号审核与运维 CLI（通过服务端管理端点操作，审核落在服务端进程内）
 * 需先启动服务端：node server/index.js
 *   node server/admin.js list
 *   node server/admin.js approve <account_id>
 *   node server/admin.js addcode <邀请码>
 *   node server/admin.js audit [条数]
 *   node server/admin.js codes
 *   node server/admin.js flush
 *   node server/admin.js del <account_id>        删单个账号（释放昵称，不用停服）
 *   node server/admin.js purge --yes             删全部账号（保留邀请码）
 *   node server/admin.js rename <id> <新昵称>    给账号改名，解历史重名
 */
'use strict';
const http = require('node:http');
const PORT = Number(process.env.PORT || 8787);
const [cmd, arg] = process.argv.slice(2);

function call(route) {
  return new Promise((resolve, reject) => {
    const r = http.get({ host: '127.0.0.1', port: PORT, path: route, timeout: 4000 }, res => {
      let s = ''; res.on('data', d => s += d);
      res.on('end', () => { try { resolve(JSON.parse(s)); } catch (e) { reject(new Error(s.slice(0, 200))); } });
    });
    r.on('error', e => reject(new Error('服务端未启动或不可达：' + e.message)));
    r.on('timeout', () => { r.destroy(); reject(new Error('请求超时')); });
  });
}
(async () => {
  try {
    switch (cmd) {
      case 'list': {
        const r = await call('/admin/list');
        const byId = Object.fromEntries((r.nicks || []).map(x => [x.account_id, x.nick]));
        console.log('待审核 ' + r.pending.length + ' 个（共 ' + r.accounts.length + ' 个账号）：');
        r.accounts.forEach(a => console.log('  ' + a.account_id + '  昵称=' + (byId[a.account_id] || '—') +
          '  状态=' + a.state + '  ' + new Date(a.created_at).toLocaleString('zh-CN')));
        console.log('邀请码：' + r.codes.join(', '));
        console.log('持久化：' + r.persistence);
        break;
      }
      case 'approve': {
        if (!arg) { console.log('用法：approve <account_id>'); break; }
        const r = await call('/admin/approve?id=' + encodeURIComponent(arg));
        console.log(r.ok ? '已放行：' + r.account.state : r.msg);
        console.log('提示：该账号重新连接（刷新客户端）即可进入游戏。');
        break;
      }
      case 'addcode': {
        if (!arg) { console.log('用法：addcode <邀请码>'); break; }
        const r = await call('/admin/addcode?code=' + encodeURIComponent(arg));
        console.log('邀请码列表：' + r.codes.join(', '));
        break;
      }
      case 'audit': {
        const r = await call('/admin/audit?n=' + encodeURIComponent(arg || '20'));
        r.rows.forEach(x => console.log('[' + new Date(x.ts).toLocaleString('zh-CN') + '] ' +
          (x.account_id || '-') + '  ' + x.intent + '  ' + x.result + '  ' + String(x.payload).slice(0, 120)));
        break;
      }
      case 'codes': { const r = await call('/admin/codes'); console.log(r.codes.join('\n')); break; }
      case 'flush': { const r = await call('/admin/flush'); console.log(r.ok ? '已强制落盘：' + r.snapFile : r.msg); break; }
      case 'del': {
        if (!arg) { console.log('用法：del <account_id>'); break; }
        const r = await call('/admin/del?id=' + encodeURIComponent(arg));
        console.log(r.ok ? (r.deleted ? '已删除账号 ' + arg + '（昵称已释放）' : '账号不存在：' + arg)
                         : ('✗ ' + r.msg));
        break;
      }
      case 'purge': {
        if (arg !== '--yes') { console.log('这会删除【全部】账号与角色档。确认请执行：node server/admin.js purge --yes'); break; }
        const r = await call('/admin/purge');
        console.log(r.ok ? ('已清空 ' + r.deleted + ' 个账号。' + r.note) : ('✗ ' + r.msg));
        break;
      }
      case 'rename': {
        const nick = process.argv.slice(4).join(' ').trim();
        if (!arg || !nick) { console.log('用法：rename <account_id> <新昵称>'); break; }
        const r = await call('/admin/rename?id=' + encodeURIComponent(arg) +
                             '&nick=' + encodeURIComponent(nick));
        console.log(r.ok ? ('已改名：' + r.id + ' → ' + r.nick) : ('✗ ' + r.msg));
        break;
      }
      default: console.log('用法：list | approve <id> | addcode <code> | audit [n] | codes | flush | del <id> | purge --yes | rename <id> <nick>');
    }
  } catch (e) {
    console.error('✗ ' + e.message);
    if (/ECONNREFUSED|不可达|超时|timeout/i.test(e.message))
      console.error('  请先启动服务端：双击「打开联机客户端.bat」或「启动服务端.bat」，保持窗口开着再试。');
    process.exitCode = 1;
  }
})();
