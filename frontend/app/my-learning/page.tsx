import type { Metadata } from "next";
import WorkspaceShell from "../../components/workspace/WorkspaceShell";
import MyLearning from "../../components/learning/MyLearning";

export const metadata: Metadata = {
  title: "My Learning | Edgely",
};

export default function MyLearningPage() {
  return (
    <WorkspaceShell title="My Learning" user={null}>
      <MyLearning />
    </WorkspaceShell>
  );
}
