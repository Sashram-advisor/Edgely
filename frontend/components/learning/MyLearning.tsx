"use client";

// My Learning. Everything shown comes from the platform API:
//   GET /users/me           -> learner, weekly study goal
//   GET /enrollments/me     -> the learner's certifications and their status
//   GET /tutor/me/context   -> mastery per exam domain (optional)
// The weekly goal is saved with PATCH /users/me.

import { useEffect, useRef, useState, type CSSProperties, type FormEvent, type ReactNode } from "react";
import Link from "next/link";
import WorkspaceShell, { StatusPanel } from "../workspace/WorkspaceShell";
import { useApi } from "@/hooks/useApi";
import { ApiError, enrollmentsApi, tutorApi, usersApi } from "@/utilities/backend_client";
import { formatDate } from "@/utilities/format";
import type { Enrollment, LearnerContext, PlatformUser } from "@/types/learning";
import styles from "./learning.module.css";

const tabs = ["My Courses", "Study Plan", "Completed"] as const;
const filters = ["In progress", "All"] as const;

type Tab = (typeof tabs)[number];
type Filter = (typeof filters)[number];

type LearningData = {
  user: PlatformUser;
  enrollments: Enrollment[];
  // null when the tutor is unavailable; the rest of the page still works.
  context: LearnerContext | null;
};

async function loadLearning(): Promise<LearningData> {
  const [user, enrollments] = await Promise.all([usersApi.me(), enrollmentsApi.mine()]);
  const context = await tutorApi.context().catch((error: unknown) => {
    if (error instanceof ApiError && error.status === 401) throw error;
    return null;
  });
  return { user, enrollments, context };
}

const isOpen = (e: Enrollment) => e.status === "active" || e.status === "paused";

function hoursLabel(hours: number | null): string {
  return hours == null ? "Not set" : `${hours} h / week`;
}

function Dial({ value, label, fraction = 1 }: { value: string; label: string; fraction?: number }) {
  const angle = Math.min(1, Math.max(0, fraction)) * 360;

  return (
    <div className={styles.dial} style={{ "--angle": `${angle}deg` } as CSSProperties}>
      <div>
        <strong>{value}</strong>
        <small>{label}</small>
      </div>
    </div>
  );
}

function Modal({ title, children, onClose }: { title: string; children: ReactNode; onClose: () => void }) {
  const dialogRef = useRef<HTMLDialogElement>(null);

  useEffect(() => {
    const dialog = dialogRef.current;
    dialog?.showModal();

    return () => {
      dialog?.close();
    };
  }, []);

  return (
    <dialog ref={dialogRef} className={styles.modal} aria-labelledby="learning-dialog-title" onCancel={onClose}>
      <header>
        <h2 id="learning-dialog-title">{title}</h2>
        <button type="button" aria-label="Close" onClick={onClose}>
          ×
        </button>
      </header>

      {children}
    </dialog>
  );
}

function Mastery({ enrollment, context }: { enrollment: Enrollment; context: LearnerContext | null }) {
  const domains = (context?.domain_progress ?? []).filter((d) => d.certification_id === enrollment.certification_id);
  const average = domains.length ? Math.round(domains.reduce((sum, d) => sum + d.mastery_score, 0) / domains.length) : null;

  return (
    <div className={styles.tracker}>
      <b>Topic mastery</b>
      {average == null ? (
        <p>No practice results yet.</p>
      ) : (
        <>
          <progress aria-label={`${enrollment.certification_name} mastery`} value={average} max={100} />
          <div className={styles.counts}>
            <span>{average}% average</span>
            <span>{domains.length} topics</span>
          </div>
        </>
      )}
    </div>
  );
}

function readTabFromUrl(): Tab {
  const tab = new URLSearchParams(window.location.search).get("tab");
  if (tab === "plan") return "Study Plan";
  if (tab === "completed") return "Completed";
  return "My Courses";
}

