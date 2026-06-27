import { useRef, useState, type FormEvent } from 'react'
import { LANGUAGE_OPTIONS, type LanguageCode } from '../languages'

interface Props {
  onSearch: (word: string) => void
  language: LanguageCode
  onLanguageChange: (language: LanguageCode) => void
  loading: boolean
}

export function SearchBar({ onSearch, language, onLanguageChange, loading }: Props) {
  const [value, setValue] = useState('')
  const inputRef = useRef<HTMLInputElement>(null)

  function handleSubmit(e: FormEvent) {
    e.preventDefault()
    const trimmed = value.trim()
    if (trimmed) onSearch(trimmed)
  }

  const hasValue = value.trim().length > 0
  return (
    <form onSubmit={handleSubmit}>
      <div
        className="flex items-center rounded-xl border transition-colors bg-[#1D2925] border-[#30403A] focus-within:border-[#3BAF95]"
        style={{ minHeight: 44 }}
      >
        <label className="sr-only" htmlFor="search-language">Language</label>
        <div className="relative flex items-center shrink-0">
          <select
            id="search-language"
            value={language}
            onChange={e => onLanguageChange(e.target.value as LanguageCode)}
            disabled={loading}
            className="appearance-none bg-transparent pl-3 pr-6 py-2.5 text-xs font-medium text-[#B9C2B8]
              focus:outline-none disabled:opacity-50 cursor-pointer"
            style={{ minWidth: 0 }}
          >
            {LANGUAGE_OPTIONS.map(lang => (
              <option key={lang.code} value={lang.code}>{lang.name}</option>
            ))}
          </select>
          <span className="pointer-events-none absolute right-1.5 text-[#5d7068] text-[10px]">▾</span>
          <span className="hidden sm:inline" style={{ width: 1, alignSelf: 'stretch', background: 'rgba(59,175,149,0.15)', margin: '8px 0' }} />
          <span className="sm:hidden" style={{ width: 1, alignSelf: 'stretch', background: 'rgba(59,175,149,0.15)', margin: '8px 0' }} />
        </div>

        <label className="sr-only" htmlFor="search-input">Word to trace</label>
        <input
          ref={inputRef}
          id="search-input"
          type="text"
          value={value}
          onChange={e => setValue(e.target.value)}
          placeholder="Word, e.g. peach"
          enterKeyHint="search"
          autoComplete="off"
          disabled={loading}
          className="min-w-0 flex-1 px-3 py-2.5 bg-transparent text-[#F1ECE2] placeholder:text-[#3d5049]
            focus:outline-none disabled:opacity-50 text-sm"
        />

        <button
          type="submit"
          disabled={loading || !hasValue}
          title="Trace etymology"
          className="shrink-0 mr-1.5 w-8 h-8 flex items-center justify-center rounded-lg
            transition-all disabled:opacity-25"
          style={{
            background: hasValue && !loading ? 'rgba(59,175,149,0.18)' : 'transparent',
            color: hasValue && !loading ? '#3BAF95' : '#3d5049',
          }}
        >
          {loading
            ? <span className="w-4 h-4 border-2 border-[#3BAF95] border-t-transparent rounded-full animate-spin block" />
            : <ArrowIcon />}
        </button>
      </div>
    </form>
  )
}

function ArrowIcon() {
  return (
    <svg width="16" height="16" viewBox="0 0 16 16" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round">
      <path d="M3 8h10M9 4l4 4-4 4" />
    </svg>
  )
}
