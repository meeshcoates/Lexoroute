// Feature flags for optional product surfaces.
//
// The Translation Atlas (the cross-language "world map") is enabled.
// `/api/etymology/family` now computes the atlas on the fly (translate the word
// into the configured languages and trace each one's origin) and returns 200
// with a possibly-empty atlas, so there's no retry storm. With this flag on the
// frontend fetches the atlas and overlays the other languages on the map.
//
// NOTE: this powers the Translation Atlas. A *relation-aware* Cognate Family
// mode (strict cognates vs loan families) is still a separate, deferred refinement.
export const COGNATE_FAMILY_ENABLED = true

// Story narrator. Model options are fetched from `/api/story-options`
// so backend config is the single source of truth.
