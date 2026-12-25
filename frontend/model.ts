export type Task = {id:string;project:"work";title:string;owner:string;due:number|null;priority:"high"|"medium"|"low";status:"todo"|"doing"|"done";next:string;notes:string;reminder:number|null;created:number;updated:number;completed:number|null;sample:boolean;auto?:import("./work-model").WorkItem};
export type Draft = Pick<Task,"project"|"owner"|"title"|"status"|"priority"|"due"|"reminder"|"next"|"notes">;
export type Project = Task["project"];
export type Status = Task["status"];
export type Priority = Task["priority"];
export const projects = {work:"工作"} as Record<Project,string>;
export const statuses = {todo:"待办", doing:"进行中", done:"已完成"};
export const priorities = {high:"高", medium:"中", low:"低"};
export const sections = {all:"全部事项",today:"今天",recent:"近期事项",finished:"已完成",...projects};
export type Section = keyof typeof sections;
export const timeGroups = {late:"已逾期", today:"今天", soon:"未来 6 天", later:"更晚", none:"无截止时间", completed:"已完成"};
export const completionGroups={today:"今天完成",yesterday:"昨天完成",week:"此前 5 天完成",before:"更早完成"};
export function timeColumn(t:Task,now:number,history:boolean) {
  if(history){
    if(t.auto&&!t.completed)return "unknown";
    const at=t.completed??t.updated;
    if(at>=day(now))return "today";
    if(at>=day(now,-1))return "yesterday";
    return at>=day(now,-6)?"week":"before";
  }
  if(t.status==="done")return "completed";
  if(t.due!=null&&t.due<now)return "late";
  return bucket(t,now);
}
export const groupOptions = {status:"按状态", project:"按项目", time:"按时间"};
export const sortOptions = {auto:"默认排序", due:"截止时间", priority:"优先级", updated:"最近更新", created:"最近创建"};
export const keys = <T extends object>(obj:T) => Object.keys(obj) as (keyof T)[];
export type Group = keyof typeof groupOptions;
export type Sort = keyof typeof sortOptions;
export type View = "board"|"list";
export type Prefs = {group:Group,sort:Sort,view:View};
export const pad = (n:number) => String(n).padStart(2,"0");
export function day(t:number,offset=0) {
  const d=new Date(t);
  return new Date(d.getFullYear(),d.getMonth(),d.getDate()+offset).getTime();
}
export function timeOf(t:number){
  const d=new Date(t);
  return pad(d.getHours())+":"+pad(d.getMinutes());
}
export function dateOf(t:number){
  const d=new Date(t);
  return [d.getFullYear(),pad(d.getMonth()+1),pad(d.getDate())].join("-");
}
export const localValue = (t:number|null) => t == null ? "" : dateOf(t)+"T"+timeOf(t);
export function labelDate(t:number,now:number){
  const d=new Date(t);
  const prefix=d.getFullYear()===new Date(now).getFullYear()?"":d.getFullYear()+"年";
  const when=day(t)===day(now)?"今天":day(t)===day(now,1)?"明天":day(t)===day(now,-1)?"昨天":prefix+(d.getMonth()+1)+"月"+d.getDate()+"日";
  return when+" "+timeOf(t);
}
export function bucket(t:Task, now:number):keyof typeof timeGroups {
  if (t.due==null) return "none";
  if (t.due<day(now)) return "late";
  if (t.due<day(now,1)) return "today";
  if (t.due<day(now,7)) return "soon";
  return "later";
}
export function inSection(t:Task,s:Section,now:number) {
  if (s==="all") return true;
  if (s==="finished") return t.status==="done";
  if (s==="today" || s==="recent") return t.status!=="done" && t.due!=null && t.due>=day(now) && t.due<day(now,s==="today"?1:7);
  return t.project===s;
}
export function orderTasks(input:Task[],sort:Sort) {
  const due=(t:Task)=>t.due??Number.MAX_SAFE_INTEGER;
  const rank={high:0,medium:1,low:2};
  return [...input].sort((a,b)=>{
    if (sort==="created" || sort==="updated") return b[sort]-a[sort];
    if(sort==="auto" && a.status==="done" && b.status==="done") return (b.completed??0)-(a.completed??0);
    if(sort==="auto" && (a.status==="done" || b.status==="done")) return a.status==="done"?1:-1;
    if(sort==="priority" && a.priority!==b.priority) return rank[a.priority]-rank[b.priority];
    return due(a)-due(b) || b.created-a.created;
  });
}
