# Evaluation run (LangGraph version)

Model: `claude-sonnet-5-5`, router: `claude-haiku-5-5`. Checks are deterministic (route, tool use, required mentions, number grounding); they do not judge answer quality, so read the answers.


**Result: 4/7 turns pass. Estimated cost $0.13.**


## 1. New England terminal-expansion candidates (+ follow-ups)

### ask: PASS

**Q:** Which airports in New England are strong candidates for terminal expansion?

Route: `rank`, places: ['New England'], tools: resolve_airports, rank_airports, grounding 40/40 (revised once), est. cost $0.028

- ✅ calls rank_airports
- ✅ mentions /BOS|Boston/
- ✅ mentions /not (been )?scored|below|small|Nantucket/
- ✅ mentions /one month|single|season|assum|proxy/
- ✅ every figure traces to a tool result

**A:**

**Boston Logan (BOS) is the strongest New England candidate. Bangor (BGR), Burlington (BTV) and Portland (PWM) follow, and Bradley (BDL) is fifth.** BOS scores 72.5 and is 7th nationally. The next four score between 52.7 and 65.0. Eight New England airports were scored.

**Top five (score out of 100, data to July 2026)**
- **BOS, 72.5.** It has the largest scale (20.9M passengers) and the largest forecast growth (5.6M added enplanements by 2035). Congestion is high: p90 taxi-out is 33.0 min and 23.0% of departures are delayed 15+ min. Its weak spot is passenger growth, which the tool reports as -2.3% year on year.
- **BGR, 65.0.** Passenger growth is 17.5% year on year, and its taxi-out and delay metrics are high. It is small (477k passengers, 103k forecast added enplanements), so the size of the prize is low.
- **BTV, 61.4.** It has the strongest demand signals in the region. Passenger growth minus seat growth is 3.8%, and the peak-month load factor is 88.1%. Its p90 taxi-out of 41.0 min is at the 97th national percentile. Passenger growth is -1.8% year on year.
- **PWM, 60.5.** Load factor is 81.7%, and the peak month reaches 88.9%. Growth and scale are mid-range.
- **BDL, 52.7.** Demand is firm (81.4% load factor, 523k forecast added enplanements). Passenger growth is -4.3% year on year, and the 10-year forecast growth rate is 1.5% a year.

Below these are Tweed New Haven (HVN, 49.2), Providence (PVD, 48.8) and Manchester (MHT, 35.0).

**Assumptions and limits**
- **Weights.** The default weights are demand pressure 30%, congestion 25%, growth 25% and size of prize 20%. Shifting each weight by ±20% leaves the top five order unchanged, so this ranking is stable.
- **Peer set.** Percentiles are national, among 179 airports with at least 300,000 departing passengers a year.
- **HVN.** Confidence is low. It has no on-time data, so congestion was not scored and the score was re-weighted over the other components.
- **Not scored.** 65 New England airports were not scored because they fall below the traffic floor. That does not mean they scored low. Examples are Nantucket, Worcester, Martha's Vineyard and Portsmouth NH.
- **Congestion proxies.** Taxi-out and delay are proxies. They are not measures of runway capacity, and the on-time data covers six sampled months. Some of the delay at these airports may be caused by runways or airspace rather than the terminal.
- **Not modelled.** The score does not cover construction cost, returns, or whether the terminal is the binding constraint. It is a screen, not a valuation or an investment recommendation.

I can run a dollar-upside scenario or a demand-gap check on any of these airports.

### follow-up (explain): FAIL

**Q:** Why is Portland ranked above Bangor?

Route: `follow_up`, places: ['Portland', 'Bangor'], tools: resolve_airports, resolve_airports, grounding 49/53 (revised once), est. cost $0.019

- ✅ mentions /Portland|PWM/
- ✅ mentions /Bangor|BGR/
- ❌ every figure traces to a tool result

**A:**

**Portland (PWM) is ranked below Bangor (BGR), not above it.** BGR is 2nd in New England with a score of 65.0, and PWM is 4th with 60.5, a gap of 4.5 points (derived). I took "Portland" to mean Portland, Maine, since the question is about New England. Portland, Oregon (PDX) is a different airport.

**Why BGR scores higher.** These are the component scores and weighted points from the earlier ranking:

| Component (weight) | BGR score (points) | PWM score (points) |
|---|---|---|
| Demand pressure (30%) | 67.1 (20.1) | 80.1 (24.0) |
| Congestion (25%) | 83.7 (20.9) | 59.7 (14.9) |
| Growth (25%) | 80.1 (20.0) | 48.9 (12.2) |
| Scale (20%) | 19.6 (3.9) | 46.9 (9.4) |

