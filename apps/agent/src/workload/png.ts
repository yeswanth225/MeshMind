import { deflateSync,inflateSync } from 'node:zlib';

const signature=Buffer.from([137,80,78,71,13,10,26,10]);
const maxBytes=5*1024*1024,maxPixels=16_000_000;
type Header={width:number;height:number;depth:number;color:number;interlace:number};
function crc32(data:Buffer):number{
  let crc=0xffffffff;
  for(const byte of data){crc^=byte;for(let bit=0;bit<8;bit++)crc=(crc>>>1)^((crc&1)?0xedb88320:0);}
  return (crc^0xffffffff)>>>0;
}
function parse(data:Buffer):{header:Header;compressed:Buffer}{
  if(data.length<57||data.length>maxBytes||!data.subarray(0,8).equals(signature))throw new Error('Invalid PNG signature or file size');
  let offset=8,header:Header|undefined;const pieces:Buffer[]=[];let ended=false;
  while(offset+12<=data.length){
    const size=data.readUInt32BE(offset),end=offset+12+size;if(size>data.length||end>data.length)throw new Error('Truncated PNG chunk');
    const name=data.toString('ascii',offset+4,offset+8),payload=data.subarray(offset+8,offset+8+size),expected=data.readUInt32BE(offset+8+size);
    if(crc32(data.subarray(offset+4,offset+8+size))!==expected)throw new Error('PNG checksum mismatch');
    if(offset===8&&name!=='IHDR')throw new Error('PNG header must be first');
    if(name==='IHDR'){
      if(header||size!==13)throw new Error('Invalid PNG header');
      header={width:payload.readUInt32BE(0),height:payload.readUInt32BE(4),depth:payload[8],color:payload[9],interlace:payload[12]};
      if(!header.width||!header.height||header.width*header.height>maxPixels)throw new Error('PNG exceeds the pixel limit');
      if(header.depth!==8||![0,2,4,6].includes(header.color)||payload[10]!==0||payload[11]!==0||header.interlace!==0)throw new Error('Unsupported PNG format (8-bit, non-interlaced gray/RGB/RGBA only)');
    }else if(name==='IDAT'){
      if(!header||ended)throw new Error('Invalid PNG image-data ordering');pieces.push(payload);
    }else if(name==='IEND'){
      if(size!==0)throw new Error('Invalid PNG end chunk');ended=true;offset=end;break;
    }
    offset=end;
  }
  if(!header||!pieces.length||!ended||offset!==data.length)throw new Error('Incomplete PNG image');
  const compressed=Buffer.concat(pieces);if(compressed.length>maxBytes)throw new Error('PNG compressed data exceeds the limit');return {header,compressed};
}
function paeth(a:number,b:number,c:number):number{const p=a+b-c,pa=Math.abs(p-a),pb=Math.abs(p-b),pc=Math.abs(p-c);return pa<=pb&&pa<=pc?a:pb<=pc?b:c;}
function rgba(data:Buffer,header:Header,compressed:Buffer):Buffer{
  const channels=({0:1,2:3,4:2,6:4} as Record<number,number>)[header.color];
  const stride=header.width*channels,expected=(stride+1)*header.height;
  let raw:Buffer;
  try{raw=inflateSync(compressed,{maxOutputLength:expected+1});}catch{throw new Error('Invalid PNG image stream');}
  if(raw.length!==expected)throw new Error('PNG scanline length does not match its dimensions');
  const pixels=Buffer.alloc(stride*header.height),previous=Buffer.alloc(stride);
  for(let y=0;y<header.height;y++){
    const rowStart=y*(stride+1),filter=raw[rowStart];if(filter>4)throw new Error('Unsupported PNG row filter');
    const current=Buffer.alloc(stride);
    for(let x=0;x<stride;x++){
      const source=raw[rowStart+1+x],left=x>=channels?current[x-channels]:0,up=previous[x],upperLeft=x>=channels?previous[x-channels]:0;
      const predictor=filter===0?0:filter===1?left:filter===2?up:filter===3?Math.floor((left+up)/2):paeth(left,up,upperLeft);
      current[x]=(source+predictor)&255;
    }
    current.copy(pixels,y*stride);current.copy(previous);
  }
  const output=Buffer.alloc(header.width*header.height*4);
  for(let pixel=0;pixel<header.width*header.height;pixel++){
    const src=pixel*channels,dst=pixel*4;
    if(header.color===6){pixels.copy(output,dst,src,src+4);}
    else if(header.color===2){output[dst]=pixels[src];output[dst+1]=pixels[src+1];output[dst+2]=pixels[src+2];output[dst+3]=255;}
    else if(header.color===4){output[dst]=pixels[src];output[dst+1]=pixels[src];output[dst+2]=pixels[src];output[dst+3]=pixels[src+1];}
    else{output[dst]=pixels[src];output[dst+1]=pixels[src];output[dst+2]=pixels[src];output[dst+3]=255;}
  }
  return output;
}
function chunk(name:string,payload:Buffer):Buffer{
  const type=Buffer.from(name,'ascii'),result=Buffer.alloc(payload.length+12);result.writeUInt32BE(payload.length,0);type.copy(result,4);payload.copy(result,8);result.writeUInt32BE(crc32(result.subarray(4,payload.length+8)),payload.length+8);return result;
}
export function resizePng(data:Buffer,maxWidth:number,maxHeight:number):{content:Buffer;width:number;height:number;inputWidth:number;inputHeight:number}{
  if(!Number.isInteger(maxWidth)||!Number.isInteger(maxHeight)||maxWidth<1||maxHeight<1||maxWidth>4096||maxHeight>4096)throw new Error('Resize bounds are invalid');
  const {header,compressed}=parse(data),source=rgba(data,header,compressed);
  const scale=Math.min(1,maxWidth/header.width,maxHeight/header.height),width=Math.max(1,Math.floor(header.width*scale)),height=Math.max(1,Math.floor(header.height*scale));
  const stride=width*4,scanlines=Buffer.alloc((stride+1)*height);
  for(let y=0;y<height;y++){
    const line=y*(stride+1);scanlines[line]=0;
    const sy=Math.min(header.height-1,Math.floor(y*header.height/height));
    for(let x=0;x<width;x++){
      const sx=Math.min(header.width-1,Math.floor(x*header.width/width)),from=(sy*header.width+sx)*4,to=line+1+x*4;
      source.copy(scanlines,to,from,from+4);
    }
  }
  const ihdr=Buffer.alloc(13);ihdr.writeUInt32BE(width,0);ihdr.writeUInt32BE(height,4);ihdr[8]=8;ihdr[9]=6;
  const encoded=Buffer.concat([signature,chunk('IHDR',ihdr),chunk('IDAT',deflateSync(scanlines)),chunk('IEND',Buffer.alloc(0))]);
  if(encoded.length>maxBytes)throw new Error('Resized output exceeds the 5 MiB limit');
  return {content:encoded,width,height,inputWidth:header.width,inputHeight:header.height};
}
