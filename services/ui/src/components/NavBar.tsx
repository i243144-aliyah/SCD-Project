/** Shared navigation bar for authenticated pages. */

import { setToken } from "../api";
import { useNavigate } from "../router";

export default function NavBar() {
  const nav = useNavigate();

  return (
    <nav className="main-nav" aria-label="Main navigation">
      <button type="button" onClick={() => nav("/validate")}>Validate</button>
      <button type="button" onClick={() => nav("/discover")}>Discover</button>
      <button type="button" onClick={() => nav("/profile")}>Profile</button>
      <button type="button" onClick={() => nav("/history")}>History</button>
      <button type="button" onClick={() => nav("/compare")}>Compare</button>
      <button type="button" className="btn-secondary" onClick={() => { setToken(""); nav("/"); }}>
        Sign out
      </button>
    </nav>
  );
}
