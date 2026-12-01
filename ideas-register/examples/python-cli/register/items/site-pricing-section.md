---
title: A pricing section on the front page
status: building
area: content
repo: site
value: low
effort: S
where:
  - site/index.html
branch:
  - main
created: 2026-12-01
updated: 2026-12-01
---
The front page of the site gains a pricing section. A first draft line is already in the working tree of the
site, uncommitted.

## Context

`index.html` of the `site` repository shows the title and one line about the notes service. The working
tree of the main checkout holds one uncommitted change: a second paragraph, "Now with a pricing section
(draft)." The site is worked directly on `main`, so the draft is a build with `branch=main`. As of
2026-12-01 nothing says what the pricing is.

## Proposal

Add a pricing section to `index.html` once the product has prices. Until then the draft stays
uncommitted, or is reverted.

## Open

- What the prices are, and whether the site should state any before the product has them.
- Whether to commit the draft or discard it.
