## Why matching totals are insufficient

A departmental archive transfer can balance numerically while leaving required folders behind. A box label describes a claim about a particular interval, not just a quantity. Adding label lengths discards the information needed to distinguish two boxes claiming the same folders from two boxes covering adjacent folders. The receiving department needs that distinction before accepting physical custody.

The synthetic transfer from D-17 to D-42 contains seven boxes. Its retention manifest requires 39 folders across four series. The labels also claim 39 folders. Nevertheless, the correct decision is HOLD. Seven required positions have no covering box, two claims duplicate required positions and five claims fall outside the manifest. These discrepancies cancel exactly in the aggregate.

## Reconcile positions rather than quantities

Series S-100 requires folders 101 through 120. B-011 claims 101 through 108, B-012 claims 107 through 111 and B-013 claims 114 through 120. Their inclusive lengths are eight, five and seven. Together they equal the required 20. The first two boxes both claim folders 107 and 108. Neither covers 112 or 113. Comparing just the lowest and highest folder numbers would also miss both defects.

The reference implementation converts each inclusive box span into an entry at its first folder and an exit immediately after its last folder. It inserts the two manifest boundaries into the same event stream. After sorting distinct boundaries, it maintains the active box set during one forward sweep per series. Coverage cannot change between consecutive boundaries, so an entire interval can be classified without visiting individual folder numbers.

Applying all changes at a boundary before examining the next interval matters. S-200 contains a singleton box covering folder 1 and another covering 2 through 9. The exit of the first and the entry of the second coincide at 2. There is no overlap or gap.

## Account for every claim

The join includes series appearing on either side. S-300 requires five folders but has no box. S-400 requires 8 through 12 while B-041 claims 6 through 13, producing three outside claims. B-091 contributes two more claims under unlisted S-900. Dropping unmatched series before reconciliation would conceal seven of these discrepancies.

For each series, subtract missing positions from the required count, then add extra copies inside the manifest and every outside claim. The result must equal the independently accumulated label length. An outside interval covered by two boxes receives both an overlap flag and an outside flag. Its claims enter the outside count only, avoiding double accounting.

## Deployment and review

Use this check before dispatch or at receiving intake when each series has one contiguous required range and each physical box carries one range from one series. Do not use it for intentional numbering holes, mixed-series boxes, authorized duplicate sets or manifests with multiple disjoint ranges per series. Those cases require a different input contract. The sweep scales with boundary count rather than folder count, although reporting many simultaneously active box codes can increase output size.

Review HOLD findings against the physical labels and approved manifest. Open the implicated boxes under normal records procedures, investigate uncovered intervals with the sending department and correct the source inventory before repeating reconciliation. Never infer actual contents from a label alone. READY_FOR_REVIEW means only that the declared ranges reconcile. It does not establish retention eligibility, authorize disposal or acknowledge custody.

The Loopfile describes the dependency graph and artifact checks. CLI mock execution exercises that shape without executing the named actions. Use the independent Python audit and its tests to verify the arithmetic and decision rules locally.
