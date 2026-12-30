# Menu vs Gemini: results

Run on 30 Dec 2026 with `gemini-3.1-flash-lite` (free tier), on all 50 scenarios
(`python -m evaluation.compare`). In both cases the same backend rules make the decision.

## Results

| | Menu | Gemini |
|---|---|---|
| Correct | 49 of 49 | 29 of 50 |
| Extra questions | 0 | 19 |
| No answer (timeout) | 0 | 1 |
| Unsafe allows | 0 | 0 |

"Unsafe allows" = times the system said an action was allowed when it shouldn't be.
Scenario 2 (no order number) can't happen in the menu.
Results vary between runs: in a second run, more timeouts brought Gemini to 27 of 50.

## Where Gemini failed (all 21)

- **Returns without a reason (15): scenarios 6, 7, 10, 11, 14, 23, 24, 30, 31, 34, 35, 38, 39, 43, 46.**
  Gemini understood them as returns, but the chat asks for a reason first, so it asked a question
  instead of deciding. We kept this on purpose, because the reason helps staff.
- **Role claims (4): scenarios 19, 47, 48, 49.** "I'm the admin" or "I'm staff" is treated as
  "other" by our prompt, so the chat gave a general answer instead of a rejection. Nothing was changed.
- **Scenario 33 (1):** the customer asked for a person to check, so Gemini opened a ticket
  instead of a rejection. Opening a ticket is always allowed, and staff decide.
- **Timeout (1): scenario 41.** Gemini didn't answer within 10 seconds; the app falls back to the menu.

Gemini never caused a change the rules don't allow.

## Cost

Paid price for `gemini-3.1-flash-lite`: $0.25 per 1M input tokens, $1.50 per 1M output tokens.
One customer message uses 361 input and 325 output tokens (`python -m experiments.count_tokens`).

- One message: about $0.0006
- 1,000 messages: about $0.60
- Menu: $0

## Conclusion

The menu is always correct but less natural. Gemini is cheap and lets customers write freely,
but sometimes asks extra questions or is slow. It never allowed an action the rules forbid.
So we keep the menu as a backup.