export type QuizOption = { key: string; text: string };

export type QuizQuestion = {
  id: number;
  certification_id: number;
  type: string;
  stem: string;
  options: QuizOption[];
  difficulty: string | null;
};

export type QuizGrade = {
  question_id: number;
  stem: string;
  selected: string[];
  correct_keys: string[];
  is_correct: boolean;
  explanation: string | null;
};

export type QuizResult = {
  assessment_id: number;
  certification_id: number;
  correct: number;
  total: number;
  score: number;
  grades: QuizGrade[];
};
