import React from "react";
import {Target, CircleAlert} from "lucide-react";
import {regions, stages, shanghai} from "./work-model";
import type {Report} from "./work-model";
type Region={id:string,owner:string,scope:string,currency:"CNY"|"USD",minimum:number,stretch:number,minimumMW:number,stretchMW:number,actual:number|null,actualMW:number|null,actualAsOf:string|null,baseline:number[],issues:string[]};
export type RegionalSalesData={year:number,fx:number,asOf:string,baselineDate:string,regions:Region[]};
const fmt=(v:number)=>v.toLocaleString("zh-CN",{maximumFractionDigits:3});
export const money=(v:number,c:"CNY"|"USD")=>v>=1e8&&c==="CNY"?fmt(v/1e8)+"亿元":fmt(v/1e4)+(c==="USD"?"万美元":"万元");
const pct=(actual:number,target:number)=>fmt(actual/target*100)+"%";
const gap=(a:number,t:number,c:"CNY"|"USD")=>a>=t?"已达标"+(a>t?" · 超额 "+money(a-t,c):""):money(t-a,c);
export function summary(data:RegionalSalesData){
  const converted=(r:Region,v:number)=>v*(r.currency==="USD"?data.fx:1);
  const sum=(key:"minimum"|"stretch")=>data.regions.reduce((n,r)=>n+converted(r,r[key]),0);
  const complete=data.regions.every(r=>r.actual!==null&&r.actualAsOf!==null&&r.actualAsOf===data.regions[0].actualAsOf);
  return {minimum:sum("minimum"),stretch:sum("stretch"),actual:complete?data.regions.reduce((n,r)=>n+converted(r,r.actual!),0):null};
}
export function RegionalSales({data,report,now}:{data:RegionalSalesData|null,report:Report|null,now:number}){
  if(!data)return <section className="work-block regional-sales"><h3><Target size={19}/>区域销售目标与完成情况</h3><p className="muted">尚未导入年度目标和 CRM 签约数据；不以商机数量推算合同金额。</p></section>;
  const totals=summary(data), preYear=shanghai(now).slice(0,4)<String(data.year);
  const last=report?.days.reduce((d,row)=>row.date>d?row.date:d,"")||"";
  const useReport=last>=data.baselineDate;
  const end=useReport?last:data.baselineDate;
  const first=new Date(Date.parse(end+"T12:00:00Z")-6*86400000).toISOString().slice(0,10);
  const days=useReport?report!.days.filter(d=>d.date>=first&&d.date<=end):[];
  const coverage=useReport?days.length:1;
  return <section className="work-block regional-sales" aria-label="区域销售目标与完成情况">
    <div className="regional-heading"><h3><Target size={20}/>{data.year} 年区域销售目标与完成情况</h3><span className="muted">目标年度 · 有效签约合同额</span></div>
    <div className="regional-summary">
      <div><span>合计保底</span><strong>{money(totals.minimum,"CNY")}</strong></div>
      <div><span>合计冲刺</span><strong>{money(totals.stretch,"CNY")}</strong></div>
      <div><span>已核年度签约额</span><strong>{totals.actual===null?"待核实":money(totals.actual,"CNY")}</strong><small>{totals.actual===null?preYear?"尚未进入目标年度":"CRM 四区实绩未完整同步":"保底 "+pct(totals.actual,totals.minimum)+" · 冲刺 "+pct(totals.actual,totals.stretch)}</small></div>
    </div>
    <p className="muted regional-note">规划折算 1 USD = {data.fx} CNY；各区按原币考核。进度采用 CRM 有效签约额，非在谈或报价金额。商机活动截至 {end}（{coverage} 个有记录日，{useReport?"最近7天台账":"启动基线"}），不代表完整年度销售实绩。</p>
    <div className="regional-cards">{data.regions.map((r,i)=>{
      const s=useReport?stages.map((_,j)=>days.reduce((n,d)=>n+d.sales[i][j],0)):r.baseline;
      return <article className="regional-card" key={r.id}>
        <div className="regional-heading"><h4>{regions[i]}</h4><span className="regional-owner">{r.owner}</span></div><p className="muted regional-scope">{r.scope}</p>
        <div className="regional-targets"><div><span>保底目标</span><strong>{money(r.minimum,r.currency)}</strong><small>{fmt(r.minimumMW)} MW</small></div><div><span>冲刺目标</span><strong>{money(r.stretch,r.currency)}</strong><small>{fmt(r.stretchMW)} MW</small></div></div>
        <div className="regional-actual"><span>年度累计签约</span><strong>{r.actual===null?"待核实":money(r.actual,r.currency)}</strong><small>{r.actualAsOf?"CRM 口径日 "+r.actualAsOf:preYear?"尚未开年":"尚无已核实 CRM 金额"}</small></div>
        <div className="regional-rates"><div><span>保底达成</span><b>{r.actual===null?"—":pct(r.actual,r.minimum)}</b><small>差额 {r.actual===null?"待核实":gap(r.actual,r.minimum,r.currency)}</small></div><div><span>冲刺达成</span><b>{r.actual===null?"—":pct(r.actual,r.stretch)}</b><small>差额 {r.actual===null?"待核实":gap(r.actual,r.stretch,r.currency)}</small></div></div>
        {r.actual!==null&&<div className="regional-progress" role="progressbar" aria-label={regions[i]+"保底达成"} aria-valuemin={0} aria-valuemax={100} aria-valuenow={Math.min(100,r.actual/r.minimum*100)}><i style={{width:Math.min(100,r.actual/r.minimum*100)+"%"}}/></div>}
        <p className="regional-capacity">已核容量：{r.actualMW===null?"待核实":fmt(r.actualMW)+" MW"}{r.actualMW!==null?" · 保底达成 "+pct(r.actualMW,r.minimumMW):""}</p>
        <div className="regional-stage">{stages.map((stage,j)=><div key={stage}><b>{s[j]}</b><span>{stage}</span></div>)}</div>
        <div className="regional-issues"><h5><CircleAlert size={16}/>存在问题及下一步</h5><ul>{r.issues.map(t=><li key={t}>{t}</li>)}</ul><small>问题清单更新：{data.asOf}</small></div>
      </article>})}</div>
    <p className="muted regional-note">商机各阶段按项目首次发生日去重，不能直接计算转化率。容量为规划参考；合同对应 MW、交付、收入、回款和毛利单独核算。</p>
  </section>
}
