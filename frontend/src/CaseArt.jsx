import { useId } from 'react'

const ink = '#21454a'
const paper = '#ffefce'
const red = '#d64a2f'

function Report({ shade }) {
  return <g transform="rotate(-10 58 54)">
    <path d="M26 20 99 31 89 98 20 87Z" fill={ink} />
    <path d="M26 19 100 28 91 95 19 86Z" />
    <path d="m84 37 12-3-8 59-25-4Z" fill={shade} stroke="none" />
    <path d="M28 14h67v77H26Z" />
    <path d="M29 16h63v73H29Z" fill={shade} stroke="none" />
    <path d="M23 10h55l12 12v65H23Z" />
    <path d="m77 11 1 13 12 3v-5Z" fill={ink} stroke="none" />
    <path d="M78 10v12h12Z" />
    <path d="M31 19h22m4 0h8M31 66h51" strokeWidth="3" />
    <path d="M31 24h41M31 28h26m4 0h10M31 71h18m4 0h10m4 0h14M31 75h26m4 0h20M31 79h15m5 0h11" strokeWidth="1.3"/>
    <path d="M34 65V55h8v10m5 0V46h8v19m5 0V50h8v15m5 0V39h8v26" fill={shade} strokeWidth="1.6"/>
    <path d="M47 65V46h8v19M73 65V39h8v26" fill={ink} />
    <path d="m30 49 20-13 13 6 16-12m-7 0h7v7" fill="none" stroke={red} strokeWidth="2.8"/>
  </g>
}

function Watch({ shade }) {
  return <g transform="rotate(18 56 59)">
    <path d="M56 11C78-1 74 18 88 13s6-11 16-6c6 4 5 9 3 17" fill="none" strokeWidth="1.4" />
    <path d="M56 11C78-1 74 18 88 13s6-11 16-6c6 4 5 9 3 17" fill="none" strokeWidth="3.7" strokeDasharray="1.7 4.3" />
    <circle cx="56" cy="11" r="8.5" strokeWidth="3" fill="none" />
    <path d="M49 13h14v7H49Zm3 7h8v5h-8Z" />
    <path d="M52 14v5m3-5v5m3-5v5m3-5v5" strokeWidth="1.4"/>
    <circle cx="56" cy="60" r="36.5" fill={ink} />
    <circle cx="55" cy="58" r="36" />
    <circle cx="55" cy="58" r="35" fill={shade} stroke="none" />
    <circle cx="55" cy="58" r="31" strokeWidth="2.6" />
    <circle cx="55" cy="58" r="27" strokeWidth="2.2" strokeDasharray="1 1.827" />
    {Array.from({ length: 12 }, (_, i) =>
      <path key={i} d="M55 31v5" transform={'rotate(' + i * 30 + ' 55 58)'} strokeWidth="2.2" />)}
    <path d="M55 58 38 49l6 1Zm0 0 9-20-1 8Z" fill={ink} strokeWidth="2.7"/>
    <path d="m57 51-9 25" stroke={red} />
    <circle cx="55" cy="58" r="3.5" fill={ink} />
    <circle cx="55" cy="58" r="1.4" fill={paper} stroke="none"/>
  </g>
}

function Gavel({ shade }) {
  return <>
    <path d="M9 80q32-10 63 0v9c-2 10-61 10-63 0Z" fill={ink} />
    <path d="M12 85c10 5 38 7 55 1M14 90l15 3" fill="none" stroke={paper} strokeWidth="1.4" />
    <ellipse cx="40.5" cy="80" rx="31.5" ry="7"/>
    <path d="M14 75c3-10 49-9 53 0v5c-10 6-46 5-53 0Z" />
    <ellipse cx="40.5" cy="75" rx="26.5" ry="5" fill={shade} />
    <g transform="translate(39 37) rotate(32)">
      <path d="M10-5h17c19 3 41-2 47-2q10 6 0 14c-9 0-28-5-47-2H10Z" fill={ink}/>
      <path d="M21-2c23 4 39-1 50-1M42 1l20-1" stroke={paper} strokeWidth="1.5"/>
      <path d="M15-7h5v14h-5Zm8 1h3V6h-3Z" />
      <path d="M-13-20c-4 7-5 28 0 40h26c4-12 4-30 0-40Z" fill={ink} />
      <path d="M-15-10q15 4 30 0v20q-14 4-30 0Z" />
      <path d="m4-8 10-1v18l-12 1Z" fill={shade} stroke="none"/>
      <path d="m-14-12 13 1m-12 24 11 1M-10-7V6" stroke={paper} strokeWidth="1.6"/>
      {[-1, 1].map(side => <g key={side} transform={'scale(1 ' + side + ')'}>
        <path d="M-14 17q13 3 28 0v6q-14 4-28 0Z" />
        <path d="M-17 22q17 4 34 0v5q-15 6-34 0Z" fill={ink}/>
        <path d="m-14 25 10 1" stroke={paper} strokeWidth="1.3"/>
      </g>)}
      <ellipse cx="0" cy="-27" rx="17" ry="3.3" fill={shade}/>
    </g>
    <path d="M15 63 6 58m7 10-8-1m51-2 4-6m1 10 7-2" stroke={red} strokeWidth="2.5" />
  </>
}

