/* 蛊仙传 · 自创蛊算法（双端同源，阶段3c-3）
   由 建自创蛊赋值.py 校验与 自创蛊_算法.py 同源；勿手改。
   浏览器：window.GuCreate；Node：module.exports。
   3c-3：蛊可作炼蛊材料（回炉系数 + 不计入升转闸）；新增合炼双通道判定。 */
(function (root, factory) {
  var api = factory();
  if (typeof module === 'object' && module.exports) module.exports = api;
  if (root) root.GuCreate = api;
})(typeof globalThis !== 'undefined' ? globalThis : this, function () {
  'use strict';

  var W = { E: 2.0, F: 2.0, M: 1.0, T: 1.5, R: 0.5, S: 1.0 };
  var D_MAX = Math.sqrt(2 + 2 + 1 + 1.5 + 0.5 + 1); // ≈2.8284
  var CFG = {
    tauShare: 0.55, rareV_R: 4.0, rareShare: 0.50,
    rareBaseP: 0.15, rarePPerR: 0.10, rareHardCap: 2, maxProtoGap: 2,
    matchPerfect: 0.85, matchVariant: 0.60,
    elemMinFloor: 2.0, elemMinRatio: 0.70, mainElemMin: 2.0, coverMin: 1.0,
    foreignMaxCompound: 0.30, foreignMaxSingle: 0.50,
    foreignMatchPenalty: 0.60, foreignFailBonus: 0.45,
    failMax: 0.80, failCurve: 1.4,
    hardDeviationMatch: 0.68, hardDeviationP: 0.92,
    recycleW: 0.40, refineBonusScale: 0.60,
    refineBonusCap: 0.20, refineBonusFloor: -0.20,
    refineFreePenalty: 0.20, refineRateFloor: 0.05
  };
  var NEUTRAL_ELEM_D = 0.55, BLAST_S = 4.5;
  var ALGO_VERSION = 'v1.0 + 跨转防刷v1.1 + 元素成分闸门/偏差失败率v1.2 + 蛊回炉/合炼联动v1.3';

  function cfgOf(c) {
    var o = {}; for (var k in CFG) o[k] = CFG[k];
    if (c) for (var k2 in c) o[k2] = c[k2];
    return o;
  }
  function weight(m) { return m.T * (1 + m.R * 0.2); }
  function r4(x) { return Math.round(x * 10000) / 10000; }

  function calcPoolVector(items, mats, c) {
    c = cfgOf(c);
    var totalW = 0, E = {}, F = 0, M = 0, T = 0, R = 0, S = 0, used = [];
    (items || []).forEach(function (it) {
      var name = it['名称'] || it.name;
      var qty = parseInt(it['数量'] || it.qty || 1, 10);
      var m = mats[name];
      if (!m || qty <= 0 || m['可作材料'] === false) return;
      var kind = m.__kind || '材料';
      var w = weight(m) * qty * (kind === '蛊' ? c.recycleW : 1.0);
      totalW += w;
      var e = m.E || {};
      for (var el in e) E[el] = (E[el] || 0) + Number(e[el]) * w;
      F += Number(m.F) * w; M += Number(m.M) * w; T += Number(m.T) * w;
      R += Number(m.R) * w; S += Number(m.S) * w;
      used.push({ '名称': name, '数量': qty, T: m.T, R: m.R, w: w,
                  kind: kind, '计入闸': kind !== '蛊' });
    });
    if (totalW <= 0) return null;
    var En = {}; for (var k in E) En[k] = r4(E[k] / totalW);
    var main = '通用', best = -1;
    for (var k2 in En) { if (En[k2] > best) { best = En[k2]; main = k2; } }
    return {
      E: En, '主元素': main, '主元素值': En[main] || 0,
      F: r4(F / totalW), M: r4(M / totalW), T: r4(T / totalW),
      R: r4(R / totalW), S: r4(S / totalW), totalW: r4(totalW), used: used
    };
  }

  function effectiveTurn(V, c, rng) {
    c = cfgOf(c); rng = rng || { random: function () { return 0.5; } };
    var used = V.used, totalW = V.totalW, tmax = 1, gateW = 0, hasGu = false;
    var gateUsed = [];
    used.forEach(function (x) {
      if (x['计入闸'] === false) { if (x.kind === '蛊') hasGu = true; return; }
      gateUsed.push(x); gateW += x.w;
      if (x.T > tmax) tmax = x.T;
    });
    function share(n) {
      if (gateW <= 0) return 0;
      var s = 0; gateUsed.forEach(function (x) { if (x.T >= n) s += x.w; });
      return s / gateW;
    }
    var L = 1, sh = {};
    for (var n = 1; n <= 5; n++) {
      sh[String(n)] = r4(share(n));
      if (n >= 2 && share(n) >= c.tauShare) L = n;
    }
    var rareTriggered = false, rareP = 0;
    if (L === 1 && tmax === 1 && !hasGu && gateW > 0) {
      var hR = 0; gateUsed.forEach(function (x) { if (x.R >= 4) hR += x.w; });
      if (V.R >= c.rareV_R && (hR / gateW) >= c.rareShare) {
        rareP = Math.min(0.5, c.rareBaseP + c.rarePPerR * (V.R - c.rareV_R));
        if (rng.random() < rareP) { L = c.rareHardCap; rareTriggered = true; }
      }
    }
    L = Math.min(L, Math.min(5, tmax + 1));
    if (rareTriggered) L = Math.min(L, c.rareHardCap);
    var guN = 0; used.forEach(function (x) { if (x.kind === '蛊') guN++; });
    return {
      L: L, T_max: tmax, share: sh, docRoundVt: Math.floor(V.T + 0.5),
      rareTriggered: rareTriggered, rareP: r4(rareP), V_T: V.T, V_R: V.R,
      '闸权重': r4(gateW), '蛊投料数': guN
    };
  }

  function vectorDistance(V, P) {
    var ve = V['主元素'], pe = P['主元素'] || '通用';
    var vv = V['主元素值'], pv = Number(P['主元素值'] || 0), de;
    if (ve === pe) de = Math.abs(vv - pv) / 5;
    else if (ve === '通用' || pe === '通用') de = NEUTRAL_ELEM_D;
    else de = 1.0;
    var d2 = W.E * de * de;
    ['F', 'M', 'T', 'R', 'S'].forEach(function (k) {
      var d = Math.abs(Number(V[k]) - Number(P[k])) / 5;
      d2 += W[k] * d * d;
    });
    return Math.sqrt(d2);
  }

  // 【3c-2 元素成分闸门】与文档距离公式独立：必需元素覆盖率 + 无关元素污染度
  function elementGate(V, P, c) {
    c = cfgOf(c);
    var E = V.E || {}, total = 0, top = 0, k;
    for (k in E) { total += E[k]; if (E[k] > top) top = E[k]; }
    if (!total) total = 1;
    // 分散投料短路：无任何主导元素时，「待考/通用」蛊会成为万能兜底，必须先挡掉
    if (top < c.mainElemMin) {
      var need0 = (P['必需元素'] || []).filter(function (e) { return e && e !== '通用'; });
      return {
        '通过': false, '必需元素': need0, '命中元素': [], '缺失元素': need0.slice(),
        '无关元素': {}, '覆盖率': 0, '污染度': 0, '污染度上限': 0,
        '复合元素蛊': false, '覆盖阈值': 0, '污染阈值': 0,
        '原因': '材料池无主导元素（投料过度分散，与库内任何蛊偏差过大）'
      };
    }
    var coverThr = c.elemMinFloor;
    var foreignThr = Math.max(top * c.elemMinRatio, c.elemMinFloor);
    var need = (P['必需元素'] || []).filter(function (e) { return e && e !== '通用'; });
    var allow = {}; need.forEach(function (e) { allow[e] = 1; }); allow['通用'] = 1;
    var hit = [], missing = [], foreignElems = {}, foreign = 0;
    need.forEach(function (e) {
      if ((E[e] || 0) >= coverThr) hit.push(e); else missing.push(e);
    });
    for (k in E) {
      if (E[k] >= foreignThr && !allow[k]) { foreignElems[k] = r4(E[k] / total); foreign += E[k] / total; }
    }
    foreign = r4(foreign);
    var cover = need.length ? r4(hit.length / need.length) : 1;
    var compound = need.length >= 2;
    var fmax = compound ? c.foreignMaxCompound : c.foreignMaxSingle;
    return {
      '通过': cover >= c.coverMin - 1e-9 && foreign <= fmax + 1e-9,
      '必需元素': need, '命中元素': hit, '缺失元素': missing,
      '无关元素': foreignElems, '覆盖率': cover, '污染度': foreign,
      '污染度上限': fmax, '复合元素蛊': compound,
      '覆盖阈值': r4(coverThr), '污染阈值': r4(foreignThr)
    };
  }

  function effectiveMatch(raw, gate, c) {
    c = cfgOf(c);
    if (!gate) return raw;
    return Math.max(0, Math.min(1, raw - gate['污染度'] * c.foreignMatchPenalty));
  }

  function failureProbability(eff, gate, c) {
    c = cfgOf(c);
    if (eff < c.matchVariant) return { p: 1, reason: '低于下限·确定失败' };
    if (eff >= c.matchPerfect) return { p: 0, reason: '完美匹配·不失败' };
    var span = c.matchPerfect - c.matchVariant;
    var p = Math.pow((c.matchPerfect - eff) / span, c.failCurve) * c.failMax
          + (gate ? gate['污染度'] : 0) * c.foreignFailBonus;
    var reason = '偏差失败率';
    if (eff < c.hardDeviationMatch) { p = Math.max(p, c.hardDeviationP); reason = '偏差极大·几乎不成功'; }
    return { p: Math.min(1, r4(p)), reason: reason };
  }

  function matchPrototype(V, L, protos, c, withGates) {
    c = cfgOf(c);
    var pool = protos.filter(function (p) {
      return p['可产出'] && p.T <= L && (L - p.T) <= c.maxProtoGap;
    });
    if (!pool.length) pool = protos.filter(function (p) { return p['可产出'] && p.T <= L; });
    if (!pool.length) return { P: null, match: 0, top5: [], blocked: true, gates: {} };
    var gates = {};
    pool.forEach(function (p) { gates[p['名称']] = elementGate(V, p, c); });
    var allowed = pool.filter(function (p) { return gates[p['名称']]['通过']; });
    var blocked = !allowed.length;
    var src = allowed.length ? allowed : pool;
    var ranked = src.map(function (p) {
      var raw = 1 - vectorDistance(V, p) / D_MAX;
      return { eff: effectiveMatch(raw, gates[p['名称']], c), raw: raw, p: p };
    }).sort(function (a, b) { return b.eff - a.eff; });
    return {
      P: ranked[0].p, match: ranked[0].raw,
      top5: ranked.slice(0, 5).map(function (x) { return [r4(x.eff), x.p['名称']]; }),
      blocked: blocked, gates: gates
    };
  }

  function pickVariant(V, P, L, ti, c) {
    c = cfgOf(c);
    var pool = P['变体池'] || [], by = function (t) {
      return pool.filter(function (v) { return v['类型'] === t; });
    };
    var ve = V['主元素'], pe = P['主元素'] || '通用';
    var de = V['主元素值'] - Number(P['主元素值'] || 0), extra = {};
    var top = 0, k; for (k in V.E) if (V.E[k] > top) top = V.E[k];
    var thr = Math.max(top * c.elemMinRatio, c.elemMinFloor);
    for (k in V.E) if (k !== ve && V.E[k] >= thr) extra[k] = V.E[k];
    var elemShift = (ve !== pe && pe !== '通用') || Math.abs(de) > 0.5 || Object.keys(extra).length > 0;
    var ds = V.S - Number(P.S), dt = L - Number(P.T);
    function elemDist(v) {
      var want = v['方向元素'] || '';
      if (!want) return 9;
      var score = V.E[want] || 0;
      if (score < thr) return 9;   // 方向元素未显著投入 → 不允许绕过元素闸门
      return want === ve ? 0 : (5 - Math.min(5, score)) / 5;
    }
    if (elemShift) {
      var ce = by('element').sort(function (a, b) { return elemDist(a) - elemDist(b); });
      if (ce.length && elemDist(ce[0]) < 9) return { v: ce[0], type: 'element', info: { deltaE: Math.round(de * 1000) / 1000, '副元素': extra } };
    }
    if (ds > 0.8) { var cs = by('side_effect'); if (cs.length) return { v: cs[0], type: 'side_effect', info: { deltaS: Math.round(ds * 1000) / 1000 } }; }
    if (dt > 0.5 && (ti.share[String(L)] || 0) >= CFG.tauShare) {
      var cu = by('upgrade'); if (cu.length) return { v: cu[0], type: 'upgrade', info: { deltaT: dt } };
    }
    return { v: null, type: 'generic', info: { deltaE: Math.round(de * 1000) / 1000, deltaS: Math.round(ds * 1000) / 1000, deltaT: dt } };
  }

  function calcFinalValues(P, V, match, L, variant, vtype) {
    var Ta = L, Tp = Number(P.T);
    var turnCoef = Math.pow(3, Ta - Tp);
    var matchCoef = 0.7 + 0.6 * match;
    var rarityCoef = 1 + (V.R - Number(P.R)) * 0.1;
    var varCoef = Number((variant && variant['修正']) || 1.0);
    var base = P['基础数值'] || {}, out = {};
    // 非战斗向蛊：不生成战斗数值，只登记冒险层效果（3c 追加裁定）
    if ((P['产物类别'] || '').indexOf('非战斗') >= 0) {
      return {
        '数值': {}, '非战斗效果': P['非战斗效果'],
        '转数系数': r4(turnCoef), '匹配系数': r4(matchCoef),
        '稀有度修正': r4(rarityCoef), '变异修正': varCoef, T_actual: Ta, T_prototype: Tp
      };
    }
    for (var key in base) {
      var val = base[key]; if (val === null || val === undefined) continue;
      if (key === '消耗') out[key] = Math.round(val * turnCoef * (0.9 + 0.2 * (1 - match)) * 100) / 100;
      else if (key === '冷却') out[key] = Math.round(val * (1 + (1 - match) * 0.5) * 100) / 100;
      else out[key] = Math.round(val * turnCoef * matchCoef * rarityCoef * varCoef * 100) / 100;
    }
    return {
      '数值': out, '转数系数': r4(turnCoef), '匹配系数': r4(matchCoef),
      '稀有度修正': r4(rarityCoef), '变异修正': varCoef, T_actual: Ta, T_prototype: Tp
    };
  }

  function createGu(items, mats, protos, c, rng, allowHidden) {
    c = cfgOf(c); rng = rng || { random: function () { return 0.5; } };
    if (allowHidden === undefined) allowHidden = true;
    var V = calcPoolVector(items, mats, c);
    if (!V) return { '结果': '失败', '原因': '材料池为空或材料名未在向量表登记' };
    var ti = effectiveTurn(V, c, rng), L = ti.L;
    var pmap = {}; protos.forEach(function (p) { pmap[p['名称']] = p; });
    var mt = matchPrototype(V, L, protos, c, true), P = mt.P, match = mt.match;
    var gate = P ? (mt.gates[P['名称']] || elementGate(V, P, c)) : null;
    var eff = gate ? effectiveMatch(match, gate, c) : match;
    var fp = gate ? failureProbability(eff, gate, c) : { p: 1, reason: '无可用原型' };
    var pFail = fp.p, failReason = fp.reason;
    if (mt.blocked) { pFail = 1; failReason = '元素成分闸门·全部候选不合格'; }
    var res = {
      '版本': ALGO_VERSION, '材料池': V, '转数闸': ti,
      '匹配度': r4(match), '有效匹配度': r4(eff),
      '元素闸门': gate, '候选闸门全否': mt.blocked,
      '失败概率': pFail, '失败判定依据': failReason,
      '候选TOP5': mt.top5, '产出转数': L, '原型': P ? P['名称'] : null
    };
    if (!P) { res['结果'] = '失败'; res['原因'] = '材料等级 L=' + L + ' 无可用原型'; return res; }
    function failed(reason) {
      if (V.S > BLAST_S) { res['结果'] = '炸蛊'; res['反噬'] = true; res['材料损失'] = '全损'; }
      else if (V.S >= 3) { res['结果'] = '废蛊'; res['可回收'] = true; res['材料损失'] = '全损'; }
      else { res['结果'] = '失败'; res['材料损失'] = '50%'; }
      res['失败原因'] = reason; return res;
    }
    if (eff < c.matchVariant) return failed('有效匹配度低于下限（投入与库内蛊偏差过大）');
    if (rng.random() < pFail) return failed(failReason + '（p=' + pFail.toFixed(2) + '）');

    if (allowHidden && V.R >= 4 && eff < c.matchPerfect && gate && gate['通过']) {
      var hp = (V.R - 3) * 0.10 + (1 - eff) * 0.20;
      var hid = (P['隐藏原型'] || []).filter(function (h) {
        return h && pmap[h] && (mt.gates[h] || elementGate(V, pmap[h], c))['通过'];
      });
      if (hid.length && rng.random() < hp) {
        var hv = calcFinalValues(P, V, eff, L);
        res['结果'] = '隐藏原型'; res['产物'] = hid[0]; res['隐藏概率'] = r4(hp);
        res['数值'] = hv['数值']; res['非战斗效果'] = hv['非战斗效果'];
        res['产物类别'] = P['产物类别']; return res;
      }
      res['隐藏概率'] = r4(hp);
    }
    if (eff >= c.matchPerfect) {
      var fv0 = calcFinalValues(P, V, eff, L);
      res['结果'] = '完美匹配'; res['产物'] = P['名称']; res['产物转数'] = L;
      res['产物类别'] = P['产物类别']; res['变体类型'] = 'none'; res['计算'] = fv0; return res;
    }
    var pk = pickVariant(V, P, L, ti, c);
    var fv = calcFinalValues(P, V, eff, L, pk.v, pk.type), name, typ;
    if (pk.v) { name = pk.v['名称']; typ = pk.type; }
    else {
      var jitter = 0.85 + rng.random() * 0.30;
      name = P['名称'] + '·改'; typ = 'generic';
      var o2 = {}; for (var kk in fv['数值']) o2[kk] = Math.round(fv['数值'][kk] * jitter * 100) / 100;
      fv['数值'] = o2; fv['兜底浮动'] = r4(jitter);
    }
    res['结果'] = '变异产出'; res['产物'] = name; res['产物转数'] = L;
    res['产物类别'] = P['产物类别']; res['变体类型'] = typ;
    res['变体判定'] = pk.info; res['计算'] = fv;
    return res;
  }

  // ---- 3c-3：蛊回炉 / 合炼双通道 ----
  function recipeInputs(recipe) {
    var out = [];
    (recipe['输入蛊虫解析'] || []).forEach(function (x) {
      if (!x['泛称'] && x.n) out.push({ '名称': x.n, '数量': parseInt(x.q || 1, 10) });
    });
    (recipe['输入材料'] || []).forEach(function (m) {
      if (m) out.push({ '名称': m, '数量': 1 });
    });
    return out;
  }

  function refineVectorCheck(items, targetProto, mats, guMat, c, rng) {
    c = cfgOf(c); rng = rng || { random: function () { return 0.5; } };
    var pool = {}, k;
    for (k in mats) pool[k] = mats[k];
    if (guMat) for (k in guMat) pool[k] = guMat[k];
    var V = calcPoolVector(items, pool, c);
    if (!V || !targetProto) {
      return { '可自由合炼': false, '原因': '材料池为空或目标蛊未登记',
               '材料池': V, '缺口': [!V ? '材料池为空' : '目标蛊未登记'],
               '成功率修正': 0, '匹配度': 0, '有效匹配度': 0, '失败概率': 1 };
    }
    var P = targetProto, gate = elementGate(V, P, c);
    var raw = 1 - vectorDistance(V, P) / D_MAX;
    var eff = effectiveMatch(raw, gate, c);
    var ti = effectiveTurn(V, c, rng), L = ti.L;
    var fp = failureProbability(eff, gate, c), gaps = [];
    if (!gate['通过']) {
      gaps.push('元素成分闸门未过（缺 ' + ((gate['缺失元素'] || []).join('、') || '无') +
                ' / 污染 ' + Number(gate['污染度'] || 0).toFixed(2) + '）');
    }
    if (L < Number(P.T)) {
      gaps.push('转数层级不足：目标 ' + P.T + ' 转，当前 L=' + L +
                '（需 T≥' + P.T + ' 的材料权重占比≥' + c.tauShare.toFixed(2) +
                '，当前 ' + Number(ti.share[String(P.T)] || 0).toFixed(2) + '）');
    }
    if (eff < c.matchVariant) {
      gaps.push('有效匹配度 ' + eff.toFixed(4) + ' < ' + c.matchVariant.toFixed(2) + '（投入与库内蛊偏差过大）');
    }
    var ok = !!gate['通过'] && L >= Number(P.T) && eff >= c.matchVariant;
    var bonus = 0;
    if (ok) bonus = Math.max(c.refineBonusFloor,
      Math.min(c.refineBonusCap, (eff - c.matchVariant) * c.refineBonusScale));
    return {
      '可自由合炼': ok, '目标': P['名称'], '目标转数': Number(P.T),
      '材料池': V, '转数闸': ti, '元素闸门': gate,
      '匹配度': r4(raw), '有效匹配度': r4(eff),
      '失败概率': fp.p, '失败判定依据': fp.reason,
      '成功率修正': r4(bonus), '缺口': gaps,
      '原因': ok ? '达标' : (gaps.join('；') || '不达标')
    };
  }

  function refineDecision(recipe, items, mats, guMat, targetProto, c, rng) {
    c = cfgOf(c); rng = rng || { random: function () { return 0.5; } };
    var have = {};
    (items || []).forEach(function (it) {
      var n = it['名称'] || it.name;
      if (n) have[n] = (have[n] || 0) + parseInt(it['数量'] || it.qty || 1, 10);
    });
    var missing = [];
    (recipe['输入蛊虫解析'] || []).forEach(function (x) {
      if (x['泛称']) { missing.push(String(x.n || '泛称蛊') + '（泛称，需指定）'); return; }
      var q = parseInt(x.q || 1, 10);
      if ((have[x.n] || 0) < q) missing.push(x.n + (q > 1 ? '×' + q : ''));
    });
    (recipe['输入材料'] || []).forEach(function (m) {
      if ((have[m] || 0) < 1) missing.push(m);
    });
    var fixedOk = !!recipe['可合炼'] && missing.length === 0;
    var vec = refineVectorCheck(items, targetProto, mats, guMat, c, rng);
    var base = Number(recipe['成功率'] || 0), path, rate, reason;
    if (fixedOk) {
      path = '配方'; rate = Math.min(1, base);
      reason = '固定配方输入齐备，走既有 refineCheck / refineRoll';
    } else if (vec['可自由合炼']) {
      path = '自由向量';
      rate = Math.max(c.refineRateFloor,
        Math.min(1, base + vec['成功率修正'] - c.refineFreePenalty));
      reason = '未凑齐固定配方，但投入向量与目标蛊足够相关（成功率低于配方路径）';
    } else {
      path = '不可合炼'; rate = 0;
      reason = '固定配方缺：' + (missing.join('、') || '无') + '；自由路径：' + vec['原因'];
    }
    return {
      '配方编号': recipe['编号'], '配方名': recipe['配方名'],
      '目标蛊': recipe['输出蛊虫'], '路径': path,
      '可合炼': path !== '不可合炼', '成功率': r4(rate),
      '配方成功率': r4(base), '成功率修正': vec['成功率修正'],
      '自由路径惩罚': c.refineFreePenalty,
      '固定路径缺口': missing, '自由路径': vec, '说明': reason
    };
  }

  return {
    VERSION: '3c-3', ALGO_VERSION: ALGO_VERSION, W: W, D_MAX: D_MAX, CFG: CFG,
    calcPoolVector: calcPoolVector, effectiveTurn: effectiveTurn,
    vectorDistance: vectorDistance, elementGate: elementGate,
    effectiveMatch: effectiveMatch, failureProbability: failureProbability,
    matchPrototype: matchPrototype, pickVariant: pickVariant,
    calcFinalValues: calcFinalValues, createGu: createGu,
    recipeInputs: recipeInputs, refineVectorCheck: refineVectorCheck,
    refineDecision: refineDecision
  };
});
