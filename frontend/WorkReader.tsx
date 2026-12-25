"use client";
import {useEffect,useState} from "react";
import {WorkDashboard,Detail,projectRecords} from "./Work";
import type {WorkItem,Report} from "./work-model";
import type {Task} from "./model";
import {statuses,priorities,labelDate} from "./model";
export default function WorkReader(){
 const [report,setReport]=useState<Report|null>(null),[tasks,setTasks]=useState<Task[]>([]),[ready,setReady]=useState(false),[error,setError]=useState(""),[now,setNow]=useState(0),[detail,setDetail]=useState<WorkItem|null>(null),[q,setQ]=useState("");
 useEffect(()=>{let alive=true;const refresh=async()=>{try{const r=await fetch("/api/tasks",{cache:"no-store"});if(!r.ok)throw Error("无法读取已授权的工作数据");const d=await r.json() as {report?:Report|null,tasks?:Task[]};if(alive){setReport(d.report??null);setTasks(d.tasks??[]);setNow(Date.now());setReady(true);setError("");}}catch(e){if(alive)setError(e instanceof Error?e.message:"同步失败")}};void refresh();const timer=setInterval(refresh,60000);return()=>{alive=false;clearInterval(timer)}},[]);
 const list=[...tasks,...projectRecords(report,now)].filter(t=>!q||[t.title,t.owner,t.next].some(v=>v.includes(q)));
 return <div style={{maxWidth:1260,margin:"0 auto",padding:"clamp(16px,4vw,48px)"}}>
 <header style={{display:"flex",flexWrap:"wrap",alignItems:"center",justifyContent:"space-between",gap:12,marginBottom:24}}><div><strong style={{fontSize:22}}>拾序 · 工作管理</strong><p className="muted">项目与销售业绩 · 只读看板</p><p className="muted">销售数据统一在 CRM 维护；计划每日 09:00、17:00 同步（北京时间），以最后成功快照为准。</p></div></header>
 {error?<div className="error-bar" role="alert">{error}</div>:!ready?<div className="blank">正在读取工作数据…</div>:<><WorkDashboard report={report} now={now} open={setDetail}/><section className="work-block" style={{marginTop:24}}><h3>工作事项</h3><label className="search" style={{maxWidth:420,margin:"12px 0"}}><input aria-label="搜索工作" placeholder="搜索项目、负责人、下一步" value={q} onChange={e=>setQ(e.target.value)}/></label><div style={{display:"grid",gap:10}}>{list.map(t=><article key={t.id} className="card" style={{padding:16}}><strong>{t.title}</strong><p>{t.next}</p><p className="muted">{t.owner||"待指定"} · {statuses[t.status]} · {priorities[t.priority]} · {t.due?labelDate(t.due,now):"待确认日期"}</p>{t.auto&&<button className="secondary" onClick={()=>setDetail(t.auto!)}>查看详情</button>}</article>)}</div>{!list.length&&<p>暂无匹配工作事项。</p>}</section></>}
 {detail&&<Detail w={detail} now={now} close={()=>setDetail(null)}/>}
 </div>;
}