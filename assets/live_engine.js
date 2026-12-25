(function (root, factory) {
  if (typeof module === 'object' && module.exports) {
    module.exports = factory();
  } else {
    root.EtfLiveEngine = factory();
  }
})(typeof self !== 'undefined' ? self : this, function () {
  'use strict';

  function roundN(v, dec) {
    if (v === null || v === undefined || !isFinite(v)) return 0;
    const f = Math.pow(10, dec);
    return Math.round((v + Number.EPSILON) * f) / f;
  }

  function parseTencentTime(rawTime) {
    const s = String(rawTime || '').trim();
    // Format examples: "20261214150000" or "2026-12-14 15:00:00"
    let m = s.match(/^(\d{4})(\d{2})(\d{2})(\d{2})(\d{2})(\d{2})$/);
    if (m) {
      return {
        date: `${m[1]}-${m[2]}-${m[3]}`,
        hh: parseInt(m[4], 10),
        mm: parseInt(m[5], 10),
        hhmm: `${m[4]}:${m[5]}`,
        full: `${m[1]}-${m[2]}-${m[3]} ${m[4]}:${m[5]}:${m[6]}`,
      };
    }
    m = s.match(/^(\d{4}-\d{2}-\d{2})[ T](\d{2}):(\d{2})/);
    if (m) {
      return {
        date: m[1],
        hh: parseInt(m[2], 10),
        mm: parseInt(m[3], 10),
        hhmm: `${m[2]}:${m[3]}`,
        full: s,
      };
    }
    return null;
  }

  function getIntradayProgress(rawTime) {
    const t = parseTencentTime(rawTime);
    if (!t) return { volScale: 1.0, isIntraday: false, tag: '实盘数据同步', hhmm: '--:--', date: null };
    const mins = t.hh * 60 + t.mm;
    let elapsed = 240;
    let isIntraday = false;
    if (mins >= 9 * 60 + 30 && mins < 11 * 60 + 30) {
      elapsed = Math.max(5, mins - (9 * 60 + 30));
      isIntraday = true;
    } else if (mins >= 11 * 60 + 30 && mins < 13 * 60) {
      elapsed = 120;
      isIntraday = true;
    } else if (mins >= 13 * 60 && mins < 15 * 60) {
      elapsed = Math.max(121, 120 + (mins - 13 * 60));
      isIntraday = true;
    }
    if (isIntraday && elapsed < 240) {
      const volScale = Math.min(6.0, 240.0 / Math.max(elapsed, 1));
      return {
        volScale,
        isIntraday: true,
        tag: `🟢 盘中实时 (${t.hhmm} · 已开盘 ${elapsed}/240分 · 量能已折算 · 盘中试算以14:55收盘确认为准)`,
        hhmm: t.hhmm,
        date: t.date,
      };
    }
    return {
      volScale: 1.0,
      isIntraday: false,
      tag: `🔵 收盘/盘后实时 (${t.date} ${t.hhmm})`,
      hhmm: t.hhmm,
      date: t.date,
    };
  }

  function emaSeriesWithSeed(vals, n, seedVal) {
    const k = 2.0 / (n + 1);
    const out = new Array(vals.length);
    for (let i = 0; i < vals.length; i++) {
      if (i === 0) {
        out[i] = (seedVal !== null && seedVal !== undefined && isFinite(seedVal))
          ? vals[i] * k + seedVal * (1.0 - k)
          : vals[i];
      } else {
        out[i] = vals[i] * k + out[i - 1] * (1.0 - k);
      }
    }
    return out;
  }

  function smaSeries(vals, n) {
    const out = new Array(vals.length);
    let run = 0;
    for (let i = 0; i < vals.length; i++) {
      run += vals[i];
      if (i >= n) run -= vals[i - n];
      const cnt = Math.min(i + 1, n);
      out[i] = run / cnt;
    }
    return out;
  }

  function adxSeries(bars, n) {
    n = n || 14;
    const N = bars.length;
    const trL = [0.0], pdmL = [0.0], ndmL = [0.0];
    for (let i = 1; i < N; i++) {
      const h = bars[i].high, l = bars[i].low, pc = bars[i - 1].close;
      const ph = bars[i - 1].high, pl = bars[i - 1].low;
      const tr = Math.max(h - l, Math.abs(h - pc), Math.abs(l - pc));
      const up = h - ph, dn = pl - l;
      trL.push(tr);
      pdmL.push(up > dn && up > 0 ? up : 0.0);
      ndmL.push(dn > up && dn > 0 ? dn : 0.0);
    }
    const atr = new Array(N).fill(0.0);
    const spdm = new Array(N).fill(0.0);
    const sndm = new Array(N).fill(0.0);
    const dx = new Array(N).fill(0.0);
    const adx = new Array(N).fill(0.0);
    const pdi = new Array(N).fill(0.0);
    const ndi = new Array(N).fill(0.0);
    if (N <= 2 * n) return { adx, pdi, ndi };

    let sTr = 0, sP = 0, sN = 0;
    for (let i = 1; i <= n; i++) { sTr += trL[i]; sP += pdmL[i]; sN += ndmL[i]; }
    atr[n] = sTr; spdm[n] = sP; sndm[n] = sN;
    for (let i = n + 1; i < N; i++) {
      atr[i] = atr[i - 1] - atr[i - 1] / n + trL[i];
      spdm[i] = spdm[i - 1] - spdm[i - 1] / n + pdmL[i];
      sndm[i] = sndm[i - 1] - sndm[i - 1] / n + ndmL[i];
      pdi[i] = atr[i] > 0 ? 100.0 * spdm[i] / atr[i] : 0.0;
      ndi[i] = atr[i] > 0 ? 100.0 * sndm[i] / atr[i] : 0.0;
      dx[i] = (pdi[i] + ndi[i]) > 0 ? 100.0 * Math.abs(pdi[i] - ndi[i]) / (pdi[i] + ndi[i]) : 0.0;
    }
    let dxSum = 0;
    for (let i = n + 1; i <= 2 * n; i++) dxSum += dx[i];
    adx[2 * n] = dxSum / n;
    for (let i = 2 * n + 1; i < N; i++) {
      adx[i] = (adx[i - 1] * (n - 1) + dx[i]) / n;
    }
    return { adx, pdi, ndi };
  }

  function rsiSeries(closes, n) {
    n = n || 14;
    const N = closes.length;
    const rsi = new Array(N).fill(50.0);
    if (N <= n) return rsi;
    const gains = [0.0], losses = [0.0];
    for (let i = 1; i < N; i++) {
      gains.push(Math.max(closes[i] - closes[i - 1], 0.0));
      losses.push(Math.max(closes[i - 1] - closes[i], 0.0));
    }
    let ag = 0, al = 0;
    for (let i = 1; i <= n; i++) { ag += gains[i]; al += losses[i]; }
    ag /= n; al /= n;
    for (let i = n + 1; i < N; i++) {
      ag = (ag * (n - 1) + gains[i]) / n;
      al = (al * (n - 1) + losses[i]) / n;
      rsi[i] = 100.0 - 100.0 / (1.0 + (al > 1e-9 ? ag / al : 100.0));
    }
    return rsi;
  }

  function computeRsrs(bars, n, m) {
    n = n || 18; m = m || 250;
    const N = bars.length;
    const betas = new Array(N).fill(1.0);
    const r2s = new Array(N).fill(0.0);
    for (let i = n - 1; i < N; i++) {
      let mx = 0, my = 0;
      for (let k = i - n + 1; k <= i; k++) { mx += bars[k].low; my += bars[k].high; }
      mx /= n; my /= n;
      let sxx = 0, syy = 0, sxy = 0;
      for (let k = i - n + 1; k <= i; k++) {
        const dx = bars[k].low - mx, dy = bars[k].high - my;
        sxx += dx * dx; syy += dy * dy; sxy += dx * dy;
      }
      if (sxx > 1e-12 && syy > 1e-12) {
        betas[i] = sxy / sxx;
        r2s[i] = (sxy * sxy) / (sxx * syy);
      }
    }
    const out = new Array(N).fill(0.0);
    for (let i = n + 20; i < N; i++) {
      const w = Math.min(m, i - n + 2);
      const start = i - w + 1;
      let mu = 0;
      for (let k = start; k <= i; k++) mu += betas[k];
      mu /= w;
      let vSum = 0;
      for (let k = start; k <= i; k++) { const df = betas[k] - mu; vSum += df * df; }
      const sd = Math.sqrt(vSum / w) || 1.0;
      out[i] = ((betas[i] - mu) / sd) * r2s[i];
    }
    return out;
  }

  function computeCmf(bars, n) {
    n = n || 20;
    const N = bars.length;
    const mfv = new Array(N), vols = new Array(N);
    for (let i = 0; i < N; i++) {
      const b = bars[i], hl = b.high - b.low;
      const mult = hl > 1e-9 ? ((b.close - b.low) - (b.high - b.close)) / hl : 0.0;
      const v = b.vol > 0 ? b.vol : 1.0;
      mfv[i] = mult * v;
      vols[i] = v;
    }
    const cmf = new Array(N).fill(0.0);
    for (let i = n - 1; i < N; i++) {
      let sm = 0, sv = 0;
      for (let k = i - n + 1; k <= i; k++) { sm += mfv[k]; sv += vols[k]; }
      cmf[i] = sv > 0 ? sm / sv : 0.0;
    }
    return cmf;
  }

  function computeBbPct(closes, n, rankW) {
    n = n || 20; rankW = rankW || 120;
    const N = closes.length;
    const bw = new Array(N).fill(0.0);
    for (let i = n - 1; i < N; i++) {
      let mu = 0;
      for (let k = i - n + 1; k <= i; k++) mu += closes[k];
      mu /= n;
      let vSum = 0;
      for (let k = i - n + 1; k <= i; k++) { const df = closes[k] - mu; vSum += df * df; }
      const sd = Math.sqrt(vSum / n);
      bw[i] = mu > 0 ? (4.0 * sd) / mu * 100.0 : 0.0;
    }
    const pct = new Array(N).fill(50.0);
    for (let i = n + 15; i < N; i++) {
      const st = Math.max(n - 1, i - rankW + 1);
      const len = i - st + 1;
      let le = 0;
      for (let k = st; k <= i; k++) if (bw[k] <= bw[i]) le++;
      pct[i] = le / len * 100.0;
    }
    return { bw, pct };
  }

  function computeTechJs(bars, seed) {
    const n = bars.length;
    const closes = bars.map(b => b.close);
    const highs = bars.map(b => b.high);
    const lows = bars.map(b => b.low);
    const amts = bars.map(b => b.amt);
    const s = seed || {};

    const e5 = emaSeriesWithSeed(closes, 5, s.ema5);
    const e10 = emaSeriesWithSeed(closes, 10, s.ema10);
    const e20 = emaSeriesWithSeed(closes, 20, s.ema20);
    const e30 = emaSeriesWithSeed(closes, 30, s.ema30);
    const e60 = emaSeriesWithSeed(closes, 60, s.ema60);
    const e120 = emaSeriesWithSeed(closes, 120, s.ema120);
    const e250 = emaSeriesWithSeed(closes, 250, s.ema250);

    const e12 = emaSeriesWithSeed(closes, 12, s.ema12);
    const e26 = emaSeriesWithSeed(closes, 26, s.ema26);
    const dif = e12.map((v, i) => v - e26[i]);
    const dea = emaSeriesWithSeed(dif, 9, s.dea);
    const mh = dif.map((d, i) => (d - dea[i]) * 2.0);

    const adxObj = adxSeries(bars, 14);
    const bbObj = computeBbPct(closes, 20, 120);

    const trs = [highs[0] - lows[0]];
    for (let i = 1; i < n; i++) {
      trs.push(Math.max(highs[i] - lows[i], Math.abs(highs[i] - closes[i - 1]), Math.abs(lows[i] - closes[i - 1])));
    }
    const atr14 = emaSeriesWithSeed(trs, 14, s.atr14);

    const kArr = new Array(n).fill(50.0);
    const dArr = new Array(n).fill(50.0);
    const jArr = new Array(n).fill(50.0);
    for (let i = 0; i < n; i++) {
      let lo9 = Infinity, hi9 = -Infinity;
      for (let k = Math.max(0, i - 8); k <= i; k++) {
        if (lows[k] < lo9) lo9 = lows[k];
        if (highs[k] > hi9) hi9 = highs[k];
      }
      const rsv = hi9 > lo9 ? (closes[i] - lo9) / (hi9 - lo9) * 100.0 : 50.0;
      kArr[i] = (2.0 / 3.0) * (i > 0 ? kArr[i - 1] : 50.0) + (1.0 / 3.0) * rsv;
      dArr[i] = (2.0 / 3.0) * (i > 0 ? dArr[i - 1] : 50.0) + (1.0 / 3.0) * kArr[i];
      jArr[i] = 3.0 * kArr[i] - 2.0 * dArr[i];
    }

    const tdUp = new Array(n).fill(0), tdDn = new Array(n).fill(0);
    for (let i = 4; i < n; i++) {
      tdUp[i] = closes[i] > closes[i - 4] ? tdUp[i - 1] + 1 : 0;
      tdDn[i] = closes[i] < closes[i - 4] ? tdDn[i - 1] + 1 : 0;
    }

    const b20 = closes.map((c, i) => e20[i] > 0 ? (c / e20[i] - 1.0) * 100.0 : 0.0);
    const b60 = closes.map((c, i) => e60[i] > 0 ? (c / e60[i] - 1.0) * 100.0 : 0.0);
    const b20Z = new Array(n).fill(0.0), b60Z = new Array(n).fill(0.0);
    for (let i = 0; i < n; i++) {
      const s2 = Math.max(0, i - 249), l2 = i - s2 + 1;
      if (l2 >= 30) {
        let mu2 = 0;
        for (let k = s2; k <= i; k++) mu2 += b20[k];
        mu2 /= l2;
        let v2 = 0;
        for (let k = s2; k <= i; k++) { const df = b20[k] - mu2; v2 += df * df; }
        const sd2 = Math.sqrt(v2 / l2);
        b20Z[i] = sd2 > 0.3 ? (b20[i] - mu2) / sd2 : 0.0;
      }
      const s6 = Math.max(0, i - 249), l6 = i - s6 + 1;
      if (l6 >= 30) {
        let mu6 = 0;
        for (let k = s6; k <= i; k++) mu6 += b60[k];
        mu6 /= l6;
        let v6 = 0;
        for (let k = s6; k <= i; k++) { const df = b60[k] - mu6; v6 += df * df; }
        const sd6 = Math.sqrt(v6 / l6);
        b60Z[i] = sd6 > 0.5 ? (b60[i] - mu6) / sd6 : 0.0;
      }
    }

    // Kaufman Efficiency Ratio ER(14) & 3-day RSRS Velocity
    const er14 = new Array(n).fill(0.5);
    for (let i = 14; i < n; i++) {
      const net = Math.abs(closes[i] - closes[i - 14]);
      let tot = 0;
      for (let k = i - 13; k <= i; k++) tot += Math.abs(closes[k] - closes[k - 1]);
      er14[i] = tot > 1e-9 ? net / tot : 0.0;
    }
    const rsrsArr = computeRsrs(bars, 18, 250);
    const rsrsVel3 = rsrsArr.map((v, i) => v - rsrsArr[Math.max(0, i - 3)]);

    return {
      ema5: e5, ema10: e10, ema20: e20, ema30: e30, ema60: e60, ema120: e120, ema250: e250,
      amt_ma5: smaSeries(amts, 5), amt_ma20: smaSeries(amts, 20),
      adx: adxObj.adx, pdi: adxObj.pdi, ndi: adxObj.ndi,
      dif, dea, macd_h: mh,
      rsi: rsiSeries(closes, 14),
      rsrs: rsrsArr, rsrs_vel3: rsrsVel3, er14,
      cmf: computeCmf(bars, 20),
      bw: bbObj.bw, bwPct: bbObj.pct,
      atr14, k: kArr, d: dArr, j: jArr,
      td_up: tdUp, td_dn: tdDn,
      b20, b60, b20_z: b20Z, b60_z: b60Z,
    };
  }

  function computeDynamicLevelsJs(bars, tech, code) {
    const dec = code === '000001.SS' ? 2 : 3;
    const rnd = v => roundN(v, dec);
    const n = bars.length;
    const c = bars[n - 1].close;
    const e20 = tech.ema20[n - 1];
    const e60 = tech.ema60[n - 1];
    const atr = Math.max(tech.atr14[n - 1], c * 0.008);
    let hi60 = -Infinity, lo60 = Infinity, hi20 = -Infinity, lo20 = Infinity;
    for (let k = Math.max(0, n - 60); k < n; k++) {
      if (bars[k].high > hi60) hi60 = bars[k].high;
      if (bars[k].low < lo60) lo60 = bars[k].low;
    }
    for (let k = Math.max(0, n - 20); k < n; k++) {
      if (bars[k].high > hi20) hi20 = bars[k].high;
      if (bars[k].low < lo20) lo20 = bars[k].low;
    }

    let dipHigh = Math.min(Math.max(e20, c * 0.90), Math.max(lo20 * 1.01, e20 - 0.35 * atr));
    if (dipHigh > c * 0.992) dipHigh = Math.min(e20, c * 0.982);
    let dipLow = Math.max(lo60 * 0.985, dipHigh - 1.5 * atr);
    if (dipLow >= dipHigh) dipLow = dipHigh - 1.2 * atr;

    let stopLoss = Math.min(dipLow - 1.2 * atr, lo60 * 0.96, code !== '512800' ? e60 * 0.94 : e60 * 0.96);
    stopLoss = Math.min(stopLoss, dipLow - 0.8 * atr);

    const holdLow = dipHigh;
    let holdHigh = Math.max(hi20 * 0.995, e20 + 1.4 * atr, c * 1.018);
    if (holdHigh <= holdLow + 0.5 * atr) holdHigh = holdLow + 1.4 * atr;

    const breakoutLow = holdHigh;
    const breakoutHigh = breakoutLow + 0.9 * atr;
    const tpLow = Math.max(hi60 * 1.015, breakoutHigh + 1.5 * atr);
    const tpHigh = tpLow + 2.5 * atr;

    return {
      stopLoss: rnd(stopLoss),
      dipLow: rnd(dipLow),
      dipHigh: rnd(dipHigh),
      holdLow: rnd(holdLow),
      holdHigh: rnd(holdHigh),
      breakoutLow: rnd(breakoutLow),
      breakoutHigh: rnd(breakoutHigh),
      tpLow: rnd(tpLow),
      tpHigh: rnd(tpHigh),
      method: '动态自适应(60日枢轴+EMA20/60+ATR14)',
    };
  }

  function lookupByDateAsc(pairs, dateStr) {
    if (!pairs || !pairs.length) return null;
    let lo = 0, hi = pairs.length - 1, ans = null;
    while (lo <= hi) {
      const mid = (lo + hi) >> 1;
      if (pairs[mid].date <= dateStr) {
        ans = pairs[mid].close;
        lo = mid + 1;
      } else {
        hi = mid - 1;
      }
    }
    return ans;
  }

  function evaluateBarDualJs(bars, tech, idx, code, macroCtx, idx300Bars, k512Map, k300Map, isLatestBar) {
    const b = bars[idx];
    const d = b.date, c = b.close, o = b.open, hi = b.high, lo = b.low;
    const e5 = tech.ema5[idx], e10 = tech.ema10[idx], e20 = tech.ema20[idx];
    const e30 = tech.ema30[idx], e60 = tech.ema60[idx], e120 = tech.ema120[idx], e250 = tech.ema250[idx];
    const adx = tech.adx[idx], pdi = tech.pdi[idx], ndi = tech.ndi[idx];
    const dif = tech.dif[idx], dea = tech.dea[idx], mh = tech.macd_h[idx];
    const mhPrev = idx > 0 ? tech.macd_h[idx - 1] : mh;
    const mhPrev2 = idx > 1 ? tech.macd_h[idx - 2] : mhPrev;
    const rsi = tech.rsi[idx];
    const rsrs = tech.rsrs[idx];
    const rv3 = tech.rsrs_vel3 ? tech.rsrs_vel3[idx] : (rsrs - tech.rsrs[Math.max(0, idx - 3)]);
    const er14 = tech.er14 ? tech.er14[idx] : 0.5;
    const rsrsPrev1 = tech.rsrs[Math.max(0, idx - 1)];
    const rsrsPrev3 = tech.rsrs[Math.max(0, idx - 3)];
    const cmf = tech.cmf[idx];
    const cmfPrev5 = tech.cmf[Math.max(0, idx - 5)];
    const bwPct = tech.bwPct[idx];
    const atr = tech.atr14[idx];
    const kdjK = tech.k[idx], kdjD = tech.d[idx], kdjJ = tech.j[idx];
    const kdjJPrev = tech.j[Math.max(0, idx - 1)];
    const tdUp = tech.td_up[idx], tdDn = tech.td_dn[idx];
    const b20 = tech.b20[idx], b60 = tech.b60[idx], b20Z = tech.b20_z[idx], b60Z = tech.b60_z[idx];

    const ma4 = [e5, e10, e20, e60];
    const maMean = (e5 + e10 + e20 + e60) / 4.0;
    let maVar = 0;
    for (let k = 0; k < 4; k++) { const df = ma4[k] - maMean; maVar += df * df; }
    const maDisp = maMean > 0 ? Math.sqrt(maVar / 4.0) / maMean * 100.0 : 5.0;

    const above7 = c > e5 && c > e10 && c > e20 && c > e30 && c > e60 && c > e120 && e5 > e20;
    const aboveYear = c > e250;
    let captainTag = '弱势整理（位于20日均线下方）';
    if (above7 && aboveYear && e20 > e60) captainTag = '强势多头（主要均线上方且站上年线）';
    else if (above7) captainTag = '短期多头（主要均线上方、年线下方）';
    else if (c > e20) captainTag = '修复整理（站上20日均线）';

    let w1Hi = -Infinity, w1Lo = Infinity, w2Hi = -Infinity, w2Lo = Infinity;
    for (let k = Math.max(0, idx - 9); k < Math.max(1, idx - 4); k++) {
      if (bars[k].high > w1Hi) w1Hi = bars[k].high;
      if (bars[k].low < w1Lo) w1Lo = bars[k].low;
    }
    for (let k = Math.max(0, idx - 4); k <= idx; k++) {
      if (bars[k].high > w2Hi) w2Hi = bars[k].high;
      if (bars[k].low < w2Lo) w2Lo = bars[k].low;
    }
    const hlUp = (w2Hi > w1Hi && w2Lo >= w1Lo);

    const volR20 = tech.amt_ma20[idx] > 0 ? b.amt / tech.amt_ma20[idx] : 1.0;
    const e20Slope5 = (e20 / tech.ema20[Math.max(0, idx - 5)] - 1.0) * 100.0;
    const ret20 = (c / bars[Math.max(0, idx - 20)].close - 1.0) * 100.0;

    let hi20 = -Infinity, hi60 = -Infinity, lo60 = Infinity, prevHi20 = -Infinity, prev3Lo = Infinity;
    for (let k = Math.max(0, idx - 19); k <= idx; k++) if (bars[k].high > hi20) hi20 = bars[k].high;
    for (let k = Math.max(0, idx - 59); k <= idx; k++) {
      if (bars[k].high > hi60) hi60 = bars[k].high;
      if (bars[k].low < lo60) lo60 = bars[k].low;
    }
    if (idx > 0) {
      for (let k = Math.max(0, idx - 20); k < idx; k++) if (bars[k].high > prevHi20) prevHi20 = bars[k].high;
      for (let k = Math.max(0, idx - 3); k < idx; k++) if (bars[k].low < prev3Lo) prev3Lo = bars[k].low;
    } else {
      prevHi20 = hi; prev3Lo = lo;
    }
    const hiPos60 = hi60 > lo60 ? (hi - lo60) / (hi60 - lo60) * 100.0 : 50.0;
    const loPos60 = hi60 > lo60 ? (lo - lo60) / (hi60 - lo60) * 100.0 : 50.0;
    const dd20Atr = atr > 0 ? (hi20 - c) / atr : 0.0;

    const rng = Math.max(hi - lo, 1e-6);
    const upperSh = (hi - Math.max(o, c)) / rng;
    const lowerSh = (Math.min(o, c) - lo) / rng;
    const dayRet = idx > 0 ? (c / bars[idx - 1].close - 1.0) * 100.0 : 0.0;
    const dayDropAtr = (idx > 0 && atr > 0) ? (bars[idx - 1].close - c) / atr : 0.0;

    let recentHiRsi = -Infinity, recentHiB20z = -Infinity, recentMaxHigh = -Infinity;
    for (let k = Math.max(0, idx - 5); k <= idx; k++) {
      if (tech.rsi[k] > recentHiRsi) recentHiRsi = tech.rsi[k];
      if (tech.b20_z[k] > recentHiB20z) recentHiB20z = tech.b20_z[k];
      if (bars[k].high > recentMaxHigh) recentMaxHigh = bars[k].high;
    }
    const recentAtHigh = recentMaxHigh >= hi60 * 0.985;

    // 4-indicator true top/bottom divergence
    let topDivCnt = 0, botDivCnt = 0;
    if (idx >= 30) {
      let recHi = -Infinity, priHi = -Infinity;
      let rRsiHi = -Infinity, pRsiHi = -Infinity, rDifHi = -Infinity, pDifHi = -Infinity;
      let rRsrsHi = -Infinity, pRsrsHi = -Infinity, rCmfHi = -Infinity, pCmfHi = -Infinity;
      let recLo = Infinity, priLo = Infinity;
      let rRsiLo = Infinity, pRsiLo = Infinity, rDifLo = Infinity, pDifLo = Infinity;
      let rRsrsLo = Infinity, pRsrsLo = Infinity, rCmfLo = Infinity, pCmfLo = Infinity;
      for (let k = idx - 7; k <= idx; k++) {
        if (bars[k].high > recHi) recHi = bars[k].high;
        if (bars[k].low < recLo) recLo = bars[k].low;
        if (tech.rsi[k] > rRsiHi) rRsiHi = tech.rsi[k];
        if (tech.rsi[k] < rRsiLo) rRsiLo = tech.rsi[k];
        if (tech.dif[k] > rDifHi) rDifHi = tech.dif[k];
        if (tech.dif[k] < rDifLo) rDifLo = tech.dif[k];
        if (tech.rsrs[k] > rRsrsHi) rRsrsHi = tech.rsrs[k];
        if (tech.rsrs[k] < rRsrsLo) rRsrsLo = tech.rsrs[k];
        if (tech.cmf[k] > rCmfHi) rCmfHi = tech.cmf[k];
        if (tech.cmf[k] < rCmfLo) rCmfLo = tech.cmf[k];
      }
      for (let k = idx - 30; k < idx - 7; k++) {
        if (bars[k].high > priHi) priHi = bars[k].high;
        if (bars[k].low < priLo) priLo = bars[k].low;
        if (tech.rsi[k] > pRsiHi) pRsiHi = tech.rsi[k];
        if (tech.rsi[k] < pRsiLo) pRsiLo = tech.rsi[k];
        if (tech.dif[k] > pDifHi) pDifHi = tech.dif[k];
        if (tech.dif[k] < pDifLo) pDifLo = tech.dif[k];
        if (tech.rsrs[k] > pRsrsHi) pRsrsHi = tech.rsrs[k];
        if (tech.rsrs[k] < pRsrsLo) pRsrsLo = tech.rsrs[k];
        if (tech.cmf[k] > pCmfHi) pCmfHi = tech.cmf[k];
        if (tech.cmf[k] < pCmfLo) pCmfLo = tech.cmf[k];
      }
      if (recHi >= priHi * 0.985 && hiPos60 >= 72) {
        if (rRsiHi < pRsiHi - 3.0) topDivCnt++;
        if (rDifHi < pDifHi * 0.92 && pDifHi > 0) topDivCnt++;
        if (rRsrsHi < pRsrsHi - 0.35) topDivCnt++;
        if (rCmfHi < pCmfHi - 0.06) topDivCnt++;
      }
      if (recLo <= priLo * 1.018 && loPos60 <= 28) {
        if (rRsiLo > pRsiLo + 3.0) botDivCnt++;
        if (rDifLo > pDifLo * 0.92 && pDifLo < 0) botDivCnt++;
        if (rRsrsLo > pRsrsLo + 0.30) botDivCnt++;
        if (rCmfLo > pCmfLo + 0.05) botDivCnt++;
      }
    }

    const d20 = bars[Math.max(0, idx - 20)].date;
    let rs20 = 0.0;
    const b300Now = lookupByDateAsc(idx300Bars, d);
    const b300Prev = lookupByDateAsc(idx300Bars, d20);
    if (b300Now && b300Prev && b300Prev > 0 && code !== '000001.SS') {
      rs20 = ret20 - (b300Now / b300Prev - 1.0) * 100.0;
    }

    const mc = macroCtx || {};
    const us10y = mc.us10y ?? 4.5, us10yMa60 = mc.us10yMa60 ?? us10y;
    const rateShockBp = (us10y - us10yMa60) * 100.0;
    const vixNow = mc.vix ?? 20.0, vix3mNow = mc.vix3m ?? vixNow * 1.08;
    const vixTerm = vix3mNow > 0 ? vixNow / vix3mNow : 0.92;
    const vixPrev10 = mc.vixPrev10 ?? vixNow, vixPrev5 = mc.vixPrev5 ?? vixNow;
    const vixCooling = (vixPrev10 >= 23.0 && vixNow < vixPrev10 * 0.88);
    const vixSpike = (vixTerm >= 1.03) || (vixPrev5 > 0 && vixNow / vixPrev5 >= 1.28 && vixNow >= 22.0);
    const zqChg20Bp = mc.zqChg20Bp ?? 0.0;
    const oil = mc.oil ?? 75.0;
    const soxRet5 = mc.soxRet5 ?? 0.0;
    const rzChg20 = mc.rzChg20 ?? 0.0;

    const b512 = k512Map[d], b300 = k300Map[d];
    let ntScore = 52.0;
    if (b512 && b300) {
      const ntAmtYi = (b512.amt + b300.amt) / 1e8;
      if (b512.close >= b512.open && b300.close >= b300.open) ntScore = 72.0;
      if (ntAmtYi >= 80 && (b512.close > b512.open || b300.close > b300.open)) ntScore = 84.0;
      else if (b512.close < b512.open && b300.close < b300.open) ntScore = 36.0;
    }
    if (isLatestBar && mc.ntBoost !== null && mc.ntBoost !== undefined) {
      ntScore = Math.max(0.0, Math.min(100.0, 0.5 * ntScore + 0.5 * mc.ntBoost));
    }

    // Bottom early warning
    const inLowerZone = (loPos60 <= 26.0) || (b20Z <= -1.25) || (b60Z <= -1.25);
    const oversoldCore = (rsi <= 35.0) || (kdjJ <= 12.0) || (tdDn >= 8) || (b20Z <= -1.65);
    const turnUp = (
      (c > e5 && dayRet > 0.4) ||
      (mh > mhPrev && mhPrev >= mhPrev2 && dayRet > 0.2) ||
      (rsrs > rsrsPrev3 + 0.35 && rsrs > -0.30 && dayRet > 0.0) ||
      (kdjJ > kdjJPrev + 10.0 && kdjJ < 42.0 && dayRet > 0.2) ||
      (lowerSh >= 0.48 && volR20 >= 1.25 && dayRet >= 0.0)
    );
    const earlyBottomSignal = (
      (inLowerZone && (botDivCnt >= 1 || oversoldCore) && turnUp) ||
      (inLowerZone && botDivCnt >= 2 && rsrs > rsrsPrev1 && dayRet >= 0.0) ||
      (inLowerZone && vixCooling && c >= e5)
    );

    // Top / crash warning
    const inUpperZone = (hiPos60 >= 78.0 && (b20Z >= 0.95 || b60Z >= 1.00 || rsi >= 67.0)) || (b20Z >= 1.80) || (b60Z >= 1.80);
    const extremeOverheat = (b20Z >= 2.25) || (b60Z >= 2.10) || (rsi >= 78.0 && b20Z >= 1.5) || (tdUp >= 9 && b20Z >= 1.35);
    const blowoffClimax = (hiPos60 >= 82.0 && volR20 >= 1.85 && (upperSh >= 0.44 || (c < o && b20Z >= 1.45 && dayRet <= -0.6)));
    const highEngulfCrack = (
      recentAtHigh && (recentHiRsi >= 68.0 || recentHiB20z >= 1.25) &&
      c < prev3Lo && c < e5 && dayDropAtr >= 1.30 && volR20 >= 1.15
    );
    const cleanGreenBreakout = (c > e5 && dayRet > 0.4 && c >= o && upperSh < 0.42);
    const momentumCrack = (!cleanGreenBreakout) && (
      (c < e5 && mh < mhPrev && dayRet < 0.0) ||
      (c < e10 && dayRet < -0.6) ||
      (rsrs < -0.10 && rsrs < rsrsPrev3 - 0.35 && dayRet <= 0.0) ||
      (kdjK < kdjD && kdjJ < kdjJPrev - 12.0 && kdjJ > 55.0 && dayRet < 0.0) ||
      (dd20Atr >= 1.75 && c < e5)
    );
    let wasBullRecently = false;
    for (let k = Math.max(0, idx - 15); k < idx; k++) {
      if (bars[k].close > tech.ema20[k]) { wasBullRecently = true; break; }
    }
    const structBreakdown = (!cleanGreenBreakout) && (
      (c < e10 && c < prev3Lo && (rsrs < 0.05 || (dif < dea) || (e5 < e10)) && (dd20Atr >= 1.9 || dayDropAtr >= 1.35)) ||
      (c < e20 && wasBullRecently && (rsrs < 0.0 || (ndi > pdi && adx >= 19.0)) && mh < mhPrev && dayRet < 0.0)
    );

    // ==================== Section 1: Trend Score ====================
    let sStruct = 0.0;
    if (above7 && aboveYear) sStruct += 36;
    else if (above7) sStruct += 28;
    else if (c > e20) sStruct += 18;
    else if (c > e10) sStruct += 10;
    if (e5 > e10 && e10 > e20) sStruct += 22;
    else if (e5 > e10) sStruct += 10;
    if (e20Slope5 > 0.6) sStruct += 16;
    else if (e20Slope5 > 0.05) sStruct += 10;
    if (dif > dea && mh > 0) sStruct += 16;
    else if (mh > mhPrev) sStruct += 10;
    if (hlUp) sStruct += 10;
    sStruct = Math.min(100.0, sStruct);

    let sLead = 14.0;
    if (rsrs >= 0.75) sLead += 34;
    else if (rsrs >= 0.30) sLead += 24;
    else if (rsrs > rsrsPrev3 + 0.20 && rsrs > -0.35) sLead += 18;
    if (cmf >= 0.08) sLead += 20;
    else if (cmf > 0.0 && cmf > cmfPrev5) sLead += 14;
    if ((bwPct <= 28.0 || maDisp <= 2.0) && (c > e20 || dayRet > 0.8 || rsrs > 0.25)) sLead += 22;
    if (earlyBottomSignal) sLead += 34;
    else if (botDivCnt >= 1 && turnUp) sLead += 18;
    if (adx >= 20 && pdi > ndi) sLead += 12;
    else if (adx < 17 && !earlyBottomSignal) sLead -= 10;
    sLead = Math.max(0.0, Math.min(100.0, sLead));

    let sLiq = 48.0;
    if (rzChg20 >= 2.0) sLiq += 14;
    else if (rzChg20 <= -4.0) sLiq -= 12;
    if (rs20 >= 2.5) sLiq += 16;
    else if (rs20 <= -4.0) sLiq -= 10;
    if (c > prevHi20 && volR20 >= 1.10) sLiq += 14;
    if (volR20 >= 1.15 && dayRet > 0.5) sLiq += 10;
    sLiq = Math.max(0.0, Math.min(100.0, 0.7 * sLiq + 0.3 * ntScore));

    let sMacro = 58.0;
    if (rateShockBp >= 45) sMacro -= 16;
    else if (rateShockBp <= -25) sMacro += 12;
    if (zqChg20Bp >= 15) sMacro -= 10;
    else if (zqChg20Bp <= -15) sMacro += 10;
    if (vixCooling) sMacro += 22;
    else if (vixSpike) sMacro -= 20;
    if (['588710', '588080', '515880', '562500', '588200', '159732', '159915', '159869'].includes(code)) {
      if (soxRet5 > 3.0) sMacro += 12;
      else if (soxRet5 < -6.0) sMacro -= 12;
    }
    sMacro = Math.max(0.0, Math.min(100.0, sMacro));

    let trendScore = Math.round(0.30 * sStruct + 0.40 * sLead + 0.15 * sLiq + 0.15 * sMacro);
    if (earlyBottomSignal) {
      trendScore = Math.max(trendScore, 61 + Math.min(11, botDivCnt * 5));
    } else if (rsrs >= 0.85 && c > e10) {
      trendScore = Math.min(100, trendScore + 10);
    }
    if ((bwPct <= 22.0 || maDisp <= 1.8) && c > e20 && volR20 >= 1.2 && rsrs > 0.2) {
      trendScore = Math.max(trendScore, 68);
    }

    // ==================== Section 2: Risk / Escape Score ====================
    let rLeadTop = 0.0;
    if (inUpperZone) {
      if (b20Z >= 2.2) rLeadTop += 34;
      else if (b20Z >= 1.5) rLeadTop += 24;
      else if (b20Z >= 0.95) rLeadTop += 14;
      if (b60Z >= 1.8) rLeadTop += 18;
      else if (b60Z >= 1.1) rLeadTop += 10;
      if (topDivCnt >= 2) rLeadTop += 36;
      else if (topDivCnt === 1) rLeadTop += 20;
      if (rsrs < -0.25) rLeadTop += 34;
      else if (rsrs < 0.05) rLeadTop += 20;
      else if (rsrs < rsrsPrev3 - 0.55) rLeadTop += 18;
      if (blowoffClimax) rLeadTop += 42;
      if (tdUp >= 9 && momentumCrack) rLeadTop += 22;
      if (kdjJ >= 95 && momentumCrack) rLeadTop += 16;
    } else if (topDivCnt >= 2 && momentumCrack) {
      rLeadTop += 36;
    }
    if (highEngulfCrack) rLeadTop = Math.max(rLeadTop, 82.0);
    rLeadTop = Math.min(100.0, rLeadTop);

    let rBreak = 0.0;
    if (c < e20 && e20Slope5 < -0.2) rBreak += 36;
    else if (c < e20) rBreak += 24;
    if (c < e10 && c < prev3Lo) rBreak += 28;
    if (dif < dea && mh < 0 && mh < mhPrev) rBreak += 24;
    if (ndi > pdi && adx >= 20) rBreak += 22;
    if (rsrs < -0.30) rBreak += 22;
    else if (rsrs < 0.0 && c < e10) rBreak += 14;
    rBreak = Math.min(100.0, rBreak);

    let rMacro = 12.0;
    if (rateShockBp >= 45) rMacro += 26;
    else if (rateShockBp >= 25) rMacro += 12;
    if (zqChg20Bp >= 15) rMacro += 12;
    if (vixSpike) rMacro += 30;
    else if (vixTerm >= 0.99 || vixNow >= 25) rMacro += 14;
    if (oil >= 95) rMacro += 14;
    else if (oil >= 88) rMacro += 8;
    if (soxRet5 <= -7.0 && code !== '512800') rMacro += 14;
    rMacro = Math.min(100.0, rMacro);

    let rCrowd = 10.0;
    if (hiPos60 >= 75 && volR20 >= 1.85) rCrowd += 45;
    if (b60Z >= 1.8 && volR20 >= 1.5) rCrowd += 25;
    if (ntScore < 42) rCrowd += 18;
    if (cmf < -0.08 && c < e10) rCrowd += 20;
    rCrowd = Math.min(100.0, rCrowd);

    let escScore = Math.round(0.45 * rLeadTop + 0.30 * rBreak + 0.15 * rMacro + 0.10 * rCrowd);

    let topWarnPulse = false;
    let earlyWarningTag = '常规跟踪';
    if (blowoffClimax && (b20Z >= 1.3 || hiPos60 >= 85)) {
      escScore = Math.max(escScore, 72); topWarnPulse = true; earlyWarningTag = '高位天量见顶预警';
    } else if (highEngulfCrack) {
      escScore = Math.max(escScore, 70); topWarnPulse = true; earlyWarningTag = '高位放量反包破位预警';
    } else if (inUpperZone && topDivCnt >= 2 && momentumCrack) {
      escScore = Math.max(escScore, 72); topWarnPulse = true; earlyWarningTag = '高位多指标顶背离预警';
    } else if (inUpperZone && (rsrs < -0.20 || (rsrs < 0.10 && c < e10)) && momentumCrack) {
      escScore = Math.max(escScore, 68); topWarnPulse = true; earlyWarningTag = '高位RSRS转弱预警';
    } else if (extremeOverheat && momentumCrack) {
      escScore = Math.max(escScore, 68); topWarnPulse = true; earlyWarningTag = '极端乖离过热折返预警';
    } else if (structBreakdown && (topDivCnt >= 1 || b60Z >= 0.5 || rsrs < -0.20 || vixSpike)) {
      if (c >= e20) {
        escScore = Math.max(escScore, 52);
        earlyWarningTag = '短线回踩警示（仍在EMA20上方）';
      } else {
        escScore = Math.max(escScore, 66); topWarnPulse = true; earlyWarningTag = '结构破位风控预警';
      }
    }

    if (cleanGreenBreakout && !blowoffClimax) {
      escScore = Math.min(escScore, 60);
      if (earlyWarningTag === '常规跟踪' && inUpperZone) {
        earlyWarningTag = '沿EMA5主升保护（暂防追高）';
      }
    }

    if (topWarnPulse || escScore >= 66) {
      trendScore = Math.min(trendScore, c > e20 ? 52 : 38);
    }
    if (earlyBottomSignal) {
      escScore = Math.min(escScore, 40);
      earlyWarningTag = botDivCnt >= 1 ? '底部背离/超跌反转前瞻预警' : '超跌企稳拐头前瞻预警';
    }

    // --- v11.0 Asset-Aware & Inflection Calibration ---
    const spProf = STRATEGY_PROFILE_MAP[code] || 'MOMENTUM_LEADER';
    const isMr = (spProf === 'CYCLICAL_MEAN_REV' || spProf === 'DIVIDEND_VALUE');
    const mhUp = (idx >= 2 && mh > mhPrev && mhPrev >= mhPrev2);

    let tAdj = trendScore;
    if (isMr) {
      let tVal = 50.0 + Math.max(-24.0, Math.min(28.0, -b20Z * 13.0));
      if (loPos60 <= 22.0) tVal += 12.0;
      else if (hiPos60 >= 85.0) tVal -= 14.0;
      if (rsrs >= 0.35) tVal += 8.0;
      else if (rsrs <= -0.45) tVal -= 8.0;
      if (rv3 >= 0.25) tVal += 7.0;
      else if (rv3 <= -0.35) tVal -= 7.0;
      if (cmf >= 0.06) tVal += 8.0;
      else if (cmf <= -0.08) tVal -= 8.0;
      if (mhUp && b20Z < 0) tVal += 8.0;
      tAdj = 0.25 * tAdj + 0.75 * Math.max(0.0, Math.min(100.0, tVal));
    } else {
      if (rv3 >= 0.30 && rsrs > -0.2) tAdj += 7.0;
      else if (rv3 <= -0.40 && hiPos60 >= 75.0) tAdj -= 10.0;
      if (er14 >= 0.45 && c >= e20) tAdj += 6.0;
      else if (er14 < 0.18 && b20Z > 0) tAdj -= 7.0;
      if (b20Z >= 2.0 && rv3 < 0) tAdj -= 14.0;
    }
    trendScore = Math.round(Math.max(0.0, Math.min(100.0, tAdj)));

    let eAdj = escScore;
    if (isMr) {
      let eVal = 28.0 + Math.max(-15.0, Math.min(42.0, b20Z * 18.0));
      if (hiPos60 >= 82.0) eVal += 12.0;
      if (cmf < -0.06) eVal += 10.0;
      if (rv3 <= -0.35) eVal += 10.0;
      if (c < e20 && hiPos60 > 40.0) eVal += 8.0;
      eAdj = 0.35 * eAdj + 0.65 * Math.max(0.0, Math.min(100.0, eVal));
    } else {
      if (b20Z >= 1.8 && (rv3 <= -0.25 || dayRet < -0.5)) eAdj += 12.0;
      if (hiPos60 >= 80.0 && cmf < -0.06 && rv3 < 0) eAdj += 10.0;
      if (loPos60 <= 18.0 && b20Z <= -1.35 && (rv3 > 0 || mhUp)) eAdj = Math.min(eAdj, 36.0);
    }
    escScore = Math.round(Math.max(0.0, Math.min(100.0, eAdj)));

    const steepBear = (c < e20 && e20 < e60 && e20Slope5 < -0.8);
    let regimeKey = 'CONSOLIDATION', regimeLabel = '筑底/蓄势过渡';
    if (escScore >= 65) {
      regimeKey = 'TOP_RED'; regimeLabel = '高风险（优先防守）';
    } else if (escScore >= 48 && inUpperZone) {
      regimeKey = 'OVERHEAT_YELLOW'; regimeLabel = '高位过热（谨慎追高）';
    } else if (trendScore >= 60 && escScore < 48 && (c >= e20 || (c > e10 && rsrs > 0.15 && !steepBear))) {
      regimeKey = 'UPTREND'; regimeLabel = '上升趋势/右侧进攻';
    } else if (earlyBottomSignal && escScore < 45) {
      regimeKey = 'CONSOLIDATION'; regimeLabel = '筑底/蓄势过渡（左侧预警）';
    } else if (adx < 19.0 && Math.abs(b20Z) < 0.75 && Math.abs(rsrs) < 0.65 && trendScore < 60 && escScore < 48) {
      regimeKey = 'RANGE_CHOP'; regimeLabel = '无趋势震荡';
    } else if (c < e20 && (ndi > pdi || rsrs < 0.0)) {
      regimeKey = 'DOWNTREND'; regimeLabel = '右侧下跌防守';
    }

    let confirmStage = '弱势防守区间 (控仓等待)';
    if (above7 && adx >= 20 && rsrs >= 0.45 && escScore < 60) confirmStage = '右侧确认 (高胜率持股)';
    else if ((c > e20 || hlUp) && rsrs >= 0.15 && escScore < 60) confirmStage = '初步右侧转强 (突破关键阻力试仓)';
    else if ((earlyBottomSignal || rsrs > rsrsPrev3 || cmf > 0.05 || bwPct <= 24) && dayRet >= -0.5 && regimeKey !== 'DOWNTREND' && regimeKey !== 'TOP_RED') confirmStage = '底部企稳信号 (高赔率左侧潜伏)';

    let tieVerdict = '';
    if (trendScore >= 55 && escScore >= 45) {
      if (topWarnPulse || rsrs < 0 || (c >= hi20 * 0.97 && cmf < 0)) {
        tieVerdict = `优先防守（${earlyWarningTag}）：警惕假突破或高位派发，仓位控制在 30% 以内`;
      } else if (cleanGreenBreakout && rsrs >= 0.4 && cmf >= 0) {
        tieVerdict = '主升保护延续：高位偏热但沿5日线干净阳线推进，持仓观望不提前猜顶，不追高加码';
      } else {
        tieVerdict = '中性分歧拉锯：等待日线收盘明确站稳或跌破 EMA20 再倾斜仓位';
      }
    } else if (earlyBottomSignal) {
      tieVerdict = '底部前瞻预警触发：超跌/底背离配合拐头，可于支撑区建 40%–50% 试探底仓，站稳 EMA20 再加至右侧';
    } else if (regimeKey === 'RANGE_CHOP') {
      tieVerdict = '无趋势震荡期：ADX<19 且振幅收窄，仅 20%–30% 网格，不做趋势追单';
    } else if (regimeKey === 'UPTREND') {
      tieVerdict = '上升趋势信号一致：沿20日均线持股，减少频繁差价交易';
    } else if (regimeKey === 'TOP_RED' || regimeKey === 'DOWNTREND') {
      tieVerdict = (c < e20 && rsrs > 0)
        ? `防守优先（${earlyWarningTag}）：已跌破20日均线，严控回撤，等放量收复EMA20且资金回流`
        : `防守优先（${earlyWarningTag}）：高风险或空头主导，严控回撤，等 RSRS 翻正与波动率收敛`;
    } else {
      tieVerdict = '左侧蓄势过渡：分批于支撑区试仓，待放量站稳突破带再加仓';
    }

    return {
      date: d, open: roundN(o, 3), close: roundN(c, 3), high: roundN(hi, 3), low: roundN(lo, 3),
      pct: roundN(dayRet, 2),
      amtYi: roundN(b.amt / 1e8, 2),
      ema5: roundN(e5, 3), ema10: roundN(e10, 3), ema20: roundN(e20, 3), ema60: roundN(e60, 3), ema120: roundN(e120, 3), ema250: roundN(e250, 3),
      adx: roundN(adx, 1), pdi: roundN(pdi, 1), ndi: roundN(ndi, 1),
      bias20: roundN(b20, 2), bias20Z: roundN(b20Z, 2), bias60Z: roundN(b60Z, 2),
      macdDif: roundN(dif, 4), macdHist: roundN(mh, 4), rsi14: roundN(rsi, 1),
      kdjK: roundN(kdjK, 1), kdjD: roundN(kdjD, 1), kdjJ: roundN(kdjJ, 1),
      tdUp, tdDn,
      topDivCount: topDivCnt, botDivCount: botDivCnt,
      atr14: roundN(atr, 3),
      rsrs: roundN(rsrs, 2), rsrsVel3: roundN(rv3, 2), er14: roundN(er14, 2),
      cmf: roundN(cmf, 2), bwPct: roundN(bwPct, 1), maDisp: roundN(maDisp, 2),
      rs20: roundN(rs20, 2), captainTag, xiao3: hlUp, confirmStage,
      volRatio20: roundN(volR20, 2), upperShadow: roundN(upperSh, 2), highPos60: roundN(hiPos60, 1), lowPos60: roundN(loPos60, 1),
      earlyBottomSignal, topWarnPulse, earlyWarningTag,
      trendScore, escapeScore: escScore,
      subScores: {
        trendStruct: roundN(sStruct, 1), trendLead: roundN(sLead, 1), trendLiq: roundN(sLiq, 1), trendMacro: roundN(sMacro, 1),
        escLeadTop: roundN(rLeadTop, 1), escBreak: roundN(rBreak, 1), escMacro: roundN(rMacro, 1), escCrowd: roundN(rCrowd, 1),
      },
      regimeKey, regimeLabel, tieVerdict,
    };
  }

  const ASSET_ROLE_MAP = {
    '512800': 'DIVIDEND_DEFENSE',
    '159611': 'DIVIDEND_DEFENSE',
    '000001.SS': 'MOMENTUM_TREND',
  };

  const STRATEGY_PROFILE_MAP = {
    '588710': 'MOMENTUM_LEADER',
    '515880': 'MOMENTUM_LEADER',
    '588080': 'MOMENTUM_LEADER',
    '562500': 'MOMENTUM_LEADER',
    '512100': 'MOMENTUM_LEADER',
    '000001.SS': 'MOMENTUM_LEADER',
    '588200': 'FAST_PULSE_EMA10',
    '159732': 'FAST_PULSE_EMA10',
    '159915': 'MID_TREND_SMOOTH',
    '159326': 'MID_TREND_SMOOTH',
    '159869': 'MID_TREND_SMOOTH',
    '512400': 'CYCLICAL_MEAN_REV',
    '159570': 'CYCLICAL_MEAN_REV',
    '512880': 'CYCLICAL_MEAN_REV',
    '512800': 'DIVIDEND_VALUE',
    '159611': 'DIVIDEND_VALUE',
  };

  const STRATEGY_PROFILE_META = {
    MOMENTUM_LEADER: { label: '动量主升分级', shortTag: '动量主升', triggerLabel: 'EMA20趋势线' },
    FAST_PULSE_EMA10: { label: '十日快脉冲', shortTag: '十日快脉', triggerLabel: 'EMA10快线' },
    MID_TREND_SMOOTH: { label: '中周期平滑趋势', shortTag: '中周平滑', triggerLabel: 'EMA60生命线' },
    CYCLICAL_MEAN_REV: { label: '周期均值回归', shortTag: '均值回归', triggerLabel: 'EMA60/乖离带' },
    DIVIDEND_VALUE: { label: '红利价值区间', shortTag: '红利价值', triggerLabel: 'EMA60价值锚' },
  };

  function getSym(code, etfCards) {
    if (code === '000001.SS') return 'sh000001';
    if (code === '510300') return 'sh510300';
    const pfx = etfCards?.[code]?.prefix || ((code.startsWith('15') || code.startsWith('16')) ? 'sz' : 'sh');
    return `${pfx}${code}`;
  }

  function computeExecutionTargetJs(ev, code, etfCards) {
    if (!ev) return {};
    const assetRole = etfCards?.[code]?.assetRole || ASSET_ROLE_MAP[code] || 'MOMENTUM_TREND';
    const strategyProfile = etfCards?.[code]?.strategyProfile || STRATEGY_PROFILE_MAP[code] || 'MOMENTUM_LEADER';
    const meta = STRATEGY_PROFILE_META[strategyProfile] || STRATEGY_PROFILE_META.MOMENTUM_LEADER;
    const dec = code === '000001.SS' ? 2 : 3;
    const c = ev.close;
    const e10 = ev.ema10 || ev.ema20;
    const e20 = ev.ema20;
    const e60 = ev.ema60;
    const e120 = ev.ema120 || e60;
    const e250 = ev.ema250 || e120;
    const b20 = ev.bias20;
    const ts = ev.trendScore;
    const es = ev.escapeScore;

    let w = 0.0;
    let reason = '';
    let trigPx = e20;

    if (strategyProfile === 'FAST_PULSE_EMA10') {
      trigPx = e10;
      if (c >= e10) {
        if (b20 >= 14.0 && es >= 72) { w = 0.70; reason = '十日快脉过热 · 止盈锁利降至70%'; }
        else if (c >= e20) { w = 1.00; reason = '站稳EMA10与EMA20 · 100%快攻满仓'; }
        else { w = 0.75; reason = '率先收复EMA10快线 · 75%先手仓'; }
      } else {
        if (c >= e60 && es < 55) { w = 0.35; reason = '跌破EMA10但守住EMA60 · 留35%观察仓'; }
        else if (b20 <= -8.0 && es < 42) { w = 0.25; reason = '深度超跌触发低险探针 · 25%试仓'; }
        else { w = 0.00; reason = '失守EMA10快线防线 · 空仓转1.8%货币'; }
      }
    } else if (strategyProfile === 'MID_TREND_SMOOTH') {
      trigPx = e60;
      if (c >= e60) {
        if (b20 >= 12.0 && es >= 68) { w = 0.60; reason = '中周期偏离过热 · 兑现利润至60%'; }
        else if (c >= e20) { w = 1.00; reason = '双均线多头共振 · 100%趋势持有'; }
        else if (es < 58) { w = 0.70; reason = '回踩EMA60生命线支撑 · 保持70%底仓'; }
        else { w = 0.40; reason = 'EMA60上方但风险偏高 · 控仓至40%'; }
      } else {
        if (c >= e20 && es < 55) {
          w = ts >= 50 ? 0.60 : 0.45;
          reason = `站上EMA20筑底修复 · ${Math.round(w * 100)}%过渡试仓`;
        } else if (c >= e120 && b20 <= -5.5 && es < 42) {
          w = 0.25; reason = '超跌靠拢半年线低险 · 25%左侧底仓';
        } else {
          w = 0.00; reason = '位于EMA60与EMA20下方 · 空仓防御';
        }
      }
    } else if (strategyProfile === 'CYCLICAL_MEAN_REV') {
      trigPx = e60;
      if (b20 >= 9.0 || (b20 >= 6.5 && es >= 65)) {
        if (c >= e60) { w = 0.45; reason = '周期脉冲正乖离过高 · 逢高减仓锁利至45%'; }
        else { w = 0.15; reason = '弱势区急涨偏离 · 降至15%轻仓'; }
      } else if (b20 <= -6.5 && es < 48) {
        w = 1.00; reason = '深度负乖离超跌黄金带 · 100%逆向低吸';
      } else if (b20 <= -3.0 && es < 54) {
        if (c >= e120) { w = 0.85; reason = '强势区负乖离回调低吸 · 85%建仓'; }
        else { w = 0.65; reason = '弱势区负乖离回调低吸 · 65%试仓'; }
      } else if (c >= e60) {
        if (b20 < 4.5) { w = 0.85; reason = '周期景气延续且乖离健康 · 85%持有'; }
        else { w = 0.60; reason = '站稳EMA60但正乖离偏宽 · 保留60%'; }
      } else if (c >= e20 && es < 58) {
        w = 0.55; reason = '收复EMA20且风险可控 · 55%波段跟踪';
      } else if (c >= e250 && es < 45) {
        w = 0.25; reason = '年线之上低险整固 · 25%观察底仓';
      } else {
        w = 0.00; reason = '周期弱势且未入低吸带 · 空仓等待赔率';
      }
    } else if (strategyProfile === 'DIVIDEND_VALUE') {
      trigPx = e60;
      if (b20 >= 6.0 || (b20 >= 4.0 && es >= 65)) {
        w = 0.45; reason = '红利短线拥挤急涨 · 逢高止盈降至45%';
      } else if (b20 <= -2.5) {
        w = 1.00; reason = '股息率支撑回调到位 · 100%加满低吸';
      } else if (c < e20 && es < 55) {
        if (c >= e60) { w = 0.90; reason = '温和回踩EMA20但守EMA60 · 90%核心底仓'; }
        else { w = 0.75; reason = '温和回踩至价值区间 · 75%高股息底仓'; }
      } else if (c >= e60) {
        if (b20 < 3.5) { w = 1.00; reason = '稳健红利多头通道 · 100%核心持有'; }
        else { w = 0.80; reason = '站稳EMA60偏强 · 80%均衡持有'; }
      } else if (c >= e250) {
        w = 0.70; reason = '年线之上防守区间 · 70%底仓控波动';
      } else {
        w = 0.50; reason = '低于年线红利区间 · 保持50%最小观察底仓';
      }
    } else {
      trigPx = e20;
      if (c >= e20) {
        if (b20 >= 14.0 && es >= 70) { w = 0.70; reason = '主升正乖离极端过热 · 锁利减仓至70%'; }
        else if (b20 >= 10.0 && es >= 62) { w = 0.85; reason = '正乖离偏热警戒 · 轻度减仓至85%'; }
        else if (c >= e60 || ts >= 60) { w = 1.00; reason = '站稳EMA20趋势主升 · 100%满仓跟随'; }
        else { w = 0.75; reason = '收复EMA20但距EMA60承压 · 75%修复进攻'; }
      } else {
        if (c >= e60 && es < 50 && ts >= 50) { w = 0.35; reason = '跌破EMA20但守EMA60支撑 · 留35%底仓'; }
        else if (b20 <= -7.5 && es < 42 && c >= e120) { w = 0.25; reason = '急跌超卖低险靠拢半年线 · 25%左侧试仓'; }
        else { w = 0.00; reason = '跌破EMA20防线 · 空仓避险转1.8%货币'; }
      }
    }

    const trig = roundN(trigPx || c, dec);
    const buf = trig > 0 ? roundN((c / trig - 1.0) * 100.0, 2) : 0.0;
    return {
      strategyProfile,
      strategyProfileLabel: meta.label,
      strategyShortTag: meta.shortTag,
      assetRole,
      execWeight: w,
      execReason: reason,
      triggerLabel: meta.triggerLabel,
      triggerPrice: trig,
      triggerBufferPct: buf,
    };
  }

  function zoneNameForPrice(px, lv) {
    if (!lv) return '--';
    if (px < lv.stopLoss) return '破位硬止损区';
    if (px <= lv.dipHigh) return '核心低吸支撑区';
    if (px < lv.breakoutLow) return '震荡持有观察区';
    if (px < lv.tpLow) return '右侧突破进攻区';
    return '筹码密集止盈区';
  }

  function parseSinaIndustryObj(raw, asOfDate) {
    if (!raw || typeof raw !== 'object') return null;
    const boards = [];
    Object.keys(raw).forEach(k => {
      const parts = String(raw[k]).split(',');
      if (parts.length < 13) return;
      const name = parts[1];
      const count = parseInt(parts[2], 10);
      const pct = parseFloat(parts[5]);
      const amtYi = roundN(parseFloat(parts[7]) / 1e8, 2);
      const lead = parts[12];
      const leadPct = roundN(parseFloat(parts[9]), 2);
      if (name && isFinite(amtYi) && isFinite(pct)) {
        boards.push({ name, count, pct: roundN(pct, 2), amtYi, lead, leadPct });
      }
    });
    if (!boards.length) return null;
    const sorted = [...boards].sort((a, b) => b.amtYi - a.amtYi);
    const upBoards = boards.filter(b => b.pct > 0).length;
    const top30 = sorted.slice(0, 30);
    const top30Up = top30.filter(b => b.pct > 0).length;
    const totalAmt = boards.reduce((acc, b) => acc + b.amtYi, 0);
    return {
      asOf: asOfDate,
      sourceName: '新浪财经49个传统行业板块',
      totalBoards: boards.length,
      upBoards,
      breadthPct: roundN(upBoards / boards.length * 100.0, 1),
      top30Up,
      top30Down: top30.length - top30Up,
      top15: sorted.slice(0, 15),
      totalBoardAmtYi: roundN(totalAmt, 1),
    };
  }

  function buildDailyConclusionsAndRulesJs(obsDate, appData, sessionPrefix) {
    const engines = appData.engines || {};
    const etfCards = appData.etfs || {};
    const boardData = appData.boardRanking || null;
    const macro = appData.macro || {};
    const fwdRates = appData.forwardRates || {};
    const nt = appData.nationalTeam || {};
    const constituentSummary = appData.constituentSummary || {};

    const dynEtfCodes = Object.keys(etfCards).filter(c => c !== '000001.SS' && engines[c]?.latest);
    const codesEtf = dynEtfCodes.length ? dynEtfCodes : ['588710', '588080', '512100', '515880', '512800', '562500'].filter(c => engines[c]?.latest);
    const allCodes = [...codesEtf, ...(engines['000001.SS']?.latest ? ['000001.SS'] : [])];
    const sortedByTrend = [...codesEtf].sort((a, b) => (engines[b].latest.trendScore || 0) - (engines[a].latest.trendScore || 0));
    const sortedByRisk = [...codesEtf].sort((a, b) => (engines[b].latest.escapeScore || 0) - (engines[a].latest.escapeScore || 0));
    const leaderC = sortedByTrend[0];
    const topRiskC = sortedByRisk[0];

    const bPct = boardData ? boardData.breadthPct : null;
    const top3Str = (boardData?.top15 || []).slice(0, 3).map(x => `${x.name}(${x.amtYi}亿/${x.pct >= 0 ? '+' : ''}${x.pct.toFixed(2)}%)`).join('、') || '--';
    let boardTone = '行业扩散数据暂缺，请参考成交额与各 ETF 双引擎评分。';
    if (bPct !== null && bPct !== undefined) {
      if (bPct >= 70.0) {
        boardTone = `全市场赚钱效应扩散强劲（${boardData.upBoards}/${boardData.totalBoards} 行业上涨，${bPct}%），资金顺风支持主线趋势持有。`;
      } else if (bPct >= 45.0) {
        boardTone = `行业呈结构性轮动分化（上涨 ${bPct}%，前30大行业红${boardData.top30Up}绿${boardData.top30Down}），宜聚焦成交前三核心主线，避免跟风后排。`;
      } else {
        boardTone = `行业扩散度偏冷（仅 ${bPct}% 上涨），按『市场阶段>资金主线>个股信号』框架应主动收紧总仓位上限。`;
      }
    }
    const boardConclusion = `${boardTone} 今日新浪49行业成交前三主线：${top3Str}。`;

    const ssL = engines['000001.SS']?.latest || {};
    const frLbl = fwdRates.regime?.label || '--';
    const ntS = nt.compositeScore ?? '--';
    const imDisc = nt.imFutures?.anchorAnnDiscount;
    const tagHdr = sessionPrefix ? `${obsDate} · ${sessionPrefix}` : `${obsDate} 实盘总评`;
    let marketSummary = `【${tagHdr}】全A日成交 ${macro.ashareTurnoverTril ?? '--'} 万亿元，两融 ${macro.marginBalTril ?? '--'} 万亿元；` +
      `上证 ${ssL.close ?? '--'} 点（${ssL.regimeLabel ?? '--'}），49行业扩散度 ${bPct ?? '--'}%。`;
    if (leaderC && topRiskC) {
      const lL = engines[leaderC].latest, rL = engines[topRiskC].latest;
      marketSummary += `${codesEtf.length}只追踪ETF中，趋势最强为 ${leaderC} ${etfCards[leaderC]?.short}（趋势${lL.trendScore}/风险${lL.escapeScore}），` +
        `风险最高为 ${topRiskC} ${etfCards[topRiskC]?.short}（趋势${rL.trendScore}/风险${rL.escapeScore}，${rL.earlyWarningTag}）。`;
    }
    marketSummary += `外部美债10Y ${macro.us10y ?? '--'}%、VIX ${macro.vix ?? '--'}（${frLbl}），国家队/宽基承接综合 ${ntS} 分` +
      (imDisc !== null && imDisc !== undefined ? `（IM年化贴水 ${imDisc}%）。` : '。');

    const etfConclusions = {};
    allCodes.forEach(c => {
      const card = etfCards[c] || {};
      const lat = engines[c]?.latest;
      if (!lat) return;
      const px = card.price ?? lat.close;
      const pctVal = card.pct ?? lat.pct ?? 0;
      let zone = zoneNameForPrice(px, card.levels);
      if (zone === '震荡持有观察区' && (lat.close ?? px) < (lat.ema20 ?? px) && (lat.execWeight ?? 1) === 0) {
        zone = 'EMA20下方弱势防守区';
      }
      const dTr = lat.deltaTrend ?? 0, dEs = lat.deltaEscape ?? 0;
      const cs = constituentSummary[c];
      const csTxt = cs ? ` 成分股${cs.above20Count}/${cs.total}只站稳20日线（${cs.resonanceLabel}）。` : '（宽基指数不单列个股，结合行业扩散与基差评估。）';
      const execPct = Math.round((lat.execWeight ?? 0) * 100);
      const trigPx = lat.triggerPrice ?? '--';
      const trigBuf = lat.triggerBufferPct ?? 0;
      etfConclusions[c] =
        `【${c} ${card.short || ''}｜${lat.strategyShortTag || '动量主升'}】现价 ${px}（${pctVal >= 0 ? '+' : ''}${Number(pctVal).toFixed(2)}%），处于「${zone}」。` +
        `趋势分 ${lat.trendScore}（较上日 ${dTr >= 0 ? '+' : ''}${dTr}）/ 风险分 ${lat.escapeScore}（较上日 ${dEs >= 0 ? '+' : ''}${dEs}），判定：${lat.regimeLabel}。` +
        `前瞻读数：RSRS ${lat.rsrs >= 0 ? '+' : ''}${lat.rsrs}、CMF ${lat.cmf >= 0 ? '+' : ''}${lat.cmf}、Bias20Z ${lat.bias20Z >= 0 ? '+' : ''}${lat.bias20Z}σ、KDJ_J ${lat.kdjJ}、TD上/下 ${lat.tdUp}/${lat.tdDn}，触发「${lat.earlyWarningTag}」。${csTxt} ` +
        `独立分级目标仓位 ${execPct}%（${lat.execReason || '--'}；关键均线 ${lat.triggerLabel || '参考位'}=${trigPx}，安全垫 ${trigBuf >= 0 ? '+' : ''}${Number(trigBuf).toFixed(2)}%）。操作纲领：${lat.tieVerdict}`;
    });

    const highBlow = codesEtf.filter(c => engines[c].latest.topWarnPulse);
    const overheatC = codesEtf.filter(c => engines[c].latest.bias20Z >= 1.6);
    const bullRide = codesEtf.filter(c => engines[c].latest.regimeKey === 'UPTREND' && engines[c].latest.close > engines[c].latest.ema5);
    const botEarly = codesEtf.filter(c => engines[c].latest.earlyBottomSignal);
    const chopC = codesEtf.filter(c => engines[c].latest.regimeKey === 'RANGE_CHOP');
    const weakRes = codesEtf.filter(c => c !== '512100' && engines[c]?.latest && (constituentSummary[c]?.above20Pct ?? 100) < 50.0 && engines[c].latest.bias20 > 0);
    const tail512 = nt.tail512100 || {};
    const ntActive = (tail512.tailSpikeMult ?? 0) >= 3.0 || (imDisc ?? 99) <= 6.0;
    const vixRisk = (macro.vixTermRatio ?? 0.9) >= 1.03 || (macro.vix ?? 0) >= 26;

    const classicRules = [
      {
        id: 'rule_climax', category: '逃顶风控', title: '高位天量避雷针 / 放量反包破位必减仓',
        rule: '60日高位区出现量比≥1.85倍+长上影线≥44%，或高位后放量跌破3日低点与EMA5，均线未死叉前直接抬升风险分至70+压降仓位。',
        basis: '2000–2026全样本验证（精准命中 588710 7·01大顶与 12·10 天量冲高回落）。',
        triggered: highBlow.length > 0, matchedCodes: highBlow,
        liveDetail: highBlow.length ? `今日触发：${highBlow.join(', ')}` : '今日暂无ETF触发天量见顶/反包脉冲。',
      },
      {
        id: 'rule_zscore', category: '前瞻归一化', title: '用 250 日滚动 Z-score 替代固定乖离率阈值',
        rule: '低波指数（上证/银行）与高波芯片（588710）天然振幅悬殊，按各自1年标准差（σ）归一化后，>1.8σ 警惕过热、<-1.3σ 盯紧超跌拐点。',
        basis: '使 000001.SS（2007/2015顶）与 588710 共用同一标尺，消除高波误报与低波漏报。',
        triggered: overheatC.length > 0, matchedCodes: overheatC,
        liveDetail: overheatC.length ? `今日 Bias20Z≥1.6σ 偏热：${overheatC.join(', ')}` : '当前各ETF均未出现极端 >1.6σ 过热。',
      },
      {
        id: 'rule_bull_hold', category: '主升纪律', title: '上升期沿 5/20 日线干净阳线推进，少做频繁差价',
        rule: '当价格站在 EMA5/EMA20 上方且日内非长上影放量出货时，启动主升保护盾（封顶风险分≤60），防止震荡洗盘被甩下主升浪。',
        basis: '一杆清手册核心纪律：上升趋势持股待涨，减少过早下车。',
        triggered: bullRide.length > 0, matchedCodes: bullRide,
        liveDetail: bullRide.length ? `今日稳居上升趋势通道：${bullRide.join(', ')}` : '今日无ETF处于纯上升通道稳态持仓区。',
      },
      {
        id: 'rule_bottom_div', category: '左侧先手', title: '底背离 + 超跌 + 拐头确认：提前布局左侧试探仓',
        rule: '60日低位区出现 RSI/MACD/RSRS/CMF 任一底背离或 KDJ_J≤12/TD下九转，一旦收复 EMA5 或 MACD 柱转升，先建 45% 底仓，站稳 EMA20 再加满右侧。',
        basis: '7标的2000–2026实测 82/82 (100%) 重大底部实现提前或5日内捕获。',
        triggered: botEarly.length > 0, matchedCodes: botEarly,
        liveDetail: botEarly.length ? `今日触发左侧底部前瞻：${botEarly.join(', ')}` : '今日暂无ETF触发底部超跌背离反转。',
      },
      {
        id: 'rule_chop_grid', category: '震荡防损', title: 'ADX<19 均线粘连震荡期：只做 20%–30% 网格',
        rule: '无趋势阶段频繁追涨杀跌是净值磨损主因；在布林挤压 BW%<22% 未放量选方向前，绝不重仓赌方向。',
        basis: '588710 2025年末/2026年9月末震荡期实证，规避反复假突破损耗。',
        triggered: chopC.length > 0, matchedCodes: chopC,
        liveDetail: chopC.length ? `今日无趋势震荡：${chopC.join(', ')}` : '当前各ETF均有明确波段方向或过渡倾向。',
      },
      {
        id: 'rule_breadth_cap', category: '大盘择时', title: '市场阶段 > 资金主线 > 交易信号：扩散度定总仓位',
        rule: '全市场行业上涨占比 <40% 或上证处于下跌防守态时，即便个别板块活跃也应压低整体总仓位上限；唯有扩散度>60%才适宜进攻。',
        basis: '三层战略-战役-战术研究框架核心第一铁律。',
        triggered: bPct !== null && bPct !== undefined && (bPct < 45.0 || bPct >= 65.0), matchedCodes: ['000001.SS'],
        liveDetail: `当前行业扩散度 ${bPct ?? '--'}%（${(bPct ?? 0) >= 65 ? '顺风高扩散' : ((bPct ?? 100) < 45 ? '逆风偏冷' : '结构分化')}）。`,
      },
      {
        id: 'rule_nt_tail', category: '资金博弈', title: '宽基尾盘15分钟放量 + IM 贴水收敛验证国家队托底',
        rule: '当 512100/510300 尾盘15分钟脉冲 ≥3倍 且 IM 远季年化贴水收敛至 ≤6% 时，大盘向下深跌概率显著收敛；反之贴水 >15% 需防系统性对冲压盘。',
        basis: '中央稳市机制下宽基平准资金与股指期货基差微观结构共振规律。',
        triggered: ntActive, matchedCodes: ['512100'],
        liveDetail: `512100 尾盘脉冲 ${tail512.tailSpikeMult ?? '--'}x · IM年化贴水 ${imDisc ?? '--'}%。`,
      },
      {
        id: 'rule_barbell', category: '资产配置', title: '高波成长靠控仓降回撤，低波红利（512800）做组合压舱锚',
        rule: '高波动赛道（科创设备/机器人/通信）用双引擎逃顶可将最大回撤从 -56%~-61% 压降至 -20%~-34%；银行红利低回撤特性适合作为哑铃组合另一端底仓。',
        basis: '全周期回测对比与哑铃配置风险平价原则。',
        triggered: (engines['512800']?.latest?.escapeScore ?? 0) < 40, matchedCodes: ['512800'],
        liveDetail: `512800 当前风险分 ${engines['512800']?.latest?.escapeScore ?? '--'}，可发挥防御压舱作用。`,
      },
      {
        id: 'rule_macro_shock', category: '宏观风控', title: '看美债相对 60 日均线斜率与 VIX 期限倒挂，不机械刻舟绝对利率',
        rule: '决定估值杀伤的是利率上行加速度（US10Y - MA60）和 VIX/VIX3M 期限结构倒挂（≥1.03），而非静态绝对利率水平。',
        basis: '修复固定5%阈值误伤2006–2007牛市，并在历次流动性危机精准报警。',
        triggered: vixRisk, matchedCodes: ['515880', '588710'],
        liveDetail: `美债10Y=${macro.us10y ?? '--'}% ｜ VIX/VIX3M=${macro.vixTermRatio ?? '--'}。`,
      },
      {
        id: 'rule_constituent', category: '微观验证', title: 'ETF 强拉但成分股过半失守 20 日线：警惕权重失真假突破',
        rule: '除全市场宽基（512100/上证）外，行业 ETF 若前五大重仓与分化股站上 EMA20 比例低于 50%，上涨持续性存疑，不盲目追高。',
        basis: '通过 27 只核心成分股内部宽度交叉验证 ETF 指数表层强弱。',
        triggered: weakRes.length > 0, matchedCodes: weakRes,
        liveDetail: weakRes.length ? `今日指数偏强但成分股共振<50%：${weakRes.join(', ')}` : '今日各行业ETF成分股内部宽度与指数方向基本一致。',
      },
    ];

    return {
      dailyConclusions: { marketSummary, boardConclusion, etfConclusions },
      classicConclusions: classicRules,
    };
  }

  function evaluateLiveTurningPointJs(bars, tech, ev, prevEv, prev2Ev, code, etfCards, existingSeries, barIdx) {
    if (!ev || !bars || !bars.length) return {};
    const idx = (barIdx !== undefined && barIdx !== null) ? barIdx : bars.length - 1;
    const strategyProfile = etfCards?.[code]?.strategyProfile || STRATEGY_PROFILE_MAP[code] || 'MOMENTUM_LEADER';
    const isMr = (strategyProfile === 'CYCLICAL_MEAN_REV' || strategyProfile === 'DIVIDEND_VALUE');
    const c = ev.close, o = ev.open, e5 = ev.ema5, e10 = ev.ema10, e20 = ev.ema20;
    const b20Z = ev.bias20Z, hiPos60 = ev.highPos60, loPos60 = ev.lowPos60 ?? 50.0;
    const rsrs = ev.rsrs, rv3 = ev.rsrsVel3 ?? 0.0, er14 = ev.er14 ?? 0.5, cmf = ev.cmf;
    const es = ev.escapeScore, dayRet = ev.pct, mh = ev.macdHist;
    const mhPrev = prevEv ? prevEv.macdHist : mh;
    const mhPrev2 = prev2Ev ? prev2Ev.macdHist : mhPrev;
    const mhUp = (mh > mhPrev && mhPrev >= mhPrev2);
    const prevC = prevEv ? prevEv.close : c;
    const prevE10 = prevEv ? prevEv.ema10 : e10;
    const prevE20 = prevEv ? prevEv.ema20 : e20;

    let recLoPos10 = 100.0, recLoB20z10 = 10.0;
    for (let k = Math.max(0, idx - 10); k <= idx; k++) {
      let wHi = -Infinity, wLo = Infinity;
      for (let m = Math.max(0, k - 59); m <= k; m++) {
        if (bars[m].high > wHi) wHi = bars[m].high;
        if (bars[m].low < wLo) wLo = bars[m].low;
      }
      const lp = wHi > wLo ? (bars[k].low - wLo) / (wHi - wLo) * 100.0 : 50.0;
      if (lp < recLoPos10) recLoPos10 = lp;
      if (tech.b20_z[k] < recLoB20z10) recLoB20z10 = tech.b20_z[k];
    }
    let minBw5 = 100.0;
    for (let k = Math.max(0, idx - 5); k <= idx; k++) {
      if (tech.bwPct[k] < minBw5) minBw5 = tech.bwPct[k];
    }
    let hi20Prev = bars[idx].high;
    if (idx > 0) {
      hi20Prev = -Infinity;
      for (let k = Math.max(0, idx - 20); k < idx; k++) {
        if (bars[k].high > hi20Prev) hi20Prev = bars[k].high;
      }
    }

    const topCond = (
      (hiPos60 >= 82.0 && b20Z >= 1.60 && (rv3 <= -0.35 || (es >= 70 && dayRet < -0.3) || (cmf < -0.05 && dayRet < 0))) ||
      (b20Z >= 2.15 && (dayRet < -0.3 || rv3 <= -0.25 || cmf < 0)) ||
      (hiPos60 >= 82.0 && b20Z >= 1.45 && ev.volRatio20 >= 1.85 && (ev.upperShadow >= 0.44 || (c < o && dayRet <= -0.6)))
    );
    let botCond = false;
    if (isMr) {
      botCond = (
        ((loPos60 <= 24.0 && b20Z <= -1.10) || b20Z <= -1.55) &&
        ((c > e5 && dayRet > 0.2) || (mhUp && dayRet > 0.0) || (rv3 >= 0.25 && dayRet >= 0.0))
      );
    } else {
      botCond = (
        (recLoPos10 <= 25.0 && recLoB20z10 <= -1.05 && c >= e10 && (prevC < prevE10 || (c >= e20 && prevC < prevE20)) && (rsrs > -0.15 || rv3 >= 0.25) && mh > mhPrev) ||
        (recLoPos10 <= 20.0 && c >= e20 && prevC < prevE20 && rsrs >= 0.10)
      );
    }
    const brkCond = (minBw5 <= 20.0 && c > hi20Prev && c > e20 && rsrs >= 0.25 && er14 >= 0.35 && dayRet >= 0.6);

    // Check cooldown against prior bars in existingSeries.turningTypes
    const serDates = existingSeries?.dates || [];
    const serTts = existingSeries?.turningTypes || [];
    const exactIdx = serDates.indexOf(ev.date);
    const lastIdxBeforeToday = exactIdx >= 0 ? exactIdx : serDates.length;
    function daysSinceType(tp) {
      for (let i = lastIdxBeforeToday - 1; i >= Math.max(0, lastIdxBeforeToday - 25); i--) {
        if (serTts[i] === tp) return lastIdxBeforeToday - i;
      }
      return 999;
    }

    let tType = '', tLabel = '', tReason = '';
    if (topCond && daysSinceType('TOP_TURN') >= 14) {
      tType = 'TOP_TURN'; tLabel = '▼ 见顶拐点';
      if (ev.volRatio20 >= 1.85 && ev.upperShadow >= 0.44) tReason = '高位天量长上影避雷针';
      else if (b20Z >= 2.15) tReason = `极端正乖离(${b20Z >= 0 ? '+' : ''}${b20Z.toFixed(2)}σ)冲顶回落`;
      else tReason = `60日高位(${Math.round(hiPos60)}%)+RSRS急落(${rv3 >= 0 ? '+' : ''}${rv3.toFixed(2)})`;
    } else if (botCond && daysSinceType('BOTTOM_TURN') >= 14) {
      tType = 'BOTTOM_TURN'; tLabel = '▲ 见底拐点';
      tReason = isMr
        ? `超跌低吸带(${b20Z >= 0 ? '+' : ''}${b20Z.toFixed(2)}σ)放量/MACD拐头`
        : `超跌后收复短均线+RSRS转强(${rv3 >= 0 ? '+' : ''}${rv3.toFixed(2)})`;
    } else if (brkCond && daysSinceType('BREAKOUT_TURN') >= 18) {
      tType = 'BREAKOUT_TURN'; tLabel = '⚡ 挤压起爆';
      tReason = `布林挤压(${Math.round(minBw5)}%分位)放量突破20日高点`;
    }

    // Recent turning point <= 5 bars
    let recentTp = null;
    if (tType) {
      recentTp = { type: tType, label: tLabel, date: ev.date, daysAgo: 0, price: ev.close, reason: tReason };
    } else {
      const serReas = existingSeries?.turningReasons || [];
      const serPx = existingSeries?.prices || [];
      for (let off = 1; off <= 4; off++) {
        const si = lastIdxBeforeToday - off;
        if (si >= 0 && serTts[si]) {
          const tt = serTts[si];
          const lbl = tt === 'TOP_TURN' ? '▼ 见顶拐点' : tt === 'BOTTOM_TURN' ? '▲ 见底拐点' : '⚡ 挤压起爆';
          recentTp = { type: tt, label: lbl, date: serDates[si], daysAgo: off, price: serPx[si], reason: serReas[si] || '' };
          break;
        }
      }
    }
    return { turningType: tType, turningLabel: tLabel, turningReason: tReason, recentTurningPoint: recentTp };
  }

  function upsertSeriesPoint(ser, ev) {
    if (!ser || !ser.dates || !ser.dates.length) return;
    const hitIdx = ser.dates.indexOf(ev.date);
    if (hitIdx >= 0) {
      ser.prices[hitIdx] = ev.close;
      if (ser.opens) ser.opens[hitIdx] = ev.open;
      ser.trends[hitIdx] = ev.trendScore;
      ser.escapes[hitIdx] = ev.escapeScore;
      ser.regimes[hitIdx] = ev.regimeKey;
      ser.rsrs[hitIdx] = ev.rsrs;
      ser.cmf[hitIdx] = ev.cmf;
      if (ser.ema20) ser.ema20[hitIdx] = ev.ema20;
      if (ser.ema60) ser.ema60[hitIdx] = ev.ema60;
      if (ser.execWeights) ser.execWeights[hitIdx] = ev.execWeight;
      if (ser.turningTypes) ser.turningTypes[hitIdx] = ev.turningType || '';
      if (ser.turningReasons) ser.turningReasons[hitIdx] = ev.turningReason || '';
      return;
    }
    const lastDt = ser.dates[ser.dates.length - 1];
    if (ev.date > lastDt) {
      ser.dates.push(ev.date);
      ser.prices.push(ev.close);
      if (ser.opens) ser.opens.push(ev.open);
      ser.trends.push(ev.trendScore);
      ser.escapes.push(ev.escapeScore);
      ser.regimes.push(ev.regimeKey);
      ser.rsrs.push(ev.rsrs);
      ser.cmf.push(ev.cmf);
      if (ser.ema20) ser.ema20.push(ev.ema20);
      if (ser.ema60) ser.ema60.push(ev.ema60);
      if (ser.execWeights) ser.execWeights.push(ev.execWeight);
      if (ser.f20) ser.f20.push(null);
      if (ser.turningTypes) ser.turningTypes.push(ev.turningType || '');
      if (ser.turningReasons) ser.turningReasons.push(ev.turningReason || '');
    } else {
      // Insert in chronological position if backfilling a date before lastDt
      let insIdx = ser.dates.findIndex(d => d > ev.date);
      if (insIdx < 0) insIdx = ser.dates.length;
      ser.dates.splice(insIdx, 0, ev.date);
      ser.prices.splice(insIdx, 0, ev.close);
      if (ser.opens) ser.opens.splice(insIdx, 0, ev.open);
      ser.trends.splice(insIdx, 0, ev.trendScore);
      ser.escapes.splice(insIdx, 0, ev.escapeScore);
      ser.regimes.splice(insIdx, 0, ev.regimeKey);
      ser.rsrs.splice(insIdx, 0, ev.rsrs);
      ser.cmf.splice(insIdx, 0, ev.cmf);
      if (ser.ema20) ser.ema20.splice(insIdx, 0, ev.ema20);
      if (ser.ema60) ser.ema60.splice(insIdx, 0, ev.ema60);
      if (ser.execWeights) ser.execWeights.splice(insIdx, 0, ev.execWeight);
      if (ser.f20) ser.f20.splice(insIdx, 0, null);
      if (ser.turningTypes) ser.turningTypes.splice(insIdx, 0, ev.turningType || '');
      if (ser.turningReasons) ser.turningReasons.splice(insIdx, 0, ev.turningReason || '');
    }
  }

  function thirdFridayIso(yy, mm) {
    // mm is 1-based
    const d1 = new Date(Date.UTC(yy, mm - 1, 1));
    const firstFri = 1 + ((5 - d1.getUTCDay() + 7) % 7);
    const thirdFri = firstFri + 14;
    return `${yy}-${String(mm).padStart(2, '0')}-${String(thirdFri).padStart(2, '0')}`;
  }

  function daysBetweenIso(a, b) {
    if (!a || !b) return 999;
    const da = new Date(`${a}T00:00:00Z`), db = new Date(`${b}T00:00:00Z`);
    if (isNaN(da.getTime()) || isNaN(db.getTime())) return 999;
    return Math.round((db.getTime() - da.getTime()) / 86400000);
  }

  function applyLiveQuotesAndBoards(appData, liveQuotesMap, sinaIndustryObj, recentKlinesMap, extraLive) {
    if (!appData) return { updatedCount: 0, klineBackfilledCount: 0, macroLiveUpdated: false, liveDate: appData?.obsDate, sessionInfo: null };
    const quotes = liveQuotesMap || {};
    const klinesIn = recentKlinesMap || {};
    const extra = extraLive || {};
    const shQ = quotes['sh000001'];
    const szQ = quotes['sz399001'];
    const refTimeRaw = (shQ && shQ.rawTime) || (quotes['sh588710'] && quotes['sh588710'].rawTime) || null;
    const sessionInfo = getIntradayProgress(refTimeRaw);
    const liveDate = (shQ && shQ.date) || (quotes['sh588710'] && quotes['sh588710'].date) || appData.obsDate;

    // 1. Live A-share total turnover
    if (shQ && szQ && shQ.turnoverYi > 0 && szQ.turnoverYi > 0) {
      appData.macro = appData.macro || {};
      appData.macro.ashareTurnoverTril = roundN((shQ.turnoverYi + szQ.turnoverYi) / 10000.0, 2);
    }

    // 1b. Live global macro context (VIX/VIX3M via VIXY/VIXM, SOXX/NVDA/MU/TSLA, USO/WTI, Margin RZRQ, IM Basis & NT score)
    appData.macro = appData.macro || {};
    appData.liveMacroCtx = appData.liveMacroCtx || {};
    if (!appData._baseLiveMacroCtx) {
      appData._baseLiveMacroCtx = JSON.parse(JSON.stringify(appData.liveMacroCtx));
    }
    const baseMc = appData._baseLiveMacroCtx;
    const mc = Object.assign({}, baseMc);
    let macroLiveUpdated = false;
    const macroUpdatedTags = [];

    // Overnight US single-name / ETF leaders (usSOXX, usNVDA, usMU, usTSLA)
    [['usSOXX', 'soxx'], ['usNVDA', 'nvda'], ['usMU', 'mu'], ['usTSLA', 'tsla']].forEach(([qKey, mKey]) => {
      const q = quotes[qKey];
      if (q && q.price > 0) {
        appData.macro[mKey] = Object.assign({}, appData.macro[mKey] || {}, { price: roundN(q.price, 2) });
      }
    });

    const usAsOf = baseMc.usAsOf || '';
    const qSoxx = quotes['usSOXX'];
    if (qSoxx && qSoxx.price > 0 && qSoxx.date && (!usAsOf || qSoxx.date > usAsOf)) {
      const sr = Array.isArray(baseMc.soxxRecent) ? baseMc.soxxRecent.slice() : [];
      if (!sr.length || sr[sr.length - 1][0] < qSoxx.date) sr.push([qSoxx.date, qSoxx.price]);
      else sr[sr.length - 1] = [qSoxx.date, qSoxx.price];
      const prior5 = sr.filter(x => x[0] < qSoxx.date && daysBetweenIso(x[0], qSoxx.date) >= 5);
      const refSoxx = prior5.length
        ? prior5[prior5.length - 1][1]
        : (sr.length >= 6 ? sr[sr.length - 6][1] : (baseMc.soxxAnchor || 0));
      if (refSoxx > 0) {
        mc.soxRet5 = roundN((qSoxx.price / refSoxx - 1.0) * 100.0, 2);
        appData.macro.soxx = Object.assign({}, appData.macro.soxx || {}, { pct5d: mc.soxRet5 });
        macroLiveUpdated = true;
        macroUpdatedTags.push(`SOXX5日${mc.soxRet5 >= 0 ? '+' : ''}${mc.soxRet5}%`);
      }
    }

    const qVixy = quotes['usVIXY'];
    const qVixm = quotes['usVIXM'];
    if (qVixy && qVixy.price > 0 && qVixy.date && baseMc.vixyAnchor > 0 && baseMc.vixAnchor > 0 && (!usAsOf || qVixy.date > usAsOf)) {
      const vixEst = Math.max(9.0, Math.min(85.0, roundN(baseMc.vixAnchor * Math.pow(qVixy.price / baseMc.vixyAnchor, 1.95), 2)));
      const vr = Array.isArray(baseMc.vixRecent) ? baseMc.vixRecent.slice() : [];
      if (!vr.length || vr[vr.length - 1][0] < qVixy.date) vr.push([qVixy.date, vixEst]);
      else vr[vr.length - 1] = [qVixy.date, vixEst];
      mc.vix = vixEst;
      const gapUsDays = usAsOf ? daysBetweenIso(usAsOf, qVixy.date) : 1;
      if (vr.length >= 6) mc.vixPrev5 = vr[vr.length - 6][1];
      if (gapUsDays > 2) {
        const winPrior = vr.filter(x => x[0] < qVixy.date && daysBetweenIso(x[0], qVixy.date) <= 15);
        mc.vixPrev10 = winPrior.length ? Math.max(...winPrior.map(x => x[1])) : (vr.length >= 11 ? vr[vr.length - 11][1] : mc.vixPrev10);
      } else if (vr.length >= 11) {
        mc.vixPrev10 = vr[vr.length - 11][1];
      } else if (vr.length >= 2) {
        mc.vixPrev10 = Math.max(...vr.slice(0, vr.length - 1).map(x => x[1]));
      }
      appData.macro.vix = vixEst;
      if (qVixm && qVixm.price > 0 && baseMc.vixmAnchor > 0 && baseMc.vix3mAnchor > 0) {
        const vix3mEst = Math.max(10.0, Math.min(75.0, roundN(baseMc.vix3mAnchor * Math.pow(qVixm.price / baseMc.vixmAnchor, 2.5), 2)));
        mc.vix3m = vix3mEst;
        appData.macro.vix3m = vix3mEst;
        appData.macro.vixTermRatio = roundN(vixEst / vix3mEst, 3);
      }
      macroLiveUpdated = true;
      macroUpdatedTags.push(`VIX≈${vixEst}`);
    }

    const qUso = quotes['usUSO'];
    if (qUso && qUso.price > 0 && qUso.date && baseMc.usoAnchor > 0 && baseMc.oilAnchor > 0 && (!usAsOf || qUso.date > usAsOf)) {
      const oilEst = roundN(baseMc.oilAnchor * (qUso.price / baseMc.usoAnchor), 2);
      mc.oil = oilEst;
      appData.macro.oilPrice = oilEst;
    }

    // Live Margin Balance (Eastmoney RPTA_RZRQ_LSHJ JSONP)
    let marginLiveAsOf = null;
    if (Array.isArray(extra.marginRows) && extra.marginRows.length >= 2) {
      const mLatest = extra.marginRows[0];
      const rzyeNow = Number(mLatest?.RZYE || 0);
      if (rzyeNow > 0) {
        const tril = roundN(rzyeNow / 1e12, 4);
        appData.macro.marginBalTril = tril;
        marginLiveAsOf = String(mLatest.DIM_DATE || '').slice(0, 10) || liveDate;
        const idx20 = Math.min(20, extra.marginRows.length - 1);
        const rzye20 = Number(extra.marginRows[idx20]?.RZYE || 0);
        if (rzye20 > 0) {
          mc.rzChg20 = roundN((rzyeNow / rzye20 - 1.0) * 100.0, 2);
          appData.macro.margin20dChgPct = mc.rzChg20;
        }
        macroLiveUpdated = true;
        macroUpdatedTags.push(`两融20日${mc.rzChg20 >= 0 ? '+' : ''}${mc.rzChg20}%`);
      }
    }

    // Live IM Basis & National Team boost decay
    let imLiveUpdated = false;
    const imObj = appData.nationalTeam?.imFutures;
    const spot1000 = quotes['sh000852']?.price || 0;
    if (imObj && imObj.anchorContract && extra.imKline && extra.imKline.close > 0 && spot1000 > 0) {
      const mmMatch = String(imObj.anchorContract).match(/IM(\d{2})(\d{2})/);
      if (mmMatch) {
        const expIso = thirdFridayIso(2000 + parseInt(mmMatch[1], 10), parseInt(mmMatch[2], 10));
        const dte = Math.max(1, daysBetweenIso(liveDate, expIso));
        const futPx = extra.imKline.close;
        const annDisc = roundN(((spot1000 - futPx) / spot1000) * (365.0 / dte) * 100.0, 2);
        imObj.anchorAnnDiscount = annDisc;
        imObj.spot = roundN(spot1000, 2);
        imLiveUpdated = true;
        macroLiveUpdated = true;
        macroUpdatedTags.push(`IM贴水${annDisc}%`);
      }
    }
    // Recompute ntBoost cleanly so stale T-3 share outflow penalties don't persist indefinitely
    if (imLiveUpdated || (baseMc.shareStatDate512 && daysBetweenIso(baseMc.shareStatDate512, liveDate) > 4)) {
      let ntB = Number(baseMc.ntBaseScore ?? 55.0);
      const t512 = appData.nationalTeam?.tail512100;
      const t510 = appData.nationalTeam?.tail510300;
      const tailFresh = t512 && t510 && t512.date === liveDate;
      if (tailFresh) {
        if ((t512.tail15mYi || 0) + (t510.tail15mYi || 0) >= 25.0 || (t512.tailSpikeMult || 0) >= 6.0) ntB = 82.0;
        else if ((t512.tail15mYi || 0) + (t510.tail15mYi || 0) >= 8.0 || (t512.tailSpikeMult || 0) >= 3.0) ntB = 70.0;
      }
      const curImDisc = imObj?.anchorAnnDiscount;
      if (curImDisc !== null && curImDisc !== undefined) {
        if (curImDisc <= 6.0) ntB += 10.0;
        else if (curImDisc >= 15.0) ntB -= 18.0;
      }
      if (baseMc.shareStatDate512 && daysBetweenIso(baseMc.shareStatDate512, liveDate) <= 4 && baseMc.shareFlow512Yi !== null && baseMc.shareFlow512Yi !== undefined) {
        if (baseMc.shareFlow512Yi >= 1.0) ntB += 8.0;
        else if (baseMc.shareFlow512Yi <= -5.0) ntB -= 15.0;
      }
      ntB = Math.max(0.0, Math.min(100.0, ntB));
      mc.ntBoost = roundN(ntB, 2);
      if (appData.nationalTeam) appData.nationalTeam.compositeScore = roundN(ntB, 1);
    }
    appData.liveMacroCtx = mc;

    // 2. Live Sina 49-industry board ranking & breadth
    if (sinaIndustryObj) {
      const parsedBoard = parseSinaIndustryObj(sinaIndustryObj, liveDate);
      if (parsedBoard) {
        if (appData.boardRanking?.upStocks !== undefined && liveDate === appData.boardRanking.asOf) {
          parsedBoard.upStocks = appData.boardRanking.upStocks;
          parsedBoard.downStocks = appData.boardRanking.downStocks;
        }
        appData.boardRanking = parsedBoard;
      }
    }

    // 3. Recompute constituent stocks live (exact K-line backfill when available, else EMA20/ret5d step) + resonance summary
    let updatedCount = 0;
    const stockKMap = extra.stockKlinesMap || {};
    const stocks = appData.stocks || [];
    stocks.forEach(st => {
      const sym = `${st.prefix}${st.code}`;
      const q = quotes[sym];
      if (!q || !(q.price > 0)) return;
      if (st._baseEma20 === undefined) {
        st._baseEma20 = st.ema20;
        st._baseTechAsOf = st.techAsOf || appData.obsDate;
      }
      st.price = roundN(q.price, 2);
      st.pct = roundN(q.pct, 2);
      if (q.turnoverYi > 0) st.turnoverYi = roundN(q.turnoverYi, 2);
      if (st.high52) st.dd52 = roundN((q.price / st.high52 - 1.0) * 100.0, 1);

      const stkBars = stockKMap[sym];
      if (Array.isArray(stkBars) && stkBars.length >= 15) {
        const byD = new Map();
        stkBars.forEach(r => { if (r && r[0] && r[4] > 0) byD.set(r[0], r[4]); });
        if (q.date) byD.set(q.date, q.price);
        const datesS = Array.from(byD.keys()).sort();
        const closes = datesS.map(dt => byD.get(dt));
        const e20Arr = emaSeriesWithSeed(closes, 20, null);
        const e20 = e20Arr[e20Arr.length - 1];
        const cNow = closes[closes.length - 1];
        st.ema20 = roundN(e20, 2);
        st.ret5d = closes.length >= 6 ? roundN((cNow / closes[closes.length - 6] - 1.0) * 100.0, 2) : 0.0;
        st.ret20d = closes.length >= 21 ? roundN((cNow / closes[closes.length - 21] - 1.0) * 100.0, 2) : st.ret20d;
        st.techAsOf = datesS[datesS.length - 1];
      } else if (liveDate === st._baseTechAsOf && st.prevEma20 > 0) {
        st.ema20 = roundN((q.price * 2.0 + st.prevEma20 * 19.0) / 21.0, 2);
        if (st.close5Ago > 0) st.ret5d = roundN((q.price / st.close5Ago - 1.0) * 100.0, 2);
      } else if (liveDate > st._baseTechAsOf && st._baseEma20 > 0) {
        st.ema20 = roundN((q.price * 2.0 + st._baseEma20 * 19.0) / 21.0, 2);
        if (st.close4Ago > 0) st.ret5d = roundN((q.price / st.close4Ago - 1.0) * 100.0, 2);
      }

      if (st.ema20 > 0) {
        st.bias20 = roundN((q.price / st.ema20 - 1.0) * 100.0, 2);
        st.aboveEma20 = q.price >= st.ema20;
        const r5 = st.ret5d ?? 0;
        if (st.aboveEma20 && r5 >= 3.0) st.trendTag = '强势领涨';
        else if (st.aboveEma20) st.trendTag = '多头稳步';
        else if (st.bias20 >= -3.0) st.trendTag = '震荡整理';
        else st.trendTag = '空头弱势';
      }
      updatedCount++;
    });

    const etfStockCodes = [...new Set(stocks.map(s => s.etf))];
    etfStockCodes.forEach(code => {
      const items = stocks.filter(s => s.etf === code);
      if (!items.length) return;
      const total = items.length;
      const upCount = items.filter(s => s.pct !== null && s.pct > 0).length;
      const abItems = items.filter(s => s.aboveEma20 !== null && s.aboveEma20 !== undefined);
      const above20Count = abItems.filter(s => s.aboveEma20).length;
      const above20Pct = abItems.length ? roundN(above20Count / abItems.length * 100.0, 1) : 0.0;
      const r5 = items.filter(s => s.ret5d !== null && s.ret5d !== undefined).map(s => s.ret5d);
      const avgRet5d = r5.length ? roundN(r5.reduce((a, b) => a + b, 0) / r5.length, 2) : 0.0;
      const resonanceLabel = above20Pct >= 70.0 ? '成分股强共振' : above20Pct >= 40.0 ? '权重结构分化' : '成分股普遍走弱';
      appData.constituentSummary[code] = { total, upCount, above20Count, above20Pct, avgRet5d, resonanceLabel };
    });

    // 4. Backfill recent split-adjusted K-lines (repair stale intraday tail / missed days) + stitch live OHLCV
    const liveOhlcv = appData.liveOhlcv || {};
    const liveSeeds = appData.liveSeeds || {};
    const barsMap = {};
    const dirtyFromMap = {};
    let klineBackfilledCount = 0;
    const etfAllCodes = Object.keys(appData.etfs || {}).filter(c => c !== '000001.SS');
    const allTrack = [...new Set([...etfAllCodes, '510300', '000001.SS'])];
    allTrack.forEach(code => {
      const rawArr = liveOhlcv[code];
      if (!rawArr || !rawArr.length) return;
      const byDate = new Map();
      rawArr.forEach(r => {
        if (r && r[0] && r[4] > 0) byDate.set(r[0], [r[0], r[1], r[2], r[3], r[4], r[5], r[6]]);
      });

      const oldLastDt = rawArr[rawArr.length - 1][0];
      let earliestDirty = oldLastDt;
      const extK = klinesIn[code];
      if (Array.isArray(extK) && extK.length >= 2) {
        const firstNewDt = extK[0][0];
        if (firstNewDt && firstNewDt < earliestDirty) earliestDirty = firstNewDt;
        extK.forEach(r => {
          if (r && r[0] && r[4] > 0) {
            const prev = byDate.get(r[0]);
            // Prefer historical seed amt when Tencent qfqday amt differs slightly only if date already existed AND not the stale tail
            const useAmt = (prev && r[0] < oldLastDt && prev[6] > 0 && Math.abs(prev[4] - r[4]) / r[4] < 0.002) ? prev[6] : r[6];
            byDate.set(r[0], [r[0], r[1], r[2], r[3], r[4], r[5], useAmt]);
          }
        });
        klineBackfilledCount++;
      }

      const sym = getSym(code, appData.etfs);
      const q = quotes[sym];
      const isIdx = (code === '000001.SS');
      if (q && q.price > 0 && q.date) {
        const px = q.price;
        const o = q.open > 0 ? q.open : px;
        const hi = Math.max(q.high > 0 ? q.high : px, px, o);
        const lo = Math.min(q.low > 0 ? q.low : px, px, o);
        const scale = sessionInfo.volScale;
        const vol = (q.vol || 0) * scale;
        const amtYi = (q.turnoverYi || 0) * scale;
        const amt = amtYi > 0 ? amtYi * 1e8 : (isIdx ? vol * px : vol * 100.0 * px);
        if (q.date < earliestDirty) earliestDirty = q.date;
        byDate.set(q.date, [q.date, o, hi, lo, px, vol, amt]);
        updatedCount++;
      }

      const sortedRows = Array.from(byDate.keys()).sort().map(dt => byDate.get(dt));
      liveOhlcv[code] = sortedRows;
      dirtyFromMap[code] = earliestDirty;
      barsMap[code] = sortedRows.map(r => ({ date: r[0], open: r[1], high: r[2], low: r[3], close: r[4], vol: r[5], amt: r[6] }));
    });

    const idx300Bars = barsMap['510300'] || [];
    const k512Map = {};
    (barsMap['512100'] || []).forEach(b => { k512Map[b.date] = b; });
    const k300Map = {};
    idx300Bars.forEach(b => { k300Map[b.date] = b; });

    const targetCodes = [...new Set([...etfAllCodes, '000001.SS'])];
    const macroCtx = appData.liveMacroCtx || {};
    targetCodes.forEach(code => {
      const bars = barsMap[code];
      if (!bars || bars.length < 60 || !appData.engines?.[code]) return;
      const tech = computeTechJs(bars, liveSeeds[code]);
      const n = bars.length;
      const dirtyDt = dirtyFromMap[code] || liveDate;
      let dirtyIdx = bars.findIndex(b => b.date >= dirtyDt);
      if (dirtyIdx < 0) dirtyIdx = n - 1;
      const startIdx = Math.max(2, Math.min(n - 3, dirtyIdx));

      let evPrev2 = startIdx >= 2 ? evaluateBarDualJs(bars, tech, startIdx - 2, code, macroCtx, idx300Bars, k512Map, k300Map, false) : null;
      let evPrev = evaluateBarDualJs(bars, tech, startIdx - 1, code, macroCtx, idx300Bars, k512Map, k300Map, false);
      Object.assign(evPrev, computeExecutionTargetJs(evPrev, code, appData.etfs));

      let evLatest = evPrev;
      const ser = appData.engines[code].series;
      for (let bi = startIdx; bi < n; bi++) {
        const isLast = (bi === n - 1);
        const evCur = evaluateBarDualJs(bars, tech, bi, code, macroCtx, idx300Bars, k512Map, k300Map, isLast);
        Object.assign(evCur, computeExecutionTargetJs(evCur, code, appData.etfs));
        Object.assign(evCur, evaluateLiveTurningPointJs(bars, tech, evCur, evPrev, evPrev2, code, appData.etfs, ser, bi));
        evCur.deltaTrend = evCur.trendScore - evPrev.trendScore;
        evCur.deltaEscape = evCur.escapeScore - evPrev.escapeScore;
        evCur.deltaRsrs = roundN(evCur.rsrs - evPrev.rsrs, 2);
        upsertSeriesPoint(ser, evCur);
        evPrev2 = evPrev;
        evPrev = evCur;
        evLatest = evCur;
      }

      // Update card + dynamic levels + latest signal
      const card = appData.etfs[code];
      const sym = getSym(code, appData.etfs);
      const q = quotes[sym];
      const newLevels = computeDynamicLevelsJs(bars, tech, code);
      if (card) {
        card.price = q && q.price > 0 ? roundN(q.price, code === '000001.SS' ? 2 : 3) : evLatest.close;
        card.pct = q && isFinite(q.pct) ? roundN(q.pct, 2) : evLatest.pct;
        if (q && q.turnoverYi > 0) card.turnoverYi = roundN(q.turnoverYi, 2);
        card.levels = newLevels;
        card.latestSignal = evLatest;
      }
      appData.engines[code].latest = evLatest;

      // Update latest real-time coordinate in examples
      const exArr = appData.examples?.[code];
      if (exArr && exArr.length) {
        const lastEx = exArr[exArr.length - 1];
        if (lastEx.tag === '最新实盘坐标') {
          Object.assign(lastEx, {
            date: evLatest.date, close: evLatest.close, rsrs: evLatest.rsrs, cmf: evLatest.cmf,
            trendScore: evLatest.trendScore, escapeScore: evLatest.escapeScore,
            regimeLabel: evLatest.regimeLabel, note: `${evLatest.earlyWarningTag} · ${evLatest.tieVerdict}`,
          });
        }
      }
    });

    // Refresh turningRadar & ablationAudit.universeMatrix recentTurningPoint once after all targets update
    const radar = [];
    targetCodes.forEach(code => {
      const lat = appData.engines[code]?.latest;
      if (lat?.recentTurningPoint) {
        radar.push({
          code,
          short: appData.etfs[code]?.short || code,
          price: appData.etfs[code]?.price,
          pct: appData.etfs[code]?.pct,
          execWeightPct: Math.round((lat.execWeight ?? 0) * 100),
          ...lat.recentTurningPoint,
        });
      }
    });
    radar.sort((a, b) => (a.daysAgo - b.daysAgo) || a.code.localeCompare(b.code));
    appData.turningRadar = radar;
    if (Array.isArray(appData.ablationAudit?.universeMatrix)) {
      appData.ablationAudit.universeMatrix.forEach(u => {
        const lat = appData.engines[u.code]?.latest;
        if (lat) {
          u.execWeightPct = Math.round((lat.execWeight ?? 0) * 100);
          u.recentTurningPoint = lat.recentTurningPoint || null;
        }
      });
    }

    // 5. Recompute daily conclusions, classic rule matches & live conclusion log entry
    appData.obsDate = liveDate;
    const parsedTime = parseTencentTime(refTimeRaw);
    appData.updatedAt = parsedTime ? `${parsedTime.full}+08:00 (浏览器实盘重算)` : appData.updatedAt;
    appData.sessionTag = sessionInfo.tag;

    const { dailyConclusions, classicConclusions } = buildDailyConclusionsAndRulesJs(appData.obsDate, appData, sessionInfo.tag);
    appData.dailyConclusions = dailyConclusions;
    appData.classicConclusions = classicConclusions;

    if (Array.isArray(appData.conclusionLog)) {
      const cAll = etfAllCodes.filter(c => appData.engines[c]?.latest);
      const leaderC = cAll.slice().sort((a, b) => appData.engines[b].latest.trendScore - appData.engines[a].latest.trendScore)[0];
      const riskC = cAll.slice().sort((a, b) => appData.engines[b].latest.escapeScore - appData.engines[a].latest.escapeScore)[0];
      const liveEntry = {
        date: appData.obsDate,
        marketSummary: dailyConclusions.marketSummary,
        ashareTurnoverTril: appData.macro.ashareTurnoverTril,
        breadthPct: appData.boardRanking?.breadthPct ?? null,
        leaderCode: leaderC,
        topRiskCode: riskC,
        etfSnapshots: Object.fromEntries(cAll.map(c => [c, {
          price: appData.etfs[c].price, pct: appData.etfs[c].pct,
          trend: appData.engines[c].latest.trendScore, escape: appData.engines[c].latest.escapeScore,
          regime: appData.engines[c].latest.regimeLabel, tag: appData.engines[c].latest.earlyWarningTag,
        }])),
      };
      if (appData.conclusionLog.length && appData.conclusionLog[0].date === appData.obsDate) {
        appData.conclusionLog[0] = liveEntry;
      } else {
        appData.conclusionLog.unshift(liveEntry);
      }
    }

    // Refresh live portfolio todayWeights for both Core-6 & All-15 universes
    function computeTodayWeightsFor(codesSub) {
      const activeC = codesSub.filter(c => appData.engines[c]?.latest);
      if (!activeC.length) return null;
      const baseNow = 1.0 / activeC.length;
      const twItems = {};
      let sumCash = 0;
      activeC.forEach(c => {
        const lat = appData.engines[c].latest;
        const ew = lat.execWeight ?? 0.0;
        const w = baseNow * ew;
        sumCash += w;
        twItems[c] = {
          short: appData.etfs[c]?.short || c,
          profileShortTag: lat.strategyShortTag || '',
          targetPct: roundN(w * 100.0, 1),
          execWeightPct: Math.round(ew * 100),
        };
      });
      return {
        todayWeights: {
          items: twItems,
          cashPct: roundN(Math.max(0, 1.0 - sumCash) * 100.0, 1),
        },
      };
    }

    if (appData.portfolioBacktest) {
      const c6Res = computeTodayWeightsFor(['588710', '588080', '512100', '515880', '512800', '562500']);
      if (c6Res) {
        appData.portfolioBacktest.todayWeights = c6Res.todayWeights;
        if (appData.portfolioBacktest.universes?.core6) {
          appData.portfolioBacktest.universes.core6.todayWeights = c6Res.todayWeights;
        }
      }
      if (appData.portfolioBacktest.universes?.all15) {
        const a15Res = computeTodayWeightsFor(etfAllCodes);
        if (a15Res) {
          appData.portfolioBacktest.universes.all15.todayWeights = a15Res.todayWeights;
        }
      }
    }

    // 6. Sync Tab ③ fieldStatus dates & summary values with browser live refresh
    appData.fieldStatus = appData.fieldStatus || {};
    const liveTimeTag = `${liveDate}${sessionInfo?.hhmm && sessionInfo.hhmm !== '--:--' ? ' ' + sessionInfo.hhmm : ''}`;
    if (Object.keys(quotes).length > 0) {
      appData.fieldStatus['实盘行情快照（15只ETF+上证+核心成分股）'] = `正常 · 成功更新 ${Object.keys(quotes).length} 只去重标的 (浏览器腾讯实时 @ ${liveTimeTag})`;
    }
    if (appData.macro?.ashareTurnoverTril !== undefined) {
      appData.fieldStatus['沪深两市总成交额'] = `正常 · ${appData.macro.ashareTurnoverTril} 万亿元 (${liveTimeTag})`;
    }
    if (appData.boardRanking && sinaIndustryObj) {
      appData.fieldStatus['全市场行业成交金额榜与扩散率'] = `正常 · ${appData.boardRanking.totalBoards}个行业，扩散度 ${appData.boardRanking.breadthPct}% (${liveTimeTag})`;
    }
    appData.fieldStatus['浏览器近35日复权日K回补'] = klineBackfilledCount > 0
      ? `正常 · 已回补 ${klineBackfilledCount}/${allTrack.length} 路复权日线 (${liveDate})`
      : '降级 · 仅使用实时单点快照（未获取到日K回补）';
    if (marginLiveAsOf) {
      appData.fieldStatus['沪深两市融资融券余额'] = `正常 · ${roundN(appData.macro.marginBalTril, 2)} 万亿元 (浏览器东财实时 @ ${marginLiveAsOf})`;
    }
    if (imLiveUpdated && imObj) {
      appData.fieldStatus['中金所IM期指年化贴水'] = `正常 · ${imObj.anchorContract} 年化贴水 ${imObj.anchorAnnDiscount}% (浏览器实时 @ ${liveDate})`;
    }
    if (macroUpdatedTags.length) {
      appData.fieldStatus['美股隔夜/VIX联动(浏览器实时)'] = `正常 · ${macroUpdatedTags.join(' · ')} (${liveDate})`;
    }

    return { updatedCount, klineBackfilledCount, macroLiveUpdated, liveDate: appData.obsDate, sessionInfo };
  }

  return {
    parseTencentTime,
    getIntradayProgress,
    computeTechJs,
    computeDynamicLevelsJs,
    evaluateBarDualJs,
    computeExecutionTargetJs,
    evaluateLiveTurningPointJs,
    parseSinaIndustryObj,
    buildDailyConclusionsAndRulesJs,
    applyLiveQuotesAndBoards,
  };
});
