// Minimal deterministic DOM harness: event/graph smoke, not browser rendering.
const fs = require('node:fs'), vm = require('node:vm'), assert = require('node:assert/strict');
class N {
  constructor(tag){this.tagName=tag;this.children=[];this.dataset={};this.attrs={};this.className='';this.textContent='';this.value='';this.classList={toggle:(k,on)=>{const s=new Set(this.className.split(' ').filter(Boolean));if(on)s.add(k);else s.delete(k);this.className=[...s].join(' ')}}}
  append(...n){for(const v of n){if(typeof v==='string')continue;this.children.push(v);if(this.tagName==='select'&&this.children.length===1)this.value=v.value}}
  replaceChildren(...n){this.children=[];this.textContent='';if(this.tagName==='select')this.value='';this.append(...n)}
  setAttribute(k,v){this.attrs[k]=String(v);if(k==='class')this.className=String(v)}
  descendants(){return this.children.flatMap(x=>[x,...x.descendants()])}
  querySelectorAll(s){return this.descendants().filter(x=>s==='[data-ident]'?x.dataset.ident!==undefined:s==='.active-step.node'?x.className.includes('active-step')&&x.className.includes('node'):false)}
  querySelector(s){return this.querySelectorAll(s)[0]}
  scrollIntoView(){}scrollTo(){}
}
const model=JSON.parse(fs.readFileSync(process.argv[2],'utf8'));
const ids={};for(const x of ['data','project','operation','metrics','modes','listtitle','listhelp','filter','category','items','graphtitle','graphhelp','legend','prev','next','step','minus','plus','reset','viewport','graph','emptygraph','graphnote','details','coverage','limits'])ids[x]=new N(['operation','category'].includes(x)?'select':'div');
ids.data.textContent=JSON.stringify(model);
const document={getElementById:id=>ids[id],createElement:t=>new N(t),createElementNS:(_,t)=>new N(t),querySelectorAll:()=>Object.values(ids)};
vm.runInNewContext(fs.readFileSync(process.argv[3],'utf8'),{document,console});
const byMode=mode=>ids.modes.children.find(b=>b.dataset.mode===mode).onclick();
const nodes=()=>ids.graph.descendants().filter(x=>x.className.split(' ').includes('node'));
const edges=()=>ids.graph.descendants().filter(x=>x.className.split(' ').includes('edge'));
assert.equal(nodes().length,model.operations[0].functions.length);
assert.equal(edges().length,model.operations[0].calls.length);
ids.items.children[1].onclick();
assert.equal(nodes().length,model.operations[0].call_paths[0].edge_ids.length+1);
assert.equal(ids.step.textContent,'1 / '+nodes().length);
ids.next.onclick();assert.equal(ids.step.textContent,'2 / '+nodes().length);
ids.prev.onclick();assert.equal(ids.step.textContent,'1 / '+nodes().length);
byMode('cfg');assert.equal(nodes().length,model.operations[0].functions[0].cfg.nodes.length);
byMode('data');assert.equal(edges().length,model.operations[0].data_paths[0].edge_ids.length);
nodes()[0].onclick();assert.ok(ids.details.children.length>3);
ids.filter.value='no-such-data-node-999';ids.filter.oninput();assert.equal(ids.items.children[0].className,'empty');
byMode('effects');assert.equal(nodes().length,2);
ids.items.children[model.operations[0].effects.length].onclick();
assert.equal(edges().length,model.operations[0].effect_paths[0].edge_ids.length+1);
byMode('boundaries');assert.equal(nodes().length,2);assert.equal(edges().length,1);
byMode('deployment');assert.equal(ids.emptygraph.hidden,false);
byMode('calls');ids.plus.onclick();ids.minus.onclick();assert.ok(nodes().length);
console.log('Interactive DOM handler smoke passed');