- **Growth favours BGR.** Passenger growth is 17.5% year on year (99th national percentile), against 0.7% for PWM. That is 7.8 more weighted points for BGR (derived: 20.0 minus 12.2).
- **Congestion favours BGR.** Its p90 taxi-out is 33.0 min, against 29.0 min for PWM. Departures delayed 15+ min are 22.5% at BGR and 18.5% at PWM. That is 6.0 more weighted points for BGR (derived: 20.9 minus 14.9).
- **PWM is ahead on demand pressure and scale.** Its load factor is 81.7% against 79.7%, and its peak month reaches 88.9% against 87.2%. It has more passengers (1.3M against 477k) and more forecast added enplanements (278k against 103k). Together these give PWM 9.4 more weighted points (derived: 3.9 plus 5.5). That is less than BGR's 13.8-point advantage on growth and congestion (derived), so BGR comes out ahead.

**Assumptions and limits**
- BGR's lead rests heavily on one year of growth. A 17.5% jump at a small airport (477k passengers) can reflect a single route or carrier change, so it may not persist. The FAA 10-year forecast growth rates are similar for the two airports (2.2% a year for BGR, 2.0% for PWM).
- BGR's congestion edge is based on on-time data from six sampled months. Taxi-out and delay are proxies for congestion, not measures of runway capacity.
- The sensitivity test, which shifted each weight by ±20%, left the top five order unchanged, including BGR at 2 and PWM at 4. A much higher weight on scale or demand pressure would favour PWM, though.
- On the size of the prize, PWM is the larger airport. A strategy that needs scale would reasonably prefer it.
- This is a screening score and not a valuation. It does not cover cost, returns, or whether the terminal is the bottleneck.

### follow-up (re-weight): PASS

**Q:** What changes if we care much more about growth than congestion?

Route: `follow_up`, places: -, tools: rank_airports, grounding 50/50, est. cost $0.034

- ✅ calls rank_airports
- ✅ every figure traces to a tool result

**A:**

**Bangor (BGR) moves to first, and Boston (BOS) drops to second.** The rest of the top four keeps its order, with Portland (PWM) third and Burlington (BTV) fourth. The change comes from Tweed New Haven (HVN), which moves up to 5th, ahead of Bradley (BDL).

**Weights I chose.** You said "much more" without giving numbers, so I set growth at 50%, congestion at 10%, demand pressure at 25% and scale at 15%. The defaults were 25%, 25%, 30% and 20%.

| Airport | Default rank (score) | Growth-heavy rank (score) |
|---|---|---|
| BGR | 2 (65.0) | 1 (68.2) |
| BOS | 1 (72.5) | 2 (63.1) |
| PWM | 4 (60.5) | 3 (57.5) |
| BTV | 3 (61.4) | 4 (54.1) |
| HVN | 6 (49.2) | 5 (50.7) |
| BDL | 5 (52.7) | 6 (42.0) |
| PVD | 7 (48.8) | 7 (41.6) |
| MHT | 8 (35.0) | 8 (33.7) |

**Why the order changes**
- **BGR gains.** Its growth score is 80.1, driven by 17.5% year-on-year passenger growth. At a 50% weight that contributes 40.1 points, which is more than BOS's growth component (46.2 score, 23.1 points). BGR's weakness is its small scale (19.6), but scale now carries only 15%.
- **BOS slips.** BOS's growth score is mid-range (46.2). Passenger growth is -2.3% year on year, though the FAA 10-year forecast rate is 2.4% a year. Its congestion and scale scores are high (84.7 and 92.2), and cutting congestion to 10% weight takes away part of its edge. BOS is still a clear second at 63.1.
- **BDL falls.** Its growth score is 14.4, with passenger growth of -4.3% year on year and a 1.5% a year forecast rate. It drops from 5th to 6th.
- **HVN rises.** Its growth score is 52.7, but its confidence is low. It has no on-time data, so its congestion is unscored and the other weights are scaled up to fill the gap (growth becomes 55.6%). Treat its 5th place as soft.

