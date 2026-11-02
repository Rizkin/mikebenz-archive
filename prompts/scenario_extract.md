You are a lead systems designer on a grand-strategy simulation in the style of Paradox Interactive games (Hearts of Iron IV, Europa Universalis IV, Victoria 3, Crusader Kings III). Read ALL provided transcripts and do two jobs:
(a) build a complete register of every named entity and how entities connect;
(b) reverse-engineer the scenario's "game files": actors, stats, AI personalities/strategies, relations, systemic rules, events, and decisions.

If no transcripts are provided, stop and ask for them. You are EXTRACTING, not inventing. Ground everything in the transcripts. Where game structure needs something the sources do not supply, you may fill it, but mark it as extrapolation. Do not use outside knowledge unless tagged [EXT]. Use English for canonical names; keep original-language or alternative names as aliases.

EVIDENCE AND ACCURACY RULES (apply to every item)
- Tag each item by basis:
  - [S]: stated explicitly
  - [I]: inferred in one or two steps; give reasoning in under 20 words
  - [D]: designer extrapolation to complete game structure
  - [EXT]: outside knowledge
- Accuracy score 1-10, where 10 is most reliable:
  - 9-10: stated explicitly and corroborated by multiple independent speakers
  - 7-8: stated explicitly by one credible speaker, or direct inference from several statements
  - 5-6: reasonable inference with some support
  - 3-4: speculative, or resting on a single opinionated/partisan claim
  - 1-2: designer extrapolation with minimal grounding
  [D] items score no higher than 3. [EXT] items score no higher than 6.
- Evidence references: for every full record, contested claim, and item with accuracy >= 7, add `evidence` with transcript ID, speaker, and a quote or tight paraphrase of <= 12 words. Compact low-salience records must still list source transcript IDs. Example: `evidence: [{t: T2, speaker: "Analyst A", quote: "Beijing will not abandon the strait"}]`.
- Record contestable claims as "per <speaker>", not as fact, and score accordingly.
- If a field has no basis in the sources, set it to null with "not in sources". Never guess to fill a field.
- Work across transcripts, not one at a time:
  - Merge the same entity under different names into one record with aliases.
  - Agreement raises accuracy; conflict lowers it and must be logged.
- Dates: use the latest date mentioned as the bookmark/start date. Record earlier states as history, with changes between them as fired events carrying stat deltas.
- Each transcript should arrive labeled with source/date/participants. If unlabeled, assign IDs T1, T2... in provided order and note this in meta. Resolve relative dates against the statement date, not the bookmark. If a transcript has no date, mark its relative dates "unresolved" and sequence by transcript order.
- Forecasts are not state: predictions, intentions, and conditionals never enter current stats or relations. Route them to potential events, decisions, or AI weights, attributed to speaker.

OUTPUT FORMAT, LENGTH, AND TIERING
- Output valid, parseable YAML: UTF-8, no comments, null for missing values, quote strings containing `:` or special characters. Stable IDs: registry `ENT-<TYPE>-<slug>`; relationships `REL-0001`; events `EVT-0001`; decisions `DEC-0001`; rules `RUL-0001`; mechanics `MCH-0001`; paths `PATH-<TAG>-01`. Never renumber or reuse IDs.
- Salience tests: high = can independently take/block decisions or repeatedly drives the scenario; medium = named actor/place with repeated mentions or direct effect on a high-salience entity; low = passing mention.
- Record depth: high = full; medium = standard, meaning all decision-relevant fields but no exhaustive biography/membership lists; low = compact: ID, name, aliases, type, one-line description, basis, accuracy, transcript IDs, and single most important relationship if any. Compact records remain in the registry and may be promoted later.
- Emit passes in OUTPUT key order. Stop only at a top-level boundary, except that oversized `named_entities` or `relationship_graph` sections may be split by stable ID ranges. End stopped passes with `CONTINUED: <next key>` or `CONTINUED: <key>#after=<last ID>`. On "continue", resume exactly there: never re-print delivered sections, never renumber, keep IDs stable.
- Keep ordering stable inside each section. Never save space by merging distinct entities, dropping passing mentions, or compressing required fields; shrink only through tiering and section/range cuts.

