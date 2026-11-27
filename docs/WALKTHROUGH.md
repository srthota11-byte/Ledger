# Portfolio walkthrough

Allow about five minutes. Use a fresh checkout and its new local database; all records below are fictional. Follow [Run locally](../README.md#run-locally) in two terminals, then open Ledger. Do **not** choose Explore demo for this walkthrough: that adds a different dataset. If a checkout already has records, use a separate fresh checkout rather than deleting your data.

While reviewing the redesign draft, obtain its branch in a new folder (GitHub access to this private repository is required):

```bash
git clone --branch codex/hallmark-redesign https://github.com/srthota11-byte/Ledger.git Ledger-portfolio-demo
cd Ledger-portfolio-demo
```

Run the README commands from that folder. The backend creates `backend/data/ledger.db` there when started from `backend`; it does not use another checkout's database.

## Import three fictional records

1. Choose **Import CSV** (the upload icon on mobile), then select [`sample-data/portfolio-credit-review.csv`](../sample-data/portfolio-credit-review.csv) from your checkout.
2. Choose **One signed amount column**. Map Date → `Date`, Description → `Description`, Amount → `Amount`, and Account → `Account`.
3. Under **In this file, positive amounts represent**, select **Money spent (debits)**. This fixture uses positive `50.00` for spending and negative `-1000.00` / `-1200.00` for money received. Ledger normalizes these to −5,000¢, +100,000¢, and +120,000¢ respectively.
4. Choose **Preview import**. Confirm three valid rows, with Fictional Cafe −$50.00, Fictional Salary $1,000.00, and Fictional Pay $1,200.00. Commit with **Import 3 rows**.
5. On **Overview**, choose **Clear range** if needed and confirm **Displayed range: All time**. These fixed dates work regardless of the current calendar date.

Salary is confidently inferred as Income. “Fictional Pay” is deliberately ambiguous: the positive sign does not establish whether it is income, a refund, or a transfer.

| All time | Before review | After review |
|---|---:|---:|
| Income | $1,000.00 / 100,000¢ | $2,200.00 / 220,000¢ |
| Expenses | $50.00 / 5,000¢ | $50.00 / 5,000¢ |
| Net cash flow | $950.00 / 95,000¢ | $2,150.00 / 215,000¢ |
| Credits needing review | 1 / $1,200.00 / 120,000¢ | 0 / $0.00 / 0¢ |

## Make an explicit review decision

1. In Overview's separate credits notice, choose **Review credits**. Transactions opens with **Needs review (positive credits)** applied and one matching record, **Fictional Pay**.
2. Choose that row's **Edit** action. Change **Type** from **Needs review: keep unresolved** to **Income**. Keep its amount, date, and other fields unchanged; choose **Save transaction**.
3. The applied review filter now has no matching records. Return to **Overview**. Verify the after-review column above: income rises by exactly **120,000¢ ($1,200.00)**; expenses stay unchanged. The unresolved-credit notice disappears. This is a user classification for this fictional example, not a claim that every credit described as “Pay” is income.

Optional: restart the backend with the same command and reload the app. The three records and saved Income classification remain in this checkout's SQLite database.

## Optional: export

In **Settings → Data ownership**, choose **Export all transactions**. The downloaded CSV has one header and three data rows, even if Transactions still has its empty review filter applied. Signed amounts are `1000.00`, `-50.00`, and `1200.00`; the two credits have kind `income`, and the cafe has kind `expense`. Ordering is deterministic; compare by description. Export is for viewing and analysis, not a complete Ledger backup.

Re-importing the unchanged fixture adds zero rows. To repeat the before-review scenario, use another fresh checkout with a new database.

## Captured working app

All screenshots below use only this three-record fixture. Desktop viewports were 1440 px wide, cropped to the main workspace; the mobile viewport is 390 px wide. Images contain no browser chrome or local paths, and their only account label is the fixture's Fictional checking. The three WebP images total less than 90 KB.

![Desktop Overview before review: All time income $1,000.00, expenses $50.00, net cash flow $950.00, and a separate $1,200.00 credit needing review.](images/overview-desktop.webp)

![Transactions reached through Review credits: Fictional Pay is the only matching record, with $1,200.00 and Needs review displayed beside its Edit action.](images/credit-review-desktop.webp)

![Mobile Overview after classification: All time income $2,200.00, expenses $50.00, and net cash flow $2,150.00; date controls and Import CSV remain available.](images/overview-mobile.webp)
