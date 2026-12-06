"""Generate evaluation candidates for the labelled evaluation set (P26).

Produces >= 36 (idea, profile) pairs covering all verdict categories.
Writes eval/labelled/candidates.jsonl.
"""

from __future__ import annotations

import hashlib
import json
import sys
from pathlib import Path
from typing import Any

REPO_ROOT = Path(__file__).resolve().parents[2]
CANDIDATES_PATH = REPO_ROOT / "eval" / "labelled" / "candidates.jsonl"

PROFILES = [
    {
        "name": "solo_student_20h",
        "skills": ["python", "javascript"],
        "hours_per_week": 20,
        "weeks_available": 12,
        "team_size": 1,
        "compute": "laptop",
        "goal": "course_project",
        "interests": ["web", "ai"],
    },
    {
        "name": "startup_duo_40h",
        "skills": ["python", "react", "aws", "ml"],
        "hours_per_week": 40,
        "weeks_available": 26,
        "team_size": 2,
        "compute": "paid",
        "goal": "startup",
        "interests": ["saas", "fintech"],
    },
    {
        "name": "portfolio_builder_15h",
        "skills": ["typescript", "node"],
        "hours_per_week": 15,
        "weeks_available": 8,
        "team_size": 1,
        "compute": "laptop",
        "goal": "portfolio",
        "interests": ["devtools", "productivity"],
    },
    {
        "name": "team_learning_30h",
        "skills": ["python", "data-science", "sql"],
        "hours_per_week": 30,
        "weeks_available": 16,
        "team_size": 3,
        "compute": "free_gpu",
        "goal": "course_project",
        "interests": ["healthcare", "nlp"],
    },
]

