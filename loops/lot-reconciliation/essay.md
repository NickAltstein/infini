# Twelve units on hold, four in the wrong place

A warehouse coordinator receives two reports at the end of a shift. The inventory export lists twelve units of a product in a particular lot. The hold ledger also lists twelve. Someone reading the totals could reasonably close the ticket. But the West warehouse has eight units and holds for four. East has four units and holds for eight. A phone call to West is overdue. The ticket needs evidence at the level where the warehouse team actually works.

This loop gives the coordinator a short list of questions to take to each site. It runs after a responsible person has identified the affected products and lots and obtained snapshots from the same reporting cutoff. Its purpose is limited to comparing records. A match tells us that two quantities agree. A warehouse employee still has to establish what happened on the floor.

## Start with the scope

The first input is a list of product and lot pairs. Suppliers can reuse a printed lot number across products. The example deliberately includes a third product with the same lot number. Including its twelve units would double the apparent inventory and send someone looking for a discrepancy outside the approved scope. The comparison preserves leading zeroes because a change in identifier format requires an explicit mapping from the source owner.

Each ledger supplies one quantity for a site, product and lot. A site with three separate storage bins must aggregate its bin export before running this check. A repeated line might describe a second bin or a retry of the same export. Guessing which interpretation to use could conceal a shortage. The validator rejects duplicate keys so the source owner can resolve the ambiguity. It also rejects fractional and negative quantities. This example assumes countable units. A team tracking bulk materials by weight needs a different quantity contract.

## Keep the missing rows visible

A comparison that starts with inventory and looks up holds can silently discard a hold recorded against an unknown warehouse. The reverse comparison can drop inventory that never received a hold entry. Walking the union of the two sets of keys keeps both cases visible. An explicit zero means that a source reported a count of zero. A missing record leaves the quantity unknown. The distinction matters when deciding whether to request a new export or ask a site to check its ledger.

There is another way to disappear from a report. An affected lot may have no stock rows anywhere. The coverage section lists these pairs separately. A coordinator can investigate whether that product has already sold through, whether the export omitted a site, or whether a supplier changed its naming convention. Even a report with zero row exceptions deserves this second check.

## Review and repeat

The last step checks the set of output keys and the row count against the relevant inputs. It catches a truncated report and a repeated row replacing a different site. Sorting the results makes it practical to compare two runs after a correction. Retain both original exports and their timestamps in the approved internal system. Take fresh snapshots together if either ledger changes during review.

Do not use this procedure to identify affected shipments, trace components through manufacturing, authorize release of goods or certify completion of a recall. Those decisions require other evidence and accountable staff. Two incomplete exports can agree perfectly. Even complete ledgers may describe the same units twice if sites use different ownership rules for stock in transit. Resolve those definitions with the operations team before interpreting any result.
