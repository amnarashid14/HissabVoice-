# HissabVoice UI/UX Brief

**Version:** 1.0  
**Status:** Final design direction for design and frontend implementation  
**Date:** 10 December 2026  
**Product:** Android-first, responsive, online-only PWA  
**Frontend:** Next.js, TypeScript, App Router  
**Related documents:** `product-requirements.md`, `technical-requirements.md` (v2.0)

## 1. Purpose

This brief defines the vendor-facing visual direction, information hierarchy, interaction patterns, responsive behavior, and design handoff for HissabVoice. It turns the approved product and technical requirements into a consistent interface direction. The core design goal is to replace register paperwork with a small number of clear, voice-led tasks while keeping the vendor in control of every saved change.

The interface is designed first for Android phones used during a busy shop day. Desktop remains fully usable for reviewing inventory and reports. The initial release is online-only.

## 2. Product and user context

Local vendors need to record stock coming in, sales going out, corrections, and product details without repeatedly writing in or searching a paper register. Many users need larger readable text and a workflow that does not require navigating a complex dashboard.

### User roles

| Role | Primary interface capabilities |
|---|---|
| Owner | View and manage products; enter sales; edit stock and correct linked sales with a reason; review reports/cost figures; manually remove a zero-stock product. |
| Manager | View inventory and reports; add/update products and perform only currently authorized operations; cannot edit stock balances or correct saved stock/sales records. May view cost and inventory-return figures. |
| Staff / authorized member | View inventory and sales reports; enter sales; cannot edit stock, correct saved records, view purchase cost/margin/inventory-return, or manually remove products. |

The UI must hide unavailable actions and the backend must continue to enforce permissions. Never rely on hiding a button as authorization.

## 3. Design principles

1. **One obvious next step:** each screen has one primary action. Secondary actions remain quieter or appear when relevant.
2. **Voice with visible control:** voice is prominent, but speech never saves a change. Every interpreted action is reviewed and explicitly saved by the user.
3. **Readable over dense:** use large stock figures, short Urdu labels, breathing room, and progressively disclosed advanced fields.
4. **Ledger clarity:** show what changed, when it changed, why it changed, and the resulting balance.
5. **Bilingual identity:** written interface copy is Urdu script and RTL; assistant clarification replies follow the selected language (Urdu, English, or Roman Urdu). Product names are shown in Urdu and English where available. Voice input accepts Urdu, Roman Urdu, English, and mixed speech.
6. **Meaning is never color-only:** pair status color with a word and, where helpful, an icon.
7. **Calm feedback:** motion and notifications explain an action; they do not compete with the vendor's work.

## 4. Brand and visual direction

### 4.1 Product style

Use a restrained “working ledger” visual language: warm off-white canvas, white working surfaces, dark ink text, and deep teal for the main action. The UI should feel dependable and practical, with one memorable brand mark and otherwise quiet surfaces. Avoid a dense admin dashboard, decorative gradients, repeated identical KPI cards, emoji icons, excessive shadows, and decorative animation.

Use the light theme only for v1. Do not add a dark-mode toggle or extra appearance setting to the vendor interface.

### 4.2 Logo direction

Use a **HissabVoice** wordmark with a compact custom mark: a simple ledger/page outline containing two or three short record lines and a small voice waveform. The mark should communicate “voice records in a ledger” without a detailed illustration.

- Use deep teal for the mark and dark ink for the Latin wordmark on light surfaces.
- Mobile header: compact icon and wordmark; desktop sidebar: icon with full wordmark.
- Use the icon by itself only where space requires it, such as a small app icon; provide an accessible name for interactive logo/home controls.
- Do not add a slogan, mascot, or extra brand symbol in this release.
- No supplied external logo asset is assumed; this wordmark and mark direction is the approved starting identity.

## 5. Design tokens

### 5.1 Color palette

