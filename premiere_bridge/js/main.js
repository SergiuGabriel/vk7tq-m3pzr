// Afterwedd bridge: the app leaves jobs (JSON) in a folder, this picks them up inside Premiere.
// Two copies can run (the visible panel and the invisible worker): a job is claimed by renaming it, so only one runs it.
(function(){
  var cs=window.__adobe_cep__;
  var st=document.getElementById("st");
  function say(t){ if(st) st.textContent=t; }
  if (typeof require==="undefined"){ say("Node.js is not enabled: reinstall the bridge from Afterwedd > Settings."); return; }
  var fs=require("fs"), path=require("path"), os=require("os");
  var BASE=process.platform==="win32" ? path.join(process.env.APPDATA||os.homedir(), "Afterwedd Bridge")
                                        : path.join(os.homedir(), "Library", "Application Support", "Afterwedd Bridge");
  var JOBS=path.join(BASE,"jobs"), DONE=path.join(BASE,"done");
  try{ fs.mkdirSync(JOBS,{recursive:true}); fs.mkdirSync(DONE,{recursive:true}); }catch(e){}
  try{ fs.writeFileSync(path.join(BASE,"alive"), String(Date.now())); }catch(e){}
  var busy=false, lastAct=0, VERSION="1.0.9", PPRO="";
  // v1.0.7: a job left half-done by a closed Premiere is NOT run again (it came in again after every restart);
  // Afterwedd offers "Send again" itself
  try{ fs.readdirSync(JOBS).forEach(function(f){ if(/\.run$/.test(f)){ var x=path.join(JOBS,f); if(Date.now()-fs.statSync(x).mtimeMs>900000){ try{ fs.writeFileSync(path.join(DONE,f.replace(/\.run$/,".json")), JSON.stringify({ok:false,expired:true,msg:"Stopped when Premiere closed."})); }catch(e2){} fs.unlinkSync(x); } } }); }catch(e){}

  function ev(code){ return new Promise(function(res){ cs.evalScript(code, function(r){ var o=null; try{ o=JSON.parse(r); }catch(e){ o={ok:false,msg:String(r)}; } res(o); }); }); }
  function q(s){ return '"'+String(s).replace(/\\/g,"\\\\").replace(/"/g,'\\"')+'"'; }
  function sleep(ms){ return new Promise(function(r){ setTimeout(r,ms); }); }
  function finish(id, o){
    try{ fs.writeFileSync(path.join(DONE,id+".json"), JSON.stringify(o)); }catch(e){}
    say((o.ok?"Done: ":"Problem: ")+(o.msg||""));
  }
  async function runJob(id, job){
    var seq=null, msg=[];
    if (job.xml){
      say("Importing "+path.basename(job.xml)+"…");
      var r=await ev("MMMBridge.importXml("+q(job.xml)+","+q(job.name||"")+")");
      if (!r || !r.ok) return r && r.wait ? null : {ok:false, msg:(r&&r.msg)||"Import failed."};
      seq=r.seq; msg.push("Imported \""+r.name+"\".");
      await sleep(800);
    }
    if (job.look){                              // v1.0.8: the adjustment layer with the LUT and the bars already on it
      say("Adjustment layer…");
      var a=await ev("MMMBridge.lookPlace("+q(seq||"")+","+q(job.look)+")");
      msg.push((a&&a.msg)||"");
      if (!a || !a.ok) return {ok:false, msg:msg.join(" ")};
    }
    if (job.markers){                           // v1.0.9: the problems of the Delivery check on the sequence itself
      say("Markers…");
      var m=await ev("MMMBridge.addMarkers("+q(job.name||"")+","+q(JSON.stringify(job.markers))+","+(Number(job.length)||0)+")");
      msg.push((m&&m.msg)||"");
      if (!m || !m.ok) return {ok:false, msg:msg.join(" ")};
    }
    return {ok:true, msg:msg.join(" ")};
  }
  async function tick(){
    if (busy) return;
    busy=true;
    try{
      try{ fs.writeFileSync(path.join(BASE,"alive"), String(Date.now())); }catch(e){}
      if (!PPRO){ var v0=await ev("MMMBridge.version()"); PPRO=(v0&&v0.v)||"?"; }
      try{ fs.writeFileSync(path.join(BASE,"running.json"), JSON.stringify({v:VERSION, premiere:PPRO, ts:Date.now()})); }catch(e){}
      if (Date.now()-lastAct>20000){            // the project open now (Afterwedd's Edit time counts it, locally)
        lastAct=Date.now();
        var inf=await ev("MMMBridge.info()");
        try{ fs.writeFileSync(path.join(BASE,"active.json"), JSON.stringify({name:(inf&&inf.name)||"", path:(inf&&inf.path)||"", ts:Date.now()})); }catch(e){}
      }
      var files=fs.readdirSync(JOBS).filter(function(f){ return /\.json2?$/.test(f); }).sort();
      for (var i=0;i<files.length;i++){
        var src=path.join(JOBS,files[i]), run=src.replace(/\.json2?$/,".run");
        try{ fs.renameSync(src, run); }catch(e){ continue; }      // the other copy took it
        var id=files[i].replace(/\.json2?$/,""), job=null;
        try{ job=JSON.parse(fs.readFileSync(run,"utf8")); }catch(e){ finish(id,{ok:false,msg:"Unreadable job."}); try{ fs.unlinkSync(run); }catch(e2){} continue; }
        var lim = job.until || (fs.statSync(run).mtimeMs + 900000);
        if (Date.now() > lim){ finish(id,{ok:false,expired:true,msg:"Not imported: it waited more than 15 minutes."}); try{ fs.unlinkSync(run); }catch(e2){} continue; }
        var info=await ev("MMMBridge.info()");
        if (!info || !info.project){ fs.renameSync(run, src); say("Open a project in Premiere: Afterwedd is waiting with "+(job.xml ? path.basename(job.xml) : (job.name||""))); continue; }
        var res;
        try{ res=await runJob(id, job); }catch(e){ res={ok:false, msg:String(e)}; }
        if (res===null){ fs.renameSync(run, src); continue; }
        finish(id, res);
        try{ fs.unlinkSync(run); }catch(e){}
      }
    }catch(e){ say("Bridge error: "+e); }
    busy=false;
  }
  setInterval(tick, 1500);
  tick();
})();
