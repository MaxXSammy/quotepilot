import { Navigate, Route, Routes } from "react-router";
import { useSession } from "./api/queries";
import { Layout } from "./components/Layout";
import { ErrorState, Loading } from "./components/states";
import { ComparisonPage } from "./pages/ComparisonPage";
import { LoginPage } from "./pages/LoginPage";
import { OverviewPage } from "./pages/OverviewPage";
import { PlaceholderPage } from "./pages/PlaceholderPage";
import { ReviewPage } from "./pages/ReviewPage";
import { TenderPage } from "./pages/TenderPage";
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
        <Route path="/" element={<OverviewPage session={session.data} />} />
        <Route path="/ausschreibung" element={<TenderPage session={session.data} />} />
        <Route path="/pruefen" element={<ReviewPage session={session.data} />} />
        <Route path="/vergleich" element={<ComparisonPage session={session.data} />} />
        {VIEWS.filter((view) => view.stage > 3).map((view) => (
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
