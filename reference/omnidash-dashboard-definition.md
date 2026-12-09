---
type: reference
status: current
date: "2026-08-26"
title: "OmniDash DashboardDefinition Schema"
topics: [omnidash, dashboard-definition, schema, layout, widgets]
refs: [reference/omnidash-component-manifest.md, architecture/omnidash-composable-frame.md]
---

# OmniDash DashboardDefinition Schema

**Owner:** `omnidash`
**Verification:** `npm run check` (type-check only); `npm run test:run -- shared/types/dashboard.test.ts`
**Source of truth:** `shared/types/dashboard.ts`

---

## Overview

A saved dashboard is represented as a `DashboardDefinition` JSON document. Dashboard definitions are:

- Serializable — exportable and importable as JSON files.
- Versioned — the `schemaVersion` field tracks the definition schema version.
- Structurally checked on load — `parseDashboardDefinition` checks each layout item; per-widget `config` is validated against the widget's `configSchema` in the Configure Widget form.

---

## DashboardDefinition

```typescript
interface DashboardDefinition {
  id: string;                    // unique dashboard identifier (`dash-<uuid>` from createId)
  schemaVersion: '1.0';          // definition schema version
  name: string;                  // human-readable name (required, non-empty)
  description?: string;          // optional description
  theme?: string;                // optional theme name
  layout: DashboardLayoutItem[]; // array of placed widgets
  globalFilters?: {
    timeRange?: { start: string; end: string };
  };
  createdAt: string;             // ISO 8601 timestamp
  updatedAt: string;             // ISO 8601 timestamp
  author: string;                // author identifier
  shared: boolean;               // whether the dashboard is shared
}
```

### Validation Rules

`validateDashboardDefinition` (exported from `shared/types/dashboard.ts`) checks:

- `name` is present and non-empty.
- `id` is present.
- `schemaVersion` is exactly `'1.0'`.
- Every layout item has a non-empty `componentName`.
- Every layout item has `w > 0` and `h > 0`.

Invalid definitions return `{ valid: false, errors: string[] }` rather than throwing.

`parseDashboardDefinition(unknown)` is the tolerant variant used at I/O boundaries (layout persistence and the dashboard service): it checks the top-level fields and every layout item, and checks that `config` is an object. `createEmptyDashboard(name, author)` builds a new empty definition.

---

## DashboardLayoutItem

```typescript
interface DashboardLayoutItem {
  i: string;                // grid item key (unique within the dashboard)
  componentName: string;    // registry key — must match a ComponentManifest name
  componentVersion: string; // semver — the manifest version the item was placed against (not currently compared)
  x: number;                // grid column (0-indexed)
  y: number;                // grid row (0-indexed)
  w: number;                // width in grid units (> 0)
  h: number;                // height in grid units (> 0)
  config: Record<string, unknown>; // per-widget settings; checked against configSchema by the Configure Widget form
}
```

On load, `parseDashboardDefinition` checks that every layout item is structurally valid and that `config` is an object. Per-widget `config` is validated against `ComponentManifest.configSchema` by the Configure Widget form; `ComponentRegistry.validateConfig` (a restricted type check) exists but is not currently called when a saved dashboard loads.

---

## Schema Versioning

The `schemaVersion` field is `'1.0'` for all current dashboards. When the schema evolves (new required fields, changed semantics), the version is expected to increment. Any `schemaVersion` other than `'1.0'` is rejected ("Unsupported schemaVersion"); there is no migration step yet.

Saved dashboard files in `./dashboard-layouts/` use `schemaVersion: '1.0'`. The directory is gitignored and local-only.

---

## Example

```json
{
  "id": "550e8400-e29b-41d4-a716-446655440000",
  "schemaVersion": "1.0",
  "name": "Platform Health Overview",
  "description": "Real-time health and cost monitoring",
  "layout": [
    {
      "i": "item-1",
      "componentName": "readiness-gate",
      "componentVersion": "1.0.0",
      "x": 0,
      "y": 0,
      "w": 6,
      "h": 4,
      "config": {}
    },
    {
      "i": "item-2",
      "componentName": "cost-trend-panel",
      "componentVersion": "1.0.0",
      "x": 6,
      "y": 0,
      "w": 6,
      "h": 4,
      "config": {
        "granularity": "day",
        "style": "area"
      }
    }
  ],
  "createdAt": "2026-04-29T00:00:00Z",
  "updatedAt": "2026-04-29T00:00:00Z",
  "author": "dashboard-author",
  "shared": false
}
```

---

## Related

- [`reference/omnidash-component-manifest.md`](omnidash-component-manifest.md) — `ComponentManifest` schema (defines `configSchema` per widget)
- [`architecture/omnidash-composable-frame.md`](../architecture/omnidash-composable-frame.md) — how dashboard definitions flow through the frame
- Source: `shared/types/dashboard.ts`
