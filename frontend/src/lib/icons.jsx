import { Briefcase, Car, FileText, HeartPulse, House, Shield, ShieldPlus, Wheat } from 'lucide-react'

export const CATEGORY_ICONS = {
  vehicle: Car,
  health: HeartPulse,
  property: House,
  agricultural: Wheat,
  life: Shield,
  accident: ShieldPlus,
  'credit-life': FileText,
  other: Briefcase,
}

export function CategoryIcon({ code, className = 'h-5 w-5' }) {
  const Icon = CATEGORY_ICONS[code] || Briefcase
  return <Icon className={className} aria-hidden strokeWidth={1.75} />
}
