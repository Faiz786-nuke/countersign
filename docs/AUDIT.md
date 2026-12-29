# Audit of the prototype

What we found in commit `a1341c7`, in order of severity. “Reproduced” means we ran the original code and saw it happen.
The original files are in [`legacy/`](../legacy).

| # | Finding | Evidence | What replaced it |
|---|---|---|---|
| 1 | **Remote code execution.** `Main.py` runs rule conditions with `eval(condition, {"__builtins__": None}, data)`. Python objects can reach `os.system` without builtins, and `POST /rules` has no authentication. | Reproduced: a rule posted over HTTP ran a shell command. | A parsed and interpreted rule language. The exploit is in `test_rule_language.py`. |
| 2 | **The main path never worked.** The `INSERT` has 6 values for a 7-column table, so any payment that no rule matched failed to save. | Reproduced: `{"error": "table transactions has 7 columns but 6 values were supplied"}`, with status 200. | `test_model_path_saves_the_payment` |
| 3 | **CSV uploads skipped rules.** CSV values stayed text, `"5000000" > 1000000` raised `TypeError`, and the handler printed it and carried on. | Reproduced: a ₹50,00,000 payment blocked as JSON passed as CSV. | Values are typed at the edge. `test_rules_apply_to_csv_values` |
| 4 | **“Unsafe” meant safe.** A rule approved the payment if its label contained “safe”, which “Unsafe merchant” does. | Reproduced: `is_fraud: false`. | Rules have an explicit effect. `test_a_rule_called_unsafe_does_not_approve` |
| 5 | **Training and serving disagreed.** Training scaled the numbers and label-encoded channels as they appear in the data (`w`, `W`, `mobile`, …). Serving did not scale, and mapped `online`, `mobile` and `pos` to 0, 1 and 2. | Read from the code. | One scikit-learn `Pipeline`, used by both. |
| 6 | **A default rule matched everything.** `payer_browser_anonymous > 5` | Measured: 99.99% of the dataset. | Backtests, before a rule is saved. |
| 7 | **No record of anything.** Rule hits and batch results were returned and forgotten. | Read from the code. | Payments, rule hits as they were at the time, and an event log. |
| 8 | **Deleting a rule renumbered the rest.** | Reproduced. | Ids are never reused. `test_rule_ids_are_stable` |
| 9 | **Stored XSS.** Rule text was inserted with `innerHTML`. | Read from the code. | React escapes text, and a Content-Security-Policy backs it up. |
| 10 | **Failures looked like successes.** Most errors returned status 200. | Reproduced. | Problem details (RFC 9457) with real status codes. |
| 11 | **No evidence for the model.** The training script printed no metrics and sampled without a seed. | Read from the code. | Repeated, grouped cross-validation, saved beside the model. |
| 12 | **Several programs, one product.** Detection was copied into three files, and rule management into two. The README described endpoints and fields that did not exist. | Read from the code. | One service. The API reference is generated from it. |
| 13 | **Fraud reports went nowhere.** `fraud_report_api.py` stored them, and nothing read them. | Read from the code. | A report opens a case and counts towards the measured results. `test_reports.py` |

## What the data can and cannot say

- 172,926 payments over six days, 1 to 6 November 2024. **11 are fraud, from 7 payers.**
- One “payer” id covers 61% of the rows, so it must be a placeholder. The demo data treats it as unknown.
- Three channels are spelled nine ways. `W` has 5 frauds and `w` has none in 114,369 rows. That may be a real
  difference between two systems, or an accident of so few frauds. We merge them, because we cannot tell which.
- Bank, browser and payment mode are anonymous codes.
