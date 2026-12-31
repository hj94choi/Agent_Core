# Application Icon Standard

## Ownership and distribution

Keep editable design sources in their owning project or an explicitly approved design repository. Each application tracks its selected, versioned deployment icon, for example:

```text
Example_App/_project/assets/icons/Example_App.ico
```

A shared design repository is optional, not a required runtime dependency. Copy a reviewed icon version into the application and record its source revision where appropriate. Do not propagate updates automatically. Avoid duplicating editable source files across unrelated applications.

## Design quality

- Use a clear silhouette and simple, legible symbol at small sizes.
- For an application family, keep shape, padding, optical weight and visual identity consistent. Distinguish functions by symbols rather than color alone.
- Preserve contrast on light and dark backgrounds. Avoid reliance on red/green discrimination, tiny lettering, decorative overlap or uncontrolled effects.
- Define palette, geometry and size targets in the project's design guidance. A shared standard does not impose a private brand or fixed color palette.
- Prefer deterministic, reusable geometry when a family needs identical background shapes. Verify actual frame data and compare before/after icons at equivalent sizes.

For Windows ICOs, choose appropriate multi-resolution frames, for example 16, 24, 32, 48 and 256 pixels. Verify transparency, centered and balanced symbols, edge quality and readability at taskbar scale. A larger canvas or occupied area does not automatically mean better visual recognition.

## Family and interface icons

When icons are useful, start from the approved family master and a neighboring product at actual size. Keep the shared silhouette, background, inset, contrast and optical weight. Give each product one distinctive central symbol tied to its purpose. Keep the main mark centered when a secondary detail is present. Retain the approved artwork and geometry when adapting it for a launcher, taskbar or favicon. Check the smallest target separately.

For controls, reuse the same glyph for the same action. Choose a common grid, stroke weight, end caps, joins and corner treatment. Center the drawing inside an independently sized hit area. Keep the product badge for product identity. Use simple foreground symbols for actions and let the theme supply contrast. Avoid font-dependent symbol characters when a shared vector exists.

Compare related products side by side on light and dark backgrounds. Check that each can be identified by shape alone. For icon-only controls verify an accessible name, keyboard focus and a discoverable explanation. Show a short visible label for an unfamiliar action or one with significant consequences. Retain the native control when it already conveys the action clearly.

## Build and verification

For project lists, test a fresh checkout under the repository's exact name. Use one reviewed product identity for the launcher, source version, deployment icon and build. Keep existing product names when repository separators differ. Prefer explicit, corroborated declarations. Read bounded tracked inputs without executing project code. Reject ambiguous matches and links outside the project. Display discovery grants no authority to launch or build.

Check the rendered project row before any executable exists. Compare the displayed version with its source and the decoded image with the expected asset. Test a missing icon, a conflicting version, a correctly named checkout and one with different separators. Keep a safe fallback for unknown projects. See [desktop interaction verification](../Reference/Desktop.md#verify-desktop-interactions) for the supported Python layout.

Configure and check both executable and runtime window icons. Python packagers may need separate executable icon settings and packaged GUI resources; WPF uses distinct application and window icon settings. Verify Windows Explorer, running windows, taskbar, Alt+Tab and restart behavior. Distinguish icon cache/shortcut effects from actual asset or configuration defects.

Confirm the exact asset diff, frame sizes, transparency and packaged resources. A file path or successful Git commit is not proof of real display. Preserve working icons and unrelated application source; report actual Windows display as UNVERIFIED if it has not been observed.

## Change control

Record approved design decisions separately from proposals. Asset generation, application integration, rebuild and real display verification are separate outcomes. Do not treat a design document as approval to change every application.
