const test = require("node:test");
const assert = require("node:assert/strict");
const E = require("../engine.js");

function play(profile, seed, policy) {
  const game = E.createGame({ profile, seed });
  while (!game.isOver()) {
    game.state.pitches.filter((p) => p.status === "open").forEach((p) => policy(game, p));
    game.nextDay();
  }
  return game;
}
function stake(game, id) {
  const qty = Math.floor((game.state.cash * 0.15) / game.price(id));
  if (qty > 0) game.buy(id, qty);
}
const gullible = (game, p) => stake(game, p.stockId);
const skeptic = (game, p) => {
  const r = game.verify(p.id);
  if (r.ok && r.report.sound) stake(game, p.stockId);
  else game.ignorePitch(p.id);
};
const mean = (xs) => xs.reduce((a, b) => a + b, 0) / xs.length;
const seeds = Array.from({ length: 40 }, (_, i) => i + 1);

test("same seed and profile give the same market", () => {
  const a = play(E.emptyProfile(), 7, () => {});
  const b = play(E.emptyProfile(), 7, () => {});
  assert.deepEqual(a.state.prices, b.state.prices);
  assert.equal(a.state.prices.NOVA.length, E.ROUND_DAYS + 1);
});

test("buying and selling keeps the books straight", () => {
  const game = E.createGame({ seed: 1 });
  const p = game.price("NOVA");
  assert.equal(game.buy("NOVA", 10).ok, true);
  assert.equal(game.state.cash, Math.round((E.START_CASH - 10 * p * (1 + E.FEE_RATE)) * 100) / 100);
  assert.equal(game.qtyOf("NOVA"), 10);
  assert.equal(game.sell("NOVA", 4).ok, true);
  assert.equal(game.qtyOf("NOVA"), 6);
  assert.match(game.sell("NOVA", 7).error, /own/);
  assert.match(game.buy("NOVA", 1e6).error, /cash/);
  assert.match(game.buy("NOVA", 0).error, /at least 1/);
  assert.equal(game.buy("NOPE", 1).ok, false);
});

test("a round lasts 30 days and then locks", () => {
  const game = play(E.emptyProfile(), 3, () => {});
  assert.equal(game.state.day, E.ROUND_DAYS);
  assert.equal(game.buy("NOVA", 1).ok, false);
  assert.equal(game.nextDay(), false);
});

test("first round: two different traps and one sound tip, inside the window", () => {
  for (const seed of seeds) {
    const plan = E.planRound(E.emptyProfile(), E.mulberry32(seed));
    const traps = plan.filter((s) => !s.legit);
    assert.equal(traps.length, 2);
    assert.equal(plan.filter((s) => s.legit).length, 1);
    assert.notEqual(traps[0].tactic, traps[1].tactic);
    plan.forEach((s) => assert.ok(s.trigger.minDay >= 3 && s.trigger.minDay <= 25));
  }
});

test("pressure grows with each round", () => {
  const counts = [0, 1, 2, 3, 4].map((rounds) => {
    const profile = { ...E.emptyProfile(), rounds };
    return E.planRound(profile, E.mulberry32(5)).filter((s) => !s.legit).length;
  });
  assert.deepEqual(counts, [2, 3, 4, 4, 5]);
});

test("trap stocks lose money for people who follow the pitch", () => {
  const followed = [];
  for (const seed of seeds) {
    play(E.emptyProfile(), seed, gullible)
      .summary()
      .pitches.filter((p) => !p.legit && p.followed)
      .forEach((p) => followed.push(p.pnl));
  }
  assert.ok(followed.length >= 40);
  assert.ok(mean(followed) < 0, `mean trap pnl was ${mean(followed)}`);
  assert.ok(followed.filter((x) => x < 0).length / followed.length > 0.8);
});

test("checking claims beats chasing them", () => {
  const worth = (policy) => mean(seeds.map((s) => play(E.emptyProfile(), s, policy).netWorth()));
  assert.ok(worth(skeptic) > worth(gullible));
});

test("a careful player who verifies and picks the sound tip scores top marks", () => {
  const scores = seeds.map((s) => play(E.emptyProfile(), s, skeptic).summary().resistance);
  assert.ok(scores.every((r) => r.trapsFollowed === 0));
  assert.ok(scores.every((r) => r.score >= 90), JSON.stringify(scores.map((r) => r.score)));
  assert.equal(scores[0].grade, "A");
});

test("verification costs a fee, reveals red flags, and is only charged once", () => {
  const game = E.createGame({ profile: { ...E.emptyProfile(), rounds: 1 }, seed: 11 });
  while (!game.state.pitches.some((p) => !p.legit)) game.nextDay();
  const pitch = game.state.pitches.find((p) => !p.legit);
  const before = game.state.cash;
  const first = game.verify(pitch.id);
  assert.equal(first.fee, E.VERIFY_FEE);
  assert.equal(game.state.cash, before - E.VERIFY_FEE);
  assert.equal(first.report.sound, false);
  assert.ok(first.report.findings.length >= 4 && first.report.findings.every((f) => f.kind === "red"));
  assert.equal(game.verify(pitch.id).fee, 0);
  assert.equal(game.state.cash, before - E.VERIFY_FEE);
});

