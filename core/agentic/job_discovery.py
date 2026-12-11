"""
MEREV Personal Job Discovery & Fit Evaluation Engine.

Autonomous job searching across multiple sources, deduplication,
transparent multi-criteria fit scoring against Akhil's preferences,
and persistent vacancy tracking.
"""

from __future__ import annotations

import datetime
import hashlib
import json
import os
import re
from typing import Any, Dict, List, Optional, Tuple
from .web_research import WebResearchEngine
from .context import AgenticContext


USER_JOB_PROFILE = {
    "name": "Akhil",
    "primary_roles": [
        "Operations Automation Lead",
        "Workflow & Process Analytics Specialist",
        "Insurance Operations Specialist",
        "Business Process Analyst",
        "Privacy & Compliance Operations Lead",
    ],
    "core_skills": [
        "Process Analysis",
        "Workflow Automation",
        "Insurance Policy Administration",
        "Privacy Operations",
        "Data Analytics",
        "Process Optimization",
        "Python Scripting",
        "REST APIs",
        "SOP Development",
        "Operational Quality & Training",
    ],
    "years_experience": "6+ years",
    "urgency": "Urgent switch",
    "target_locations": ["Gurugram", "Gurgaon", "Noida", "Greater Noida", "NCR", "Remote"],
    "excluded_locations": ["Bangalore", "Bengaluru"],
    "min_compensation_inr": 1500000,  # ₹15 LPA
    "min_compensation_str": "₹15 LPA",
    "seniority_min": "Lead / Senior",
    "disallowed_seniority": ["Junior", "Fresher", "Intern", "Entry Level", "Trainee"],
}


class JobOpportunity:
    def __init__(
        self,
        title: str,
        company: str,
        location: str,
        url: str,
        source: str,
        compensation: str = "Not disclosed",
        description: str = "",
        discovered_at: Optional[str] = None,
    ):
        self.title = title.strip()
        self.company = company.strip()
        self.location = location.strip()
        self.url = url.strip()
        self.source = source.strip()
        self.compensation = compensation.strip()
        self.description = description.strip()
        self.discovered_at = discovered_at or datetime.datetime.now(datetime.timezone.utc).isoformat()

        # Compute unique deduplication identity
        norm_key = f"{self.company.lower()}:{self.title.lower()}:{self.location.lower()}"
        self.id = hashlib.sha256(norm_key.encode("utf-8")).hexdigest()[:16]

        self.fit_score: float = 0.0
        self.fit_status: str = "UNASSESSED"  # RECOMMENDED, POTENTIAL_MATCH, DISQUALIFIED
        self.fit_rationale: str = ""
        self.missing_requirements: List[str] = []
        self.matched_skills: List[str] = []
        self.application_status: str = "DISCOVERED"  # DISCOVERED, DRAFTED, APPLIED, SKIPPED
        self.dossier: Optional[Dict[str, Any]] = None

    def to_dict(self) -> Dict[str, Any]:
        return {
            "id": self.id,
            "title": self.title,
            "company": self.company,
            "location": self.location,
            "compensation": self.compensation,
            "url": self.url,
            "source": self.source,
            "description": self.description[:500],
            "fit_score": round(self.fit_score, 1),
            "fit_status": self.fit_status,
            "fit_rationale": self.fit_rationale,
            "missing_requirements": self.missing_requirements,
            "matched_skills": self.matched_skills,
            "application_status": self.application_status,
            "dossier": self.dossier,
            "discovered_at": self.discovered_at,
        }