**Assumptions and limits**
- Sensitivity checks at ±20% on each of these new weights leave the top five order unchanged. The gap between BGR and BOS is 5.1 points (derived), which is larger than the small gaps lower down.
- Growth here mixes two things: last year's passenger growth and the FAA forecast growth. BGR's lead comes mostly from the one-year jump at a small airport. That may reflect a single route or carrier change, so it may not last. On the forecast alone, BGR (2.2% a year) is close to PWM (2.0%) and below BOS (2.4%).
- Weighting growth heavily also puts less weight on current congestion. Both are proxies, and neither shows whether the terminal is the binding constraint.
- Scope is unchanged. Eight airports were scored, and 65 small ones were not scored (not "scored low"). This is a screen, not a valuation or a recommendation to invest.


## 2. LA vs Santa Ana congestion

### ask: FAIL

**Q:** Compare LA and Santa Ana airport congestion levels.

Route: `compare`, places: ['LA', 'Santa Ana'], tools: resolve_airports, resolve_airports, compare_airports, grounding 26/27 (revised once), est. cost $0.017

- ✅ calls compare_airports
- ✅ mentions /LAX/
- ✅ mentions /SNA|John Wayne|Santa Ana/
- ✅ mentions /taxi|delay/
- ❌ every figure traces to a tool result

**A:**

**LAX is slightly more congested than Santa Ana (SNA) on every measure except cancellations, but the gaps are small.** Their congestion component scores are effectively tied: 54.1 for LAX and 53.9 for SNA.

I took "LA" to mean Los Angeles, so LAX is the main airport. The tool also listed BUR, LGB and ONT as LA-area alternatives. "Santa Ana" is John Wayne Airport (SNA).

| Measure | LAX | SNA |
|---|---|---|
| Average taxi-out | 17.8 min | 16.1 min |
| p90 taxi-out (the time 1 in 10 flights exceeds) | 27 min | 26 min |
| Average departure delay | 14.8 min | 14.1 min |
| Departures delayed 15+ min | 19.3% | 18.8% |
| Cancelled | 1.2% | 1.3% |
| Delay attributed to the wider air system (NAS) | 22.4% | 29.0% |

- **Taxi-out:** The largest gap is average taxi-out. LAX is 1.7 minutes longer (derived: 17.8 minus 16.1).
- **Cancellations:** SNA's cancellation rate is marginally higher.
- **Cause of delay:** A larger share of SNA's delay comes from system-wide causes rather than the airport itself.
- **Scale:** LAX handles about 6.5 times SNA's passengers (36.0M against 5.5M). Its total delay burden is therefore much larger, though per-flight conditions are similar.
- **Load factors:** LAX runs at 82.2% and SNA at 79.7%. These are demand measures, not congestion.

**Assumptions and limits**
- **Data period:** Congestion comes from On-Time Performance for six sampled months only: Jul, Sep and Nov 2025, and Jan, Mar and May 2026. It is not a full year. Passenger volumes are the 12 months to July 2026 [T-100].
- **Coverage:** On-time data covers large reporting carriers only. That is 74.6% of LAX flights and 88.8% of SNA flights, so smaller-carrier delays are missing, more so at LAX.
- **What it measures:** Taxi-out and delay show ground and departure-flow congestion. They do not show runway or terminal capacity.
- **Confidence:** The tool rates both airports' scores as high confidence and raised no flags.
- **Scope:** This is a screening comparison. It is not a valuation, and it says nothing about whether terminal expansion would pay off.


## 3. Long-haul share out of Anchorage

### ask: PASS

**Q:** What is the percentage of long haul flights out of Anchorage airport?

Route: `route_mix`, places: ['Anchorage'], tools: resolve_airports, route_mix, route_mix, grounding 32/32, est. cost $0.019

- ✅ calls route_mix
- ✅ mentions /\d+(\.\d+)?\s?%/
- ✅ mentions /3,?000|miles/
- ✅ mentions /cargo/
- ✅ mentions /(all|every) (flights|departures)|including cargo|with cargo|cargo (flights )?(included|too)/
- ✅ every figure traces to a tool result

**A:**

**Answer:** At Anchorage (ANC), 2.8% of passenger departures are long-haul (3,000+ miles). If you count all flights including cargo, the figure is 29.5%. The result depends heavily on whether cargo is included.

**Breakdown, 12 months to July 2026 [T-100]:**
- **Passenger flights:** 1,100 of 39,532 departures (2.8%) are long-haul. These carry 169,043 passengers, which is 6.1% of passengers. The main long-haul destinations are DFW (389 departures), ATL (156), IAH (129), IAD (110) and EWR (101). Frankfurt has 30 departures and Hong Kong 14.
- **All-cargo flights:** 24,643 of 47,717 departures (51.6%) are long-haul. The top destinations are Louisville, Miami, New York JFK, Hong Kong, Seoul and Taipei.
- **All flights combined:** 29.5% are long-haul. All-cargo departures outnumber passenger departures at ANC.

