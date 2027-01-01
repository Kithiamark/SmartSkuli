/**
 * Editorial, print-friendly color system for school subjects.
 * Every subject maps consistently to a soft tint + high-contrast accent bar + readable dark ink
 * so timetables look crisp on screen AND print cleanly on paper/PDF.
 */

export interface SubjectColorStyle {
  bg: string
  border: string
  accent: string
  text: string
  badgeBg: string
}

const PALETTE: SubjectColorStyle[] = [
  // 0: Burnt Orange (Mathematics)
  { bg: '#FFF4EC', border: '#FDBA74', accent: '#EA580C', text: '#7C2D12', badgeBg: '#FFEDD5' },
  // 1: Indigo Slate (English)
  { bg: '#EEF2FF', border: '#A5B4FC', accent: '#4F46E5', text: '#312E81', badgeBg: '#E0E7FF' },
  // 2: Warm Amber (Kiswahili)
  { bg: '#FEF9C3', border: '#FCD34D', accent: '#CA8A04', text: '#713F12', badgeBg: '#FEF08A' },
  // 3: Sage Teal (Science / Biology)
  { bg: '#ECFDF5', border: '#6EE7B7', accent: '#059669', text: '#064E3B', badgeBg: '#D1FAE5' },
  // 4: Sky Cobalt (Physics / Computer)
  { bg: '#F0F9FF', border: '#7DD3FC', accent: '#0284C7', text: '#0C4A6E', badgeBg: '#E0F2FE' },
  // 5: Plum Violet (Chemistry)
  { bg: '#F5F3FF', border: '#C4B5FD', accent: '#7C3AED', text: '#4C1D95', badgeBg: '#EDE9FE' },
  // 6: Rose Clay (History / Social Studies)
  { bg: '#FFF1F2', border: '#FDA4AF', accent: '#E11D48', text: '#881337', badgeBg: '#FFE4E6' },
  // 7: Olive Lime (Agriculture / Geography)
  { bg: '#F7FEE7', border: '#BEF264', accent: '#65A30D', text: '#365314', badgeBg: '#ECFCCB' },
  // 8: Cyan Mist (Business / Economics)
  { bg: '#ECFEFF', border: '#67E8F9', accent: '#0891B2', text: '#164E63', badgeBg: '#CFFAFE' },
  // 9: Warm Stone Rose (CRE / IRE / Arts)
  { bg: '#FDF4FF', border: '#F0ABFC', accent: '#C026D3', text: '#701A75', badgeBg: '#FAE8FF' },
  // 10: Terracotta Sand (Pre-Technical / Home Science)
  { bg: '#FEF2F2', border: '#FCA5A5', accent: '#DC2626', text: '#7F1D1D', badgeBg: '#FEE2E2' },
]

const KNOWN_CODE_INDEX: Record<string, number> = {
  MATH: 0,
  MAT: 0,
  ENG: 1,
  KISW: 2,
  KIS: 2,
  SCI: 3,
  'INT-SCI': 3,
  BIO: 3,
  PHYS: 4,
  PHY: 4,
  COMP: 4,
  CHEM: 5,
  CHE: 5,
  HIST: 6,
  SST: 6,
  AGRI: 7,
  AGR: 7,
  GEO: 7,
  BUS: 8,
  BST: 8,
  CRE: 9,
  IRE: 9,
  ARTS: 9,
  CAS: 9,
  PRETECH: 10,
  'PRE-TECH': 10,
}

export function getSubjectColor(subjectCode: string): SubjectColorStyle {
  const code = subjectCode.trim().toUpperCase()
  if (code in KNOWN_CODE_INDEX) {
    return PALETTE[KNOWN_CODE_INDEX[code]]
  }
  let hash = 0
  for (let i = 0; i < code.length; i += 1) {
    hash = (hash * 31 + code.charCodeAt(i)) % PALETTE.length
  }
  return PALETTE[Math.abs(hash) % PALETTE.length]
}