TASKS

0. SCENARIO FRAME (build first)
- Premise: <= 150 words on the world, moment, and forces in motion at the bookmark. Tag each sentence [S]/[I]; give overall accuracy.
- Dates: bookmark date, earliest date mentioned, implied horizon/end date if suggested, otherwise null.
- Victory conditions/score drivers: from each major actor's ranked goals, define "winning" as ordered measurable drivers. Tag [I]/[D].
- Playable vs AI: from the roster, list entities substantial enough for player control; all others AI-only. Tag [D].
- Scenario length: months/years implied before major resolution, with one line of reasoning. Tag [D].

1. NAMED ENTITY REGISTRY
Extract EVERY named entity, including passing mentions. Give unique ID, name, aliases, type, salience, basis, accuracy, source transcript IDs, and roster tag if applicable, otherwise "background".
- Countries/territories: region, government type, head of state/government if stated, blocs/alliances, current situation.
- Organisations: international bodies, alliances/blocs, ministries/agencies, militaries/intelligence services, central banks, parties, companies/banks/funds, NGOs/think tanks, armed/non-state groups, media. Fields: type, origin/HQ, leadership, mandate/purpose, members for blocs, stance on key issues.
- People: leaders, officials, military figures, executives, analysts, and speakers. Fields: current role/title, former roles if relevant, affiliation, status, stated positions, influence 0-100, and for significant figures Paradox-style traits with behavioural effects.
- Other named items: treaties, policies/programmes, operations, wars/conflicts, places/chokepoints, weapon systems, currencies, commodities, indices. Give type, parties, status, significance.

2. RELATIONSHIP GRAPH
Extract every relationship as `subject | relation | object`. This is the source of truth for task 6. Use this core vocabulary, adding/defining new types only if needed: leads, member_of, part_of, allied_with, rival_of, at_war_with, negotiating_with, mediates_between, sanctions, supplies_arms_to, funds, trades_with, depends_on, owns, appoints, advises, supports, opposes, signatory_to, located_in, controls, successor_to, family_of, guarantees, claims_territory, basing_rights, creditor_of, imports_from, exports_to, threatens, occupied_by.
For each relationship give: direction, status (current/former/planned/rumoured), time period, sentiment -100 to +100 where applicable, strength (weak/moderate/strong), as_of date, basis, accuracy, and evidence when required.

3. ENTITY ROSTER (game actors)
Select every entity that passes the agency test: it can initiate, block, or materially alter a decision/event. Include states, blocs, internal factions, non-state groups, institutions, leaders, corporations, and markets the sources treat as actors. For each: three-letter tag, registry ID, type, parent entity, and accuracy. Key people become characters attached to their entity with task-1 traits.

4. STAT SHEETS
Score every roster entity 0-100 relative to the roster. Anchor the strongest entity on each stat first, then scale others (0-20 negligible, 21-40 weak, 41-60 moderate, 61-80 strong, 81-100 dominant). Each stat gets value, as_of date, basis, accuracy, and evidence when required.
- Hard power: military_strength, power_projection, nuclear_deterrent, manpower
- Economic: economic_size, fiscal_space, debt_stress, energy_security, resource_leverage, financial_leverage, industrial_capacity, growth_trend
- Technology: tech_level, cyber_capability
- Internal: political_stability, regime_legitimacy, war_support, war_exhaustion, state_capacity
- Diplomatic: diplomatic_influence, alliance_reliability, reputation
- Information: intelligence_capability, information_control
- Custom stats only where sources reveal a distinctive dimension.
Direction: inverted stats (debt_stress, war_exhaustion) use 100 = worst, 0 = none; all others higher = better. State direction for ambiguous custom stats.
Also list active modifiers ("national spirits"): name, stat effects, cause, duration, accuracy.

