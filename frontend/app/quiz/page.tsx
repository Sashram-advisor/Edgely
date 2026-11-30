import type { Metadata } from "next";
import Quiz from "../../components/quiz/Quiz";

export const metadata: Metadata = {
  title: "Practice quiz | Edgely",
};

export default function QuizPage() {
  return <Quiz />;
}
