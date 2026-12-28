"use client";
import {useState} from "react";
import {Modal} from "./ui";
import {labelDate,statuses} from "./model";
import type {Task} from "./model";
const ellipsis={whiteSpace:"nowrap",overflow:"hidden",textOverflow:"ellipsis"} as const;
export function DashboardTitle(){return <h1 style={{fontSize:"clamp(22px,3vw,28px)",fontWeight:700,lineHeight:1.25,margin:"0 0 14px"}}>微电网作战看板</h1>}
export function CompactWorkItems({tasks,now,onAdd,onAuto,onEdit}:{tasks:Task[],now:number,onAdd?:()=>void,onAuto:(t:Task)=>void,onEdit?:(t:Task)=>void}){
 const [query,setQuery]=useState(""),[all,setAll]=useState(false),[selected,setSelected]=useState<Task|null>(null);
 const q=query.trim().toLowerCase();
 const filtered=tasks.filter(t=>!q||[t.title,t.owner,t.next].some(x=>x.toLowerCase().includes(q)));
 const shown=all?filtered:filtered.slice(0,8);
 const meta=(t:Task)=>[t.owner||"待指定",statuses[t.status],t.due?labelDate(t.due,now):"待确认日期"].join(" · ");
 return <section className="work-block" style={{marginTop:24}} aria-label="工作事项">
  <div className="regional-heading"><h3>工作事项 <span className="muted" style={{fontSize:13,fontWeight:400}}>{tasks.length} 项</span></h3>{onAdd&&<button className="primary" onClick={onAdd}>新增</button>}</div>
  <label className="search" style={{maxWidth:420,margin:"10px 0 4px"}}><input aria-label="搜索工作" placeholder="搜索事项、负责人" value={query} onChange={e=>{setQuery(e.target.value);setAll(false)}}/></label>
  <ul style={{listStyle:"none",padding:0,margin:0}}>{shown.map(t=><li key={t.id} style={{display:"grid",gridTemplateColumns:"minmax(0,1fr) auto",alignItems:"center",gap:10,padding:"9px 0",borderBottom:"1px solid #e6eaf1"}}><div style={{minWidth:0}}><strong title={t.title} style={{...ellipsis,display:"block",fontSize:15,lineHeight:"21px",fontWeight:600}}>{t.title}</strong><span title={meta(t)} className="muted" style={{...ellipsis,display:"block",fontSize:13,lineHeight:"19px"}}>{meta(t)}</span></div><button className="link" style={{fontSize:13,whiteSpace:"nowrap",padding:"6px 0"}} onClick={()=>t.auto?onAuto(t):setSelected(t)}>查看详情</button></li>)}</ul>
  {!filtered.length&&<p className="quiet-note">暂无匹配工作事项。</p>}
  {filtered.length>8&&<button className="link" style={{display:"block",width:"100%",textAlign:"center",padding:"10px 0 0"}} onClick={()=>setAll(!all)}>{all?"收起":"查看全部 "+filtered.length+" 项"}</button>}
  {selected&&<Modal title="工作事项详情" small onClose={()=>setSelected(null)}><div className="modal-body work-detail"><h3>{selected.title}</h3><p className="muted">{meta(selected)}</p><p style={{whiteSpace:"pre-wrap",overflowWrap:"anywhere"}}>{selected.next||"下一步待明确"}</p>{onEdit&&<button className="primary" onClick={()=>{const t=selected;setSelected(null);onEdit(t)}}>编辑</button>}</div></Modal>}
 </section>
}
