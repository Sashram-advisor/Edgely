"use client";

// F2: practice quizzes. Three steps on one page:
//   setup   - pick a certification, a topic and a length; see past quizzes
//   taking  - one question at a time; answers stay in the browser until submit
//   result  - score, per-topic results and every answer with its explanation
// Every value comes from /quiz, /assessments, /certifications and /enrollments/me.

import { useEffect, useRef, useState } from "react";
import Link from "next/link";
import shell from "../dashboard/Dashboard.module.css";
import styles from "./Quiz.module.css";
import { Icon } from "../workspace/Icon";
import WorkspaceShell, { StatusPanel } from "../workspace/WorkspaceShell";
import { useApi } from "@/hooks/useApi";
import { ApiError, certificationsApi, enrollmentsApi, quizApi, usersApi } from "@/utilities/backend_client";
import { formatDate } from "@/utilities/format";
import type { Certification, Enrollment, PlatformUser } from "@/types/learning";
import type { AssessmentResult, AssessmentSummary, Quiz as QuizData, QuizQuestion, QuizTopic, QuestionResult } from "@/types/quiz";

const LENGTHS = [5, 10, 20];

type SetupData = {
  user: PlatformUser;
  certifications: Certification[];
  enrollments: Enrollment[];
  history: AssessmentSummary[];
};

type Step =
  | { kind: "setup" }
  | { kind: "taking"; quiz: QuizData }
  | { kind: "result"; result: AssessmentResult };

function errorText(error: unknown, fallback: string): string {
  return error instanceof ApiError ? error.message : fallback;
}

// Default certification: the profile's target if enrolled, else the newest active enrollment, else the first one.
function defaultCertification(data: SetupData): number | null {
  const active = data.enrollments.filter((e) => e.status === "active");
  const target = active.find((e) => e.certification_id === data.user.target_certification_id);
  return target?.certification_id ?? active[0]?.certification_id ?? data.certifications[0]?.id ?? null;
}

function keysOf(answer: Partial<{ key: string; keys: string[] }> | null | undefined): string[] {
  if (!answer) return [];
  if (Array.isArray(answer.keys)) return answer.keys;
  return answer.key ? [answer.key] : [];
}

export default function Quiz() {
  const state = useApi<SetupData>(() =>
    Promise.all([usersApi.me(), certificationsApi.list(), enrollmentsApi.mine(), quizApi.history()]).then(
      ([user, certifications, enrollments, history]) => ({ user, certifications, enrollments, history }),
    ),
  );
  const [step, setStep] = useState<Step>({ kind: "setup" });

  if (state.kind !== "ready") {
    return (
      <WorkspaceShell title="Practice" user={null}>
        <StatusPanel kind={state.kind} message={state.kind === "error" ? state.message : undefined} onRetry={state.reload} />
      </WorkspaceShell>
    );
  }

  const backToSetup = () => {
    setStep({ kind: "setup" });
    state.reload();
  };

  return (
    <WorkspaceShell title="Practice" user={state.data.user}>
      {step.kind === "setup" && (
        <Setup data={state.data} onStart={(quiz) => setStep({ kind: "taking", quiz })} onReview={(result) => setStep({ kind: "result", result })} />
      )}
      {step.kind === "taking" && (
        <Taking quiz={step.quiz} onDone={(result) => setStep({ kind: "result", result })} onQuit={backToSetup} />
      )}
      {step.kind === "result" && <Result result={step.result} onAgain={backToSetup} />}
    </WorkspaceShell>
  );
}

// --------------------------------------------------------------------------
// Setup
// --------------------------------------------------------------------------

