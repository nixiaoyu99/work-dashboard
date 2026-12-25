"use client";
import type { ReactNode, ReactElement } from "react";
import { Popover, Dialog } from "radix-ui";
import { X, BriefcaseBusiness, UserRound, House, UsersRound, CalendarDays, CalendarRange, LayoutGrid, CircleCheckBig, CircleDashed, Check, ChevronDown, Flag, CircleCheck, Bell, CalendarClock } from "lucide-react";
import { projects, statuses, priorities, keys, labelDate, localValue, day } from "./model";
import type { Project, Status, Task, Priority } from "./model";

export const projectIcons={work:BriefcaseBusiness,personal:UserRound,family:House,friends:UsersRound};
export const navIcons={all:LayoutGrid,today:CalendarDays,recent:CalendarRange,finished:CircleCheckBig,...projectIcons};
export function ProjectTag({project}:{project:Project}){
  const Icon=projectIcons[project];
  return <span className={"tag "+project}><Icon size={14}/>{projects[project]}</span>
}
export function StatusIcon({status}:{status:Status}){
  return status==="todo"?<CircleDashed className="todo" size={19}/>:status==="done"?<span className="done-icon"><Check size={13} strokeWidth={3.2}/></span>:<span className="doing-icon"/>;
}
export function PriorityFlag({priority,text=false}:{priority:Priority,text?:boolean}){
  return <span className={"flag "+priority} title={priorities[priority]+"优先级"} aria-label={priorities[priority]+"优先级"}><Flag size={15} fill="currentColor" strokeWidth={1.6}/>{text&&priorities[priority]}</span>
}
export function Avatar({name}:{name:string}){
  const type=name==="我"?0:name==="小林"?1:name==="陈晨"?2:3;
  if(type===3) return <span className="avatar initial">{Array.from(name)[0]||<UserRound size={16}/>}</span>
  const hair=["#27314a","#633e37","#342f31"][type];
  return <svg className="avatar" viewBox="0 0 40 40" aria-hidden>
    <rect width="40" height="40" fill={["#d2e7ff","#ffe0c9","#d1efe6"][type]}/>
    {type===1&&<><ellipse cx="20" cy="21" rx="13" ry="15" fill={hair}/><circle cx="27" cy="7.5" r="6" fill={hair}/></>}
    <path d="M4 42c1-8 7-12 16-12s15 4 16 12" fill={["#5088e7","#e67f61","#289080"][type]}/>
    <path d="M16 26h8v5q-4 6-8 0" fill="#f3b084"/>
    <ellipse cx="20" cy="18" rx="11.6" ry="12.8" fill={hair}/>
    <path d="M10 18C6 15 6 24 11 24c2 9 16 9 18 0 5 0 5-9 1-6v-3L21 9l-11 5" fill="#ffce9f"/>
    {type===1?<path d="M9 20Q17 16 18 11q3 6 13 8l-3-10-11-2-7 4" fill={hair}/>:<path d={type===0?"M9 20 6 12l3 1C7 7 14 7 18 3l1 3c9-4 17 3 11 14l-3-7c-5 2-10 4-15 2Z":"M9 21 8 11l5-5 12-1 6 6-1 9-4-7-12-1Z"} fill={hair}/>}
    <g fill="#2b2730"><ellipse cx="15.5" cy="20.5" rx="1.15" ry="1.55"/><ellipse cx="24.5" cy="20.5" rx="1.15" ry="1.55"/></g>
    {type===0&&<g fill="none" stroke="#33364a" strokeWidth="1.3"><circle cx="15.2" cy="20.5" r="4"/><circle cx="24.8" cy="20.5" r="4"/><path d="M19 20h2"/></g>}
    <path d="M18 26q2 2 4 0" fill="none" stroke="#a85342" strokeWidth="1.2" strokeLinecap="round"/>
  </svg>
}
export function Person({name}:{name:string}){
  return <span className="person" title={"负责人 · "+(name||"未指定")}><Avatar name={name}/><span>{name||"未指定"}</span></span>
}
export function DateLabel({task:t,now}:{task:Task,now:number}){
  const done=t.status==="done",tm=done?t.completed:t.due;
  if(t.auto&&(done||!t.auto.clock))return <span className={"due-label "+(done?"completed":tm&&tm<day(now,1)?"urgent":"")}>
    {done?<CircleCheck size={15}/>:<CalendarDays size={15}/>}{done?"已办结":t.auto.date||"未定日期"}{!done&&t.reminder?<Bell size={14}/>:null}</span>;
  const highlight=tm!=null && !done && tm<day(now,1);
  return <span className={"due-label "+(done?"completed":highlight?"urgent":"")} title={(done?"完成时间":"截止时间")+" "+(localValue(tm).replace("T"," ")||"未设置")+(t.reminder&&!done?" · 提醒 "+localValue(t.reminder).replace("T"," "):"")}>
    {done?<CircleCheck size={15}/>:tm&&tm<now?<CalendarClock size={15}/>:<CalendarDays size={15}/>}
    {tm?labelDate(tm,now):"无截止时间"}
    {t.reminder&&!done?<Bell className="alarm" size={14}/>:null}
  </span>;
}
export function Popup({trigger,children,className="",align="end"}:{trigger:ReactElement;children:ReactNode;className?:string;align?:"start"|"end"|"center"}){
  return <Popover.Root><Popover.Trigger asChild>{trigger}</Popover.Trigger>
    <Popover.Portal><Popover.Content className={"popover "+className} sideOffset={6} align={align} collisionPadding={12} onCloseAutoFocus={e=>{if(document.querySelector('[role=dialog].modal')) e.preventDefault()}}>{children}</Popover.Content></Popover.Portal>
  </Popover.Root>
}
export const ClosePopup=Popover.Close;
export function Choice<T extends string>({options,value,onChange,trigger}:{options:Record<T,string>,value:T,onChange:(k:T)=>void,trigger:ReactElement}){
  return <Popup trigger={trigger}>
    {keys(options).map(k=><Popover.Close key={k} className={"menu-item "+(value===k?"selected":"")} onClick={()=>onChange(k)}>{options[k]}{k===value?<Check size={16}/>:null}</Popover.Close>)}
  </Popup>
}
export function StatusMenu({value,onChange}:{value:Status;onChange:(s:Status)=>void}){
  return <Choice options={statuses} value={value} onChange={onChange} trigger={<button className="status-select" aria-label={"更改状态，当前"+statuses[value]}><StatusIcon status={value}/>{statuses[value]}<ChevronDown size={13}/></button>}/>
}
export function Modal({title,children,onClose,small=false,dirty=false}:{title:string;children:ReactNode;onClose:()=>void;small?:boolean;dirty?:boolean}){
  return <Dialog.Root open onOpenChange={v=>{if(!v)onClose()}}><Dialog.Portal><Dialog.Overlay className="overlay"/>
    <Dialog.Content aria-describedby={undefined} className={"modal "+(small?"small":"")} onPointerDownOutside={e=>{if(dirty)e.preventDefault()}}>
      <div className="modal-head"><Dialog.Title>{title}</Dialog.Title><Dialog.Close className="icon-button" aria-label="关闭"><X size={20}/></Dialog.Close></div>
      {children}
    </Dialog.Content></Dialog.Portal></Dialog.Root>;
}
export function SelectBox<T extends string>({label,options,value,onChange,disabled=false}:{label:string;options:Record<T,string>;value:T;onChange:(v:T)=>void;disabled?:boolean}){
  return <label className="field">{label}<span className="select"><select value={value} onChange={e=>onChange(e.target.value as T)} disabled={disabled}>{keys(options).map(k=><option key={k} value={k}>{options[k]}</option>)}</select><ChevronDown size={16}/></span></label>
}
