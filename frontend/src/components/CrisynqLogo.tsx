interface CrisynqLogoProps {
  size?: number;
  showWordmark?: boolean;
}

/**
 * Custom CRISYNQ logo: Hexagonal 6-agent interconnected network symbol
 * surrounding an emergency pulse cross core.
 */
export function CrisynqLogo({ size = 36, showWordmark = true }: CrisynqLogoProps) {
  return (
    <div className="inline-flex items-center gap-2.5 select-none">
      <svg
        width={size}
        height={size}
        viewBox="0 0 64 64"
        fill="none"
        xmlns="http://www.w3.org/2000/svg"
        className="shrink-0 drop-shadow-[0_0_12px_rgba(34,211,238,0.45)]"
      >
        <defs>
          <linearGradient id="crqGrad" x1="8" y1="8" x2="56" y2="56" gradientUnits="userSpaceOnUse">
            <stop offset="0%" stopColor="#22D3EE" />
            <stop offset="100%" stopColor="#2563EB" />
          </linearGradient>
        </defs>
        {/* Outer hexagon links between 6 AI agents */}
        <polygon
          points="32,7 53,19.5 53,44.5 32,57 11,44.5 11,19.5"
          stroke="url(#crqGrad)"
          strokeWidth="2.2"
          fill="rgba(11, 19, 38, 0.9)"
        />
        {/* Inner coordination spokes */}
        <line x1="32" y1="7" x2="32" y2="23" stroke="#22D3EE" strokeOpacity="0.65" strokeWidth="1.6" />
        <line x1="53" y1="19.5" x2="39" y2="27.5" stroke="#22D3EE" strokeOpacity="0.65" strokeWidth="1.6" />
        <line x1="53" y1="44.5" x2="39" y2="36.5" stroke="#3B82F6" strokeOpacity="0.65" strokeWidth="1.6" />
        <line x1="32" y1="57" x2="32" y2="41" stroke="#3B82F6" strokeOpacity="0.65" strokeWidth="1.6" />
        <line x1="11" y1="44.5" x2="25" y2="36.5" stroke="#22D3EE" strokeOpacity="0.65" strokeWidth="1.6" />
        <line x1="11" y1="19.5" x2="25" y2="27.5" stroke="#22D3EE" strokeOpacity="0.65" strokeWidth="1.6" />

        {/* Subtle emergency response cross/pulse core */}
        <circle cx="32" cy="32" r="9" fill="#0B1326" stroke="#EF4444" strokeWidth="1.8" />
        <path d="M32 27.5V36.5M27.5 32H36.5" stroke="#EF4444" strokeWidth="2.4" strokeLinecap="round" />

        {/* 6 AI Agent Nodes */}
        <circle cx="32" cy="7" r="3.6" fill="#22D3EE" />
        <circle cx="53" cy="19.5" r="3.6" fill="#3B82F6" />
        <circle cx="53" cy="44.5" r="3.6" fill="#22D3EE" />
        <circle cx="32" cy="57" r="3.6" fill="#3B82F6" />
        <circle cx="11" cy="44.5" r="3.6" fill="#22D3EE" />
        <circle cx="11" cy="19.5" r="3.6" fill="#3B82F6" />
      </svg>
      {showWordmark && (
        <div className="flex flex-col leading-none">
          <span className="font-display text-lg font-bold tracking-wider text-white">
            CRI<span className="text-cyan-400">SYNQ</span>
          </span>
          <span className="text-[10px] font-medium uppercase tracking-[0.2em] text-cyan-300/75">
            Crisis Logistics Swarm
          </span>
        </div>
      )}
    </div>
  );
}
