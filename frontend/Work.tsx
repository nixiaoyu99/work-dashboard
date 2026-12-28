"use client";
import { useState, type ReactNode } from "react";
import { BellRing, ChevronDown, ChevronRight, ClipboardList } from "lucide-react";
import { focus, immediately, phases, urgency, alarmAt, dueAt } from "./work-model";
import type { WorkItem,Report } from "./work-model";
import type { Task } from "./model";
import { Modal } from "./ui";

export function projectRecords(report:Report|null,now:number):Task[]{
  if(!report)return [];
  return report.items.map(w=>{
    const due=w.date?dueAt(w):null;
    return {id:"ledger-"+w.ref,project:"work",title:w.ref+" · "+w.title,next:w.next,owner:w.owner,
      status:w.state==="done"?"done":w.state==="todo"?"todo":"doing",priority:immediately(w,now)?"high":"medium",
      due,notes:phases[w.state],reminder:w.date?alarmAt(w):null,sample:false,auto:w,completed:null,created:0,updated:0};
  });
}
const readable=(date:string)=>date.slice(5).replace("-","月")+"日";
function timestamp(t:number){
  return new Date(t+28800000).toISOString().slice(5,16).replace("T"," ").replace("-","月").replace(" ","日 ");
}
export const sourceOf=(w:WorkItem)=>w.ref.startsWith("T")?"协作任务台账":w.ref.startsWith("WS")?"销售周执行记录":"助手工作记录";
export function Detail({w,now,close}:{w:WorkItem,now:number,close:()=>void}){
  const state=urgency(w,now);
  return <Modal small title="工作跟进" onClose={close}><div className="modal-body work-detail">
    <span className="muted">{sourceOf(w)} · {w.ref}</span><h3>{w.title}</h3>
    <p>{w.next}</p>
    <dl><dt>负责方</dt><dd>{w.owner}</dd><dt>台账状态</dt><dd>{phases[w.state]}</dd>
    <dt>跟进日期</dt><dd>{w.date||"待确认"} {w.clock} {state}</dd>
    <dt>提醒</dt><dd>{w.state==="done"?"已停止":immediately(w,now)?"已列入重要提醒":w.date?timestamp(alarmAt(w)):"待明确时间"}</dd></dl>
    <p className="muted">由助手根据工作记录同步。跟进日期按北京时间显示，内部复核日期不代表客户的最终期限。</p>
  </div></Modal>
}
type Props={report:Report|null,now:number,open:(w:WorkItem)=>void};
export function WorkAlerts({report,now,open,compact=false}:{compact?:boolean}&Props){
  const [more,setMore]=useState(false);
  if(!report)return compact?null:<section className="work-block work-alerts"><h3><BellRing size={18}/>重要工作提醒</h3><p className="quiet-note">尚未收到工作台账，待同步。</p></section>;
  const rows=focus(report.items,now);
  const due=rows.filter(w=>immediately(w,now)).length;
  if(compact&&!rows.length)return null;
  return <section className={"work-alerts "+(compact?"compact":"work-block")}>
    <h3><BellRing size={18}/>重要工作提醒<span className="work-marker">{due} 项需处理</span></h3>
    {!rows.length&&<p className="quiet-note">未来七天暂无需要提醒的工作。</p>}
    {rows.slice(0,more?undefined:4).map(w=><button key={w.ref} className="focus-row" onClick={()=>open(w)}>
      <span className={"severity "+(w.urgent||urgency(w,now)==="已逾期"?"hot":immediately(w,now)?"warm":"")}>{urgency(w,now)}</span>
      <span className="focus-label"><b>{w.title}</b><small>{w.ref} · {w.owner}{w.date?" · "+readable(w.date)+" "+w.clock:""}</small></span>
      <ChevronRight size={15}/>
    </button>)}
    {rows.length>4&&<button className="more-focus" onClick={()=>setMore(!more)}>{more?"收起":"查看全部 "+rows.length+" 项"}<ChevronDown size={15} style={{transform:more?"rotate(180deg)":""}}/></button>}
  </section>
}
export function WorkDashboard({report,now,open,companyNames,afterSales}:{report:Report|null,now:number,open:(w:WorkItem)=>void,companyNames?:string[],afterSales?:ReactNode}){
  const [state,setState]=useState<string>("");
  if(!report)return <div className="work-dashboard">{afterSales}<WorkAlerts report={null} now={now} open={open}/><section className="work-block progress"><h3><ClipboardList size={18}/>当前工作事项状态</h3><p className="quiet-note">尚未收到工作台账，待同步。</p></section></div>;
  const rows=report.items.filter(w=>w.ref.startsWith("T")||w.ref.startsWith("WA"));
  const by=(s:string)=>rows.filter(w=>w.state===s);
  const tab=state?by(state):rows;
  const phasesList=Object.entries(phases);
  const late=rows.filter(w=>w.state!=="done"&&dueAt(w)<now).length;
  const stale=now-report.generated>36*3600000;
  return <div className="work-dashboard">
    {afterSales}
    <WorkAlerts report={report} now={now} open={open}/>
    <section className="work-block progress">
      <h3><ClipboardList size={18}/>当前工作事项状态<span className="push">{rows.length} 项</span></h3>
      <p>{late?late+" 项已逾期":"当前无逾期协作事项"}</p>
      <div className="phase-strip">{phasesList.map(([key,name])=><button key={key} aria-pressed={state===key} onClick={()=>setState(state===key?"":key)}>{name} {by(key).length}</button>)}</div>
      {state&&<div className="phase-details">{!tab.length&&<p className="muted">当前没有此类工作。</p>}{tab.map(w=><button key={w.ref} onClick={()=>open(w)}><small>{w.ref}</small><span>{w.title}</span><small>{w.date||"无明确期限"}</small><ChevronRight size={14}/></button>)}</div>}
    </section>
    <details className="method"><summary>数据来源与统计口径 · {timestamp(report.generated)} 同步（北京时间）{stale&&<span style={{color:"#a34b22"}}> · 超过36小时未同步，保留上次记录</span>}</summary>
      <p>工作记录来自员工活动记录中有成果和依据的岗位日报，每岗每天计一条，另计助手有凭据的独立交付。历史内部销售跟进记录继续留存，但不作为 CRM 阶段统计。未收录的业绩无法据此推断。</p>
      <p>销售阶段仅按 CRM 最新项目快照统计七个阶段；成功结案不直接推算销售额或规模。协作进度统计台账与独立工作事项，提醒涵盖紧急、受阻、逾期和未来七天事项。</p>
      <p>上次同步跳过 {report.excluded} 条待核记录。日期未定时不推算截止时间。</p>
    </details>
  </div>
}