function Lock({ shade }) {
  return <>
    <g transform="rotate(-8 46 55)">
      <path d="M25 46V30a21 21 0 0 1 42 0v16H56V30a10 10 0 0 0-20 0v16Z" />
      <path d="M30 44V29c0-8 6-15 16-15 14 1 17 9 17 18v12" fill="none" strokeWidth="4.5"/>
      <path d="M27 35V25m2-2q3-8 12-11" fill="none" stroke={paper} strokeWidth="1.8" />
      <rect x="17" y="39" width="61" height="48" rx="6" fill={ink}/>
      <rect x="15" y="38" width="60" height="47" rx="5"/>
      <path d="M18 43h53v38H18Z" fill={shade} strokeWidth="1" />
      <circle cx="45" cy="62" r="17" />
      <path d="M42 62a6 6 0 1 1 6 0l2 10h-10Z" fill={ink}/>
      <path d="M23 49v.1m43-.1v.1M23 76v.1m43-.1v.1" strokeWidth="4"/>
    </g>
    <g transform="translate(97 57) rotate(138)">
      <path d="M7-4h48V8h-5V3h-4v7h-7V3H7Z" />
      <path d="M12-1h40M17-5v10m-4-10V5" strokeWidth="2.3"/>
      <circle r="13" fill={ink} />
      <circle r="9.5" stroke={paper} fill="none" strokeWidth="1.5" />
      <circle r="6.2" />
    </g>
  </>
}

function Bank({ shade }) {
  return <>
    <path d="M19 37h82v43H19Z" fill={ink}/>
    <path d="M13 79h94v5h4v5h4v5H5v-5h4v-5h4Z" />
    <path d="M11 84h77m4 0h16M7 89h22m5 0h78" strokeWidth="1.4" />
    {[21, 36, 51, 69, 84, 99].map(x =>
      <g key={x} transform={'translate(' + x + ' 0)'}>
        <path d="M-4 43h8l1 33H-5Z"/>
        <path d="M-1 45v27M2 46v26" strokeWidth="1.3"/>
        <path d="M-6 39H6v5H-6Zm0 36H6v4H-6Z" />
      </g>)}
    <path d="M11 32h98v6H11Z" />
    <path d="M14 35h92" strokeDasharray="2 3" strokeWidth="2.5" />
    <path d="M5 32 60 7l55 25Z" />
    <path d="M20 29 60 12l40 17Z" fill={shade}/>
    <circle cx="60" cy="22" r="6.5" />
    <circle cx="60" cy="22" r="3" fill={ink} />
    <path d="M13 93h25m31 0h43" strokeWidth="3"/>
  </>
}

function Cloud({ shade }) {
  return <>
    <g transform="translate(83 29)">
      {Array.from({ length: 12 }, (_, i) =>
        <path key={i} d="M0-24v5" transform={'rotate(' + i * 30 + ')'} stroke={red} strokeWidth="2.4"/>)}
      <circle r="14" fill={shade} stroke={red} />
    </g>
    <path d="M24 60C5 60 2 32 26 32c3-27 40-31 48-5 11-4 21 0 23 8 21-1 22 25 1 25Z" />
    <path d="M15 50c19 6 71 2 88 0l9-6c0 8-3 15-16 15H24Q15 59 15 50Z" fill={shade} stroke="none"/>
    <path d="M30 35c1-12 10-20 21-19M16 44q1-10 10-9m54-3q7-3 11 4" strokeWidth="1.45" fill="none"/>
    {[53, 72].map(y => <g key={y} transform={'translate(23 ' + y + ')'}>
      <path d="M0 5 6 0h67l6 5v13H0Z" fill={shade} />
      <rect y="5" width="79" height="13" fill={ink} rx="1" />
      <path d="M7 11.5h21m6 0h4m4 0h4" stroke={paper} />
      <circle cx="62" cy="11.5" r="2.3" fill={paper} stroke="none"/>
      <circle cx="71" cy="11.5" r="2.3" fill={red} stroke="none"/>
    </g>)}
  </>
}

const art = { ibm: Report, go: Watch, brown: Gavel, rfc: Lock, fed: Bank, 'workers-finance': Cloud }

export default function CaseArt({ id }) {
  const pattern = useId()
  const Drawing = art[id] || Report
  return <svg className="case-art" viewBox="0 0 120 104" aria-hidden="true" fill={paper}
    stroke={ink} strokeWidth="2" strokeLinecap="round" strokeLinejoin="round">
    <defs>
      <pattern id={pattern} width="3.4" height="3.4" patternUnits="userSpaceOnUse" patternTransform="rotate(35)">
        <rect width="3.4" height="3.4" stroke="none" />
        <path d="M1 0v3.4" strokeWidth="1.25" />
      </pattern>
    </defs>
    <Drawing shade={'url(#' + pattern + ')'} />
  </svg>
}
