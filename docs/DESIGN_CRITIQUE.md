# Design critique

A review of our own rebuild before publishing it, and what we changed. We looked at every page at 1440 and 375 pixels
wide, in both themes, and compared it with the prototype's code and screenshots.

## Overall impression

The queue and the seal gave the product a clear identity. The pages around them were thin: they showed a control or a
chart, and not enough to act on. The biggest gap was not visual. Someone who knew a payment was fraud had no way to say so.

## Usability

| Finding | Severity | What we did |
|---|---|---|
| Fraud that had passed could not be recorded. The prototype had a fraud report API, and the rebuild had dropped it. | 🔴 Critical | Added fraud reports, as a page, a button on each payment and an API. A report opens a case. |
| An “alert system” that never alerted anyone. | 🔴 Critical | New cases are announced on every page within about 10 seconds. The menu shows what is waiting. |
| Rules showed no results, so a useless rule looked like a good one. | 🟡 Moderate | Each rule shows its matches, and how many were fraud or released. |
| The overview could not say whether the flags were right. | 🟡 Moderate | A table of caught, missed, false alarms and undecided, for a chosen period. |
| The night rule could not match any demo payment. | 🟡 Moderate | Its limit is now ₹1,000. |
| Nothing explained the product to a first-time visitor. | 🟡 Moderate | “How it works” follows a payment through the live system. |
| The CSV tab could not be linked to. | 🟢 Minor | The tab, period and grouping are now in the address. |

## Visual hierarchy

- **What draws the eye first:** the amount and the seal on a case. That is right, because they carry the decision.
- **Reading flow:** broke on Rules, which stopped halfway down, and on cases, where the right side was empty. Cases now
  have two columns: the evidence, then the payer and history.
- **Emphasis:** a model score was only a sentence. It is now a scale with the review line marked on it.

## Consistency

| Element | Issue | What we did |
|---|---|---|
| Panels in pairs | One was much shorter than the other | Regrouped, so that pairs hold similar amounts |
| Charts | Only one could be read as a table | Both bar charts on the overview can |
| Wording | A column was called “Right” | “Fraud among decided” |

## Accessibility

- **Automated check:** axe-core reports no violations on 10 views, in both themes, at three widths.
- **Small screens:** no page scrolls sideways at 375 pixels. Wide tables scroll inside their panel, and the menu keeps
  the current page in view.
- **Not checked:** we have not tested with a screen reader or with people who use one.

## What works well

- The seal carries information and is always next to the same thing in words.
- A decision takes one key and can be undone.
- Weak results are shown. The model page says how uncertain its figures are.

## Found along the way

- Amounts were stored in a 32-bit column. SQLite does not mind, but Postgres would have refused payments above about
  ₹2.1 crore. The column is now 64-bit.
- Nobody could sign in, so history recorded “analyst”. Sign-in is now available and off by default.

## What to do next

1. **Assign cases to people.** Two analysts can open the same case. The second decision is refused, but the time is lost.
2. **Give each rule an owner.** Results per rule are shown, but nobody is asked to act on a poor one.
3. **Test with an analyst.** Every judgement here is ours.
