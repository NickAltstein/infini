# Checking the fold before plating

A booklet can have the correct number of sheets and still deliver the wrong reading sequence. Counting sheets catches a capacity problem. Counting occurrences catches an inventory problem. Neither establishes that a page occupies the position where a reader will encounter it after folding. This audit separates those questions so a prepress engineer can distinguish a missing image from an otherwise complete but incorrectly imposed job.

## Establish the production convention

Use this workflow for one left-to-right saddle-stitched booklet made from nested, duplex sheets with two page positions per face. Obtain the page count from the approved PDF revision, independently of the shop plan. Page numbers are one-based PDF positions, not printed folios. An intentionally empty page already present in the PDF retains its number.

Number sheets from the outermost sheet inward. The front is the face carrying the outside of that sheet when folded. View it upright with the spine running vertically between the two positions. Turn the sheet about its vertical axis and read the back upright, again from left to right. Back left therefore lies behind front right. A shop export using another viewing convention needs an explicit conversion before comparison.

Round the PDF count upward to a multiple of four. Append padding after the final PDF page in reading order, then impose the resulting sequence. Represent padding with JSON `null`, never zero or a fabricated PDF page number. This policy can leave the outside back cover blank. Confirm that placement with production rather than silently moving blanks inside the covers.

## Read the fixture

The synthetic job has 18 PDF pages, 20 logical positions and five sheets. The outer front holds a blank on the left and page 1 on the right. Its back should hold page 2 and another blank. The innermost back should hold pages 10 and 11, which form the center spread.

All five submitted sheets are present. Both required blanks are also present by count. Nevertheless, the outer back carries page 14 in its right position, while sheet 4 has a blank where page 14 belongs. A blank-count check would accept that substitution.

Sheet 2 has pages 17 and 4 on its back instead of 4 and 17. Their sum remains 21, the expected complementary sum for this booklet. Both numbers occur exactly once. Only the coordinate comparison exposes their exchange. Sheet 3 repeats page 6 across its back, displacing page 15. The complete report consequently contains five incorrect positions, one reciprocal numbered pair, one missing number and one repeated number.

## Review and release

Start with missing or extra sheet IDs because an omitted sheet can explain several inventory findings. Next inspect repeated-page addresses against the expected values. Keep the legitimate occurrence of page 6 on the left and restore page 15 on the right. Reverse the exchanged pair on sheet 2 and restore the two displaced values involving page 14. Regenerate the shop plan and audit the new export rather than editing the report.

The companion Python function is the executable reference. The CLI mock exercises workflow shape and artifact declarations without executing the named business actions. A successful mock run is not production approval. Malformed inputs raise `ValueError` rather than producing a misleading decision.

## Limits

Do not apply this mapping to perfect binding, multiple independently folded signatures, separate cover stocks or right-to-left layouts. The 400-page input ceiling bounds the reference implementation, not the stitcher's mechanical capacity. The audit cannot inspect PDF artwork, orientation, creep, trim, bleed or actual duplex settings. Even a passing map warrants a folded proof and confirmation that the counted PDF is the revision sent to press.