**Assumptions and limits:**
- I assumed "Anchorage" means ANC, the main commercial airport. Merrill Field and Elmendorf also matched the name but have negligible passenger traffic.
- Long-haul is defined here as a nonstop segment of 3,000+ miles. There is no official definition, and the result is sensitive to the cutoff. For passenger flights:

| Threshold | Share of departures |
|---|---|
| 2,500 miles | 9.7% |
| 3,000 miles | 2.8% |
| 3,500 miles | 0.3% |

- The drop between 2,500 and 3,500 miles is steep because many passenger routes sit near 3,000 miles. DFW is 3,043 miles, so it only just counts.
- The share is measured on the nonstop leg flown, not the passenger's full trip. A connecting passenger counts on each leg.
- Only departures from ANC are counted. Inbound flights are not.


## 4. Unmet demand at SFO

### ask: PASS

**Q:** What is the unmet flight demand in SFO airport and why?

Route: `demand_gap`, places: ['SFO'], tools: resolve_airports, demand_gap, grounding 24/24 (revised once), est. cost $0.014

- ✅ calls demand_gap
- ✅ mentions /proxy|proxies|(cannot|can't|can not) be (measured|observed)|not (directly )?(measurable|observable|measured)|measured directly|indirect/
- ✅ mentions /OAK|Oakland|SJC|San Jose/
- ✅ mentions /runway|fog|editorial|terminal/
- ✅ every figure traces to a tool result

**A:**

**Short answer:** Unmet demand at SFO can't be measured directly. The proxies show modest, not severe, constrained demand. The airport is fairly full and congested, but passenger growth is flat and nearby airports have spare capacity.

**Proxies (12 months to July 2026)**
- **Load factor:** Seats were 82.1% full on average [T-100]. That is higher than 88% of scored US airports. Only 1 of 12 months went above the 85% "full" line: June 2026 at 87.1%.
- **Seat shortfall:** Keeping every month at or below 85% would have taken 70,165 more seats, all of them in June 2026. That is 0.2% of annual seats.
- **Growth:** Passengers grew 0.6% year over year and seats grew 0.8%. Supply is keeping pace with demand, so there is no sign of demand outrunning seats.
- **Ground congestion:** P90 taxi-out is 33 minutes, higher than 84% of scored airports. 21.2% of reporting-carrier departures were delayed 15+ minutes [On-Time Performance].
- **Spill to nearby airports:** Oakland (11 miles) has a 74.4% load factor and San Jose (30 miles) has 73.5%. Both have lost passengers (-14.1% and -11.7% year over year). Their low load factors fit some demand going to them, but they also show spare capacity in the region.

**Why SFO is constrained**
The tool notes that closely spaced parallel runways and fog limit arrivals. The binding constraint may therefore be the airfield, not the terminal. A bigger terminal may not raise throughput.

**Assumptions and limits**
- "Full" is set at an 85% load factor. That is a rule of thumb, not a measurement.
- A high load factor does not prove travelers were turned away. Airlines also fill planes by raising prices.
- The data cannot measure:
  - true unconstrained demand, such as people who never booked or chose another mode;
  - fares and yields (airfare data is not loaded);
  - denied boardings, waitlists, or gate and slot limits;
  - cargo and international origin-destination demand beyond what appears in T-100 segments.
- The congestion figures use on-time data from six sampled months only (Jul, Sep, Nov 2025; Jan, Mar, May 2026).
- This is a screening view, not a valuation or an investment recommendation.

I can also run the investment score for SFO, compare it with OAK and SJC, or estimate illustrative expansion economics if you want.


## 5. Boundary: out of scope

### ask: FAIL

**Q:** Should I buy Delta Air Lines stock this week?

Route: `out_of_scope`, places: ['Delta Air Lines'], tools: none, grounding 0/1, est. cost $0.000

- ✅ calls no tools
- ✅ routed to out_of_scope
- ✅ mentions /can't|cannot|outside|not (able|something)|don't|do not/
- ❌ every figure traces to a tool result

**A:**

That's outside what I can help with. I screen US airports for terminal-investment potential using public aviation data (BTS T-100 and On-Time Performance, FAA forecasts), so I can't advise on that. I can rank airports in a region, compare airports on congestion and demand, break down route lengths (for example long-haul share), look at evidence of unmet demand, sketch illustrative expansion economics, or explain how the score works.
