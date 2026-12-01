// Illustrated travel scene in OmniTeckno colours: Indian Ocean coast with a
// dhow, a savannah acacia, a city skyline, and a flight path linking the three
// countries we sell (Somalia · Kenya · USA). Pins reuse the logo's shield shape.
const SHIELD = "M10 1.5 2.5 4.6v6.1c0 4.6 3.1 8.6 7.5 10 4.4-1.4 7.5-5.4 7.5-10V4.6L10 1.5Z";

const STARS = [[80, 70], [190, 140], [260, 50], [420, 110], [520, 40], [640, 90], [760, 150], [880, 60], [990, 120], [1100, 45], [1150, 160], [330, 190], [700, 210], [940, 230], [60, 230]];

const PLANE = "M-22 0l14-3 10-18h6l-5 17 15-3 5-7h4l-2 10 2 10h-4l-5-7-15-3 5 17h-6L-8 3z";

export function TravelScene({ className = "" }) {
  return (
    <svg className={`travel-scene ${className}`} viewBox="0 0 1000 1000" preserveAspectRatio="xMidYMid slice" role="img"
      aria-label="Illustration: a flight path from Mogadishu to Maasai Mara to New York over ocean, savannah and city skyline">
      <defs>
        <linearGradient id="sky" x1="0" y1="0" x2="0" y2="1">
          <stop offset="0" stopColor="#000000" />
          <stop offset="0.6" stopColor="#00253b" />
          <stop offset="1" stopColor="#004a73" />
        </linearGradient>
        <linearGradient id="sea" x1="0" y1="0" x2="0" y2="1">
          <stop offset="0" stopColor="#0089c9" />
          <stop offset="1" stopColor="#001a30" />
        </linearGradient>
        <radialGradient id="glow" cx="0.5" cy="0.5" r="0.5">
          <stop offset="0" stopColor="#00aeff" stopOpacity="0.5" />
          <stop offset="1" stopColor="#00aeff" stopOpacity="0" />
        </radialGradient>
      </defs>

      <rect width="1000" height="1000" fill="url(#sky)" />
      {STARS.map(([x, y], i) => <circle key={i} cx={(x * 0.85) % 1000} cy={y * 0.9 + 60} r={i % 3 ? 1.4 : 2.2} fill="#ffffff" opacity={i % 2 ? 0.5 : 0.8} />)}

      {/* sun rising over the Indian Ocean */}
      <circle cx="470" cy="660" r="230" fill="url(#glow)" />
      <circle cx="470" cy="660" r="72" fill="#00aeff" />

      {/* sea */}
      <rect y="655" width="1000" height="345" fill="url(#sea)" />
      {[690, 725, 765, 810, 860].map((y, i) => (
        <path key={y} d={`M${60 + i * 30} ${y} h${200 - i * 15} M${400 - i * 8} ${y + 6} h${90 + i * 15} M${640 + i * 18} ${y} h${150 - i * 10}`}
          stroke="#7fd6ff" strokeWidth="2" strokeLinecap="round" opacity={0.55 - i * 0.08} />
      ))}

      {/* dhow */}
      <g transform="translate(560 702)" fill="#000000">
        <path d="M-58 0h116l-18 18h-80z" />
        <path d="M0 -2V-112l66 108z" fill="#e8f7ff" />
        <path d="M-4 -2V-90l-46 88z" fill="#bfe9ff" />
      </g>

      {/* savannah hill with an acacia (Kenya) */}
      <path d="M0 610c90-30 200-36 300-8s150 46 170 56H0z" fill="#001623" />
      <g transform="translate(150 540)">
        <path d="M-3 110 L-1 34 L-26 4 M2 110 L4 40 L34 8" stroke="#000" strokeWidth="7" strokeLinecap="round" fill="none" />
        <path d="M-105 4c26-24 80-32 116-30s90 6 108 28c-36 8-72 10-112 10s-80-2-112-8z" fill="#000" />
      </g>

      {/* city skyline (USA) */}
      <g fill="#000000">
        <path d="M690 660V560h30v-26h20v26h18v100zM768 660V510h26v-36h7v-26h4v26h7v36h26v150zM848 660V570h40v90zM894 660V530h32v-24h18v24h16v154zM960 660V590h40v70z" />
      </g>
      <g fill="#00aeff" opacity="0.7">
        {[[698, 580], [710, 610], [776, 530], [790, 560], [806, 590], [776, 620], [856, 590], [870, 620], [902, 550], [916, 590], [934, 560], [968, 610]].map(([x, y], i) => (
          <rect key={i} x={x} y={y} width="6" height="8" rx="1" />
        ))}
      </g>

      {/* flight path: Mogadishu -> Maasai Mara -> New York */}
      <path d="M150 430 C 260 260, 400 260, 470 370 S 700 230, 830 330" fill="none" stroke="#00aeff" strokeWidth="3" strokeDasharray="2 12" strokeLinecap="round" />
      <path d={PLANE} transform="translate(300 300) rotate(-24) scale(-1 1)" fill="#ffffff" />
      {[
        [150, 430, "Mogadishu"],
        [470, 370, "Maasai Mara"],
        [830, 330, "New York"],
      ].map(([x, y, label]) => (
        <g key={label} transform={`translate(${x} ${y})`}>
          <circle r="22" fill="#00aeff" opacity="0.18" />
          <path d={SHIELD} transform="translate(-14 -32) scale(1.4)" fill="#00aeff" stroke="#000" strokeWidth="1" />
          <text y="30" textAnchor="middle" className="scene-label">{label}</text>
        </g>
      ))}
    </svg>
  );
}
