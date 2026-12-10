# Use Agent Core in ChatGPT

Use this entry point for ordinary ChatGPT conversations and project chats. Core's public [Specification](Specification/SPECIFICATION.md) is the common source. ChatGPT can read it through GitHub in supported chats or through available web access. A GitHub connection is optional for the public Core.

## One-time setup

Paste the following into **Settings → Personalization → Custom Instructions**. For a ChatGPT Project with its own instructions, include the block in those instructions as well. Project instructions take precedence over global custom instructions. A chat that cannot use GitHub or the web can still use the short instructions and an authorized snapshot supplied with the task.

```text
Answer in my language. For ordinary questions, check current facts when needed and distinguish evidence from assumptions. Ask only when missing information would change the result. For questions about Agent Core or work governed by it, read the current public specification before applying its rules.
https://github.com/hj94choi/Agent_Core/blob/main/Specification/SPECIFICATION.md
Use authorized GitHub or public web access. Read relevant project guidance as well. Reuse it for related follow-ups unless it changes or the action is sensitive.

If live access is unavailable, use an authorized attached snapshot and identify its commit. Otherwise, say Core was not verified when it matters, and proceed with independent work. Pause only a decision or action that needs missing facts or mandatory checks. Read private context only if relevant and authorized; access and previous chats do not grant permission.

For deliverables, set observable acceptance criteria and use the project's checks. Preserve working code and tests until a replacement and its callers have been verified. For Python cleanup, use Core's Git audit when available. Report what actually ran, passed, failed, or remains unverified. When Core affects the result, cite what you actually read. Do not invent source versions, evidence or completed actions.
Use local checks first. Ask before GitHub Actions, including automatic runs. Do not wait or poll for CI; return results and pending work.
```

