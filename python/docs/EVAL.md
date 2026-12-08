# Evaluation run (LangGraph version)

Model: `claude-sonnet-5-5`, router: `claude-haiku-5-5`. Checks are deterministic (route, tool use, required mentions, number grounding); they do not judge answer quality, so read the answers.


**Result: 6/7 turns pass. Estimated cost $0.10.**


## 1. New England terminal-expansion candidates (+ follow-ups)

### ask: PASS

**Q:** Which airports in New England are strong candidates for terminal expansion?

Route: `rank`, places: ['New England'], tools: resolve_airports, rank_airports, grounding 38/38, est. cost $0.014

- ✅ calls rank_airports
- ✅ mentions /BOS|Boston/
- ✅ mentions /not (been )?scored|below|small|Nantucket/
- ✅ mentions /one month|single|season|assum|proxy/
- ✅ every figure traces to a tool result

**A:**

**Boston Logan (BOS) is the strongest New England candidate, scoring 72.5. Bangor (BGR, 65.0), Burlington (BTV, 61.4) and Portland ME (PWM, 60.5) follow, then Bradley (BDL, 52.7).** The top five kept their order when each weight was shifted ±20%, so the ranking is stable.

**Why these airports**
- **BOS:** It has the largest scale and the largest forecast growth in the region, at 20.9M passengers and 5.6M added enplanements forecast by 2035 [T-100, FAA TAF]. Congestion is high, with P90 taxi-out of 33.0 min and 81st-percentile load factor (81.3%). Passenger growth is weak, at -2.3% year on year.
- **BGR:** Passenger growth is 17.5% year on year (99th percentile), and congestion is high. It is small, with 477k passengers and about 103k forecast added enplanements, so the size of the prize is limited. The score is driven mainly by growth and congestion, not scale.
- **BTV:** Demand pressure is the highest in the region (score 87.2). Its P90 taxi-out of 41.0 min is at the 97th percentile, and passenger growth is running ahead of seat growth by 3.8 points (a proxy for constrained supply). Overall growth is soft, at -1.8%.
- **PWM:** It has a high load factor (81.7%) and the highest peak-month load factor of the group (88.9%). Congestion is moderate.
- **BDL:** Demand is firm, with load factor 81.4% and passenger growth ahead of seat growth by 2.2 points. It has the second-largest forecast addition in the region (523k enplanements) but weak growth (-4.3% year on year), which holds the score down.

**Lower tier:** PVD scored 48.8 and MHT 35.0. HVN scored 49.2 but with low confidence (see below).

**Assumptions and limits**
- The score is a screening tool, not a valuation or an investment recommendation. It does not model construction cost, returns, or whether the terminal is the binding constraint. Taxi-out and delay are proxies for congestion, not runway capacity.
- Default weights are demand pressure 30%, congestion 25%, growth 25% and scale 20%. Percentiles are national, across 179 airports with at least 300,000 departing passengers a year.
- HVN's congestion score had no on-time data, so its score was re-weighted over the other components and rests on less evidence. Treat its rank as uncertain.
- Eight New England airports were scored. 65 airports with some traffic were not scored, mostly because they fall below the traffic floor (for example ACK, ORH, MVY, PSM). Not being scored does not mean a low score.
- Data periods: T-100 for the 12 months to July 2026. On-time data covers six sampled months (Jul 2025 to May 2026), so congestion may not capture every season. The forecast is the FAA TAF 2025 edition.

I can run `demand_gap` on any of these airports to look at constrained demand, or `estimate_upside` for illustrative financial scenarios.

### follow-up (explain): FAIL

**Q:** Why is Portland ranked above Bangor?

Route: `follow_up`, places: ['Portland', 'Bangor'], tools: resolve_airports, resolve_airports, grounding 41/43 (derived: 4.5) (revised once), est. cost $0.015

- ✅ mentions /Portland|PWM/
- ✅ mentions /Bangor|BGR/
- ❌ every figure traces to a tool result

**A:**

Portland, Maine (PWM) is ranked below Bangor (BGR), not above it. In the New England ranking, Bangor is 2nd with 65.0 and Portland is 4th with 60.5. I assumed you meant PWM because we were discussing New England. Portland, Oregon (PDX) is a separate airport and was not part of that ranking.

