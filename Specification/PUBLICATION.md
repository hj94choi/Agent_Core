# Publication and release checklist

A clean current source tree does not prove that historical Git objects or hosting-platform records are safe to publish. The maintainer must explicitly approve the distribution scope and license before publication.

## Distribution model

- Prefer a new, initially private staging repository populated from an approved, exact source snapshot. Initialize a fresh root commit; never mirror, fork, push historical refs, or copy the source repository's `.git` directory.
- Keep the original development repository private unless a separate, complete audit of its history and hosting metadata establishes that publication is safe.
- Keep user profiles, credentials, machine paths, employer information, private repository addresses, internal logs and owner-specific configuration out of the distributable snapshot. AOS must remain usable without them.
- A staged snapshot is not a public release. Do not change repository visibility, rewrite or delete existing history, or create a public tag/release without the appropriate authorization.

## Approved candidate file set

Review these paths individually at the selected source commit. This is a candidate allowlist, not an assertion that the files have passed a disclosure review.

- `SPECIFICATION.md`, `.gitattributes` (preserves the specification's required LF checkout), `RETIRED_IDS.txt`, `CHANGELOG.md`
- `README.md`, `AGENTS.md`, `QUICKSTART.md`, `PUBLICATION.md`, `examples/AGENTS.md`
- `tools/validate_protocol.py`, `tests/test_validate_protocol.py`, `tests/test_git_baseline.py`
- `.github/workflows/validate-protocol.yml` (optional; review permissions and triggers)
- `LICENSE` (only after the rights holder approves the exact license and attribution)

Do not include other paths by default.

## License and attribution

Before distribution, confirm that the rights holder can license the specification, examples and code, review third-party material and notices, and record the approved copyright attribution. Apache License, Version 2.0 is the selected permissive license for the proposed distribution of original documentation and Python tools, subject to confirmed distribution rights and final release approval. Include the exact approved license text in the distribution root `LICENSE` and the applicable attribution in `NOTICE`; preserve prior grants and third-party terms. Do not imply affiliation with a model vendor.

## Release gates

1. Pin the source commit and inventory the exact export file set. Review full file contents, links, examples, hidden files and potential secrets; pattern searches are a supplemental check, not a privacy guarantee.
2. Validate the snapshot with `python tools/validate_protocol.py` and `python -m unittest discover -s tests -v`. In the source repository, also compare the full approved change range using `--integration --base-ref <verified-prior-commit-SHA>`. For the newly committed staging root, `--integration` without a baseline verifies the raw commit header has no parents. Structure-only checks do not establish integration evidence.
3. Verify the Markdown navigation, example placeholders, English documentation, license/attribution and absence of private dependencies. Check adoption instructions against the stated host capabilities; do not claim universal compatibility.
4. In the staging repository, inspect the complete reachable history, all branches/tags, pull requests, issues, attachments, release assets and workflow logs. Check commit author/committer metadata and the hosting account's intended public identity. Use a privacy-preserving commit email if appropriate. Do not migrate private metadata.
5. Require explicit maintainer approval of the exact release tree and public visibility. Record the source SHA, clean root SHA, specification version, license, verification results and actual public URL only after each is confirmed. A failed or unverified mandatory check blocks release.

Report local checks, CI results, privacy review and actual publication independently. Do not disclose private findings in a public checklist or release note.
