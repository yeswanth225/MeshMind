import {useEffect,useId,useState} from 'react';
import type {OfficeSlot,Flight} from './PixelOffice';
import {requestRoute} from './officeLayout';

const SPRITES=[
  {file:'character-purple.png',width:752,height:564,crop:'289 100 179 318',background:'#e4decc'},
  {file:'character-checkered.png',width:420,height:315,crop:'145 67 130 182',background:'#e4decc'},
  {file:'character-striped.png',width:1600,height:1200,crop:'606 197 438 798',background:'#d6d0bf'},
  {file:'character-cap.png',width:420,height:315,crop:'160 54 112 193',background:'#e4decc'},
];
export const OFFICE_LABELS={HOST:'COORDINATOR',OPEN:'OPEN BAY',OFFLINE:'OFFLINE',IDLE:'IDLE',RECEIVING:'RECEIVING',WORKING:'WORKING',TESTING:'TESTING',REVIEWING:'IN REVIEW',BLOCKED:'BLOCKED',COMPLETED:'COMPLETE',BROWSER:'BROWSER ONLY'};

function Furniture({file,crop,x,y,width,height,layer}:{file:string;crop:string;x:number;y:number;width:number;height:number;layer:string}){
  return <svg x={x} y={y} width={width} height={height} viewBox={crop} preserveAspectRatio="xMidYMax meet" className={`office-furniture-asset furniture-${layer}`} data-layer={layer} aria-hidden="true"><image href={`/office/${file}.png`} width="2048" height="2048"/></svg>;
}

export function ReferenceOfficeScene({slots,selectedId,onSelect,flight}:{slots:OfficeSlot[];selectedId:string;onSelect:(id:string)=>void;flight:Flight|null}){
  const prefix=useId().replace(/:/g,'');
  const [popped,setPopped]=useState<string|null>(null);
  const [reduced,setReduced]=useState(()=>window.matchMedia?.('(prefers-reduced-motion: reduce)').matches??false);
  useEffect(()=>{const query=window.matchMedia?.('(prefers-reduced-motion: reduce)');if(!query)return;const update=()=>setReduced(query.matches);query.addEventListener('change',update);return()=>query.removeEventListener('change',update);},[]);
  useEffect(()=>{if(!popped)return;const timer=setTimeout(()=>setPopped(null),320);return()=>clearTimeout(timer);},[popped]);
  const select=(id:string)=>{setPopped(id);onSelect(id);};
  const from=slots.find(s=>s.id===flight?.from),to=slots.find(s=>s.id===flight?.to);
  const route=flight&&from&&to&&from.id!==to.id?requestRoute(from,to):null;
  const character=(index:number,x:number,y:number,state:string)=>{
    const spriteIndex=index===0?2:(index-1)%4,sprite=SPRITES[spriteIndex];
    return <svg x={x} y={y} width="62" height="112" viewBox={sprite.crop} preserveAspectRatio="xMidYMax meet" data-layer="person" className={`reference-character character-${state.toLowerCase()}`} aria-hidden="true"><image href={`/office/${sprite.file}`} width={sprite.width} height={sprite.height} filter={`url(#${prefix}-sprite-${spriteIndex})`}/></svg>;
  };
  return <div className="reference-office-stage"><svg className="reference-office-scene" viewBox="0 0 1600 900" role="group" aria-label="MeshMind five workstation pixel office">
    <defs>{SPRITES.map((sprite,index)=><filter id={`${prefix}-sprite-${index}`} key={sprite.file} colorInterpolationFilters="sRGB" x="0" y="0" width="100%" height="100%"><feFlood floodColor={sprite.background} result="background"/><feBlend in="SourceGraphic" in2="background" mode="difference" result="difference"/><feColorMatrix in="difference" type="matrix" values="0 0 0 0 0  0 0 0 0 0  0 0 0 0 0  90 90 90 0 -2" result="matte"/><feComposite in="SourceGraphic" in2="matte" operator="in"/></filter>)}</defs>
    <image href="/office/room-clean.png" width="1600" height="900" aria-label="Office room background"/>
    {route&&<path className="request-route" d={route.path} data-testid="request-route" aria-label={`Request route: ${from?.name} to ${to?.name}`}/>}
    {slots.map((slot,index)=><g key={slot.id} className={`reference-station station-${slot.state.toLowerCase()}${selectedId===slot.id?' is-selected':''}${popped===slot.id?' is-popped':''}`} role="button" tabIndex={0} aria-label={`${slot.name}, ${OFFICE_LABELS[slot.state]}`} aria-pressed={selectedId===slot.id} onClick={()=>select(slot.id)} onKeyDown={event=>{if(event.key==='Enter'||event.key===' '){event.preventDefault();select(slot.id);}}}>
      <title>{slot.name}: {OFFICE_LABELS[slot.state]}. Select to inspect live data.</title>
      <rect className="station-floor-mark" x={slot.x-145} y={slot.y-167} width="290" height="205" rx="6"/>
      <Furniture file="desk" crop="215 630 1620 920" x={slot.x-135} y={slot.y-158} width={270} height={155} layer="desk"/>
      <Furniture file="computer" crop="500 245 1140 1555" x={slot.x-62} y={slot.y-252} width={124} height={170} layer="computer"/>
      <g className={`station-person-motion${route&&from?.id===slot.id&&!reduced?' person-on-route':''}`}>{character(index,slot.x-31,slot.y-132,slot.state)}</g>
      <Furniture file="chair" crop="630 470 790 1240" x={slot.x-42} y={slot.y-88} width={84} height={115} layer="chair"/>
      <circle className={`reference-state-dot reference-state-${slot.state.toLowerCase()}`} cx={slot.x+113} cy={slot.y-139} r="6"/>
      <text className="reference-station-number" x={slot.x} y={slot.y+47} textAnchor="middle">{index===0?'HOST':`M${index}`} · {OFFICE_LABELS[slot.state]}</text>
      <g className="station-hover-label" aria-hidden="true"><rect x={slot.x-110} y={slot.y-296} width="220" height="33" rx="4"/><text x={slot.x} y={slot.y-274} textAnchor="middle">{slot.name.length>24?`${slot.name.slice(0,22)}…`:slot.name}</text></g>
      <rect className="reference-station-hit" x={slot.x-145} y={slot.y-255} width="290" height="310" rx="4"/>
    </g>)}
    {route&&flight&&<g key={flight.id} className="task-flight request-walk" aria-hidden="true">
      {!reduced&&<g className="request-walker"><g className="walking-bob">{character(slots.indexOf(from!),-31,-112,'WALKING')}</g><animateMotion dur="3.6s" calcMode="paced" fill="freeze" path={route.path}/></g>}
      <g className="request-route-caption"><rect x="1090" y="730" width="330" height="66" rx="5"/><text x="1105" y="755">{flight.kind==='back'?'Result returned':'Host request received'}</text><text x="1105" y="778" className="route-caption-small">Route animation · see live status for progress</text></g>
    </g>}
  </svg></div>;
}
