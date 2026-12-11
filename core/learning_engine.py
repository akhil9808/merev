from dataclasses import dataclass
'\nNexora AI OS â€” LearningEngine (L3)\n\nSupports:\n- GitHub repos\n- YouTube links\n- arXiv papers\n- documentation links\n- multiple URLs in one prompt\n- stores learnings in MemoryHub\n\nFixes:\n- No more "org/abs"\n- No more "com/watch"\n- Handles multiple URLs\n- Failure isolation per URL\n'
import json
import re
import sys
import os
import requests
from urllib.parse import urlparse
from core.llm_wrapper import safe_llm_call
from core.knowledge_orchestrator import process_learning
from core.connectors.github_connector import GitHubConnector

@dataclass(frozen=True)
class IngestionResult:
    """
    Immutable canonical result of knowledge ingestion.

    Learning owns ingestion coordination only. The result
    preserves source provenance without exposing physical
    memory storage details.
    """
    source_id: str
    source_url: str
    ingested: bool
    duplicate: bool
    content_length: int
    status: str

@dataclass(frozen=True)
class ConsolidationPayload:
    """
    Immutable canonical episodic-to-semantic consolidation
    result.

    Semantic records produced by consolidation remain drafts
    pending review before becoming trusted long-term memory.
    """
    scanned_records: int
    promoted_records: int
    pending_review_records: int
    semantic_record_ids: tuple[str, ...]

@dataclass(frozen=True)
class HeuristicsProposal:
    """
    Immutable canonical proposal generated from longitudinal
    learning signals.

    A proposal is advisory only. Learning must not directly
    modify active plans, execute tools, or mutate execution
    runtimes.
    """
    capability_updates: tuple[tuple[str, float], ...]
    tool_priority_updates: tuple[tuple[str, float], ...]
    planning_template_updates: tuple[str, ...]
    evidence_count: int