export default function MyLearning() {
  const state = useApi(loadLearning);
  const [activeTab, setActiveTab] = useState<Tab>("My Courses");
  const [activeFilter, setActiveFilter] = useState<Filter>("In progress");
  const [search, setSearch] = useState("");
  const [goalOpen, setGoalOpen] = useState(false);
  const [draftHours, setDraftHours] = useState("");
  const [goalError, setGoalError] = useState<string | null>(null);
  const [savingGoal, setSavingGoal] = useState(false);

  useEffect(() => {
    const sync = () => setActiveTab(readTabFromUrl());
    // The URL is only readable in the browser, after the first render.
    const timer = window.setTimeout(sync, 0);
    window.addEventListener("popstate", sync);
    return () => {
      window.clearTimeout(timer);
      window.removeEventListener("popstate", sync);
    };
  }, []);

  if (state.kind !== "ready") {
    return (
      <WorkspaceShell title="My Learning" user={null}>
        <StatusPanel kind={state.kind} message={state.kind === "error" ? state.message : undefined} onRetry={state.reload} />
      </WorkspaceShell>
    );
  }

  const { user, enrollments, context } = state.data;

  function switchTab(tab: Tab) {
    const url = new URL(window.location.href);
    if (tab === "My Courses") url.searchParams.delete("tab");
    else url.searchParams.set("tab", tab === "Study Plan" ? "plan" : "completed");
    window.history.pushState(null, "", url);
    setActiveTab(tab);
  }

  const openGoal = () => {
    setDraftHours(user.weekly_study_hours != null ? String(user.weekly_study_hours) : "");
    setGoalError(null);
    setGoalOpen(true);
  };

  const submitGoal = async (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    const hours = draftHours === "" ? null : Number(draftHours);
    if (hours != null && (!(hours > 0) || hours > 168 || Math.round(hours * 100) !== hours * 100)) {
      setGoalError("Enter hours above 0 and up to 168, with at most two decimals.");
      return;
    }
    setSavingGoal(true);
    try {
      await usersApi.update({ weekly_study_hours: hours });
      setGoalOpen(false);
      state.reload();
    } catch (error) {
      setGoalError(error instanceof ApiError ? error.message : "Could not save your goal.");
    } finally {
      setSavingGoal(false);
    }
  };

  const open = enrollments.filter(isOpen);
  const completed = enrollments.filter((e) => e.status === "completed");
  const visibleCourses = enrollments.filter(
    (e) =>
      (activeFilter === "All" || isOpen(e)) &&
      e.certification_name.toLowerCase().includes(search.trim().toLowerCase()),
  );
  const current = open.find((e) => e.certification_id === user.target_certification_id) ?? open[0] ?? null;

  const goalHours = user.weekly_study_hours;
  const plannedHours = Math.round(open.reduce((sum, e) => sum + (e.weekly_study_hours ?? 0), 0) * 100) / 100;
  const goalFraction = goalHours ? plannedHours / goalHours : 0;

  return (
    <WorkspaceShell title="My Learning" user={user}>
      <div className={styles.page}>
        <header>
          <small>YOUR LEARNING SPACE</small>
          <h1>My Learning</h1>
          <p>Pick up where you left off and make room for your next milestone.</p>
        </header>

        <nav className={styles.tabs} aria-label="My Learning sections">
          {tabs.map((tab) => (
            <button key={tab} type="button" aria-pressed={activeTab === tab} onClick={() => switchTab(tab)}>
              {tab}
            </button>
          ))}
        </nav>

        {activeTab === "My Courses" && (
          <>
            <section className={styles.hero}>
              <div>
                <small>YOUR CURRENT CERTIFICATION</small>
                <h2>{current ? current.certification_name : "No active certification"}</h2>
                <p>
                  {current
                    ? [current.goal, current.deadline && `Exam ${formatDate(current.deadline)}`].filter(Boolean).join(" · ") ||
                      "No goal or exam date set yet"
                    : "Enroll in a certification to start learning."}
                </p>
              </div>

              <Link className={styles.lime} href={current ? "/quiz" : "/certifications"}>
                {current ? "Continue Learning →" : "Browse certifications →"}
              </Link>

              <Dial value={String(open.length)} label="in progress" />
            </section>

            <label className={styles.search}>
              <input
                type="search"
                aria-label="Search your courses"
                placeholder="Search your courses"
                value={search}
                onChange={(event) => setSearch(event.target.value)}
              />
            </label>

            <div className={styles.filters} aria-label="Course status">
              {filters.map((filter) => (
                <button key={filter} aria-pressed={activeFilter === filter} onClick={() => setActiveFilter(filter)}>
                  {filter}
                </button>
              ))}
            </div>

            {visibleCourses.map((enrollment) => (
              <article key={enrollment.id} className={styles.course}>
                <div>
                  <small>{enrollment.status.toUpperCase()}</small>
                  <h3>{enrollment.certification_name}</h3>
                  <p>
                    {enrollment.deadline ? `Exam ${formatDate(enrollment.deadline)}` : "No exam date"} ·{" "}
                    {hoursLabel(enrollment.weekly_study_hours)}
                  </p>

                  <div className={styles.actions}>
                    <Link className={styles.lime} href="/quiz">
                      Practice →
                    </Link>
                    <Link className={styles.dark} href="/tutor">
                      Ask the tutor
                    </Link>
                  </div>
                </div>

                <Mastery enrollment={enrollment} context={context} />
              </article>
            ))}

            {visibleCourses.length === 0 && (
              <p role="status">
                {enrollments.length === 0 ? (
                  <>
                    You are not enrolled yet. <Link href="/certifications">Browse certifications</Link>.
                  </>
                ) : (
                  "No courses match your search and filter."
                )}
              </p>
            )}
          </>
        )}

        {activeTab === "Study Plan" && (
          <>
            <section className={styles.hero}>
              <Dial
                value={goalHours ? `${Math.round(goalFraction * 100)}%` : "–"}
                label="of weekly goal planned"
                fraction={goalFraction}
              />

              <div>
                <small>YOUR WEEKLY GOAL</small>
                <h2>{goalHours ? `${plannedHours} of ${goalHours} hours planned` : "No weekly goal set"}</h2>
                <p>Planned hours are the weekly hours set on your open enrollments.</p>
              </div>

              <button className={styles.lime} onClick={openGoal}>
                Edit study goal
              </button>
            </section>

            <section className={styles.card}>
              <h3>Open enrollments</h3>
              {open.map((e) => (
                <p key={e.id}>
                  <b>{e.certification_name}</b> · {hoursLabel(e.weekly_study_hours)}
                  {e.deadline ? ` · exam ${formatDate(e.deadline)}` : ""}
                  {e.status === "paused" ? " · paused" : ""}
                </p>
              ))}
              {open.length === 0 && <p>No open enrollments.</p>}
            </section>
          </>
        )}

        {activeTab === "Completed" && (
          <>
            <section className={styles.hero}>
              <Dial value={String(completed.length)} label="completed" />

              <div>
                <small>YOUR MILESTONES</small>
                <h2>{completed.length ? "Look how far you’ve come." : "Nothing completed yet."}</h2>
              </div>
            </section>

            <h3>Finished certifications</h3>

            <div className={styles.finished}>
              {completed.map((e) => (
                <article className={styles.award} key={e.id}>
                  <small>✓ COMPLETED</small>
                  <h3>{e.certification_name}</h3>
                  {e.goal && <p>{e.goal}</p>}
                  <p>Enrolled {formatDate(e.created_at)}</p>
                </article>
              ))}
            </div>
          </>
        )}

        {goalOpen && (
          <Modal title="Edit study goal" onClose={() => setGoalOpen(false)}>
            <form onSubmit={submitGoal}>
              <label>
                Weekly study hours
                <input
                  type="number"
                  min="0.01"
                  max="168"
                  step="0.01"
                  value={draftHours}
                  onChange={(event) => setDraftHours(event.target.value)}
                />
              </label>

              {goalError && <p role="alert">{goalError}</p>}

              <div className={styles.actions}>
                <button type="submit" className={styles.lime} disabled={savingGoal}>
                  {savingGoal ? "Saving…" : "Save goal"}
                </button>

                <button type="button" onClick={() => setGoalOpen(false)}>
                  Cancel
                </button>
              </div>
            </form>
          </Modal>
        )}
      </div>
    </WorkspaceShell>
  );
}
