# Publication Requirements

Keep a distribution candidate private until explicit release approval. The [Apache License, Version 2.0](LICENSE) applies to the original Agent Core material in the proposed distribution; see [NOTICE](NOTICE) for copyright attribution. Applicable third-party terms and previously granted licenses remain in effect. A selected file set, license selection and successful static checks do not authorize a staging operator to publish.

Before publication:

1. Verify the exact source and output inventory. Review every included file, example, path and dependency for personal information, credentials, private project identifiers and unnecessary operational history.
2. Verify English documentation, navigation, implementation claims, applicable tests and supported clean-host behavior. Reconcile architecture views and affected current-state guidance with the exact reviewed candidate under the [documentation lifecycle](Engineering_Standards/REPOSITORY_GOVERNANCE.md#documentation-lifecycle); retain applicable review evidence before approval. Record unrun checks explicitly.
3. Confirm the rights to distribute the documentation and code, including applicable third-party notices and the exact approved license and attribution.
4. Use an independently rooted staging repository rather than copying private Git history. Review commit metadata, refs, issues, pull requests, attachments and release artifacts.
5. Require explicit approval of the reviewed output tree, scope, license and publication action.

Never use public disclosure, history rewriting or deletion as a substitute for a proper review. The [specification checklist](Specification/PUBLICATION.md) describes additional AOS-specific verification.
