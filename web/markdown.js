function escapeHtml(value) {
  return String(value || "").replace(/[&<>"']/g, (ch) => ({
    "&": "&amp;",
    "<": "&lt;",
    ">": "&gt;",
    '"': "&quot;",
    "'": "&#39;",
  }[ch]));
}

function safeHref(url) {
  const href = String(url || "").trim();
  if (/^https?:\/\//i.test(href)) return href;
  return "";
}

function renderInline(text) {
  let out = escapeHtml(text);
  out = out.replace(/`([^`]+)`/g, "<code>$1</code>");
  out = out.replace(/\*\*([^*]+)\*\*/g, "<strong>$1</strong>");
  out = out.replace(/__([^_]+)__/g, "<strong>$1</strong>");
  out = out.replace(/(^|[^*])\*([^*\n]+)\*/g, "$1<em>$2</em>");
  out = out.replace(/(^|[^_])_([^_\n]+)_/g, "$1<em>$2</em>");
  out = out.replace(/\[([^\]]+)\]\(([^)]+)\)/g, (_, label, url) => {
    const href = safeHref(url.replace(/&amp;/g, "&"));
    if (!href) return label;
    return `<a href="${escapeHtml(href)}" target="_blank" rel="noopener noreferrer">${label}</a>`;
  });
  return out;
}

function flushList(items, ordered) {
  if (!items.length) return "";
  const tag = ordered ? "ol" : "ul";
  return `<${tag}>${items.map((item) => `<li>${renderInline(item)}</li>`).join("")}</${tag}>`;
}

export function renderMarkdown(src) {
  const text = String(src || "").replace(/\r\n/g, "\n").trim();
  if (!text) return "";
  const lines = text.split("\n");
  const html = [];
  let para = [];
  let list = [];
  let ordered = false;
  let inCode = false;
  let code = [];

  const flushPara = () => {
    if (!para.length) return;
    html.push(`<p>${para.map(renderInline).join("<br />")}</p>`);
    para = [];
  };
  const flushCurList = () => {
    if (!list.length) return;
    html.push(flushList(list, ordered));
    list = [];
  };

  for (const line of lines) {
    if (line.trim().startsWith("```")) {
      flushPara();
      flushCurList();
      if (inCode) {
        html.push(`<pre><code>${escapeHtml(code.join("\n"))}</code></pre>`);
        code = [];
        inCode = false;
      } else {
        inCode = true;
      }
      continue;
    }
    if (inCode) {
      code.push(line);
      continue;
    }
    const heading = /^(#{1,3})\s+(.+)$/.exec(line);
    if (heading) {
      flushPara();
      flushCurList();
      const level = heading[1].length;
      html.push(`<h${level}>${renderInline(heading[2])}</h${level}>`);
      continue;
    }
    const ul = /^\s*[-*]\s+(.+)$/.exec(line);
    const ol = /^\s*\d+\.\s+(.+)$/.exec(line);
    if (ul || ol) {
      flushPara();
      const nextOrdered = Boolean(ol);
      if (list.length && ordered !== nextOrdered) flushCurList();
      ordered = nextOrdered;
      list.push((ul || ol)[1]);
      continue;
    }
    if (!line.trim()) {
      flushPara();
      flushCurList();
      html.push('<div class="md-blank" aria-hidden="true"></div>');
      continue;
    }
    flushCurList();
    para.push(line);
  }
  if (inCode) html.push(`<pre><code>${escapeHtml(code.join("\n"))}</code></pre>`);
  flushPara();
  flushCurList();
  return html.join("");
}
