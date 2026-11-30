/**
 * Every figure the landing page shows, in one place, so they can be updated when the
 * question set grows. Sources: NOTES.md, "Baseline" (Step 4) and "Database pipeline (6.5c)",
 * and the refusal check in Step 4. Never put a number here that was not measured.
 */

export const results = {
  repo: "requests",
  answerable: 57,
  unanswerable: 9,
  hitRate: {
    before: 0.74,
    beforeLabel: "vector search only",
    after: 0.93,
    afterLabel: "hybrid search in Postgres",
  },
  refused: 9,
  caveat:
    "The search variants were chosen using these same questions, so the figures may be optimistic. A larger question set would be a fairer test.",
};
