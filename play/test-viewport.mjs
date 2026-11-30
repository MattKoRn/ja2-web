import fs from 'node:fs';
import assert from 'node:assert/strict';
const src=fs.readFileSync(new URL('./index.html',import.meta.url),'utf8');
const start=src.indexOf('var EDIT_SCREEN =');
const end=src.indexOf('// Pre-create the Web Audio context',start);
assert(start>=0 && end>start);
const code=src.slice(start,end);
const values={};
const canvas={width:640,height:480,style:{setProperty(k,v){values[k]=parseFloat(v);}}};
const window={innerWidth:1920,innerHeight:1080,__ja2Booted:false,addEventListener(){}};
const document={getElementById(id){return id==='canvas'?canvas:{addEventListener(){},setAttribute(){}};},addEventListener(){}};
const location={search:''};
const api=new Function('window','document','location','setInterval','MutationObserver',code+';return {layoutCanvas,computeStartResolution};')(window,document,location,()=>{},class{observe(){}});
api.layoutCanvas();
assert.deepEqual(values,{});
window.__ja2Booted=true;
for(const [w,h] of [[1920,1080],[1366,768],[3440,1440],[800,1200],[640,480]]){
  window.innerWidth=w;window.innerHeight=h;
  for(const screen of [5,19,0,11,1,10,15]){
    window.__ja2SetScreen(screen);api.layoutCanvas();
    assert.deepEqual(values,{width:w,height:h,left:0,top:0});
  }
}
window.innerWidth=1920;window.innerHeight=1080;
canvas.width=1280;canvas.height=720;
window.__ja2SetScreen(5);api.layoutCanvas();
assert.deepEqual(values,{width:1920,height:1080,left:0,top:0});
window.__ja2SetScreen(1);
assert.deepEqual(values,{width:3840,height:1620,left:-960,top:-270});
window.__ja2SetScreen(14);
assert.deepEqual(values,{width:3840,height:1620,left:-960,top:-270});
for(const [query,expected] of [['','640x480'],['?res=classic','640x480'],['?res=window','1920x1080'],['?res=1280x720','1280x720'],['?res=320x200','640x480']]){
  location.search=query;assert.equal(api.computeStartResolution(),expected);
}
console.log('viewport regression tests passed');
