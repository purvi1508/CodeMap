const data=JSON.parse(document.querySelector('#records').textContent);
const {rows,focus,base}=data, ids=Object.keys(rows), select=document.querySelector('#functions');
function el(tag,text,parent){
 const n=document.createElement(tag); n.textContent=text; parent.append(n);return n
}
function jump(id,parent,title){
 const b=el('button',title||rows[id].name,parent);b.className='inline';b.onclick=()=>visit(1,id,b)
}
function source(f,lines,parent){
 const ref=el(base?'a':'span',f.file+' · '+lines,parent);
 if(base){ref.href=base+f.file.split('/').map(encodeURIComponent).join('/')+'#L'+lines.split(/[ ,–]/)[0];ref.target='_blank';ref.rel='noopener'}
}
function filter(q){
 select.replaceChildren();
 for(const id of ids)if(id.toLowerCase().includes(q.toLowerCase())) el('option',rows[id].name+' · '+rows[id].file,select).value=id;
}
function inspect(id){
 if(!rows[id])return;
 show(1);
 const f=rows[id], box=document.querySelector('#functionInfo');
 box.replaceChildren();
 if(!Array.from(select.options).some(o=>o.value===id)){search.value='';filter('')}
 select.value=id;
 el('h3',f.name,box);source(f,f.start+'–'+f.end,box);
 el('pre',f.signature||f.name,box);
 if(f.summary.purpose){
 el('small','SAVED AI SUMMARY · CHECK AGAINST SOURCE',box);
 for(const [key,label] of Object.entries({purpose:'Purpose',inputs:'Receives',outputs:'Produces',notes:'Notes'})){
 if(f.summary[key]){el('b',label,box);el('p',f.summary[key],box)}
 }}else el('p','No saved summary. Use the source and indexed relationships below.',box);
 el('h3','How does the entry point reach this function?',box);
 if(id===focus)el('p','This is the selected entry point.',box);
 else if(!('parent' in f))el('p','No resolved path from the selected operation. Dynamic calls may be missing.',box);
 else {
 let path=[id];while(rows[path[0]].parent) path.unshift(rows[path[0]].parent);
 path.forEach((x,i)=>{if(i)box.append(' → ');jump(x,box)});
 el('p','One shortest path in the static graph. Branch conditions and runtime order are unknown.',box);
 }
 for(const [key,title] of [['calls','What can it call?'],['callers','Who could be affected by a change?']]){
 el('h3',title,box);let list=Object.entries(f[key]);
 if(!list.length)el('p','No direct link resolved in this index.',box);
 for(const [x,lines] of list){
 const line=el('div','',box);jump(x,line);source(key==='calls'?f:rows[x],lines.join(', '),line)
 }}
 if(f.other.length){const more=el('details','',box);el('summary',f.other.length+' calls without a resolved function link',more);
 for(const [name,line,status] of f.other)el('p',name+' · line '+line+' · '+status,more)}
}
const search=document.querySelector('#search');
search.oninput=()=>{filter(search.value);if(select.value)inspect(select.value);else document.querySelector('#functionInfo').textContent='No matching symbol.'};

// Keep the previous panel, symbol and reading position together. The in-memory
// stack also works in preview frames where the History API may be unavailable.
const back=document.createElement('button');
back.id='guideBack';
back.style.cssText='position:sticky;top:8px;z-index:2;background:#086960;color:white;width:fit-content;padding:9px 14px;margin-bottom:14px';
pages[1].prepend(back);
const steps=[];
let position=0, nativeHistory=true;
function snapshot(trigger){
 const panel=pages.findIndex(p=>!p.hidden);
 return {panel,id:select.value,query:search.value,y:window.scrollY,
         expanded:!!document.querySelector('#functionInfo details[open]'),
         button:trigger?Array.from(pages[panel].querySelectorAll('button')).indexOf(trigger):-1};
}
function updateBack(){
 const prev=steps[position-1];
 back.hidden=!prev;
 back.style.top=matchMedia("(max-width:800px)").matches ? (document.querySelector("nav").offsetHeight+8)+"px" : "8px";
 if(!prev)return;
 const label=prev.panel===1 ? rows[prev.id]?.name || 'function search'
             :prev.panel===0 ? 'guide' : tabs[prev.panel].textContent;
 back.textContent='← Back to '+label;
}
function restore(index){
 const state=steps[index];
 if(!state)return;
 position=index;
 search.value=state.query;
 filter(state.query);
 if(state.id)inspect(state.id);
 else document.querySelector('#functionInfo').textContent='No matching symbol.';
 const details=document.querySelector('#functionInfo details');
 if(details)details.open=state.expanded;
 show(state.panel);
 updateBack();
 const target=pages[state.panel].querySelectorAll('button')[state.button];
 if(target)target.focus({preventScroll:true});
 window.scrollTo(0,state.y);
}
function visit(panel,id,trigger){
 if(panel===1 && id && !rows[id])return;
 const current=snapshot(trigger);
 if(panel===current.panel && (!id || id===current.id)){
   window.scrollTo(0,0);return;
 }
 steps[position]=current;
 steps.length=++position;
 if(nativeHistory){
   try{history.pushState({guideStep:position},'')}catch{nativeHistory=false}
 }
 if(id)inspect(id);else show(panel);
 updateBack();
 if(panel===1)back.focus({preventScroll:true});
 window.scrollTo(0,0);
 steps[position]=snapshot();
}
filter('');inspect(focus);show(0);updateBack();
steps[0]=snapshot();
try{
 history.scrollRestoration='manual';
 history.replaceState({guideStep:0},'');
}catch{nativeHistory=false}
window.addEventListener('popstate',event=>{
 const index=event.state?.guideStep;
 if(!nativeHistory || !Number.isInteger(index) || !steps[index])return;
 const current=snapshot();
 current.button=steps[position].button;
 steps[position]=current;
 restore(index);
});
window.addEventListener("resize",updateBack);
back.onclick=()=>{
 if(!position)return;
 if(nativeHistory)history.back();else restore(position-1);
};
tabs.forEach((tab,i)=>tab.onclick=()=>visit(i));
let selectedBeforeChange=select.value;
select.onfocus=()=>{selectedBeforeChange=select.value};
select.onchange=()=>{
 const next=select.value;
 select.value=selectedBeforeChange;
 visit(1,next);
 selectedBeforeChange=next;
};
document.querySelectorAll('[data-symbol]').forEach(b=>b.onclick=()=>{
 const id=ids.find(k=>rows[k].name===b.dataset.symbol&&rows[k].file==='src/rlm/core.py');
 if(id)visit(1,id,b);
});
const depth=document.querySelector('#depth');
if(depth){depth.oninput=()=>{let d=Number(depth.value);document.querySelector('#dvalue').textContent=d;
document.querySelector('#decision').textContent=d===0?'No recursive helper is exposed. Local Python inspection is still available.':d===1?'The first subquery takes the leaf branch. No child RLM is created.':'A child can start at depth 1. If each child asks again, a request from depth '+(d-1)+' takes the leaf branch. Earlier termination remains possible.'};depth.oninput()}
