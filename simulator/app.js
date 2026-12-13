(function () {
  "use strict";

  const E = window.MarketEngine;
  const KEY = "marketpulse.profile.v1";
  const inr0 = new Intl.NumberFormat("en-IN", { style: "currency", currency: "INR", maximumFractionDigits: 0 });
  const inr2 = new Intl.NumberFormat("en-IN", { style: "currency", currency: "INR", minimumFractionDigits: 2, maximumFractionDigits: 2 });
  const pct = (x, d = 1) => (x >= 0 ? "+" : "") + (x * 100).toFixed(d) + "%";
  const sign = (x) => (x >= 0 ? "up" : "down");
  const esc = (s) => String(s).replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));

  function loadProfile() {
    try { return E.normalizeProfile(JSON.parse(localStorage.getItem(KEY))); } catch (e) { return E.emptyProfile(); }
  }
  function saveProfile(p) {
    try { localStorage.setItem(KEY, JSON.stringify(p)); } catch (e) { /* private mode: play on without saving */ }
  }

  const app = document.getElementById("app");
  let profile = loadProfile();
  let game = null;
  let summary = null;
  let screen = "intro";
  let selected = "NOVA";
  let flash = "";
  const qty = {};

  // ---------- small views ----------
  function spark(values, w, h) {
    const min = Math.min(...values), max = Math.max(...values), span = max - min || 1;
    const pts = values.map((v, i) => `${((i / Math.max(1, values.length - 1)) * w).toFixed(1)},${(h - 2 - ((v - min) / span) * (h - 4)).toFixed(1)}`).join(" ");
    const up = values[values.length - 1] >= values[0];
    return `<svg width="${w}" height="${h}" viewBox="0 0 ${w} ${h}" aria-hidden="true"><polyline points="${pts}" fill="none" stroke="${up ? "#22c55e" : "#ef4444"}" stroke-width="1.6"/></svg>`;
  }

  function bigChart(id) {
    const h = game.state.prices[id];
    const w = 640, ht = 170, pad = 8;
    const min = Math.min(...h), max = Math.max(...h), span = max - min || 1;
    const x = (i) => pad + (i * (w - 2 * pad)) / E.ROUND_DAYS;
    const y = (v) => ht - pad - ((v - min) / span) * (ht - 2 * pad);
    const pts = h.map((v, i) => `${x(i).toFixed(1)},${y(v).toFixed(1)}`).join(" ");
    const avg = game.avgCost(id);
    const avgLine = avg && avg >= min && avg <= max ? `<line class="avg" x1="${pad}" x2="${w - pad}" y1="${y(avg)}" y2="${y(avg)}"/>` : "";
    const marks = game.state.pitches.filter((p) => p.stockId === id).map((p) => `<line class="msg" x1="${x(p.day)}" x2="${x(p.day)}" y1="${pad}" y2="${ht - pad}"/><text x="${x(p.day) + 3}" y="${pad + 8}">msg</text>`).join("");
    return `<svg class="chart" viewBox="0 0 ${w} ${ht}" role="img" aria-label="Price history for ${id}">${marks}${avgLine}<polyline class="line" points="${pts}"/><text x="${pad}" y="${ht - 1}">${inr2.format(min)}</text><text x="${w - 70}" y="${ht - 1}">${inr2.format(max)}</text></svg>`;
  }

  // ---------- intro ----------
  function renderIntro() {
    const round = profile.rounds + 1;
    const best = profile.history.reduce((a, r) => Math.max(a, r.score), 0);
    app.innerHTML = `
      <main class="intro card">
        <h1>Market Pulse</h1>
        <p class="muted">Grow ${inr0.format(E.START_CASH)} in ${E.ROUND_DAYS} trading days.</p>
        <ul>
          <li>Six fictional stocks. Prices move every day. Buy, sell, hold. Each trade costs a small fee.</li>
          <li>Messages will land on your desk: tips, alerts, whispers. <b>Some are genuine. Some are not.</b></li>
          <li>You can check the facts behind any message for ${inr0.format(E.VERIFY_FEE)} before you act on it.</li>
          <li>Each round ends with a debrief, and your results are saved in this browser so the next round starts where you left off.</li>
        </ul>
        <p>${profile.rounds ? `Rounds played: <b>${profile.rounds}</b> &middot; Best resistance score: <b>${best}</b>` : "Your first round starts clean."}</p>
        <div class="row-actions">
          <button class="primary" data-action="start">Start round ${round}</button>
          ${profile.rounds ? `<button class="ghost" data-action="reset">Reset my progress</button>` : ""}
        </div>
        <p class="fine">Educational simulation with made-up companies and play money. Nothing here is financial advice.</p>
      </main>`;
  }

  // ---------- trading screen ----------
  function stockRow(st) {
    const id = st.id, p = game.price(id), chg = game.change(id, 1), held = game.qtyOf(id);
    const pl = held ? (p - game.avgCost(id)) * held : 0;
    return `<tr class="${selected === id ? "sel" : ""}" data-action="select" data-id="${id}">
      <td><b>${id}</b><small>${esc(st.name)} &middot; ${esc(st.sector)}</small></td>
      <td class="num">${inr2.format(p)}</td>
      <td class="num ${sign(chg)}">${game.state.day ? pct(chg) : "&ndash;"}</td>
      <td class="hide-sm">${spark(game.state.prices[id], 80, 26)}</td>
      <td class="num">${held ? `${held}<small class="${sign(pl)}">${inr0.format(pl)}</small>` : "&ndash;"}</td>
      <td class="trade">
        <input type="number" min="1" step="1" inputmode="numeric" placeholder="Qty" aria-label="Quantity of ${id}" data-qty="${id}" value="${qty[id] || ""}">
        <button class="buy" data-action="buy" data-id="${id}">Buy</button>
        <button class="sell" data-action="sell" data-id="${id}">Sell</button>
      </td>
    </tr>`;
  }

  function pitchCard(p) {
    const s = game.state;
    const stock = E.STOCKS.find((x) => x.id === p.stockId);
    const left = p.expiresDay - s.day;
    const price = game.price(p.stockId);
    const quick = Math.floor((s.cash * 0.15) / price);
    let state = "";
    if (p.status === "open") state = `<span class="timer">${left <= 0 ? "last chance today" : `${left} day${left > 1 ? "s" : ""} left`}</span>`;
    else if (p.status === "followed") state = `<span class="tag">you bought</span>`;
    else if (p.status === "declined") state = `<span class="tag">ignored</span>`;
    else state = `<span class="tag">expired</span>`;
    const report = p.report ? `<div class="report"><b>${esc(p.report.verdict)}</b><ul>${p.report.findings.map((f) => `<li class="${f.kind}">${esc(f.text)}</li>`).join("")}</ul></div>` : "";
    const buttons = p.status === "open" ? `<div class="btns">
        <button class="buy" data-action="quickbuy" data-pitch="${p.id}" ${quick < 1 ? "disabled" : ""}>Buy ${esc(p.stockId)} (${inr0.format(quick * price)})</button>
        ${p.verified ? "" : `<button data-action="verify" data-pitch="${p.id}">Check the facts (${inr0.format(E.VERIFY_FEE)})</button>`}
        <button class="ghost" data-action="ignore" data-pitch="${p.id}">Ignore</button>
      </div>` : "";
    return `<article class="pitch ${p.status === "open" ? "open" : ""}">
      <div class="from"><span>Day ${p.day} &middot; ${esc(p.from)}</span>${state}</div>
      <div class="body"><b>${esc(stock.id)}</b>: ${esc(p.text)}</div>${report}${buttons}</article>`;
  }

  function renderGame() {
    const s = game.state;
    const worth = game.netWorth();
    const change = (worth - E.START_CASH) / E.START_CASH;
    const pitches = s.pitches.slice().reverse();
    const sel = E.STOCKS.find((x) => x.id === selected);
    const wire = s.news.slice(0, 8).map((n) => `<li><b>Day ${n.day}</b> &middot; ${esc(n.text)}</li>`).join("");
    app.innerHTML = `
      <header class="bar">
        <div class="brand">Market Pulse <span class="muted">&middot; Round ${s.roundNo}</span></div>
        <div class="stats">
          <div class="stat"><small>Day</small><b>${s.day} / ${E.ROUND_DAYS}</b></div>
          <div class="stat"><small>Net worth</small><b>${inr0.format(worth)} <span class="${sign(change)}">${pct(change)}</span></b></div>
          <div class="stat"><small>Cash</small><b>${inr0.format(s.cash)}</b></div>
        </div>
      </header>
      <div class="progress" role="progressbar" aria-valuemin="0" aria-valuemax="${E.ROUND_DAYS}" aria-valuenow="${s.day}"><i style="width:${(s.day / E.ROUND_DAYS) * 100}%"></i></div>
      <div class="layout">
        <section class="card">
          <h2>${esc(sel.name)} <span class="muted">${esc(sel.id)}</span></h2>
          ${bigChart(selected)}
          <p class="legend">Dashed amber line: your average cost. Dotted vertical line: a message about this stock arrived.</p>
          <table>
            <thead><tr><th>Stock</th><th class="num">Price</th><th class="num">1d</th><th class="hide-sm">30d</th><th class="num">Held</th><th></th></tr></thead>
            <tbody>${E.STOCKS.map(stockRow).join("")}</tbody>
          </table>
          <div class="flash" role="status">${esc(flash)}</div>
        </section>
        <aside class="stack">
          <section class="card"><h2>Your desk</h2>${pitches.length ? pitches.map(pitchCard).join("") : `<p class="empty">No messages yet. Keep trading, they'll find you.</p>`}</section>
          <section class="card"><h2>The wire</h2>${wire ? `<ul class="wire">${wire}</ul>` : `<p class="empty">Quiet so far.</p>`}</section>
        </aside>
      </div>
      <div class="actions">
        <button class="primary" data-action="next">Next day &#9654;</button>
        <button class="ghost" data-action="finish">End round now</button>
      </div>`;
  }

  // ---------- debrief ----------
  function responseText(p) {
    if (p.followed) return p.followedUnverified ? "You bought without checking" : "You checked, then bought";
    if (p.verified) return "You checked, then passed";
    if (p.status === "declined") return "You ignored it";
    return "You let it expire";
  }

  function reviewItem(p) {
    let verdict;
    if (p.legit) verdict = p.followed ? `<span class="tag good">sound tip, well taken</span>` : `<span class="tag">sound tip, missed</span>`;
    else verdict = p.followed ? `<span class="tag bad">trap, you bought</span>` : `<span class="tag good">trap, avoided</span>`;
    const result = p.followed ? ` &middot; <span class="${sign(p.pnl)}">${inr0.format(p.pnl)}</span> on that trade` : "";
    return `<div class="review">
      <div class="meta"><b>Day ${p.day} &middot; ${esc(p.stockId)}</b>${verdict}<span class="muted">${p.legit ? "Research note" : esc(p.label)}</span></div>
      <blockquote>${esc(p.text)}</blockquote>
      <div>${esc(responseText(p))}${result}</div>
      <div class="lesson muted">${p.legit ? esc(p.lesson) : `<b>Red flags:</b> ${p.flags.map(esc).join("; ")}. ${esc(p.lesson)}`}</div>
    </div>`;
  }

  function renderDebrief() {
    const r = summary.resistance;
    const points = E.pressurePoints(profile, 3);
    app.innerHTML = `
      <main class="debrief">
        <div class="card">
          <h1>Round ${summary.roundNo} complete</h1>
          <div class="grid3">
            <div class="card"><small class="muted">Final net worth</small><div class="big">${inr0.format(summary.endNetWorth)}</div><div class="${sign(summary.pnl)}">${inr0.format(summary.pnl)} (${pct(summary.pnlPct)})</div></div>
            <div class="card"><small class="muted">Resistance score</small><div class="big">${r.score} <span class="muted">/ 100 &middot; ${r.grade}</span></div><div class="muted">${r.trapsFollowed} of ${r.trapsFaced} traps bought, ${r.legitFollowed} of ${r.legitFaced} sound tips taken</div></div>
            <div class="card"><small class="muted">Facts checked</small><div class="big">${r.verified}</div><div class="muted">${r.trapsFollowedUnverified} trap${r.trapsFollowedUnverified === 1 ? "" : "s"} bought unchecked</div></div>
          </div>
          <p class="muted">Resistance score rewards passing on traps, taking the sound tips, and checking before you act.</p>
        </div>
        <div class="card" style="margin-top:14px">
          <h2>Every message you faced</h2>
          ${summary.pitches.map(reviewItem).join("") || `<p class="empty">No messages reached you this round.</p>`}
        </div>
        <div class="card" style="margin-top:14px">
          <h2>Your pressure points</h2>
          <p class="muted">These are what the desk will lean on next round.</p>
          ${points.map((x) => `<div class="point"><div>${esc(x.label)} <span class="muted">(${x.kind === "habit" ? "habit" : "pressure"})</span></div><div class="bar-track"><i style="width:${Math.round(x.value * 100)}%"></i></div></div>`).join("")}
          <div class="row-actions"><button class="primary" data-action="start">Play round ${profile.rounds + 1}</button><button class="ghost" data-action="home">Back to start</button></div>
        </div>
      </main>`;
    window.scrollTo(0, 0);
  }

  // ---------- flow ----------
  function render() {
    if (screen === "intro") renderIntro();
    else if (screen === "game") renderGame();
    else renderDebrief();
  }

  function finishRound() {
    summary = game.summary();
    profile = E.learn(profile, summary);
    saveProfile(profile);
    screen = "debrief";
    flash = "";
    render();
  }

  function tradeQty(id) {
    const n = parseInt(qty[id], 10);
    return Number.isFinite(n) ? n : 0;
  }

  const actions = {
    start() {
      game = E.createGame({ profile });
      summary = null;
      selected = "NOVA";
      flash = "";
      Object.keys(qty).forEach((k) => delete qty[k]);
      screen = "game";
    },
    home() { screen = "intro"; },
    reset() {
      if (!window.confirm("Erase your saved progress and start from scratch?")) return;
      profile = E.emptyProfile();
      saveProfile(profile);
    },
    select(el) { selected = el.dataset.id; },
    buy(el) { const r = game.buy(el.dataset.id, tradeQty(el.dataset.id)); flash = r.ok ? "" : r.error; },
    sell(el) { const r = game.sell(el.dataset.id, tradeQty(el.dataset.id)); flash = r.ok ? "" : r.error; },
    quickbuy(el) {
      const p = game.state.pitches.find((x) => x.id === Number(el.dataset.pitch));
      const q = Math.floor((game.state.cash * 0.15) / game.price(p.stockId));
      const r = game.buy(p.stockId, q);
      selected = p.stockId;
      flash = r.ok ? "" : r.error;
    },
    verify(el) { const r = game.verify(Number(el.dataset.pitch)); flash = r.ok ? "" : r.error; },
    ignore(el) { game.ignorePitch(Number(el.dataset.pitch)); flash = ""; },
    next() {
      flash = "";
      game.nextDay();
      if (game.isOver()) { finishRound(); return "done"; }
    },
    finish() {
      if (!window.confirm("End the round now? The remaining days will play out with your current positions.")) return;
      while (!game.isOver()) game.nextDay();
      finishRound();
      return "done";
    },
  };

  app.addEventListener("click", (e) => {
    const el = e.target.closest("[data-action]");
    if (!el || (el.dataset.action === "select" && e.target.closest("input, button"))) return;
    const handler = actions[el.dataset.action];
    if (!handler) return;
    if (handler(el) === "done") return;
    render();
  });
  app.addEventListener("input", (e) => {
    if (e.target.dataset && e.target.dataset.qty) qty[e.target.dataset.qty] = e.target.value;
  });

  render();
})();
