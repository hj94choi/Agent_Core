# Results guide

[Quick start](../QUICKSTART.md) · [Command reference](../QUICKSTART.md#command-reference)

## Assess a project result

**Start at the first output someone can actually use.** For a spreadsheet, reopen the saved workbook, check the requested calculation against source data and confirm an existing formula still works. For a bug fix, reproduce the failure, try the fixed path and exercise an unaffected path. A build alone cannot answer those questions. If deployment, installation or user acceptance was requested, keep it in the original plan until observed.

Keep one private record per task. Use existing checks and include failed attempts. Save the [original delivery commitment](Delivery.md#reconcile-delivery) before work. Record what makes the output usable, which behavior must survive and when follow-up observation ends. A later correction reopens the same case, even after a successful merge.

### Optional local check

Pass the following fields as one UTF-8 JSON object on stdin to `python -I -B Tools/core.py outcome --accepted DIGEST`. Use the intake commitment as `DIGEST`. The command reads the supplied record only. Save the result with that case in the existing authorized project record and verify the saved copy.

| Field | What to provide |
| --- | --- |
| `delivery` | The current full [delivery object](Delivery.md#reconcile-delivery), including receipts and control. |
| `core` | Full Core revision actually used, or `null` if unknown. |
| `origin` | `live` for an observed project task, `retrospective` for reconstructed history or `simulation` for a rehearsal. |
| `window` | `closed` only after observing the agreed interval from the first usable output through the endpoint. Use `open` while watching, or `unknown` for gaps. |
| `events` | Checks and corrective user turns, oldest first. |

Each check has four fields. Use the exact output commit or file digest as `artifact` and a separate SHA-256 digest of the private check record as `proof`. Use lowercase hex. Both `target` and `control` take `PASS`, `FAIL` or `UNVERIFIED`. They describe the requested behavior and the preservation check, respectively. Include an unverified entry when the first attempt lacks evidence. The first check is not necessarily the first model response.

For a live task, include three space-separated tokens in the receipt that verifies the final output. Use `core=HEX artifact=HEX proof=HEX` with the actual identifiers. Keep the evidence reference alongside them. That step must cover all planned writes, either itself or through dependencies including assigned reviews. A preview cannot verify a later export. For several outputs use an existing final review and identify the checked set with a manifest digest. Changing a receipt invalidates dependent bindings. Never backfill old evidence or repeat effects to obtain a score.

Add `{"turn":"T2"}` for a correction or user restart. Use the same anonymous ID for the same turn. Exclude approvals, new requests, intentional pauses and scripted retries. Keep those separately in the project record. A fresh check must follow a correction. Replaying a prior proof cannot close it.

The [worked tests](../Tools/Tests/test_outcome.py) show a successful check, reopened work and a verified repair. Exit 0 means `VERIFIED` under the supplied evidence. Exit 1 means inspect the status and fields. Exit 2 means invalid input. The host still checks the referenced evidence and any required approvals. The command cannot authenticate receipts or infer a [Core benefit](../EVALUATION.md#using-real-project-results).

### Reuse a project test receipt

Use this shortcut when [scoped project tests](Project_Review.md#keep-required-checks-across-revisions) exercise the actual deliverable at a known commit. For example, one test might reopen an exported file and check its contents while another confirms that an existing export still works. Choose the required IDs before testing. Keep the original receipt private.

Save just the final JSON object from `audit` as `current.json`. Use the full reviewed commit in place of `CANDIDATE_SHA`.

```sh
python -I -B Tools/core.py test-evidence --receipt current.json --ref CANDIDATE_SHA --target-test tests.Export.test_reopen --control-test tests.Export.test_existing
```

Repeat either test option for additional IDs. The two sets must be disjoint and present. Every other selected test also counts toward preservation. A failure or error fails its group. Skips and expected failures cannot prove success.

If the audit used a baseline, append `--base-ref BASE_SHA --baseline-receipt prior.json` with the original file. The command checks its digest and compares individual results. Review new regressions first. For a test that failed on both revisions, compare the original traces before trying another fix. A shared test ID alone cannot establish the cause. Each list shows its total and up to five examples. Keep the full receipts for details.

Copy the returned `event` into the task's [ordered observations](#assess-a-project-result). Its artifact is the project commit and its proof is the SHA-256 of the exact receipt bytes. Keep earlier failures and corrections. A repeated read of the same receipt supplies no new evidence.

Exit 0 means both groups passed. Exit 1 carries a failed or unconfirmed event. Exit 2 means the evidence could not be matched or validated. Preserve missing coverage as unverified. This local command reads only the supplied files. The host still verifies their origin, test relevance, any installed output and the [original delivery](Delivery.md#reconcile-delivery).

#### Return checked values directly

When the requested answer consists of the two verdicts and six counts below, append `--answer` to the same `test-evidence` command. The host can send its stdout directly as the final reply without a model call. Keep the default report for evidence links, failure examples or questions that need interpretation.

```json
["PASS","FAIL",10,3,1,1,2,1]
```

The first two values cover the requested behavior and preservation. The remaining values count distinct test IDs in order — total, failed or errored, unconfirmed, regressed, still failing and recovered. A test with several failing subtests counts once. Without a baseline the last three positions are zero by convention. No comparison took place in that case.

Use stdout on exit 0 or 1. Exit 1 carries a valid negative or unconfirmed answer. On exit 2 withhold the answer and inspect stderr. For a longer reply, keep the checked fields intact and put any explanation outside them. A successful test verdict alone cannot establish delivery.

#### Check several saved results together

If the host retained the original receipt digest, pass `--receipt-sha256 HEX` to `test-evidence` for a single result. A different file at the same commit then fails before the command emits an answer. A record that claims errors without any corresponding error outcome also fails, even without the flag.

For several answers, put 1 to 32 requests in a private JSON file. Save the SHA-256 of the exact manifest bytes separately at intake. Obtain each receipt digest from its producing run. Regenerating the digest from a suspect file cannot establish its identity.

```json
[
  {
    "id": "export",
    "ref": "FULL_COMMIT",
    "receipt": "export.json",
    "sha256": "ORIGINAL_RECEIPT_SHA256",
    "target": ["tests.Export.test_reopen"],
    "control": ["tests.Export.test_existing"]
  }
]
```

Replace the placeholders with the reviewed 40-digit Git ID and 64-digit digest in lowercase hexadecimal. Add `base_ref` and `baseline_receipt` together if the audit compared revisions. Use unique short IDs and regular JSON files beside the manifest. Use simple filenames without folders or links.

```sh
python -I -B Tools/core.py test-evidence-batch --manifest jobs.json --sha256 MANIFEST_SHA256
```

Read the mapped [answer](#return-checked-values-directly) by request ID. Exit 0 means all groups passed. Exit 1 means at least one failed or remains unconfirmed. Exit 2 takes priority. An invalid manifest produces no answers. Missing, changed or invalid evidence yields `null` for that request only. Never treat partial results as approval to complete the batch.

The command shares startup within one invocation. It reads each request independently, including repeated files with different test selections. It stores no results, runs no project code and verifies no signatures. The host still checks provenance and decides which files may be read.

#### Reproduce the receipt checks with synthetic data

From the repository root, run the [synthetic receipt tests](../Tools/Tests/test_pinned_evidence.py).

```sh
python -B -m unittest Tools.Tests.test_pinned_evidence
```

The tests create temporary files. They check that a changed receipt loses its answer, a malformed request stops the batch before evaluation and a failed test remains visible. Two requests can select different target tests from one receipt without sharing verdicts.

To compare startup locally, prepare a fixed set of synthetic receipts and record their digests at creation. Use the same files, interpreter and test selections for separate `test-evidence --answer --receipt-sha256` calls and one batch. Alternate order, time through JSON decoding, and check each answer and exit status before comparing medians. Measure preparation separately.

This adapts the startup reuse principle of [Bazel workers](https://bazel.build/remote/persistent) and the binding of an artifact to its [subject digest](https://docs.github.com/en/actions/how-tos/secure-your-work/use-artifact-attestations/use-artifact-attestations). It needs no background server or remote service. The host remains responsible for authenticating the expected digests.
