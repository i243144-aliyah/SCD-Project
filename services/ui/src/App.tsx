import { isAuthenticated, setToken } from "./api";
import { matchRoute, useNavigate, useRoute } from "./router";
import ComparePage from "./pages/ComparePage";
import DiscoverPage from "./pages/DiscoverPage";
import HistoryPage from "./pages/HistoryPage";
import IdeaPage from "./pages/IdeaPage";
import LoginPage from "./pages/LoginPage";
import ProfilePage from "./pages/ProfilePage";
import RunPage from "./pages/RunPage";
import ValidatePage from "./pages/ValidatePage";

export default function App() {
  const route = useRoute();
  const nav = useNavigate();

  if (!isAuthenticated() && route !== "/") {
    nav("/");
    return null;
  }

  if (route === "/") return <LoginPage />;
  if (route === "/profile") return <ProfilePage />;
  if (route === "/discover") return <DiscoverPage />;
  if (route === "/validate") return <ValidatePage />;
  if (route === "/history") return <HistoryPage />;
  if (route === "/compare") return <ComparePage />;

  const ideaMatch = matchRoute(route, "/idea/:id");
  if (ideaMatch) return <IdeaPage ideaId={ideaMatch.id} />;

  const runMatch = matchRoute(route, "/run/:id");
  if (runMatch) return <RunPage runId={runMatch.id} />;

  return (
    <main className="page">
      <h1>Idea Validator</h1>
      <nav className="main-nav">
        <button type="button" onClick={() => nav("/validate")}>Validate</button>
        <button type="button" onClick={() => nav("/discover")}>Discover</button>
        <button type="button" onClick={() => nav("/profile")}>Profile</button>
        <button type="button" onClick={() => nav("/history")}>History</button>
        <button type="button" onClick={() => nav("/compare")}>Compare</button>
        <button type="button" className="btn-secondary" onClick={() => { setToken(""); nav("/"); }}>
          Sign out
        </button>
      </nav>
    </main>
  );
}
