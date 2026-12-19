import {open,realpath,stat} from 'node:fs/promises';
import {join,sep} from 'node:path';

export const imageNames=Array.from({length:10},(_,i)=>`image-${String(i+1).padStart(2,'0')}.png`);
export type ImageMetadata={name:string;width:number;height:number;size_bytes:number};

export async function inspectDemoImages(workspace:string,names:string[]):Promise<ImageMetadata[]>{
  if(!Array.isArray(names)||names.length<1||names.length>10||names.some(n=>!imageNames.includes(n))||new Set(names).size!==names.length)throw new Error('Only the fixed demo image set is allowed');
  const root=await realpath(workspace);
  const results:ImageMetadata[]=[];
  for(const name of names){
    const path=await realpath(join(root,'demo-images',name));
    if(!path.startsWith(root+sep))throw new Error('Image outside registered workspace');
    const info=await stat(path);
    if(!info.isFile()||info.size<24||info.size>5_000_000)throw new Error('Invalid demo image size');
    const file=await open(path,'r');
    const header=Buffer.alloc(24);
    try{await file.read(header,0,24,0);}finally{await file.close();}
    if(!header.subarray(0,8).equals(Buffer.from([137,80,78,71,13,10,26,10]))||header.toString('ascii',12,16)!=='IHDR')throw new Error('Demo file is not a PNG');
    const width=header.readUInt32BE(16),height=header.readUInt32BE(20);
    if(!width||!height||width>10000||height>10000)throw new Error('Invalid PNG dimensions');
    results.push({name,width,height,size_bytes:info.size});
  }
  return results;
}