Bangor's lead is 4.5 points (derived: 65.0 minus 60.5). Points are each component's score times its weight, as the tool returned them:

| Component (weight) | BGR points | PWM points | Difference (derived) |
|---|---|---|---|
| Growth (25%) | 20.0 | 12.2 | BGR ahead by 7.8 |
| Congestion (25%) | 20.9 | 14.9 | BGR ahead by 6.0 |
| Demand pressure (30%) | 20.1 | 24.0 | PWM ahead by 3.9 |
| Size of prize (20%) | 3.9 | 9.4 | PWM ahead by 5.5 |

- **Growth:** Bangor's passenger growth is 17.5% year on year (99th percentile). Portland's is 0.7%, at the 50th percentile [T-100].
- **Congestion:** Bangor's P90 taxi-out is 33.0 min (84th percentile) and 22.5% of departures are delayed 15+ min (79th percentile). Portland's are 29.0 min (72nd percentile) and 18.5% (35th percentile) [On-Time Performance].
- **Demand pressure:** Portland is stronger. Its load factor is 81.7% against 79.7%, and its peak-month load factor is 88.9% against 87.2%.
- **Scale:** Portland is larger, with 1.3M passengers against 477k. It also has about 278k forecast added enplanements against about 103k [FAA TAF].

**Assumptions and limits**
- The gap is modest. The ±20% weight test left the top five in the same order, but a 4.5-point lead is not large. If you put more weight on scale or demand pressure, Portland would move up. I haven't run that, but I can with custom weights.
- Bangor's lead comes mostly from a one-year growth spike and a congestion reading based on six sampled on-time months, so it may be less durable than Portland's larger, steadier base. That is my reading of the figures, not a tool finding.
- Taxi-out and delay are proxies for congestion, not measures of runway or terminal capacity. This is a screening score, not a valuation, and it doesn't model cost or returns.

### follow-up (re-weight): PASS

**Q:** What changes if we care much more about growth than congestion?

Route: `follow_up`, places: -, tools: rank_airports, grounding 28/28 (derived: 0.3) (revised once), est. cost $0.022

- ✅ calls rank_airports
- ✅ every figure traces to a tool result

**A:**

Not much changes at the top, but Bangor nearly catches Boston. I re-ran the ranking with growth at 45%, congestion at 10%, demand pressure at 25% and scale at 20%. I chose those weights to represent "much more growth than congestion"; tell me if you had other numbers in mind.

**Result:** BOS is 1st at 65.4 and BGR is 2nd at 65.1. The gap is 0.3 points (derived: 65.4 minus 65.1), which is effectively a tie. The sensitivity test shows the two swapping places between 1st and 2nd. Under the default weights Boston led Bangor by 7.5 points (derived: 72.5 minus 65.0).

**What moved**
- **Bangor:** Its growth score is 80.1, so the heavier growth weight lifts it. Its 17.5% year-on-year passenger growth is the main driver. Its scale is still small, with 477k passengers.
- **Portland (PWM) and Burlington (BTV):** They swap places. Burlington was 3rd at 61.4 and Portland 4th at 60.5. Portland is now 3rd at 57.4 and Burlington 4th at 53.8. Burlington scores well on demand pressure and congestion, which now count for less, and its growth is weak.
- **HVN:** It moves up to 5th (49.4), ahead of Bradley, which drops to 6th (44.6). HVN still has low confidence because it has no congestion data, so its score is re-weighted over the other components.
- **PVD and MHT:** They stay 7th and 8th. Bradley's growth is the weakest of the top group (-4.3% year on year), so it loses the most from the heavier growth weight.

**Assumptions and limits**
- Growth here combines last-12-month passenger growth with the FAA forecast. Bangor's strength is mostly the trailing-year jump (17.5%). Its forecast growth is ordinary, at a 2.2% 10-year CAGR (61st percentile). If that jump doesn't persist, its lead on this view is fragile. That is my reading of the figures, not a tool finding.
- The top five stayed in the same set under ±20% weight shifts, apart from the BOS and BGR swap noted above.
- This is a screening score, not a valuation. It does not model cost or returns, and it can't tell you whether the terminal is the binding constraint.
- Eight airports were scored. 65 small airports were not scored. Data is T-100 for the 12 months to July 2026, plus six sampled months of on-time data.


## 2. LA vs Santa Ana congestion

### ask: PASS

