"use client";

// F2: a learner picks a certification, answers the seeded approved questions,
// and receives a score from POST /quiz/submissions.

import { useEffect, useState, type FormEvent } from "react";
import shell from "../dashboard/Dashboard.module.css";
import styles from "./Quiz.module.css";
import WorkspaceShell, { StatusPanel } from "../workspace/WorkspaceShell";
import { useApi } from "@/hooks/useApi";
import { ApiError, certificationsApi, quizApi, setAccessTokenProvider, usersApi } from "@/utilities/backend_client";
import type { QuizQuestion, QuizResult } from "@/types/quiz";

async function useSupabaseSession(): Promise<void> {
  const { supabase } = await import("@/utilities/supabase");
  setAccessTokenProvider(async () => {
    const { data } = await supabase.auth.getSession();
    return data.session?.access_token ?? null;
  });
}

export default function Quiz() {
  const state = useApi(() =>
    useSupabaseSession().then(() =>
      Promise.all([usersApi.me(), certificationsApi.list()]).then(([user, certifications]) => ({ user, certifications })),
    ),
  );
  const [certificationId, setCertificationId] = useState<number | null>(null);
  const [questions, setQuestions] = useState<QuizQuestion[] | null>(null);
  const [loadError, setLoadError] = useState<string | null>(null);
  const [answers, setAnswers] = useState<Record<number, string[]>>({});
  const [submitting, setSubmitting] = useState(false);
  const [submitError, setSubmitError] = useState<string | null>(null);
  const [result, setResult] = useState<QuizResult | null>(null);

  useEffect(() => {
    if (state.kind === "ready" && certificationId === null && state.data.certifications.length > 0) {
      setCertificationId(state.data.certifications[0].id);
    }
  }, [state, certificationId]);

  useEffect(() => {
    if (certificationId === null) return;
    let cancelled = false;
    setQuestions(null);
    setLoadError(null);
    setAnswers({});
    setResult(null);
    setSubmitError(null);
    quizApi.questions(certificationId).then(
      (rows) => { if (!cancelled) setQuestions(rows); },
      (error: unknown) => {
        if (cancelled) return;
        setQuestions([]);
        setLoadError(error instanceof ApiError ? error.message : "Could not load the quiz.");
      },
    );
    return () => { cancelled = true; };
  }, [certificationId]);

  if (state.kind !== "ready") {
    return (
      <WorkspaceShell title="Practice" user={null}>
        <StatusPanel kind={state.kind} message={state.kind === "error" ? state.message : undefined} onRetry={state.reload} />
      </WorkspaceShell>
    );
  }

  const { user, certifications } = state.data;

  const toggle = (question: QuizQuestion, key: string) => {
    setAnswers((current) => {
      const chosen = current[question.id] ?? [];
      const next = question.type === "multiple_response"
        ? (chosen.includes(key) ? chosen.filter((item) => item !== key) : [...chosen, key])
        : [key];
      return { ...current, [question.id]: next };
    });
  };

  const submit = async (event: FormEvent) => {
    event.preventDefault();
    if (!questions || certificationId === null) return;
    const missing = questions.some((question) => (answers[question.id] ?? []).length === 0);
    if (missing) {
      setSubmitError("Answer every question before submitting.");
      return;
    }
    setSubmitting(true);
    setSubmitError(null);
    try {
      const scored = await quizApi.submit(
        certificationId,
        questions.map((question) => ({ question_id: question.id, selected: answers[question.id] })),
      );
      setResult(scored);
    } catch (error) {
      setSubmitError(error instanceof ApiError ? error.message : "Could not score the quiz.");
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <WorkspaceShell title="Practice" user={user}>
      <section className={styles.intro}>
        <div className={shell.eyebrow}><span className={shell.eyebrowLine} /> PRACTICE QUIZ</div>
        <h1>Check what you know</h1>
        <p>Ten approved questions from the seed. Your score is saved when you submit.</p>
      </section>

      {certifications.length === 0 ? (
        <div className={`${shell.card} ${styles.empty}`}>No certifications are available yet.</div>
      ) : (
        <label className={styles.picker}>
          Certification
          <select
            value={certificationId ?? ""}
            onChange={(event) => setCertificationId(Number(event.target.value))}
          >
            {certifications.map((certification) => (
              <option key={certification.id} value={certification.id}>{certification.name}</option>
            ))}
          </select>
        </label>
      )}

      {loadError && <p className={styles.error} role="alert">{loadError}</p>}
      {questions === null && certificationId !== null && <p className={styles.muted}>Loading questions…</p>}

      {result && (
        <section className={styles.score} role="status">
          <strong>{result.score}%</strong>
          <span>{result.correct} of {result.total} correct</span>
        </section>
      )}

      {questions && questions.length > 0 && (
        <form className={styles.list} onSubmit={submit}>
          {questions.map((question, index) => {
            const grade = result?.grades.find((item) => item.question_id === question.id);
            return (
              <fieldset key={question.id} className={`${shell.card} ${styles.question}`}>
                <legend>{index + 1}. {question.stem}</legend>
                {question.options.map((option) => {
                  const chosen = (answers[question.id] ?? []).includes(option.key);
                  return (
                    <label key={option.key} className={chosen ? styles.chosen : undefined}>
                      <input
                        type={question.type === "multiple_response" ? "checkbox" : "radio"}
                        name={`question-${question.id}`}
                        checked={chosen}
                        onChange={() => toggle(question, option.key)}
                        disabled={result !== null}
                      />
                      <span>{option.key}. {option.text}</span>
                    </label>
                  );
                })}
                {grade && (
                  <p className={grade.is_correct ? styles.right : styles.wrong}>
                    {grade.is_correct ? "Correct." : `Answer: ${grade.correct_keys.join(", ")}.`}
                    {grade.explanation ? ` ${grade.explanation}` : ""}
                  </p>
                )}
              </fieldset>
            );
          })}
          {submitError && <p className={styles.error} role="alert">{submitError}</p>}
          {result === null && (
            <button className={styles.submit} type="submit" disabled={submitting}>
              {submitting ? "Scoring…" : "Submit quiz"}
            </button>
          )}
        </form>
      )}
    </WorkspaceShell>
  );
}