| Token | Value | Usage |
|---|---|---|
| Canvas | `#F7F8F5` | Main page background. |
| Surface | `#FFFFFF` | Forms, cards, tables, sheets. |
| Ink | `#18302D` | Headings, product names, primary text. |
| Muted ink | `#52615E` | Supporting text, dates, helper copy. |
| Primary teal | `#126B61` | Main Save/voice actions, selected navigation, focus accents. |
| Teal tint | `#E8F2EF` | Quiet selected filters and secondary highlights. |
| Attention text | `#8A4B00` | Low-stock/review-needed text and icons. |
| Attention tint | `#FFF2D9` | Low-stock/review-needed badge background. |
| Error text | `#B42318` | Errors and destructive-action text. |
| Error tint | `#FDECEA` | Error notice background. |
| Success text | `#166534` | Saved/complete status. |
| Border | `#D9E3DF` | Input outlines, dividers, table rules. |

Use `#18302D` or `#52615E` on white for text. Use `#8A4B00` on light amber, not light amber as text on white. Teal, attention, error, and success states always include a text label. Keep normal text contrast at or above WCAG AA 4.5:1; large text and graphical controls must meet applicable contrast requirements.

### 5.2 Typography

- **Urdu:** Noto Nastaliq Urdu for Urdu-script interface and vendor-facing explanations.
- **Latin and numerals:** Inter with a system sans-serif fallback for English names, Latin digits, prices, units, and timestamps.
- **Body copy:** 18px target on mobile; normal body copy must not fall below 16px. Use a comfortable Nastaliq line height (approximately 1.8 or font-specific equivalent) and allow text to wrap rather than clip.
- **Type hierarchy:** page title 22–26px; section title 18–20px; key stock/value figure 24–32px; supporting copy 16–18px.
- Support browser text zoom and device text scaling. Do not truncate Urdu labels to force dense rows.

