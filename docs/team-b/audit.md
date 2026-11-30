# Team B audit (checklist L11)

Scope: the Team B frontend files on `main` @ d992a0b (`app/page.tsx`,
`components/dashboard/Dashboard.tsx`, `components/catalog/*`,
`components/workspace/*`, `components/learning/*`, `utilities/backend_client.ts`)
plus the B-facing parts of the build. Date: 2026-11-30.

## Fixed on `feat/b-quiz-eval`

| # | Finding | Severity | Fix |
|---|---|---|---|
| B-1 | `Dashboard.tsx` did not compile on main. The merge of main into `feat/b-learner-pages` (fb862a8) kept the pre-F3 header from the My Learning commit and dropped the F3 state, so `state`, `pickedDay`, `setSelectedDay`, `activityIcon` and `usePathname` were undefined, and sample data (7-day streak, 83% quiz) was back. `next build` and `tsc` failed. | P0 | Restored the F3 dashboard; `/my-learning` now renders inside `WorkspaceShell`, and "My Learning" is in the shared sidebar. |
| B-2 | Nothing called `setAccessTokenProvider()`, so after a real Supabase sign-in the dashboard, catalogue and quiz still answered 401 ("Please sign in"). Only the dev token worked. | P0 | `backend_client.ts` reads the Supabase session by default. |
| B-3 | `frontend/package-lock.json` did not include `@supabase/supabase-js`, so `npm ci` failed (it will fail in CI, O1). | P1 | Lock file regenerated. |
| B-7 | The sidebar's sign-out modal said "Sign-out arrives with the Supabase sign-in work" although `signOut()` exists. | P2 | Sign out now calls `signOut()` and goes to `/login`. |
| B-4 | `/quiz` (the sidebar's Practice link) was an empty folder: a 404. | P1 | F2 built. |

## Open

| # | Finding | Owner | Suggested fix |
|---|---|---|---|
| B-5 | `components/learning/MyLearning.tsx` and `data.ts` are entirely hard-coded: the courses, lessons, schedule and awards are sample data, and progress is kept in `localStorage`. It shows "AWS Solutions Architect" to every learner, whatever they enrolled in. | Khang / B | Drive courses from `GET /enrollments/me` and topics from `GET /quiz/topics`; replace lesson progress with `progress` mastery; label the page "preview" until then. |
| B-6 | `GET /tutor/me/context` is 404 when the API runs as `app.main:app`; it exists only under `app.merged_main:app`. The dashboard copes ("Topic results are unavailable"), but topic mastery and readiness never show unless the merged app is what is deployed. | A (main.py owner) | Decide which app is the entry point (L12) and document it in the README/compose file. |
| B-8 | The Next.js build and dev server report that `next@16.4.3` has a known security advisory. | B / C | Review the advisory and bump `next` and `eslint-config-next` together in a separate PR. |
| B-9 | `integration_tests/test_merge.py::test_local_tutor_routes_are_registered` fails on main: `/local-tutor` is opt-in since the M1 cleanup but the test still expects it. `feat/team-a-p1` edits that test. | A | Land team-a-p1 or update the test. |
| B-10 | Quiz: no table links an assessment to the questions it served, so submit accepts any approved question of that certification (see `docs/api/quiz.md`). Fine for self-graded practice. | B / C | Add `assessment_questions` before quiz scores are shown to anyone else. |
| B-11 | `/progress` is not built; the old dashboard nav linked to it. The shared sidebar does not, so nothing links there now. | B | Build it later or leave it out. |