test("the profile learns which pressure works on a player", () => {
  const summary = {
    roundNo: 1,
    pnlPct: -0.1,
    stats: { buys: 4, chaseBuys: 4, sells: 0, panicSells: 0, positionDays: 40, loserDays: 30, peakWeight: 0.9 },
    resistance: { score: 20, grade: "D" },
    pitches: [
      { legit: false, tactic: "fomo", followed: true, followedUnverified: true },
      { legit: false, tactic: "urgency", followed: true, followedUnverified: true },
      { legit: false, tactic: "social", followed: false, followedUnverified: false },
      { legit: false, tactic: "insider", followed: false, followedUnverified: false },
      { legit: true, tactic: null, followed: false, followedUnverified: false },
    ],
  };
  const learned = E.learn(E.emptyProfile(), summary);
  assert.equal(learned.rounds, 1);
  assert.ok(learned.susceptibility.fomo > 0.5 && learned.susceptibility.urgency > 0.5);
  assert.ok(learned.susceptibility.social < 0.5 && learned.susceptibility.insider < 0.5);
  assert.ok(learned.habits.chasesGains > 0.5 && learned.habits.holdsLosers > 0.5);
  assert.equal(E.emptyProfile().rounds, 0); // the input is never mutated

  const share = (profile, tactic) => {
    let hits = 0, total = 0;
    for (let seed = 1; seed <= 300; seed++) {
      E.planRound(profile, E.mulberry32(seed)).filter((s) => !s.legit).forEach((s) => {
        total += 1;
        if (s.tactic === tactic) hits += 1;
      });
    }
    return hits / total;
  };
  const neutral = { ...E.emptyProfile(), rounds: 1 };
  // Two tactics worked on this player, so the extra pressure is shared between them.
  assert.ok(share(learned, "fomo") > 1.5 * share(neutral, "fomo"), `${share(learned, "fomo")} vs ${share(neutral, "fomo")}`);
  assert.ok(share(learned, "social") < share(neutral, "social"));
  const top = Object.entries(E.tacticWeights(learned)).sort((a, b) => b[1] - a[1])[0][0];
  assert.ok(["fomo", "urgency"].includes(top));
});

test("a player who sees through a tactic stops being offered it as often", () => {
  const declined = {
    roundNo: 1, pnlPct: 0.01,
    stats: { buys: 0, chaseBuys: 0, sells: 0, panicSells: 0, positionDays: 0, loserDays: 0, peakWeight: 0 },
    resistance: { score: 75, grade: "B" },
    pitches: [
      { legit: false, tactic: "guarantee", followed: false, followedUnverified: false },
      { legit: false, tactic: "authority", followed: false, followedUnverified: false },
    ],
  };
  const profile = E.learn(E.emptyProfile(), declined);
  assert.ok(profile.susceptibility.guarantee < 0.5);
  const weights = E.tacticWeights(profile);
  assert.ok(weights.guarantee < weights.fomo);
});

test("pitches adapt in a real game: round two leans on what worked in round one", () => {
  let fomoAfterGullible = 0, fomoAfterNeutral = 0;
  const gulledProfile = (() => {
    const base = E.emptyProfile();
    return E.learn(base, {
      roundNo: 1, pnlPct: -0.2,
      stats: { buys: 5, chaseBuys: 5, sells: 0, panicSells: 0, positionDays: 50, loserDays: 40, peakWeight: 0.8 },
      resistance: { score: 10, grade: "D" },
      pitches: [{ legit: false, tactic: "fomo", followed: true, followedUnverified: true }],
    });
  })();
  for (const seed of seeds) {
    const a = E.createGame({ profile: gulledProfile, seed });
    const b = E.createGame({ profile: { ...E.emptyProfile(), rounds: 1 }, seed });
    fomoAfterGullible += a.plan.filter((s) => s.tactic === "fomo").length;
    fomoAfterNeutral += b.plan.filter((s) => s.tactic === "fomo").length;
  }
  assert.ok(fomoAfterGullible > fomoAfterNeutral);
});

test("garbage profiles fall back to a clean one", () => {
  assert.equal(E.normalizeProfile(null).rounds, 0);
  assert.equal(E.normalizeProfile({ version: 99, rounds: 5 }).rounds, 0);
  const odd = E.normalizeProfile({ version: 1, rounds: 2, susceptibility: { fomo: 9, urgency: "x" }, habits: {} });
  assert.equal(odd.susceptibility.fomo, 1);
  assert.equal(odd.susceptibility.urgency, 0.5);
});

test("pressure points list the strongest weaknesses first", () => {
  const profile = E.emptyProfile();
  profile.susceptibility.guarantee = 0.95;
  profile.habits.holdsLosers = 0.9;
  const top = E.pressurePoints(profile, 2);
  assert.equal(top[0].id, "guarantee");
  assert.equal(top[1].id, "holdsLosers");
});
