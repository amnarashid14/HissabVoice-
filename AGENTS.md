# HissabVoice Agent Instructions

## Source of truth

Use these documents as the final requirements for every implementation decision:

1. [Product requirements](docs/product-requirements.md)
2. [Technical requirements](docs/technical-requirements.md)
3. [System architecture and flows](docs/system-architecture-and-flows.md)
4. [UI/UX brief](docs/ui-ux-brief.md)

The architecture-and-flows document is the repository's flow specification. If a
document conflicts with another, follow the product requirements for product
behavior, the technical requirements for implementation constraints, the UI/UX
brief for vendor-facing design, and the architecture-and-flows document for
system boundaries and workflows. Stop and ask for clarification if a conflict
cannot be resolved from these documents.

Do not substitute draft documents, notes, or inferred behavior for these final
requirements. Read the relevant sections before changing code and preserve
existing behavior outside the requested scope.

## Required skills

Use the applicable project skill before starting work:

- `frontend-design`: for new or redesigned user interfaces, visual direction,
  responsive layouts, and intentional frontend aesthetics.
- `ui-ux-pro-max`: for UI/UX decisions, accessibility, interaction patterns,
  typography, color, responsive behavior, and component design.
- `ui-styling`: when implementing Tailwind/shadcn-style interfaces or applying
  UI styles and accessible components.
- `design-system`: when introducing or changing design tokens, component
  specifications, or shared UI patterns.
- `brand`: when creating or changing brand identity, messaging, logo usage, or
  branded assets.
- `python-fact-grounded-coding`: for Python implementation, debugging, and
  fixes that must be grounded in diagnostics, runtime evidence, and tests.
- `typescript-setup`: when creating or configuring a TypeScript project.
- `typescript-update`: when upgrading TypeScript or changing the TypeScript
  toolchain as part of a dependency update.

For frontend work, use `frontend-design` and `ui-ux-pro-max` together. Use
`ui-styling` or `design-system` when the work involves implementation or shared
patterns. Apply `brand` only when the requested work affects branding.

## Implementation rules

- Treat voice, text, and manual forms as reviewed command paths; recognition or
  parsing alone must never mutate data.
- Keep all data access and mutations scoped to the authenticated active
  business.
- Keep LLMs limited to language interpretation and explanation. Application
  services must validate permissions, resolve trusted IDs, calculate metrics,
  and perform database writes.
- Preserve audit history, immutable movement records, and atomic sales/stock
  updates.
- Use Urdu-script interface copy and RTL layout. Show product names in Urdu and
  English where available.
- Keep the interface Android-first, readable, accessible, and responsive;
  follow the approved light-theme tokens and interaction patterns.
- Use existing project patterns and avoid adding dependencies unless the
  requirements justify them.
- Add or update focused tests for behavior changes. Validate the smallest
  relevant backend/frontend test, lint, type-check, or build target.

## Completion checklist

Before finishing:

- Confirm the change satisfies the relevant final requirements documents.
- Verify authorization, business scoping, review/save behavior, and error paths.
- Run the relevant tests and lint/type/build checks.
- Check responsive and RTL behavior for frontend changes.
- Report which requirements and validations were covered.
