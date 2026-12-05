/** Tête du robot, statique et légère, pour le bouton d'ouverture du chat. */
export default function RobotBadge({ className = '' }) {
  return (
    <svg viewBox="30 6 140 116" className={className} aria-hidden="true" focusable="false">
      <defs>
        <linearGradient id="robot-badge-shell" x1="0" y1="0" x2="0.35" y2="1">
          <stop offset="0" stopColor="#FFFFFF" /><stop offset="0.6" stopColor="#EEF1F6" /><stop offset="1" stopColor="#C7CEDA" />
        </linearGradient>
      </defs>
      <ellipse cx="40" cy="66" rx="11" ry="17" fill="#C9D0DB" />
      <ellipse cx="160" cy="66" rx="11" ry="17" fill="#C9D0DB" />
      <rect x="42" y="20" width="116" height="94" rx="42" fill="url(#robot-badge-shell)" />
      <rect x="76" y="12" width="48" height="16" rx="8" fill="#F7F9FC" stroke="#D6DCE5" />
      <rect x="54" y="36" width="92" height="64" rx="28" fill="#0F1C2B" />
      <g className="robot-badge-eyes" fill="#5EE7F7">
        <ellipse cx="80" cy="66" rx="8.5" ry="10.5" />
        <ellipse cx="120" cy="66" rx="8.5" ry="10.5" />
      </g>
      <path d="M92 87Q100 94 108 87" stroke="#5EE7F7" strokeWidth="3.4" strokeLinecap="round" fill="none" />
    </svg>
  )
}
