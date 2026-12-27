import { useState } from "react";
import { ClipboardList } from "lucide-react";
const ids=["hq","sea","spanish","us"];
const stages={lead:"线索",qualified:"资格核查",solution:"需求与方案",quote:"报价评审",contract:"签约",delivery:"交付验收",collection:"回款",closed:"已关闭",lost:"未成交"} as const;
type Project={ref:string,region:string,stage:keyof typeof stages,owner:string,next:string,due:string|null,blocked:boolean};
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
 const [onlyExceptions,setOnlyExceptions]=useState(true);
 const today=local(now).slice(0,10);
 const active=(p:Project)=>p.stage!=="closed"&&p.stage!=="lost";
 const missing=(p:Project)=>active(p)&&(!p.owner.trim()||!p.next.trim()||!p.due);
 const overdue=(p:Project)=>active(p)&&!!p.due&&p.due<today;
 const exceptional=(p:Project)=>active(p)&&(p.blocked||missing(p)||overdue(p));
 const projects=crm?.projects;
 const rows=(projects??[]).filter(p=>active(p)&&(!onlyExceptions||exceptional(p))).sort((a,b)=>Number(exceptional(b))-Number(exceptional(a))||(a.due??"9999").localeCompare(b.due??"9999"));
 return <section className="work-block" aria-label="CRM销售闭环">
  <div className="regional-heading"><h3><ClipboardList size={18}/> CRM 销售闭环</h3><a href="http://newcrm.smartwuxi.com:18081" target="_blank" rel="noreferrer" style={{fontSize:13}}>进入 CRM ↗</a></div>
  <p className="muted" style={{marginTop:8}}>指标：{syncStatus(crm?.aggregateAt,now)} {stamp(crm?.aggregateAt)} · 项目：{syncStatus(crm?.projectsAt,now)} {stamp(crm?.projectsAt)}（北京时间）</p>
  {projects==null?<p className="quiet-note">尚未取得 CRM 项目快照，不能判断销售流程是否闭环。项目、阶段、下一步及期限在 CRM 维护。</p>:<>
    <div className="phase-strip" style={{marginTop:12}}><button aria-pressed={onlyExceptions} onClick={()=>setOnlyExceptions(true)}>待纠偏 {projects.filter(exceptional).length}</button><button aria-pressed={!onlyExceptions} onClick={()=>setOnlyExceptions(false)}>在途项目 {projects.filter(active).length}</button><span style={{padding:"8px 12px"}}>已关闭／未成交 {projects.filter(p=>!active(p)).length}</span></div>
    {rows.length?<div className="scorecard-overflow"><table className="scorecard-table"><thead><tr>{["项目编号","区域","阶段","负责人","下一步","期限","状态"].map(x=><th key={x}>{x}</th>)}</tr></thead><tbody>{rows.map(p=><tr key={p.ref}><td>{p.ref}</td><td>{names[ids.indexOf(p.region)]}</td><td>{stages[p.stage]}</td><td>{p.owner||"待明确"}</td><td>{p.next||"待明确"}</td><td>{p.due||"待明确"}</td><td>{[p.blocked?"受阻":"",overdue(p)?"逾期":"",missing(p)?"待补齐":""].filter(Boolean).join("、")||"正常"}</td></tr>)}</tbody></table></div>:<p className="quiet-note">{onlyExceptions?"快照内暂无待纠偏事项。":"快照内暂无在途项目。"}</p>}
    <p className="muted">只读 CRM；已关闭与未成交不等于签约。销售额及 MW 以核实合同汇总为准。</p>
  </>}
 </section>;
}
