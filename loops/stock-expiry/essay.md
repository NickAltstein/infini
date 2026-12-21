## When the stock count is misleading

The NORTH warehouse holds 20 gaskets in the June 1 snapshot and has requests for exactly 20 gaskets. A quantity comparison would clear the schedule. Only 17 can be assigned under the stated shelf-life rules. A planner needs to understand that difference before committing to the work schedule or requesting additional supplies.

Run this rehearsal when reviewing dated maintenance kits, production consumables or other supplies with lot eligibility requirements. Use a consistent snapshot of quantities available for planning. Remove existing reservations upstream if they are not available to these requests. Each quantity must represent whole units of the corresponding SKU.

## Define the allocation contract

A request can draw only from its own warehouse and SKU. Its earliest acceptable expiry is the requested use date plus the minimum remaining calendar days. Equality qualifies. A zero-day requirement therefore permits consumption on the printed expiry date. A five-day requirement on June 5 accepts June 10 but rejects June 9.

Process requests chronologically, retaining input order within a date. Within each matching inventory group, prefer earlier expiry and retain input order when expiries match. These are separate ordering decisions. Persist source row order when exporting the snapshot so that repeated rehearsals use the same priorities. Sorting identifiers instead would change which request receives scarce stock and which tied lot appears in the draw history.

## Trace the contested lots

R9 and R2 both need gaskets on June 5 with five days remaining. Their eligible pool contains 11 units. R9 draws five from Z9 and two from A1. Both lots expire June 10, but Z9 occurs first in the source. R2 receives the remaining two from A1 and two from L2, leaving two of its six units uncovered.

At that decision, D5 still contains four units and M7 contains three. Neither meets the June 10 floor. Q0 contains another two units already expired before use. Recording these exclusions at decision time matters because subsequent requests consume some of that evidence.

R3 needs five units on June 5 with no additional shelf life. It takes all four from D5 on its expiry date and one from M7. R5 takes another from M7 on June 7. The last unit in M7 cannot cover R8 on June 8. The six remaining SOUTH gaskets cannot cover it either because the rehearsal never assumes a transfer.

## Review the report

Start with the shortage records rather than the aggregate fill count. R2 needs two more eligible gaskets. R8 needs one. R6 needs a valve expiring no earlier than June 13, while all six available valves expire June 12. Confirm the requested dates and minimums with their owners before considering replacement supply. Do not interpret excluded units as permission to relax a requirement.

Reconcile the 35 opening units to 20 allocated and 15 remaining. Separately reconcile 24 requested units to 20 allocated and four short. Check each lot individually because aggregate conservation cannot detect a draw from the wrong warehouse. Compare the complete local audit result with the expected dictionary. The CLI mock checks workflow shape and does not execute the named allocation actions.

## Limits of the rehearsal

This is a chronological greedy policy, not an optimizer for competing priorities. It assumes all listed supplies are already available and ignores future receipts, quarantine transitions, substitutions and time-of-day cutoffs. It cannot establish physical inventory accuracy. Do not use it to release picks, authorize disposal or promise delivery. Refresh the snapshot and rehearse again after any material change to availability or demand.
