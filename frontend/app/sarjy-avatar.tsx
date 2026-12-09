"use client";

import { useEffect, useId, useRef, useState } from "react";

/** Sarjy's compass. The needle turns toward the cursor. */
export function SarjyAvatar({ size }: { size: number }) {
  const id = useId().replace(/\W/g, "");
  const ref = useRef<HTMLDivElement>(null);
  const [angle, setAngle] = useState(0);

  useEffect(() => {
    function follow(event: MouseEvent) {
      const box = ref.current!.getBoundingClientRect();
      const target = (Math.atan2(event.clientX - (box.left + box.width / 2), box.top + box.height / 2 - event.clientY) * 180) / Math.PI;
      // Turn the short way round, so crossing south doesn't spin the needle a full circle.
      setAngle((current) => current + ((((target - current) % 360) + 540) % 360) - 180);
    }
    window.addEventListener("mousemove", follow);
    return () => window.removeEventListener("mousemove", follow);
  }, []);

  return <div ref={ref} className="sarjy-avatar" style={{ width: size, height: size }} aria-hidden="true">
    <svg viewBox="0 0 100 100" width={size} height={size}>
      <defs>
        <radialGradient id={`${id}-shell`} cx="35%" cy="28%" r="80%"><stop offset="0" stopColor="#ffffff" /><stop offset=".45" stopColor="#e3e8d8" /><stop offset="1" stopColor="#8fa287" /></radialGradient>
        <radialGradient id={`${id}-face`} cx="40%" cy="35%" r="75%"><stop offset="0" stopColor="#fffef9" /><stop offset="1" stopColor="#e3e7d8" /></radialGradient>
        <radialGradient id={`${id}-cap`} cx="35%" cy="30%" r="70%"><stop offset="0" stopColor="#f6e7d4" /><stop offset="1" stopColor="#9b6f52" /></radialGradient>
        <linearGradient id={`${id}-glare`} x1="0" y1="0" x2="0" y2="1"><stop offset="0" stopColor="#fff" stopOpacity=".95" /><stop offset="1" stopColor="#fff" stopOpacity="0" /></linearGradient>
        <filter id={`${id}-blur`}><feGaussianBlur stdDeviation="2.5" /></filter>
      </defs>
      <ellipse className="sarjy-avatar-shadow" cx="50" cy="92" rx="24" ry="4" fill="#4b5e45" opacity=".25" filter={`url(#${id}-blur)`} />
      <g className="sarjy-avatar-body">
        <circle cx="50" cy="46" r="38" fill={`url(#${id}-shell)`} />
        <circle cx="50" cy="46" r="30" fill={`url(#${id}-face)`} stroke="#c3cdb8" />
        {[0, 90, 180, 270].map((turn) => <rect key={turn} x="49" y="18" width="2" height="5" rx="1" fill="#9aa88f" transform={`rotate(${turn} 50 46)`} />)}
        <g style={{ transform: `rotate(${angle}deg)`, transformOrigin: "50px 46px", transition: "transform .7s cubic-bezier(.34,1.56,.64,1)" }}>
          <g className="sarjy-avatar-needle">
            <path d="M50 25 L56 46 L50 46 Z" fill="#c58c6c" />
            <path d="M50 25 L44 46 L50 46 Z" fill="#a8694f" />
            <path d="M50 67 L56 46 L50 46 Z" fill="#6f866b" />
            <path d="M50 67 L44 46 L50 46 Z" fill="#53684f" />
          </g>
        </g>
        <circle cx="50" cy="46" r="4" fill={`url(#${id}-cap)`} />
        <ellipse cx="40" cy="26" rx="17" ry="8" fill={`url(#${id}-glare)`} transform="rotate(-25 40 26)" opacity=".8" />
      </g>
    </svg>
  </div>;
}
