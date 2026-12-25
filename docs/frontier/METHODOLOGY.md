# How SOSora decides what to check next

SOSora ranks unconfirmed roads by one question: **which answer would tell us most about who can still be reached?**
The code is [`priority.py`](../../backend/app/frontier/priority.py). It uses no AI model. Every number comes from the road graph and the reports.

## The measure

1. Each unconfirmed road is either open or blocked. With *n* such roads there are 2ⁿ combinations.
2. For each combination, the road graph decides which households the base can reach.
3. Each combination gets a working weight from the report counts: `P(blocked) = (blocked + 1) / (blocked + passable + 2)`. Old reports count half. Duplicates and "can't tell" reports do not count.
4. A household's uncertainty is the Shannon entropy of "reachable or not" across all combinations. It is 0 bits when every combination agrees, and 1 bit when it is a coin flip.
5. **Information value of a road = total household uncertainty now − expected total once that road's state is known.** This is the mutual information between the road and each household's access, added up. The unit is bits.

A road can be damaged, busy and heavily reported and still score 0, because its answer changes nobody's access. A road with one report can rank first.

Up to 12 roads, SOSora calculates every combination. Above 12 it uses 4,096 seeded random samples, and the screen says so.

### Making it fast enough

Searching an 86,254-edge graph 2ⁿ times would be too slow. SOSora searches once from the base and once from the far end of each uncertain road segment, then answers every combination from those stored results. Tests compare it with the original routing engine on random sets of closed roads.

### How stable is a ranking?

Each ranking is recalculated under three assumptions: weights from the evidence, 50/50 for every road, and a cautious version. If a road's rank depends on the assumption, Command shows the range.

## The exercise

- 10 real crossings and 24 synthetic households around Swannanoa, North Carolina. Nine crossings have reports at the start. A resident can raise the tenth.
- The reports are scripted to include duplicates, contradictions, old observations and three that were stuck on offline phones.
- Hidden road states are drawn from a seed. The default seed, 26, was fixed before looking at any result.
- You have 4 field checks. A check returns the hidden state. Nothing is recorded until a person approves it.
- After the second check, a simulated road crew reports one road for free.

This exercise was written to teach. Its result is an illustration, not evidence.

## The benchmark

```bash
cd backend && .venv/bin/python -m app.frontier.benchmark
```

Three strategies get the same reports, hidden states and 4 checks: **information value**, **first in, first out**, and **random** (average of 20 seeded runs). There are 120 scenarios per condition, seeds 0 to 119. None are discarded.

**Main measure: wrong access calls.** After the checks, each household gets its best current answer, reachable or not. We count how many disagree with the hidden states, out of 60. Our method does not optimize this number directly. It does optimize bits, so doing well on bits is expected and proves little.

| Condition | No checks | First in, first out | Random | Information value | vs first in, first out: better / same / worse |
|---|---:|---:|---:|---:|---:|
| Critical crossings | 0.53 | 0.22 | 0.26 | **0.00** | 11 / 109 / 0 |
| Critical crossings, 15% of checks wrong | 0.53 | 0.41 | 0.43 | **0.31** | 10 / 106 / 4 |
| Critical crossings, misleading reports | 1.14 | 0.52 | 0.56 | **0.00** | 27 / 93 / 0 |
| Any bridges | 0.20 | 0.05 | 0.10 | **0.00** | 2 / 118 / 0 |
| Ordinary roads | 0.68 | 0.33 | 0.40 | **0.00** | 18 / 102 / 0 |
| Concentrated damage † | 6.12 | 3.97 | 3.97 | **0.17** | 53 / 63 / 4 |
| Concentrated damage, 15% of checks wrong † | 6.12 | 5.20 | 5.45 | **3.57** | 44 / 55 / 21 |

† **Added after the first run.** The first five conditions left almost nothing to get wrong, because few of the uncertain roads mattered and 4 checks covered them. The added conditions put every uncertain road and household where access is at stake. The original five are unchanged. Judge the added ones with that in mind.

### What it shows

- **Usually it makes no difference.** Ties are the most common result in 6 of 7 conditions.
- It helps when important unknowns outnumber the checks.
- **It depends on accurate checks.** With 15% of checks wrong, it still wins on average but does worse than first in, first out in 21 of 120 concentrated scenarios. For the original critical crossings with wrong checks, the 95% interval for the average difference includes zero (−0.08 to 0.28).
- Seeds where it lost are listed on the Evaluation page.

## Limits

- Everything is synthetic, on one real road map. Nothing here measures performance in a real disaster.
- Working weights are not calibrated probabilities.
- Roads are treated as independent. Real flood damage is often correlated.
- Roads nobody has reported count as open.
- Every household counts equally. Medical need does not change the ranking.
- Reachable means a path exists in the graph. It does not mean a road is safe.
- The ranking looks one check ahead. It does not plan all four together.
- In the benchmark, each road is blocked with probability 0.4 and each report is right 75% of the time unless stated. Those are our choices, not measured rates.

## Other hazards

The six incident types share one engine, map and set of roads. A type changes the wording, the causes a resident can pick, the practice question and how quickly reports go stale. Flood is the complete exercise. SOSora does not predict fire spread, flooding, structural damage or evacuation safety.
