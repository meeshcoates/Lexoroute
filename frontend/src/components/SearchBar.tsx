import { useState, type FormEvent } from 'react'
import { LANGUAGE_OPTIONS, type LanguageCode } from '../languages'

interface Props {
  onSearch: (word: string) => void
  language: LanguageCode
  onLanguageChange: (language: LanguageCode) => void
  loading: boolean
}

export function SearchBar({ onSearch, language, onLanguageChange, loading }: Props) {
  const [value, setValue] = useState('')

  function handleSubmit(e: FormEvent) {
    e.preventDefault()
    const trimmed = value.trim()
    if (trimmed) onSearch(trimmed)
  }

  return (
    <form onSubmit={handleSubmit} className="flex gap-2">
      <label className="sr-only" htmlFor="search-language">Input language</label>
      <select
        id="search-language"
        value={language}
        onChange={e => onLanguageChange(e.target.value as LanguageCode)}
        disabled={loading}
        className="w-[7.5rem] sm:w-[9rem] shrink-0 px-2.5 py-2.5 sm:py-2 rounded-lg bg-[#1D2925] border border-[#30403A]
          text-sm text-[#F1ECE2] focus:outline-none focus:border-[#3BAF95]
          disabled:opacity-50 transition-colors"
      >
        {LANGUAGE_OPTIONS.map(lang => (
          <option key={lang.code} value={lang.code}>{lang.name}</option>
        ))}
      </select>
      <input
        type="text"
        value={value}
        onChange={e => setValue(e.target.value)}
        placeholder="Word, e.g. peach"
        enterKeyHint="search"
        autoComplete="off"
        disabled={loading}
        className="min-w-0 flex-1 px-3 sm:px-4 py-2.5 sm:py-2 rounded-lg bg-[#1D2925] border border-[#30403A]
          text-[#F1ECE2] placeholder:text-[#78867D]
          focus:outline-none focus:border-[#3BAF95]
          disabled:opacity-50 transition-colors"
      />
      <button
        type="submit"
        disabled={loading || !value.trim()}
        className="shrink-0 px-4 sm:px-5 py-2.5 sm:py-2 rounded-lg bg-[#3BAF95] hover:bg-[#55C6AD]
          disabled:opacity-40 disabled:cursor-not-allowed
          text-[#07110F] font-medium transition-colors"
      >
        {loading ? '…' : 'Trace'}
      </button>
    </form>
  )
}
