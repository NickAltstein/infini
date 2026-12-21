## When a falling register represents water flow

A facility historian can record a smaller water meter value than the preceding sample even though water continued flowing forward. The register may have crossed its display limit, a technician may have reset it, or one of the readings may be wrong. Adding the register modulus to every negative difference treats three different situations as the same event. It also misses uncertainty in long intervals where the displayed value increases or stays unchanged.

Use this workflow to review a single forward-only meter before incorporating its measurements into an engineering water balance. It requires a known register modulus, a defensible maximum flow rate and a complete record of service resets. The output distinguishes measured increments from unresolved intervals. It does not calculate charges or allocate consumption to customers.

## Establish the physical envelope

The synthetic meter displays integers from 0 through 9,999 L. Its modulus is 10,000 L, not the largest displayed number. The maximum flow is 150 L/min. All timestamps are elapsed seconds from the first observation. The model assumes exact whole-litre increments between measurement boundaries, including service events.

For each uninterrupted measurement leg, multiply elapsed seconds by the maximum litres per minute and divide by 60, rounding down. At 12 seconds the ceiling is 30 L. The register falls from 9,970 L to zero. Forward movement requires at least 30 L, and another complete revolution would require 10,030 L. Exactly one wrap fits. The following 25 seconds permit 62 whole litres, which matches the increase from zero to 62 L.

A register difference establishes a sequence of possible volumes rather than necessarily establishing one volume. Each additional revolution adds 10,000 L. The audit retains every physically feasible alternative through its first value, last value and spacing. It never needs to enumerate a long outage one revolution at a time.

## Preserve service boundaries

Work order WO-47 records a reset to zero at second 53. The preceding observation was 62 L at second 37. No technician recorded the register immediately before resetting it. Those 16 seconds admit every whole-litre volume from zero through 40 L. The subsequent observation of 8 L at second 57 resolves the four seconds after service independently. Its ceiling is 10 L.

Treating the entire interval as a rollover would require 9,946 L in 20 seconds. Treating the reset as proof of zero preceding consumption would discard valid possibilities. Requesting the missing register photograph or maintenance entry addresses the actual evidence gap.

## Review ambiguous and contradictory evidence

The next two observations both display 8 L, separated by 4,000 seconds. The physical ceiling is exactly 10,000 L. Both no movement and one complete revolution fit. An intermediate observation could distinguish them. A tighter ceiling is appropriate only if independent hydraulic evidence supports it.

The final reading rises from 8 L to 88 L in 20 seconds. The minimum required volume is 80 L against a ceiling of 50 L. Check timestamps, transcription and the configured hydraulic limit before accepting either endpoint. The audit reports an inconsistent history, a resolved subtotal of 100 L and no overall total. The subtotal describes locally resolved legs, not an independently verified facility balance.

## Know the operating limits

Do not apply this model to reversing meters, undocumented replacements, incomplete service logs or registers whose fractional rounding affects feasibility. A displayed change of 63 L can be compatible with 62.5 L of actual movement when fractional readings are truncated. Such instruments need an uncertainty model.

The CLI mock checks workflow shape without executing the named actions. Run the companion audit against the fixture and compare the complete result with the expected dictionary before adapting the input contract to a historian export.
