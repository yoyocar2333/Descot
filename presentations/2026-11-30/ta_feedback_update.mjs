// Apply once to the inspected 21-slide v4 deck. Preserve all measured tables.
const C={ink:'#182C46',teal:'#007F81',muted:'#596777',line:'#CCD5DC',white:'#FFFFFF',amber:'#B16B20'};
const refs={4:'https://github.com/qqq-wisc/wisq/tree/97c12a5e22cf16e37288c60a0a5735c58c6fe8ca',6:'https://github.com/yoyocar2333/Descot/tree/35142efc13353da524508f5fc41dadcd2d68458a',1:'https://doi.org/10.1145/3720416'};
const style=(size,bold=false,color=C.ink)=>({typeface:'Arial',fontSize:`${size}pt`,color,bold,insets:0,autoFit:'none',alignment:'left',verticalAlignment:'top'});
function text(s,t,x,y,w,h,size,bold=false,color=C.ink){const a=s.shapes.add({name:`v5-${x}-${y}`,geometry:'textbox',position:{left:x,top:y,width:w,height:h},fill:'none',line:{style:'solid',fill:'none',width:0}});a.text=t;a.text.style=style(size,bold,color);for(const [k,url]of Object.entries(refs))if(t.includes(`[${k}]`))a.text.get(`[${k}]`).link={uri:url,isExternal:true};return a;}
const edits=[
['sh/jatcvm50','Criticality plus next-front feasibility','The limitation we target in DASCOT routing',32,true],
['sh/i9kb2hof','Our extension adds a next-front routing trial to the original criticality score.','Criticality captures downstream dependencies. The reward scores only the current step.',19,false,C.muted],
['sh/0fyhcji5','R1 = sum of c(g) over gates routed now','Original: R₁ = sum of c(g) over gates routed now',28,true,C.teal],
['sh/lg7ilozq','Original search','Limitation',23,true,C.teal],
['sh/ydwza90z','Search ready-front orders to improve the reward of the current step.','Equal current rewards can lead to different next-front routes.',21,false,C.muted],
['sh/ze50jehk','Our extension','Proposed change',23,true],
['sh/83y1gji1','Trial-route the next ready front to distinguish equal current rewards.','Trial-route the next front. Execute only the chosen current step.',21,false,C.muted],
['sh/j6hg7yl0','Two48: bounded order search with lookahead','One extra routing trial',32,true],
['sh/y58zyt4f','R₁ = current routed criticality. R₂ = R₁ + one next-front routing reward.','R₂ = current reward + next-front trial reward. Execute the current step, then recompute.',19,false,C.muted],
['sh/udcba98b','Decision-horizon trade-off in a measured case','Benefits and costs of the extra routing trial',32,true],
['sh/velsje9w','Frozen random36_s67 · SquareSparse · seed 3. Complete route comparison.','Benefit: the next-front trial tests actual routing feasibility before choosing the current step.',19,false,C.muted],
['sh/94relcbi','This case adds one routing step (+5.56%).','Cost: more route calls. A short horizon can still choose a longer complete route.',21,true,C.amber],
['sh/o3ids7ax','Next: investigate how decision horizon affects complete-route quality [6].','Measured example: random36_s67, SquareSparse, seed 3. Two48 adds one step (+5.56%) [6].',17,false,C.muted]
];
export async function apply(p,notes){
  if(p.slides.items.length!==21)throw Error('Expected the inspected 21-slide v4 deck');
  const inspected=[];for(const i of [5,7,16])inspected.push(...(await p.inspect({select:`$.slides[${i}].elements[*]`,include:['id','text']})).records);
  for(const [id,before]of edits){const r=inspected.filter(r=>r.id===id);if(r.length!==1||r[0].text!==before)throw Error(`Current text changed: ${id}`);}
  const old=[...p.slides.items];
  for(const [id,before,after,size,bold,color]of edits){const a=p.resolve(id);a.text=after;a.text.style=style(size,bold,color||C.ink);}
  const newSlide=p.slides.add({width:1280,height:720});newSlide.size={width:1280,height:720};newSlide.background.fill=C.white;
  text(newSlide,'Original code and our changes',64,45,1152,78,32,true);
  text(newSlide,'The upstream source stays unchanged. Our extensions live in separate Python modules.',64,135,1152,66,19,false,C.muted);
  const values=[['Component','Reused from wisq','Our change'],['Mapping and architecture','Frozen author mapping and layout','Shared inputs for every method'],['Path construction','route_gate and try_order','Reuse the same path primitive'],['Native enumeration / SA','Original search and parameters','Author + Two adds a reward callback'],['Bounded order search','Criticality and path primitive','One48 / Two48 add an order stream and budget']];
  const t=newSlide.tables.add({rows:5,columns:3,left:64,top:226,width:1152,height:310,columnWidths:[270,424,458],values});t.borders.assign({style:'solid',fill:C.line,width:.7});
  for(let r=0;r<5;r++){t.rows[r].height=62;for(let c=0;c<3;c++){const a=t.getCell(r,c);a.fill=r===0?C.ink:r%2?C.white:'#F4F7F8';a.text.style={...style(18,r===0,r===0?C.white:C.ink),insets:{left:12,right:8,top:9,bottom:6}};}}
  text(newSlide,'Reward extension: author_two_step.py, FrontReward.score',64,556,1152,35,21,true,C.teal);
  text(newSlide,'Live demo: python run_ta_walkthrough.py --output results/ta_live_01',64,603,1152,34,18,false,C.ink);
  text(newSlide,'Original code [4]. Routing extensions [6]. Exact functions and run instructions accompany the code.',64,650,1152,21,13,false,C.muted);
  newSlide.shapes.add({name:'v5-footer-line',geometry:'line',position:{left:64,top:674,width:1152,height:.1},fill:'none',line:{style:'solid',fill:C.line,width:1}});
  text(newSlide,'DASCOT  /  ROUTING DEPTH AND COMPILATION COST',64,687,1030,20,11,false,C.muted);
  text(newSlide,'09',1160,684,56,24,13,false,C.muted);
  // Put the paper-based motivation before the circuit and measured improvement.
  old[5].moveTo(3);
  newSlide.moveTo(8);
  const all=[...p.slides.items];
  for(let i=0;i<all.length;i++){
    const rows=(await p.inspect({select:`$.slides[${i}].elements[*]`,include:['id','text','position']})).records;
    const footer=rows.filter(r=>r.position?.left===1160&&r.position?.top===684);if(footer.length!==1)throw Error('Missing page number');p.resolve(footer[0].id).text=String(i+1).padStart(2,'0');
    if(notes?.[i]){all[i].speakerNotes.text=`建議時間 ${notes[i].seconds} 秒\n\n${notes[i].script}\n\n${notes[i].scope||''}\n\n${notes[i].source_text||'Sources: '+Object.values(refs).join('\n')}`;}
  }
  return {slides:22,purpose:'Paper limitation, simple two-step explanation, benefits/costs and executable code ownership',new_routing_demo_executions:6,new_shots:0};
}
