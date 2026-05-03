import { useState, type FormEvent } from 'react'

interface Props {
  onSearch: (word: string) => void
  loading: boolean
}

export function SearchBar({ onSearch, loading }: Props) {
  const [value, setValue] = useState('')

  function handleSubmit(e: FormEvent) {
    e.preventDefault()
    const trimmed = value.trim()
    if (trimmed) onSearch(trimmed)
  }

  return (
    <form onSubmit={handleSubmit} className="flex gap-2">
      <input
        type="text"
        value={value}
        onChange={e => setValue(e.target.value)}
        placeholder="Enter a word — e.g. peach, algebra"
        disabled={loading}
        className="flex-1 px-4 py-2 rounded-lg bg-[#1D2925] border border-[#30403A]
          text-[#F1ECE2] placeholder:text-[#78867D]
          focus:outline-none focus:border-[#3BAF95]
          disabled:opacity-50 transition-colors"
      />
      <button
        type="submit"
        disabled={loading || !value.trim()}
        className="px-5 py-2 rounded-lg bg-[#3BAF95] hover:bg-[#55C6AD]
          disabled:opacity-40 disabled:cursor-not-allowed
          text-[#07110F] font-medium transition-colors"
      >
        {loading ? 'Searching…' : 'Trace'}
      </button>
    </form>
  )
}