function Setup({
  data,
  onStart,
  onReview,
}: {
  data: SetupData;
  onStart: (quiz: QuizData) => void;
  onReview: (result: AssessmentResult) => void;
}) {
  const [certificationId, setCertificationId] = useState<number | null>(() => defaultCertification(data));
  const [topicId, setTopicId] = useState<number | null>(null);
  const [length, setLength] = useState(10);
  const [starting, setStarting] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [openingId, setOpeningId] = useState<number | null>(null);

  const topics = useApi<QuizTopic[]>(
    () => (certificationId == null ? Promise.resolve([]) : quizApi.topics(certificationId)),
    [certificationId],
  );
  const topicList = topics.kind === "ready" ? topics.data : [];
  const available = topicId == null
    ? topicList.reduce((sum, t) => sum + t.question_count, 0)
    : topicList.find((t) => t.exam_domain_id === topicId)?.question_count ?? 0;

  const enrolledIds = new Set(data.enrollments.filter((e) => e.status === "active" || e.status === "paused").map((e) => e.certification_id));
  const ordered = [...data.certifications].sort((a, b) => Number(enrolledIds.has(b.id)) - Number(enrolledIds.has(a.id)));

  const start = async (event: React.FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    if (certificationId == null) return;
    setStarting(true);
    setError(null);
    try {
      onStart(await quizApi.start({ certification_id: certificationId, exam_domain_id: topicId, question_count: length }));
    } catch (e) {
      setError(errorText(e, "Could not start the quiz. Please try again."));
      setStarting(false);
    }
  };

  const review = async (id: number) => {
    setOpeningId(id);
    setError(null);
    try {
      onReview(await quizApi.result(id));
    } catch (e) {
      setError(errorText(e, "Could not open that quiz."));
      setOpeningId(null);
    }
  };

  const finished = data.history.filter((h) => h.completed_at != null);

  return (
    <>
      <section className={styles.intro}>
        <div className={shell.eyebrow}><span className={shell.eyebrowLine} /> PRACTICE</div>
        <h1>Test what you know</h1>
        <p>Short quizzes from reviewed exam questions. Each one updates your topic mastery on the dashboard.</p>
      </section>

      {data.certifications.length === 0 ? (
        <div className={`${shell.card} ${styles.empty}`}>
          No certifications are open yet. <Link href="/certifications" className={shell.smallLink}>Browse certifications <Icon name="arrow" size={14} /></Link>
        </div>
      ) : (
        <form className={`${shell.card} ${styles.setup}`} onSubmit={start}>
          <label className={styles.field}>
            <span>Certification</span>
            <select
              value={certificationId ?? ""}
              onChange={(e) => { setCertificationId(Number(e.target.value)); setTopicId(null); }}
            >
              {ordered.map((c) => (
                <option key={c.id} value={c.id}>{c.name}{enrolledIds.has(c.id) ? " (enrolled)" : ""}</option>
              ))}
            </select>
          </label>

          <label className={styles.field}>
            <span>Topic</span>
            <select
              value={topicId ?? ""}
              onChange={(e) => setTopicId(e.target.value ? Number(e.target.value) : null)}
              disabled={topics.kind !== "ready" || topicList.length === 0}
            >
              <option value="">All topics</option>
              {topicList.map((t) => (
                <option key={t.exam_domain_id} value={t.exam_domain_id}>{t.name} ({t.question_count})</option>
              ))}
            </select>
          </label>

          <fieldset className={styles.field}>
            <legend>Length</legend>
            <div className={styles.lengths}>
              {LENGTHS.map((n) => (
                <button type="button" key={n} className={`${styles.chip} ${length === n ? styles.chipOn : ""}`} aria-pressed={length === n} onClick={() => setLength(n)}>
                  {n} questions
                </button>
              ))}
            </div>
          </fieldset>

          <div className={styles.setupFoot}>
            <span className={styles.hint}>
              {topics.kind === "loading" && "Loading topics…"}
              {topics.kind === "error" && topics.message}
              {topics.kind === "ready" && (available === 0
                ? "There are no practice questions for this certification yet."
                : `${Math.min(available, length)} of ${available} available question${available === 1 ? "" : "s"}.`)}
            </span>
            <button className={styles.primary} disabled={starting || available === 0 || topics.kind !== "ready"}>
              {starting ? "Starting…" : "Start quiz"} <Icon name="play" size={15} />
            </button>
          </div>
          {error && <div className={styles.error} role="alert">{error}</div>}
        </form>
      )}

      <h2 className={styles.sectionTitle}>Past quizzes</h2>
      {finished.length === 0 ? (
        <div className={`${shell.card} ${styles.empty}`}>Your finished quizzes will appear here.</div>
      ) : (
        <div className={styles.history}>
          {finished.map((h) => (
            <button key={h.id} className={`${shell.card} ${styles.historyRow}`} onClick={() => review(h.id)} disabled={openingId != null}>
              <span className={styles.historyMain}>
                <strong>{h.certification_name}</strong>
                <small>{formatDate(h.completed_at)} · {h.correct} of {h.answered} correct</small>
              </span>
              <span className={`${styles.score} ${scoreTone(h.score)}`}>{h.score == null ? "–" : `${Math.round(h.score)}%`}</span>
              <span className={styles.historyAction}>{openingId === h.id ? "Opening…" : "Review"} <Icon name="arrow" size={14} /></span>
            </button>
          ))}
        </div>
      )}
    </>
  );
}

function scoreTone(score: number | null): string {
  if (score == null) return "";
  if (score >= 70) return styles.good;
  if (score >= 50) return styles.fair;
  return styles.low;
}

// --------------------------------------------------------------------------
// Taking the quiz
// --------------------------------------------------------------------------

