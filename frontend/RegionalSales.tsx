import React from "react";
import {syncStatus} from "./CRMClosure";
import {Target} from "lucide-react";
import {regions} from "./work-model";
import type {Report} from "./work-model";

type Region={id:string,company?:string,owner:string,scope:string,currency:"CNY"|"USD",minimum:number,minimumMW:number,actual:number|null,actualMW:number|null,actualAsOf:string|null,baseline:number[],issues:string[]};
export type FxQuote={rate:number,at:string,source:string,stale:boolean};
export type RegionalSalesData={year:number,fx:number,fxQuote?:FxQuote|null,asOf:string,baselineDate:string,regions:Region[]};
const fmt=(v:number)=>v.toLocaleString("zh-CN",{maximumFractionDigits:3});
export const money=(v:number,c:"CNY"|"USD")=>v>=1e8&&c==="CNY"?fmt(v/1e8)+"亿元":fmt(v/1e4)+(c==="USD"?"万美元":"万元");
const pct=(actual:number,target:number)=>fmt(actual/target*100)+"%";
const value=(v:number|null,c:"CNY"|"USD")=>v===null?"待核实":money(v,c);
const indonesiaCompany="Microgrid Engineering Indonesia";
function companyName(r:Region|undefined,i:number){return r?.id==="sea"||(!r&&i===1)?indonesiaCompany:r?.company||regions[i]}
export function companyNames(data:RegionalSalesData|null){return regions.map((_,i)=>companyName(data?.regions[i],i))}
export function cny(data:RegionalSalesData,r:Region,amount:number|null):number|null{
  if(amount===null)return null;
  return r.currency==="CNY"?amount:amount===0?0:data.fxQuote?amount*data.fxQuote.rate:null;
}
export function summary(data:RegionalSalesData){
  const min=data.regions.map(r=>cny(data,r,r.minimum)), actual=data.regions.map(r=>cny(data,r,r.actual));
  const sameDate=data.regions.every(r=>r.actualAsOf!==null&&r.actualAsOf===data.regions[0].actualAsOf);
  const sum=(values:(number|null)[])=>values.every(v=>v!==null)?values.reduce<number>((a,b)=>a+(b??0),0):null;
  return {minimum:sum(min),actual:sameDate?sum(actual):null,minimumMW:data.regions.reduce((n,r)=>n+r.minimumMW,0),actualMW:sameDate?sum(data.regions.map(r=>r.actualMW)):null};
}
type ScoreColumn={name:string,amountTarget:string,amountActual:string,amountRate:string|null,scaleTarget:string,scaleActual:string,scaleRate:string|null,goalTitle?:string,actualTitle?:string};
export function SalesScorecard({data,readAt,crmAt,error=false}:{data:RegionalSalesData|null,readAt:number,crmAt?:number|null,error?:boolean}){
  if(!data)return <section className="sales-scorecard" aria-label="年度销售指标"><h2>年度销售指标</h2><p className="muted">目标及已签数据尚未收到。</p></section>;
  const total=summary(data);
  const checked=crmAt?new Date(crmAt+8*3600000).toISOString().slice(5,16).replace("T"," "):"—";
  const quote=data.fxQuote;
  const fxTitle=quote?(quote.stale?"最近可用报价 ":"最新报价 ")+quote.source+" · 1 USD = "+quote.rate+" CNY · "+new Date(Date.parse(quote.at)+8*3600000).toISOString().slice(0,16).replace("T"," ")+" 北京时间":"尚无可用汇率";
  const actualMoney=(r:Region)=>r.actual===null?"待核实":cny(data,r,r.actual)===null?"待折算":money(cny(data,r,r.actual)!,"CNY");
  const cols:ScoreColumn[]=[...data.regions.map((r,i)=>({
    name:companyName(r,i),amountTarget:money(r.minimum,r.currency),amountActual:actualMoney(r),amountRate:r.actual===null?null:pct(r.actual,r.minimum),
    scaleTarget:fmt(r.minimumMW)+" MW",scaleActual:r.actualMW===null?"待核实":fmt(r.actualMW)+" MW",scaleRate:r.actualMW===null?null:pct(r.actualMW,r.minimumMW),
    actualTitle:r.currency==="USD"?fxTitle:undefined
  })),{
    name:"合计（人民币）",amountTarget:total.minimum===null?"待折算":money(total.minimum,"CNY"),amountActual:total.actual===null?"待核实":money(total.actual,"CNY"),
    amountRate:total.actual===null||total.minimum===null?null:pct(total.actual,total.minimum),scaleTarget:fmt(total.minimumMW)+" MW",scaleActual:total.actualMW===null?"待核实":fmt(total.actualMW)+" MW",
    scaleRate:total.actualMW===null?null:pct(total.actualMW,total.minimumMW),goalTitle:fxTitle,actualTitle:fxTitle
  }];
  const lines:[string,keyof ScoreColumn,boolean][]=[["规模目标","scaleTarget",false],["实际规模","scaleActual",false],["规模完成率","scaleRate",true],["销售额目标","amountTarget",false],["实际签约额","amountActual",false],["金额完成率","amountRate",true]];
  return <section className="sales-scorecard" aria-label="年度销售指标">
    <div className="scorecard-head"><h2><Target size={19}/>{data.year} 年销售与规模目标</h2><span className={error?"scorecard-error":"scorecard-status"}>{error?"读取异常 · 保留上次数据":"CRM "+syncStatus(crmAt,readAt)+(crmAt?" · "+checked:"")}</span></div>
    <div className="scorecard-overflow"><table className="scorecard-table scorecard-vertical"><thead><tr><th scope="col">指标</th>{cols.map(c=><th key={c.name} scope="col">{c.name}</th>)}</tr></thead>
      <tbody>{lines.map(([label,k,rate],j)=><tr key={k} className={j===3?"scorecard-section-start":""}><th scope="row">{label}</th>{cols.map(c=><td key={c.name}
        className={rate?c[k]==null?"scorecard-unknown":"scorecard-rate":""}
        title={k==="amountTarget"?c.goalTitle:k==="amountActual"?c.actualTitle:undefined}>{c[k]??"—"}</td>)}</tr>)}</tbody>
    </table></div>
  </section>
}



export function RegionalSales({data}:{data:RegionalSalesData|null,report:Report|null,now:number}){
  if(!data)return <section className="work-block regional-sales" aria-label="各板块问题与下一步"><h3>各板块问题与下一步</h3><p className="quiet-note">尚未收到板块资料，待同步。</p></section>;
  return <section className="work-block regional-sales" aria-label="各板块问题与下一步">
    <div className="regional-heading"><h3>各板块问题与下一步</h3><span className="muted">{data.asOf} 更新</span></div>
    <div className="regional-detail-list">{data.regions.map((r,i)=><article className="regional-detail-row" key={r.id}>
      <div className="regional-heading"><h4>{companyName(r,i)}</h4><span className="regional-owner">{r.owner}</span></div>
      {r.issues.length?<ul className="regional-issue-list">{r.issues.map(t=><li key={t}>{t}</li>)}</ul>:<p className="muted">暂无已记录问题。</p>}
    </article>)}</div>
  </section>
}
