interface HeroSceneProps {
  imageSrc?: string;
}

export function HeroScene({ imageSrc }: HeroSceneProps) {
  return (
    <div className="cc-hero__scene" aria-hidden="true">
      {imageSrc ? (
        <img src={imageSrc} alt="" className="cc-hero__bg-img" />
      ) : (
        <svg
          viewBox="0 0 1440 900"
          preserveAspectRatio="xMidYMax slice"
          width="100%"
          height="100%"
          style={{ width: "100%", height: "100%" }}
        >
          <defs>
            <linearGradient id="cc-sky" x1="0" y1="0" x2="0" y2="1">
              <stop offset="0%" stopColor="#EFEFEF" />
              <stop offset="52%" stopColor="#D7DDD8" />
              <stop offset="78%" stopColor="#26332B" />
              <stop offset="100%" stopColor="#0C130F" />
            </linearGradient>
            <radialGradient id="cc-screen-glow" cx="50%" cy="50%" r="50%">
              <stop offset="0%" stopColor="#FFFDF7" stopOpacity="0.65" />
              <stop offset="45%" stopColor="#E6EFE8" stopOpacity="0.22" />
              <stop offset="100%" stopColor="#0C130F" stopOpacity="0" />
            </radialGradient>
            <filter id="cc-grain" x="0%" y="0%" width="100%" height="100%">
              <feTurbulence
                type="fractalNoise"
                baseFrequency="0.75"
                numOctaves="2"
                stitchTiles="stitch"
                result="noise"
              />
              <feColorMatrix
                type="matrix"
                values="1 0 0 0 0  0 1 0 0 0  0 0 1 0 0  0 0 0 0.055 0"
              />
            </filter>
          </defs>

          <rect width="1440" height="900" fill="url(#cc-sky)" />

          {/* Far misty ridge */}
          <path
            d="M0 640 C260 580, 460 635, 760 590 C1040 548, 1260 610, 1440 575 L1440 900 L0 900 Z"
            fill="#1D2922"
            opacity="0.72"
          />

          {/* Mid dark green hill */}
          <path
            d="M0 705 C280 655, 520 710, 860 660 C1120 622, 1300 675, 1440 650 L1440 900 L0 900 Z"
            fill="#131C17"
          />

          {/* Warm white glow behind the ad screen */}
          <ellipse cx="1040" cy="410" rx="280" ry="210" fill="url(#cc-screen-glow)" />

          {/* Glowing miniature ad screen resting on the hill */}
          <g transform="translate(860, 230) rotate(2) scale(2.05)">
            <rect
              x="0"
              y="0"
              width="176"
              height="128"
              rx="14"
              fill="#191B19"
              stroke="rgba(255,255,255,0.28)"
              strokeWidth="1.2"
            />
            <rect
              x="10"
              y="10"
              width="156"
              height="96"
              rx="8"
              fill="#FBFBF8"
            />
            {/* Miniature ad layout inside screen */}
            <rect x="20" y="20" width="44" height="7" rx="3.5" fill="#151515" opacity="0.2" />
            <rect x="20" y="34" width="120" height="9" rx="4" fill="#151515" opacity="0.85" />
            <rect x="20" y="48" width="96" height="9" rx="4" fill="#151515" opacity="0.6" />
            <rect x="20" y="65" width="132" height="6" rx="3" fill="#6B6B6B" opacity="0.4" />
            <rect x="20" y="79" width="64" height="16" rx="8" fill="#151515" />
            {/* Stand */}
            <path d="M74 128 L64 166 L112 166 L102 128 Z" fill="#121613" />
          </g>

          {/* Foreground near-black green hill */}
          <path
            d="M0 770 C320 725, 640 785, 980 735 C1200 704, 1340 740, 1440 725 L1440 900 L0 900 Z"
            fill="#0C130F"
          />

          {/* Tiny wildflower dots */}
          <g fill="#E9ECE6" opacity="0.55">
            <circle cx="140" cy="755" r="1.6" />
            <circle cx="152" cy="762" r="1.1" />
            <circle cx="290" cy="744" r="1.4" />
            <circle cx="430" cy="766" r="1.5" />
            <circle cx="515" cy="758" r="1.1" />
            <circle cx="670" cy="771" r="1.6" />
            <circle cx="810" cy="748" r="1.3" />
            <circle cx="895" cy="756" r="1.7" />
            <circle cx="1185" cy="730" r="1.5" />
            <circle cx="1295" cy="742" r="1.2" />
            <circle cx="1360" cy="734" r="1.6" />
          </g>

          {/* Subtle grain overlay */}
          <rect width="1440" height="900" filter="url(#cc-grain)" />
        </svg>
      )}
      <div className="cc-hero__gradient-overlay" />
    </div>
  );
}
