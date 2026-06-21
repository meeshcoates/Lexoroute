import type { ReactNode } from 'react'

interface Props {
  text: string
  className?: string
  style?: React.CSSProperties
}

type InlineToken =
  | { kind: 'text'; value: string }
  | { kind: 'strong'; value: string }
  | { kind: 'em'; value: string }
  | { kind: 'code'; value: string }

function parseInline(text: string): InlineToken[] {
  const tokens: InlineToken[] = []
  const pattern = /(\*\*[^*]+\*\*|\*[^*]+\*|`[^`]+`)/g
  let last = 0

  for (const match of text.matchAll(pattern)) {
    const index = match.index ?? 0
    if (index > last) tokens.push({ kind: 'text', value: text.slice(last, index) })

    const raw = match[0]
    if (raw.startsWith('**')) {
      tokens.push({ kind: 'strong', value: raw.slice(2, -2) })
    } else if (raw.startsWith('*')) {
      tokens.push({ kind: 'em', value: raw.slice(1, -1) })
    } else {
      tokens.push({ kind: 'code', value: raw.slice(1, -1) })
    }
    last = index + raw.length
  }

  if (last < text.length) tokens.push({ kind: 'text', value: text.slice(last) })
  return tokens
}

function renderInline(text: string): ReactNode {
  return parseInline(text).map((token, index) => {
    if (token.kind === 'strong') {
      return <strong key={index} style={{ color: '#f1ece2', fontWeight: 650 }}>{token.value}</strong>
    }
    if (token.kind === 'em') {
      return <em key={index} style={{ color: '#d7c39a', fontStyle: 'italic' }}>{token.value}</em>
    }
    if (token.kind === 'code') {
      return (
        <code
          key={index}
          className="px-1 py-0.5 rounded"
          style={{ background: '#0a1512', color: '#d7c39a', fontSize: '0.92em' }}
        >
          {token.value}
        </code>
      )
    }
    return token.value
  })
}

export function MarkdownText({ text, className, style }: Props) {
  const blocks = text
    .split(/\n{2,}/)
    .map((block) => block.trim())
    .filter(Boolean)

  return (
    <div className={className} style={style}>
      {blocks.map((block, index) => {
        if (block.startsWith('### ')) {
          return (
            <h3 key={index} className="mt-4 first:mt-0 mb-2 text-base font-semibold" style={{ color: '#f1ece2' }}>
              {renderInline(block.slice(4))}
            </h3>
          )
        }
        if (block.startsWith('## ')) {
          return (
            <h2 key={index} className="mt-5 first:mt-0 mb-2 text-lg font-semibold" style={{ color: '#f1ece2' }}>
              {renderInline(block.slice(3))}
            </h2>
          )
        }
        if (block.startsWith('# ')) {
          return (
            <h1 key={index} className="mt-5 first:mt-0 mb-3 text-xl font-semibold" style={{ color: '#f1ece2' }}>
              {renderInline(block.slice(2))}
            </h1>
          )
        }
        if (block.split('\n').every((line) => /^[-*]\s+/.test(line.trim()))) {
          return (
            <ul key={index} className="my-3 list-disc pl-5 space-y-1">
              {block.split('\n').map((line, itemIndex) => (
                <li key={itemIndex}>{renderInline(line.trim().replace(/^[-*]\s+/, ''))}</li>
              ))}
            </ul>
          )
        }
        return (
          <p key={index} className="my-3 first:mt-0 last:mb-0 leading-relaxed">
            {renderInline(block)}
          </p>
        )
      })}
    </div>
  )
}
