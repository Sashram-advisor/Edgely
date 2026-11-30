# Practice quiz API (checklist F2)

Owner: Workstream B. Code: `backend/app/routes/quiz.py`, `routes/assessments.py`,
`services/quiz_service.py`, `repositories/quiz.py`, `schemas/quiz.py`.
Page: `frontend/app/quiz` (`components/quiz/Quiz.tsx`).

Every endpoint needs `Authorization: Bearer <supabase-access-token>` and a
platform user (see `m1-contract.md`): `401` without a valid token, `403` until
`POST /users/me` has run. The learner is always the token's user.

Only questions with `review_status = 'approved'` are served or graded.

## Answer shapes

Same as `questions.correct_answer` in the seed:

| Question type | Answer |
|---|---|
| `multiple_choice`, `true_false` | `{"key": "B"}` |
| `multiple_response` | `{"keys": ["A", "C"]}` (order does not matter; all-or-nothing) |

## `GET /quiz/topics?certification_id=1`

Exam domains of the certification that have approved questions.

```json
[{"exam_domain_id": 2, "name": "Design Secure Architectures", "question_count": 4}]
```

`422` for an unknown or inactive certification.

## `POST /quiz` → `201`

```json
{"certification_id": 1, "exam_domain_id": 2, "question_count": 10, "type": "concept_quiz"}
```

Only `certification_id` is required. `question_count` is 1–50 (default 10);
`type` is `concept_quiz` (default), `mock_exam` or `diagnostic`. Questions are
picked at random. Creates an `assessments` row and returns the questions
**without** `correct_answer` or `explanation`:

```json
{
  "assessment_id": 14,
  "certification_id": 1,
  "certification_name": "AWS Certified Solutions Architect – Associate",
  "type": "concept_quiz",
  "started_at": "2026-11-30T16:02:11.120Z",
  "questions": [
    {"id": 7, "type": "multiple_response", "stem": "Which TWO ...",
     "options": [{"key": "A", "text": "..."}], "exam_domain_id": 7,
     "exam_domain_name": "Networking", "difficulty": "intermediate"}
  ]
}
```

`422` for an unknown/inactive certification, a topic of another certification,
or a selection with no approved questions.

## `POST /assessments/{id}/submit` → `200`

```json
{"answers": [
  {"question_id": 7, "selected_answer": {"keys": ["A", "C"]}, "time_spent_seconds": 40},
  {"question_id": 8, "selected_answer": null}
]}
```

`selected_answer: null` means skipped and is graded wrong. Each question at most
once. In **one transaction** it writes one `attempts` row per answer, sets
`completed_at` and `score` (percent of submitted answers, two decimals), and
recomputes `progress` for every exam domain touched. `progress.mastery_score`
is the share of all the learner's attempts in that domain that were correct,
so the dashboard's topic mastery (`GET /tutor/me/context`) moves with each quiz.

Returns the same body as `GET /assessments/{id}`.

| Status | When |
|---|---|
| `404` | No such assessment, or it belongs to someone else |
| `409` | Already submitted (nothing is written) |
| `422` | A question that is not an approved question of this certification, an unknown option key, or `key` vs `keys` mismatched with the question type (nothing is written) |

## `GET /assessments/{id}` → `200`

```json
{
  "id": 14, "certification_id": 1, "certification_name": "...", "type": "concept_quiz",
  "started_at": "...", "completed_at": "...", "score": 66.67, "answered": 3, "correct": 2,
  "questions": [
    {"question_id": 7, "type": "multiple_response", "stem": "...", "options": [...],
     "exam_domain_id": 7, "exam_domain_name": "Networking",
     "selected_answer": {"keys": ["A", "C"]}, "correct_answer": {"keys": ["A", "C"]},
     "is_correct": true, "explanation": "..."}
  ],
  "domains": [{"exam_domain_id": 7, "name": "Networking", "correct": 1, "answered": 1, "mastery_score": 75.0}]
}
```

`domains[].correct/answered` are for this quiz; `mastery_score` is the learner's
current mastery across all quizzes. An unfinished quiz returns `completed_at`
and `score` as `null` and empty `questions`.

## `GET /assessments/me` → `200`

The learner's 50 most recent assessments, newest first, including unfinished
ones: the summary fields above without `questions` and `domains`.

## Known limits

* No table records which questions a quiz served, so submit accepts any approved
  question of the assessment's certification. Harmless for self-graded practice;
  add an `assessment_questions` table before scores mean anything to anyone else.
* Abandoned (never submitted) assessments stay with `completed_at = null`.
