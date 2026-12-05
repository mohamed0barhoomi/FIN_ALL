import { useI18n } from '../i18n'

/** Logo officiel de Kashy (trois vagues vert citron sur fond bleu nuit), redessiné en SVG. */
const KASHY_WAVES = [
  'M5.30 6.64 L6.03 6.34 L6.76 6.09 L7.48 5.92 L8.21 5.85 L8.94 5.88 L9.67 6.01 L10.39 6.23 L11.12 6.51 L11.85 6.83 L12.58 7.16 L13.31 7.46 L14.03 7.71 L14.76 7.88 L15.49 7.95 L16.22 7.92 L16.94 7.79 L17.67 7.57 L18.40 7.29 L19.10 11.49 L18.37 11.77 L17.64 11.99 L16.92 12.12 L16.19 12.15 L15.46 12.08 L14.73 11.91 L14.01 11.66 L13.28 11.36 L12.55 11.03 L11.82 10.71 L11.09 10.43 L10.37 10.21 L9.64 10.08 L8.91 10.05 L8.18 10.12 L7.46 10.29 L6.73 10.54 L6.00 10.84Z',
  'M5.30 11.79 L6.03 11.49 L6.76 11.24 L7.48 11.07 L8.21 11.00 L8.94 11.03 L9.67 11.16 L10.39 11.38 L11.12 11.66 L11.85 11.98 L12.58 12.31 L13.31 12.61 L14.03 12.86 L14.76 13.03 L15.49 13.10 L16.22 13.07 L16.94 12.94 L17.67 12.72 L18.40 12.44 L19.10 14.74 L18.37 15.02 L17.64 15.24 L16.92 15.37 L16.19 15.40 L15.46 15.33 L14.73 15.16 L14.01 14.91 L13.28 14.61 L12.55 14.28 L11.82 13.96 L11.09 13.68 L10.37 13.46 L9.64 13.33 L8.91 13.30 L8.18 13.37 L7.46 13.54 L6.73 13.79 L6.00 14.09Z',
  'M5.30 15.04 L6.03 14.74 L6.76 14.49 L7.48 14.32 L8.21 14.25 L8.94 14.28 L9.67 14.41 L10.39 14.63 L11.12 14.91 L11.85 15.23 L12.58 15.56 L13.31 15.86 L14.03 16.11 L14.76 16.28 L15.49 16.35 L16.22 16.32 L16.94 16.19 L17.67 15.97 L18.40 15.69 L19.10 18.49 L18.37 18.77 L17.64 18.99 L16.92 19.12 L16.19 19.15 L15.46 19.08 L14.73 18.91 L14.01 18.66 L13.28 18.36 L12.55 18.03 L11.82 17.71 L11.09 17.43 L10.37 17.21 L9.64 17.08 L8.91 17.05 L8.18 17.12 L7.46 17.29 L6.73 17.54 L6.00 17.84Z',
]

export function KashyLogo({ className = '' }) {
  return (
    <svg viewBox="0 0 24 24" className={className} aria-hidden="true" focusable="false">
      <rect width="24" height="24" rx="6" fill="#02003A" />
      {KASHY_WAVES.map((d) => <path key={d} d={d} fill="#C6FA20" stroke="#C6FA20" strokeWidth="0.35" strokeLinejoin="round" />)}
    </svg>
  )
}

/** Badge affiché sur les assurances qui peuvent couvrir un microcrédit Kashy. */
export default function KashyBadge({ size = 'sm', className = '' }) {
  const { t } = useI18n()
  const text = t('Peut assurer un microcrédit Kashy')
  return (
    <span title={text} aria-label={text}
      className={`inline-flex shrink-0 items-center gap-1.5 rounded-[var(--radius-control)] border border-[#02003A]/15 bg-[#02003A] font-semibold text-[#C6FA20] ${size === 'sm' ? 'h-8 px-2 text-[13px]' : 'h-9 px-2.5 text-sm'} ${className}`}>
      <KashyLogo className={size === 'sm' ? 'h-5 w-5' : 'h-6 w-6'} />
      <span aria-hidden>Kashy</span>
    </span>
  )
}
