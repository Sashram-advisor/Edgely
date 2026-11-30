// Shapes returned by the practice quiz API. Field names match docs/api/quiz.md.

export type QuestionType = "multiple_choice" | "multiple_response" | "true_false";
export type AssessmentType = "concept_quiz" | "mock_exam" | "diagnostic";

// {"key": "B"} for single-answer questions, {"keys": ["A", "C"]} for multiple_response.
export type QuizAnswer = { key: string } | { keys: string[] };

export type QuestionOption = { key: string; text: string };

export type QuizTopic = { exam_domain_id: number; name: string; question_count: number };

export type QuizQuestion = {
  id: number;
  type: QuestionType;
  stem: string;
  options: QuestionOption[];
  exam_domain_id: number | null;
  exam_domain_name: string | null;
  difficulty: string | null;
};

export type QuizStart = {
  certification_id: number;
  exam_domain_id?: number | null;
  question_count?: number;
  type?: AssessmentType;
};

export type Quiz = {
  assessment_id: number;
  certification_id: number;
  certification_name: string;
  type: AssessmentType;
  started_at: string;
  questions: QuizQuestion[];
};

export type SubmittedAnswer = {
  question_id: number;
  selected_answer: QuizAnswer | null;
  time_spent_seconds?: number | null;
};

export type QuestionResult = {
  question_id: number;
  type: QuestionType;
  stem: string;
  options: QuestionOption[];
  exam_domain_id: number | null;
  exam_domain_name: string | null;
  selected_answer: Partial<{ key: string; keys: string[] }> | null;
  correct_answer: Partial<{ key: string; keys: string[] }>;
  is_correct: boolean;
  explanation: string | null;
};

export type DomainScore = {
  exam_domain_id: number;
  name: string;
  correct: number;
  answered: number;
  mastery_score: number;
};

export type AssessmentSummary = {
  id: number;
  certification_id: number;
  certification_name: string;
  type: string;
  started_at: string;
  completed_at: string | null;
  score: number | null;
  answered: number;
  correct: number;
};

export type AssessmentResult = AssessmentSummary & {
  questions: QuestionResult[];
  domains: DomainScore[];
};