function Taking({ quiz, onDone, onQuit }: { quiz: QuizData; onDone: (result: AssessmentResult) => void; onQuit: () => void }) {
  const [index, setIndex] = useState(0);
  const [answers, setAnswers] = useState<Record<number, string[]>>({});
  const [submitting, setSubmitting] = useState(false);
  const [confirming, setConfirming] = useState(false);
  const [error, setError] = useState<string | null>(null);
  // Seconds spent per question; time counts while that question is on screen.
  const spent = useRef<Record<number, number>>({});
  const shownAt = useRef<number | null>(null);

  const question = quiz.questions[index];
  const total = quiz.questions.length;
  const answeredCount = quiz.questions.filter((q) => (answers[q.id] ?? []).length > 0).length;

  // The clock restarts whenever a question is shown.
  useEffect(() => {
    shownAt.current = Date.now();
  }, [index]);

  const stopClock = () => {
    if (shownAt.current == null) return;
    const id = quiz.questions[index].id;
    spent.current[id] = (spent.current[id] ?? 0) + (Date.now() - shownAt.current) / 1000;
    shownAt.current = null;
  };

  const go = (next: number) => {
    stopClock();
    setIndex(next);
  };

  const choose = (q: QuizQuestion, key: string) => {
    setAnswers((prev) => {
      const current = prev[q.id] ?? [];
      if (q.type !== "multiple_response") return { ...prev, [q.id]: [key] };
      return { ...prev, [q.id]: current.includes(key) ? current.filter((k) => k !== key) : [...current, key] };
    });
  };

  const submit = async () => {
    stopClock();
    setSubmitting(true);
    setError(null);
    try {
      const result = await quizApi.submit(
        quiz.assessment_id,
        quiz.questions.map((q) => {
          const chosen = answers[q.id] ?? [];
          return {
            question_id: q.id,
            selected_answer: chosen.length === 0 ? null : q.type === "multiple_response" ? { keys: chosen } : { key: chosen[0] },
            time_spent_seconds: Math.round(spent.current[q.id] ?? 0),
          };
        }),
      );
      onDone(result);
    } catch (e) {
      setError(errorText(e, "Could not submit your answers. Please try again."));
      setSubmitting(false);
      setConfirming(false);
    }
  };

  const requestSubmit = () => (answeredCount < total ? setConfirming(true) : submit());
  const chosen = answers[question.id] ?? [];
  const multiple = question.type === "multiple_response";

  return (
    <>
      <div className={styles.takingHead}>
        <div>
          <div className={shell.eyebrow}><span className={shell.eyebrowLine} /> {quiz.certification_name.toUpperCase()}</div>
          <h1 className={styles.counter}>Question {index + 1} <span>of {total}</span></h1>
        </div>
        <button className={shell.subtleButton} onClick={onQuit} disabled={submitting}>Leave quiz</button>
      </div>
      <div className={styles.track} role="progressbar" aria-valuemin={0} aria-valuemax={total} aria-valuenow={answeredCount} aria-label="Questions answered">
        <span style={{ width: `${(answeredCount / total) * 100}%` }} />
      </div>

      <section className={`${shell.card} ${styles.question}`} aria-labelledby="question-stem">
        <div className={styles.meta}>
          {question.exam_domain_name && <span>{question.exam_domain_name}</span>}
          {question.difficulty && <span>{question.difficulty}</span>}
          {multiple && <span className={styles.multiTag}>Select all that apply</span>}
        </div>
        <h2 id="question-stem">{question.stem}</h2>
        <div className={styles.options} role={multiple ? "group" : "radiogroup"} aria-labelledby="question-stem">
          {question.options.map((o) => {
            const on = chosen.includes(o.key);
            return (
              <button
                key={o.key}
                type="button"
                role={multiple ? "checkbox" : "radio"}
                aria-checked={on}
                className={`${styles.option} ${on ? styles.optionOn : ""}`}
                onClick={() => choose(question, o.key)}
                disabled={submitting}
              >
                <span className={`${styles.optionKey} ${multiple ? styles.square : ""}`}>{o.key}</span>
                <span>{o.text}</span>
              </button>
            );
          })}
        </div>
      </section>

      {error && <div className={styles.error} role="alert">{error}</div>}

      <div className={styles.nav}>
        <button className={shell.subtleButton} onClick={() => go(index - 1)} disabled={index === 0 || submitting}>Previous</button>
        <div className={styles.dots} aria-hidden="true">
          {quiz.questions.map((q, i) => (
            <button key={q.id} tabIndex={-1} className={`${styles.dot} ${i === index ? styles.dotCurrent : ""} ${(answers[q.id] ?? []).length ? styles.dotDone : ""}`} onClick={() => go(i)} />
          ))}
        </div>
        {index < total - 1 ? (
          <button className={styles.primary} onClick={() => go(index + 1)} disabled={submitting}>Next <Icon name="arrow" size={15} /></button>
        ) : (
          <button className={styles.primary} onClick={requestSubmit} disabled={submitting}>{submitting ? "Submitting…" : "Submit answers"}</button>
        )}
      </div>

      {confirming && (
        <div className={shell.modalOverlay} onMouseDown={(e) => { if (e.target === e.currentTarget) setConfirming(false); }}>
          <section className={shell.modal} role="dialog" aria-modal="true" aria-labelledby="confirm-title">
            <h2 id="confirm-title">Submit with {total - answeredCount} unanswered?</h2>
            <p>Unanswered questions count as incorrect.</p>
            <div className={shell.modalActions}>
              <button className={shell.subtleButton} onClick={() => setConfirming(false)}>Keep answering</button>
              <button className={shell.confirmButton} onClick={submit} disabled={submitting}>{submitting ? "Submitting…" : "Submit"}</button>
            </div>
          </section>
        </div>
      )}
    </>
  );
}

