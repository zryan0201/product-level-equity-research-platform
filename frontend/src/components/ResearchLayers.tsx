// Decorative exploded view of the three research layers, not a market chart.
export default function ResearchLayers() {
  return <svg viewBox="0 0 600 420" aria-hidden="true" className="layer-art" fill="none">
    <defs>
      <pattern id="points" width="18" height="18" patternUnits="userSpaceOnUse">
        <circle cx="2" cy="2" r="1.1" fill="#779bc8" opacity=".42"/>
      </pattern>
      <radialGradient id="fade"><stop stopColor="white"/><stop offset="1" stopColor="white" stopOpacity="0"/></radialGradient>
      <mask id="edges"><ellipse cx="304" cy="210" rx="315" ry="217" fill="url(#fade)"/></mask>
      <linearGradient id="plate" x2=".8" y2="1">
        <stop stopColor="#061525" stopOpacity=".84"/><stop offset=".65" stopColor="#133649" stopOpacity=".8"/>
        <stop offset="1" stopColor="#026575" stopOpacity=".45"/>
      </linearGradient>
      <linearGradient id="rim">
        <stop stopColor="#3999d7"/><stop offset=".42" stopColor="#bafffa"/><stop offset=".58" stopColor="#50f8d5"/><stop offset="1" stopColor="#109b9a"/>
      </linearGradient>
      <filter id="halo" x="-50%" y="-50%" width="200%" height="200%"><feGaussianBlur stdDeviation="6"/></filter>
      <path id="tile" d="M-163 -6 -12 -78 Q0 -84 12 -78 L163 -6 Q176 0 163 6 L12 78 Q0 84 -12 78 L-163 6 Q-176 0 -163 -6Z"/>
      <g id="sheet">
        <use href="#tile" y="8" fill="currentColor" fillOpacity=".13" stroke="currentColor" strokeWidth="2"/>
        <use href="#tile" filter="url(#halo)" stroke="currentColor" strokeWidth="4"/>
        <use href="#tile" fill="url(#plate)" stroke="url(#rim)" strokeWidth="1.6"/>
        <use href="#tile" transform="scale(.93)" stroke="currentColor" strokeWidth=".7" opacity=".5"/>
        <g transform="matrix(1 .47 -1 .47 0 0)" stroke="currentColor" opacity=".23">
          {Array.from({length:19},(_,i)=><path key={i} d={`M${8*i-72} -72v144 M-72 ${8*i-72}h144`} strokeWidth=".55"/>)}
        </g>
      </g>
      <g id="dot" fill="#a0fff4">
        <circle r="12" opacity=".45" filter="url(#halo)"/><circle r="7" fill="none" stroke="currentColor" opacity=".7"/><circle r="3.5"/>
      </g>
    </defs>
    <g mask="url(#edges)">
      <path fill="url(#points)" d="M0 0h600v420H0z"/>
      <g transform="matrix(1 .47 -1 .47 310 230)" stroke="#78bdf3" strokeWidth=".7" opacity=".38">
        {Array.from({length:25},(_,i)=><path key={i} d={`M${24*i-288} -288v576 M-288 ${24*i-288}h576`}/>)}
      </g>
    </g>
    <g stroke="url(#rim)" opacity=".56">
      <path d="m27 271 128-60 77 36 M58 152l62 30 86-42 M382 88l82-40 84 40 M402 287l78 37 62-30 M451 208l84-40 36 17"/>
      <path d="m35 282 120-56 36 17M419 293l61 29 46-22M400 91l64-31 55 26" opacity=".5"/>
    </g>
    <g transform="translate(300 293)" color="#548eff">
      <use href="#sheet"/>
      {[-112,-76,-40,40,76,112].map(x=><path key={x} d={`M${x} 0v-167`} stroke="#77b7fa" strokeDasharray="3 6" opacity=".55"/>)}
    </g>
    <g transform="translate(300 210)" color="#2cbcff">
      <use href="#sheet"/>
      <path stroke="#68deff" d="m-113 0 112 54 114-54M-63 0 0 30 63 0" />
      <use href="#dot" x="-56" y="27"/><use href="#dot" x="56" y="27"/>
    </g>
    <g transform="translate(300 127)" color="#49f9d5">
      <use href="#sheet"/>
      <g transform="matrix(1 .47 -1 .47 0 0)">
        <rect x="-39" y="-39" width="78" height="78" rx="11" fill="#21f5c5" opacity=".32" filter="url(#halo)"/>
        <rect x="-42" y="-42" width="84" height="84" rx="12" fill="#0e4d50" stroke="#70ffdf" strokeWidth="2"/>
        {[-26,-13,0,13,26].map(n=><path stroke="#64ffdd" key={n} d={`M${n} -48v-14 M${n} 48v14 M-48 ${n}h-14 M48 ${n}h14`}/>)}
        <path d="M-25 21V-8h11v29zm19 0v-42H5v42zm19 0v-58h11v58z" transform="translate(0 5)" fill="#91ffdf"/>
      </g>
      {[[0,81],[-169,0],[169,0],[0,-81]].map(([x,y])=><use key={x+":"+y} href="#dot" x={x} y={y}/>)}
    </g>
    {[[58,152],[535,168],[480,324],[464,48],[155,211],[300,376]].map(([x,y])=><use key={x} href="#dot" color="#65ccff" transform={`translate(${x} ${y}) scale(.64)`}/>)}
  </svg>;
}