Font references: [Noto Nastaliq Urdu on Google Fonts](https://fonts.google.com/noto/specimen/Noto+Nastaliq+Urdu); [Google Fonts overview of Urdu Nastaliq](https://fonts.googleblog.com/2023/03/why-are-there-so-few-digital-nastaliq.html).

### 5.3 Currency and number formatting

- Use Pakistani Rupees for v1, formatted as `Rs 1,250` with Latin digits and thousands grouping. Do not add a currency selector to the vendor profile in this release.
- Show quantities using the product's base unit and preserve decimal precision where the unit supports it.
- Show event time in the business timezone using a familiar 12-hour clock with AM/PM; store/transport timestamps remain timezone-aware as defined in the technical requirements.

### 5.4 Layout and component tokens

- Use a consistent 4px base with an 8px spacing rhythm for primary layout decisions.
- Mobile page gutters: 16–20px. Tablet: 24px. Desktop: 28–32px with a readable content maximum around 1200px.
- Primary phone controls: at least 48×48dp with at least 8px separation where practical.
- Inputs and buttons: 48–56px high. Main action buttons can be full width on mobile.
- Cards: 12px corner radius; use a thin border and little or no shadow. Reserve filled surfaces for actual grouping.
- Desktop tables should have comfortable row height, clear column headers, right-aligned numeric values, and no unnecessary vertical/horizontal scrolling at common laptop widths.
- Use one consistent outline icon set (Lucide or equivalent); do not use emoji as functional icons.

## 6. Information architecture and navigation

### 6.1 Mobile navigation

Use four fixed bottom destinations with icon **and** Urdu label:

1. Home
2. Inventory
3. Sales
4. Reports

The active destination uses a teal icon/label and a subtle teal-tint indicator. Other destinations stay dark muted ink. Reserve bottom safe-area/content padding so the bar never covers a control. Do not add a fifth microphone tab.

### 6.2 Desktop navigation

Use a labeled side navigation with the same four destinations, a compact HissabVoice logo at the top, and the active business in the top bar. Keep page content centered within a readable maximum width. On narrower tablets, collapse to the mobile pattern rather than squeezing a desktop table.

### 6.3 Global header

- On mobile, show the compact HissabVoice mark/wordmark and active business context in the header; put profile access on the opposite side.
- Inside a page, the page title is the strongest text. Do not repeat the full logo and business heading in every section.
- Profile opens user details, business switcher, timezone, report-week preference, and sign out.

## 7. Screen specifications

### 7.1 Sign in and business selection

- Show a calm sign-in form with labeled email/phone and password fields, show/hide password, password manager support, and inline errors.
- If the account belongs to multiple businesses, show a simple business selection step and keep the selected business name visible afterward.
- Avoid marketing content or unrelated onboarding steps in the signed-in workflow.

### 7.2 Home

Home is a quick shop-floor glance, not a full analytics dashboard. Place content in this order:

1. Compact header with business context, profile, and current local date.
2. One prominent teal voice action labeled **بول کر اندراج کریں** (final Urdu copy may be refined by localization, while the action meaning stays the same).
3. Two compact summaries: today’s sales and low/out-of-stock count.
4. A small current-week sales chart with one short Urdu insight.
5. Up to three urgent stockout/low-stock items, followed by a link to Inventory or Reports for more.

Do not show a grid of many KPIs, the full product list, multiple competing primary buttons, or long tables on Home.

### 7.3 Voice capture and action review

**Capture state:** user taps the microphone to start and taps again to stop. Show recording status, elapsed time, and a live editable transcript. Ask for microphone permission only when recording starts; show a clear recovery path if permission is denied.

**Review state:** before saving, show:

- Editable transcript.
- Interpreted action and bilingual product match.
- Quantity and base unit.
- Reason for stock change when relevant.
- Selling price or incoming unit cost where relevant.
- Current stock and expected resulting stock.
- Expected sales/revenue effect when relevant.
- Captured local date/time, with the system generating the actual timestamp at save.

Place a clear Cancel/back action at the top or as a quiet secondary action. Place one full-width **Save** action in a sticky bottom action area, above mobile navigation/safe-area insets. Disable duplicate submissions while saving. Speaking, transcription completion, or editing never commits a record. If transcript editing changes the parsed action, refresh the preview before Save. Product deletion is never available in the voice flow.

For ambiguous products, show bilingual candidate names and ask the vendor to choose. Do not silently choose a similar product.

### 7.4 Inventory list

**Mobile layout:**

1. Page title.
2. Prominent search field.
3. Three simple status filters: All, Low/Out, Archived. Put category/sort options inside one secondary filter control.
4. Product cards in a single column.

Each card shows Urdu product name first, English name below, current stock and unit as the largest value, a written status label, and selling price. Cost is visible only to owner/manager. Tapping a card opens details. Keep an add-product action to one clear entry point; voice-led entry is the default, with manual fields available within the add flow.

**Desktop layout:**

Use a sortable table with bilingual product, stock/unit, status, selling price, and permitted actions. Keep numeric values aligned, headers clear, and the table usable without horizontal scrolling on common laptop widths.

### 7.5 Product details, edit, archive, and removal

- Begin with bilingual product name and a prominent current-stock figure/unit.
- Show selling price and optional category/low-stock threshold; reveal aliases and cost-version details in a clearly labeled advanced/details section.
- Owner/manager can update product fields according to permissions. Only owner can correct stock balance or linked sales.
- Owner stock correction must choose a reason: sale/sold out, entry mistake, household use, spoiled/rotten, expired, or Other with custom text. The review explains the resulting stock and sales impact before Save.
- Entry mistake correction reduces the affected quantity from stock and linked sales history. If affected sales cannot be identified, ask the owner to select them rather than guessing.
- Household use, spoilage, expiry, and confirmed non-sale movements reduce stock but do not count as sales or revenue.
- At zero stock, show archived state and a visible 30-day recovery window. Restocking in that period restores the same product. After 30 days it leaves the live catalogue; retained sales/audit history remains visible for at least two years.
- Manual removal is owner-only and only when stock is zero. Require an explicit confirmation screen that states the consequence. No voice deletion.

### 7.6 Sales and sales history

- Show newest entries first, searchable and date-filtered.
- Each row/card: bilingual product name, quantity/unit, sale-time selling price, total, and business-local timestamp.
- Any authorized member can enter a sale. Use the saved current selling price; display price/total and expected remaining stock in review.
- Saving a sale records sale and stock reduction together. Prevent accidental repeat taps and provide a completion state.
- Only owner sees edit/correction actions. Correction screen shows selected reason and exact stock/sales effect before saving; prior values remain accessible in audit/history view.
- A later change in current selling price must not alter the historical sale display.

### 7.7 Reports and analytics

- Start with a period selector and clear reporting dates/timezone. Weekly default is Monday–Sunday; Saturday–Friday is selectable. Daily, weekly, and monthly views are available.
- Show a compact chart summary first. Weekly overview chart uses daily actual sold units as bars; revenue appears as a separate total/summary so units and currency are not confused on one scale.
- Show a short Urdu explanation based on calculated report data. An LLM may explain figures, but must not invent or recalculate them.
- Below the summary, show product-by-product results. Desktop uses a table; mobile uses readable stacked rows/cards.
- Include actual units, revenue/trend, speed comparison, stockout/availability context, restock frequency, estimated days to sell, and inventory return only where cost history is reliable.
- Household use, spoilage, expiry, and other non-sale movements are excluded from sales performance. Do not call a product slow solely because it was out of stock. Label insufficient history clearly.
- Owners/managers can see cost and inventory-return figures. Staff can see permitted sales quantities/revenue but no cost, margin, or inventory-return details.
- Provide an index of saved weekly reports. Each weekly report offers Urdu PDF as primary export and CSV as a secondary export. Make chart values available in a readable table/text alternative.

### 7.8 Restock suggestions

Each suggestion shows product name, current sellable stock, low-stock threshold, suggested quantity, and a concise reason. Suggestions use actual sales from the latest 28 days; target stock is the greater of the configured threshold and seven days of expected demand. With fewer than seven days of sales data, label confidence low and explain why.

The vendor may review, edit, accept, or dismiss a suggestion by screen or voice. Acceptance is a reviewed stock-in action and does not place a supplier order. If purchase cost is unchanged it restocks the existing cost-version; if changed, review states that a new cost-version under the same product family will be recorded.

### 7.9 Profile and settings

Keep this area short: user details, active business/business switcher, business timezone (default `Asia/Karachi` for Pakistani businesses), weekly report preference, and sign out. Do not add a new primary navigation destination for settings.

## 8. Interaction and motion

Motion is sparse, user-triggered, and communicates state changes:

| Interaction | Motion/feedback |
|---|---|
| Button press | Subtle pressed state immediately; short 100–150ms transition. |
| Open/close a filter or details section | Short 150–180ms opacity/transform transition; do not animate layout dimensions. |
| Recording | Gentle teal waveform/pulse around the microphone while active; stop immediately when recording ends. Show a static recording label as well. |
| Save request | Button enters disabled/loading state; show progress only for a meaningful wait. Never leave the user unsure whether Save was received. |
| Save success | Small check/status message with saved result; no confetti or blocking modal. |
| Save failure | Inline message explaining what failed and how to correct/retry; preserve editable review content where safe. |
| Chart | Minimal one-time data reveal; do not repeatedly animate on refresh. |

Respect `prefers-reduced-motion`; disable/reduce nonessential transitions. Do not use flashing, shaking errors, decorative background motion, or motion that blocks interaction.

## 9. Responsive behavior

- Use mobile-first breakpoints; validate narrow phones, larger phones, tablets, and desktop browsers.
- Support Android Chrome current and previous stable major versions, and desktop Chrome, Edge, Firefox, and Safari current and previous stable major versions. PWA installation is a guaranteed path on supported Android Chrome; the other listed browsers must support the responsive web application.
- Use a 768px tablet transition and a 1024px desktop transition as starting layout breakpoints; content may adapt earlier when Urdu text or table columns need more room.
- Phone: single-column cards, fixed four-item bottom navigation, full-width Save, controls above the safe-area inset.
- Tablet: use available width without forcing a desktop table too early; cards may remain until columns fit comfortably.
- Desktop: labeled side navigation, constrained content width, inventory/report tables, wider report chart area.
- No horizontal scrolling for primary tasks. Allow browser zoom and landscape orientation.
- Reserve space for async content to prevent layout shifts. Keep sticky controls from covering focused fields or the on-screen keyboard.

## 10. PWA, network, and feedback behavior

- Initial release is online-only. On loss of connection, show an Urdu connection notice, block mutations, and label any unsaved review as unsaved.
- The service worker may cache application shell/static assets for repeat loading. It must not queue/replay stock or sales mutations or present stale business data as current.
- Preserve the current editable review in the active session where safe; never imply it was saved offline.
- Prevent duplicate Save taps. Show clear empty states for no products, no sales, and no report yet, each with one relevant next action.
- Provide visible microphone permission, recording, transcription failure, ambiguous match, loading, success, and error states.

## 11. Accessibility and usability requirements

- Meet WCAG 2.2 AA expectations for contrast, keyboard operability, visible focus, labels, and meaningful status feedback.
- Use at least 48×48dp touch controls on Android and practical spacing to prevent mis-taps.
- Every icon-only control needs an accessible name. Navigation always has visible text labels.
- Use semantic heading order, logical RTL reading/focus order, form labels, inline field errors, and keyboard-operable dialogs/sheets.
- Do not disable browser zoom. Support text scaling without clipping Nastaliq glyphs or hiding focused controls.
- Pair status color with text/icon; make charts understandable without color alone and provide exact table/text alternatives.
- Respect reduced motion and do not rely on hover, sound, color, or gesture alone for essential actions.

## 12. Interface language and content rules

- Vendor-facing interface copy uses Urdu script. Assistant clarification replies follow the selected language. Voice accepts Urdu, Roman Urdu, English, and mixed language.
- Product name appears in Urdu and English where available; preserve the saved spelling across cards, sales, reports, and archived history.
- Use short, familiar verbs and consistent action names. The same action label must be used in the button, preview, and completion message.
- Confirmation copy states the product and resulting quantity. Error copy identifies the issue and next step; avoid technical provider terms.
- Show time in the business timezone and date range in reports. System captures the actual current timestamp at Save; no Google time API is needed.

## 13. Design deliverables and handoff

Design handoff should contain:

1. Mobile and desktop layouts for sign-in/business selection, Home, Inventory, product details/edit, voice capture/review, Sales/history, correction, Reports/weekly detail, Restock suggestions, and Profile/settings.
2. Component states for default, active, disabled, loading, error, success, empty, offline, recording, ambiguous match, archived, and low-confidence suggestion.
3. RTL layouts with bilingual product names, Latin numbers, currency, and timestamps represented.
4. Responsive behavior for phone, tablet, and desktop, including bottom navigation safe areas and sticky Save behavior.
5. A reusable token/component handoff using semantic color, spacing, typography, radius, and motion tokens; accessible labels and focus behavior documented.
6. Prototype paths for add product, record sale, owner correction, archive/restock, report review, and accepted restock.

## 14. Design acceptance checklist

- A first-time vendor can identify the main voice action without scanning multiple competing options.
- No spoken operation commits before the user reviews and presses Save.
- Owner-only correction/removal controls are not presented as usable controls to staff; backend permissions remain authoritative.
- Inventory and reports are readable as mobile cards and desktop tables without horizontal scrolling in primary flows.
- Urdu text, product names, English names, numeric quantities, prices, and timestamps remain legible in RTL screens.
- Statuses are understandable without color; charts have text/table values.
- Offline, loading, failure, success, and empty states clearly tell the vendor what happened and what to do next.
- Cost, margin, and inventory-return visibility respects role permissions.
- Reduced-motion, keyboard focus, text scaling, and screen-reader labels are supported.

## 15. Installed design skills to apply

The workspace has these installed skills relevant to the UI/UX brief and subsequent interface work:

| Installed skill | How it applies to HissabVoice |
|---|---|
| `ui-ux-pro-max` | Evaluate hierarchy, mobile/desktop layouts, accessibility, touch controls, forms, navigation, and report charts. |
| `frontend-design` | Preserve a distinctive, restrained working-ledger visual direction and make deliberate typography/layout decisions rather than using a generic dashboard template. |
| `ui-styling` | Translate the approved palette and responsive interaction patterns into accessible Next.js components and styling when frontend implementation begins. |
| `design-system` | Maintain primitive, semantic, and component tokens and document component states for consistent implementation. |

These skills guide design quality and implementation consistency; the approved product/technical requirements and this brief remain the source of truth for HissabVoice behavior.

## 16. Related documents

- `product-requirements.md` — product purpose, permissions, flows, and user-facing requirements.
- `technical-requirements.md` — architecture, API/data integrity, security, reporting rules, and delivery phases.
