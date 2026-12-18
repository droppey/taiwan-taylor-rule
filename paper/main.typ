// Every result below is read from results.json; prose that depends on a result is guarded by an assert.
#let r = json("/results/results.json")
#let m = r.variants.main
#let s = r.series
#let P = m.path
#let E = m.one_step.error
#let EQ = m.one_step.quarter
#let B = r.split_2020
#let C = r.variants.fed_fx
#let pr = r.probit
#let ann = csv("/data/announcements.csv", row-type: dictionary)

// ---------- formatting ----------
#let fmt(x, d: 2) = {
  if x == none { return "—" }
  let y = calc.round(calc.abs(x), digits: d)
  let parts = str(y).split(".")
  let frac = if parts.len() > 1 { parts.at(1) } else { "" }
  while frac.len() < d { frac += "0" }
  let body = if d > 0 { parts.at(0) + "." + frac } else { parts.at(0) }
  if x < 0 and y > 0 { "−" + body } else { body }
}
#let sgn(x, d: 3) = {
  if x == none { return "—" }
  let y = calc.round(calc.abs(x), digits: d)
  if x > 0 and y > 0 { "+" + fmt(x, d: d) } else { fmt(x, d: d) }
}
#let pct(x, d: 0) = fmt(100 * x, d: d) + " percent"
#let pctt(x, d: 0) = fmt(100 * x, d: d) + "%"
#let pe(p) = if p < 0.001 { "< 0.001" } else { "= " + fmt(p, d: 3) }
#let rt(x) = str(x) + " percent"
#let words = ("zero", "one", "two", "three", "four", "five", "six", "seven", "eight", "nine", "ten")
#let nw(n) = if n < words.len() { words.at(n) } else { str(n) }
#let grp(n) = {
  let ds = str(n).clusters()
  let out = ""
  for (i, c) in ds.enumerate() {
    if i > 0 and calc.rem(ds.len() - i, 3) == 0 { out += "," }
    out += c
  }
  out
}
#let citet(key) = cite(key, form: "prose")

// ---------- quarters ----------
#let qn(q) = int(q.slice(0, 4)) * 4 + int(q.slice(5)) - 1
#let qtr(date) = date.slice(0, 4) + "Q" + str(calc.ceil(int(date.slice(5, 7)) / 3))
#let idx(q) = s.quarter.position(x => x == q)
#let all-q = range(s.quarter.len())
#let est = range(idx(r.meta.est.at(0)), idx(r.meta.est.at(1)) + 1)
#let i0 = idx(r.meta.eval.at(0))
#let ev = range(i0, s.quarter.len())
#let n-eval = ev.len()
#let moved(i) = s.rate.at(i) != s.rate.at(i - 1)
#let moves = ev.filter(moved)
#let hikes = moves.filter(i => s.rate.at(i) > s.rate.at(i - 1))
#let cuts = moves.filter(i => s.rate.at(i) < s.rate.at(i - 1))
#let moves-b = moves.filter(i => qn(s.quarter.at(i)) >= qn("2020Q1"))
#let last-move-before = range(1, i0).filter(moved).last()
#let q(i) = s.quarter.at(i)
#let rate-low = calc.min(..ev.map(i => s.rate.at(i)))
#let rate-high = calc.max(..ev.map(i => s.rate.at(i)))
#let rate-end = s.rate.last()
#let above(ii, x) = ii.filter(i => s.cpi_yoy.at(i) > x).len()
#let argmax(ii, xs) = ii.sorted(key: i => xs.at(i)).last()
#let gmax = argmax(ev, s.gap_hp)
#let pimax = argmax(ev, s.cpi_yoy)

// projection
#let n-path = P.quarter.len()
#let pq = range(n-path)
#let wide = pq.sorted(key: i => P.actual.at(i) - P.median.at(i)).first()
#let below = pq.filter(i => P.median.at(i) < P.actual.at(i))
#let outside = pq.filter(i => P.actual.at(i) < P.lo.at(i) or P.actual.at(i) > P.hi.at(i))

// one-quarter errors
#let order = range(E.len()).sorted(key: i => -calc.abs(E.at(i)))  // largest in size first
#let errs(a, b) = range(E.len()).filter(i => qn(EQ.at(i)) >= qn(a) and qn(EQ.at(i)) <= qn(b)).map(i => E.at(i))
#let eq(qq) = E.at(EQ.position(x => x == qq))

// what drives the negative inflation response, and what it does (added after an outside review)
#let W = r.without_2008q4.coef
#let i08 = idx("2008Q4")
#let IP = r.inflation_pull
#let pull(k, qq) = IP.at(k).pull.at(IP.at(k).quarter.position(x => x == qq))
#let hike-q = ev.filter(i => qn(q(i)) >= qn("2022Q1") and qn(q(i)) <= qn("2024Q1"))
#let hike-pi = hike-q.map(i => s.cpi_yoy.at(i - 1)).sum() / hike-q.len()
#let pi-term = m.coef.cpi_yoy_lag1.b * hike-pi
#let neg = pq.filter(i => P.lo.at(i) < 0)

// power and size
#let det(d) = r.power.rate.at(r.power.d.position(x => x == d))
#let size-se = calc.sqrt(r.size.rate * (1 - r.size.rate) / r.size.datasets)

// probit
#let pi-q = range(pr.quarter.len())
#let held-likely = pi-q.filter(i => pr.p_hike.at(i) > 1 / 2 and pr.actual.at(i) != 1)
#let hiked-unlikely = pi-q.filter(i => pr.p_hike.at(i) < 1 / 2 and pr.actual.at(i) == 1)
#let p-hike-max = argmax(pi-q, pr.p_hike)

// supplement B with heteroskedasticity-robust standard errors (added after a review of the draft)
#let p-rob = B.p_robust
#let p-rob-lo = calc.min(..p-rob.values())
#let p-rob-hi = calc.max(..p-rob.values())

// the hike episode in every variant: inside or outside its 95 percent range
#let ep(k) = r.variants.at(k).episode
#let ep-in = r.variants.keys().filter(k => ep(k).lo <= ep(k).mean and ep(k).mean <= ep(k).hi)
#let ep-out = r.variants.keys().filter(k => k not in ep-in)
#let var-name = (main: "the baseline", core: "core inflation", hamilton: "the Hamilton gap",
  overnight: "the overnight rate", fed_fx: "supplement C", since_1998: "estimation from 1998")
#let names(ks) = ks.map(k => var-name.at(k)).join(", ", last: " and ")

