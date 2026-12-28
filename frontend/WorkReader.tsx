"use client";
import {useEffect,useState} from "react";
import {CompactWorkItems,DashboardTitle} from "./CompactWorkItems";
import {WorkDashboard,Detail,projectRecords} from "./Work";
import {RegionalSales,SalesScorecard,companyNames} from "./RegionalSales";
import type {RegionalSalesData} from "./RegionalSales";
import {CRMClosure} from "./CRMClosure";
import type {CRMData} from "./CRMClosure";
import type {WorkItem,Report} from "./work-model";
import type {Task,Draft} from "./model";
import {statuses,priorities,labelDate,localValue} from "./model";
const blank:Draft={project:"work",title:"",owner:"",next:"",notes:"",status:"todo",priority:"medium",due:null,reminder:null};
function draftOf(t:Task):Draft{return {project:"work",title:t.title,owner:t.owner,next:t.next,notes:t.notes,status:t.status,priority:t.priority,due:t.due,reminder:t.reminder};}
export default function WorkReader({role}:{role:string}){
 const canEdit=role==="owner"||role==="editor";
 const [regional,setRegional]=useState<RegionalSalesData|null>(null);
 const [crm,setCRM]=useState<CRMData|null>(null);
 const [report,setReport]=useState<Report|null>(null),[tasks,setTasks]=useState<Task[]>([]),[ready,setReady]=useState(false),[error,setError]=useState(""),[now,setNow]=useState(0),[detail,setDetail]=useState<WorkItem|null>(null);
 const [edit,setEdit]=useState<{task:Task|null,draft:Draft}|null>(null),[saveError,setSaveError]=useState(""),[busy,setBusy]=useState(false);
 useEffect(()=>{let alive=true;const refresh=async(initial=false)=>{try{const r=await fetch("/api/tasks"+(initial?"?initial=1":""),{cache:"no-store"});if(!r.ok)throw Error("无法读取已授权的工作数据");const d=await r.json() as {report?:Report|null,tasks?:Task[],regionalSales?:RegionalSalesData|null,crm?:CRMData|null};if(alive){setReport(d.report??null);setRegional(d.regionalSales??null);setCRM(d.crm??null);setTasks(d.tasks??[]);setNow(Date.now());setReady(true);setError("");}}catch(e){if(alive)setError(e instanceof Error?e.message:"同步失败")}};void refresh(true);const timer=setInterval(()=>{if(!document.hidden)void refresh()},60000);return()=>{alive=false;clearInterval(timer)}},[]);
 const list=[...tasks,...projectRecords(report,now)];
 function openEdit(task:Task|null){setSaveError("");setEdit({task,draft:task?draftOf(task):{...blank}});}
 function change<K extends keyof Draft>(k:K,v:Draft[K]){setEdit(e=>e?{...e,draft:{...e.draft,[k]:v}}:e);}
 async function save(e:React.FormEvent){e.preventDefault();if(!edit||busy)return;setBusy(true);setSaveError("");try{const b=edit.task?{op:"save",id:edit.task.id,updated:edit.task.updated,data:edit.draft}:{op:"create",data:edit.draft};const r=await fetch("/api/tasks",{method:"POST",headers:{"Content-Type":"application/json","x-shixu":"1"},body:JSON.stringify(b)});const d=await r.json();if(!r.ok)throw Error(d.error||"保存失败");setTasks(old=>[d.task,...old.filter(t=>t.id!==d.task.id)]);setEdit(null);}catch(e){setSaveError(e instanceof Error?e.message:"保存失败");}finally{setBusy(false);}}
 return <div style={{maxWidth:1260,margin:"0 auto",padding:"clamp(16px,4vw,48px)"}}>
 <DashboardTitle/>
 {ready&&<SalesScorecard data={regional} readAt={now} crmAt={crm?.aggregateAt} error={!!error}/>}

 {error&&<div className="error-bar" role="alert">{error}</div>}{!ready?<div className="blank">正在读取工作数据…</div>:<><WorkDashboard companyNames={companyNames(regional)} afterSales={<><CRMClosure crm={crm} now={now} names={companyNames(regional)}/><RegionalSales data={regional} report={report} now={now}/></>} report={report} now={now} open={setDetail}/><CompactWorkItems tasks={list} now={now} onAuto={t=>{if(t.auto)setDetail(t.auto)}} onAdd={canEdit?()=>openEdit(null):undefined} onEdit={canEdit?openEdit:undefined}/></>}
 {detail&&<Detail w={detail} now={now} close={()=>setDetail(null)}/>}
 {edit&&<div style={{position:"fixed",inset:0,background:"#0005",zIndex:120,display:"grid",placeItems:"center",padding:12}}><form onSubmit={save} className="card" role="dialog" aria-modal="true" aria-label="工作事项编辑" style={{background:"white",padding:22,width:"min(100%,540px)",maxHeight:"90vh",overflow:"auto"}}><h3>{edit.task?"编辑工作事项":"新增工作事项"}</h3><p className="muted">仅修改工作站自有事项，不修改 CRM 记录。</p><div style={{display:"grid",gap:10,marginTop:14}}><label>标题<input required maxLength={160} value={edit.draft.title} onChange={e=>change("title",e.target.value)}/></label><label>负责人<input maxLength={100} value={edit.draft.owner} onChange={e=>change("owner",e.target.value)}/></label><label>下一步<input maxLength={500} value={edit.draft.next} onChange={e=>change("next",e.target.value)}/></label><label>备注<textarea maxLength={3000} value={edit.draft.notes} onChange={e=>change("notes",e.target.value)}/></label><label>状态<select value={edit.draft.status} onChange={e=>change("status",e.target.value as Task["status"])}>{Object.entries(statuses).map(([k,v])=><option value={k} key={k}>{v}</option>)}</select></label><label>优先级<select value={edit.draft.priority} onChange={e=>change("priority",e.target.value as Task["priority"])}>{Object.entries(priorities).map(([k,v])=><option value={k} key={k}>{v}</option>)}</select></label><label>截止时间<input type="datetime-local" value={localValue(edit.draft.due)} onChange={e=>change("due",e.target.value?new Date(e.target.value).getTime():null)}/></label></div>{saveError&&<p role="alert" className="error-bar">{saveError}</p>}<div style={{display:"flex",justifyContent:"flex-end",gap:10,marginTop:18}}><button type="button" className="secondary" onClick={()=>setEdit(null)} disabled={busy}>取消</button><button className="primary" type="submit" disabled={busy}>保存</button></div></form></div>}
 </div>;
}
