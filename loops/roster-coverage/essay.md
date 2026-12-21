# Who is answering the phone at midnight?

A support lead has two overnight desks, chat and phone. Each needs one person. The schedule says Alex covers chat until 00:15. Kim signs off the phone at midnight and Alex takes over. Lin joins chat at 00:15. Both columns in the spreadsheet look full. At midnight Alex must choose between two queues. A lead scanning one column at a time could easily approve this plan.

The first fixture describes just that quarter hour. The second moves the chat handoff to midnight, leaving the phone assignments untouched. No names, timestamps or assignments come from a real roster. Two small snapshots make the change easy for a reviewer to inspect. A reviewer can also see why asking Lin to arrive early without releasing Alex from chat would leave a conflict in the record.

## Compare two snapshots

The workflow assigns the initial review and proposed change to separate steps with no dependency between them. The reviewer waits for both. Each input contains every required interval and every shift relevant to the decision. The workflow has no write access to a scheduling system. Publishing a revision is a separate decision for the duty manager.

Count distinct people at each desk between adjacent boundaries. An interval includes its start and excludes its end. This lets a person leave one desk at exactly the instant they join another. Convert instants to UTC before sorting. Local midnight in the fixture and 16:00 UTC on the preceding date refer to the same instant. A repeated clock reading during a daylight saving transition needs its offset too. The checker rejects ambiguous local times.

One person can occupy only one seat. Two records for the same person at the same desk add one person to the count. Simultaneous shifts at different desks remove that person from both counts until the lead confirms which assignment stands. This conservative rule describes confirmed coverage. Two desks short of one confirmed person each may need only one additional employee once an assignment is clarified. The report preserves the conflicting shift identifiers so a lead can investigate that distinction.

Unrelated handoffs can generate extra time boundaries. If the findings on both sides of a boundary are identical, the checker joins them. A five-minute gap remains visible even when the reporting system usually groups activity by the hour. Empty shifts leave required periods uncovered. Missing requirements, contradictory minimums, duplicate shift identifiers and references to unknown desks stop the review.

## What a passing trace means

The reference mock simulates the agent steps. Supplying the loop directory as the working directory enables three real checks. Two independently compare the complete audit reports with hand-written expectations. A third runs the local regression tests. The first snapshot must produce a review decision, including the conflicting assignments and both affected desks. A verified trace therefore demonstrates that the gap was detected and the proposed revision covers it. A user who only sees the trace outcome needs both reports to interpret that outcome.

## Where to draw the line

Use this pattern when a supervisor has two frozen rosters and an explicit minimum staffing rule. Export stable staff aliases instead of names. Include assignments on either side of midnight. Breaks must already be reflected in shift boundaries. If a desk has changing requirements, supply consecutive non-overlapping intervals.

This checker assumes that a recorded assignment implies qualification. It has no evidence of actual attendance. It cannot decide whether a proposed change complies with employment rules, whether a customer will meet a response target, or whether a manager can ask Lin to start early. When staff can serve several desks concurrently or a team shares an on-call pool, agree on a capacity model before drawing conclusions from these counts.
