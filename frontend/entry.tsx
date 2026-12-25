import React,{useEffect,useState} from "react";
import {createRoot} from "react-dom/client";
import WorkReader from "./WorkReader";
import "./globals.css";
function App(){const [role,setRole]=useState("");const [error,setError]=useState("");const [busy,setBusy]=useState(false);
useEffect(()=>{fetch("/api/session",{cache:"no-store"}).then(r=>r.json()).then(d=>setRole(d.role||"guest")).catch(()=>setRole("guest"));},[]);
async function login(e:React.FormEvent<HTMLFormElement>){e.preventDefault();setBusy(true);setError("");const form=new FormData(e.currentTarget);try{const response=await fetch("/api/login",{method:"POST",headers:{"Content-Type":"application/json","x-shixu":"1"},body:JSON.stringify({account:form.get("account"),password:form.get("password")})});const d=await response.json();if(!response.ok)throw new Error(d.error||"无法登录");setRole(d.role);}catch(e){setError(e instanceof Error?e.message:"登录失败");}finally{setBusy(false);}}
async function logout(){await fetch("/api/logout",{method:"POST",headers:{"x-shixu":"1"}});location.reload();}
if(!role)return <div style={{padding:40}}>正在加载…</div>;
if(role==="guest")return <main style={{maxWidth:425,margin:"12vh auto",padding:28,border:"1px solid #e6eaf1",borderRadius:16}}><h1>拾序 · 工作管理</h1><p style={{margin:"16px 0"}}>请使用已授权的工号或工作邮箱登录。</p><form onSubmit={login}><label>账号<input name="account" autoComplete="username" required/></label><label style={{display:"block",marginTop:12}}>密码<input name="password" type="password" autoComplete="current-password" required/></label>{error&&<p role="alert" style={{color:"#b42318",paddingTop:12}}>{error}</p>}<button type="submit" className="primary" style={{width:"100%",marginTop:20}} disabled={busy}>登录</button></form></main>;
return <><div style={{position:"fixed",right:16,bottom:16,zIndex:100,background:"white",border:"1px solid #e6eaf1",padding:8,borderRadius:6}}><button className="secondary" onClick={logout}>退出登录</button></div><WorkReader role={role}/></>}
createRoot(document.getElementById("root")!).render(<App/>);
