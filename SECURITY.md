# Security Policy

## Report a vulnerability

Check the repository's [Security tab](https://github.com/hj94choi/Agent_Core/security). If **Report a vulnerability** is available, use that private form. Otherwise, request a private contact method from the maintainer through [Issues](https://github.com/hj94choi/Agent_Core/issues). Keep the public request generic and wait for a confirmed private channel before sharing details.

In private, identify the affected commit, component, operating system, observed impact and the smallest safe reproduction using synthetic data. Exclude credentials, personal information, private paths and unrelated logs. Keep vulnerability details out of public issues, pull requests and test output.

## Execution boundaries

- **There is no sandbox.** Test discovery, imports and test bodies can run code with the caller's permissions. Review the checkout, interpreter and inputs before running checks. Use a separate, appropriately isolated environment for unfamiliar code.
- Written instructions cannot grant access or enforce host policy. Review any [local hooks](Reference/Feedback.md#optional-local-codex-check) before enabling them. Keep checkpoints, backups and observations within their authorized storage boundary.
- A hash identifies content. Authorization, safe execution and observed effects require independent evidence. The [optional Runtime](Runtime/README.md#source-integration-and-operational-acceptance) applies only when an eligible executor invokes it. Its Windows pilot uses synthetic fixtures.
- [Core Desk](Reference/Feedback.md#core-desk) acts on local files. Use a trusted workspace and private backup directory. Keep the original backup and manifest together and inspect the recovery preview before writing files.
