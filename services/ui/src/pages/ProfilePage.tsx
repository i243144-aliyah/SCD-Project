/** Profile page — edit skills, hours, compute, goals; shows profile version. */

import { type FormEvent, useEffect, useState } from "react";
import { api } from "../api";
import NavBar from "../components/NavBar";
import type { Profile } from "../types";

const defaultProfile: Profile = {
  skills: [],
  hours_per_week: 10,
  weeks_available: 12,
  team_size: 1,
  compute: "laptop",
  goal: "portfolio",
  interests: [],
};

export default function ProfilePage() {
  const [profile, setProfile] = useState<Profile>(defaultProfile);
  const [skillInput, setSkillInput] = useState("");
  const [interestInput, setInterestInput] = useState("");
  const [saving, setSaving] = useState(false);
  const [message, setMessage] = useState("");

  useEffect(() => {
    api.get<Profile>("/profile").then(setProfile).catch(() => {});
  }, []);

  function addSkill() {
    const s = skillInput.trim().toLowerCase();
    if (s && !profile.skills.includes(s)) {
      setProfile({ ...profile, skills: [...profile.skills, s] });
    }
    setSkillInput("");
  }

  function removeSkill(s: string) {
    setProfile({ ...profile, skills: profile.skills.filter((x) => x !== s) });
  }

  function addInterest() {
    const i = interestInput.trim().toLowerCase();
    if (i && !profile.interests.includes(i)) {
      setProfile({ ...profile, interests: [...profile.interests, i] });
    }
    setInterestInput("");
  }

  async function save(e: FormEvent) {
    e.preventDefault();
    setSaving(true);
    setMessage("");
    try {
      const saved = await api.put<Profile>("/profile", profile);
      setProfile(saved);
      setMessage("Profile saved.");
    } catch {
      setMessage("Could not save profile.");
    } finally {
      setSaving(false);
    }
  }

  return (
    <main className="page">
      <NavBar />
      <h1>Profile</h1>
      {profile.profile_version != null && (
        <p className="profile-version">Profile version: <strong>{profile.profile_version}</strong></p>
      )}
      <form onSubmit={save}>
        <label htmlFor="skills">Skills</label>
        <div className="tag-input">
          <input id="skills" type="text" value={skillInput} onChange={(e) => setSkillInput(e.target.value)}
            onKeyDown={(e) => { if (e.key === "Enter") { e.preventDefault(); addSkill(); } }}
            placeholder="Add a skill and press Enter" />
          <div className="tags">
            {profile.skills.map((s) => (
              <span key={s} className="tag">{s} <button type="button" onClick={() => removeSkill(s)} aria-label={`Remove ${s}`}>×</button></span>
            ))}
          </div>
        </div>

        <label htmlFor="hours">Hours per week</label>
        <input id="hours" type="number" min={1} max={80} value={profile.hours_per_week}
          onChange={(e) => setProfile({ ...profile, hours_per_week: Number(e.target.value) })} />

        <label htmlFor="weeks">Weeks available</label>
        <input id="weeks" type="number" min={1} max={52} value={profile.weeks_available}
          onChange={(e) => setProfile({ ...profile, weeks_available: Number(e.target.value) })} />

        <label htmlFor="team-size">Team size</label>
        <input id="team-size" type="number" min={1} max={20} value={profile.team_size}
          onChange={(e) => setProfile({ ...profile, team_size: Number(e.target.value) })} />

        <label htmlFor="compute">Compute</label>
        <select id="compute" value={profile.compute}
          onChange={(e) => setProfile({ ...profile, compute: e.target.value })}>
          <option value="laptop">Laptop</option>
          <option value="desktop">Desktop</option>
          <option value="cloud_free">Cloud (free tier)</option>
          <option value="cloud_paid">Cloud (paid)</option>
        </select>

        <label htmlFor="goal">Goal</label>
        <select id="goal" value={profile.goal}
          onChange={(e) => setProfile({ ...profile, goal: e.target.value })}>
          <option value="portfolio">Portfolio</option>
          <option value="startup">Startup</option>
          <option value="course_project">Course project</option>
          <option value="learning">Learning</option>
          <option value="freelance">Freelance</option>
        </select>

        <label htmlFor="interests">Interests</label>
        <div className="tag-input">
          <input id="interests" type="text" value={interestInput} onChange={(e) => setInterestInput(e.target.value)}
            onKeyDown={(e) => { if (e.key === "Enter") { e.preventDefault(); addInterest(); } }}
            placeholder="Add an interest and press Enter" />
          <div className="tags">
            {profile.interests.map((i) => (
              <span key={i} className="tag">{i} <button type="button" onClick={() => setProfile({ ...profile, interests: profile.interests.filter((x) => x !== i) })} aria-label={`Remove ${i}`}>×</button></span>
            ))}
          </div>
        </div>

        <button type="submit" disabled={saving}>{saving ? "Saving..." : "Save profile"}</button>
        {message && <p role="status">{message}</p>}
      </form>
    </main>
  );
}
