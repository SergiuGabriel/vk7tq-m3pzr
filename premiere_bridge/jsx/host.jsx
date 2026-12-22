// Afterwedd bridge (Premiere side). Called by js/main.js when the app leaves a job.
// v1.0.8: the adjustment layer comes ready made (LUT and black bars on its source side) inside a small project file
// that Afterwedd writes; here it is only imported and laid over the film.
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
  function lastEnd(seq){
    var e=0, t, c;
    for (t=0;t<seq.videoTracks.numTracks;t++) for (c=0;c<seq.videoTracks[t].clips.numItems;c++) e=Math.max(e, seq.videoTracks[t].clips[c].end.seconds);
    for (t=0;t<seq.audioTracks.numTracks;t++) for (c=0;c<seq.audioTracks[t].clips.numItems;c++) e=Math.max(e, seq.audioTracks[t].clips[c].end.seconds);
    return e;
  }
  function version(){ var v=""; try{ v=String(app.version); }catch(e){} return js({v:v}); }
  // the adjustment layer of a look project (Afterwedd's colour.look_project) over the whole sequence, on an empty track
  // above everything
  function lookPlace(seqId, path){
    try{
      var f=new File(path), i, seq=null;
      if (!f.exists) return js({ok:false, msg:"The look file is missing: "+path});
      if (seqId){
        for (i=0;i<app.project.sequences.numSequences;i++){ if (app.project.sequences[i].sequenceID==seqId) seq=app.project.sequences[i]; }
        if (seq) app.project.openSequence(seqId);
      }
      if (!seq) seq=app.project.activeSequence;
      if (!seq) return js({ok:false, msg:"No active sequence."});
      var endS=lastEnd(seq);
      if (endS<=0) return js({ok:false, msg:"The sequence is empty."});
      var root=app.project.rootItem, before={}, pi=null;
      walk(root, 0, function(it){ before[it.nodeId]=1; });
      app.project.importFiles([f.fsName], true, root, false);
      walk(root, 0, function(it){ if (it.type!=2 && !before[it.nodeId]) pi=it; });
      if (!pi) return js({ok:false, msg:"Premiere did not take the look (LUT and black bars). Put them on an adjustment layer by hand."});
      function topEmpty(){ for (var k=seq.videoTracks.numTracks-1;k>=0;k--){ if(seq.videoTracks[k].clips.numItems==0) return k; } return -1; }
      function aboveAll(k){ for (var m=k+1;m<seq.videoTracks.numTracks;m++){ if(seq.videoTracks[m].clips.numItems>0) return false; } return true; }
      var track=topEmpty();
      if (track<0 || !aboveAll(track)){
        try{ app.enableQE(); qe.project.getActiveSequence().addTracks(1, seq.videoTracks.numTracks, 0); }catch(e){}
        track=topEmpty();
      }
      if (track<0 || seq.videoTracks[track].clips.numItems>0) return js({ok:false, msg:"Couldn't add an empty video track on top."});
      seq.videoTracks[track].overwriteClip(pi, 0);
      var cl=seq.videoTracks[track].clips[0];
      if (!cl) return js({ok:false, msg:"Couldn't place the adjustment layer on the timeline."});
      try{ var T=new Time(); T.seconds=endS; cl.end=T; }catch(e){}
      cl=seq.videoTracks[track].clips[0];
      var note=(cl.end.seconds < endS-0.2) ? " The layer only covers "+Math.round(cl.end.seconds)+" s: drag its end to the end of the film." : "";
      return js({ok:true, track:track+1, msg:"Adjustment layer on V"+(track+1)+"."+note});
    }catch(e){ return js({ok:false, msg:"Error: "+e.toString()}); }
  }
  // the problems of the Delivery check as markers on the sequence of that name; a marker that is already there is not
  // made twice
  function addMarkers(name, json, length){
    try{
      var list=eval("("+json+")"), i, k, s, seq=null, same=[];
      if (!app.project) return js({ok:false, msg:"No project is open in Premiere."});
      for (i=0;i<app.project.sequences.numSequences;i++){ s=app.project.sequences[i]; if (s.name==name) same.push(s); }
      if (!same.length) return js({ok:false, msg:"The open project has no sequence called: "+name});
      var act=app.project.activeSequence;
      for (i=0;i<same.length;i++){ if (act && same[i].sequenceID==act.sequenceID) seq=same[i]; }
      if (!seq && length>0){ for (i=0;i<same.length;i++){ if (!seq && Math.abs(lastEnd(same[i])-length)<1) seq=same[i]; } }
      if (!seq) seq=same[0];
      app.project.openSequence(seq.sequenceID);
      var have={}, mk=seq.markers, m=mk.getFirstMarker(), n=0;
      while (m){ have[Math.round(m.start.seconds*50)+"|"+m.name]=1; m=mk.getNextMarker(m); }
      for (k=0;k<list.length;k++){
        if (have[Math.round(list[k].t*50)+"|"+list[k].name]) continue;
        m=mk.createMarker(list[k].t);
        m.name=list[k].name; m.comments=list[k].comment;
        try{ m.setColorByIndex(list[k].red ? 1 : 3); }catch(ec){}
        n++;
      }
      return js({ok:true, n:n, msg:n ? n+" markers on the sequence "+seq.name+"." : "The markers are already on the sequence "+seq.name+"."});
    }catch(e){ return js({ok:false, msg:"Error: "+e.toString()}); }
  }
  return {info:info, version:version, importXml:importXml, lookPlace:lookPlace, addMarkers:addMarkers};
})();
