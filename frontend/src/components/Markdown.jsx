import { Fragment } from "react";

function safeUrl(url) {
  const trimmed = String(url || "").trim();
  return /^(https?:|mailto:|\/)/i.test(trimmed) ? trimmed : null;
}

function renderInline(text, keyPrefix = "i") {
  const nodes = [];
  let remaining = String(text || "");
  let index = 0;
  const pattern = /(`([^`]+)`)|(\*\*([^*]+)\*\*)|(__([^_]+)__)|(\*([^*\n]+)\*)|(_([^_\n]+)_)|(\[([^\]]+)\]\(([^)\s]+)\))/;
  while (remaining) {
    const match = pattern.exec(remaining);
    if (!match) {
      nodes.push(remaining);
      break;
    }
    if (match.index > 0) nodes.push(remaining.slice(0, match.index));
    const token = match[0];
    const key = `${keyPrefix}-${index++}`;
    if (match[2] !== undefined) {
      nodes.push(
        <code key={key} className="rounded bg-surface px-1 py-0.5 font-mono text-[0.82em]">
          {match[2]}
        </code>,
      );
    } else if (match[4] !== undefined) {
      nodes.push(<strong key={key}>{renderInline(match[4], key)}</strong>);
    } else if (match[6] !== undefined) {
      nodes.push(<strong key={key}>{renderInline(match[6], key)}</strong>);
    } else if (match[8] !== undefined) {
      nodes.push(<em key={key}>{renderInline(match[8], key)}</em>);
    } else if (match[10] !== undefined) {
      nodes.push(<em key={key}>{renderInline(match[10], key)}</em>);
    } else if (match[12] !== undefined) {
      const href = safeUrl(match[13]);
      nodes.push(
        href ? (
          <a key={key} className="link-quiet font-medium" href={href} target="_blank" rel="noreferrer">
            {match[12]}
          </a>
        ) : (
          match[12]
        ),
      );
    }
    remaining = remaining.slice(match.index + token.length);
  }
  return nodes;
}

function isBlockStart(lines, index) {
  const line = lines[index] || "";
  return (
    /^\s*```/.test(line) ||
    /^\s*#{1,6}\s+/.test(line) ||
    /^\s*([-*_])\s*(\1\s*){2,}$/.test(line) ||
    /^\s*>\s?/.test(line) ||
    /^\s*[-*+]\s+/.test(line) ||
    /^\s*\d+[.)]\s+/.test(line) ||
    (/^\s*\|.*\|\s*$/.test(line) &&
      index + 1 < lines.length &&
      /^\s*\|?\s*:?-{2,}:?\s*(\|\s*:?-{2,}:?\s*)+\|?\s*$/.test(lines[index + 1]))
  );
}

function parseBlocks(content) {
  const lines = String(content || "").replace(/\r\n/g, "\n").split("\n");
  const blocks = [];
  let i = 0;
  while (i < lines.length) {
    const line = lines[i];
    if (!line.trim()) {
      i += 1;
      continue;
    }
    const fence = line.match(/^\s*```([\w+-]*)\s*$/);
    if (fence) {
      const codeLines = [];
      i += 1;
      while (i < lines.length && !/^\s*```\s*$/.test(lines[i])) {
        codeLines.push(lines[i]);
        i += 1;
      }
      if (i < lines.length) i += 1;
      blocks.push({ type: "code", lang: fence[1] || "", text: codeLines.join("\n") });
      continue;
    }
    const heading = line.match(/^\s*(#{1,6})\s+(.*)$/);
    if (heading) {
      blocks.push({
        type: "heading",
        level: heading[1].length,
        text: heading[2].replace(/\s+#+\s*$/, ""),
      });
      i += 1;
      continue;
    }
    if (/^\s*([-*_])\s*(\1\s*){2,}$/.test(line)) {
      blocks.push({ type: "hr" });
      i += 1;
      continue;
    }
    if (/^\s*>\s?/.test(line)) {
      const quote = [];
      while (i < lines.length && /^\s*>\s?/.test(lines[i])) {
        quote.push(lines[i].replace(/^\s*>\s?/, ""));
        i += 1;
      }
      blocks.push({ type: "quote", text: quote.join("\n") });
      continue;
    }
    if (/^\s*[-*+]\s+/.test(line)) {
      const items = [];
      while (i < lines.length && /^\s*[-*+]\s+/.test(lines[i])) {
        items.push(lines[i].replace(/^\s*[-*+]\s+/, ""));
        i += 1;
        while (i < lines.length && lines[i].trim() && /^\s{2,}\S/.test(lines[i]) && !/^\s*[-*+]\s+/.test(lines[i])) {
          items[items.length - 1] += ` ${lines[i].trim()}`;
          i += 1;
        }
      }
      blocks.push({ type: "ul", items });
      continue;
    }
    if (/^\s*\d+[.)]\s+/.test(line)) {
      const items = [];
      while (i < lines.length && /^\s*\d+[.)]\s+/.test(lines[i])) {
        items.push(lines[i].replace(/^\s*\d+[.)]\s+/, ""));
        i += 1;
        while (i < lines.length && lines[i].trim() && /^\s{2,}\S/.test(lines[i]) && !/^\s*\d+[.)]\s+/.test(lines[i])) {
          items[items.length - 1] += ` ${lines[i].trim()}`;
          i += 1;
        }
      }
      blocks.push({ type: "ol", items });
      continue;
    }
    if (
      /^\s*\|.*\|\s*$/.test(line) &&
      i + 1 < lines.length &&
      /^\s*\|?\s*:?-{2,}:?\s*(\|\s*:?-{2,}:?\s*)+\|?\s*$/.test(lines[i + 1])
    ) {
      const splitRow = (row) =>
        row.trim().replace(/^\|/, "").replace(/\|$/, "").split("|").map((cell) => cell.trim());
      const header = splitRow(line);
      i += 2;
      const rows = [];
      while (i < lines.length && /^\s*\|.*\|\s*$/.test(lines[i])) {
        rows.push(splitRow(lines[i]));
        i += 1;
      }
      blocks.push({ type: "table", header, rows });
      continue;
    }
    const paragraph = [];
    while (i < lines.length && lines[i].trim() && !isBlockStart(lines, i)) {
      paragraph.push(lines[i].trim());
      i += 1;
    }
    if (paragraph.length) {
      blocks.push({ type: "p", text: paragraph.join("\n") });
    } else {
      i += 1;
    }
  }
  return blocks;
}

