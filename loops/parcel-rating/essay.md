# Where a carrier rounds the weight changes the bill

Suppose a warehouse ships a heavy box of bolts beside a large box of foam. The two boxes travel under one consignment number. On the loading dock, the bolts are heavy for their size and the foam takes up space for very little weight. A carrier might price each carton using whichever measurement demands more capacity. If the billing system combines the measurements before it compares them, part of that capacity disappears from the calculation.

The distinction matters even when an invoice balances. A clerk who sees the same total in the warehouse export and the invoice might approve the whole batch. One customer could then absorb a charge that belongs to another. An investigation needs the individual amounts, the records that support them and a clear account of which records the comparison left out.

## Choose the unit of comparison

This example uses a fictional rate card. The carrier divides cubic centimetres by 5,000 to obtain kilograms of dimensional weight. It takes the larger of physical and dimensional weight for each carton, rounds up to a half kilogram and charges 125 US cents per increment. It adds those increments across the cartons in one shipment. The invoice supplies one base charge at that final level.

Look at MIX in the fixture. Carton A weighs 1,500 grams on the scale and occupies 1,000 cubic centimetres. Carton B weighs 200 grams and occupies 7,500 cubic centimetres. Each carton contributes three increments. The correct base charge is six times 125 cents, or $7.50.

Now pool the measurements. The scale total is 1,700 grams. The combined volume also converts to 1,700 grams. Rounding that number up gives four increments and a charge of $5.00. That matches the invoice. The difference suggests a precise question for the carrier about how its system grouped the cartons. The invoice alone cannot prove what happened.

## Keep competing explanations visible

The second shipment, ROUND, contains two cartons of 501 grams each. Each carton crosses the half-kilogram boundary by just one gram. Rounding each independently costs four increments. Adding their billable weights first costs three. Combining the original scale and volume measurements also costs three. Both alternatives reproduce the invoice, so the review keeps both. Picking the first matching explanation would imply a certainty that the data does not support.

A third shipment, EXTRA, contains a single carton. Neither alternative can explain the extra $3.75. That overcharge offsets the shortfalls on MIX and ROUND exactly. The summary retains separate totals, which keeps all three discrepancies visible when the net difference is zero.

## Make the evidence reproducible

The calculation keeps weights as integers scaled by the dimensional divisor. Comparing the scaled numerators preserves fractional grams. The only ceiling operation occurs at a tariff boundary. A second calculation in the test suite uses exact fractions to check all three interpretations across 500 repeatable cases. A separate fixture test compares the full review with the expected files, including the identity of each disputed shipment.

A repeated carton identifier invalidates the input because it makes the package count uncertain. A missing invoice line, a missing manifest or multiple charges place the affected shipment on hold. Other shipments can still be reviewed. A charge of zero remains a real observation. This matters when a carrier waives a base charge without adding an explanation to its export.

Use this pattern when the contract explicitly prices each carton and produces a single base charge per shipment. Split out taxes, credits, fuel and remote-area surcharges upstream. A contract with tiered pricing, minimum fees, mixed currencies or a different measurement policy needs its own rating function and examples. When the contract is unclear, keep the shipment under review and obtain the rate card before taking action.
