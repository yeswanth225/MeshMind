export const MEMBER_POSITIONS=[{x:480,y:550},{x:800,y:550},{x:480,y:800},{x:800,y:800}];
export const HOST_POSITION={x:1260,y:560};

// Foot positions and rails are below the chairs, with a clear vertical aisle at x=1060.
export function requestRoute(from:{x:number;y:number},to:{x:number;y:number}){
  const points=[{x:from.x+70,y:from.y+40},{x:from.x+70,y:from.y+60},{x:1060,y:from.y+60},{x:1060,y:to.y+60},{x:to.x+165,y:to.y+60},{x:to.x+165,y:to.y+40},{x:to.x+70,y:to.y+40}];
  return {points,path:points.map((point,index)=>`${index?'L':'M'} ${point.x} ${point.y}`).join(' ')};
}