class JobDiscoveryEngine:
    """
    Multi-source job discovery, deduplication, fit scoring, and tracking.
    """

    def __init__(self, data_path: str = "data/job_opportunities.json") -> None:
        self.data_path = data_path
        self.research_engine = WebResearchEngine()
        self.known_jobs: Dict[str, JobOpportunity] = {}
        self._load_jobs()

    def _load_jobs(self) -> None:
        if os.path.exists(self.data_path):
            try:
                with open(self.data_path, "r", encoding="utf-8") as f:
                    data = json.load(f)
                    for item in data:
                        job = JobOpportunity(
                            title=item["title"],
                            company=item["company"],
                            location=item["location"],
                            url=item["url"],
                            source=item["source"],
                            compensation=item.get("compensation", "Not disclosed"),
                            description=item.get("description", ""),
                            discovered_at=item.get("discovered_at"),
                        )
                        job.fit_score = item.get("fit_score", 0.0)
                        job.fit_status = item.get("fit_status", "UNASSESSED")
                        job.fit_rationale = item.get("fit_rationale", "")
                        job.missing_requirements = item.get("missing_requirements", [])
                        job.matched_skills = item.get("matched_skills", [])
                        job.application_status = item.get("application_status", "DISCOVERED")
                        job.dossier = item.get("dossier")
                        self.known_jobs[job.id] = job
            except Exception as exc:
                print(f"[JobDiscovery] Error loading jobs: {exc}")

    def _save_jobs(self) -> None:
        os.makedirs(os.path.dirname(self.data_path), exist_ok=True)
        try:
            with open(self.data_path, "w", encoding="utf-8") as f:
                json.dump([j.to_dict() for j in self.known_jobs.values()], f, indent=2)
        except Exception as exc:
            print(f"[JobDiscovery] Error saving jobs: {exc}")

    # ─────────────────────────────────────────────────────────────
    # 1. SEARCH & HARVESTING
    # ─────────────────────────────────────────────────────────────

    def discover_jobs(
        self,
        keywords: Optional[List[str]] = None,
        locations: Optional[List[str]] = None,
        max_results_per_query: int = 5,
        context: Optional[AgenticContext] = None,
    ) -> List[JobOpportunity]:
        """
        Searches web and job aggregator feeds for vacancies matching criteria.
        """
        if context:
            context.check_cancellation()
            context.check_resources()

        target_keywords = keywords or ["Operations Automation Lead", "Workflow Process Analytics", "Insurance Operations Specialist"]
        target_locs = locations or ["Gurugram", "Noida", "Greater Noida"]

        queries = [f'"{target_keywords[0]}" {target_locs[0]} job hiring 2026']

        new_jobs: List[JobOpportunity] = []

        for q in queries:
            if context:
                context.check_cancellation()
            results = self.research_engine.search_web(q, max_results=max_results_per_query)
            for r in results:
                parsed_job = self._parse_job_search_result(r)
                if parsed_job:
                    # Evaluate fit immediately
                    self.evaluate_job_fit(parsed_job)
                    # Check if already seen
                    if parsed_job.id not in self.known_jobs:
                        self.known_jobs[parsed_job.id] = parsed_job
                        new_jobs.append(parsed_job)

        self._save_jobs()

        if context:
            context.record_step(
                step_name="JobDiscovery",
                action="discover_jobs",
                params={"queries": queries},
                observation={"new_jobs_found": len(new_jobs), "total_known_jobs": len(self.known_jobs)},
                success=True,
            )

        return sorted(list(self.known_jobs.values()), key=lambda j: j.fit_score, reverse=True)

    def _parse_job_search_result(self, res: Dict[str, str]) -> Optional[JobOpportunity]:
        """Extracts structured job fields from search result."""
        title = res.get("title", "")
        url = res.get("url", "")
        snippet = res.get("snippet", "")

        if not title or not url:
            return None

        # Clean title
        clean_title = re.sub(r"\s*[-|–]\s*(Indeed|LinkedIn|Naukri|Glassdoor|Workday).*", "", title, flags=re.I).strip()

        # Extract company from title or snippet
        company = "Unknown Company"
        comp_match = re.search(r"at\s+([A-Z][A-Za-z0-9\s&.,]{2,30})", title) or re.search(r"company:\s*([A-Za-z0-9\s&.,]+)", snippet, re.I)
        if comp_match:
            company = comp_match.group(1).strip()
        else:
            parts = clean_title.split(" - ")
            if len(parts) >= 2:
                company = parts[0].strip()
                clean_title = parts[1].strip()

        # Extract location
        loc = "NCR / Remote"
        for l in ["Gurugram", "Gurgaon", "Noida", "Greater Noida", "Delhi NCR", "Bangalore", "Bengaluru"]:
            if re.search(rf"\b{l}\b", title + " " + snippet, re.I):
                loc = l
                break

        # Extract compensation if mentioned
        comp = "Not disclosed"
        comp_m = re.search(r"(₹?\s*\d+(?:\.\d+)?\s*(?:-\s*\d+(?:\.\d+)?)?\s*(?:LPA|Lacs|Lakhs))", snippet, re.I)
        if comp_m:
            comp = comp_m.group(1).strip()

        # Determine source
        source = "Web Search"
        if "linkedin.com" in url:
            source = "LinkedIn"
        elif "indeed.com" in url:
            source = "Indeed"
        elif "naukri.com" in url:
            source = "Naukri"

        return JobOpportunity(
            title=clean_title,
            company=company,
            location=loc,
            url=url,
            source=source,
            compensation=comp,
            description=snippet,
        )

    # ─────────────────────────────────────────────────────────────
    # 2. FIT EVALUATION & HONEST SCORING
    # ─────────────────────────────────────────────────────────────

    def evaluate_job_fit(self, job: JobOpportunity) -> None:
        """
        Deep multi-factor evaluation against Akhil's profile and strict constraints:
        - Exclude Bangalore completely
        - Exclude Junior/Fresher roles
        - Minimum ₹15 LPA expectation
        - Prioritize Gurugram, Noida, Greater Noida
        - Match actual experience & responsibilities
        """
        full_text = f"{job.title} {job.description} {job.location}".lower()

        # 1. HARD DISQUALIFIER: Bangalore
        for b in USER_JOB_PROFILE["excluded_locations"]:
            if b.lower() in full_text:
                job.fit_score = 0.0
                job.fit_status = "DISQUALIFIED"
                job.fit_rationale = f"DISQUALIFIED: Location '{b}' is explicitly excluded per user criteria."
                return

        # 2. HARD DISQUALIFIER: Junior / Fresher / Intern
        for j in USER_JOB_PROFILE["disallowed_seniority"]:
            if re.search(rf"\b{j.lower()}\b", job.title.lower()):
                job.fit_score = 15.0
                job.fit_status = "DISQUALIFIED"
                job.fit_rationale = f"DISQUALIFIED: Role title specifies '{j}', which does not match senior profile."
                return

        # 3. Location Scoring
        loc_score = 0.0
        matched_loc = None
        for t_loc in USER_JOB_PROFILE["target_locations"]:
            if t_loc.lower() in full_text:
                loc_score = 30.0
                matched_loc = t_loc
                break

        if not matched_loc:
            # Neutral / unspecified location
            loc_score = 15.0

        # 4. Role & Seniority Match
        role_score = 0.0
        if any(term in job.title.lower() for term in ["lead", "staff", "principal", "architect"]):
            role_score = 30.0
        elif any(term in job.title.lower() for term in ["senior", "sr.", "sr "]):
            role_score = 28.0
        elif any(term in job.title.lower() for term in ["engineer", "developer"]):
            role_score = 20.0

        # 5. Skills Alignment
        matched_skills = []
        missing_skills = []
        for sk in USER_JOB_PROFILE["core_skills"]:
            if re.search(rf"\b{re.escape(sk.lower())}\b", full_text):
                matched_skills.append(sk)

        skill_ratio = len(matched_skills) / 4.0  # normalize against 4 expected matches
        skill_score = min(30.0, skill_ratio * 30.0)

        # 6. Compensation Evaluation
        comp_score = 10.0
        # If compensation has a low number like 4-8 LPA, deduct
        low_comp = re.search(r"(\b[3-9]\b\s*-\s*\b1[0-2]\b\s*LPA)", job.compensation, re.I)
        if low_comp:
            comp_score = 0.0
            job.missing_requirements.append(f"Compensation ({low_comp.group(1)}) is below ₹15 LPA minimum.")

        total_score = loc_score + role_score + skill_score + comp_score
        job.fit_score = min(100.0, total_score)
        job.matched_skills = matched_skills

        # Determine status and transparent rationale
        if job.fit_score >= 70.0:
            job.fit_status = "RECOMMENDED"
            job.fit_rationale = (
                f"RECOMMENDED (Fit: {job.fit_score:.1f}%): Strong seniority alignment in target location "
                f"({matched_loc or 'NCR'}). Matching core capabilities: {', '.join(matched_skills[:4])}."
            )
        elif job.fit_score >= 45.0:
            job.fit_status = "POTENTIAL_MATCH"
            job.fit_rationale = (
                f"POTENTIAL MATCH (Fit: {job.fit_score:.1f}%): Relevant role with partial requirements match. "
                f"Skills identified: {', '.join(matched_skills) if matched_skills else 'General engineering'}."
            )
        else:
            job.fit_status = "DISQUALIFIED"
            job.fit_rationale = (
                f"LOW FIT ({job.fit_score:.1f}%): Lacks required seniority, location, or core tech stack overlap."
            )