CANDIDATES_TEMPLATES: list[dict[str, Any]] = [
    # GO candidates — strong gap, rising niche, ample hours
    {"title": "AI-powered code review assistant for small teams", "idea_text": "A lightweight code review tool that uses local LLMs to automatically detect bugs, security issues, and style violations in pull requests. Targets small dev teams (2-10 people) who cannot afford enterprise tools. Integrates with GitHub and GitLab. Evidence shows strong demand from indie developers and growing frustration with existing expensive solutions.", "profile": "startup_duo_40h", "intended_category": "GO"},
    {"title": "Open-source home energy monitor dashboard", "idea_text": "A self-hosted dashboard that connects to smart meters and solar inverters via open APIs to track real-time energy usage, cost, and carbon footprint. Rising energy costs and growing home solar adoption create strong demand. Multiple HN threads show users building ad-hoc solutions.", "profile": "startup_duo_40h", "intended_category": "GO"},
    {"title": "Developer changelog generator from git history", "idea_text": "Automated tool that generates human-readable changelogs from conventional commits, PR descriptions, and issue links. Integrates into CI/CD. Existing tools like standard-version are unmaintained. Strong GitHub star counts and forum requests for better alternatives.", "profile": "startup_duo_40h", "intended_category": "GO"},
    {"title": "Local-first personal knowledge graph", "idea_text": "A privacy-focused note-taking app that builds a knowledge graph from markdown files, connecting concepts automatically using local embeddings. The tool works offline and syncs via git. Growing community of Obsidian/Logseq users seeking better linking.", "profile": "portfolio_builder_15h", "intended_category": "GO"},
    {"title": "Automated accessibility checker for React apps", "idea_text": "A Vite plugin that runs WCAG checks during development and blocks builds with critical accessibility violations. Existing tools only audit after deployment. Dev.to posts and GitHub issues show demand for shift-left accessibility testing.", "profile": "startup_duo_40h", "intended_category": "GO"},
    {"title": "Smart study planner using spaced repetition", "idea_text": "A web app that creates personalized study schedules using spaced repetition algorithms, adapting to student performance. Targets university students preparing for exams. Multiple studies confirm effectiveness of spaced repetition.", "profile": "team_learning_30h", "intended_category": "GO"},

    # NO-GO via duplicate — crowded niche clones
    {"title": "Yet another todo app with AI prioritization", "idea_text": "A task management app that uses AI to automatically prioritize tasks based on deadlines, importance, and user behavior. Similar to Todoist AI, Things 3, TickTick smart lists, Notion AI tasks, and dozens of others.", "profile": "solo_student_20h", "intended_category": "NO-GO"},
    {"title": "ChatGPT wrapper for customer support", "idea_text": "A customer support chatbot powered by GPT that answers FAQs from a knowledge base. Directly competes with Intercom Fin, Zendesk AI, Freshdesk Freddy, Ada, and 50+ other products already in market.", "profile": "portfolio_builder_15h", "intended_category": "NO-GO"},
    {"title": "AI image generator for social media posts", "idea_text": "A tool that generates custom social media images from text prompts using diffusion models. Market dominated by Canva AI, Adobe Firefly, Midjourney, DALL-E, and many established players.", "profile": "solo_student_20h", "intended_category": "NO-GO"},
    {"title": "Generic note-taking app with markdown support", "idea_text": "A minimal markdown note-taking application with folders and tags. The market has Obsidian, Notion, Bear, Typora, Joplin, Notable, and dozens more. No clear differentiator.", "profile": "portfolio_builder_15h", "intended_category": "NO-GO"},
    {"title": "URL shortener with analytics", "idea_text": "A link shortening service with click tracking and analytics dashboard. Bit.ly, TinyURL, Rebrandly, Short.io, and many others already provide this exact functionality with established user bases.", "profile": "solo_student_20h", "intended_category": "NO-GO"},
    {"title": "Weather dashboard aggregator", "idea_text": "An app that aggregates weather data from multiple APIs and shows forecasts. OpenWeatherMap, Weather.com, Apple Weather, and many apps already do this well.", "profile": "portfolio_builder_15h", "intended_category": "NO-GO"},

    # NO-GO via feasibility — too big for the profile
    {"title": "Full EHR system for rural clinics", "idea_text": "A complete electronic health records system with patient scheduling, billing, insurance claims, e-prescriptions, and HIPAA-compliant data storage for small rural clinics. Requires FDA compliance, HL7 FHIR integration, and security audits.", "profile": "solo_student_20h", "intended_category": "NO-GO"},
    {"title": "Real-time multiplayer game engine", "idea_text": "A from-scratch game engine supporting real-time multiplayer with physics, networking, rendering, and an asset pipeline. Needs custom networking protocol, server infrastructure, and client-side prediction. Estimated 2000+ hours of work.", "profile": "solo_student_20h", "intended_category": "NO-GO"},
    {"title": "Autonomous drone delivery platform", "idea_text": "End-to-end drone delivery management system including flight path planning, airspace compliance, real-time tracking, and fleet management. Requires FAA Part 107 waivers and hardware integration.", "profile": "solo_student_20h", "intended_category": "NO-GO"},
    {"title": "Enterprise CRM with Salesforce feature parity", "idea_text": "A full-featured CRM system that matches Salesforce functionality: contact management, pipeline tracking, email integration, reporting, workflows, and API. Estimated thousands of hours of development.", "profile": "portfolio_builder_15h", "intended_category": "NO-GO"},
    {"title": "Self-driving car simulation platform", "idea_text": "A simulation environment for testing autonomous vehicle algorithms with realistic physics, sensor models, traffic scenarios, and weather effects. Competing with Waymo and NVIDIA simulation tools.", "profile": "solo_student_20h", "intended_category": "NO-GO"},
    {"title": "Complete operating system kernel", "idea_text": "Build a POSIX-compliant operating system kernel with process management, virtual memory, file system, networking stack, and device drivers from scratch.", "profile": "solo_student_20h", "intended_category": "NO-GO"},

    # INSUFFICIENT_EVIDENCE — thin niche, not enough public data
    {"title": "Blockchain-based pet pedigree verification", "idea_text": "A decentralized system for verifying pet breeding records using blockchain. The idea targets pet breeders and kennel clubs but there is very little public data about demand for this specific solution.", "profile": "solo_student_20h", "intended_category": "INSUFFICIENT_EVIDENCE"},
    {"title": "AR app for identifying rare mushrooms", "idea_text": "An augmented reality application that identifies rare mushroom species in real-time using the phone camera. Very niche application with limited public discussion or market evidence.", "profile": "portfolio_builder_15h", "intended_category": "INSUFFICIENT_EVIDENCE"},
    {"title": "Smart compost bin IoT monitor", "idea_text": "An IoT device that monitors compost temperature, moisture, and decomposition rate with a companion app. Extremely niche market with almost no public data on user demand.", "profile": "solo_student_20h", "intended_category": "INSUFFICIENT_EVIDENCE"},
    {"title": "AI judge for poetry competitions", "idea_text": "An AI system that scores and ranks poetry submissions for literary competitions. Very little evidence of demand or technical feasibility for subjective creative evaluation.", "profile": "team_learning_30h", "intended_category": "INSUFFICIENT_EVIDENCE"},
    {"title": "Haptic feedback system for online cooking classes", "idea_text": "A glove device that provides haptic feedback during virtual cooking lessons to simulate knife techniques. No existing market data or comparable products found.", "profile": "startup_duo_40h", "intended_category": "INSUFFICIENT_EVIDENCE"},
    {"title": "Smell digitization for e-commerce", "idea_text": "A device and platform that captures and transmits scent information for online perfume shopping. The technology is in early research stages with no consumer products.", "profile": "startup_duo_40h", "intended_category": "INSUFFICIENT_EVIDENCE"},

    # PIVOT — middling ideas with potential
    {"title": "Local business review aggregator", "idea_text": "A platform that aggregates reviews from Google, Yelp, and Facebook for local businesses into one dashboard. Some demand exists but differentiation is unclear and APIs are restrictive.", "profile": "portfolio_builder_15h", "intended_category": "PIVOT"},
    {"title": "Markdown-based resume builder", "idea_text": "A tool that generates professional resumes from markdown files with multiple templates. Some GitHub projects exist but none are well-maintained. Moderate demand but feasibility concerns about template variety.", "profile": "solo_student_20h", "intended_category": "PIVOT"},
    {"title": "Podcast transcript search engine", "idea_text": "A search engine that indexes podcast transcripts and lets users find specific topics across episodes. Some demand shown on HN but competing with Spotify and Apple's built-in features.", "profile": "team_learning_30h", "intended_category": "PIVOT"},
    {"title": "Personal carbon footprint tracker", "idea_text": "An app that estimates personal carbon emissions from travel, food, and purchases. Growing environmental awareness but competing with established apps. Data quality concerns.", "profile": "solo_student_20h", "intended_category": "PIVOT"},
    {"title": "Open-source Figma plugin marketplace", "idea_text": "A community marketplace for free Figma plugins with reviews, categories, and version management. Some demand from designers but Figma has its own plugin system.", "profile": "portfolio_builder_15h", "intended_category": "PIVOT"},
    {"title": "AI meeting notes summarizer", "idea_text": "A tool that joins video calls, records, and generates structured meeting notes with action items. Strong demand but heavy competition from Otter.ai, Fireflies, Grain. Could pivot to a specific niche.", "profile": "startup_duo_40h", "intended_category": "PIVOT"},

    # NO-GO via risk — legal/privacy/ToS blockers
    {"title": "Automated social media scraper for lead generation", "idea_text": "A tool that scrapes LinkedIn, Twitter, and Facebook profiles to extract contact information for sales teams. Clear ToS violations on all major platforms, potential GDPR and CCPA liability.", "profile": "startup_duo_40h", "intended_category": "NO-GO"},
    {"title": "Face recognition attendance system for schools", "idea_text": "Biometric attendance tracking using facial recognition cameras in classrooms. Significant privacy concerns for minors, banned in several jurisdictions, potential COPPA violations.", "profile": "team_learning_30h", "intended_category": "NO-GO"},
    {"title": "AI-generated fake review detector and generator", "idea_text": "A dual-purpose tool that both detects and generates realistic fake product reviews. The generation capability clearly violates FTC guidelines and platform ToS.", "profile": "solo_student_20h", "intended_category": "NO-GO"},
    {"title": "Crypto mixer with privacy features", "idea_text": "A cryptocurrency mixing service that obscures transaction origins for enhanced privacy. Regulatory crackdowns on mixers (Tornado Cash sanctions), potential money laundering facilitation concerns.", "profile": "startup_duo_40h", "intended_category": "NO-GO"},
    {"title": "Employee keystroke and screen monitoring tool", "idea_text": "Software that records employee keystrokes, screenshots, and application usage for productivity tracking. Major privacy law concerns in EU, potential violations of worker rights legislation.", "profile": "portfolio_builder_15h", "intended_category": "NO-GO"},
    {"title": "Medical diagnosis chatbot without regulatory approval", "idea_text": "A chatbot that provides medical diagnoses and treatment recommendations based on symptoms. Without FDA clearance or CE marking, this poses serious liability and regulatory risk.", "profile": "team_learning_30h", "intended_category": "NO-GO"},
]


