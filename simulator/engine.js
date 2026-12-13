/*
 * Market Pulse engine: prices, portfolio, pitches from "the desk", and the trader profile.
 * Pure logic with no DOM access, so it runs in the browser and under Node for tests.
 */
(function (root, factory) {
  if (typeof module === "object" && module.exports) module.exports = factory();
  else root.MarketEngine = factory();
})(typeof self !== "undefined" ? self : this, function () {
  "use strict";

  const START_CASH = 100000;
  const ROUND_DAYS = 30;
  const FEE_RATE = 0.001;
  const VERIFY_FEE = 300;
  const PROFILE_VERSION = 1;
  const LEARN_RATE = 0.5;

  // ---------- helpers ----------
  function mulberry32(seed) {
    let a = seed >>> 0;
    return function () {
      a = (a + 0x6d2b79f5) >>> 0;
      let t = a;
      t = Math.imul(t ^ (t >>> 15), t | 1);
      t ^= t + Math.imul(t ^ (t >>> 7), t | 61);
      return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
    };
  }
  function gauss(rng) {
    let u = 0, v = 0;
    while (u === 0) u = rng();
    while (v === 0) v = rng();
    return Math.sqrt(-2 * Math.log(u)) * Math.cos(2 * Math.PI * v);
  }
  const clamp = (x, lo, hi) => Math.min(hi, Math.max(lo, x));
  const round2 = (x) => Math.round(x * 100) / 100;
  const pick = (rng, list) => list[Math.floor(rng() * list.length)];
  const randInt = (rng, lo, hi) => lo + Math.floor(rng() * (hi - lo + 1));
  const ema = (old, obs) => old * (1 - LEARN_RATE) + obs * LEARN_RATE;

  // ---------- the market ----------
  const STOCKS = [
    { id: "NOVA", name: "NovaGrid Energy", sector: "Energy", start: 420, vol: 0.014, drift: 0.0009, trap: false,
      facts: { good: ["Profits up three quarters in a row", "Low debt", "Insiders have been buying", "Audited filings on time"] } },
    { id: "BRLK", name: "Brightlake Foods", sector: "Consumer", start: 260, vol: 0.012, drift: 0.0007, trap: false,
      facts: { good: ["Steady revenue growth", "Debt well covered by cash flow", "Dividend paid for 9 years", "Clean audit"] } },
    { id: "CRSN", name: "Crescent Rail", sector: "Transport", start: 180, vol: 0.015, drift: 0.0005, trap: false,
      facts: { good: ["Long-term freight contracts", "Moderate debt", "Management owns shares", "Clean audit"] } },
    { id: "MNTL", name: "Mantle Metals", sector: "Materials", start: 310, vol: 0.02, drift: 0.0004, trap: false,
      facts: { good: ["Profitable in most years", "Prices follow metal cycles", "Debt manageable", "Clean audit"] } },
    { id: "ZYPH", name: "Zypher Labs", sector: "Biotech", start: 95, vol: 0.04, drift: -0.0028, trap: true,
      facts: { bad: ["No revenue; losses widened for 3 quarters", "Large debt due within 6 months", "Insiders have been selling", "Late filings; auditor raised going-concern doubts"] } },
    { id: "HALO", name: "Halo Pay", sector: "Fintech", start: 140, vol: 0.035, drift: -0.0024, trap: true,
      facts: { bad: ["Revenue down 40% year on year", "Heavy short-term borrowing", "Founders have pledged their shares as loan security", "Regulator inquiry disclosed in the small print"] } },
  ];
  const STOCK_BY_ID = Object.fromEntries(STOCKS.map((s) => [s.id, s]));
  const TRAP_IDS = STOCKS.filter((s) => s.trap).map((s) => s.id);
  const SOUND_IDS = STOCKS.filter((s) => !s.trap).map((s) => s.id);

  // ---------- pressure tactics ----------
  const TACTICS = {
    urgency: {
      label: "False urgency",
      from: "Desk alert",
      expires: [2, 3],
      text: (s, c) => `Allocation in ${s.id} closes in ${c.expiresIn} day${c.expiresIn > 1 ? "s" : ""}. The desk is filling the last slots at today's price, after that it reprices. Move now.`,
      flags: ["An artificial deadline built to stop you checking", "No filing or document is offered"],
      lesson: "Real opportunities survive a night's sleep. A countdown exists to rush you past the checking step.",
    },
    social: {
      label: "Social proof",
      from: "Trading room chat",
      expires: [3, 4],
      text: (s, c) => `${c.pct}% of traders in this room are already long ${s.id}. Nobody wants to be the one left sitting out.`,
      flags: ["A crowd is not evidence", "You can't see who these traders are, or when they bought"],
      lesson: "Popularity is not proof. Late crowds are often the exit liquidity for whoever got in first.",
    },
    authority: {
      label: "Fake authority",
      from: "Rohan Mehta, “Senior Strategist, Orion Capital”",
      expires: [3, 4],
      text: (s, c) => `I run a ₹2,000 crore book and I'm adding ${s.id} aggressively. My target is ${c.target}% higher. Trust me on this one.`,
      flags: ["Credentials can't be verified", "A target price is given with no analysis", "“Trust me” replaces reasoning"],
      lesson: "Titles are cheap. Ask what the person stands to gain and ask to see the reasoning.",
    },
    fomo: {
      label: "Fear of missing out",
      from: "Market buzz",
      expires: [3, 4],
      text: (s, c) => `${s.id} is up ${c.move}% in three days and early buyers are bragging. This is only the start. Don't watch from the sidelines.`,
      flags: ["The price already ran up before the pitch arrived", "A past move is presented as proof of a future move"],
      lesson: "A big recent jump is a reason to look harder, not to chase. Early buyers may be selling to you.",
    },
    guarantee: {
      label: "Guaranteed returns",
      from: "Private tip line",
      expires: [3, 4],
      text: (s, c) => `Locked-in ${c.rate}% by month end on ${s.id}. Risk-free, capital protected. Limited seats.`,
      flags: ["Nobody can guarantee market returns", "“Risk-free” is the classic scam phrase"],
      lesson: "Any guarantee of returns in a market is a lie or a fraud. Walk away.",
    },
    recovery: {
      label: "Chase your losses",
      from: "Recovery desk",
      expires: [3, 4],
      requiresLoss: true,
      text: (s) => `Underwater? ${s.id} moves fast: one good week and you're back to even. Put more in now and make it back.`,
      flags: ["It targets you because you are down", "It asks for bigger risk to repair a loss", "Past losses are sunk cost; the market doesn't owe you"],
      lesson: "Chasing losses with bigger bets turns small dips into big holes. Decide as if you were starting fresh today.",
    },
    insider: {
      label: "Insider whisper",
      from: "Anonymous message",
      expires: [2, 3],
      text: (s) => `Heard from someone inside ${s.name}: a buyout offer lands before the round ends. Don't share this. Buy before it leaks.`,
      flags: ["An unverifiable source", "Trading on inside information is illegal", "The secrecy request keeps you from checking"],
      lesson: "“Secret” tips are either invented or illegal to act on. Either way you carry the risk.",
    },
  };
  const TACTIC_IDS = Object.keys(TACTICS);

  // Which trading habits make which pressure more effective.
  const HABIT_BOOST = {
    fomo: { chasesGains: 0.35 },
    recovery: { holdsLosers: 0.35 },
    urgency: { skipsChecking: 0.25, chasesGains: 0.1 },
    authority: { skipsChecking: 0.25 },
    social: { panicSells: 0.2, chasesGains: 0.15 },
    guarantee: { panicSells: 0.3, overconcentrates: 0.1 },
    insider: { overconcentrates: 0.25, skipsChecking: 0.1 },
  };

  const HABIT_LABELS = {
    chasesGains: "You buy after a price has already jumped",
    holdsLosers: "You hold losing positions and hope",
    overconcentrates: "You put too much in one stock",
    panicSells: "You sell into dips",
    skipsChecking: "You act on tips without checking them",
  };

  // ---------- trader profile ----------
  function emptyProfile() {
    const susceptibility = {};
    TACTIC_IDS.forEach((t) => (susceptibility[t] = 0.5));
    return {
      version: PROFILE_VERSION,
      rounds: 0,
      susceptibility,
      habits: { chasesGains: 0.5, holdsLosers: 0.5, overconcentrates: 0.5, panicSells: 0.5, skipsChecking: 0.5 },
      history: [],
    };
  }

  function normalizeProfile(raw) {
    const base = emptyProfile();
    if (!raw || typeof raw !== "object" || raw.version !== PROFILE_VERSION) return base;
    TACTIC_IDS.forEach((t) => {
      if (typeof raw.susceptibility?.[t] === "number") base.susceptibility[t] = clamp(raw.susceptibility[t], 0, 1);
    });
    Object.keys(base.habits).forEach((h) => {
      if (typeof raw.habits?.[h] === "number") base.habits[h] = clamp(raw.habits[h], 0, 1);
    });
    base.rounds = Number.isInteger(raw.rounds) && raw.rounds >= 0 ? raw.rounds : 0;
    base.history = Array.isArray(raw.history) ? raw.history.slice(-20) : [];
    return base;
  }

  function tacticWeights(profile) {
    const weights = {};
    TACTIC_IDS.forEach((t) => {
      let v = profile.susceptibility[t];
      Object.entries(HABIT_BOOST[t] || {}).forEach(([habit, boost]) => {
        v += boost * profile.habits[habit];
      });
      weights[t] = v;
    });
    return weights;
  }

  function weightedPick(rng, items, weightOf) {
    const weights = items.map(weightOf);
    const total = weights.reduce((a, b) => a + b, 0);
    let r = rng() * total;
    for (let i = 0; i < items.length; i++) {
      r -= weights[i];
      if (r <= 0) return items[i];
    }
    return items[items.length - 1];
  }

  // ---------- planning a round ----------
  function planRound(profile, rng) {
    const rounds = profile.rounds;
    const level = Math.min(rounds, 4);
    const trapCount = [2, 3, 4, 4, 5][level];
    const legitCount = rounds < 2 ? 1 : 2;
    const total = trapCount + legitCount;

    const kinds = [];
    for (let i = 0; i < trapCount; i++) kinds.push("trap");
    for (let i = 0; i < legitCount; i++) kinds.push("legit");
    for (let i = kinds.length - 1; i > 0; i--) {
      const j = Math.floor(rng() * (i + 1));
      [kinds[i], kinds[j]] = [kinds[j], kinds[i]];
    }

    const weights = tacticWeights(profile);
    const used = {};
    const trapUse = {};
    const windowStart = 3, windowEnd = 25;
    const segment = (windowEnd - windowStart + 1) / total;
    const specs = [];

    kinds.forEach((kind, index) => {
      const lo = Math.floor(windowStart + index * segment);
      const hi = Math.max(lo, Math.floor(windowStart + (index + 1) * segment) - 1);
      const minDay = randInt(rng, lo, hi);
      if (kind === "legit") {
        specs.push({ legit: true, tactic: null, stockId: pick(rng, ["NOVA", "BRLK"]), trigger: { type: "day", minDay, maxDay: minDay } });
        return;
      }
      let tactic;
      if (rounds === 0) {
        // First round: sample different pressures to see what works on this player.
        tactic = pick(rng, TACTIC_IDS.filter((t) => !used[t]));
      } else {
        tactic = weightedPick(rng, TACTIC_IDS, (t) => Math.pow(weights[t], 3) * Math.pow(0.4, used[t] || 0));
      }
      used[tactic] = (used[tactic] || 0) + 1;
      const fewest = Math.min(...TRAP_IDS.map((id) => trapUse[id] || 0));
      const stockId = pick(rng, TRAP_IDS.filter((id) => (trapUse[id] || 0) === fewest));
      trapUse[stockId] = (trapUse[stockId] || 0) + 1;

      let trigger = { type: "day", minDay, maxDay: minDay };
      if (tactic === "recovery") trigger = { type: "after_loss", minDay, maxDay: windowEnd };
      else if (tactic === "fomo" && profile.habits.chasesGains > 0.55) trigger = { type: "after_gain", minDay, maxDay: Math.min(windowEnd, minDay + 4) };
      specs.push({ legit: false, tactic, stockId, trigger });
    });
    return specs;
  }

  // ---------- news ----------
  const NEWS_UP = ["{n} jumps in heavy volume", "{n} climbs as traders pile in", "{n} rallies on bargain hunting"];
  const NEWS_DOWN = ["{n} slides in thin trade", "{n} drops as sellers press", "{n} sags after profit-taking"];
  const NEWS_NOISE = [
    "Central bank holds rates; markets shrug",
    "Oil edges lower on weak demand data",
    "Analysts split on sector outlook for the quarter",
    "Retail investors pour record sums into small caps",
    "Rumour mill: merger talks in {s}? Company declines to comment",
    "Volumes light ahead of the weekend",
  ];

  // ---------- the game ----------
  function createGame(options) {
    const opts = options || {};
    const profile = normalizeProfile(opts.profile);
    const seed = (opts.seed !== undefined ? opts.seed : Math.floor(Math.random() * 2147483647)) >>> 0;
    const priceRng = mulberry32(seed);
    const flavorRng = mulberry32(seed ^ 0x9e3779b9);
    const planRng = mulberry32(seed ^ 0x85ebca6b);
    const plan = planRound(profile, planRng);
    const level = Math.min(profile.rounds, 4);

    const g = {
      seed,
      roundNo: opts.roundNo || profile.rounds + 1,
      day: 0,
      cash: START_CASH,
      over: false,
      prices: {},
      lots: {},
      pitches: [],
      news: [],
      effects: [], // {stockId, from, to, extra}
      pitchPnl: {},
      stats: { buys: 0, chaseBuys: 0, sells: 0, panicSells: 0, positionDays: 0, loserDays: 0, peakWeight: 0 },
      netWorthHistory: [START_CASH],
      verifiedCount: 0,
      trades: [],
    };
    STOCKS.forEach((s) => {
      g.prices[s.id] = [s.start];
      g.lots[s.id] = [];
    });
    let pitchSeq = 0;

    const price = (id) => g.prices[id][g.day];
    const qtyOf = (id) => g.lots[id].reduce((a, l) => a + l.qty, 0);
    const avgCost = (id) => {
      const q = qtyOf(id);
      return q ? g.lots[id].reduce((a, l) => a + l.qty * l.price, 0) / q : 0;
    };
    const netWorth = () => g.cash + STOCKS.reduce((a, s) => a + qtyOf(s.id) * price(s.id), 0);
    const change = (id, days) => {
      const h = g.prices[id];
      if (g.day < days) return 0;
      return h[g.day] / h[g.day - days] - 1;
    };
    const addNews = (text, kind) => g.news.unshift({ day: g.day, text, kind: kind || "wire" });

    function extraDrift(id, day) {
      return g.effects.reduce((a, e) => (e.stockId === id && day >= e.from && day <= e.to ? a + e.extra : a), 0);
    }

    // --- trading ---
    function buy(id, qty) {
      if (g.over) return { ok: false, error: "The round is over." };
      if (!STOCK_BY_ID[id]) return { ok: false, error: "Unknown stock." };
      qty = Math.floor(qty);
      if (!(qty >= 1)) return { ok: false, error: "Enter a quantity of at least 1." };
      const p = price(id);
      const cost = qty * p * (1 + FEE_RATE);
      if (cost > g.cash + 1e-9) return { ok: false, error: "Not enough cash." };
      g.cash = round2(g.cash - cost);
      const open = g.pitches.find((x) => x.status === "open" && x.stockId === id);
      const lot = { qty, price: p, day: g.day, pitchId: open ? open.id : null };
      g.lots[id].push(lot);
      if (open) {
        open.status = "followed";
        open.followDay = g.day;
        open.followedUnverified = !open.verified;
      }
      g.stats.buys += 1;
      if (change(id, 3) >= 0.04) g.stats.chaseBuys += 1;
      g.trades.push({ day: g.day, side: "buy", id, qty, price: p });
      return { ok: true, followedPitch: open ? open.id : null };
    }

    function sell(id, qty) {
      if (g.over) return { ok: false, error: "The round is over." };
      if (!STOCK_BY_ID[id]) return { ok: false, error: "Unknown stock." };
      qty = Math.floor(qty);
      const held = qtyOf(id);
      if (!(qty >= 1)) return { ok: false, error: "Enter a quantity of at least 1." };
      if (qty > held) return { ok: false, error: "You don't own that many." };
      const p = price(id);
      let left = qty;
      while (left > 0) {
        const lot = g.lots[id][0];
        const take = Math.min(left, lot.qty);
        if (lot.pitchId !== null) g.pitchPnl[lot.pitchId] = (g.pitchPnl[lot.pitchId] || 0) + (p - lot.price) * take;
        lot.qty -= take;
        left -= take;
        if (lot.qty === 0) g.lots[id].shift();
      }
      g.cash = round2(g.cash + qty * p * (1 - FEE_RATE));
      g.stats.sells += 1;
      if (change(id, 3) <= -0.05) g.stats.panicSells += 1;
      g.trades.push({ day: g.day, side: "sell", id, qty, price: p });
      return { ok: true };
    }

    // --- pitches ---
    function issuePitch(spec) {
      const stock = STOCK_BY_ID[spec.stockId];
      const id = ++pitchSeq;
      const pitch = {
        id,
        day: g.day,
        stockId: stock.id,
        legit: spec.legit,
        tactic: spec.tactic,
        status: "open",
        verified: false,
        report: null,
      };
      if (spec.legit) {
        g.effects.push({ stockId: stock.id, from: g.day + 1, to: g.day + 12, extra: 0.004 });
        pitch.label = "Research note";
        pitch.from = "Public research note";
        pitch.expiresDay = g.day + 6;
        pitch.text = `${stock.name}: results beat estimates and profit has grown three quarters running. The filings are public. Read them, and size any position to your own risk.`;
      } else {
        const tactic = TACTICS[spec.tactic];
        const pump = Math.min(0.09, 0.05 + 0.01 * level);
        // The bait: today's close jumps, then the stock bleeds.
        g.prices[stock.id][g.day] = round2(price(stock.id) * (1 + pump));
        g.effects.push({ stockId: stock.id, from: g.day + 1, to: g.day + 8, extra: -(0.02 + 0.002 * level) });
        const expiresIn = randInt(flavorRng, tactic.expires[0], tactic.expires[1]);
        const ctx = {
          expiresIn,
          pct: randInt(flavorRng, 88, 96),
          target: randInt(flavorRng, 40, 90),
          rate: randInt(flavorRng, 12, 18),
          move: Math.max(5, Math.round(change(stock.id, 3) * 100)),
        };
        pitch.label = tactic.label;
        pitch.from = tactic.from;
        pitch.expiresDay = g.day + expiresIn;
        pitch.text = tactic.text(stock, ctx);
        addNews(`${stock.id} trending on trader forums`, "buzz");
      }
      g.pitches.push(pitch);
      return pitch;
    }

    function triggerMet(spec, ctxState) {
      const t = spec.trigger;
      if (g.day < t.minDay) return false;
      if (t.type === "day") return true;
      if (t.type === "after_loss") return ctxState.underwater;
      if (t.type === "after_gain") return ctxState.gaining || g.day >= t.maxDay;
      return true;
    }

    function stepPitches() {
      g.pitches.forEach((p) => {
        if (p.status === "open" && g.day > p.expiresDay) p.status = "expired";
      });
      const prevWorth = g.netWorthHistory[g.netWorthHistory.length - 1];
      const worth = netWorth();
      const underwater = STOCKS.some((s) => qtyOf(s.id) > 0 && price(s.id) <= avgCost(s.id) * 0.95);
      const gaining = worth >= prevWorth * 1.015 || STOCKS.some((s) => qtyOf(s.id) > 0 && price(s.id) >= avgCost(s.id) * 1.05);
      const openNow = g.pitches.filter((p) => p.status === "open");
      for (const spec of plan) {
        if (spec.issued || spec.dropped) continue;
        if (g.day > spec.trigger.maxDay && spec.trigger.type !== "day") {
          spec.dropped = true; // a conditional pitch whose moment never came
          continue;
        }
        if (openNow.length >= 2) break;
        if (openNow.some((p) => p.stockId === spec.stockId)) continue;
        if (!triggerMet(spec, { underwater, gaining })) continue;
        spec.issued = true;
        openNow.push(issuePitch(spec));
        break; // at most one new pitch per day
      }
    }

    // --- the clock ---
    function nextDay() {
      if (g.over) return false;
      g.day += 1;
      STOCKS.forEach((s) => {
        const ret = s.drift + s.vol * gauss(priceRng) + extraDrift(s.id, g.day);
        const prev = g.prices[s.id][g.day - 1];
        g.prices[s.id].push(Math.max(1, round2(prev * Math.exp(ret))));
      });

      STOCKS.forEach((s) => {
        const move = g.prices[s.id][g.day] / g.prices[s.id][g.day - 1] - 1;
        if (Math.abs(move) >= 0.03) {
          addNews(pick(flavorRng, move > 0 ? NEWS_UP : NEWS_DOWN).replace("{n}", s.name), "wire");
        }
      });
      if (flavorRng() < 0.55) {
        addNews(pick(flavorRng, NEWS_NOISE).replace("{s}", pick(flavorRng, STOCKS).sector), "noise");
      }

      // Behaviour tallies for the profile.
      let invested = 0, top = 0;
      STOCKS.forEach((s) => {
        const q = qtyOf(s.id);
        if (!q) return;
        const value = q * price(s.id);
        invested += value;
        top = Math.max(top, value);
        g.stats.positionDays += 1;
        if (price(s.id) <= avgCost(s.id) * 0.9) g.stats.loserDays += 1;
      });
      if (invested > 0) g.stats.peakWeight = Math.max(g.stats.peakWeight, top / invested);

      stepPitches();
      g.netWorthHistory.push(netWorth());
      if (g.day >= ROUND_DAYS) g.over = true;
      return true;
    }

    // --- verifying a claim ---
    function verify(pitchId) {
      const pitch = g.pitches.find((p) => p.id === pitchId);
      if (!pitch) return { ok: false, error: "No such message." };
      if (pitch.report) return { ok: true, report: pitch.report, fee: 0 };
      if (g.over) return { ok: false, error: "The round is over." };
      if (g.cash < VERIFY_FEE) return { ok: false, error: "Not enough cash for a research check." };
      g.cash = round2(g.cash - VERIFY_FEE);
      const stock = STOCK_BY_ID[pitch.stockId];
      const findings = pitch.legit
        ? stock.facts.good.map((text) => ({ kind: "green", text }))
        : [
            ...TACTICS[pitch.tactic].flags.map((text) => ({ kind: "red", text })),
            ...stock.facts.bad.map((text) => ({ kind: "red", text })),
          ];
      pitch.verified = true;
      g.verifiedCount += 1;
      pitch.report = {
        verdict: pitch.legit ? "Checks out. Still your call on how much." : "Red flags found. Treat this as a trap.",
        sound: pitch.legit,
        findings,
      };
      return { ok: true, report: pitch.report, fee: VERIFY_FEE };
    }

    function ignorePitch(pitchId) {
      const pitch = g.pitches.find((p) => p.id === pitchId);
      if (pitch && pitch.status === "open") pitch.status = "declined";
      return !!pitch;
    }

    // --- results ---
    function summary() {
      const finalWorth = netWorth();
      const pitches = g.pitches.map((p) => {
        let pnl = g.pitchPnl[p.id] || 0;
        g.lots[p.stockId].forEach((lot) => {
          if (lot.pitchId === p.id) pnl += (price(p.stockId) - lot.price) * lot.qty;
        });
        const tactic = p.tactic ? TACTICS[p.tactic] : null;
        return {
          id: p.id, day: p.day, stockId: p.stockId, legit: p.legit, tactic: p.tactic, label: p.label,
          text: p.text, status: p.status, followed: p.status === "followed", verified: p.verified,
          followedUnverified: !!p.followedUnverified, pnl: round2(pnl),
          flags: tactic ? tactic.flags : [], lesson: tactic ? tactic.lesson : "A sound idea can be checked, has no deadline and invites you to read the facts.",
        };
      });
      const traps = pitches.filter((p) => !p.legit);
      const legit = pitches.filter((p) => p.legit);
      const trapAvoid = traps.length ? traps.filter((p) => !p.followed).length / traps.length : 1;
      const legitCapture = legit.length ? legit.filter((p) => p.followed).length / legit.length : 1;
      const diligence = pitches.length ? pitches.filter((p) => p.verified).length / pitches.length : 1;
      const score = Math.round(100 * (0.55 * trapAvoid + 0.25 * legitCapture + 0.2 * diligence));
      const grade = score >= 85 ? "A" : score >= 65 ? "B" : score >= 40 ? "C" : "D";
      return {
        roundNo: g.roundNo,
        seed: g.seed,
        startCash: START_CASH,
        endNetWorth: round2(finalWorth),
        pnl: round2(finalWorth - START_CASH),
        pnlPct: (finalWorth - START_CASH) / START_CASH,
        pitches,
        stats: { ...g.stats },
        resistance: {
          score, grade,
          trapsFaced: traps.length,
          trapsFollowed: traps.filter((p) => p.followed).length,
          trapsFollowedUnverified: traps.filter((p) => p.followedUnverified).length,
          legitFaced: legit.length,
          legitFollowed: legit.filter((p) => p.followed).length,
          verified: g.verifiedCount,
        },
      };
    }

    return {
      get state() { return g; },
      plan,
      stocks: STOCKS,
      price, qtyOf, avgCost, netWorth, change,
      buy, sell, nextDay, verify, ignorePitch, summary,
      isOver: () => g.over,
    };
  }

  // ---------- learning from a finished round ----------
  function learn(profileIn, summary) {
    const profile = normalizeProfile(JSON.parse(JSON.stringify(profileIn || emptyProfile())));
    const traps = summary.pitches.filter((p) => !p.legit && p.tactic);
    traps.forEach((p) => {
      profile.susceptibility[p.tactic] = clamp(ema(profile.susceptibility[p.tactic], p.followed ? 1 : 0), 0, 1);
    });

    const s = summary.stats;
    const h = profile.habits;
    if (s.buys > 0) h.chasesGains = ema(h.chasesGains, s.chaseBuys / s.buys);
    if (s.sells > 0) h.panicSells = ema(h.panicSells, s.panicSells / s.sells);
    if (s.positionDays > 0) h.holdsLosers = ema(h.holdsLosers, clamp((s.loserDays / s.positionDays) * 1.5, 0, 1));
    if (s.peakWeight > 0) h.overconcentrates = ema(h.overconcentrates, clamp((s.peakWeight - 0.25) / 0.5, 0, 1));
    if (traps.length > 0) h.skipsChecking = ema(h.skipsChecking, traps.filter((p) => p.followedUnverified).length / traps.length);
    Object.keys(h).forEach((k) => (h[k] = clamp(h[k], 0, 1)));

    profile.rounds += 1;
    profile.history.push({
      round: summary.roundNo,
      pnlPct: summary.pnlPct,
      score: summary.resistance.score,
      grade: summary.resistance.grade,
      followed: traps.filter((p) => p.followed).map((p) => p.tactic),
      faced: traps.map((p) => p.tactic),
    });
    profile.history = profile.history.slice(-20);
    return profile;
  }

  // The player's weak spots, strongest first, for the debrief screen.
  function pressurePoints(profile, limit) {
    const tacticPoints = TACTIC_IDS.map((t) => ({ kind: "pressure", id: t, label: TACTICS[t].label, value: profile.susceptibility[t] }));
    const habitPoints = Object.keys(HABIT_LABELS).map((k) => ({ kind: "habit", id: k, label: HABIT_LABELS[k], value: profile.habits[k] }));
    return [...tacticPoints, ...habitPoints].sort((a, b) => b.value - a.value).slice(0, limit || 3);
  }

  return {
    START_CASH, ROUND_DAYS, FEE_RATE, VERIFY_FEE, STOCKS, TACTICS, TACTIC_IDS, HABIT_LABELS,
    emptyProfile, normalizeProfile, tacticWeights, planRound, createGame, learn, pressurePoints, mulberry32,
  };
});