// --------------------------------------------------------------------------
// Result
// --------------------------------------------------------------------------

function Result({ result, onAgain }: { result: AssessmentResult; onAgain: () => void }) {
  const [onlyWrong, setOnlyWrong] = useState(false);
  const shown = onlyWrong ? result.questions.filter((q) => !q.is_correct) : result.questions;

  return (
    <>
      <section className={`${shell.card} ${styles.resultHero}`}>
        <div className={`${styles.bigScore} ${scoreTone(result.score)}`}>{result.score == null ? "–" : `${Math.round(result.score)}%`}</div>
        <div className={styles.resultText}>
          <div className={shell.eyebrow}><span className={shell.eyebrowLine} /> {result.certification_name.toUpperCase()}</div>
          <h1>{result.correct} of {result.answered} correct</h1>
          <p>{formatDate(result.completed_at ?? result.started_at)} · Your topic mastery on the dashboard now includes this quiz.</p>
          <div className={styles.resultActions}>
            <button className={styles.primary} onClick={onAgain}>New quiz <Icon name="play" size={15} /></button>
            <Link className={shell.subtleButton} href="/dashboard">Dashboard</Link>
            <Link className={shell.subtleButton} href="/tutor">Ask the tutor</Link>
          </div>
        </div>
      </section>

      {result.domains.length > 0 && (
        <>
          <h2 className={styles.sectionTitle}>By topic</h2>
          <div className={styles.domains}>
            {result.domains.map((d) => (
              <div key={d.exam_domain_id} className={`${shell.card} ${styles.domain}`}>
                <strong>{d.name}</strong>
                <small>{d.correct} of {d.answered} this quiz · {Math.round(d.mastery_score)}% mastery overall</small>
                <div className={styles.track}><span style={{ width: `${d.mastery_score}%` }} /></div>
              </div>
            ))}
          </div>
        </>
      )}

      <div className={styles.reviewHead}>
        <h2 className={styles.sectionTitle}>Review</h2>
        <label className={styles.toggle}>
          <input type="checkbox" checked={onlyWrong} onChange={(e) => setOnlyWrong(e.target.checked)} /> Only incorrect
        </label>
      </div>
      {shown.length === 0 ? (
        <div className={`${shell.card} ${styles.empty}`}>Nothing to review: every answer was correct.</div>
      ) : (
        <ol className={styles.review}>
          {shown.map((q) => <ReviewItem key={q.question_id} q={q} />)}
        </ol>
      )}
    </>
  );
}

function ReviewItem({ q }: { q: QuestionResult }) {
  const selected = keysOf(q.selected_answer);
  const correct = keysOf(q.correct_answer);
  return (
    <li className={`${shell.card} ${styles.reviewItem}`}>
      <div className={styles.meta}>
        <span className={q.is_correct ? styles.good : styles.low}>{q.is_correct ? "Correct" : selected.length ? "Incorrect" : "Skipped"}</span>
        {q.exam_domain_name && <span>{q.exam_domain_name}</span>}
      </div>
      <h3>{q.stem}</h3>
      <ul className={styles.reviewOptions}>
        {q.options.map((o) => {
          const isRight = correct.includes(o.key);
          const isPicked = selected.includes(o.key);
          return (
            <li key={o.key} className={`${isRight ? styles.right : ""} ${isPicked && !isRight ? styles.wrong : ""}`}>
              <span className={styles.optionKey}>{o.key}</span>
              <span>{o.text}</span>
              {isRight && <em>correct answer</em>}
              {isPicked && !isRight && <em>your answer</em>}
              {isPicked && isRight && <em>your answer</em>}
            </li>
          );
        })}
      </ul>
      {q.explanation && <p className={styles.explanation}>{q.explanation}</p>}
    </li>
  );
}
