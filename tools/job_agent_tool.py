"""
Nexora / MEREV — Personal Job Discovery & Application Tool.
Canonical capability required: network.

Discovers vacancies across sources, evaluates fit against Akhil's preferences
(Urgent, Gurugram/Noida, min ₹15 LPA, no Bangalore, senior only),
prepares tailored applications, and navigates workflows with human approval gates.
"""

# Canonical capability required by this provider.
required_capability = "network"

import json
from core.agentic.unified_service import UnifiedAgenticService
from core.agentic.context import ApprovalRequiredError

_service = UnifiedAgenticService.get_instance()


def run(input_data: str) -> str:
    if not input_data or not input_data.strip():
        return "[ERROR] No job command provided. Usage: find jobs, list jobs, draft application <id>, submit application <id>"

    raw = input_data.strip()

    # 1. Structured JSON invocation
    if raw.startswith("{") and raw.endswith("}"):
        try:
            payload = json.loads(raw)
            action = payload.get("action", "")
            if action in ("find_jobs", "search_jobs", "discover"):
                kws = payload.get("keywords")
                locs = payload.get("locations")
                jobs = _service.find_matching_jobs(kws, locs)
                return json.dumps({"jobs_count": len(jobs), "jobs": jobs[:10]}, indent=2)

            elif action in ("draft", "prepare_application"):
                jid = payload.get("job_id", "")
                return json.dumps(_service.prepare_job_application(jid), indent=2)

            elif action in ("get_application", "view_draft", "get_draft"):
                jid = payload.get("job_id", "")
                job = _service.job_discovery.known_jobs.get(jid)
                if not job or not job.dossier:
                    return json.dumps({"success": False, "error": f"No drafted application dossier for job {jid}"})
                return json.dumps({"success": True, "job_id": jid, "dossier": job.dossier}, indent=2)

            elif action in ("submit", "submit_application"):
                jid = payload.get("job_id", "")
                token = payload.get("approval_token")
                ctx = _service.create_context(objective=f"Submit application for job {jid}")
                try:
                    res = _service.submit_job_application(jid, approval_token=token, context=ctx)
                    return json.dumps(res, indent=2)
                except ApprovalRequiredError as are:
                    return f"[APPROVAL_REQUIRED] {are}"

            return f"[ERROR] Unknown action '{action}' in JSON payload"
        except Exception as exc:
            return f"[ERROR] JSON execution error: {exc}"

    cmd_lower = raw.lower()

    # 2. Natural language commands
    if any(cmd_lower.startswith(prefix) for prefix in ("find jobs", "search jobs", "discover jobs", "jobs", "find job", "search job", "list jobs", "show jobs", "get jobs")) or ("job" in cmd_lower and any(w in cmd_lower for w in ("find", "search", "list", "show", "openings", "vacancies"))):
        # Determine if custom keywords or locations mentioned
        kws = None
        locs = None
        if "noida" in cmd_lower and "gurugram" not in cmd_lower:
            locs = ["Noida", "Greater Noida"]
        elif "gurugram" in cmd_lower or "gurgaon" in cmd_lower:
            locs = ["Gurugram", "Gurgaon"]

        # Call discovery
        jobs = _service.find_matching_jobs(keywords=kws, locations=locs)
        recommended = [j for j in jobs if j["fit_status"] == "RECOMMENDED"]
        potential = [j for j in jobs if j["fit_status"] == "POTENTIAL_MATCH"]

        lines = [
            f"# Job Opportunities Discovered ({len(jobs)} total across sources)",
            f"**Criteria:** Gurugram / Noida | Min ₹15 LPA | Senior Roles | No Bangalore",
            "",
            f"### Top Recommended Matches ({len(recommended)}):",
        ]
        for j in recommended[:10]:
            lines.append(f"- **[{j['id']}] {j['title']}** at **{j['company']}** ({j['location']})")
            lines.append(f"  *Fit Score:* {j['fit_score']}% — {j['fit_rationale']}")
            lines.append(f"  *URL:* {j['url']}")
            lines.append("")

        if potential:
            lines.append(f"### Potential Matches ({len(potential)}):")
            for j in potential[:5]:
                lines.append(f"- [{j['id']}] {j['title']} at {j['company']} ({j['location']}) — Fit: {j['fit_score']}%")

        return "\n".join(lines)

    if cmd_lower.startswith("view draft ") or cmd_lower.startswith("get application "):
        jid = raw.split(" ", 2)[-1].strip()
        job = _service.job_discovery.known_jobs.get(jid)
        if not job or not job.dossier:
            return f"[ERROR] No drafted application dossier found for Job [{jid}]."
        app = job.dossier.get("tailored_application", {})
        return (
            f"Retrieved Persisted Application Dossier for Job [{jid}]:\n"
            f"Role: {app.get('target_title')} at {app.get('target_company')}\n"
            f"Applicant: {app.get('applicant_name')} (Expected: {app.get('expected_compensation')})\n"
            f"Drafted At: {job.dossier.get('drafted_at')}\n\n"
            f"Tailored Summary:\n{app.get('tailored_summary')}\n\n"
            f"Cover Statement:\n{app.get('cover_statement')}\n\n"
            f"Status: {job.application_status}"
        )

    if cmd_lower.startswith("draft application ") or cmd_lower.startswith("apply to "):
        jid = raw.split(" ", 2)[-1].strip()
        res = _service.prepare_job_application(jid)
        if not res.get("success"):
            return f"[ERROR] {res.get('error')}"
        app = res["tailored_application"]
        return (
            f"Application Draft Prepared for Job [{jid}]:\n"
            f"Role: {app['target_title']} at {app['target_company']}\n"
            f"Applicant: {app['applicant_name']} (Expected: {app['expected_compensation']})\n\n"
            f"Tailored Summary:\n{app['tailored_summary']}\n\n"
            f"Cover Statement:\n{app['cover_statement']}\n\n"
            f"To submit, approve with: submit application {jid} [token]"
        )

    if cmd_lower.startswith("submit application "):
        parts = raw.split(" ")
        jid = parts[2].strip()
        token = parts[3].strip() if len(parts) > 3 else None
        ctx = _service.create_context(objective=f"Submit application for {jid}")
        try:
            res = _service.submit_job_application(jid, approval_token=token, context=ctx)
            return f"Application Successfully Submitted!\nReceipt: {res['confirmation_receipt']}\nCompany: {res['company']}"
        except ApprovalRequiredError as are:
            return f"[APPROVAL_REQUIRED] {are}"

    return (
        "Job Agent commands available:\n"
        "- find jobs (searches Gurugram/Noida, evaluates fit, filters Bangalore/junior roles)\n"
        "- draft application <job_id> (prepares truthful tailored application)\n"
        "- submit application <job_id> <approval_token> (submits under human authorization)\n"
    )
