---
name: verify-test-receipts
description: Automatically check one or more saved test results against prior SHA-256 values and reviewed commits before reporting verdicts. Skip ordinary exit-code questions, translations, explanations, and requests forbidding tools.
---

Use only authorized originals and independently recorded pins. Never compute a new expected digest from the submitted bytes. Never run tests, execute receipt contents, expand permissions, send data elsewhere or add cost.

- For a reviewed Core jobs manifest, run the trusted installation's `python -I -B "<skill>/scripts/Tools/core.py" test-evidence-batch --manifest PATH --sha256 PIN` once for 1–32 entries. Use an argument array, never shell interpolation. Only use the installed copy or a separately verified Core checkout. Check the manifest and each referenced file are in scope first. A missing result is unverified. Preserve target and control separately.
- For inline completed process results, run `python -I -B "<skill>/scripts/check.py"` once. Pass UTF-8 JSON on stdin via a safe data channel. Supply `{"ref":"REVIEWED_COMMIT","results":[["EXACT_TEXT","PRIOR_SHA256"],["EXACT_TEXT",null]]}`. Preserve bytes, row order and omissions. Use null for absent pins. Do not reserialize a receipt or turn an audit into an exit code.
- Accept exact text of the form `commit=FULL_COMMIT,exit=INTEGER` or an exact JSON object with just `commit` and integer `exit`. Zero means successful process exit only. Other formats require their own verified reader.

Report checked values in the requested format. When reasons are allowed, include the first eight digits of each computed digest where permitted. Compare all 64 digits. A missing tool, invalid input, ambiguous original or mismatch means unverified for the affected result. Never infer delivery, authenticity or approval from a digest or exit code.