function renderTextLines(text, keyPrefix) {
  return String(text || "")
    .split("\n")
    .map((line, index) => (
      <Fragment key={`${keyPrefix}-l${index}`}>
        {index > 0 ? <br /> : null}
        {renderInline(line, `${keyPrefix}-l${index}`)}
      </Fragment>
    ));
}

export default function Markdown({ content, className = "" }) {
  const blocks = parseBlocks(content);
  if (!blocks.length) return null;
  return (
    <div className={`space-y-2 leading-relaxed ${className}`}>
      {blocks.map((block, blockIndex) => {
        const key = `b-${blockIndex}`;
        if (block.type === "heading") {
          const size =
            block.level <= 1
              ? "text-base font-semibold"
              : block.level === 2
                ? "text-[0.98rem] font-semibold"
                : "text-sm font-semibold";
          return (
            <p className={`${size} pt-1`} key={key}>
              {renderInline(block.text, key)}
            </p>
          );
        }
        if (block.type === "hr") {
          return <hr className="border-line" key={key} />;
        }
        if (block.type === "code") {
          return (
            <pre
              className="overflow-x-auto rounded border border-line bg-surface p-2.5 font-mono text-xs leading-relaxed"
              key={key}
            >
              <code>{block.text}</code>
            </pre>
          );
        }
        if (block.type === "quote") {
          return (
            <blockquote className="border-l-2 border-accent pl-3 text-soft" key={key}>
              {renderTextLines(block.text, key)}
            </blockquote>
          );
        }
        if (block.type === "ul") {
          return (
            <ul className="list-disc space-y-1 pl-5" key={key}>
              {block.items.map((item, itemIndex) => (
                <li key={`${key}-${itemIndex}`}>{renderInline(item, `${key}-${itemIndex}`)}</li>
              ))}
            </ul>
          );
        }
        if (block.type === "ol") {
          return (
            <ol className="list-decimal space-y-1 pl-5" key={key}>
              {block.items.map((item, itemIndex) => (
                <li key={`${key}-${itemIndex}`}>{renderInline(item, `${key}-${itemIndex}`)}</li>
              ))}
            </ol>
          );
        }
        if (block.type === "table") {
          return (
            <div className="my-2 overflow-x-auto" key={key}>
              <table className="w-full border-collapse text-xs">
                <thead>
                  <tr className="border-b border-line text-left">
                    {block.header.map((cell, cellIndex) => (
                      <th className="py-1.5 pr-3 font-semibold" key={`${key}-h-${cellIndex}`}>
                        {renderInline(cell, `${key}-h-${cellIndex}`)}
                      </th>
                    ))}
                  </tr>
                </thead>
                <tbody>
                  {block.rows.map((row, rowIndex) => (
                    <tr className="border-b border-line" key={`${key}-r-${rowIndex}`}>
                      {row.map((cell, cellIndex) => (
                        <td className="py-1.5 pr-3 align-top" key={`${key}-r-${rowIndex}-c-${cellIndex}`}>
                          {renderInline(cell, `${key}-r-${rowIndex}-c-${cellIndex}`)}
                        </td>
                      ))}
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          );
        }
        return (
          <p key={key}>{renderTextLines(block.text, key)}</p>
        );
      })}
    </div>
  );
}
