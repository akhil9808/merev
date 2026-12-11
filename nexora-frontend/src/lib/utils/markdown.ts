/**
 * Safe, dependency-free Markdown & prose-HTML parser for MEREV Assistant messages.
 * Produces structured AST nodes for React rendering without dangerouslySetInnerHTML.
 */

export type InlineToken =
  | { type: "text"; value: string }
  | { type: "bold"; value: string }
  | { type: "italic"; value: string }
  | { type: "code"; value: string }
  | { type: "link"; label: string; href: string };

export type MarkdownBlock =
  | { type: "code"; lang: string; code: string }
  | { type: "heading"; level: 1 | 2 | 3 | 4; content: string }
  | { type: "blockquote"; lines: string[] }
  | { type: "list"; ordered: boolean; items: Array<{ indent: number; content: string }> }
  | { type: "table"; headers: string[]; rows: string[][] }
  | { type: "hr" }
  | { type: "paragraph"; content: string };

const SAFE_URL_RE = /^(https?:\/\/|\/(?!\/))/i;

/**
 * Cleans stray HTML tags and common HTML entities from external web snippets
 * in prose text, without touching code blocks or inline code spans.
 */
export function cleanProseHtml(text: string): string {
  if (!text) return "";
  // Decode common entities first so escaped tags like &lt;/p&gt; &lt;h1 id="1a76"&gt; are also stripped
  let cleaned = text
    .replace(/&nbsp;/gi, " ")
    .replace(/&amp;/gi, "&")
    .replace(/&quot;/gi, '"')
    .replace(/&#39;|&apos;/gi, "'")
    .replace(/&lt;/gi, "<")
    .replace(/&gt;/gi, ">")
    .replace(/<!--[\s\S]*?-->/g, "")
    .replace(/<br\s*\/?>/gi, " ");

  // Bounded multi-pass strip handles malformed nested tags such as <<script>script>
  for (let pass = 0; pass < 3; pass += 1) {
    const next = cleaned.replace(/<\/?[a-zA-Z][a-zA-Z0-9-]*(?:\s+[^<>]*)?\/?>/g, "");
    if (next === cleaned) break;
    cleaned = next;
  }

  return cleaned.replace(/[ \t]{2,}/g, " ");
}

/**
 * Validates that a Markdown link URL uses a safe scheme (http, https, or single-slash relative /).
 */
export function isSafeHref(url: string): boolean {
  const trimmed = (url || "").trim();
  if (!trimmed || /[\u0000-\u001F\u007F]/.test(trimmed)) return false;
  return SAFE_URL_RE.test(trimmed);
}

/**
 * Parses inline Markdown tokens (`code`, **bold**, *italic*, [label](url)) safely.
 */
export function parseInlineMarkdown(raw: string): InlineToken[] {
  const tokens: InlineToken[] = [];
  // Match inline code first so HTML/markdown inside backticks stays literal
  const inlineRegex = /(`[^`]+`|\*\*[^*]+\*\*|\*[^*\n]+\*|\[([^\]]+)\]\(([^)\s]+)\))/g;
  let lastIdx = 0;
  let match: RegExpExecArray | null;

  while ((match = inlineRegex.exec(raw)) !== null) {
    if (match.index > lastIdx) {
      const plain = cleanProseHtml(raw.slice(lastIdx, match.index));
      if (plain) tokens.push({ type: "text", value: plain });
    }

    const full = match[0];
    if (full.startsWith("`") && full.endsWith("`")) {
      tokens.push({ type: "code", value: full.slice(1, -1) });
    } else if (full.startsWith("**") && full.endsWith("**")) {
      tokens.push({ type: "bold", value: cleanProseHtml(full.slice(2, -2)) });
    } else if (full.startsWith("*") && full.endsWith("*")) {
      tokens.push({ type: "italic", value: cleanProseHtml(full.slice(1, -1)) });
    } else if (match[2] !== undefined && match[3] !== undefined) {
      const label = cleanProseHtml(match[2]);
      const href = match[3].trim();
      if (isSafeHref(href)) {
        tokens.push({ type: "link", label, href });
      } else {
        tokens.push({ type: "text", value: `${label} (${cleanProseHtml(href)})` });
      }
    }

    lastIdx = match.index + full.length;
  }

  if (lastIdx < raw.length) {
    const tail = cleanProseHtml(raw.slice(lastIdx));
    if (tail) tokens.push({ type: "text", value: tail });
  }

  return tokens.length > 0 ? tokens : [{ type: "text", value: cleanProseHtml(raw) }];
}

function splitTableRow(line: string): string[] {
  const trimmed = line.trim().replace(/^\|/, "").replace(/\|$/, "");
  return trimmed.split("|").map((cell) => cell.trim());
}

function isTableSeparator(line: string): boolean {
  const trimmed = line.trim();
  if (!trimmed.includes("|")) return false;
  const cells = splitTableRow(trimmed);
  return cells.length > 0 && cells.every((c) => /^:?-{3,}:?$/.test(c));
}

function parseProseBlocks(prose: string): MarkdownBlock[] {
  const blocks: MarkdownBlock[] = [];
  const lines = prose.split(/\r?\n/);
  let i = 0;

  while (i < lines.length) {
    const line = lines[i];
    const trimmed = line.trim();

    if (!trimmed) {
      i++;
      continue;
    }

    // Horizontal rule
    if (/^(-{3,}|\*{3,})$/.test(trimmed)) {
      blocks.push({ type: "hr" });
      i++;
      continue;
    }

    // Headings (# to ####)
    const headingMatch = trimmed.match(/^(#{1,4})\s+(.+)$/);
    if (headingMatch) {
      const level = headingMatch[1].length as 1 | 2 | 3 | 4;
      blocks.push({ type: "heading", level, content: headingMatch[2].trim() });
      i++;
      continue;
    }

    // Markdown table (header row + separator row)
    if (trimmed.includes("|") && i + 1 < lines.length && isTableSeparator(lines[i + 1])) {
      const headers = splitTableRow(trimmed);
      i += 2;
      const rows: string[][] = [];
      while (i < lines.length && lines[i].trim().includes("|") && lines[i].trim() !== "") {
        rows.push(splitTableRow(lines[i]));
        i++;
      }
      blocks.push({ type: "table", headers, rows });
      continue;
    }

    // Blockquote (> ...)
    if (/^\s*>\s?/.test(line)) {
      const quoteLines: string[] = [];
      while (i < lines.length && /^\s*>\s?/.test(lines[i])) {
        quoteLines.push(lines[i].replace(/^\s*>\s?/, ""));
        i++;
      }
      blocks.push({ type: "blockquote", lines: quoteLines });
      continue;
    }

    // Unordered or ordered list
    const ulMatch = line.match(/^(\s*)[-*]\s+(.+)$/);
    const olMatch = line.match(/^(\s*)\d+\.\s+(.+)$/);
    if (ulMatch || olMatch) {
      const ordered = Boolean(olMatch && !ulMatch);
      const items: Array<{ indent: number; content: string }> = [];
      while (i < lines.length) {
        const cur = lines[i];
        const mUl = cur.match(/^(\s*)[-*]\s+(.+)$/);
        const mOl = cur.match(/^(\s*)\d+\.\s+(.+)$/);
        const m = mUl || mOl;
        if (!m) break;
        items.push({ indent: Math.floor(m[1].length / 2), content: m[2].trim() });
        i++;
      }
      blocks.push({ type: "list", ordered, items });
      continue;
    }

    // Paragraph (collect contiguous non-special lines)
    const paraLines: string[] = [];
    while (i < lines.length) {
      const cur = lines[i];
      const curTrim = cur.trim();
      if (
        !curTrim ||
        /^(-{3,}|\*{3,})$/.test(curTrim) ||
        /^(#{1,4})\s+/.test(curTrim) ||
        /^\s*>\s?/.test(cur) ||
        /^(\s*)[-*]\s+/.test(cur) ||
        /^(\s*)\d+\.\s+/.test(cur) ||
        (curTrim.includes("|") && i + 1 < lines.length && isTableSeparator(lines[i + 1]))
      ) {
        break;
      }
      paraLines.push(cur);
      i++;
    }
    if (paraLines.length > 0) {
      blocks.push({ type: "paragraph", content: paraLines.join("\n") });
    }
  }

  return blocks;
}

/**
 * Parses a full assistant message into fenced code blocks and structured Markdown blocks.
 */
export function parseMarkdownBlocks(content: string): MarkdownBlock[] {
  if (!content) return [];
  const codeBlockRegex = /```([a-zA-Z0-9_-]*)\r?\n([\s\S]*?)```/g;
  const blocks: MarkdownBlock[] = [];
  let lastIndex = 0;
  let match: RegExpExecArray | null;

  while ((match = codeBlockRegex.exec(content)) !== null) {
    const proseBefore = content.slice(lastIndex, match.index);
    if (proseBefore.trim()) {
      blocks.push(...parseProseBlocks(proseBefore));
    }
    blocks.push({
      type: "code",
      lang: match[1] || "code",
      code: match[2],
    });
    lastIndex = match.index + match[0].length;
  }

  const remaining = content.slice(lastIndex);
  if (remaining.trim()) {
    blocks.push(...parseProseBlocks(remaining));
  }

  return blocks;
}