class LearningEngine:

    def __init__(self, knowledge_engine=None, memory_hub=None, memory_consolidator=None, capability_registry=None, reliability_threshold=0.6):
        self.knowledge_engine = knowledge_engine
        self.failed_sources = set()
        self._ingestor = None
        self._memory_hub = memory_hub
        self._memory_consolidator = memory_consolidator
        self._capability_registry = capability_registry
        self._reliability_threshold = float(reliability_threshold)
        if not 0.0 <= self._reliability_threshold <= 1.0:
            raise ValueError('reliability_threshold must be between 0.0 and 1.0')

    def generate_heuristics_proposal(self) -> HeuristicsProposal:
        """
        Generate an immutable advisory heuristics proposal.

        This method observes canonical capability registry state
        and returns recommendations only. It does not modify
        capability ratings, planning state, execution state,
        tools, or providers.
        """
        if self._capability_registry is None:
            return HeuristicsProposal(capability_updates=(), tool_priority_updates=(), planning_template_updates=(), evidence_count=0)
        schemas = getattr(self._capability_registry, '_capabilities', {})
        capability_updates = []
        tool_priority_updates = []
        planning_template_updates = []
        evidence_count = 0
        for capability_type in sorted(schemas):
            candidates = self._capability_registry.discover_candidates(capability_type)
            if not candidates:
                continue
            reliable_candidates = [candidate for candidate in candidates if float(candidate.reliability) >= self._reliability_threshold]
            low_reliability_candidates = [candidate for candidate in candidates if float(candidate.reliability) < self._reliability_threshold]
            for candidate in low_reliability_candidates:
                reliability = float(candidate.reliability)
                capability_updates.append((candidate.tool_id, reliability))
                tool_priority_updates.append((candidate.tool_id, reliability))
                evidence_count += 1
            if low_reliability_candidates and reliable_candidates:
                preferred = reliable_candidates[0]
                planning_template_updates.append(f'prefer:{capability_type}:{preferred.tool_id}')
            elif low_reliability_candidates and (not reliable_candidates):
                planning_template_updates.append(f'review:{capability_type}:no_reliable_candidate')
        capability_updates.sort(key=lambda item: (item[0], item[1]))
        tool_priority_updates.sort(key=lambda item: (item[1], item[0]))
        planning_template_updates = sorted(set(planning_template_updates))
        return HeuristicsProposal(capability_updates=tuple(capability_updates), tool_priority_updates=tuple(tool_priority_updates), planning_template_updates=tuple(planning_template_updates), evidence_count=evidence_count)

    def update_capability_ratings(self, reflection) -> bool:
        """
        Update tool reliability from one canonical reflection.

        Uses a dampened exponential moving average so a single
        execution cannot cause an extreme reliability swing.
        Reflection attribution is required; unattributed records
        are ignored safely.
        """
        tool_id = getattr(reflection, 'tool_id', None)
        capability_type = getattr(reflection, 'capability_type', None)
        if not tool_id:
            return False
        if not capability_type:
            return False
        if self._capability_registry is None:
            return False
        candidates = self._capability_registry.discover_candidates(capability_type)
        current_binding = next((candidate for candidate in candidates if candidate.tool_id == tool_id), None)
        if current_binding is None:
            return False
        quality = getattr(reflection, 'quality_score', None)
        if quality is None:
            return False
        overall_score = float(getattr(quality, 'overall_score', 0.0))
        confidence_score = float(getattr(quality, 'confidence_score', 0.0))
        signal = overall_score * 0.7 + confidence_score * 0.3
        failure = getattr(reflection, 'failure_analysis', None)
        if failure is not None:
            pipeline_stage = getattr(failure, 'pipeline_stage', '')
            if pipeline_stage == 'execution':
                signal *= 0.5
        signal = max(0.0, min(1.0, signal))
        current_reliability = float(current_binding.reliability)
        learning_rate = 0.2
        updated_reliability = current_reliability + learning_rate * (signal - current_reliability)
        updated_reliability = max(0.0, min(1.0, updated_reliability))
        return self._capability_registry.update_tool_reliability(tool_id, updated_reliability)

    def consolidate_episodic_memory(self, episodic_records: list[dict]) -> ConsolidationPayload:
        """
        Canonical episodic-to-semantic consolidation boundary.

        Extracts concept evidence from episodic records, delegates
        deterministic clustering to MemoryConsolidator, and stages
        resulting semantic records exclusively through MemoryHub's
        pending-review gateway.

        Consolidation never auto-approves semantic memory.
        """
        records = list(episodic_records or [])
        concepts = []
        concept_evidence = {}
        for index, record in enumerate(records):
            if not isinstance(record, dict):
                continue
            raw_concepts = record.get('concepts', [])
            if isinstance(raw_concepts, str):
                raw_concepts = [raw_concepts]
            if not isinstance(raw_concepts, (list, tuple, set)):
                continue
            evidence_id = str(record.get('trace_id', record.get('id', f'episodic-{index}')))
            for concept in raw_concepts:
                normalized = str(concept).strip()
                if not normalized:
                    continue
                concepts.append(normalized)
                concept_evidence.setdefault(normalized, []).append(evidence_id)
        if self._memory_consolidator is None:
            from core.reflection.memory_consolidator import MemoryConsolidator
            self._memory_consolidator = MemoryConsolidator()
        clusters = self._memory_consolidator.consolidate(concepts)
        if self._memory_hub is None:
            from core.memory_hub import MemoryHub
            self._memory_hub = MemoryHub()
        semantic_record_ids = []
        for index, (concept, cluster) in enumerate(sorted(clusters.items(), key=lambda item: item[0])):
            semantic_id = f'semantic:{index}:{concept}'
            semantic_record = {'id': semantic_id, 'type': 'semantic', 'concept': concept, 'occurrence_count': int(cluster.get('count', 0)), 'importance': float(cluster.get('importance', 0.0)), 'status': 'pending_review', 'source': 'episodic_consolidation', 'evidence_ids': list(concept_evidence.get(concept, []))}
            self._memory_hub.stage_learning(semantic_record)
            semantic_record_ids.append(semantic_id)
        return ConsolidationPayload(scanned_records=len(records), promoted_records=0, pending_review_records=len(semantic_record_ids), semantic_record_ids=tuple(semantic_record_ids))

    def learn_from_experiences(
        self,
        experiences,
        *,
        artifact_id: str,
    ):
        """
        Build a reusable learning artifact from repeated experiences.

        This is a candidate-generation boundary only.

        It does not:
        - persist memory
        - stage memory
        - approve learning
        - promote learning
        - execute tools
        - modify plans or runtimes

        Cross-experience abstraction is delegated to the canonical
        ExperienceLearner component.
        """
        from core.learning.experience_learner import ExperienceLearner

        learner = ExperienceLearner()

        return learner.build_candidate(
            experiences,
            artifact_id=artifact_id,
        )
    def ingest_content(self, source_type: str, source_url: str='', raw: dict | None=None, force: bool=False) -> IngestionResult:
        """
        Canonical knowledge-ingestion boundary.

        Delegates physical ingestion, normalization,
        deduplication, source tracking, and persistence to
        KnowledgeIngestor.

        LearningEngine owns coordination only and exposes the
        immutable canonical IngestionResult contract.
        """
        if self._ingestor is None:
            from core.learning.knowledge_ingestor import KnowledgeIngestor
            self._ingestor = KnowledgeIngestor()
        result = self._ingestor.ingest(source_type=source_type, url=source_url, raw=raw, force=force)
        source_id = str(getattr(result, 'source_id', '') or '')
        result_source_url = str(getattr(result, 'source_url', source_url) or source_url or '')
        status = str(getattr(result, 'status', '') or '')
        duplicate = bool(getattr(result, 'duplicate', False))
        ingested = bool(getattr(result, 'success', getattr(result, 'ingested', False)))
        content_length = getattr(result, 'content_length', None)
        if content_length is None:
            content = getattr(result, 'content', '')
            if isinstance(content, str):
                content_length = len(content)
            else:
                content_length = 0
        try:
            content_length = int(content_length)
        except (TypeError, ValueError):
            content_length = 0
        return IngestionResult(source_id=source_id, source_url=result_source_url, ingested=ingested, duplicate=duplicate, content_length=max(0, content_length), status=status)

    def learn_from_links(self, user_input: str):
        urls = self.extract_urls(user_input)
        urls = self.prioritize_links(urls)
        if not urls:
            return 'No valid URLs found.'
        print(f'\n[LearningEngine] Found {len(urls)} links')
        results = []
        success_count = 0
        failure_count = 0
        seen_in_batch = set()
        for i, url in enumerate(urls, start=1):
            self._progress_bar(i - 1, len(urls), url)
            messages = ['ðŸ§  Absorbing knowledge...', 'âš¡ Upgrading brain cells...', 'ðŸ“š Reading internet chaos...', 'ðŸ¤– Becoming smarter...', 'ðŸš€ Downloading intelligence...']
            print(f'\n{messages[i % len(messages)]}')
            print(f'Source: {url}')
            normalized = self._normalize_source_url(url)
            if normalized in seen_in_batch:
                print(f'[LearningEngine] Duplicate in same batch skipped: {url}')
                results.append(f'Skipped duplicate in batch: {url}')
                continue
            seen_in_batch.add(normalized)
            print(f'[LearningEngine] Tracking source: {normalized}')
            if self._already_learned(normalized):
                print(f'[LearningEngine] Already learned: {url}')
                results.append(f'Skipped duplicate source: {url}')
                success_count += 1
                self._progress_bar(i, len(urls), url)
                continue
            try:
                result = self._route_url(url)
                results.append(result)
                if 'Failed' in result or 'Rejected' in result or ('NOT FOUND' in result and len(result) < 300):
                    failure_count += 1
                else:
                    success_count += 1
                print(f'âœ… Completed')
            except Exception as e:
                error_msg = f'âŒ Failed learning from {url}\nReason: {str(e)}'
                results.append(error_msg)
                failure_count += 1
                print(f'âŒ Failed')
            self._progress_bar(i, len(urls), url)
            if failure_count >= 5:
                print('\n[LearningEngine] Too many failures.')
                break
        summary = f'\nLearning Summary:\nSuccessful: {success_count}\nFailed: {failure_count}\nProcessed: {success_count + failure_count}'
        return summary + '\n\n' + '\n\n'.join(results)

    def prioritize_links(self, urls):
        arxiv = [u for u in urls if 'arxiv.org' in u][:5]
        github = [u for u in urls if 'github.com' in u][:8]
        docs = [u for u in urls if any((x in u for x in ['docs', 'documentation', 'readthedocs']))][:7]
        youtube = [u for u in urls if 'youtube.com' in u or 'youtu.be' in u][:3]
        other = [u for u in urls if u not in arxiv and u not in github and (u not in docs) and (u not in youtube)][:5]
        final_urls = arxiv + github + docs + youtube + other
        return list(dict.fromkeys(final_urls))

    def _progress_bar(self, current, total, url=''):
        """
        Terminal progress bar for learning jobs
        """
        percent = int(current / total * 100) if total else 0
        bar_length = 30
        filled_length = int(bar_length * current // total) if total else 0
        bar = 'â–ˆ' * filled_length + '-' * (bar_length - filled_length)
        short_url = url[:40] + '...' if len(url) > 40 else url
        sys.stdout.write(f'\r[{bar}] {percent}% ({current}/{total}) {short_url}')
        sys.stdout.flush()
        if current == total:
            print('\n')

    def extract_urls(self, text):
        """
        Extract clean URLs from messy pasted research dumps.

        NOTE: This is a temporary compatibility delegation.
        This method will be retired once LearningEngine is fully decommissioned.
        """
        if self._ingestor is None:
            from core.learning.knowledge_ingestor import KnowledgeIngestor
            self._ingestor = KnowledgeIngestor()
        return self._ingestor.extract_urls(text)

    def _route_url(self, url):
        parsed = urlparse(url)
        domain = parsed.netloc.lower()
        if 'github.com' in domain:
            return self._learn_github(url)
        elif 'youtube.com' in domain or 'youtu.be' in domain:
            return self._learn_youtube(url)
        elif 'arxiv.org' in domain:
            return self._learn_arxiv(url)
        else:
            return self._learn_docs(url)

    def _learn_github(self, url):
        from urllib.parse import urlparse
        parts = urlparse(url).path.strip('/').split('/')
        if len(parts) < 2:
            return f'Invalid GitHub repo URL: {url}'
        owner = parts[0]
        repo = parts[1]
        repo_name = f'{owner.lower()}/{repo.lower()}'
        print(f'[GitHub] Deep learning repo: {repo_name}')
        collected_data = []
        readme = self.fetch_repo_readme(repo_name)
        if readme:
            collected_data.append(f'\nREADME:\n{readme[:2000]}')
        important_files = ['README.md', 'requirements.txt', 'pyproject.toml', 'setup.py', 'package.json']
        for file_name in important_files:
            content = self.fetch_github_file(repo_name, file_name)
            if content:
                collected_data.append(f'\n{file_name}:\n{content[:3000]}')
        important_folders = ['src', 'app', 'core', 'models', 'train', 'examples']
        for folder in important_folders:
            folder_content = self.fetch_github_folder(repo_name, folder)
            if folder_content:
                collected_data.append(f'\nFolder: {folder}\n{folder_content[:4000]}')
        combined_content = '\n'.join(collected_data)
        if not combined_content:
            return f'Failed learning from {repo_name}'
        prompt = f'\nYou are analyzing REAL repository code.\n\nONLY extract patterns explicitly visible in:\n\n- README\n- source files\n- configs\n- docs\n\nDO NOT invent APIs\nDO NOT invent classes\nDO NOT invent functions\nDO NOT assume infrastructure\n\nIf something is unclear:\nsay "NOT EXPLICITLY SHOWN"\n\nRepository:\n{repo_name}\n\nRepository Content:\n{combined_content[:12000]}\n\nReturn only:\n\n1. Architecture\n2. Execution Flow\n3. Memory Systems\n4. Tool Systems\n5. Reusable Patterns\n6. Avoid\n'
        output = self._safe_learning_llm(prompt)
        if output:
            output = self._compress_learning(output)
        if not output:
            return f'Failed learning from GitHub repo: {repo_name}'
        if len(output.strip()) < 200:
            return f'GitHub learning too shallow: {repo_name}'
        self._store_learning(repo_name, output, combined_content, source_type="github")
        return f'âœ… Deep learned from GitHub repo: {repo_name}\n\n{output}'

    def _learn_youtube(self, url):
        from urllib.parse import urlparse, parse_qs
        if '/@' in url:
            return f'Skipped YouTube channel URL: {url}'
        video_id = None
        try:
            if 'youtube.com' in url:
                parsed = urlparse(url)
                video_id = parse_qs(parsed.query).get('v', [None])[0]
            elif 'youtu.be' in url:
                video_id = url.split('/')[-1].split('?')[0]
        except Exception:
            return f'Invalid YouTube URL: {url}'
        if not video_id:
            return f'Could not extract video ID: {url}'
        print(f'[YouTube] Extracting transcript: {video_id}')
        try:
            from youtube_transcript_api import YouTubeTranscriptApi
            api = YouTubeTranscriptApi()
            transcript_data = api.fetch(video_id)
            transcript_text = ' '.join((chunk.text for chunk in transcript_data))
            transcript_text = transcript_text[:12000]
        except Exception as e:
            return f'Failed to fetch transcript: {str(e)}'
        print('[YouTube] Analyzing transcript')
        prompt = f'\nExtract ONLY implementation patterns explicitly shown in this video.\n\nAllowed:\n- architecture design\n- training workflows\n- memory systems\n- orchestration logic\n- tooling workflows\n\nNOT allowed:\n- startup advice\n- community ideas\n- product suggestions\n- automation ideas\n- business ideas\n- hypothetical features\n\nIf the transcript does not explicitly mention something:\nreturn "NOT EXPLICITLY SHOWN"\n\nTranscript:\n{transcript_text}\n'
        output = self._safe_learning_llm(prompt)
        if not output:
            return f'Failed analyzing YouTube video: {url}'
        self._store_learning(self._normalize_source_url(url), output, transcript_text, source_type="youtube")
        return f'âœ… Learned from YouTube transcript\n\n{output}'

    def _learn_arxiv(self, url):
        print(f'[Arxiv] Processing {url}')
        paper_id_match = re.search('abs/([0-9\\.]+)', url)
        if not paper_id_match:
            return f'Invalid arXiv URL: {url}'
        paper_id = paper_id_match.group(1)
        api_url = f'http://export.arxiv.org/api/query?id_list={paper_id}'
        try:
            response = self._safe_request(api_url, timeout=10)
            content = response.text[:5000]
        except Exception as e:
            return f'Failed fetching arXiv paper: {str(e)}'
        print(f'[Arxiv] Analyzing paper {paper_id}')
        prompt = f'\nAnalyze this arXiv paper.\n\nPaper:\n{paper_id}\n\nContent:\n{content}\n\nExtract:\n- architecture ideas\n- reusable systems\n- implementation opportunities\n'
        output = self._safe_learning_llm(prompt)
        if not output:
            return f'Failed analyzing arxiv paper: {paper_id}'
        self._store_learning(f'arxiv:{paper_id}', output, content, source_type="arxiv")
        return f'âœ… Learned from arXiv {paper_id}\n\n{output}'

    def _clean_docs_content(self, text):
        """
        Remove docs junk before sending content
        to LLM analysis.
        """
        if not text:
            return ''
        lines = text.split('\n')
        blocked_patterns = ['cookie settings', 'accept cookies', 'reject cookies', 'pricing', 'sign in', 'log in', 'community', 'blog', 'table of contents', 'navigation', 'search docs', 'release notes', 'changelog', 'examples', 'tutorial', 'quickstart', 'getting started']
        cleaned_lines = []
        for line in lines:
            line = line.strip()
            if len(line) < 15:
                continue
            lower_line = line.lower()
            if any((pattern in lower_line for pattern in blocked_patterns)):
                continue
            cleaned_lines.append(line)
        final_lines = []
        seen = set()
        for line in cleaned_lines:
            normalized = line.lower()
            if normalized in seen:
                continue
            seen.add(normalized)
            final_lines.append(line)
        final_text = '\n'.join(final_lines)
        print(f'[Docs Cleaner] Reduced {len(text)} chars -> {len(final_text)} chars')
        return final_text[:15000]

    def _normalize_docs_output(self, output):
        """
        Convert ugly raw model output into cleaner,
        reusable architecture intelligence.
        """
        if not output:
            return 'No useful learning extracted.'
        noisy_patterns = ['ResponseFunctionCallArgumentsDeltaEvent', 'ResponseFunctionCallArgumentsDoneEvent', 'ResponseImageGenCallCompletedEvent', 'ResponseImageGenCallGeneratingEvent', 'ResponseImageGenCallInProgressEvent', 'ResponseImageGenCallPartialImageEvent', 'ResponseCompletedEvent', 'ResponseCreatedEvent', 'ResponseFailedEvent', 'ResponseInProgressEvent', 'ResponseContentPartAddedEvent', 'ResponseContainerReference']
        cleaned_lines = []
        for line in output.split('\n'):
            line = line.strip()
            if not line:
                continue
            if line.startswith('### Detailed Breakdown'):
                break
            if line.startswith('#### Page:'):
                continue
            cleaned_lines.append(line)
        cleaned_output = '\n'.join(cleaned_lines)
        sdk_noise = ['chatmemorybuffer', 'chat memory buffer', 'queryenginetool', 'query engine tool', 'functionagent', 'function agent', 'get_tool_calls_from_response', 'staticmemoryblock', 'static memory block', 'factextractionmemoryblock', 'fact extraction memory block', 'vectormemoryblock', 'vector memory block']
        filtered_lines = []
        for line in cleaned_output.split('\n'):
            lower_line = line.lower()
            if any((x in lower_line for x in sdk_noise)):
                continue
            filtered_lines.append(line)
        cleaned_output = '\n'.join(filtered_lines)
        bad_lines = ['- **Reusable For Nexora**:', '- Reusable For Nexora', '- Architecture', '- Memory', '- Tool Calling', '- Orchestration', '- API Design', '- Scaling']
        filtered_lines = []
        for line in cleaned_output.split('\n'):
            if line.strip() in bad_lines:
                continue
            filtered_lines.append(line)
        cleaned_output = '\n'.join(filtered_lines)
        replacements = {'function calling api': 'Tool execution layer', 'response_format': 'Structured output enforcement', 'streaming function argument updates': 'Streaming tool execution', 'incremental tool execution events': 'Incremental tool orchestration'}
        marketing_replacements = {'USED FOR AUTOMATING WEB TASKS WITH HEADLESS BROWSERS': 'Remote browser execution layer', 'CAPTURED AND REPLAYABLE SESSION RECORDINGS FOR DEBUGGING AND ANALYSIS': 'Session replay debugging layer', 'MANAGED OR CUSTOM PROXIES FOR GEOLATION AND NETWORK ROUTING CONTROL': 'Proxy routing infrastructure', 'AUTO SCALABLE SESSION MANAGEMENT WITH HEADLESS BROWSERS': 'Scalable browser session orchestration'}
        for old, new in replacements.items():
            cleaned_output = cleaned_output.replace(old, new)
        for old, new in marketing_replacements.items():
            cleaned_output = cleaned_output.replace(old, new)
        return cleaned_output

    def _discover_important_docs_pages(self, url, soup):
        """
        Discover high-value documentation pages
        without cross-domain contamination.
        """
        from urllib.parse import urlparse, urljoin
        base_domain = urlparse(url).netloc.lower()
        links = []
        seen = set()
        priority_keywords = ['architecture', 'agent', 'agents', 'tool', 'tools', 'memory', 'workflow', 'orchestration', 'deployment', 'security', 'scaling', 'function-calling', 'realtime', 'embeddings', 'models', 'structured', 'batch', 'background']
        blocked_keywords = ['pricing', 'blog', 'community', 'login', 'signup', 'auth', 'tutorial', 'examples', 'cookbook']
        language_patterns = ['/zh-cn/', '/fr/', '/de/', '/ja/', '/id/', '/ko/', '/es/']
        for a in soup.find_all('a', href=True):
            href = a['href']
            full_url = urljoin(url, href)
            parsed = urlparse(full_url)
            if parsed.netloc.lower() != base_domain:
                continue
            lower_url = full_url.lower()
            if any((lang in lower_url for lang in language_patterns)):
                continue
            if any((blocked in lower_url for blocked in blocked_keywords)):
                continue
            if any((keyword in lower_url for keyword in priority_keywords)):
                if full_url not in seen:
                    seen.add(full_url)
                    links.append(full_url)
        if 'platform.openai.com' in base_domain:
            print('[Docs] OpenAI docs detected.')
            return ['https://platform.openai.com/docs/guides/function-calling', 'https://platform.openai.com/docs/guides/structured-outputs', 'https://platform.openai.com/docs/guides/retrieval', 'https://platform.openai.com/docs/guides/realtime', 'https://platform.openai.com/docs/guides/background', 'https://platform.openai.com/docs/guides/batch', 'https://platform.openai.com/docs/guides/embeddings']
        elif 'docs.anthropic.com' in base_domain:
            print('[Docs] Anthropic docs detected.')
            return ['https://docs.anthropic.com/en/docs/agents-and-tools/tool-use/overview', 'https://docs.anthropic.com/en/docs/build-with-claude/prompt-engineering/overview', 'https://docs.anthropic.com/en/docs/build-with-claude/computer-use', 'https://docs.anthropic.com/en/docs/build-with-claude/vision']
        elif 'docs.llamaindex.ai' in base_domain:
            print('[Docs] LlamaIndex docs detected.')
            return ['https://docs.llamaindex.ai/en/stable/module_guides/deploying/agents/', 'https://docs.llamaindex.ai/en/stable/module_guides/deploying/agents/tools/', 'https://docs.llamaindex.ai/en/stable/module_guides/deploying/agents/memory/', 'https://docs.llamaindex.ai/en/stable/module_guides/indexing/vector_store_index/']
        elif 'docs.langchain.com' in base_domain:
            return ['https://docs.langchain.com/oss/python/langgraph/workflows-agents', 'https://docs.langchain.com/oss/python/langgraph/add-memory', 'https://docs.langchain.com/oss/python/langchain/tools']
        elif 'docs.temporal.io' in base_domain:
            return ['https://docs.temporal.io/workflows', 'https://docs.temporal.io/workers', 'https://docs.temporal.io/production-deployment', 'https://docs.temporal.io/security']
        elif 'docs.docker.com' in base_domain:
            return ['https://docs.docker.com/engine/', 'https://docs.docker.com/compose/', 'https://docs.docker.com/security/']
        elif 'kubernetes.io' in base_domain:
            return ['https://kubernetes.io/docs/concepts/overview/components/', 'https://kubernetes.io/docs/concepts/architecture/', 'https://kubernetes.io/docs/concepts/security/']
        elif 'browserbase.com' in base_domain:
            return ['https://docs.browserbase.com/use-cases/agents', 'https://docs.browserbase.com/features/session-replay', 'https://docs.browserbase.com/features/proxies']
        elif 'qdrant.tech' in base_domain:
            return ['https://qdrant.tech/documentation/concepts/collections/', 'https://qdrant.tech/documentation/concepts/storage/', 'https://qdrant.tech/documentation/guides/optimization/']
        unique_links = list(dict.fromkeys(links))
        return unique_links[:8]

    def _learn_docs(self, url):
        normalized_url = self._normalize_source_url(url)
        if self._already_learned(normalized_url):
            print(f'[LearningEngine] Duplicate docs skipped instantly: {url}')
            return f'Skipped duplicate docs source: {url}'
        if normalized_url in self.failed_sources:
            print(f'[LearningEngine] Previously failed docs skipped: {url}')
            return f'Previously failed docs source skipped: {url}'
        try:
            print(f'[Docs] Fetching homepage: {url}')
            headers = {'User-Agent': 'Mozilla/5.0'}
            try:
                response = self._safe_request(url, timeout=20, headers=headers)
            except Exception:
                if 'qdrant' in url:
                    print('[Docs] Qdrant domain fallback triggered.')
                    url = 'https://qdrant.tech/documentation/'
                    response = self._safe_request(url, timeout=20, headers=headers)
                else:
                    raise
            raw_html = response.text
            from bs4 import BeautifulSoup
            from urllib.parse import urljoin
            soup = BeautifulSoup(raw_html, 'html.parser')
            important_links = self._discover_important_docs_pages(url, soup)
            print(f'[Docs] Found {len(important_links)} important pages')
            combined_content = ''
            for link in important_links:
                try:
                    print(f'[Docs] Crawling: {link}')
                    page = self._safe_request(link, timeout=20, headers=headers)
                    page_soup = BeautifulSoup(page.text, 'html.parser')
                    for tag in page_soup(['script', 'style', 'svg', 'nav', 'footer', 'header', 'noscript']):
                        tag.decompose()
                    text = page_soup.get_text(separator='\n', strip=True)
                    combined_content += f'\n\n=== PAGE: {link} ===\n'
                    combined_content += text[:6000]
                except Exception as e:
                    print(f'[Docs] Failed page crawl: {link} | {str(e)}')
            if len(combined_content) < 2000:
                print('[Docs] Primary crawl failed.')
                print('[Docs] Using Jina fallback on discovered pages...')
                fallback_content = ''
                target_pages = important_links if important_links else [url]
                for page_url in target_pages[:5]:
                    try:
                        print(f'[Docs] Jina fallback: {page_url}')
                        jina_url = 'https://r.jina.ai/http://' + page_url.replace('https://', '').replace('http://', '')
                        fallback_response = self._safe_request(jina_url, timeout=25, headers=headers)
                        if fallback_response.status_code != 200:
                            continue
                        page_text = fallback_response.text[:8000]
                        junk_signals = ['cookie settings', 'accept cookies', 'reject cookies', 'sign in', 'pricing', 'documentation home', 'table of contents', 'search docs']
                        junk_hits = sum((1 for signal in junk_signals if signal in page_text.lower()))
                        if junk_hits >= 3:
                            print(f'[Docs] Skipping junk page: {page_url}')
                            continue
                        fallback_content += f'\n\n=== PAGE: {page_url} ===\n'
                        fallback_content += page_text
                    except Exception as e:
                        print(f'[Docs] Jina fallback failed for {page_url}: {str(e)}')
                if fallback_content:
                    combined_content = fallback_content
            if len(combined_content) < 500:
                return f'Failed extracting useful docs from {url}'
            print('[Docs] Cleaning documentation content')
            cleaned_content = self._clean_docs_content(combined_content)
            if not cleaned_content:
                return f'No high-value documentation content found for {url}'
            print(f'[Docs] Cleaned content size: {len(cleaned_content)} chars')
            print('[Docs] Analyzing deep documentation')
            prompt = f"""\nYou are the Chief Architect of Nexora AI OS.\n\nYour job is NOT to summarize docs.\n\nYour job is to extract reusable engineering intelligence\nfrom documentation.\n\nVERY IMPORTANT:\n\nYou may infer reusable architectural patterns ONLY when:\n\n1. The documentation explicitly describes a workflow\n2. The documentation explains a system interaction\n3. The documentation shows tool usage patterns\n4. The documentation explains execution flow\n\nDO NOT invent infrastructure that isn't present.\n\nBAD:\n- Kubernetes clusters\n- microservices\n- distributed systems\n- enterprise cloud architecture\n\nunless docs explicitly mention them.\n\nGOOD inference examples:\n\nIf docs explain:\n- tool calling loops\nâ†’ return:\n"Iterative tool execution loop"\n\nIf docs explain:\n- prompt chaining\nâ†’ return:\n"Multi-step reasoning pipelines"\n\nIf docs explain:\n- computer use\nâ†’ return:\n"Browser automation layer"\n\nIf docs explain:\n- vision + tools\nâ†’ return:\n"Multimodal execution routing"\n\nConvert low-level implementation details into reusable patterns.\n\nDO NOT return raw API schema names.\n\nBAD:\nResponseFunctionCallArgumentsDeltaEvent\n\nGOOD:\nStreaming function execution updates\n\nReturn EXACTLY:\n\n1. Architecture\n2. Memory\n3. Tool Calling\n4. Orchestration\n5. API Design\n6. Scaling\n7. Reusable For Nexora\n8. Avoid\n\nIMPORTANT:\nIf documentation repeatedly mentions:\n\n- background jobs\n- batch processing\n- embeddings pipelines\n- retrieval systems\n- realtime infrastructure\n- structured outputs\n- async execution\n\nthese MUST appear in final output.\n\nPrioritize repeated architecture patterns over small API implementation details.\nIgnore raw schema definitions.\nIgnore event class names.\nIgnore SDK object names.\n{cleaned_content}\n"""
            chunk_size = 4500
            overlap = 500
            chunks = []
            start = 0
            while start < len(cleaned_content):
                end = start + chunk_size
                chunk = cleaned_content[start:end]
                chunks.append(chunk)
                start += chunk_size - overlap
            chunk_outputs = []
            for idx, chunk in enumerate(chunks, start=1):
                print(f'[Docs] Analyzing chunk {idx}/{len(chunks)}')
                chunk_prompt = prompt.replace(cleaned_content, chunk)
                chunk_result = self._safe_learning_llm(chunk_prompt)
                if chunk_result:
                    print(f'\n[Chunk Raw Output {idx}]')
                    print(chunk_result[:300])
                    print('-' * 50)
                    meaningful_signals = ['execution', 'pipeline', 'orchestrat', 'retrieval', 'embedding', 'tool call', 'agent', 'routing', 'memory', 'streaming', 'batch', 'async', 'structured output', 'vector', 'workflow', 'loop', 'chaining', 'multimodal', 'session', 'scheduler']
                    generic_noise = ['management system', 'different engines', 'handle different queries']
                    has_generic_noise = any((noise in chunk_result.lower() for noise in generic_noise))
                    has_signal = any((sig in chunk_result.lower() for sig in meaningful_signals))
                    has_structure = any(['- ' in chunk_result, '1.' in chunk_result, 'Architecture:' in chunk_result, 'Memory:' in chunk_result, 'Tool Calling:' in chunk_result, 'Orchestration:' in chunk_result])
                    meaningful_length = len(chunk_result.strip()) > 150
                    infra_garbage = ['load balancer', 'multiple nodes', 'failover', 'distributed cluster', 'kubernetes']
                    has_infra_garbage = any((x in chunk_result.lower() for x in infra_garbage))
                    consultant_garbage = ['reusable architecture', 'scalable framework', 'robust platform', 'flexible architecture', 'seamless integration', 'dynamic architecture']
                    has_consultant_garbage = any((x in chunk_result.lower() for x in consultant_garbage))
                    if has_signal and meaningful_length and (not has_infra_garbage) and (not has_generic_noise) and (not has_consultant_garbage):
                        chunk_outputs.append(chunk_result)
            if not chunk_outputs:
                print('[Docs] All chunks rejected.')
                retry_count = getattr(self, '_docs_retry_count', {})
                current_retries = retry_count.get(normalized_url, 0)
                if current_retries >= 2:
                    self.failed_sources.add(normalized_url)
                    print(f'[Docs] Permanently failed after retries: {url}')
                else:
                    retry_count[normalized_url] = current_retries + 1
                    self._docs_retry_count = retry_count
                    print(f'[Docs] Temporary failure. Retry count: {retry_count[normalized_url]}')
                return f'Failed analyzing docs: {url} (all chunks failed validation)'
            merge_prompt = f'\nMerge these documentation learnings into ONE final architecture output.\n\nSTRICT RULES:\n\n1. Keep only ideas explicitly repeated across chunks\n2. Merge semantically similar ideas into ONE bullet\n3. If two bullets mean same thing â†’ keep strongest version only\n4. Remove duplicates\n5. Remove generic filler\n6. Remove headings with no bullets\n7. Every section must contain actual implementation insights\n\nREJECT bullets containing words like:\n- reusable\n- flexible\n- scalable\n- robust\n- efficient\n- seamless\n- dynamic\n- factory\n\nunless tied to a specific implementation mechanism.\n\nRETURN FORMAT:\n\nArchitecture:\n- specific architecture pattern\n- specific architecture pattern\n\nMemory:\n- specific memory pattern\n\nTool Calling:\n- specific tool pattern\n\nOrchestration:\n- specific orchestration pattern\n\nAPI Design:\n- specific API pattern\n\nScaling:\n- specific scaling pattern\n\nReusable For Nexora:\n- direct implementation idea\n\nAvoid:\n- things Nexora should avoid copying\n\nDO NOT RETURN EMPTY HEADINGS\nDO NOT RETURN GENERIC TERMS LIKE:\n- Architecture\n- Memory\n- Tool Calling\n\nEvery bullet must reference an explicitly observed mechanism.\n\nGOOD:\n- Iterative agent execution loop\n- Tool registry abstraction\n- vector memory retrieval\n- async task execution\n\nBAD:\n- reusable architecture\n- scalable framework\n- seamless integration\n- robust platform\n- cohesive framework\n\nIf a bullet sounds like consultant language:\nREMOVE IT.\n\nChunk outputs:\n{chr(10).join(chunk_outputs)}\n'
            output = self._safe_learning_llm(merge_prompt)
            if not output:
                return f'Failed merge stage for {url}'
            output = self._normalize_docs_output(output)
            seen_lines = set()
            deduped_lines = []
            for line in output.split('\n'):
                normalized = line.strip().lower()
                if normalized in seen_lines:
                    continue
                seen_lines.add(normalized)
                deduped_lines.append(line)
            output = '\n'.join(deduped_lines)
            final_hallucinations = ['load balancing', 'multiple nodes', 'failover', 'distributed clusters', 'enterprise cloud', 'kubernetes cluster']
            clean_lines = []
            for line in output.split('\n'):
                if any((bad in line.lower() for bad in final_hallucinations)):
                    continue
                clean_lines.append(line)
            output = '\n'.join(clean_lines)
            final_lines = []
            lines = output.split('\n')
            for i, line in enumerate(lines):
                stripped = line.strip()
                if stripped.endswith(':'):
                    if i + 1 >= len(lines):
                        continue
                    next_line = lines[i + 1].strip()
                    if not next_line.startswith('-'):
                        continue
                final_lines.append(line)
            output = '\n'.join(final_lines)
            valid_sections = []
            current_section = None
            buffer = []
            for line in output.split('\n'):
                stripped = line.strip()
                if stripped.endswith(':'):
                    if current_section and buffer:
                        valid_sections.append(current_section)
                        valid_sections.extend(buffer)
                    current_section = stripped
                    buffer = []
                elif stripped.startswith('-'):
                    buffer.append(stripped)
            if current_section and buffer:
                valid_sections.append(current_section)
                valid_sections.extend(buffer)
            output = '\n'.join(valid_sections)
            bad_merge_patterns = ['i cannot analyze', 'insufficient information', 'not enough context', 'unable to determine']
            if any((pattern in output.lower() for pattern in bad_merge_patterns)):
                return f'Failed merge analysis for {url}'
            not_found_count = output.upper().count('NOT FOUND')
            if not_found_count >= 5:
                print('[Docs] Learning too shallow. Skipping memory storage.')
                return f'âš ï¸ Learned partial docs knowledge (not stored)\n\n{output}'
            self._store_learning(normalized_url, output, cleaned_content, source_type="web")
            return f'âœ… Deep learned from docs\n\n{output}'
        except Exception as e:
            return f'Failed learning docs: {str(e)}'

    @staticmethod
    def _github_connector():
        return GitHubConnector()

    @staticmethod
    def _split_github_repo(repo_name):
        parts = str(repo_name).strip().strip('/').split('/', 1)
        if len(parts) != 2:
            return None
        owner, repo = parts
        if not owner or not repo:
            return None
        return (owner, repo)

    def fetch_repo_readme(self, repo_name):
        parsed = self._split_github_repo(repo_name)
        if parsed is None:
            return ''
        owner, repo = parsed
        return self._github_connector().fetch_readme(owner, repo)

    def fetch_github_file(self, repo_name, file_path):
        parsed = self._split_github_repo(repo_name)
        if parsed is None:
            return ''
        owner, repo = parsed
        return self._github_connector().fetch_file(owner, repo, file_path)

    def fetch_github_folder(self, repo_name, folder_name):
        parsed = self._split_github_repo(repo_name)
        if parsed is None:
            return ''
        owner, repo = parsed
        return self._github_connector().fetch_folder(owner, repo, folder_name)

    def _safe_request(self, url, timeout=20, headers=None, retries=3):
        """
        Retry-safe wrapper for requests.get().
        Retries up to `retries` times on failure.
        """
        if headers is None:
            headers = {'User-Agent': 'Mozilla/5.0'}
        last_exc = None
        for attempt in range(1, retries + 1):
            try:
                response = requests.get(url, timeout=timeout, headers=headers, allow_redirects=True)
                if response.status_code == 404:
                    return response
                if response.status_code >= 500:
                    raise Exception(f'HTTP {response.status_code} for {url}')
                return response
            except Exception as e:
                last_exc = e
                print(f'[SafeRequest] Attempt {attempt}/{retries} failed for {url}: {str(e)}')
        raise last_exc

    def _compress_learning(self, lesson):
        """
        Compress repetitive learning into reusable architecture intelligence.
        Prevents MemoryHub bloat.
        """
        prompt = f'\n    You are compressing engineering intelligence for Nexora.\n\n    Remove:\n    - repetition\n    - duplicate ideas\n    - verbose explanations\n    - examples\n    - implementation fluff\n\n    Keep ONLY:\n\n    1. Architecture patterns\n    2. Memory patterns\n    3. Tool orchestration patterns\n    4. Reusable implementation ideas\n    5. Critical mistakes to avoid\n\n    Rules:\n    - max 15 bullet points\n    - highly compressed\n    - no repeated concepts\n    - no marketing language\n    - no explanations longer than 1 sentence\n\n    Learning:\n    {lesson}\n    '
        compressed = self._safe_learning_llm(prompt)
        if not compressed:
            print('[Compression] Compression failed.')
            return lesson
        if 'does not provide information' in compressed.lower():
            compressed = compressed.replace('The repository does not provide information on avoid specific implementation details or patterns.', '')
        if not compressed:
            print('[Compression] Empty compression result. Using original lesson.')
            return lesson
        bad_patterns = ['i apologize', 'unable to analyze', 'not enough information', 'generic summary', 'insufficient context', 'flexible architecture', 'scalable architecture', 'reusable architecture', 'robust platform', 'dynamic workflow', 'seamless integration']
        if any((pattern in compressed.lower() for pattern in bad_patterns)):
            print('[Compression] Bad compression output detected. Using original lesson.')
            return lesson
        if len(compressed.strip()) < 200:
            print('[Compression] Output too short. Using original lesson.')
            return lesson
        return compressed

    def _safe_learning_llm(self, prompt):
        try:
            result = safe_llm_call(prompt)
            if not result:
                return None
            return result
        except Exception as e:
            print(f'[LearningEngine] LLM failure: {str(e)}')
            return None

    def _normalize_source_url(self, url):
        """
        Aggressive normalization for duplicate detection.
        Converts documentation pages to root domains
        so same ecosystem isn't relearned repeatedly.
        """
        if not url:
            return ''
        url = url.lower().strip()
        if re.match(r'^(github|youtube|arxiv):', url):
            return url
        url = url.split('?')[0]
        url = url.split('#')[0]
        url = url.rstrip('/')
        parsed = urlparse(url)
        domain = parsed.netloc.replace('www.', '')
        path = parsed.path
        docs_domains = ['docs.llamaindex.ai', 'platform.openai.com', 'docs.anthropic.com', 'docs.langchain.com', 'docs.temporal.io', 'docs.docker.com', 'qdrant.tech', 'kubernetes.io', 'docs.browserbase.com', 'developer.android.com', 'firebase.google.com', 'docs.aws.amazon.com', 'learn.microsoft.com', 'stripe.com', 'fastapi.tiangolo.com']
        if any((d in domain for d in docs_domains)):
            return domain
        if 'github.com' in domain:
            parts = path.strip('/').split('/')
            if len(parts) >= 2:
                return f'github.com/{parts[0]}/{parts[1]}'
        if 'youtube.com' in domain:
            match = re.search('[?&]v=([^&]+)', url)
            if match:
                return f'youtube:{match.group(1)}'
            return domain
        if 'youtu.be' in domain:
            video_id = path.strip('/')
            if video_id:
                return f'youtube:{video_id}'
            match = re.search('(v=|youtu\\.be/)([a-zA-Z0-9_-]+)', url)
            if match:
                return f'youtube:{match.group(2)}'
        if 'arxiv.org' in domain:
            match = re.search('abs/([0-9\\.]+)', url)
            if match:
                return f'arxiv:{match.group(1)}'
        return f'{domain}{path}'

    def _already_learned(self, source):
        """
        Prevent duplicate learning storage.
        """
        if not self.knowledge_engine:
            return False
        normalized_source = self._normalize_source_url(source)
        if hasattr(self.knowledge_engine, 'learned_sources'):
            if normalized_source in self.knowledge_engine.learned_sources:
                print(f'[Persistent Duplicate] {normalized_source}')
                return True
        existing = []
        if hasattr(self.knowledge_engine, 'knowledge'):
            existing.extend(self.knowledge_engine.knowledge)
        if hasattr(self.knowledge_engine, 'memory_store'):
            existing.extend(self.knowledge_engine.memory_store)
        if hasattr(self.knowledge_engine, 'pending_learning'):
            existing.extend(self.knowledge_engine.pending_learning)
        for item in existing:
            possible_fields = [item.get('source', ''), item.get('url', ''), item.get('original_source', ''), item.get('normalized_source', '')]
            for field in possible_fields:
                if not field:
                    continue
                normalized_existing = self._normalize_source_url(field)
                if normalized_existing == normalized_source:
                    print(f'[Duplicate Detection] Match found:\nIncoming: {normalized_source}\nExisting: {normalized_existing}')
                    return True
        return False

    def _store_learning(self, source, lesson, source_content, source_type=None):
        """
        Converge legacy learning output into the canonical learning spine.

        Legacy LLM extraction remains responsible for producing the
        extracted lesson. The canonical learning pipeline is responsible
        for candidate/evidence construction, evaluation, and staging.

        This method has no direct pending_learning persistence and no
        promotion authority.
        """
        if not lesson:
            print('[LearningEngine] Empty lesson received.')
            return False
        source_text = str(source_content or '').strip()
        claim_text = str(lesson or '').strip()
        if not source_text:
            print(f'[LearningEngine] Empty source content rejected: {source}')
            return False
        if not claim_text:
            print(f'[LearningEngine] Empty extracted lesson rejected: {source}')
            return False
        lesson_lower = claim_text.lower()
        contradiction_terms = ['microservices', 'kubernetes', 'load balancer', 'distributed cluster', 'ci/cd pipelines', 'dependency injection']
        if any((x in lesson_lower for x in contradiction_terms)):
            print(f'[LearningEngine] Contradiction detected: {source}')
            return False
        infra_noise = ['kubernetes cluster', 'control plane', 'worker nodes', 'etcd', 'kube-apiserver', 'kube-proxy']
        infra_hits = sum((1 for item in infra_noise if item in lesson_lower))
        if infra_hits >= 3:
            print(f'[LearningEngine] Infra-heavy learning rejected: {source}')
            return False
        bad_patterns = ['i apologize', 'unable to analyze', 'not enough information', 'failed fetching', 'could not retrieve', 'without additional context', 'cannot access the content', 'i do not have direct access', 'video summary unavailable', 'based on the provided documentation', 'no specific architectural patterns identified', 'no specific memory-related patterns identified', 'no specific tool calling patterns identified', 'no specific orchestration patterns identified', 'it is not possible to generate', 'lack of explicit information', 'likely uses', 'likely follows', 'could use', 'could be used', 'might use', 'typically uses', 'recommended architecture', 'best practice architecture', 'modular architecture pattern', 'microservices architecture', 'distributed architecture']
        if any((pattern in lesson_lower for pattern in bad_patterns)):
            print(f'[LearningEngine] Rejected hallucinated learning: {source}')
            return False
        compressed_lesson = self._compress_learning(claim_text)
        if not compressed_lesson:
            print(f'[LearningEngine] Compression failed: {source}')
            return False
        compressed_lower = compressed_lesson.lower()
        if any((pattern in compressed_lower for pattern in bad_patterns)):
            print(
                f'[LearningEngine] Compression output rejected; '
                f'retaining validated lesson: {source}'
            )
            compressed_lesson = claim_text
        try:
            from core.learning.learning_pipeline import LearningPipeline
            normalized_source = self._normalize_source_url(source)
            raw_source = str(source or '').strip()
            source_markers = (
                raw_source.lower(),
                normalized_source.lower(),
            )
            if source_type is None:
                if any('github' in value for value in source_markers):
                    source_type = 'github'
                elif any('youtube' in value for value in source_markers):
                    source_type = 'youtube'
                elif any('arxiv' in value for value in source_markers):
                    source_type = 'arxiv'
                else:
                    source_type = 'web'
            pipeline = LearningPipeline()
            candidates = pipeline.extract_knowledge_candidates(source_type=source_type, source_url=normalized_source, title=str(source), metadata={'legacy_learning_engine': True, 'legacy_extracted_lesson': compressed_lesson, 'legacy_extraction_role': 'prior_hint_only', 'legacy_source': str(source)}, content=source_text, source_locator=normalized_source)
            if not candidates:
                print(f'[LearningEngine] No canonical candidates produced: {source}')
                return False
            evaluations = pipeline.evaluate_knowledge_candidates(candidates)
            eligible = tuple(
                (candidate, evaluation)
                for candidate, evaluation in zip(candidates, evaluations)
                if getattr(evaluation, 'decision', None)
                in ('accepted', 'needs_review')
            )
            stageable = [candidate for candidate, _ in eligible]
            if not stageable:
                print(f'[LearningEngine] Canonical evaluation rejected learning: {source}')
                return False
            staged = pipeline.stage_knowledge_candidates(
                stageable,
                evaluations=[evaluation for _, evaluation in eligible],
            )
            if not staged:
                print(f'[LearningEngine] Canonical staging produced no entries: {source}')
                return False
            print(f'[LearningEngine] Legacy learning converged | Source: {normalized_source} | Candidates: {len(candidates)} | Staged: {len(staged)}')
            return True
        except Exception as e:
            print(f'[LearningEngine] Structured convergence failed: {e}')
            return False