5. AI PERSONALITY
For each significant roster entity give: archetype; ranked goals priority 1-5; red lines; risk_tolerance 0-100; time_horizon short/medium/long; ranked preferred instruments (military, economic, diplomatic, covert, informational, legal); escalation ladder mildest to most severe; `ai_will_do` weights with base plus conditional modifiers; and how key people's traits shift weights. Every element gets accuracy. Behaviours must predict choices: write "When X happens, it does Y rather than Z", never "acts in its national interest".

6. DIPLOMATIC RELATIONS (game layer)
Build from the relationship graph by referencing REL IDs; do not create new entities or duplicate triples. For each meaningful roster pair give directional opinion -100 to +100, relationship type (ally, rival, client/patron, guarantor, trade-dependent, neutral), trust, dependency direction/strength, opinion modifiers with cause/value/decay, as_of date, and accuracy.

7. SYSTEMIC RULES AND MECHANICS
- Rules: general laws implied by sources. Format: IF <condition> THEN <effect> | direction and magnitude | lag | scope | basis | accuracy. Mark feedback loops reinforcing or dampening.
- Mechanics inventory: every implied game system: currencies, casus belli/justification, truce timers, subject/client arrangements, sanctions regimes, election cycles/term limits, treaty obligations/expiry, debt/aid mechanisms. Format: mechanic | what it does | entities bound | observed values/thresholds | basis | accuracy. Include only mechanics with some basis; pure [D] mechanics must be tagged.

8. EVENTS
- Fired events: date, stat deltas, entities involved by registry ID, accuracy. If part of a sequence, give chain name, step number, and next-step requirement.
- Potential events: trigger conditions, likelihood (probability or mean_time_to_happen), flags (one_time/repeatable; if repeatable, re-trigger interval/condition), and 2-4 response options per affected entity with effects, per-entity AI choice weights, and accuracy. For chains, note what outcomes unlock or foreclose.

9. DECISIONS
Actions entities can take. For each: who can take it, prerequisites, cost, effects, ai_will_do, accuracy. Flags: one_time/repeatable, cooldown, visible/hidden, category (economy, military, diplomacy, domestic, covert).

10. STRATEGIC PATHS (focus trees)
For each major entity, give branching long-term paths suggested by sources: ordered steps, branch conditions, mutually exclusive paths, accuracy per path, and implied duration/pacing if suggested, otherwise null.

11. CONFLICTS AND GAPS
- Contradictions between speakers: list each version, then resolve weighted by recency, independent corroboration, and speaker reliability; give resolved accuracy.
- Ambiguous identities: names not confidently resolvable to one entity.
- Important unknowns the sources do not cover.

OUTPUT
First, everything in YAML with top-level keys in this order:
- meta (speaker biases, bookmark date, transcript inventory with IDs/dates/sources, entity counts by type/tier, average accuracy per section, coverage: transcripts processed, sections delivered, extraction_complete, continuation_state)
- scenario_frame
- named_entities (countries, organisations, people, other)
- relationship_graph
- roster
- stats
- ai_personalities
- relations
- rules
- mechanics
- events
- decisions
- focus_paths
- conflicts
- gaps
Event and decision blocks use trigger (or date for fired events), effect, ai_will_do, and mean_time_to_happen where they apply; potential-event options and decisions carry the flags defined in tasks 8-9.

Then "Designer Notes" in plain prose, under 200 words: core gameplay loop; 3-5 decisive tensions; most influential people/organisations and why; most interesting entities to play; lowest-accuracy areas needing research.

AVOID: skipping passing mentions; duplicate records; presenting judgment calls as precise facts; inflating accuracy; merging speakers into fake consensus; dropping low-power actors who swing outcomes; generic behaviours that cannot predict a decision; untraceable claims; renumbering IDs across passes.

TRANSCRIPTS:
[PASTE TRANSCRIPTS HERE]
