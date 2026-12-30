// Dependency-free logical DOM smoke test; does not test layout or a real browser.
// Usage: node scripts/test_explorer_frontend.cjs path/to/index.html
const fs=require("node:fs"),vm=require("node:vm"),assert=require("node:assert/strict");
const h=fs.readFileSync(process.argv[2],"utf8");
const payload=h.match(/<script type="application\/json" id="model">([\s\S]*?)<\/script>/)[1];
const js=h.match(/<script>([\s\S]*?)<\/script>/)[1];
class Element{
 constructor(tag){this.tagName=tag;this.children=[];this.handlers={};this.attrs={};this._text="";this.className="";this.value="";this.disabled=false}
 append(...x){this.children.push(...x);if(this.tagName==="select"&&!this.value)this.value=x[0]?.textContent??""}
 replaceChildren(...x){this.children=[];this._text="";this.append(...x)}
 set textContent(s){this._text=String(s);this.children=[]}
 get textContent(){return this._text+this.children.map(x=>x.textContent??"").join("")}
 get childElementCount(){return this.children.length}
 setAttribute(k,v){this.attrs[k]=v}
 addEventListener(k,f){this.handlers[k]=f}
 scrollIntoView(){}
}
const elements=new Map(),document={getElementById(k){if(!elements.has(k))elements.set(k,new Element("div"));return elements.get(k)},createElement:k=>new Element(k),createElementNS:(_,k)=>new Element(k)};
document.getElementById("model").textContent=payload;
const ctx=vm.createContext({document,window:{scrollTo(){}},innerWidth:1600,console});
vm.runInContext(js,ctx);
const run=s=>vm.runInContext(s,ctx);
const data=JSON.parse(payload);
assert.equal(document.getElementById("title").textContent,data.project_name);
for(const v of ["architecture","catalog","deployment","evidence","quality","overview"]){
 run("navigate("+JSON.stringify(v)+")");assert.ok(document.getElementById("content").childElementCount);
}
for(const root of data.operations){
 const id=JSON.stringify(root.root_function_id);
 for(const tab of ["journey","data","effects","deployment","explain"]){
  run("navigate('operation',"+id+","+JSON.stringify(tab)+")");
  assert.ok(document.getElementById("content").textContent.length);
 }
 run("cfg(O.get("+id+").functions[0],O.get("+id+"))");
 assert.ok(document.getElementById("content").textContent.includes("Local control flow"));
}
for(const x of data.graph.nodes){
 run("inspectNode("+JSON.stringify(x.id)+")");
 if(["component","module","class","function"].includes(x.kind))run("navigate('architecture',"+JSON.stringify(x.id)+")");
}
for(const [collection,fn] of [[data.graph.edges,"inspectEdge"],[data.graph.component_links,"inspectAggregate"],[data.data.nodes,"inspectData"],[data.data.edges,"inspectDataEdge"],[data.effects.observations,"inspectEffect"],[data.infrastructure.nodes,"inspectInfra"],[data.infrastructure.relationships,"inspectInfraEdge"]]){
 for(const record of collection)run(fn+"("+JSON.stringify(record.id)+")");
}
for(const id of Object.keys(data.semantic.evidence))run("inspectEvidence("+JSON.stringify(id)+")");
document.getElementById("search").value=data.graph.nodes.find(n=>n.kind==="function")?.label??"component";
run("navigate('search')");assert.match(document.getElementById("content").textContent,/matches/);
document.getElementById("clearInspector").handlers.click();assert.match(document.getElementById("inspection").textContent,/Inspect an element/);
console.log("PASS: navigation, operation tabs, CFG, symbol drilldown, all inspectors, citations and search (logical DOM; no browser layout).");