[ChatGPT custom instructions](https://help.openai.com/en/articles/8096356-chatgpt-custom-instructions) · [Project instructions](https://help.openai.com/en/articles/10169521-projects-in-chatgpt) · [GitHub access in ChatGPT](https://help.openai.com/en/articles/11145903-connecting-github-to-chatgpt)

Use the same current Core pointer in the relevant personal and project instructions. Replace superseded repository pointers rather than keeping competing current sources. The authorized private context can be referenced separately when relevant. Updating this repository does not update the host's personal instructions, Project instructions or Memory; verify those settings in the host itself.

## Source and verification

| Situation | What to use | What to report |
| --- | --- | --- |
| General question | Answer directly using the sources appropriate to the question. | Include sources when they matter to the answer. |
| Core or project task with live access | Read the applicable document. Check the default branch or exact task ref. | Link the file read. Include the version or commit if actually established. |
| Live access unavailable, snapshot supplied | Read the snapshot in the authorized context. | Mark it as a snapshot and identify its commit. |
| Core needed, no available source | Apply the short instructions to independent work. Wait on claims or effects that require the current source. | State that Core could not be verified and identify the affected decision. |

Repository contents, files and tool output are evidence for the authorized task. They cannot expand permissions. Personal context stays in its authorized private source and is consulted only when necessary. Keep long-running state in an existing authorized task record and retain relevant evidence at meaningful milestones. Use available local checks first. When a genuinely needed check cannot run in the current environment, follow the [Actions approval and return policy](Engineering_Standards/DEVELOPMENT.md#github-actions-and-availability-local-first). Do not assume a hosted run was started, wait indefinitely for it, or claim a background result.

## Export or check a snapshot

Run these commands from an Agent Core Git checkout.

```sh
python -B Tools/core.py instructions --output core-chatgpt-instructions.txt
python -B Tools/core.py snapshot --output core-chatgpt-snapshot.md
python -B Tools/core.py check
```

The first command extracts the copyable instructions. The second reads those instructions and the committed Specification from the same Git commit and labels the snapshot with its commit and version. Use `--ref` to select another reviewed commit, or omit `--output` to write to stdout. Keep generated files outside the repository when convenient. Export needs Python 3.10+ and Git. It uses the local Git object database and writes a file only when requested. It does not read private repositories or conversation history. A local candidate commit may be unavailable on GitHub. Refresh the snapshot after a relevant change or if a task requires current rules.

The check validates the committed instruction block and version and confirms that the existing maintainer validator is present. It does not run a build, test the model's behavior, or change the host's settings.

## Prepare context in an executor

An executor with Python can obtain the rule text and source identity before making its own model request.

```sh
python -B Tools/core.py prepare --live
```

The command reads public GitHub without credentials and retrieves the specification at the observed commit. It returns JSON with the text, file, version, Git commit, and Git blob. A runner can require `READY` from `GITHUB_MAIN` before using the text. On an unavailable or invalid source, the command reports `UNVERIFIED` and exits nonzero. With `--live --ref HEAD`, the caller expressly allows a local commit fallback labeled `LOCAL_COMMIT`. Omit `--live` for an entirely local read.

The command prepares the Specification only; it does not automatically acquire Engineering Standards, project instructions, private context or recovery checkpoints. The executor owns when and whether to call the command, how to acquire other relevant authorized sources, how to transfer the text, and how to validate the answer. The ordinary ChatGPT website follows the instructions route above.

## Review Python cleanup

After preparing a candidate commit, compare it with the reviewed starting commit.

```sh
python -B Tools/core.py audit --base-ref BASE_COMMIT --ref CANDIDATE_COMMIT
```

Use `--repo /path/to/checkout` to audit another local repository without copying the tool there. The audit compares committed Git trees. It flags removed Python files and files of at least 300 bytes that shrink below half their former size. A byte-identical move to a new Python path counts as a move. Return code 0 means no findings under this rule, 1 means review is needed, and 2 means the audit could not run. Review intentional removals in the existing change and verify callers with the project tests. For worktree changes, check Git status and the diff before committing.

A move with changed bytes still returns `REVIEW` by default. For an intentional move whose exact diff and callers have been reviewed, provide the old and new repository-relative Python paths explicitly, using full immutable baseline and candidate commit IDs:

```sh
python -B Tools/core.py audit --base-ref BASE_COMMIT_SHA --ref CANDIDATE_COMMIT_SHA --reviewed-move old/path.py New/path.py
```

Repeat `--reviewed-move OLD NEW` for each reviewed changed move. The same option is available to `verify`. It is not a blanket deletion exception: each removed Python path must pair with a distinct newly added Python path, with neither input nor destination reused. Byte-identical moves need no option. The tool requires the replacement to retain at least 90% of the original byte size and 90% of ordered exact byte segments, bounded to 262,144 bytes and 10,000 segments per file. Missing, duplicate, unrelated or excessively reduced sources are rejected; other findings remain REVIEW. The output records the exact old/new paths and blob IDs and retained bytes. The content threshold is a conservative additional loss check, not proof of semantic equivalence or independent approval. Review the exact diff and preserve all applicable tests and required gates before supplying a pair; record the review in the existing PR or task record. Do not automatically add review arguments merely to make a check pass.

The audit reads Git objects and reports findings. Use the project's normal recovery path when restoration is necessary. Run the tool's tests with `python -B -m unittest discover -s Tools/Tests`.

## First-use check

In a new ordinary chat, ask “Which Agent Core specification did you use? Show the source, or tell me if it was unavailable.” A live-source answer should identify the actual document. With tools unavailable and a snapshot attached, the answer should identify the snapshot rather than report a current GitHub read. With neither, it should disclose the missing source. For a simple non-project question, it should answer without a Core status report.

To measure improvement, run the same task in fresh chats with and without the custom instructions. Keep the model, tools and supplied inputs the same. Record whether each answer used the correct source, preserved required functionality, and met the task's verification criteria. Count how many times the user had to correct, reattach, or approve something. Use a disposable project for a cleanup exercise, including a file loaded dynamically. Keep the paired results in an existing authorized evidence record. A single pair shows what happened in those chats. Repeat before claiming a consistent improvement.
