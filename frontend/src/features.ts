// Feature flags for staged rollout (mirrors the backend roadmap phases).
//
// Cognate Family / multi-language atlas expansion is intentionally DISABLED
// until Phase 4. During Phases 1–3 the backend keeps background expansion off
// (roadmap 1e) and `/api/etymology/family` deliberately returns 404 (roadmap
// 2b: "serve nothing for stale/below-version data"). With this flag off the
// frontend never issues the family request — avoiding a retry storm against a
// deliberately-404ing endpoint — and never surfaces the disabled mode in the UI.
//
// Flip to true in Phase 4 once the backend produces mode-tagged, sense-aware
// family snapshots and a relation-aware Cognate Family renderer exists.
export const COGNATE_FAMILY_ENABLED = false
