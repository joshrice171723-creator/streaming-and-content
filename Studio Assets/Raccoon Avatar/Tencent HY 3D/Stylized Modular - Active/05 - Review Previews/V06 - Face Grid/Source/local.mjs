import {createRequire} from 'node:module';
import {readFileSync as read,writeFileSync as write,existsSync} from 'node:fs';
import {join,resolve} from 'node:path';
import {pathToFileURL} from 'node:url';
import {createHash} from 'node:crypto';
const dep=join(process.env.USERPROFILE,'.cache','codex-runtimes','codex-primary-runtime','dependencies','node','node_modules');
const require=createRequire(import.meta.url), {chromium}=require(join(dep,'playwright'));
const src=import.meta.dirname,dir=resolve(src,'..'),base=resolve(dir,'..'),proj=resolve(base,'..');
const ref=join(proj,'01 - References','01_raccoon_crop.png'),face="C:/Users/joshr/Desktop/Streaming & Content/Studio Assets/Raccoon Avatar/Tencent HY 3D/Stylized Modular - Active/05 - Review Previews/V06 - Cheek Tips T01/Review/Face.png";
const url=file=>pathToFileURL(file).href;
const png=file=>'data:image/png;base64,'+read(file).toString('base64');
const hash=file=>createHash('sha256').update(read(file)).digest('hex');
const shell=join(process.env.LOCALAPPDATA,'ms-playwright','chromium_headless_shell-1254','chrome-headless-shell-win64','chrome-headless-shell.exe');
const chrome=async()=>chromium.launch({...(existsSync(shell)?{executablePath:shell}:{}),headless:true,args:['--disable-gpu','--disable-background-networking','--disable-component-update','--no-default-browser-check','--disable-extensions']});
export {dep,require,read,write,existsSync,join,resolve,pathToFileURL,src,dir,base,proj,ref,face,url,png,hash,chrome};

