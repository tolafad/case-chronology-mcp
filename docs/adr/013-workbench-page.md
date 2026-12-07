# ADR-013: Workbench page: plain JavaScript, same origin, rows parsed from the CSV

Date: 2026-12-07. Status: Accepted.

## Decision
- **One static page** (`src/workbench/static/`): plain HTML, CSS and JavaScript. No framework,
  bundler, npm dependency or CDN. There is little interaction, no build step to secure, and every
  line that touches document text can be read in one file.
- **Same origin only.** CSP `default-src 'none'` with `'self'` for script, style, connect and image;
  no inline script or style; `nosniff`; `no-referrer`; `no-store`, on every response including
  refusals. No CORS. Content types for `.js` and `.css` are pinned, because Windows reads them from
  the registry and `nosniff` would block a mislabelled script.
- **Document text is never markup:** it reaches the page only through `textContent`; a test fails if
  `innerHTML` and similar appear.
- **Rows come from `POST /chronology/rows`,** which parses the CSV from `build_chronology` and
  groups by `entry_id`, so every version of a conflict stays with its own citation. The spreadsheet
  apostrophe guard is undone; unexpected columns give `502`, never a partial table.
- **The CSV does not carry everything.** Relative-date phrases and flagged content are shown by
  cutting the "Could not be dated", "Flagged content" and "Source key" sections from the tool's
  Markdown, as plain text. Without this the page would silently drop them.

## Consequences
- The page depends on the CSV columns and those Markdown headings. The integration tests run the
  real server, so a change there fails the build.
- `people` is split on `;`: a name containing `;` would split. `notes` stays one string.
- An original cell that really began `'=` would lose its apostrophe.
- Structured output from `build_chronology` would remove all of this: a possible future enhancement
  ([ADR-012](012-workbench-backend-as-mcp-client.md)), not scheduled.