// announcement dates: decisions taking effect in a later quarter, and unscheduled meetings
#let straddle = ann.filter(a => qtr(a.announce_date) != qtr(a.effective_date))
#let unscheduled = ann.filter(a => a.session != "定期")
#let scheduled-months = ann.filter(a => a.session == "定期").map(a => int(a.announce_date.slice(5, 7))).dedup().sorted()

// the prose below says these things; stop the build if the results ever disagree
#assert(s.quarter.last() == r.meta.eval.at(1))
#assert(m.verdict == "no deviation detected")
#assert(r.variants.values().all(v => v.verdict == "no deviation detected"))
#assert(r.mde == none)
#assert(cuts.len() == 1 and hikes.len() > 0 and moves.len() == moves-b.len())
#assert(gmax == argmax(all-q, s.gap_hp))
#assert(scheduled-months == (3, 6, 9, 12))
#assert(pq.filter(i => qn(P.quarter.at(i)) < qn("2020Q1")).all(i => P.median.at(i) > P.actual.at(i)))
#assert(below.last() - below.first() + 1 == below.len())
#assert(outside.len() == 0)
#assert(m.episode.mean > m.episode.hi)
#assert(B.p < 0.001)
#assert(p-rob.values().all(p => p > B.p) and p-rob-lo < 0.05 and p-rob-hi > 0.05)
#assert(B.resid_sd.after < B.resid_sd.before)
#assert(B.coef.post_const.se_hc1 < B.coef.post_const.se and B.coef.post_gap_hp_lag1.se_hc1 > B.coef.post_gap_hp_lag1.se and B.coef.post_cpi_yoy_lag1.se_hc1 > B.coef.post_cpi_yoy_lag1.se)
#assert("main" in ep-out and ep-out.all(k => ep(k).mean > ep(k).hi) and ep-in.len() > 0 and ep-out.len() > 1)
#assert(pi-q.filter(i => pr.actual.at(i) == -1).map(i => pr.quarter.at(i)) == cuts.map(q))
#assert(order.slice(0, 3).map(i => EQ.at(i)).sorted() == ("2020Q1", "2026Q1", "2026Q2") and order.slice(0, 3).all(i => E.at(i) < 0))
#assert(errs("2020Q4", "2021Q2").all(x => x < 0))
#assert(errs("2022Q1", "2024Q4").all(x => x > 0))
#assert(errs("2025Q1", "2026Q3").all(x => x < 0))
#assert(r.variants.core.long_run.rho >= 1 and r.variants.core.rho_corrected >= 1)
#assert(argmax(est, s.cpi_yoy) == i08 - 1 and s.rate.at(i08) < s.rate.at(i08 - 1))
#assert(W.cpi_yoy_lag1.p > 1 / 2 and calc.abs(W.cpi_yoy_lag1.b) * 100 < 1 and W.rate_lag1.b > 1 and W.gap_hp_lag1.p < 0.001)
#assert(pull("main", "2023Q4") < 0 and calc.abs(pull("fed_fx", "2023Q4")) * 10 < calc.abs(pull("main", "2023Q4")))
#assert(calc.abs(pi-term) * 2 > m.episode.mean and pi-term < 0)
#assert(C.coef.cpi_yoy_lag1.b > 0 and C.episode.lo <= C.episode.mean and C.episode.mean <= C.episode.hi)
#assert(neg.len() > 0 and neg.last() - neg.first() + 1 == neg.len())
#assert(m.chow.F < 1 and B.resid_sd.after < B.resid_sd.before)
#assert(r.variants.keys().sorted(key: k => r.variants.at(k).p).slice(0, 2) == ("fed_fx", "hamilton"))
#assert(m.coef.cpi_yoy_lag1.b < 0 and m.coef.gap_hp_lag1.p < 0.001)
#assert(1 - m.coef.rate_lag1.b < m.coef.rate_lag1.se)
#assert(m.coef.gap_hp_lag1.se_hc1 > 2 * m.coef.gap_hp_lag1.se and m.coef.gap_hp_lag1.b / m.coef.gap_hp_lag1.se_hc1 > 2)
#assert(m.episode.lo + m.episode.hi < 0 and (P.median.last() - P.lo.last()) > (P.hi.last() - P.median.last()))

// ---------- layout ----------
#set document(
  title: "Taiwan's Discount Rate after 2018: A Test against the 2002–2017 Policy Rule",
  author: "Droppey",
)
#set page(paper: "a4", margin: (x: 2.6cm, y: 2.7cm), numbering: "1")
#set text(font: "New Computer Modern", size: 11pt, lang: "en")
#set par(justify: true, first-line-indent: 1.4em, leading: 0.62em, spacing: 0.62em)
#set heading(numbering: (..nums) => nums.pos().map(str).join("."))
#show heading.where(level: 1): it => block(above: 1.5em, below: 0.8em, text(size: 11.5pt, it))
#show heading.where(level: 2): it => block(above: 1.2em, below: 0.7em, text(size: 11pt, style: "italic", weight: "regular", it))
#set math.equation(numbering: "(1)")
#set footnote.entry(separator: line(length: 4cm, stroke: 0.5pt))
#show figure.caption: set text(size: 9.5pt)
#show figure.caption: set align(left)
#show figure.where(kind: table): set figure.caption(position: top)
#set figure(placement: auto, gap: 0.9em)
#set table(stroke: none, inset: (x: 5pt, y: 3.5pt))
#show table: set text(size: 9.5pt)
#set list(indent: 0.6em, body-indent: 0.5em)
#let rule(w) = table.hline(stroke: w)
#let note(body) = block(width: 100%, above: 0.7em, {
  set align(left)
  set par(justify: true, first-line-indent: 0em)
  text(size: 8.5pt, body)
})
#let panel(n, body) = table.cell(colspan: n, align: left, inset: (top: 6pt, bottom: 3pt), emph(body))

#align(center)[
  #text(size: 15pt, weight: "bold")[Taiwan's Discount Rate after 2018: \ A Test against the 2002–2017 Policy Rule]
  #v(0.9em)
  Droppey#footnote[The accompanying code downloads the raw data, rebuilds every number, table and figure in this paper, and compiles it with one command. All series were downloaded on 16 December 2026.]
  #v(0.3em)
  #text(size: 10pt)[December 2026]
]

