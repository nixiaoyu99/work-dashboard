"use client";
import { useState, type ReactNode } from "react";
import { BellRing, ChartNoAxesCombined, CircleAlert, Database, ChevronDown, ChevronRight, ClipboardList } from "lucide-react";
import { counts, focus, immediately, phases, regions, shanghai, stages, urgency, alarmAt, dueAt } from "./work-model";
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
  if(!report)return null;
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
  const [period,setPeriod]=useState(7);
  const [state,setState]=useState<string>("");
  if(!report)return <><div className="blank"><Database/>还没有收到工作台账，首次同步后将在这里显示分析。</div>{afterSales}</>;
  const {days,sales,total,start,end}=counts(report,now,period);
  const rows=report.items.filter(w=>w.ref.startsWith("T")||w.ref.startsWith("WA"));
  const by=(s:string)=>rows.filter(w=>w.state===s);
  const tab=state?by(state):rows;
  const phasesList=Object.entries(phases);
  const late=rows.filter(w=>w.state!=="done"&&dueAt(w)<now).length;
  const stale=now-report.generated>36*3600000;
  return <div className="work-dashboard">
    {stale&&<div className="error-bar"><CircleAlert size={16}/>已超过 36 小时未同步，以下是上次收到的记录。</div>}
    <section className="work-block sales progress-sales">
      <div className="regional-heading"><h3><ChartNoAxesCombined size={19}/>四区销售活动（内部跟进记录）</h3>
        <div className="range">{[1,7,30].map(n=><button key={n} aria-pressed={period===n} onClick={()=>setPeriod(n)}>{n===1?"今天":"近 "+n+" 天"}</button>)}</div>
      </div>
      <p className="sales-period muted">{readable(start)} 至 {readable(end)} · {days.length?days.length+" 个记录日":"本期无记录"}</p>
      <div className="scorecard-overflow"><table className="scorecard-table sales-stage-table"><thead><tr><th scope="col">阶段</th>{regions.map((r,i)=><th key={r} scope="col">{companyNames?.[i]||r}</th>)}<th scope="col">合计</th></tr></thead>
        <tbody>{stages.map((stage,j)=><tr key={stage}><th scope="row">{stage}</th>{sales.map((r,i)=><td key={i}>{days.length?r[j]:"—"}</td>)}<td>{days.length?total[j]:"—"}</td></tr>)}</tbody>
      </table></div>
    </section>
    {afterSales}
    <WorkAlerts report={report} now={now} open={open}/>
    <section className="work-block progress">
      <h3><ClipboardList size={18}/>当前协作进度<span className="push">{rows.length} 项</span></h3>
      <p>{late?late+" 项已逾期":"当前无逾期协作事项"}</p>
      <div className="phase-strip">{phasesList.map(([key,name])=><button key={key} aria-pressed={state===key} onClick={()=>setState(state===key?"":key)}>{name} {by(key).length}</button>)}</div>
      {state&&<div className="phase-details">{!tab.length&&<p className="muted">当前没有此类工作。</p>}{tab.map(w=><button key={w.ref} onClick={()=>open(w)}><small>{w.ref}</small><span>{w.title}</span><small>{w.date||"无明确期限"}</small><ChevronRight size={14}/></button>)}</div>}
    </section>
    <details className="method"><summary>数据来源与统计口径 · {timestamp(report.generated)} 同步（北京时间）</summary>
      <p>工作记录来自员工活动记录中有成果和依据的岗位日报，每岗每天计一条，另计助手有凭据的独立交付。初查、线索等来自两份销售周执行记录，按项目和阶段去重。未收录的业绩无法据此推断。</p>
      <p>年度销售目标不受日期筛选影响；销售活动按所选日期内的项目首次发生阶段统计，不能用数量直接推算签约额或转化率。协作进度统计台账与独立工作事项，提醒涵盖紧急、受阻、逾期和未来七天事项。</p>
      <p>上次同步跳过 {report.excluded} 条待核记录。日期未定时不推算截止时间。</p>
    </details>
  </div>
}
