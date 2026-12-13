// Afterwedd bridge (Premiere side). Called by js/main.js when the app leaves a job.
// The adjustment layer + crop follows the owner's WarpAutomation panel (same steps, proven in Premiere 2026).
var MMMBridge = (function(){
  function js(o){
    if (o===null || o===undefined) return "null";
    var t=typeof o;
    if (t=="number" || t=="boolean") return String(o);
    if (t=="string") return '"'+o.replace(/\\/g,"\\\\").replace(/"/g,'\\"').replace(/\n/g,"\\n").replace(/\r/g,"")+'"';
    var out=[], k;
    if (o instanceof Array){ for (k=0;k<o.length;k++) out.push(js(o[k])); return "["+out.join(",")+"]"; }
    for (k in o) out.push(js(String(k))+":"+js(o[k]));
    return "{"+out.join(",")+"}";
  }
  function walk(bin, depth, fn){
    for (var i=0;i<bin.children.numItems;i++){
      var it=bin.children[i];
      fn(it);
      if (it.type==2 && depth<6) walk(it, depth+1, fn);
    }
  }
  function info(){
    try{
      if (!app.project || !app.project.rootItem) return js({project:false});
      var pp=""; try{ pp=app.project.path; }catch(e){}
      return js({project:!!pp, path:pp||"", name:app.project.name||""});
    }catch(e){ return js({project:false, error:e.toString()}); }
  }
  function seqIds(){
    var ids={};
    for (var i=0;i<app.project.sequences.numSequences;i++) ids[app.project.sequences[i].sequenceID]=1;
    return ids;
  }
  // import the app's XML into the open project, open its sequence
  function importXml(path, name){
    try{
      if (!app.project || !app.project.rootItem) return js({ok:false, wait:true, msg:"No project is open in Premiere."});
      var f=new File(path);
      if (!f.exists) return js({ok:false, msg:"The XML is not on this computer: "+path});
      var before=seqIds();
      // v8.0: everything of the XML goes into ONE bin (Premiere makes a new clip for every file of an XML; in the
      // project's root they mixed with his own bins); the sequence is moved back to the root, in sight
      var root=app.project.rootItem, bin=null, bname="Afterwedd · "+(name||f.name.replace(/\.xml$/i,"")), n=1, t=bname;
      var taken=function(nm){ for (var c=0;c<root.children.numItems;c++){ if (root.children[c].name==nm) return true; } return false; };
      while (taken(t)){ n++; t=bname+" ("+n+")"; }
      try{ bin=root.createBin(t); }catch(eb){ bin=null; }
      var ok=app.project.importFiles([f.fsName], true, bin||root, false);
      var seq=null, i, s;
      for (i=0;i<app.project.sequences.numSequences;i++){
        s=app.project.sequences[i];
        if (!before[s.sequenceID]){ if (!seq || s.name==name) seq=s; }
      }
      if (!seq) return js({ok:false, msg:"Premiere imported the XML but no new sequence appeared."});
      try{ if (bin && seq.projectItem) seq.projectItem.moveBin(root); }catch(em){}
      // v8.0 (owner tested Edit > Consolidate Duplicates on his Premiere: the sequence stays the same): the clips of the
      // XML that are already in the project are merged into the ones he has; an empty Afterwedd bin is removed
      try{ app.project.consolidateDuplicates(); }catch(ec){}
      try{ if (bin && bin.children && bin.children.numItems == 0) bin.deleteBin(); }catch(ed){}
      app.project.openSequence(seq.sequenceID);
      return js({ok:true, seq:seq.sequenceID, name:seq.name});
    }catch(e){ return js({ok:false, msg:"Import failed: "+e.toString()}); }
  }
  function adjItems(){
    var out=[];
    walk(app.project.rootItem, 0, function(it){ if (it.type!=2 && /^Adjustment Layer/i.test(it.name)) out.push(it); });
    return out;
  }
  function adjPrep(seqId){
    try{
      if (seqId){
        for (var i=0;i<app.project.sequences.numSequences;i++){
          var s=app.project.sequences[i];
          if (s.sequenceID==seqId){ app.project.openSequence(seqId); break; }
        }
      }
      if (!app.project.activeSequence) return js({ok:false, msg:"No active sequence."});
      var ids=[], l=adjItems();
      for (var k=0;k<l.length;k++) ids.push(l[k].nodeId);
      return js({ok:true, ids:ids.join(","), name:app.project.name||""});
    }catch(e){ return js({ok:false, msg:e.toString()}); }
  }
  function getProp(cl, comp, prop){
    for (var i=0;i<cl.components.numItems;i++){
      var c=cl.components[i];
      if (c.displayName==comp){
        for (var p=0;p<c.properties.numItems;p++){ if (c.properties[p].displayName==prop) return c.properties[p]; }
      }
    }
    return null;
  }
  function qeAt(seq, track, secs){
    var fr=1/25; try{ fr=Number(seq.timebase)/254016000000; if(!(fr>0)) fr=1/25; }catch(e){}
    var qeTr=qe.project.getActiveSequence().getVideoTrackAt(track), best=null, bd=1e9;
    for (var i=0;i<qeTr.numItems;i++){
      var q=qeTr.getItemAt(i);
      if (String(q.type)=="Empty") continue;
      var d=Math.abs(Number(q.start.secs)-secs);
      if (d<bd){ bd=d; best=q; }
    }
    return (best && bd<=fr*0.75) ? best : null;
  }
  function lastEnd(seq){
    var e=0, t, c;
    for (t=0;t<seq.videoTracks.numTracks;t++) for (c=0;c<seq.videoTracks[t].clips.numItems;c++) e=Math.max(e, seq.videoTracks[t].clips[c].end.seconds);
    for (t=0;t<seq.audioTracks.numTracks;t++) for (c=0;c<seq.audioTracks[t].clips.numItems;c++) e=Math.max(e, seq.audioTracks[t].clips[c].end.seconds);
    return e;
  }
  // the adjustment layer created just before (not in oldCsv) over the whole sequence, on an empty track above
  // everything, with Crop top / bottom
  // the Lumetri Color added last on the clip, its Creative "Look" pointed at the LUT file (the steps the Adobe community
  // found: Look = 1, its "active" 3 places before, the path 2 places before; intensity right after); else Input LUT
  // v1.0.4 (owner: "the LUT is there, but only with its name, the file is not applied"): writing the path only renames
  // the Look, Premiere does not read the file. A look Premiere applies is one of its Look list: the app copies the LUT
  // into Premiere's Creative folder and here the list is walked (setValue(index)) until the Look's path is that file.
  function setLut(cl, path, intensity){
    var lum=null, c, p;
    for (c=0;c<cl.components.numItems;c++){ if (/Lumetri/i.test(cl.components[c].displayName)) lum=cl.components[c]; }
    if (!lum) return false;
    var pr=lum.properties, base=String(path).replace(/^.*[\/\\]/,"").replace(/\.[^.]*$/,"").toLowerCase();
    function inten(p){ for (var j=p+1;j<Math.min(pr.numItems,p+4);j++){ if (/Intensity/i.test(pr[j].displayName)){ try{ pr[j].setValue(intensity,true); }catch(e){} break; } } }
    function pathIs(p){
      var v=""; try{ v=String(pr[p-2].getValue()); }catch(e){ v=""; }
      return v.toLowerCase().indexOf(base)>=0;
    }
    for (p=3;p<pr.numItems;p++){
      if (pr[p].displayName!="Look") continue;
      try{ pr[p-3].setValue(1,true); }catch(e){}
      var last="", same=0;
      for (var i=1;i<400;i++){              // the list: built-in looks + his Creative folder, in Premiere's order
        try{ pr[p].setValue(i,true); }catch(e){ break; }
        if (pathIs(p)){ inten(p); return "applied"; }
        var v=""; try{ v=String(pr[p-2].getValue()); }catch(e){}
        if (v==last){ if (++same>3) break; } else { same=0; last=v; }   // past the end of the list
      }
      try{ pr[p-2].setValue(path,true); pr[p].setValue(1,true); inten(p); return "named"; }catch(e){ break; }
    }
    try{ pr[4].setValue(path,true); pr[6].setValue(1,true); return "named"; }catch(e){}
    return false;
  }
  function adjPlace(oldCsv, crop, lutsJson){
    try{
      app.enableQE();
      var seq=app.project.activeSequence;
      if (!seq) return js({ok:false, msg:"No active sequence."});
      var l=adjItems(), pi=null, old=","+oldCsv+",", i;
      for (i=0;i<l.length;i++) if (old.indexOf(","+l[i].nodeId+",")<0) pi=l[i];
      if (!pi) return js({ok:false, msg:"Couldn't find the new adjustment layer in the Project panel."});
      var endS=lastEnd(seq);
      if (endS<=0) return js({ok:false, msg:"The sequence is empty."});
      function topEmpty(){ for (var k=seq.videoTracks.numTracks-1;k>=0;k--){ if(seq.videoTracks[k].clips.numItems==0) return k; } return -1; }
      function aboveAll(k){ for (var m=k+1;m<seq.videoTracks.numTracks;m++){ if(seq.videoTracks[m].clips.numItems>0) return false; } return true; }
      var track=topEmpty();
      if (track<0 || !aboveAll(track)){
        try{ qe.project.getActiveSequence().addTracks(1, seq.videoTracks.numTracks, 0); }catch(e){}
        track=topEmpty();
      }
      if (track<0 || seq.videoTracks[track].clips.numItems>0) return js({ok:false, msg:"Couldn't add an empty video track on top."});
      seq.videoTracks[track].overwriteClip(pi, 0);
      var cl=seq.videoTracks[track].clips[0];
      if (!cl) return js({ok:false, msg:"Couldn't place the adjustment layer on the timeline."});
      try{ var T=new Time(); T.seconds=endS; cl.end=T; }catch(e){}
      cl=seq.videoTracks[track].clips[0];
      var note=(cl.end.seconds < endS-0.2) ? " The layer only covers "+Math.round(cl.end.seconds)+" s: drag its end to the end of the film." : "";
      try{ pi.name="Afterwedd crop"; }catch(e){}
      var luts=[]; try{ luts=eval("("+(lutsJson||"[]")+")"); }catch(e){ luts=[]; }
      var done=[], miss=[];
      for (var u=0;u<luts.length;u++){        // his LUT(s): one Lumetri Color each, on the layer only (never per clip)
        var lf=new File(luts[u].path);
        if (!lf.exists){ miss.push(lf.name); continue; }
        var ql=qeAt(seq, track, cl.start.seconds);
        if (!ql){ miss.push(lf.name); continue; }
        ql.addVideoEffect(qe.project.getVideoEffectByName("Lumetri Color"));
        cl=seq.videoTracks[track].clips[0];
        var how=setLut(cl, lf.fsName, Number(luts[u]["int"]||100));
        if (how=="applied") done.push(decodeURI(lf.name)); else miss.push(decodeURI(lf.name)+(how=="named"?" (only its name: choose it again in Lumetri > Creative > Look)":""));
      }
      var lutMsg=(done.length?" LUT: "+done.join(", ")+".":"")+(miss.length?" LUT not set: "+miss.join(", ")+" (put it on the layer by hand).":"");
      if (crop>0){
        var q=qeAt(seq, track, cl.start.seconds);
        if (!q) return js({ok:true, msg:"Adjustment layer on V"+(track+1)+", but Crop could not be added."+lutMsg+note});
        q.addVideoEffect(qe.project.getVideoEffectByName("Crop"));
        cl=seq.videoTracks[track].clips[0];
        var top=getProp(cl,"Crop","Top"), bot=getProp(cl,"Crop","Bottom");
        if (!top || !bot) return js({ok:true, msg:"Adjustment layer on V"+(track+1)+" with Crop, but Top / Bottom could not be set."+lutMsg+note});
        top.setValue(crop,true); bot.setValue(crop,true);
      }
      return js({ok:true, track:track+1, msg:"Adjustment layer on V"+(track+1)+(crop>0?" with Crop "+crop+" % top / bottom.":".")+lutMsg+note});
    }catch(e){ return js({ok:false, msg:"Error: "+e.toString()}); }
  }
  return {info:info, importXml:importXml, adjPrep:adjPrep, adjPlace:adjPlace};
})();
