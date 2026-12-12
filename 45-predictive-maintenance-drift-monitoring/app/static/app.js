(function(){
var A="#2BD9A5",B="#FF3D81",MU="#94A3B8",GRID="#1a2640",TX="#F8FAFC";
var $=function(s,r){return (r||document).querySelector(s)};var $$=function(s,r){return Array.prototype.slice.call((r||document).querySelectorAll(s))};
var OV=null,SER=null,SEL="M-202",CY=null,LAY=null,RUNNING=false;
function f2(x,n){return x==null?"-":Number(x).toFixed(n==null?2:n)}
function esc(s){return String(s).replace(/&/g,"&amp;").replace(/</g,"&lt;").replace(/>/g,"&gt;")}
function get(u){return fetch(u).then(function(r){return r.json()})}
function verdict(m,R){var sig=[];if(m.vibration_drift_score>R.psi)sig.push("v");if(m.temp_drift_score>R.psi)sig.push("t");if(m.pressure_drift_score>R.psi)sig.push("p");
  var nt=sig.filter(function(x){return x!="t"}).length;if(nt>0||sig.length>=2)return "inv";if(sig.length||m.avg_vibration_mm_s>=R.warn)return "watch";return "ok"}
/* ---------- KPIs and table */
function renderOverview(){var R=OV.rules,M=OV.machines;
  var flags=M.reduce(function(a,m){return a+(m.flagged_days||0)},0),stops=M.reduce(function(a,m){return a+(m.stops_30d||0)},0),down=M.reduce(function(a,m){return a+(m.downtime_30d||0)},0);
  var inv=M.filter(function(m){return verdict(m,R)=="inv"}).length,wat=M.filter(function(m){return verdict(m,R)=="watch"}).length;
  var k=[["Machines monitored","8","3 production lines","good"],["Model flags, last 7 days",String(flags),"of 8 machines","good"],["Stops, last 30 days",String(stops),down+" minutes of downtime",stops?"bad":"good"],
   ["Prediction accuracy",f2(OV.accuracy30,3),"last 30 days, floor "+R.accuracy_floor,OV.accuracy30<R.accuracy_floor?"bad":"good"],["Recall (failures caught)",f2(OV.recall30,2),"last 30 days, floor "+R.recall_floor,OV.recall30<R.recall_floor?"bad":"good"],
   ["Sensors drifting",inv+" + "+wat,"to investigate + to watch",inv?"bad":"good"]];
  $("#kpis").innerHTML=k.map(function(x){return '<div class="kpi '+x[3]+'"><div class="k">'+x[0]+'</div><div class="v">'+x[1]+'</div><div class="s">'+x[2]+'</div></div>'}).join("");
  var h='<table><tr><th>Machine</th><th>Line</th><th>Vibration, mm/s</th><th>Vib drift</th><th>Temp drift</th><th>Press drift</th><th>Model risk (7 d)</th><th>Stops 30d</th><th>Status</th></tr>';
  M.forEach(function(m){var v=verdict(m,R),vw=Math.min(100,m.avg_vibration_mm_s/6*100),hotv=m.avg_vibration_mm_s>=R.warn,rk=m.avg_predicted_failure_prob;
    h+='<tr class="row'+(m.machine_id==SEL?" sel":"")+'" data-m="'+m.machine_id+'"><td><span class="mid">'+m.machine_id+'</span> <span class="mname">'+m.machine_name+'</span></td><td class="mname">'+m.line_name.replace(" Line","")+'</td>'+
     '<td><span class="bar'+(hotv?" hot":"")+'"><i style="width:'+vw+'%"></i></span><span class="num'+(hotv?" hot":"")+'">'+f2(m.avg_vibration_mm_s)+'</span></td>'+
     '<td class="num'+(m.vibration_drift_score>R.psi?" hot":" dim")+'">'+f2(m.vibration_drift_score)+'</td><td class="num'+(m.temp_drift_score>R.psi?" hot":" dim")+'">'+f2(m.temp_drift_score)+'</td><td class="num'+(m.pressure_drift_score>R.psi?" hot":" dim")+'">'+f2(m.pressure_drift_score)+'</td>'+
     '<td><span class="bar"><i style="width:'+Math.max(2,rk*100)+'%"></i></span><span class="num dim">'+f2(rk,2)+'</span></td><td class="num'+(m.stops_30d>0?" hot":" dim")+'">'+(m.stops_30d||0)+'</td>'+
     '<td><span class="pill '+v+'">'+({ok:"OK",watch:"WATCH",inv:"INVESTIGATE"})[v]+'</span></td></tr>'});
  $("#mtable").innerHTML=h+'</table>';
  $$("#mtable tr.row").forEach(function(tr){tr.onclick=function(){SEL=tr.dataset.m;renderOverview();loadSeries(true)}})}
/* ---------- charts */
function fitCanvas(c){var r=c.getBoundingClientRect(),d=window.devicePixelRatio||1;c.width=Math.round(r.width*d);c.height=Math.round(r.height*d);var x=c.getContext("2d");x.setTransform(d,0,0,d,0,0);return{x:x,w:r.width,h:r.height}}
function roll(arr,n){var o=[];for(var i=0;i<arr.length;i++){var s=0,c=0;for(var j=Math.max(0,i-n+1);j<=i;j++){if(arr[j]!=null){s+=arr[j];c++}}o.push(c?s/c:null)}
  /* hide the tail where the outcome is not known yet */var last=-1;for(var k=0;k<arr.length;k++)if(arr[k]!=null)last=k;for(var q=last+1;q<o.length;q++)o[q]=null;return o}
function drawChart(c,cfg,prog){var o=fitCanvas(c),x=o.x,W=o.w,H=o.h,P={l:46,r:46,t:10,b:24},n=cfg.days.length,pw=W-P.l-P.r,ph=H-P.t-P.b;
  function X(i){return P.l+pw*i/(n-1)}function YL(v){return P.t+ph*(1-v/cfg.lmax)}function YR(v){return P.t+ph*(1-v/cfg.rmax)}
  x.clearRect(0,0,W,H);x.font="11.5px Inter,Segoe UI,Arial,sans-serif";x.textBaseline="middle";
  for(var g=0;g<=4;g++){var y=P.t+ph*g/4;x.strokeStyle=GRID;x.lineWidth=1;x.beginPath();x.moveTo(P.l,y);x.lineTo(W-P.r,y);x.stroke();
    x.fillStyle=MU;x.textAlign="right";x.fillText(f2(cfg.lmax*(1-g/4),cfg.ld),P.l-7,y);x.textAlign="left";x.fillText(f2(cfg.rmax*(1-g/4),cfg.rd),W-P.r+7,y)}
  var seen={};for(var i=0;i<n;i++){var m=cfg.days[i].slice(0,7);if(!seen[m]&&cfg.days[i].slice(8)<="03"||(i==0)){seen[m]=1;x.fillStyle=MU;x.textAlign="center";var mm=["Jan","Feb","Mar","Apr","May","Jun","Jul","Aug","Sep","Oct","Nov","Dec"][parseInt(cfg.days[i].slice(5,7))-1];x.fillText(mm+" "+cfg.days[i].slice(8),X(i),H-8)}}
  x.save();x.beginPath();x.rect(P.l-2,0,(pw+4)*prog,H);x.clip();
  (cfg.lines||[]).forEach(function(l){var y=l.axis=="R"?YR(l.v):YL(l.v);x.setLineDash([5,4]);x.strokeStyle=l.c;x.globalAlpha=.75;x.lineWidth=1.2;x.beginPath();x.moveTo(P.l,y);x.lineTo(W-P.r,y);x.stroke();x.setLineDash([]);x.globalAlpha=1;x.fillStyle=l.c;x.textAlign=l.r?"right":"left";x.fillText(l.t,l.r?W-P.r-6:P.l+6,l.d?y+11:y-8)});
  cfg.series.forEach(function(s){var Y=s.axis=="R"?YR:YL;x.beginPath();var st=false;for(var i=0;i<n;i++){var v=s.v[i];if(v==null){st=false;continue}var px=X(i),py=Y(Math.min(v,s.axis=="R"?cfg.rmax:cfg.lmax));if(!st){x.moveTo(px,py);st=true}else x.lineTo(px,py)}
    x.strokeStyle=s.c;x.lineWidth=2.4;x.lineJoin="round";x.stroke();if(s.fill){x.lineTo(X(n-1),P.t+ph);x.lineTo(X(0),P.t+ph);x.closePath();var gr=x.createLinearGradient(0,P.t,0,P.t+ph);gr.addColorStop(0,s.c+"44");gr.addColorStop(1,s.c+"00");x.fillStyle=gr;x.fill()}});
  (cfg.marks||[]).forEach(function(mk){var i=cfg.days.indexOf(mk.d);if(i<0)return;var px=X(i),py=P.t+ph-2;x.fillStyle=B;x.beginPath();x.moveTo(px,py-9-mk.s);x.lineTo(px-5,py);x.lineTo(px+5,py);x.closePath();x.fill()});
  (cfg.notes||[]).forEach(function(nt){var i=cfg.days.indexOf(nt.d);if(i<0)return;var px=X(i);x.strokeStyle=nt.c;x.globalAlpha=.55;x.setLineDash([2,4]);x.beginPath();x.moveTo(px,P.t);x.lineTo(px,P.t+ph);x.stroke();x.setLineDash([]);x.globalAlpha=1;x.fillStyle=nt.c;x.textAlign=nt.al||"left";x.fillText(nt.t,px+(nt.al=="right"?-6:6),P.t+10+(nt.dy||0))});
  x.restore();return{P:P,X:X,n:n,pw:pw}}
var CH={};
function buildCfgs(){var S=SER,R=OV.rules,acc=roll(S.correct,14);var ev={};S.events.forEach(function(e){ev[e.day]=(ev[e.day]||0)+e.downtime_minutes});
  var marks=Object.keys(ev).map(function(d){return{d:d,s:Math.min(8,ev[d]/8)}});
  var firstPsi=null;for(var i=0;i<S.psi.length-2;i++){if(S.psi[i]>R.psi&&S.psi[i+1]>R.psi&&S.psi[i+2]>R.psi&&S.days[i]>="2026-09-01"){firstPsi=S.days[i];break}}
  var vmax=Math.max(6.5,Math.ceil(Math.max.apply(null,S.vib)+.5));
  var a={days:S.days,lmax:vmax,rmax:1,ld:0,rd:1,lines:[{v:R.warn,c:B,t:"warning "+R.warn+" mm/s",axis:"L",d:1},{v:R.critical,c:B,t:"critical "+R.critical+" mm/s",axis:"L"},{v:.5,c:A,t:"model flag threshold 0.5",axis:"R"}],
    series:[{v:S.vib,c:B,axis:"L",fill:1},{v:S.risk,c:A,axis:"R"}],marks:marks,notes:[]};
  if(firstPsi&&SEL=="M-202")a.notes.push({d:firstPsi,c:MU,t:"drift significant "+firstPsi.slice(5),dy:2});
  var pmax=Math.max(1,Math.ceil(Math.max.apply(null,S.psi)));
  var b={days:S.days,lmax:pmax,rmax:1,ld:0,rd:1,lines:[{v:R.psi,c:B,t:"significant drift 0.25",axis:"L"},{v:R.accuracy_floor,c:A,t:"accuracy floor "+R.accuracy_floor,axis:"R",r:1}],series:[{v:S.psi,c:B,axis:"L"},{v:acc,c:A,axis:"R"}],marks:[],notes:[]};
  CH={a:a,b:b,acc:acc}}
function paint(prog){if(!SER)return;buildCfgs();CH.ga=drawChart($("#cA"),CH.a,prog);CH.gb=drawChart($("#cB"),CH.b,prog)}
function loadSeries(anim){get("/api/series?machine="+SEL).then(function(s){SER=s;var m=OV.machines.filter(function(x){return x.machine_id==SEL})[0];$("#chartTitle").textContent=SEL+" "+(m?m.machine_name:"");
  if(!anim){paint(1);return}var t0=performance.now();(function step(t){var p=Math.min(1,(t-t0)/1400);paint(1-Math.pow(1-p,3));if(p<1)requestAnimationFrame(step)})(t0)})}
function hover(canvas,which){canvas.onmousemove=function(e){if(!SER||!CH.ga)return;var g=which=="a"?CH.ga:CH.gb,r=canvas.getBoundingClientRect(),px=e.clientX-r.left;var i=Math.round((px-g.P.l)/g.pw*(g.n-1));if(i<0||i>=g.n){$("#tip").style.display="none";return}
  var S=SER,ev=S.events.filter(function(x){return x.day==S.days[i]}).map(function(x){return x.failure_mode.replace(/_/g," ")+", "+x.downtime_minutes+" min"});
  var h="<b>"+S.days[i]+"</b><br><span class='b'>vibration "+f2(S.vib[i])+" mm/s</span><br><span class='a'>model risk "+f2(S.risk[i],2)+"</span><br>drift score "+f2(S.psi[i])+"<br>accuracy (14 d) "+(CH.acc[i]==null?"not known yet":f2(CH.acc[i],2));
  if(ev.length)h+="<br><span class='b'>STOP: "+ev.join("; ")+"</span>";var t=$("#tip");t.innerHTML=h;t.style.display="block";t.style.left=Math.min(window.innerWidth-220,e.clientX+14)+"px";t.style.top=(e.clientY+14)+"px"};
  canvas.onmouseleave=function(){$("#tip").style.display="none"}}
/* ---------- ontology graph */
var POS={Factory:[.5,.03],ProductionLine:[.5,.16],Machine:[.5,.30],Component:[.12,.42],Sensor:[.04,.68],SensorReading:[.14,.14],VibrationSensor:[.0,.93],TemperatureSensor:[.3,.93],PressureSensor:[.6,.93],Prediction:[.86,.30],ModelVersion:[.9,.08],FailureEvent:[.5,.55],FailureMode:[.88,.66],MaintenanceEvent:[.66,.86]};
function initCy(){get("/api/layers").then(function(L){LAY=L;$("#ontoStats").textContent=L.stats.triples+" triples, "+L.stats.instances+" instances";var W=700,H=560,els=[];
  L.nodes.forEach(function(n){var p=POS[n.id]||[.5,.5];els.push({data:{id:n.id,label:n.id,virt:n.virtual||n.knowledge?1:0},position:{x:40+p[0]*(W-120),y:30+p[1]*(H-70)}})});
  L.edges.forEach(function(e){els.push({data:{id:e.id,source:e.source,target:e.target,label:e.id}})});
  L.nodes.forEach(function(n){if(n.sub)els.push({data:{id:"sub_"+n.id,source:n.id,target:n.sub,label:"is a",sub:1}})});
  CY=cytoscape({container:$("#cy"),elements:els,layout:{name:"preset"},userZoomingEnabled:false,style:[
   {selector:"node",style:{label:"data(label)","text-valign":"center","text-halign":"center",color:TX,"font-size":12,"background-color":"#162239","border-width":1.5,"border-color":"#3b4d78",shape:"round-rectangle",width:"label",height:30,padding:"9px","font-family":"Inter,Segoe UI,Arial"}},
   {selector:"node[virt=1]",style:{"border-style":"dashed","border-color":MU}},
   {selector:"edge",style:{width:1.5,"line-color":"#3b4d78","target-arrow-color":"#3b4d78","target-arrow-shape":"triangle","curve-style":"bezier",label:"data(label)","font-size":10.5,color:MU,"text-rotation":"autorotate","text-margin-y":-8,"text-background-color":"#111A2E","text-background-opacity":1,"text-background-padding":2,"font-family":"Inter,Segoe UI,Arial"}},
   {selector:"edge[sub=1]",style:{"line-style":"dotted","target-arrow-shape":"triangle-backcurve"}},
   {selector:"node.glow",style:{"border-color":A,"border-width":3,"underlay-color":A,"underlay-opacity":.35,"underlay-padding":9,"background-color":"#10382f"}},
   {selector:"edge.glow",style:{"line-color":A,"target-arrow-color":A,width:3.5,color:A}}]})})}
function glow(nodes,edges){if(!CY)return;CY.elements().removeClass("glow");(nodes||[]).forEach(function(n){CY.getElementById(n).addClass("glow")});(edges||[]).forEach(function(e){CY.getElementById(e).addClass("glow")})}
var STEPNODES={okf:[[],[]],monitor:[["Prediction","Machine","ModelVersion","FailureEvent"],["predictsFor","scoredBy","occursOn"]],sensors:[["Sensor","VibrationSensor","TemperatureSensor","PressureSensor","Machine","Component"],["monitors","mountedOn"]],
  accuracy:[["Prediction","FailureEvent","Machine","ModelVersion"],["predictsFor","occursOn","scoredBy"]],investigate:[["Sensor","Component","Machine","FailureEvent","FailureMode","MaintenanceEvent","Prediction","ModelVersion"],["monitors","mountedOn","causedBy","hasMode","triggersMaintenance","occursOn","predictsFor","scoredBy"]],
  alert:[["Component","Machine","MaintenanceEvent"],["mountedOn","performedOn"]],retrain:[["Prediction","ModelVersion","FailureEvent"],["scoredBy","predictsFor"]]};
function callGlow(c){if(c.layer!="ontology"||!LAY)return;var q=c.sparql||"",ed=LAY.edges.filter(function(e){return q.indexOf("ex:"+e.id+" ")>=0||q.indexOf("ex:"+e.id+"\n")>=0}).map(function(e){return e.id});var nd=[];ed.forEach(function(id){var e=LAY.edges.filter(function(x){return x.id==id})[0];nd.push(e.source,e.target)});
  if(q.indexOf("FailureMode")>=0||q.indexOf("firstSign")>=0)nd.push("FailureMode");glow(nd,ed)}
/* ---------- agent trace */
var NAMES={okf:"Read the knowledge",monitor:"Monitor predictions",sensors:"Detect sensor changes",accuracy:"Find declining accuracy",investigate:"Investigate root cause",alert:"Maintenance alert",retrain:"Retraining advice"};
var LASTT=0;function stepDur(t){var d=Math.max(0,t-LASTT);LASTT=t;return d<0.1?'<0.1 s':d.toFixed(1)+' s'}
var ORDER=["monitor","sensors","accuracy","investigate","alert","retrain"];
var LBL={ossie:"OSSIE",ontology:"ONTOLOGY",okf:"OKF",llm:"LOCAL LLM"};
function PS(d){var p=$("#pane-agent");p.scrollTo({top:d.offsetTop+d.offsetHeight-p.clientHeight+20,behavior:"smooth"})}
function tracker(active){var T=[["monitor","1","Predictions"],["sensors","2","Sensors"],["accuracy","3","Accuracy"],["investigate","4","Root cause"],["alert","5","Actions"]];
  var ai=ORDER.indexOf(active==="retrain"?"alert":active);$("#tracker").innerHTML=T.map(function(t,i){var cls=ai<0?"":(i<ai?"done":(i==ai?"active":""));return '<div class="tstep '+cls+'"><b>'+t[1]+'. '+t[2]+'</b></div>'}).join("")}
function tbl(rows){if(!rows||!rows.length)return"";var cols=Object.keys(rows[0]);return '<table><tr>'+cols.map(function(c){return"<th>"+esc(c)+"</th>"}).join("")+'</tr>'+rows.map(function(r){return"<tr>"+cols.map(function(c){var v=r[c];if(typeof v=="number")v=Math.abs(v)>=100||Number.isInteger(v)?String(Math.round(v*100)/100):v.toFixed(3);return"<td>"+esc(v==null?"":v)+"</td>"}).join("")+"</tr>"}).join("")+"</table>"}
function callHtml(c){var meta=c.n!=null?c.n+" row"+(c.n==1?"":"s")+" · "+c.secs+"s":(c.secs?c.secs+"s":"");
  var det=(c.sql?esc(c.sql):"")+(c.sparql?esc(c.sparql):"")+(c.text&&c.layer!="ossie"&&c.layer!="ontology"?esc(c.text):"")+(c.rows?tbl(c.rows):"")+(c.check?'<div class="chk">check: '+esc(c.check)+'</div>':"");
  return '<div class="call"><div class="lc"><span class="ch '+c.layer+'">'+LBL[c.layer]+'</span><span class="lbl">'+esc(c.label||c.tool)+'</span><span class="meta">'+meta+'</span></div><div class="det">'+det+'</div></div>'}
function addStep(e){var tr=$("#trace");if(tr.querySelector(".empty"))tr.innerHTML="";var idx=ORDER.indexOf(e.step),d=document.createElement("div");d.className="step";d.dataset.step=e.step;
  var fin=e.finding?'<div class="finding">'+esc(e.finding).replace(/(M-\d+|0 of 8|Model-blind: yes|critical|significant)/g,"<em>$1</em>")+"</div>":"";
  d.innerHTML='<div class="sh"><span class="sn">'+(e.step=="okf"?"0":(e.step=="retrain"?"5":Math.min(5,idx+1)))+'</span><b>'+esc(e.title)+'</b><span class="t">'+stepDur(e.t)+'</span></div>'+fin+'<div class="calls"></div>';tr.appendChild(d);PS(d);
  var box=$(".calls",d);(e.calls||[]).forEach(function(c,i){setTimeout(function(){var w=document.createElement("div");w.innerHTML=callHtml(c);var el=w.firstChild;box.appendChild(el);
    el.onclick=function(){el.classList.toggle("open")};el.onmouseenter=function(){callGlow(c)};el.onmouseleave=function(){var s=STEPNODES[e.step];if(s)glow(s[0],s[1])}},i*140)});
  var s=STEPNODES[e.step];if(s)glow(s[0],s[1]);if(e.step!="okf")tracker(e.step)}
function addSummary(e){var d=document.createElement("div");d.className="step sum";d.innerHTML='<div class="sh"><span class="sn">*</span><b>Summary for the maintenance manager</b><span class="t">'+stepDur(e.t)+'</span></div><p>'+esc(e.text)+'</p><div class="meta">'+(e.from_model?"Written by the local model; every number checked against the layer outputs.":"Template text (the model's wording failed the number check).")+'</div>';
  $("#trace").appendChild(d);PS(d);$$("#tracker .tstep").forEach(function(x){x.classList.remove("active");x.classList.add("done")})}
/* ---------- action cards */
function showSensors(e){OV.machines.forEach(function(m){var s=e.sensors.filter(function(x){return x.machine_id==m.machine_id})[0]});}
function actionCards(al,rt){var tl=[["Drift significant",TLm.psi],["Vibration warning",al.warning_crossed],["Vibration critical",al.critical_crossed],["Alert raised","2026-11-30"]];
  var h='<div class="card alert"><h2><span class="p1">'+al.priority+'</span> Maintenance alert '+al.id+'</h2><div class="kv"><div class="k">Machine</div><div class="v"><b>'+al.machine+' '+al.machine_name+'</b>, '+al.line+'</div><div class="k">Component</div><div class="v"><b>'+al.component+'</b> ('+al.component_id+', sensor '+al.sensor+')</div>'+
   '<div class="k">Threshold breached</div><div class="v">'+al.threshold+'. Now <span class="hot">'+f2(al.current)+' mm/s</span></div><div class="k">Respond within</div><div class="v"><b>'+al.respond_within+'</b></div><div class="k">Why this priority</div><div class="v">'+esc(al.why_priority)+'</div>'+
   '<div class="k">Cost so far</div><div class="v">'+al.stops+' stops, '+al.downtime_min+' minutes, <b>$'+al.downtime_cost.toLocaleString()+'</b> at $'+al.cost_per_min+' a minute</div><div class="k">If inspected now</div><div class="v">A planned swap avoids about <b>$'+al.avoided_cost.toLocaleString()+'</b> against an unplanned seizure</div></div>'+
   '<div class="tl">'+tl.map(function(t){return'<div class="n"><b>'+(t[1]||"").slice(5)+'</b>'+t[0]+'</div>'}).join("")+'</div><b>Recommended inspection</b><ul class="ck">'+al.inspection.map(function(x){return"<li>"+esc(x)+"</li>"}).join("")+'</ul></div>';
  var mx=Math.max(rt.mean_now,rt.train_max)*1.08;function bar(l,v,c){return'<div class="r"><div class="l">'+l+'</div><div class="bb"><i style="width:'+(v/mx*100)+'%;background:'+c+'"></i></div><div class="vv">'+f2(v)+' mm/s</div></div>'}
  h+='<div class="card"><h2>Model retraining recommendation</h2><div class="kv"><div class="k">Model</div><div class="v">'+esc(rt.model)+'</div><div class="k">Trigger</div><div class="v"><b>'+(rt.trigger?"met":"not met")+'</b>: '+esc(rt.trigger_text)+'</div><div class="k">Drifted feature</div><div class="v"><b>'+esc(rt.feature)+'</b>, drift score '+f2(rt.psi)+', 14-day mean <span class="hot">+'+f2(rt.shift_pct,0)+'%</span> against training</div></div>'+
   '<div class="cmp">'+bar("Training mean",rt.mean_train,A)+bar("Training maximum",rt.train_max,A)+bar("Last 7 days",rt.mean_now,B)+'</div><div class="kv"><div class="k">Training window</div><div class="v">'+rt.window+'</div><div class="k">Hold-out</div><div class="v">'+rt.holdout+'</div><div class="k">Re-label</div><div class="v">'+rt.relabel_events+' failure events and '+rt.relabel_days+' prediction days that ended in a failure</div>'+
   '<div class="k">Features</div><div class="v">'+esc(rt.features)+'</div><div class="k">Shadow run</div><div class="v">'+rt.shadow+'</div><div class="k">Promotion gate</div><div class="v">'+rt.gates+'</div></div></div>';
  $("#pane-actions").innerHTML=h}
var TLm={psi:null};
/* ---------- run */
function reset(){LASTT=0;$("#trace").innerHTML="";tracker(null);$("#pane-actions").innerHTML='<div class="empty">The maintenance alert and the retraining recommendation appear here after the run.</div>';glow([],[])}
function handle(e){if(e.step=="done"){RUNNING=false;$("#btnRun").disabled=false;$("#btnReplay").disabled=false;return}
  if(e.step=="error"){$("#trace").insertAdjacentHTML("beforeend",'<div class="empty">Error: '+esc(e.text)+'</div>');RUNNING=false;$("#btnRun").disabled=false;return}
  if(e.step=="summary"){addSummary({t:e.t,text:e.text,from_model:e.from_model});return}
  addStep(e);if(e.step=="sensors"){TLm.psi=e.timeline.psi_significant;e.sensors.forEach(function(s){var m=OV.machines.filter(function(x){return x.machine_id==s.machine_id})[0];if(m)m._v=s.verdict})}
  if(e.step=="alert"){window._al=e.alert}if(e.step=="retrain"){actionCards(window._al,e.retrain);setTimeout(function(){switchTab("actions")},1500)}}
function run(){if(RUNNING)return;RUNNING=true;$("#btnRun").disabled=true;$("#btnReplay").disabled=true;reset();switchTab("agent");var es=new EventSource("/api/run");es.onmessage=function(m){var e=JSON.parse(m.data);handle(e);if(e.step=="done"){es.close()}};es.onerror=function(){es.close();RUNNING=false;$("#btnRun").disabled=false;$("#btnReplay").disabled=false}}
function replay(){if(RUNNING)return;get("/api/last").then(function(ev){if(!ev.length){return}RUNNING=true;$("#btnRun").disabled=true;$("#btnReplay").disabled=true;reset();switchTab("agent");var i=0;(function nx(){if(i>=ev.length)return;handle(ev[i]);var d=ev[i].step=="done"?0:1700;i++;setTimeout(nx,d)})()})}
function switchTab(p){$$(".tab").forEach(function(t){t.classList.toggle("on",t.dataset.p==p)});$$(".pane").forEach(function(x){x.classList.toggle("on",x.id=="pane-"+p)});if(p=="onto"&&CY){CY.resize();CY.fit(undefined,24)}}
$$(".tab").forEach(function(t){t.onclick=function(){switchTab(t.dataset.p)}});$("#btnRun").onclick=run;$("#btnReplay").onclick=replay;
window.addEventListener("resize",function(){paint(1)});hover($("#cA"),"a");hover($("#cB"),"b");
get("/api/overview").then(function(o){OV=o;renderOverview();loadSeries(true);initCy();tracker(null)});
})();