#v(0.8em)
#pad(x: 2.2em)[
  #set text(size: 9.8pt)
  #set par(first-line-indent: 0em)
  *Abstract.* I estimate a partial-adjustment Taylor rule for the discount rate of Taiwan's central bank over 2002–2017, most of Perng Fai-nan's twenty years as governor, and ask whether the bank's decisions since Yang Chin-long succeeded him in 2018 depart from it. Projected forward with the inflation and output data that followed, the old rule gives a path that the pre-specified test cannot tell apart from the actual rate (_p_ #pe(m.p)), so no departure is detected. The test is weak. A permanent shift of #nw(int(r.power.d.last())) percentage points would be detected only #pct(r.power.rate.last()) of the time, so the minimum detectable effect is above #nw(int(r.power.d.last())) points. Quarter by quarter, the bank held its rate in late 2020, early 2021 and again from mid-2025, when the old rule called for increases, and raised it faster than the rule predicted in 2022–2023. A split-sample regression suggests that after 2020 the rate stopped responding to the output gap and responded more to inflation. That evidence is moderate once the standard errors allow for heteroskedasticity, and just #nw(moves-b.len()) rate changes inform the period.

  #v(0.4em)
  *JEL:* E43, E52, E58. #h(1em) *Keywords:* Taylor rule, Taiwan, central bank, policy rule, out-of-sample test.
]

= Introduction

Perng Fai-nan ran Taiwan's central bank, the Central Bank of the Republic of China (Taiwan), or CBC, for twenty years. When Yang Chin-long replaced him in February 2018, the discount rate stood at #rt(s.rate.at(i0 - 1)), where it had been since #q(last-move-before). Over the next #n-eval quarters it moved #nw(moves.len()) times: a cut in #q(cuts.first()) and #nw(hikes.len()) increases between #q(hikes.first()) and #q(hikes.last()). Since then it has stayed at #rt(rate-end). This paper asks whether those decisions follow the habit the bank showed under Perng.

I estimate a Taylor rule with interest-rate smoothing on 2002Q1–2017Q4, project the discount rate forward from 2017Q4 with the inflation and output data that actually followed, and compare the projection with the rate the bank set. The comparison is one test of the whole path. Its rules were written down before any number after 2017 was computed: the specification was fixed and committed to the project's version history first, together with the decision rule. A _p_-value below 0.05 reads as a departure from the old rule; anything else reads as no departure detected and is reported with the size of departure the test could have found.

