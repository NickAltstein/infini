# The missing track is part of the result

Imagine a post-production team delivering a training film to three regional
offices. A new cut moves a graphic by half a second. The editor sends the
locked timing template to three vendors. Two packages return on time. The
third never arrives. A report that checks every file in the delivery folder
can still say that everything passed. The most important fact about the
release is a file that the report never opened.

## Start with the order

The coordinator records the cut and the list of languages on the original
order. The vendor folder supplies the observed list. Keeping these separate
lets the first step identify omissions, unexpected deliveries and a file
that someone might otherwise mistake for a replacement. A later step must
account for every requested track exactly once. That gives the coordinator
a useful question to ask on a deadline. Which language is still waiting,
and who needs to act?

Only timing information crosses this boundary. Stable identifiers let an
editor look up the dialogue in the editing system. A reviewer can reproduce
the arithmetic with a short manifest even when a vendor cannot share a
transcript. Cut IDs and locale names can still be sensitive. Use neutral
labels if the report will leave the production team.

## Join before measuring

Row positions make a tempting shortcut. Suppose a translator drops cue B.
If the comparison pairs the third original cue with the third surviving
translation, every later row can look wrong. One omission has turned into
a page of timing corrections. Matching by the IDs issued for the locked
cut leaves a single missing cue and preserves the meaning of the remaining
comparisons. Duplicate IDs make the match ambiguous, so the track goes
back for review.

The sample uses integer milliseconds. For each common cue we record signed
offsets when either endpoint exceeds the agreed tolerance. The sign tells
the editor whether the boundary is early or late. Equality at the limit
passes. Overlap is a separate check. Two edits can each stay within tolerance
and still put two cues on screen together. A long cue can also cover several
short ones. Tracking the furthest end seen so far catches that case even
after the first short cue has ended.

## Two decisions with different audiences

The workflow can finish successfully while the delivery is on hold. A missing
Italian file is a useful, complete result for the workflow. Repeating a model
call until the report says clear would hide the exception. One pass and
a bounded retry for transient step failures keep this distinction visible.
Run the deterministic companion check to establish the delivery decision.
The mock trace lets developers inspect step order and expected artifacts.
A valid JSON file alone says nothing about whether its contents are correct.

The coordinator can now request a corrected French file and locate the missing
Italian delivery. On the next run, a fresh report directory keeps evidence
from both attempts separate. Even a clear result only answers the timing
question. A language reviewer still has to judge accuracy, meaning and
readability, and an editor has to confirm the picture version.

## When to choose another process

Some languages need two shorter cues where the original uses one. A
documentary may deliberately display two speakers at once. An open-ended
subtitle translation project may have no stable cue IDs at all. Those teams
need a mapping or an editorial alignment pass before this policy is useful.
Increasing the tolerance cannot repair a broken correspondence. Use this
loop when a delivery agreement really does require a shared cue layout,
and keep any exceptions visible to the people who own the cut.
