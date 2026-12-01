import RequireAuth from "@/components/auth/RequireAuth";
import type { Metadata } from "next";
import Quiz from "../../components/quiz/Quiz";

export const metadata: Metadata = {
  title: "Practice | Edgely",
};

export default function QuizPage() {
  return (
    <RequireAuth>
      <Quiz />
    </RequireAuth>
  );
}
