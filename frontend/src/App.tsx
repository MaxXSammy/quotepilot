import { Navigate, Route, Routes } from "react-router";
import { useSession } from "./api/queries";
import { Layout } from "./components/Layout";
import { ErrorState, Loading } from "./components/states";
import { LoginPage } from "./pages/LoginPage";
import { PlaceholderPage } from "./pages/PlaceholderPage";
import { UsersPage } from "./pages/UsersPage";
import { VIEWS } from "./views";

export function App() {
  const session = useSession();

  if (session.isPending) {
    return (
      <main className="mx-auto max-w-md p-16">
        <Loading />
      </main>
    );
  }
  if (session.isError) {
    return (
      <main className="mx-auto max-w-md p-16">
        <ErrorState message={session.error.message} onRetry={() => void session.refetch()} />
      </main>
    );
  }
  if (!session.data) return <LoginPage />;

  // Hiding routes is only convenience: the backend enforces every permission.
  const isAdmin = session.data.user.roles.includes("admin");
  return (
    <Routes>
      <Route element={<Layout session={session.data} />}>
        {VIEWS.map((view) => (
          <Route
            key={view.path}
            path={view.path}
            element={<PlaceholderPage title={view.title} stage={view.stage} />}
          />
        ))}
        {isAdmin && <Route path="/benutzer" element={<UsersPage />} />}
        <Route path="*" element={<Navigate to="/" replace />} />
      </Route>
    </Routes>
  );
}
