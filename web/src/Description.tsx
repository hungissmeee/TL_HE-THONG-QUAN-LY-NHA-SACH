import { createElement, memo, type ReactNode } from "react";
import "./description.css";

const tags = { "**": "strong", "*": "em", "++": "u", "~~": "s" } as const;
export type Mark = keyof typeof tags;
export const listPrefix = /^(-|\d{1,9}\.)[ \t]+/;

// Only the four fixed tags above can become elements. Keep pasted HTML and unmatched marks as text.
function inline(text: string) {
  const stack: { mark: Mark; children: ReactNode[] }[] = [];
  const result: ReactNode[] = [];
  const current = () => stack[stack.length - 1];
  const append = (node: ReactNode) => (current()?.children ?? result).push(node);
  let offset = 0;
  for (const match of text.matchAll(/\\[\\*+~-]|\*{1,3}|\+\+|~~/g)) {
    const start = match.index!;
    if (start > offset) append(text.slice(offset, start));
    let token = match[0];
    offset = start + token.length;
    if (token.startsWith("\\")) {
      append(token.slice(1));
      continue;
    }
    // Leave dimensions such as 20*15*3 alone.
    if (token === "*" && /\d/.test(text[start - 1]) && /\d/.test(text[offset])) {
      append(token);
      continue;
    }
    // Three stars can open both styles or close them in reverse order.
    while (token) {
      const top = current();
      if (top && token.startsWith(top.mark) && top.children.length && !/\s/.test(text[start - 1])) {
        stack.pop();
        append(createElement(tags[top.mark], { key: offset + top.mark }, top.children));
        token = token.slice(top.mark.length);
      } else {
        const mark = (token === "***" ? "**" : token) as Mark;
        if (offset === text.length || /\s/.test(text[offset]) || stack.some(frame => frame.mark === mark)) {
          append(token);
          break;
        }
        stack.push({ mark, children: [] });
        token = token.slice(mark.length);
      }
    }
  }
  if (offset < text.length) append(text.slice(offset));
  while (stack.length) {
    const frame = stack.pop()!;
    append(frame.mark);
    for (const child of frame.children) append(child);
  }
  return result;
}

export const Description = memo(function Description({ text, className = "" }: { text: string; className?: string }) {
  const blocks: ReactNode[] = [];
  const lines = text.replace(/\r\n?/g, "\n").split("\n");
  const kind = (line: string) => {
    const prefix = line.match(listPrefix);
    return prefix ? prefix[1] === "-" ? "ul" : "ol" : null;
  };
  for (let i = 0; i < lines.length;) {
    const start = i;
    const List = kind(lines[i]);
    while (i < lines.length && kind(lines[i]) === List) i++;
    const group = lines.slice(start, i);
    if (List) {
      blocks.push(<List key={start} start={List === "ol" ? parseInt(group[0], 10) : undefined}>
        {group.map((line, index) => <li key={index}>{inline(line.replace(listPrefix, ""))}</li>)}
      </List>);
    } else {
      blocks.push(<div key={start}>{inline(group.join("\n"))}</div>);
    }
  }
  return <div className={"formatted-description " + className}>{blocks}</div>;
});
