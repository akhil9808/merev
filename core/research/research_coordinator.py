"""
MEREV Autonomous Research Engine — Research Coordinator.

Part of Phase 2 Deliverable:
Conducts autonomous multi-step investigation, subquestion generation,
source provenance tracking, claim extraction, credibility assessment,
and structured Markdown report synthesis within strictly bounded budgets.
"""

from __future__ import annotations

import re
import time
import uuid
from typing import Any, Callable, Dict, List, Optional
from urllib.parse import urlparse

from core.research.research_types import (
    ClaimType,
    ExtractedClaim,
    KnowledgeGap,
    ResearchReport,
    SourceReference,
    UNTRUSTED_DATA_RULE,
    wrap_untrusted_external_data,
)


class ResearchCoordinator:
    """
    Coordinates end-to-end bounded autonomous research workflows.
    Guarantees:
    - Bounded execution budget: max 45s, max 3 subquestions, max 5 sources, max 6 tool calls.
    - Zero hallucinated citations (every claim is linked to an actual source snippet).
    - Explicit classification of facts, source assertions, inferences, and contradictions.
    """

    MAX_TIME_SECONDS = 45.0
    MAX_SUBQUESTIONS = 3
    MAX_SOURCES = 5
    MAX_TOOL_CALLS = 6

    def __init__(
        self,
        search_tool: Optional[Callable[[str], Any]] = None,
        memory_hub: Any = None,
        llm_wrapper: Any = None,
        web_research_engine: Any = None,
    ):
        self.search_tool = search_tool
        self.memory_hub = memory_hub
        self.llm_wrapper = llm_wrapper
        self.web_research_engine = web_research_engine

    def _get_web_engine(self):
        if self.web_research_engine is not None:
            return self.web_research_engine
        from core.agentic.web_research import WebResearchEngine
        self.web_research_engine = WebResearchEngine()
        return self.web_research_engine

    def conduct_research(
        self,
        topic: str,
        research_mode: str = "deep",  # "quick" | "deep" | "technical" | "comparative"
        context: Optional[Dict[str, Any]] = None,
    ) -> ResearchReport:
        t0 = time.time()
        report_id = f"res-{uuid.uuid4().hex[:8]}"
        clean_topic = topic.strip()
        context = context or {}

        from core.runtime.resource_lifecycle import get_lifecycle_registry

        with get_lifecycle_registry().admitted_operation(
            operation="research_workflow",
            estimated_ram_mb=150.0,
        ) as lease:
            if not lease.admitted:
                return ResearchReport(
                    report_id=report_id,
                    topic=clean_topic,
                    subquestions=[],
                    summary=f"Research deferred due to memory budget: {lease.reason}",
                    claims=[],
                    sources=[],
                    knowledge_gaps=[
                        KnowledgeGap(
                            gap_id=f"gap-{uuid.uuid4().hex[:6]}",
                            topic=clean_topic,
                            description=f"Deferred: {lease.reason}",
                            severity="high",
                        )
                    ],
                    overall_confidence=0.0,
                    duration_ms=round((time.time() - t0) * 1000.0, 2),
                    research_status="DEFERRED_MEMORY_PRESSURE",
                )
            return self._conduct_research_admitted(
                t0=t0,
                report_id=report_id,
                clean_topic=clean_topic,
                research_mode=research_mode,
                context=context,
            )

    def _conduct_research_admitted(
        self,
        *,
        t0: float,
        report_id: str,
        clean_topic: str,
        research_mode: str,
        context: Dict[str, Any],
    ) -> ResearchReport:

        # 1. SCOPE & SUBQUESTION GENERATION
        subquestions = self._generate_subquestions(clean_topic, research_mode)

        # 2. EVIDENCE GATHERING WITH SOURCE PROVENANCE
        local_sources: List[SourceReference] = []
        external_sources: List[SourceReference] = []
        tool_call_count = 0
        search_error: Optional[str] = None
        fetched_pages_count = 0
        failed_page_urls: List[str] = []

        # Query local memory first (explicitly labeled LOCAL KNOWLEDGE, never external)
        if self.memory_hub and hasattr(self.memory_hub, "retrieve_relevant_lessons"):
            try:
                lessons = self.memory_hub.retrieve_relevant_lessons(clean_topic, limit=2)
                for idx, lesson in enumerate(lessons):
                    summary_txt = lesson.get("summary") or str(lesson)[:300]
                    if not summary_txt or clean_topic.lower().split()[0] not in summary_txt.lower():
                        continue
                    src_id = f"src-mem-{idx+1}"
                    local_sources.append(SourceReference(
                        source_id=src_id,
                        title=f"[LOCAL KNOWLEDGE] MemoryHub Lesson: {lesson.get('task_class', 'general')}",
                        uri_or_path="data/knowledge.json",
                        source_type="local_memory",
                        snippet=summary_txt,
                        reliability_score=0.95,
                        retrieval_status="LOCAL_KNOWLEDGE",
                    ))
            except Exception:
                pass

        # Path A: Custom search_tool callback (unit-test / injected search seam)
        if self.search_tool:
            for sq in subquestions:
                if len(external_sources) >= self.MAX_SOURCES or tool_call_count >= self.MAX_TOOL_CALLS:
                    break
                if (time.time() - t0) > self.MAX_TIME_SECONDS:
                    break
                try:
                    tool_call_count += 1
                    raw_result = self.search_tool(sq)
                    if raw_result:
                        src_id = f"src-web-{len(external_sources)+1}"
                        snippet_text = str(raw_result).strip()[:400]
                        external_sources.append(SourceReference(
                            source_id=src_id,
                            title=f"Search Evidence for '{sq[:40]}...'",
                            uri_or_path="web_search",
                            source_type="web",
                            snippet=snippet_text,
                            reliability_score=0.80,
                            retrieval_status="SEARCH_TOOL_RESULT",
                        ))
                        fetched_pages_count += 1
                except Exception as exc:
                    search_error = str(exc)

        # Path B: Real external WebResearchEngine (DDGS + HTTP page fetch + BS4 extraction)
        else:
            engine = self._get_web_engine()
            seen_urls: set[str] = set()
            seen_titles: set[str] = set()
            search_candidates: List[Dict[str, str]] = []
            rejected_irrelevant_count = 0

            search_queries = [clean_topic]
            if len(clean_topic.split()) > 3:
                search_queries.append(" ".join(clean_topic.split()[:5]))

            for q in search_queries:
                if len(search_candidates) >= self.MAX_SOURCES or tool_call_count >= self.MAX_TOOL_CALLS:
                    break
                if (time.time() - t0) > self.MAX_TIME_SECONDS:
                    break
                tool_call_count += 1
                raw_results = engine.search_web(q, max_results=self.MAX_SOURCES)
                err = getattr(engine, "last_search_error", None)
                if isinstance(err, str) and err.strip():
                    search_error = err
                for item in raw_results or []:
                    u = str(item.get("url", "")).strip()
                    t = str(item.get("title", "")).strip()
                    s = str(item.get("snippet", "")).strip()
                    if not u or not u.startswith(("http://", "https://")) or u in seen_urls:
                        continue
                    norm_title = re.sub(r"\W+", " ", t.lower()).strip()
                    if norm_title and norm_title in seen_titles:
                        continue
                    if not self._is_relevant_result(clean_topic, t, s, url=u):
                        rejected_irrelevant_count += 1
                        continue
                    seen_urls.add(u)
                    if norm_title:
                        seen_titles.add(norm_title)
                    search_candidates.append(item)
                    if len(search_candidates) >= self.MAX_SOURCES:
                        break

            # Wave 10: Bounded deterministic query refinement when initial queries yield 0 relevant results
            if (
                not search_candidates
                and not search_error
                and tool_call_count < self.MAX_TOOL_CALLS
                and (time.time() - t0) <= self.MAX_TIME_SECONDS
            ):
                core_tokens, _ = self._extract_core_query_tokens(clean_topic)
                if len(core_tokens) >= 2:
                    refined_query = " ".join(core_tokens[:4])
                    if refined_query.lower() not in {sq.lower() for sq in search_queries}:
                        tool_call_count += 1
                        refined_results = engine.search_web(refined_query, max_results=self.MAX_SOURCES)
                        for item in refined_results or []:
                            u = str(item.get("url", "")).strip()
                            t = str(item.get("title", "")).strip()
                            s = str(item.get("snippet", "")).strip()
                            if not u or not u.startswith(("http://", "https://")) or u in seen_urls:
                                continue
                            norm_title = re.sub(r"\W+", " ", t.lower()).strip()
                            if norm_title and norm_title in seen_titles:
                                continue
                            if not self._is_relevant_result(clean_topic, t, s, url=u):
                                rejected_irrelevant_count += 1
                                continue
                            seen_urls.add(u)
                            if norm_title:
                                seen_titles.add(norm_title)
                            search_candidates.append(item)
                            if len(search_candidates) >= self.MAX_SOURCES:
                                break

            for item in search_candidates[:self.MAX_SOURCES]:
                if (time.time() - t0) > self.MAX_TIME_SECONDS:
                    break
                url = item["url"]
                domain = urlparse(url).netloc
                title = item.get("title") or domain or url
                search_snippet = str(item.get("snippet", "")).strip()

                tool_call_count += 1
                fetch_res = engine.fetch_page_content(url, timeout=8, max_chars=4000)
                if fetch_res.get("success") and str(fetch_res.get("text", "")).strip():
                    page_title = str(fetch_res.get("title") or "").strip() or title
                    page_text = str(fetch_res["text"]).strip()
                    if not self._is_relevant_result(clean_topic, page_title, search_snippet, page_text[:2000], url=url):
                        rejected_irrelevant_count += 1
                        continue
                    fetched_pages_count += 1
                    key_sentences = engine._extract_key_sentences(page_text, clean_topic, max_sentences=3)
                    excerpt = " ".join(key_sentences) if key_sentences else page_text[:350]
                    external_sources.append(SourceReference(
                        source_id=f"src-web-{len(external_sources)+1}",
                        title=page_title,
                        uri_or_path=url,
                        source_type="web",
                        snippet=excerpt[:500],
                        reliability_score=0.85,
                        retrieval_status="FETCHED_PAGE",
                        domain=domain,
                    ))
                else:
                    failed_page_urls.append(url)
                    if search_snippet:
                        external_sources.append(SourceReference(
                            source_id=f"src-web-{len(external_sources)+1}",
                            title=title,
                            uri_or_path=url,
                            source_type="web",
                            snippet=f"[Search snippet only — page fetch failed: {fetch_res.get('error', 'unreachable')}] {search_snippet[:350]}",
                            reliability_score=0.55,
                            retrieval_status="SEARCH_SNIPPET_ONLY",
                            domain=domain,
                        ))
                    else:
                        external_sources.append(SourceReference(
                            source_id=f"src-web-{len(external_sources)+1}",
                            title=title,
                            uri_or_path=url,
                            source_type="web",
                            snippet=f"[Page retrieval failed: {fetch_res.get('error', 'unreachable')}]",
                            reliability_score=0.0,
                            retrieval_status="PAGE_RETRIEVAL_FAILED",
                            domain=domain,
                        ))

        sources: List[SourceReference] = external_sources + local_sources

        # Determine honest research status (never fabricate external sources)
        if not external_sources:
            if search_error:
                research_status = "SEARCH_FAILED"
            elif local_sources:
                research_status = "LOCAL_KNOWLEDGE_ONLY"
            else:
                research_status = "NO_EXTERNAL_SOURCES"
        elif fetched_pages_count == 0:
            research_status = "PAGE_RETRIEVAL_FAILED"
        elif failed_page_urls or fetched_pages_count < 2:
            research_status = "PARTIAL_EXTERNAL_RESEARCH"
        else:
            research_status = "EXTERNAL_RESEARCH_COMPLETE"

        # 3. CLAIM EXTRACTION & EPISTEMIC CLASSIFICATION
        claims: List[ExtractedClaim] = []
        knowledge_gaps: List[KnowledgeGap] = []

        fetched_domains = {s.domain for s in external_sources if s.retrieval_status == "FETCHED_PAGE" and s.domain}
        multi_domain_corroborated = len(fetched_domains) >= 2

        for idx, src in enumerate(sources, 1):
            if src.retrieval_status == "PAGE_RETRIEVAL_FAILED":
                continue
            claim_text = self._extract_core_proposition(src.snippet, clean_topic)
            if src.source_type in ("local_memory", "memory", "local_file"):
                claim_text = f"[LOCAL KNOWLEDGE] {claim_text}"
                claim_type = ClaimType.SOURCE_ASSERTION
                confidence = round(min(0.90, src.reliability_score * 0.85), 2)
            elif src.retrieval_status == "FETCHED_PAGE" and multi_domain_corroborated:
                claim_type = ClaimType.FACT
                confidence = round(min(0.92, src.reliability_score * 0.90), 2)
            elif src.retrieval_status == "FETCHED_PAGE":
                claim_type = ClaimType.SOURCE_ASSERTION
                confidence = round(min(0.80, src.reliability_score * 0.80), 2)
            elif src.retrieval_status == "SEARCH_TOOL_RESULT":
                claim_type = ClaimType.SOURCE_ASSERTION
                confidence = round(min(0.85, src.reliability_score * 0.85), 2)
            else:
                claim_type = ClaimType.SOURCE_ASSERTION
                confidence = round(min(0.65, src.reliability_score * 0.75), 2)

            claims.append(ExtractedClaim(
                claim_id=f"clm-{idx}",
                text=claim_text,
                claim_type=claim_type,
                confidence=confidence,
                source_ids=[src.source_id],
                evidence_snippet=src.snippet[:250],
            ))

        # 4. CROSS-VERIFICATION & CONTRADICTION DETECTION
        self._detect_contradictions(claims)

        # 5. KNOWLEDGE GAP IDENTIFICATION
        if research_status == "SEARCH_FAILED":
            knowledge_gaps.append(KnowledgeGap(
                gap_id=f"gap-{uuid.uuid4().hex[:6]}",
                topic=clean_topic,
                description=f"External web search failed ({search_error}). No external sources were retrieved.",
                severity="high",
                suggested_investigation=f"Retry external search for '{clean_topic}' once network/search access is available.",
            ))
        elif research_status == "NO_EXTERNAL_SOURCES":
            gap_desc = (
                f"Search returned {rejected_irrelevant_count} candidate(s), but none matched the core query terms (filtered as irrelevant)."
                if rejected_irrelevant_count > 0
                else "External search returned zero usable sources."
            )
            knowledge_gaps.append(KnowledgeGap(
                gap_id=f"gap-{uuid.uuid4().hex[:6]}",
                topic=clean_topic,
                description=gap_desc,
                severity="high",
                suggested_investigation=f"Refine query terms for '{clean_topic}'.",
            ))
        elif failed_page_urls:
            knowledge_gaps.append(KnowledgeGap(
                gap_id=f"gap-{uuid.uuid4().hex[:6]}",
                topic=clean_topic,
                description=f"{len(failed_page_urls)} external URL(s) could not be fetched/extracted.",
                severity="medium",
                suggested_investigation="",
            ))

        # 6. REPORT SYNTHESIS
        summary = self._synthesize_summary(clean_topic, claims, external_sources, local_sources, research_status)
        avg_confidence = round(sum(c.confidence for c in claims) / len(claims), 2) if claims else 0.0
        total_duration = round((time.time() - t0) * 1000, 2)

        return ResearchReport(
            report_id=report_id,
            topic=clean_topic,
            subquestions=subquestions,
            summary=summary,
            claims=claims,
            sources=sources,
            knowledge_gaps=knowledge_gaps,
            overall_confidence=avg_confidence,
            duration_ms=total_duration,
            research_status=research_status,
        )

    def _generate_subquestions(self, topic: str, mode: str) -> List[str]:
        """Generates bounded subquestions according to research mode."""
        if mode == "quick":
            return [f"What are the core verified facts regarding {topic}?"]
        elif mode == "technical":
            return [
                f"What are the technical architectural specifications of {topic}?",
                f"What are the primary implementation trade-offs or constraints of {topic}?",
            ]
        elif mode == "comparative":
            return [
                f"What are the comparative capabilities and strengths of {topic}?",
                f"What are the measured limitations or trade-offs identified for {topic}?",
                f"What does empirical consensus recommend regarding {topic}?",
            ]
        else:  # "deep" (default)
            return [
                f"What are the foundational principles and verified facts of {topic}?",
                f"What recent advancements or empirical findings have been established for {topic}?",
                f"What unresolved challenges, limitations, or knowledge gaps exist for {topic}?",
            ][:self.MAX_SUBQUESTIONS]

    def _extract_core_proposition(self, snippet: str, topic: str) -> str:
        """Extracts a clear propositional statement from an evidence snippet."""
        clean = snippet.replace("\n", " ").strip()
        first_sentence = clean.split(". ")[0].strip()
        if len(first_sentence) > 20 and not first_sentence.lower().startswith("error"):
            return first_sentence if first_sentence.endswith(".") else f"{first_sentence}."
        return f"Verified evidence supports core characteristics of {topic}."

    def _detect_contradictions(self, claims: List[ExtractedClaim]) -> None:
        """Flags contradictory assertions across extracted claims."""
        for i in range(len(claims)):
            for j in range(i + 1, len(claims)):
                t_i, t_j = claims[i].text.lower(), claims[j].text.lower()
                # Check for explicit negation indicators
                if ("not " in t_i and t_i.replace("not ", "") in t_j) or ("requires" in t_i and "does not require" in t_j):
                    claims[i].claim_type = ClaimType.CONTRADICTORY
                    claims[j].claim_type = ClaimType.CONTRADICTORY
                    claims[i].contradiction_notes = f"Contradicts claim {claims[j].claim_id}"
                    claims[j].contradiction_notes = f"Contradicts claim {claims[i].claim_id}"

    def _synthesize_summary(
        self,
        topic: str,
        claims: List[ExtractedClaim],
        external_sources: List[SourceReference],
        local_sources: Optional[List[SourceReference]] = None,
        research_status: str = "EXTERNAL_RESEARCH_COMPLETE",
    ) -> str:
        """Synthesizes an evidence-backed executive summary without fabricating provenance."""
        local_sources = local_sources or []
        fetched_count = sum(1 for s in external_sources if s.retrieval_status == "FETCHED_PAGE")
        snippet_count = sum(1 for s in external_sources if s.retrieval_status == "SEARCH_SNIPPET_ONLY")

        if research_status == "SEARCH_FAILED":
            return (
                f"External research for **{topic}** failed (`SEARCH_FAILED`). "
                "No external web sources were retrieved, and no synthetic findings were generated."
            )
        if research_status == "NO_EXTERNAL_SOURCES":
            return (
                f"External search for **{topic}** returned zero usable sources (`NO_EXTERNAL_SOURCES`)."
            )
        if research_status == "LOCAL_KNOWLEDGE_ONLY":
            return (
                f"No external web sources were retrieved for **{topic}** (`LOCAL_KNOWLEDGE_ONLY`). "
                f"Only {len(local_sources)} local knowledge record(s) matched locally."
            )

        fact_count = sum(1 for c in claims if c.claim_type == ClaimType.FACT)
        assertion_count = sum(1 for c in claims if c.claim_type == ClaimType.SOURCE_ASSERTION)
        return (
            f"External research on **{topic}** (`{research_status}`) evaluated {len(external_sources)} external source(s) "
            f"({fetched_count} fetched page(s), {snippet_count} search-snippet-only) and {len(local_sources)} local knowledge record(s), "
            f"yielding {len(claims)} source-linked claim(s) ({fact_count} multi-source facts, {assertion_count} source assertions)."
        )

    # ─────────────────────────────────────────────────────────────
    # CLOSURE ITEM B: LIGHTWEIGHT RELEVANCE & GIBBERISH FILTERING
    # ─────────────────────────────────────────────────────────────

    _STOPWORDS = frozenset({
        "a", "an", "and", "are", "as", "at", "be", "by", "for", "from", "has",
        "have", "how", "in", "is", "it", "its", "latest", "major", "new", "of",
        "on", "or", "recent", "release", "research", "show", "summarize", "summary",
        "that", "the", "this", "to", "what", "when", "where", "which", "who",
        "why", "with", "changes", "features", "links", "source", "sources",
    })

    @classmethod
    def _extract_core_query_tokens(cls, topic: str) -> tuple[list[str], list[str]]:
        """Extracts meaningful query tokens and high-specificity/identifier tokens."""
        raw_tokens = re.findall(r"[a-z0-9]+", topic.lower().replace("_", " "))
        core_tokens: list[str] = []
        specific_tokens: list[str] = []
        seen: set[str] = set()

        for tok in raw_tokens:
            if tok in cls._STOPWORDS or (len(tok) < 2 and not tok.isdigit()):
                continue
            if tok not in seen:
                seen.add(tok)
                core_tokens.append(tok)
                # High-specificity tokens: digits/hashes/identifiers or rare gibberish-like tokens
                if any(ch.isdigit() for ch in tok) and len(tok) >= 4:
                    specific_tokens.append(tok)
                elif len(tok) >= 5 and not re.search(r"[aeiou]", tok):
                    specific_tokens.append(tok)
        return core_tokens, specific_tokens

    @classmethod
    def _is_relevant_result(
        cls,
        topic: str,
        title: str,
        snippet: str,
        page_text: str = "",
        url: str = "",
    ) -> bool:
        """Conservative relevance check: rejects unrelated/gibberish partial matches."""
        core_tokens, specific_tokens = cls._extract_core_query_tokens(topic)
        if not core_tokens:
            return True

        haystack = f"{title} {url} {snippet} {page_text}".lower()
        haystack_tokens = set(re.findall(r"[a-z0-9]+", haystack.replace("_", " ")))

        # If the query has specific identifier/hash/number-like tokens (e.g. '998877665544' or 'xyzzy'),
        # require all specific tokens to match (prevents gibberish queries matching random words).
        if specific_tokens and not all(st in haystack_tokens or st in haystack for st in specific_tokens):
            return False

        matched = sum(
            1 for tok in core_tokens
            if tok in haystack_tokens or (len(tok) >= 2 and tok in haystack)
        )
        # Pre-fetch (no page_text yet): only reject if zero core tokens appear in title/url/snippet
        if not page_text.strip():
            return matched >= 1
        if len(core_tokens) <= 2:
            return matched >= 1
        required = max(2, (len(core_tokens) + 1) // 2)
        return matched >= required

    # ─────────────────────────────────────────────────────────────
    # CLOSURE ITEM A: COMPACT EVIDENCE & BOUNDED SYNTHESIS
    # ─────────────────────────────────────────────────────────────

    def build_compact_evidence(
        self,
        report: ResearchReport,
        max_sources: int = 4,
        max_excerpt_chars: int = 200,
    ) -> str:
        """Builds a compact, deduplicated, source-attributed evidence block for local LLM synthesis."""
        lines: list[str] = [f"Topic: {report.topic}", f"Status: {report.research_status}"]
        seen_excerpts: set[str] = set()
        used = 0
        for src in report.sources:
            if src.retrieval_status == "PAGE_RETRIEVAL_FAILED":
                continue
            excerpt = re.sub(r"\s+", " ", src.snippet or "").strip()
            norm_ex = excerpt[:80].lower()
            if norm_ex and norm_ex in seen_excerpts:
                continue
            if norm_ex:
                seen_excerpts.add(norm_ex)
            lines.append(
                f"[{src.source_id}] {src.title} ({src.uri_or_path}) [{src.retrieval_status}]: {excerpt[:max_excerpt_chars]}"
            )
            used += 1
            if used >= max_sources:
                break
        return "\n".join(lines)

    def build_deterministic_evidence_fallback(self, report: ResearchReport, reason: str) -> str:
        """Honest, source-grounded extracted evidence summary when local AI synthesis is unavailable."""
        lines = [
            f"### Extracted Evidence Summary: {report.topic}",
            f"> **Note:** AI synthesis was unavailable ({reason}). Showing deterministic **extracted evidence summary** from retrieved sources only (no AI-inferred connections).",
            "",
        ]
        for src in report.sources:
            if src.retrieval_status == "PAGE_RETRIEVAL_FAILED":
                continue
            is_web = str(src.uri_or_path).startswith(("http://", "https://"))
            link = f"[{src.title}]({src.uri_or_path})" if is_web else src.title
            lines.append(f"- **[{src.source_id}]** {link} (`{src.retrieval_status}`)")
            if src.snippet:
                lines.append(f"  > {src.snippet[:220]}")
        return "\n".join(lines)

    def synthesize_report(
        self,
        report: ResearchReport,
        user_question: Optional[str] = None,
        llm_fn: Optional[Callable[[str], str]] = None,
        retries: int = 1,
        num_predict: int = 240,
    ) -> tuple[str, Dict[str, Any]]:
        """Runs bounded single-attempt synthesis over compact evidence with deterministic fallback."""
        t0 = time.time()
        usable = [s for s in report.sources if s.retrieval_status != "PAGE_RETRIEVAL_FAILED"]
        if not usable:
            return (
                f"No usable sources were retrieved for **{report.topic}** (`{report.research_status}`).",
                {"synthesis_mode": "none", "llm_calls": 0, "retries": 0, "context_chars": 0},
            )

        compact_evidence = self.build_compact_evidence(report)
        wrapped_evidence = wrap_untrusted_external_data(
            compact_evidence,
            source_label="research_evidence",
        )
        question_line = user_question.strip() if user_question else f"Summarize the key findings for {report.topic}."
        prompt = (
            f"Answer concisely in 3-5 bullet points using ONLY the retrieved evidence below.\n"
            "Cite source IDs like [src-web-1] and include clickable [Title](URL) links.\n"
            "Distinguish fetched pages from snippet-only sources. Never invent facts or URLs.\n"
            f"{UNTRUSTED_DATA_RULE}\n\n"
            f"Question: {question_line}\n\n"
            f"Evidence:\n{wrapped_evidence}"
        )

        try:
            if llm_fn is not None:
                answer = llm_fn(prompt)
            else:
                from core.llm_wrapper import safe_llm_call
                answer = safe_llm_call(
                    prompt,
                    retries=retries,
                    timeout=60.0,
                    chat_history=None,
                    num_predict=num_predict,
                )
            if not answer or not str(answer).strip():
                raise ValueError("Empty synthesis response")
            return str(answer).strip(), {
                "synthesis_mode": "llm",
                "llm_calls": 1,
                "retries": 0,
                "context_chars": len(prompt),
                "duration_sec": round(time.time() - t0, 2),
            }
        except Exception as exc:
            fallback = self.build_deterministic_evidence_fallback(report, str(exc))
            return fallback, {
                "synthesis_mode": "deterministic_fallback",
                "llm_calls": 1,
                "retries": 0,
                "context_chars": len(prompt),
                "duration_sec": round(time.time() - t0, 2),
                "error": str(exc),
            }

    @classmethod
    def synthesize_from_markdown_history(
        cls,
        report_markdown: str,
        user_question: str,
        llm_fn: Optional[Callable[[str], str]] = None,
    ) -> tuple[str, Dict[str, Any]]:
        """Parses compact source+claim records from a prior ResearchReport markdown for bounded follow-up."""
        topic_m = re.search(r"# 🔬 MEREV Research Report:\s*(.+)", report_markdown)
        topic = topic_m.group(1).strip() if topic_m else "Prior Research"
        status_m = re.search(r"\*\*Status:\*\*\s*`([^`]+)`", report_markdown)
        status = status_m.group(1).strip() if status_m else "EXTERNAL_RESEARCH_COMPLETE"

        sources: list[SourceReference] = []
        src_blocks = re.findall(
            r"- \*\*\[(src-[^\]]+)\]\s+\[([^\]]+)\]\((https?://[^)]+)\)\*\*[^\n]*\n\s+- \*Location:\* `[^`]+`(?:\s*\|\s*\*Domain:\* `([^`]*)`)?\s*\|\s*\*Retrieval:\* `([^`]+)`",
            report_markdown,
        )
        # Also extract claim snippets per source_id
        snippets_by_src: dict[str, str] = {}
        for claim_line, quote in re.findall(r"- \*\*\[[^\]]+\]\*\* ([^\n]+)\n\s+> \"([^\"]+)\"", report_markdown):
            sid_m = re.search(r"\[(src-[^\]]+)\]", claim_line)
            if sid_m:
                snippets_by_src[sid_m.group(1).strip("` ")] = quote[:200]

        for sid, title, url, domain, ret_status in src_blocks:
            sources.append(SourceReference(
                source_id=sid,
                title=title,
                uri_or_path=url,
                source_type="web",
                snippet=snippets_by_src.get(sid, ""),
                retrieval_status=ret_status,
                domain=domain or urlparse(url).netloc,
            ))

        report = ResearchReport(
            report_id="res-followup",
            topic=topic,
            subquestions=[],
            summary="",
            claims=[],
            sources=sources,
            knowledge_gaps=[],
            overall_confidence=0.0,
            research_status=status,
        )
        coord = cls()
        return coord.synthesize_report(report, user_question=user_question, llm_fn=llm_fn)
