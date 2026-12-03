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

## Build and verification

Configure and check both executable and runtime window icons. Python packagers may need separate executable icon settings and packaged GUI resources; WPF uses distinct application and window icon settings. Verify Windows Explorer, running windows, taskbar, Alt+Tab and restart behavior. Distinguish icon cache/shortcut effects from actual asset or configuration defects.

Confirm the exact asset diff, frame sizes, transparency and packaged resources. A file path or successful Git commit is not proof of real display. Preserve working icons and unrelated application source; report actual Windows display as UNVERIFIED if it has not been observed.

## Change control

Record approved design decisions separately from proposals. Asset generation, application integration, rebuild and real display verification are separate outcomes. Do not treat a design document as approval to change every application.