The main test does not detect a departure (_p_ #pe(m.p)\; @fig-path). That is not evidence that the old rule still holds. The estimated rule is so persistent that its projection becomes very uncertain within a few years: by #P.quarter.last() the 90 percent band runs from #rt(fmt(P.lo.last())) to #rt(fmt(P.hi.last())). A permanent shift of two percentage points, more than the whole range the rate has moved in since 2018, would be detected #pct(det(2)) of the time.

#figure(
  image("fig1_path.svg", width: 100%),
  caption: [The discount rate and the projection of the 2002–2017 rule. The projection starts from the actual rate in 2017Q4 and uses actual inflation and output gaps; the band covers 90 percent of #grp(r.meta.n_boot) bias-corrected bootstrap paths. The dashed line marks #r.meta.eval.at(0), the first quarter under the new governor.],
) <fig-path>

The quarter-by-quarter errors say more. The bank held its rate through late 2020 and early 2021, and again from mid-2025, when a large output gap made the old rule call for increases; it raised its rate faster than the rule predicted in 2022–2023, when inflation was high and the gap negative. A regression that lets the coefficients change in 2020Q1 suggests that the response to the gap almost disappeared after that date and the response to inflation grew. The joint test of that change gives _p_ #pe(B.p) with ordinary standard errors but between #fmt(p-rob-lo, d: 3) and #fmt(p-rob-hi, d: 3) with robust ones (heteroskedasticity-robust, or also robust to autocorrelation), because large crisis residuals in 2008Q4–2009Q1 coincide with extreme pre-2020 values of inflation and the output gap, inflating the robust standard errors of the slope shifts. Only #nw(moves-b.len()) rate changes inform the later period, and the bank tightened credit through reserve requirements and lending rules at the same time, so I read this as a description of the period, not as the effect of a new governor.

The rule is the one proposed by #citet(<taylor1993>), in the partial-adjustment form used by #citet(<clarida2000>). For Taiwan, #citet(<chen2010>) find that a money-growth rule describes policy better before 1998 and a Taylor-type interest-rate rule better from 1998 to 2008, which supports an interest-rate rule for the period studied here. #citet(<chang2005>) estimates an extended Taylor rule in a VAR and finds that the discount rate responded to inflation and stock prices but not significantly to the output gap. For 2002–2017 I find the reverse for inflation and the gap. What this paper adds is an out-of-sample test of the years since 2018, fixed in advance, with a statement of what the test could and could not have detected.

= Background

The CBC's statutory goals are financial stability, sound banking, price stability together with a stable exchange rate, and, within those goals, support for economic development @cbc2026review @cbc2024jun. It does not run a formal inflation-targeting regime. In a review of its framework published in February 2026, the bank reads the International Monetary Fund's classification of monetary frameworks as placing it in the "other" category of central banks that monitor several indicators, with the Federal Reserve, the European Central Bank and the Swiss National Bank @cbc2026review. The same review restates the bank's medium-term definition of price stability, CPI inflation between 0% and 2%, and notes that the M2 growth target zone became a reference range in 2020.

Rate decisions are taken by the board, which meets once a quarter; the press release after each meeting carries the bank's inflation forecasts @cbc2026review. Every rate change decided at a scheduled meeting since 2002 was announced in March, June, September or December, and only #nw(unscheduled.len()) came from decisions outside scheduled quarterly meetings, in #unscheduled.map(a => a.announce_date.slice(0, 4)).dedup().join(", ", last: " and "). The board sets the discount rate together with two accommodation rates that have moved in step with it for every change since 2002 @cbcrates.

Perng was governor from February 1998 to February 2018 @cbcgovernors. Yang chaired his first board meeting on 22 March 2018 @cbc2018minutes, so I treat 2018Q1 as the first quarter of the new tenure. The rate did not change in that quarter, so nothing depends on exactly where in early 2018 the line is drawn.

Under Yang the bank leaned on tools other than the policy rate. It has tightened selective credit controls on real-estate lending several times since December 2020 @cbc2026review. In June 2024 it lowered the maximum loan-to-value ratio on second home loans in designated areas to 60 percent and raised reserve requirement ratios on NT\$ demand and time deposits by a quarter of a percentage point; in September 2024 it tightened the credit controls again and added another quarter point to the reserve requirements @cbc2024jun @cbc2024sep. These measures tighten credit without moving the discount rate. A rule written in the discount rate alone records them as inaction, which matters for reading the comparison from 2024 on.

= Data

All series are quarterly. The comparison runs from #r.meta.eval.at(0) to #r.meta.eval.at(1)\; the estimation period, filters and lags use earlier data. @fig-data plots the three main series.

The policy rate is the discount rate after all decisions announced in the quarter @cbcrates. Decisions are assigned to quarters by the day they were announced, not the day they took effect. Of the #ann.len() rate changes announced between #qtr(ann.first().announce_date) and #qtr(ann.last().announce_date), #nw(straddle.len()) were announced on the last day of a quarter and took effect the next day.#footnote[Announced in #straddle.map(a => qtr(a.announce_date)).join(", ", last: " and "). The announcement dates come from the bank's press releases.] Assigning them by effective date would let the rule explain a decision with data from the quarter after it. For 1998–2001, used only in one robustness check, I take the end-of-quarter value of the bank's monthly discount-rate series @cbcstats, which may misplace a decision announced at the end of a quarter.

Inflation is the year-on-year change in the quarterly average of the headline consumer price index, not seasonally adjusted, published by the Directorate-General of Budget, Accounting and Statistics @dgbas. Monthly inflation computed from the same index matches the CBC's published series @cbcstats to within two hundredths of a percentage point in every month. Core inflation, used in one check, excludes fruit, vegetables and energy.

The output gap is 100 times the log of real GDP minus a one-sided Hodrick–Prescott trend with $lambda$ = 1,600 @hodrick1997. Real GDP is seasonally adjusted, at chained 2021 prices, and starts in 1982Q1 @dgbas. For each quarter I run the filter on the data up to that quarter only and keep the last value of the trend. This is the one-sided filter of #citet(<stock1999>)\; it keeps later data out of each quarter's gap, as a description of decisions made at the time requires. The federal funds rate @fred and the year-on-year change in the NT\$/US\$ exchange rate @cbcstats, in NT dollars per US dollar so that a rise is a depreciation of the NT dollar, enter one supplementary rule, and the overnight interbank rate @cbcstats replaces the discount rate in one robustness check, all as quarterly averages.

Between #r.meta.est.at(0) and #r.meta.est.at(1) the discount rate ranged from #rt(calc.min(..est.map(i => s.rate.at(i)))) to #rt(calc.max(..est.map(i => s.rate.at(i)))), and inflation exceeded 2 percent in #nw(above(est, 2)) of #est.len() quarters. Since 2018 inflation has exceeded 2 percent in #above(ev, 2) of #n-eval quarters, peaking at #rt(fmt(s.cpi_yoy.at(pimax))) in #q(pimax). The gap reached #rt(fmt(s.gap_hp.at(gmax))) of trend GDP in #q(gmax), its largest value since 2002.

#figure(
  image("fig2_data.svg", width: 14cm),
  caption: [Data, #s.quarter.first()–#s.quarter.last(). The discount rate is the rate after all decisions announced in the quarter; inflation is the year-on-year change in the quarterly average CPI; the output gap uses a one-sided HP filter ($lambda$ = 1,600). The dashed line marks #r.meta.eval.at(0).],
) <fig-data>

= Method

== The rule

The rule is
$ i_t = c + rho thin i_(t-1) + b_pi thin pi_(t-1) + b_y thin y_(t-1) + epsilon_t, $ <eq-rule>
where $i_t$ is the discount rate after all decisions announced in quarter $t$, $pi_(t-1)$ last quarter's inflation and $y_(t-1)$ last quarter's output gap. Inflation and the gap enter with a lag because the board, meeting in the last month of a quarter, has not seen that quarter's GDP and has only part of its price data. An inflation goal and a neutral rate, the two constants of a Taylor-type target, are absorbed into $c$, so neither needs to be assumed. The long-run responses are
$ beta = b_pi / (1 - rho), quad gamma = b_y / (1 - rho), $
with standard errors from the delta method. I estimate @eq-rule by OLS on #r.meta.est.at(0)–#r.meta.est.at(1) (#m.n quarters). One change to the specification was allowed before freezing it: if the Breusch–Godfrey test with four lags @breusch1978 @godfrey1978 rejected serially uncorrelated residuals at 5 percent, a second lag of the rate would be added. The test gives _p_ #pe(r.meta.bg_p), so the rule keeps one lag.

== Projection and the bootstrap band

The projection starts from the actual rate in 2017Q4 and runs to #r.meta.eval.at(1). Each quarter's projected rate feeds the next quarter's prediction, while inflation and the gap take their actual values. The band comes from a residual bootstrap with #grp(r.meta.n_boot) draws (seed #r.meta.seed) that carries both coefficient uncertainty and new shocks: resample the estimation residuals, rebuild the 2002–2017 sample recursively, re-estimate the rule, and simulate it forward with freshly resampled shocks. The projected path is the median of the simulated paths, and the band runs from their 5th to their 95th percentile.

The first version of this bootstrap failed its own check. OLS estimates of $rho$ are biased downward in short, persistent samples. Paths simulated from the OLS estimate then return to their mean too fast, the band is too narrow, and the test rejects a true rule too often. On artificial data from rules like this one, the plain bootstrap rejected a true null more than twice as often as its nominal 5 percent. I therefore use the bias-corrected bootstrap of #citet(<kilian1998>). A first round of draws estimates the bias of the OLS coefficients. The simulated samples are generated from the corrected coefficients, and each re-estimate is corrected by the same amount; whenever a correction would push $rho$ to one or above, it is scaled down in steps of one hundredth until $rho$ stays below one. Residuals are centred and rescaled by $sqrt(T \/ (T - k))$. This choice was made on artificial data, before the specification was frozen. After correction $rho$ is #fmt(m.rho_corrected, d: 3), close to a random walk, which is why the band in @fig-path widens so quickly.

== The main test

The statistic is the root mean squared distance between the actual rate and the median path over the #n-path quarters of the comparison,
$ "RMSD" = sqrt(1 / #n-path sum_(t = 1)^#n-path (i_t - hat(i)_t)^2), $
where $hat(i)_t$ is the median. Each simulated path $n$ gives a reference value $"RMSD"_n$, its own distance from the median. With $N$ = #grp(r.meta.n_boot) paths, the _p_-value is computed as in #citet(<davison1997>):
$ p = (1 + sum_(n = 1)^N bb(1)["RMSD"_n >= "RMSD"]) / (1 + N). $

Why a path test rather than a test of quarterly errors? Suppose the bank had set its rate $d$ points above the old rule from 2018Q1 on. The one-quarter-ahead error would be $d$ in the first quarter but only $d(1 - rho)$ afterwards, about #pct(1 - m.coef.rate_lag1.b) of $d$ at the estimated $rho$. Tests built on one-quarter errors barely see such a shift; the path test is built for it.

To measure power, I take each simulated path, add $d$ to it in every quarter (and, separately, subtract $d$), and run the main test on it as if it were the actual path. The share of rejections is the detection rate for a permanent shift of $d$ points. The minimum detectable effect is the smallest $d$, searched in steps of five basis points up to two points, at which the detection rate reaches 80 percent. I also check the size of the test at the estimated rule: #grp(r.size.datasets) artificial histories are generated from the corrected rule with the actual inflation and gap series, and each goes through the whole procedure with #grp(r.size.draws) bootstrap draws.

== Secondary tests and supplements

Two secondary tests are reported but cannot change the conclusion. The predictive failure test of #citet(<chow1960>) asks whether the #n-path one-quarter-ahead errors are larger than the estimation residuals allow. The second takes the hike episode, 2022Q1–2024Q1, and compares the mean one-quarter error over its nine quarters with the 95 percent range of the same statistic under the rule, from the bootstrap.

Four further pieces were also fixed in advance:

- Supplement B: a regression on 2002Q1–#r.meta.eval.at(1) that lets the constant and both responses change from 2020Q1, with $rho$ shared, and a Wald test that the three changes are zero.
- Supplement C: a rule that adds the federal funds rate and the change in the NT\$/US\$ rate, both lagged one quarter, estimated on 2002–2017 and put through the same path test.
- Robustness: core CPI in place of CPI; a gap from the regression filter of #citet(<hamilton2018>), with a horizon of eight quarters and four lags, in place of the HP gap; the overnight interbank rate in place of the discount rate; and estimation from 1998Q1.
- An ordered probit for the direction of each quarter's change (cut, hold or hike) on the same regressors, estimated on 2002–2017, reporting the predicted probability of a hike in each quarter since 2018.

Three things were added after the first full run, all descriptive: the detection rates at several shift sizes (the minimum-detectable-effect search alone returned nothing, because even two points fell short of 80 percent), the bias-corrected $rho$, and the individual coefficients in supplement B. After a review of the draft I also added heteroskedasticity-robust standard errors and _p_-values for supplement B. After an outside review of the published version I made three more changes. The Hamilton gap's regression is now re-estimated each quarter on the data up to that quarter, like the HP gap; the first version estimated it once on the full sample, so data from after 2017 entered that variant's gap, and its _p_-value was smaller. I added the rule re-estimated without 2008Q4, HC1 standard errors for the 2002–2017 rule, and the effect of the inflation response on the projection, all descriptive. And the bias correction now checks stationarity through every root of the rate's lag polynomial and leaves a draw that is already non-stationary uncorrected, as #citet(<kilian1998>) does; with one lag this changes no number. The size check was announced when the specification was frozen, but its code was written after the first full run. Nothing else changed after any post-2017 number had been computed.

= Results

== The 2002–2017 rule

@tab-est reports the estimates. The rule is persistent ($hat(rho)$ = #fmt(m.coef.rate_lag1.b, d: 3)) and it follows the output gap: a gap one point larger raises the next quarter's rate by #fmt(m.coef.gap_hp_lag1.b, d: 3) points (OLS standard error #fmt(m.coef.gap_hp_lag1.se, d: 3), HC1 standard error #fmt(m.coef.gap_hp_lag1.se_hc1, d: 3)). The response to inflation is small and negative, #fmt(m.coef.cpi_yoy_lag1.b, d: 3) (OLS standard error #fmt(m.coef.cpi_yoy_lag1.se, d: 3), HC1 #fmt(m.coef.cpi_yoy_lag1.se_hc1, d: 3)). Over these years the bank moved with the business cycle, not with inflation, which exceeded 2 percent in only #nw(above(est, 2)) quarters. A negative response to inflation breaks the Taylor principle, but here it comes from one quarter. Inflation peaked at #rt(fmt(s.cpi_yoy.at(i08 - 1))) in 2008Q3, and in 2008Q4, as the financial crisis hit, the bank cut by #fmt(s.rate.at(i08 - 1) - s.rate.at(i08)) points; with lagged inflation the rule reads that cut as a response to high inflation. Without 2008Q4 the inflation response is #fmt(W.cpi_yoy_lag1.b, d: 3) (standard error #fmt(W.cpi_yoy_lag1.se, d: 3)), the gap response #fmt(W.gap_hp_lag1.b, d: 3), and $hat(rho)$ rises to #fmt(W.rate_lag1.b, d: 3). That same crisis episode creates strong conditional heteroskedasticity inside 2002–2017: under HC1, the standard error on $b_y$ more than doubles (from #fmt(m.coef.gap_hp_lag1.se, d: 3) to #fmt(m.coef.gap_hp_lag1.se_hc1, d: 3)), though the gap response remains statistically significant (_t_ = #fmt(m.coef.gap_hp_lag1.b / m.coef.gap_hp_lag1.se_hc1, d: 1)). Because $hat(rho)$ = #fmt(m.coef.rate_lag1.b, d: 3) lies within one standard error of one (and rises to #fmt(m.rho_corrected, d: 3) after bias correction), $1 - hat(rho)$ is close to zero and the first-order delta-method approximation for the long-run ratios $b \/ (1 - rho)$ breaks down: true confidence sets for a ratio whose denominator may include zero are asymmetric or unbounded (Fieller's problem). Using the delta-method standard errors, the long-run gap response is #fmt(m.long_run.gap_hp) (standard error #fmt(m.long_run.gap_hp_se)) and the long-run inflation response cannot be distinguished from zero.

#figure(
  {
    table(
      columns: (1fr, auto, auto, auto),
      align: (left, right, right, right),
      rule(0.8pt),
      [], [Estimate], [Std. error], [HC1 std. error],
      rule(0.4pt),
      [Constant, $c$], fmt(m.coef.const.b, d: 3), fmt(m.coef.const.se, d: 3), fmt(m.coef.const.se_hc1, d: 3),
      [Lagged discount rate, $rho$], fmt(m.coef.rate_lag1.b, d: 3), fmt(m.coef.rate_lag1.se, d: 3), fmt(m.coef.rate_lag1.se_hc1, d: 3),
      [Inflation, $b_pi$], fmt(m.coef.cpi_yoy_lag1.b, d: 3), fmt(m.coef.cpi_yoy_lag1.se, d: 3), fmt(m.coef.cpi_yoy_lag1.se_hc1, d: 3),
      [Output gap, $b_y$], fmt(m.coef.gap_hp_lag1.b, d: 3), fmt(m.coef.gap_hp_lag1.se, d: 3), fmt(m.coef.gap_hp_lag1.se_hc1, d: 3),
      rule(0.4pt),
      [Long-run inflation response, $beta$], fmt(m.long_run.cpi_yoy, d: 3), fmt(m.long_run.cpi_yoy_se, d: 3), [],
      [Long-run gap response, $gamma$], fmt(m.long_run.gap_hp, d: 3), fmt(m.long_run.gap_hp_se, d: 3), [],
      rule(0.4pt),
      [$rho$ after bias correction (used by the bootstrap)], fmt(m.rho_corrected, d: 3), [], [],
      [Observations], str(m.n), [], [],
      [$R^2$], fmt(m.r2, d: 3), [], [],
      [Residual standard deviation (points)], fmt(m.sigma, d: 3), [], [],
      [Breusch–Godfrey _p_, four lags], fmt(r.meta.bg_p, d: 3), [], [],
      rule(0.8pt),
    )
    note[OLS on #r.meta.est.at(0)–#r.meta.est.at(1). Inflation and the output gap are lagged one quarter. The HC1 column was added after a review of the published version. Long-run standard errors by the delta method; because $hat(rho)$ is within one standard error of one, the linear delta-method approximation for $b \/ (1 - rho)$ breaks down (true confidence sets are asymmetric or unbounded).]
  },
  caption: [The 2002–2017 rule],
) <tab-est>

== The projection and the main test

@fig-path shows the projection. In 2018 and 2019 the median path sits above the actual rate. From 2020 the two separate: the bank cut in #q(cuts.first()) and held at #rt(rate-low) until #q(hikes.first()), while the median rose with the output gap. At the widest point, in #P.quarter.at(wide), the median was #fmt(P.median.at(wide) - P.actual.at(wide)) points above the actual rate. During the hikes the median came back down, fell below the actual rate from #P.quarter.at(below.first()) to #P.quarter.at(below.last()), and then climbed again as the gap widened. By #P.quarter.last() it stands at #rt(fmt(P.median.last())) against an actual #rt(rate-end). The actual rate never leaves the 90 percent band. The band has no floor: from #P.quarter.at(neg.first()) to #P.quarter.at(neg.last()) its lower end is below zero, down to #rt(fmt(calc.min(..P.lo))), a rate the bank has never set, so the band overstates how low the rule could have gone.

The RMSD between the actual and median paths is #fmt(m.rmsd, d: 3) points. Simulated paths from the old rule are at least this far from the median #pct(m.p) of the time, so _p_ #pe(m.p) and no departure is detected (@tab-tests).

The test could not have found much. A permanent shift of one point would be detected #pct(det(1)) of the time and a shift of two points #pct(det(2)) (@tab-tests, panel B). The detection rate never reaches 80 percent on the grid, so the minimum detectable effect is above two points. Since 2018 the bank has moved its rate within a range of #fmt(rate-high - rate-low, d: 3) points. At the estimated rule the test rejects a true null #pct(r.size.rate, d: 1) of the time at a nominal 5 percent (Monte Carlo standard error #fmt(100 * size-se, d: 1) points), slightly too often; that cannot explain a non-rejection.

#figure(
  {
    table(
      columns: (1fr, auto, auto, auto),
      align: (left, right, left, left),
      rule(0.8pt),
      [Test], [Statistic], [_p_-value or range], [Reading],
      rule(0.4pt),
      panel(4)[Panel A: tests],
      [Main: path RMSD, actual vs. median], fmt(m.rmsd, d: 3), [_p_ #pe(m.p)], [No departure detected],
      [Chow predictive failure, _F_(#m.chow.df1, #m.chow.df2)], fmt(m.chow.F, d: 3), [_p_ #pe(m.chow.p)], [—],
      [Hike episode, mean one-quarter error], sgn(m.episode.mean), [95% range \[#sgn(m.episode.lo), #sgn(m.episode.hi)\]], [Above the range],
      rule(0.8pt),
    )
    v(-0.2em)
    table(
      columns: (1fr,) + (auto,) * r.power.d.len(),
      align: (left,) + (right,) * r.power.d.len(),
      panel(r.power.d.len() + 1)[Panel B: detection rate of the main test for a permanent shift of $d$ points],
      [Shift $d$], ..r.power.d.map(d => fmt(d, d: 2)),
      [Detected], ..r.power.rate.map(x => pctt(x)),
      rule(0.8pt),
    )
    note[Comparison period #r.meta.eval.at(0)–#r.meta.eval.at(1). The hike episode is 2022Q1–2024Q1; its range covers the middle 95 percent of the statistic's bootstrap distribution under the rule. Panel B: share of simulated paths, shifted up or down by $d$, on which the main test rejects at 5 percent; the minimum detectable effect (80 percent) lies above #nw(int(r.power.d.last())) points. Size of the main test at the estimated rule: #pctt(r.size.rate, d: 1) (#grp(r.size.datasets) artificial histories, #grp(r.size.draws) draws each).]
  },
  caption: [Tests of the old rule],
) <tab-tests>

== Quarter by quarter

The one-quarter errors in @fig-errors start each quarter from the rate the bank actually set the quarter before, so the persistence that weakens the path test does not pile up in them. As a group they are no larger than the 2002–2017 residuals: the Chow statistic is _F_(#m.chow.df1, #m.chow.df2) = #fmt(m.chow.F) with _p_ #pe(m.chow.p). It divides the errors by the 2002–2017 residual variance, and the residuals after 2020 are calmer than before (@sec-rob), which helps keep it below one. The Chow test looks only at their size, though, and they come in long runs of one sign. From 2020Q4 to 2021Q2 every error is negative; the gap was large and the bank held. Through the hikes and the year after, 2022Q1–2024Q4, all #nw(errs("2022Q1", "2024Q4").len()) errors are positive, as inflation peaked at #rt(fmt(s.cpi_yoy.at(pimax))) in #q(pimax) while the gap turned negative. Since 2025Q1 they have all been negative again, with the gap reaching #rt(fmt(s.gap_hp.at(gmax))) and the rate staying at #rt(rate-end).

Over the hike episode the mean error is #sgn(m.episode.mean) points, just above the upper end of the 95 percent range under the old rule, #sgn(m.episode.hi). Given where the rate stood each quarter, the bank raised it a little faster than its old habit would have. Part of that gap comes from the negative inflation response. Lagged inflation averaged #rt(fmt(hike-pi)) over the episode, so the inflation term lowered each quarter's prediction by about #fmt(calc.abs(pi-term)) points, more than half the mean error. Along a dynamic projection the term adds up: by 2023Q4 it held the deterministic OLS path (without shocks) #fmt(calc.abs(pull("main", "2023Q4"))) points below the same path with no inflation response. In supplement C, whose inflation response is close to zero, the episode's mean error is #sgn(C.episode.mean), inside its range.

The three largest errors are all negative. The cut in 2020Q1 (#sgn(eq("2020Q1"))) came when the previous quarter's data still showed a positive gap; it answered the start of the pandemic, news a rule written in lagged data cannot see. The holds of 2026Q1 and 2026Q2 (#sgn(eq("2026Q1")) and #sgn(eq("2026Q2"))) are the clearest cases of the bank not following its old response to a large gap.

#figure(
  image("fig3_errors.svg", width: 100%),
  caption: [One-quarter-ahead errors: the actual rate minus the rule's prediction given the previous quarter's actual rate. Shaded: the hike episode 2022Q1–2024Q1. Dashed lines: ±1.96 times the 2002–2017 residual standard deviation.],
) <fig-errors>

= Robustness and supplements <sec-rob>

None of the variants detects a departure (@tab-rob, panel A). The smallest _p_-values come from supplement C, the rule with the federal funds rate and the exchange rate (#fmt(C.p, d: 3)), and from the Hamilton gap (#fmt(r.variants.hamilton.p, d: 3)). With core inflation, $hat(rho)$ is #fmt(r.variants.core.long_run.rho, d: 3), so its long-run responses are not defined. The same estimate drives that variant's bootstrap: no bias correction can keep $rho$ below one, so its simulated paths come from an explosive rule and spread much faster than the baseline's, and its path test says little. In supplement C, a one-point rise in the federal funds rate went with a #fmt(C.long_run.fedfunds)-point rise in Taiwan's discount rate in the long run (standard error #fmt(C.long_run.fedfunds_se)). #metadata((inside: ep-in, outside: ep-out)) <episode-robustness>The hike-episode result is less robust than the main test. Its mean error stays above the 95 percent range with #names(ep-out.filter(k => k != "main")), but falls inside it with #names(ep-in)#if ep-in.any(k => ep(k).mean < 0) [, and under #names(ep-in.filter(k => ep(k).mean < 0)) it is negative].

Supplement B gives the strongest sign of change, but a weaker one than its pre-specified test makes it look. When the constant and both responses may shift from 2020Q1, the three shifts are jointly significant with ordinary standard errors (_F_(#B.df1, #B.df2) = #fmt(B.F) with _p_ #pe(B.p)). With robust standard errors, added after a review of the draft, the joint test weakens to _F_ = #fmt(B.F_robust.HC1) and _p_ #pe(p-rob.HC1) (HC1), _F_ = #fmt(B.F_robust.HC3) and _p_ #pe(p-rob.HC3) (HC3), or _p_ #pe(p-rob.HAC4) (Newey–West, four lags). Although the residuals are much calmer after 2020 (standard deviation #fmt(B.resid_sd.after) points against #fmt(B.resid_sd.before) before), calmer post-2020 residuals alone shrink the standard error on the constant shift (from #fmt(B.coef.post_const.se, d: 3) to #fmt(B.coef.post_const.se_hc1, d: 3)). The joint test weakens because conditional heteroskedasticity inside the pre-2020 period—specifically the large 2008Q4 and 2009Q1 crisis residuals coinciding with extreme values of lagged inflation and the output gap—inflates the slope-shift standard errors sharply under HC1 (by #pct(B.coef.post_gap_hp_lag1.se_hc1 / B.coef.post_gap_hp_lag1.se - 1) on the gap shift and #pct(B.coef.post_cpi_yoy_lag1.se_hc1 / B.coef.post_cpi_yoy_lag1.se - 1) on the inflation shift; @tab-rob, panel B), and HC3, which scales up high-leverage residuals, weakens the test further. The gap response falls by #fmt(calc.abs(B.coef.post_gap_hp_lag1.b), d: 3) (HC1 standard error #fmt(B.coef.post_gap_hp_lag1.se_hc1, d: 3)), close to the #fmt(B.before.gap_hp_lag1.b, d: 3) that the same regression gives it before 2020, and the inflation response rises by #fmt(B.coef.post_cpi_yoy_lag1.b, d: 3) (HC1 standard error #fmt(B.coef.post_cpi_yoy_lag1.se_hc1, d: 3)), from #fmt(B.before.cpi_yoy_lag1.b, d: 3) to #fmt(B.before.cpi_yoy_lag1.b + B.coef.post_cpi_yoy_lag1.b, d: 3). Part of that rise only undoes the negative pre-2020 response that 2008Q4 produces. Taken at face value, after 2020 the rate followed inflation and barely responded to the output gap. Two more cautions apply. The later period holds only #nw(moves-b.len()) rate changes, so a few episodes drive the estimates: the holds of 2021 and 2025–2026 and the hikes of 2022–2023. And the individual coefficients were added to the report after the first run.

The ordered probit tells the same story in probabilities (@tab-probit). In #nw(held-likely.len()) quarters since 2018 it put the chance of a hike above one half and the bank did not raise: #held-likely.map(i => pr.quarter.at(i)).join(", ", last: " and "). The probability peaked at #fmt(pr.p_hike.at(p-hike-max)) in #pr.quarter.at(p-hike-max). Of the #nw(hikes.len()) increases, #nw(hiked-unlikely.len()) came in quarters where the model gave a hike less than even odds.

#let lr(v, k) = if v.long_run.rho >= 1 [—] else [#fmt(v.long_run.at(k)) (#fmt(v.long_run.at(k + "_se")))]
#let variants = (
  ("main", [Baseline], "cpi_yoy", "gap_hp"),
  ("core", [Core CPI], "core_yoy", "gap_hp"),
  ("hamilton", [Hamilton gap], "cpi_yoy", "gap_hamilton"),
  ("overnight", [Overnight rate], "cpi_yoy", "gap_hp"),
  ("fed_fx", [C: federal funds rate and NT\$/US\$], "cpi_yoy", "gap_hp"),
  ("since_1998", [Estimated from 1998Q1], "cpi_yoy", "gap_hp"),
)

#figure(
  {
    table(
      columns: (1fr, auto, auto, auto, auto, auto),
      align: (left, right, right, right, right, right),
      rule(0.8pt),
      [], [$hat(rho)$], [Long-run $beta$], [Long-run $gamma$], [RMSD], [_p_],
      rule(0.4pt),
      panel(6)[Panel A: variants of the rule, estimated up to 2017 and tested on #r.meta.eval.at(0)–#r.meta.eval.at(1)],
      ..variants.map(((key, label, inf, gap)) => {
        let v = r.variants.at(key)
        (label, fmt(v.long_run.rho, d: 3), lr(v, inf), lr(v, gap), fmt(v.rmsd, d: 3), fmt(v.p, d: 3))
      }).flatten(),
      rule(0.8pt),
    )
    v(-0.2em)
    table(
      columns: (1fr, auto, auto, auto),
      align: (left, right, right, right),
      panel(4)[Panel B: supplement B, change in the rule from 2020Q1 (2002Q1–#r.meta.eval.at(1), $rho$ shared)],
      [], [Change], [Std. error], [HC1 std. error],
      [Constant], sgn(B.coef.post_const.b), fmt(B.coef.post_const.se, d: 3), fmt(B.coef.post_const.se_hc1, d: 3),
      [Inflation, $b_pi$], sgn(B.coef.post_cpi_yoy_lag1.b), fmt(B.coef.post_cpi_yoy_lag1.se, d: 3), fmt(B.coef.post_cpi_yoy_lag1.se_hc1, d: 3),
      [Output gap, $b_y$], sgn(B.coef.post_gap_hp_lag1.b), fmt(B.coef.post_gap_hp_lag1.se, d: 3), fmt(B.coef.post_gap_hp_lag1.se_hc1, d: 3),
      rule(0.4pt),
      [Wald test, _F_(#B.df1, #B.df2)], fmt(B.F), [_p_ #pe(B.p)], [_F_ = #fmt(B.F_robust.HC1), _p_ #pe(p-rob.HC1)],
      rule(0.8pt),
    )
    note[Panel A: long-run responses with delta-method standard errors in parentheses; "—" where $hat(rho)$ is at or above one; for core CPI the bootstrap then simulates an explosive rule, so its _p_-value is not informative. In supplement C the long-run responses to the federal funds rate and to the NT\$/US\$ change are #fmt(C.long_run.fedfunds) (#fmt(C.long_run.fedfunds_se)) and #fmt(C.long_run.ntd_yoy) (#fmt(C.long_run.ntd_yoy_se)). A _p_-value below 0.05 would read as a departure. Panel B: the Wald test with ordinary standard errors was specified in advance; the individual changes and the HC1 column were added after the first run. The HC1 column's last row gives the Wald statistic and _p_-value computed with HC1 standard errors. With HC3 or Newey–West (four lags) standard errors the Wald _p_-value is #fmt(p-rob.HC3, d: 3) or #fmt(p-rob.HAC4, d: 3).]
  },
  caption: [Variants and supplements],
) <tab-rob>

#figure(
  {
    let years = range(int(pr.quarter.first().slice(0, 4)), int(pr.quarter.last().slice(0, 4)) + 1)
    let cell(y, k) = {
      let i = pr.quarter.position(x => x == str(y) + "Q" + str(k))
      if i == none { [] } else if pr.actual.at(i) == 1 { strong(fmt(pr.p_hike.at(i))) } else { fmt(pr.p_hike.at(i)) }
    }
    table(
      columns: (1fr,) + (auto,) * 4,
      align: (left,) + (right,) * 4,
      rule(0.8pt),
      [], [Q1], [Q2], [Q3], [Q4],
      rule(0.4pt),
      ..years.map(y => (str(y),) + range(1, 5).map(k => cell(y, k))).flatten(),
      rule(0.8pt),
    )
    note[Probability that the discount rate rises in the quarter, from an ordered probit for a cut, a hold or a hike on the lagged rate, inflation and the output gap, estimated on #r.meta.est.at(0)–#r.meta.est.at(1). Bold: the bank raised its rate in that quarter. It cut in #q(cuts.first()) and held in every other quarter.]
  },
  caption: [Predicted probability of a hike, #pr.quarter.first()–#pr.quarter.last()],
) <tab-probit>

= Limitations

The comparison has #n-eval quarters and #nw(moves.len()) rate changes. The weakness of the path test follows from that, and the 2020 split rests on the same #nw(moves-b.len()) changes.

The output gap comes from today's GDP, revised and seasonally adjusted with hindsight, not from the data the board saw @orphanides2001. It is least reliable at the end of the sample: one-sided filters are noisiest at their last observation, and GDP for 2025–2026 will still be revised. The negative errors of 2025–2026 lean on exactly that part of the gap.

Much else changed after 2018 besides the governor: the pandemic, the global inflation of 2022, and the bank's turn to reserve requirements and credit controls. Any difference from the old rule belongs to the period. With these data I cannot separate a change in what the bank wanted from a change in the shocks it faced or the tools it chose.

Two features of the rule work against it. It looks backward, while the board sees forecasts and publishes its own, so a decision taken on news not yet in last quarter's data, like the cut of 2020Q1, shows up as a surprise. And OLS treats the rate as continuous, although it moves in steps of an eighth or a quarter of a point; the ordered probit, which does not, tells the same story.

Two features of the dynamic projection also bear on the counterfactual. First, holding realized inflation and the output gap fixed over #n-path quarters assumes zero macroeconomic feedback from higher counterfactual policy rates back onto inflation and output; had the bank actually followed the higher path in 2020–2021 or 2025–2026, tighter policy would have damped both, narrowing the gap between the projected and actual rates. Second, the bootstrap resamples the 2002–2017 residuals independently and identically across quarters, which injects the large negative 2008Q4 crisis residual uniformly into simulated future quarters and contributes to the downward skew of both the 90 percent projection band (which dips below zero) and the hike-episode null range (\[#sgn(m.episode.lo), #sgn(m.episode.hi)\]).

= Conclusion

Measured by the whole path of the discount rate, the CBC under Yang has not departed from the rule it followed under Perng in a way this test can detect. Even a permanent shift of two percentage points would have been detected only #pct(det(2)) of the time, so that result settles little.

The data do suggest a change in what the rate responded to. Before 2018 it moved with the output gap and not with inflation. Since 2020 the supplementary regression has it responding to inflation and hardly at all to the gap: the bank held when the gap was large and inflation moderate, and raised when inflation was high and the gap negative. That evidence is moderate, not strong, once the standard errors allow for heteroskedasticity (especially the large pre-2020 crisis residuals). Whether the change reflects a new governor, different shocks or the bank's greater use of credit controls cannot be decided with #nw(moves-b.len()) rate changes. Real-time GDP would remove one source of doubt. A rule written in the inflation forecasts the bank publishes every quarter would test the forward-looking reading directly, and it is the next thing I would try.

#set par(first-line-indent: 0em)
#bibliography("refs.bib", title: "References", style: "chicago-author-date")
