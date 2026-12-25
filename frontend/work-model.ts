export const regions=["总部","东南亚","西语区","美国"] as const;
export const stages=["初查","线索","接收","深评","报价","签约"] as const;
export const phases={active:"进行中",review:"待复核",blocked:"受阻",todo:"待执行",done:"已办结"};
export type WorkItem={ref:string,title:string,owner:string,next:string,date:string,clock:string,kind:"task"|"meeting"|"visit",state:keyof typeof phases,urgent:boolean};
export type WorkDay={date:string,outputs:number,sales:number[][]};
export type Report={generated:number,days:WorkDay[],items:WorkItem[],excluded:number};
const DAY=86400000;
export function shanghai(t:number) {return new Date(t+8*3600000).toISOString().slice(0,10)}
export function dueAt(w:WorkItem){
  return w.date?Date.parse(w.date+"T"+(w.clock||"23:59")+":00+08:00"):Infinity;
}
export function alarmAt(w:WorkItem){
  if(!w.date) return Infinity;
  if(!w.clock) return Date.parse(w.date+"T09:00:00+08:00")-DAY;
  return dueAt(w)-(w.kind==="task"?DAY:1800000);
}
export function urgency(w:WorkItem,now:number) {
  if(w.state==="done")return "";
  if(dueAt(w)<now) return "已逾期";
  if(w.urgent||w.state==="blocked")return w.state==="blocked"?"受阻":"紧急";
  if(w.date===shanghai(now))return "今天";
  if(alarmAt(w)<=now)return "需提醒";
  if(w.date&&w.date<=shanghai(now+7*DAY))return "临近";
  return "";
}
export function focus(items:WorkItem[],now:number){
  return items.filter(w=>urgency(w,now)).sort((a,b)=>Number(b.urgent)-Number(a.urgent)||dueAt(a)-dueAt(b)||a.ref.localeCompare(b.ref));
}
export function immediately(w:WorkItem,now:number){
  return w.state!=="done"&&(w.urgent||w.state==="blocked"||alarmAt(w)<=now);
}
export function counts(report:Report,now:number,length:number){
  const start=shanghai(now-(length-1)*DAY),end=shanghai(now),prev=shanghai(now-(length*2-1)*DAY);
  const days=report.days.filter(d=>d.date>=start&&d.date<=end);
  const prior=report.days.filter(d=>d.date>=prev&&d.date<start);
  const sales=regions.map((_,r)=>stages.map((_,s)=>days.reduce((n,d)=>n+d.sales[r][s],0)));
  const total=stages.map((_,s)=>sales.reduce((n,d)=>n+d[s],0));
  const outputs=days.reduce((n,d)=>n+d.outputs,0);
  const prevOutputs=prior.reduce((n,d)=>n+d.outputs,0);
  return {days,sales,total,outputs,prevOutputs,prior,start,end};
}
