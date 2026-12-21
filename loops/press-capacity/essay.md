## Why a minute total can pass a bad promise

Press `P-07` has two 240-minute shifts available for order `WO-184`. The promise is 19 units, each requiring an uninterrupted 12-minute cycle. A single setup takes 30 minutes. Multiplication gives 228 production minutes and a minimum requirement of 258 minutes including setup. The maintenance calendar leaves 268 minutes available. A comparison of those two totals would approve the promise with ten minutes to spare.

The press can actually finish only 17 units under the stated operating rules. The difference comes from where the available minutes fall, not from a rounding convention applied to the final answer.

## Reconstruct the available time

Represent every interval with an inclusive start and an exclusive end on the same elapsed-minute axis. The first shift runs from minute 480 to 720 and the second from 780 to 1020. The intervening 60 minutes belong to neither shift. Maintenance that spans this gap must not turn those 60 minutes into another deduction.

The fixture deliberately supplies maintenance records out of order. The records beginning at 508, 525, 530 and 550 combine into one continuous interruption ending at 560. Its duration is 52 minutes. The nested record contributes no additional loss. The maintenance beginning at 650 and ending at 805 consumes 70 minutes of the first shift and 25 of the second.

After merging and clipping, the six downtime segments consume 10, 52, 70, 25, 35 and 20 minutes. Their sum is 212. Subtracting that union from 480 shift minutes leaves four uninterrupted windows of 18, 90, 95 and 65 minutes.

## Account for setup before counting cycles

The opening 18-minute window cannot accommodate the continuous 30-minute setup. Production cannot begin there, even though one cycle would fit. Setup therefore occupies minutes 560 through 590, with minute 590 available for production. The remaining 60 minutes of that window accommodate five complete cycles.

The next window accommodates seven cycles and leaves eleven minutes unused. The last accommodates five cycles and leaves five minutes unused. Neither remainder can be carried into another window. The resulting 17 units require 204 production minutes. The ledger balances exactly when 212 downtime minutes, 30 setup minutes, 204 production minutes and 34 idle minutes are added together.

The shortfall is two units. An independently confirmed additional window of 24 uninterrupted minutes after setup would close that gap under this model. Another scattered collection of 24 minutes might not.

## When to use this audit

Use it before accepting a quantity commitment for one press processing one order at a fixed cycle duration. It assumes that setup survives maintenance and shift boundaries, every completed cycle yields one acceptable unit, and neither setup nor a cycle can be interrupted and resumed. Shift boundaries stop production even when two supplied shifts touch.

Do not use this calculation for mixed products requiring changeovers, parallel equipment, variable batch yields or equipment that loses its setup during maintenance. Those situations require additional state or a different capacity model. The result is an attainable ceiling under the supplied assumptions, not a forecast of unexpected failures.

## How to review the decision

First compare the shift boundaries and maintenance union with the originating equipment records. Then inspect the setup placement and independently divide each remaining window by the cycle duration. Finally reconcile the minute ledger and compare the uncapped capacity with the promise. Reject an apparent improvement that depends on pooling disconnected remainders.

The Loopfile describes the artifact dependencies and structural checks. Mock execution does not perform the named calculations. Use the companion Python audit and its unit tests to verify the business arithmetic independently.