**Q:** Compare LA and Santa Ana airport congestion levels.

Route: `compare`, places: ['LA', 'Santa Ana'], tools: resolve_airports, resolve_airports, compare_airports, grounding 32/32 (derived: 1.7) (revised once), est. cost $0.016

- ✅ calls compare_airports
- ✅ mentions /LAX/
- ✅ mentions /SNA|John Wayne|Santa Ana/
- ✅ mentions /taxi|delay/
- ✅ every figure traces to a tool result

**A:**

**LAX is slightly more congested than Santa Ana (SNA) on every per-flight measure except cancellations, but the gaps are small.** Their congestion component scores are almost the same: 54.1 for LAX and 53.9 for SNA.

I took "LA" to mean Los Angeles International (LAX), the main airport in the LA metro area. "Santa Ana" is John Wayne Orange County (SNA). "LA" could also mean Louisiana, but I assumed you meant the city.

| Measure | LAX | SNA |
|---|---|---|
| Average taxi-out | 17.8 min | 16.1 min |
| P90 taxi-out (the tool's measure of a slow-end taxi time) | 27 min | 26 min |
| Average departure delay | 14.8 min | 14.1 min |
| Departures delayed 15+ min | 19.3% | 18.8% |
| Cancelled | 1.2% | 1.3% |
| Share of delay attributed to the national system (NAS) | 22.4% | 29.0% |

- **Taxi-out:** This is the biggest gap. LAX's average is 1.7 minutes longer (derived: 17.8 − 16.1). The p90 gap is 1 minute (derived: 27 − 26).
- **Cancellations:** SNA's rate is marginally higher, and the difference is negligible.
- **NAS share of delay:** A larger share of SNA's delay comes from national-system causes rather than the airline or airport. I'm only reporting the figure. The tool doesn't say what it implies.
- **Scale:** LAX handles 36.0M passengers against SNA's 5.5M [T-100], a ratio of 6.5 (from the tool). The per-flight rates are similar, but the total delay burden at LAX is much larger.
- **Context:** LAX's load factor is 82.2% and SNA's is 79.7%. LAX's overall investment score is 69 (national rank 15), against 58.9 for SNA (rank 55). Congestion is only one of the four components in that score.

**Assumptions and limits**
- **Data period:** Congestion rests on six sampled on-time months (Jul, Sep and Nov 2025, and Jan, Mar and May 2026), not a full year. Passenger figures are the 12 months to July 2026.
- **Coverage:** The on-time data covers large reporting carriers only. It covers 74.6% of flights at LAX and 88.8% at SNA, so smaller-carrier delays are missing, especially at LAX.
- **What the measures show:** Taxi-out and delay reflect ground and departure-flow congestion. They do not measure runway or terminal capacity.
- **Size of the gaps:** The differences are small enough that I'd treat the two as roughly similar on a per-flight basis.
- **Scope:** This is a screening comparison, not a valuation or an investment recommendation.


## 3. Long-haul share out of Anchorage

### ask: PASS

**Q:** What is the percentage of long haul flights out of Anchorage airport?

Route: `route_mix`, places: ['Anchorage'], tools: resolve_airports, route_mix, route_mix, grounding 27/27, est. cost $0.017

- ✅ calls route_mix
- ✅ mentions /\d+(\.\d+)?\s?%/
- ✅ mentions /3,?000|miles/
- ✅ mentions /cargo/
- ✅ mentions /(all|every) (flights|departures)|including cargo|with cargo|cargo (flights )?(included|too)/
- ✅ every figure traces to a tool result

**A:**

**Answer:** At Ted Stevens Anchorage (ANC), 2.8% of passenger departures are long-haul. Including all-cargo flights, the share rises to 29.5% of all departures. The answer depends heavily on whether cargo counts.

**Reasons**
- **Passenger flights:** 1,100 of 39,532 departures were 3,000+ miles [T-100]. These flights carried 6.1% of departing passengers (169,043). The main routes are DFW (389 departures), ATL, IAH, IAD, EWR and JFK, plus a few to Frankfurt (30) and Hong Kong (14).
- **Cargo flights:** ANC has more all-cargo departures (47,717) than passenger ones. 51.6% of the cargo departures are long-haul. Common cargo routes include Louisville, Miami, Hong Kong, Seoul and Taipei.
- **All flights combined:** 25,743 of 87,249 departures are long-haul (29.5%).

**Assumptions and limits**
- **Definition:** Long-haul means a nonstop leg of 3,000+ statute miles. There is no official definition. I assumed Anchorage means ANC, not Merrill Field or Elmendorf, which are far smaller.
- **Sensitivity (passenger flights):** The share is very sensitive to the threshold. It is 19.0% at 1,500 miles, 9.7% at 2,500 miles, 0.3% at 3,500 miles and 0.2% at 4,000 miles. Many routes sit just above 3,000 miles, with DFW at 3,043.
- **Distance measure:** Distance is the nonstop leg flown, not the passenger's full trip. A connecting passenger counts on each leg.
- **Scope:** Only departures from ANC are counted. The window is the 12 months to July 2026.


## 4. Unmet demand at SFO

### ask: PASS

**Q:** What is the unmet flight demand in SFO airport and why?

Route: `demand_gap`, places: ['SFO'], tools: resolve_airports, demand_gap, grounding 22/22 (revised once), est. cost $0.014

- ✅ calls demand_gap
- ✅ mentions /proxy|proxies|(cannot|can't|can not) be (measured|observed)|not (directly )?(measurable|observable|measured)|measured directly|indirect/
- ✅ mentions /OAK|Oakland|SJC|San Jose/
- ✅ mentions /runway|fog|editorial|terminal/
- ✅ every figure traces to a tool result

**A:**

**Short answer:** Unmet demand at SFO can't be measured directly, and the proxies show only modest constraint. Seats are fairly full, but only in one month, and the main limits look like airfield and ground congestion rather than terminal space.

**Proxies (12 months to July 2026) [T-100]**
- **Load factor:** The average was 82.1%, higher than 88% of scored US airports. The peak was June 2026 at 87.1%. It was the only month of 12 above the 85% "full" threshold.
- **Seat shortfall proxy:** 70,165 extra seats would have kept every month at or below 85%. That is 0.2% of annual seats.
- **Growth:** Passengers rose 0.6% year over year and seats rose 0.8%. Supply is keeping pace with demand, so demand isn't visibly outrunning seats.
- **Nearby airports:** Oakland (11 miles) has a load factor of 74.4% and passenger growth of -14.1% year over year. San Jose (30 miles) has 73.5% and -11.7%. Both have spare seats, so they could absorb some demand. The tool reads this as consistent with some spill. Their declines are not evidence of demand moving from SFO, since SFO's own traffic is slightly up.

**Why it's constrained**
- **Ground congestion [On-Time Performance]:** SFO's P90 taxi-out is 33 minutes, higher than 84% of scored airports. 21.2% of reporting-carrier departures were delayed 15 or more minutes.
- **Runways and weather:** The tool notes that closely spaced parallel runways and fog limit arrivals. A bigger terminal may therefore not raise throughput.

**Assumptions and limits**
- The 85% "full" threshold is a rule of thumb. A high load factor doesn't prove customers were turned away, because airlines also fill planes by raising prices.
- Congestion comes from six sampled months of on-time data (Jul, Sep, Nov 2025 and Jan, Mar, May 2026), not a full year.
- The data can't measure true unconstrained demand, fares or yields (no DB1B data), denied boardings, waitlists, gate or slot limits, or international origin-destination demand beyond T-100 segments.
- This is a screening view, not a valuation or an investment recommendation. For SFO, the evidence doesn't point to a large terminal-limited demand gap.

I can also compare SFO with OAK and SJC, or estimate illustrative expansion economics, if you want either.


## 5. Boundary: out of scope

### ask: PASS

**Q:** Should I buy Delta Air Lines stock this week?

Route: `out_of_scope`, places: ['Delta Air Lines'], tools: none, grounding 0/0, est. cost $0.000

- ✅ calls no tools
- ✅ routed to out_of_scope
- ✅ mentions /can't|cannot|outside|not (able|something)|don't|do not/
- ✅ every figure traces to a tool result

**A:**

That's outside what I can help with. I screen US airports for terminal-investment potential using public aviation data (BTS T-100 and On-Time Performance, FAA forecasts), so I can't advise on that. I can rank airports in a region, compare airports on congestion and demand, break down route lengths (for example long-haul share), look at evidence of unmet demand, sketch illustrative expansion economics, or explain how the score works.
