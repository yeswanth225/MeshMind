import chokidar, { type FSWatcher } from 'chokidar';
import { relative,basename,dirname,isAbsolute } from 'node:path';

const ignoredDirs=new Set(['node_modules','.git','dist','build','coverage','.venv','venv','__pycache__','.pytest_cache','.next','.vite','.cache']);
const temporary=/^(?:\.#|~\$|\..*\.swp$)|(?:\.tmp|\.swp|~)$/i;
export type FileChange={path:string;change_type:'created'|'modified'|'renamed'|'deleted';old_path?:string;timestamp:string};
export function shouldIgnore(root:string,path:string,extra:string[]=[]):boolean{
  const rel=relative(root,path).replaceAll('\\','/');
  if(rel.startsWith('..')||isAbsolute(rel))return true;
  const parts=rel.split('/');
  return parts.some(x=>ignoredDirs.has(x))||temporary.test(basename(path))||extra.some(pattern=>rel===pattern||rel.startsWith(pattern.replace(/\/$/,'')+'/'));
}
export function watchWorkspace(root:string,emit:(event:FileChange)=>void,ignore:string[]=[],debounceMs=250):FSWatcher{
  const timers=new Map<string,NodeJS.Timeout>();
  const deleted=new Map<string,{path:string;timer:NodeJS.Timeout}>();
  const watcher=chokidar.watch(root,{ignoreInitial:true,ignored:path=>shouldIgnore(root,path,ignore),persistent:true,awaitWriteFinish:{stabilityThreshold:200,pollInterval:50}});
  const send=(path:string,change_type:FileChange['change_type'],old_path?:string)=>{
    if(shouldIgnore(root,path,ignore))return;
    const key=relative(root,path).replaceAll('\\','/');
    const existing=timers.get(key);if(existing)clearTimeout(existing);
    timers.set(key,setTimeout(()=>{timers.delete(key);emit({path:key,change_type,timestamp:new Date().toISOString(),...(old_path?{old_path}:{})});},debounceMs));
  };
  watcher.on('add',path=>{
    const dir=dirname(path);
    const previous=deleted.get(dir);
    if(previous){clearTimeout(previous.timer);deleted.delete(dir);send(path,'renamed',relative(root,previous.path).replaceAll('\\','/'));}
    else send(path,'created');
  });
  watcher.on('change',path=>send(path,'modified'));
  watcher.on('unlink',path=>{
    const dir=dirname(path);
    const old=deleted.get(dir);if(old){clearTimeout(old.timer);send(old.path,'deleted');}
    deleted.set(dir,{path,timer:setTimeout(()=>{deleted.delete(dir);send(path,'deleted');},debounceMs)});
  });
  const close=watcher.close.bind(watcher);
  watcher.close=async()=>{for(const timer of timers.values())clearTimeout(timer);for(const item of deleted.values())clearTimeout(item.timer);await close();};
  return watcher;
}