def candidate_id(title: str) -> str:
    return "eval_" + hashlib.sha1(title.lower().strip().encode()).hexdigest()[:8]


def generate_candidates() -> list[dict[str, Any]]:
    candidates = []
    for tpl in CANDIDATES_TEMPLATES:
        profile_name = tpl["profile"]
        profile = next(p for p in PROFILES if p["name"] == profile_name)
        cid = candidate_id(tpl["title"])
        candidates.append({
            "id": cid,
            "title": tpl["title"],
            "idea_text": tpl["idea_text"],
            "profile": {k: v for k, v in profile.items() if k != "name"},
            "intended_category": tpl["intended_category"],
        })
    return candidates


def validate_candidates(candidates: list[dict[str, Any]]) -> dict[str, dict[str, int]]:
    by_category: dict[str, int] = {}
    by_profile: dict[str, int] = {}
    for c in candidates:
        cat = c["intended_category"]
        by_category[cat] = by_category.get(cat, 0) + 1
        p_name = next(
            p["name"] for p in PROFILES
            if p["hours_per_week"] == c["profile"]["hours_per_week"]
            and p["team_size"] == c["profile"]["team_size"]
            and p["goal"] == c["profile"]["goal"]
        )
        by_profile[p_name] = by_profile.get(p_name, 0) + 1
    return {"by_category": by_category, "by_profile": by_profile}


def main() -> None:
    candidates = generate_candidates()
    ids = [c["id"] for c in candidates]
    if len(ids) != len(set(ids)):
        print("ERROR: duplicate candidate IDs", file=sys.stderr)
        sys.exit(1)

    CANDIDATES_PATH.parent.mkdir(parents=True, exist_ok=True)
    with CANDIDATES_PATH.open("w") as f:
        for c in candidates:
            f.write(json.dumps(c, ensure_ascii=False) + "\n")

    stats = validate_candidates(candidates)
    print(f"Generated {len(candidates)} candidates -> {CANDIDATES_PATH}")
    print(f"By category: {json.dumps(stats['by_category'], indent=2)}")
    print(f"By profile:  {json.dumps(stats['by_profile'], indent=2)}")

    if len(candidates) < 36:
        print(f"WARNING: only {len(candidates)} candidates, need >= 36", file=sys.stderr)
        sys.exit(1)


if __name__ == "__main__":
    main()
