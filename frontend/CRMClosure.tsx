import { useState } from "react";
import { ClipboardList } from "lucide-react";
const ids=["hq","sea","spanish","us"];
export const stages={lead:"线索获取",qualified:"商机确认",solution:"解决方案",negotiation:"商务谈判",tender:"招投标",won:"成功结案",lost:"失败结案"} as const;
const legacy={quote:true,contract:true,delivery:true,collection:true,closed:true} as const;
type Stage=keyof typeof stages;
type Legacy=keyof typeof legacy;
const isLegacy=(s:Stage|Legacy):s is Legacy=>Object.hasOwn(legacy,s);
const label=(s:Stage|Legacy)=>isLegacy(s)?"待CRM同步":stages[s];
type Project={ref:string,region:string,stage:Stage|Legacy,owner:string,next:string,due:string|null,blocked:boolean};
export type CRMData={aggregateAt:number|null,projectsAt:number|null,projects:Project[]|null};
const local=(t:number)=>new Date(t+28800000).toISOString();
const stamp=(t:number|null|undefined)=>t?local(t).slice(0,16).replace("T"," "):"尚未验证";
export function syncStatus(t:number|null|undefined,now:number){
 if(!t)return "尚未同步";
 // The last two expected refreshes are 12:00 and 21:00 local time. Allow a 1h margin.
 const d=local(now).slice(0,10), noon=Date.parse(d+"T12:00:00+08:00"), night=Date.parse(d+"T21:00:00+08:00");
 const expected=now>=night+3600000?night:now>=noon+3600000?noon:night-86400000;
 return t<expected-900000?"超时 · 上次有效数据":"已同步";
}
export function CRMClosure({crm,now,names}:{crm:CRMData|null,now:number,names:string[]}){
 const [filter,setFilter]=useState<Stage|"exceptions"|"active"|"legacy">("exceptions");
 const today=local(now).slice(0,10);
 const active=(p:Project)=>!isLegacy(p.stage)&&p.stage!=="won"&&p.stage!=="lost";
 const missing=(p:Project)=>active(p)&&(!p.owner.trim()||!p.next.trim()||!p.due);
 const overdue=(p:Project)=>active(p)&&!!p.due&&p.due<today;
 const exceptional=(p:Project)=>isLegacy(p.stage)||active(p)&&(p.blocked||missing(p)||overdue(p));
 const projects=crm?.projects;
 const rows=(projects??[]).filter(p=>filter==="exceptions"?exceptional(p):filter==="active"?active(p):filter==="legacy"?isLegacy(p.stage):p.stage===filter).sort((a,b)=>Number(exceptional(b))-Number(exceptional(a))||(a.due??"9999").localeCompare(b.due??"9999"));
 return <section className="work-block" aria-label="CRM销售闭环">
  <div className="regional-heading"><h3><ClipboardList size={18}/> CRM 销售闭环</h3><a href="http://newcrm.smartwuxi.com:18081" target="_blank" rel="noreferrer" style={{fontSize:13}}>进入 CRM ↗</a></div>
  <p className="muted" style={{marginTop:8}}>指标：{syncStatus(crm?.aggregateAt,now)} {stamp(crm?.aggregateAt)} · 项目：{syncStatus(crm?.projectsAt,now)} {stamp(crm?.projectsAt)}（北京时间）</p>
  <div className="scorecard-overflow" style={{marginTop:12}}><table className="scorecard-table sales-stage-table" aria-label="四区CRM项目阶段"><thead><tr><th scope="col">CRM阶段</th>{ids.map((id,i)=><th scope="col" key={id}>{names[i]||id}</th>)}<th scope="col">合计</th></tr></thead>
    <tbody>{(Object.entries(stages) as [Stage,string][]).map(([key,name])=><tr key={key}><th scope="row"><button type="button" aria-pressed={filter===key} disabled={projects==null} onClick={()=>setFilter(key)} style={{color:filter===key?"#255ad3":undefined,fontWeight:filter===key?700:500,textAlign:"left"}}>{name}</button></th>{ids.map(id=><td key={id}>{projects==null?"—":projects.filter(p=>p.region===id&&p.stage===key).length}</td>)}<td>{projects==null?"—":projects.filter(p=>p.stage===key).length}</td></tr>)}</tbody></table></div>
  {projects==null?<p className="quiet-note">尚未取得 CRM 项目快照，不能判断销售流程是否闭环。项目、阶段、下一步及期限在 CRM 维护。</p>:<>
    <div className="phase-strip" style={{marginTop:12}}><button aria-pressed={filter==="exceptions"} onClick={()=>setFilter("exceptions")}>待纠偏 {projects.filter(exceptional).length}</button><button aria-pressed={filter==="active"} onClick={()=>setFilter("active")}>在途项目 {projects.filter(active).length}</button>{projects.some(p=>isLegacy(p.stage))&&<button aria-pressed={filter==="legacy"} onClick={()=>setFilter("legacy")}>待CRM同步 {projects.filter(p=>isLegacy(p.stage)).length}</button>}</div>
    <p className="muted">{filter==="exceptions"?"待纠偏项目":filter==="active"?"在途项目":filter==="legacy"?"待CRM同步":stages[filter]} · {rows.length} 项（点击上方阶段查看明细）</p>
    {rows.length?<div className="scorecard-overflow"><table className="scorecard-table"><thead><tr>{["项目编号","区域","阶段","负责人","下一步","期限","状态"].map(x=><th key={x}>{x}</th>)}</tr></thead><tbody>{rows.map(p=><tr key={p.ref}><td>{p.ref}</td><td>{names[ids.indexOf(p.region)]}</td><td>{label(p.stage)}</td><td>{p.owner||"待明确"}</td><td>{p.next||"待明确"}</td><td>{p.due||"待明确"}</td><td>{isLegacy(p.stage)?"待确认":!active(p)?"已结案":[p.blocked?"受阻":"",overdue(p)?"逾期":"",missing(p)?"待补齐":""].filter(Boolean).join("、")||"正常"}</td></tr>)}</tbody></table></div>:<p className="quiet-note">{filter==="exceptions"?"快照内暂无待纠偏事项。":"快照内暂无此类项目。"}</p>}
    <p className="muted">只读 CRM；仅按七个阶段统计，待同步记录不计入阶段数量。销售额及 MW 以核实合同汇总为准。</p>
  </>}
 </section>;
}
