---
title: One page per blog post, with an index and a feed
status: idea
area: blog
repo: site
where:
  - items/blog-redesign/blog-redesign-plan.md
created: 2026-12-01
updated: 2026-12-01
---
Turn the one long blog page of the site into one HTML page per post, with an index page and an RSS feed.
The plan was written in the site repository and now lives with the idea.

## Context

The blog is one long page and posts cannot be linked one by one. The plan file
`items/blog-redesign/blog-redesign-plan.md` was moved here from `site/plans/blog-redesign.md` on
2026-12-01, verbatim; plans are never kept in a code repository. No code exists for it.

## Proposal

The three steps of the plan: one HTML file per post under `blog/`, an index page newest first, and an RSS
feed generated from the same list. Whether the feed is worth it for so few posts is the plan's one open
question.

## Open

- Whether the feed is worth building for so few posts.
