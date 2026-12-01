import type { Metadata } from "next";
import RequireAuth from "../../components/auth/RequireAuth";
import MyLearning from "../../components/learning/MyLearning";

export const metadata: Metadata = {
  title: "My Learning | Edgely",
};

export default function MyLearningPage() {
  return (
    <RequireAuth>
      <MyLearning />
    </RequireAuth>
  );
}
