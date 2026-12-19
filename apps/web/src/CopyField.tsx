import {useState} from 'react';

// LAN HTTP pages do not expose the secure-context Clipboard API.
export async function copyText(text:string){
  if(navigator.clipboard?.writeText){try{await navigator.clipboard.writeText(text);return;}catch{/* Try the user-initiated LAN fallback. */}}
  const previous=document.activeElement as HTMLElement|null;
  const field=document.createElement('textarea');field.value=text;field.setAttribute('readonly','');
  field.style.position='fixed';field.style.opacity='0';document.body.append(field);field.select();
  try{if(!document.execCommand('copy'))throw new Error('Select the text and copy it manually.');}
  finally{field.remove();previous?.focus();}
}

export function CopyField({label,value,buttonLabel='Copy',multiline=false}:{label:string;value:string;buttonLabel?:string;multiline?:boolean}){
  const [message,setMessage]=useState('');
  async function copy(){try{await copyText(value);setMessage('Copied.');}catch{setMessage('Copy unavailable. Select the text and copy it manually.');}}
  return <div className="connection-copy"><label>{label}{multiline?<textarea aria-label={label} value={value} readOnly rows={Math.min(7,value.split('\n').length+1)}/>:<input aria-label={label} value={value} readOnly/>}</label><button type="button" onClick={()=>void copy()}>{buttonLabel}</button>{message&&<span role="status">{message}</span>}</div>;
}
