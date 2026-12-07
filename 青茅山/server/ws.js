/* server/ws.js —— 零依赖 RFC6455 服务端实现（不装 ws）
 * 只做服务端需要的最小集：握手 / 变长帧 / 客户端掩码 / 续帧聚合 / ping-pong-close / 文本广播。
 */
'use strict';
const crypto = require('node:crypto');
const GUID = '258EAFA5-E914-47DA-95CA-C5AB0DC85B11';

function acceptKey(key) {
  return crypto.createHash('sha1').update(key + GUID).digest('base64');
}

/** 封装一个服务端文本帧（服务端不 mask） */
function frameText(str) {
  const payload = Buffer.from(String(str), 'utf8');
  const n = payload.length;
  let head;
  if (n < 126) { head = Buffer.alloc(2); head[1] = n; }
  else if (n < 65536) { head = Buffer.alloc(4); head[1] = 126; head.writeUInt16BE(n, 2); }
  else { head = Buffer.alloc(10); head[1] = 127; head.writeBigUInt64BE(BigInt(n), 2); }
  head[0] = 0x81; // FIN + text
  return Buffer.concat([head, payload]);
}
function framePong(payload) {
  const p = payload || Buffer.alloc(0);
  const head = Buffer.alloc(2); head[0] = 0x8A; head[1] = p.length;
  return Buffer.concat([head, p]);
}
function frameClose() { const h = Buffer.alloc(2); h[0] = 0x88; h[1] = 0; return h; }

/** 从缓冲区解析一帧；不足返回 null */
function parseFrame(buf) {
  if (buf.length < 2) return null;
  const b0 = buf[0], b1 = buf[1];
  const fin = !!(b0 & 0x80), opcode = b0 & 0x0f, masked = !!(b1 & 0x80);
  let len = b1 & 0x7f, off = 2;
  if (len === 126) { if (buf.length < 4) return null; len = buf.readUInt16BE(2); off = 4; }
  else if (len === 127) {
    if (buf.length < 10) return null;
    const big = buf.readBigUInt64BE(2);
    if (big > BigInt(8 * 1024 * 1024)) return { error: 'frame too large' };
    len = Number(big); off = 10;
  }
  let mask = null;
  if (masked) { if (buf.length < off + 4) return null; mask = buf.subarray(off, off + 4); off += 4; }
  if (buf.length < off + len) return null;
  let payload = Buffer.from(buf.subarray(off, off + len));
  if (masked) for (let i = 0; i < payload.length; i++) payload[i] ^= mask[i % 4];
  return { fin, opcode, payload, consumed: off + len };
}

/**
 * 挂到 http.Server 上。
 * @param onOpen  (client) => void
 * @param onText  (client, text) => void
 * @param onClose (client) => void
 */
function attach(server, { onOpen, onText, onClose }) {
  const clients = new Set();
  server.on('upgrade', (req, socket, head) => {
    const key = req.headers['sec-websocket-key'];
    if (!key || (req.headers.upgrade || '').toLowerCase() !== 'websocket') {
      socket.write('HTTP/1.1 400 Bad Request\r\n\r\n'); socket.destroy(); return;
    }
    const res =
      'HTTP/1.1 101 Switching Protocols\r\n' +
      'Upgrade: websocket\r\n' +
      'Connection: Upgrade\r\n' +
      'Sec-WebSocket-Accept: ' + acceptKey(key) + '\r\n\r\n';
    socket.write(res);
    socket.setNoDelay(true);

    const client = {
      socket, alive: true, accountId: null, state: 'guest',
      buf: Buffer.alloc(0), fragments: [], fragOpcode: 0, closed: false,
      send(obj) {
        if (this.closed || socket.destroyed) return;
        try { socket.write(frameText(typeof obj === 'string' ? obj : JSON.stringify(obj))); }
        catch (e) { /* 由 close 事件兜底 */ }
      }
    };
    clients.add(client);
    if (head && head.length) feed(client, head);
    socket.on('data', chunk => feed(client, chunk));
    socket.on('close', () => { client.closed = true; clients.delete(client); onClose && onClose(client); });
    socket.on('error', () => { client.closed = true; clients.delete(client); });
    onOpen && onOpen(client);
  });

  function feed(client, chunk) {
    client.buf = Buffer.concat([client.buf, chunk]);
    // 防止单连接无界缓冲
    if (client.buf.length > 16 * 1024 * 1024) { client.socket.destroy(); return; }
    for (;;) {
      const f = parseFrame(client.buf);
      if (!f) break;
      if (f.error) { client.socket.destroy(); return; }
      client.buf = client.buf.subarray(f.consumed);
      if (f.opcode === 0x8) { client.socket.write(frameClose()); client.socket.end(); return; }
      if (f.opcode === 0x9) { client.socket.write(framePong(f.payload)); continue; }
      if (f.opcode === 0xA) { client.alive = true; continue; }
      if (f.opcode === 0x1 || f.opcode === 0x0) {
        if (f.opcode === 0x1) { client.fragOpcode = 0x1; client.fragments = []; }
        client.fragments.push(f.payload);
        if (f.fin) {
          const text = Buffer.concat(client.fragments).toString('utf8');
          client.fragments = []; client.fragOpcode = 0;
          try { onText && onText(client, text); } catch (e) {
            client.send({ type: 'error', msg: '服务端处理异常：' + e.message });
          }
        }
      }
    }
  }

  return {
    clients,
    broadcast(obj, except) {
      const data = frameText(JSON.stringify(obj));
      for (const c of clients) {
        if (c === except || c.closed || c.socket.destroyed) continue;
        try { c.socket.write(data); } catch (e) { /* ignore */ }
      }
    }
  };
}

module.exports = { attach, frameText, parseFrame };
