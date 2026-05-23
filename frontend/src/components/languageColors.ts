export const LANG_PALETTE: Record<string, [number, number, number]> = {
  en: [208, 160, 107],
  fr: [100, 149, 237],
  de: [147, 112, 219],
  es: [220, 100, 80],
  it: [80, 200, 120],
  pt: [64, 176, 214],
  nl: [240, 180, 60],
  ru: [200, 80, 100],
  ar: [80, 200, 200],
  fa: [230, 145, 65],
  tr: [190, 80, 130],
  ja: [235, 100, 150],
  ko: [140, 100, 240],
  zh: [240, 140, 60],
}

const DEFAULT_COLOR: [number, number, number] = [120, 150, 140]

export function getLangColor(lang: string): [number, number, number] {
  return LANG_PALETTE[lang] ?? DEFAULT_COLOR
}

export function toCSS([r, g, b]: [number, number, number]): string {
  return `rgb(${r},${g},${b})`
}
