"use strict";
(() => {
  const $ = id => document.getElementById(id);
  const limit = 10 * 1024 * 1024;
  const stages = [["read","BMP Reading"],["skin","Skin Detection"],["morphology","Morphological Processing"],["bfs","Largest Connected Component (BFS)"],["histogram","Histogram Equalization"],["background","Background Removal"],["write","BMP Writing"],["total_algorithm","Total Algorithm Time"]];
  let input, preview, result, difference, busy = false;
  let panX = 0, panY = 0, gesture;
  const viewer = $("viewer");
  const fmt = v => !Number.isFinite(v) ? "Unavailable" : v === 0 ? "Below resolution" : v.toLocaleString(undefined,{maximumSignificantDigits:4});
  function theme(dark) {
    document.documentElement.dataset.theme = dark ? "dark" : "light";
    $("theme").setAttribute("aria-pressed",String(dark));
  }
  theme(localStorage.getItem("gestura-theme") === "dark");
  $("theme").onclick = () => {
    theme(document.documentElement.dataset.theme !== "dark");
    localStorage.setItem("gestura-theme",document.documentElement.dataset.theme);
  };
  function message(text,style="") { $("status").textContent=text; $("status").className=style; }
  function lock(value) {
    busy=value;
    for(const id of ["browse","sample","remove","file"]) $(id).disabled=value;
    $("run").disabled=value || !input;
  }
  function showPanel(key,url) {
    const img=$(key+"-img");
    if(url) img.src=url; else img.removeAttribute("src");
    img.hidden=!url;
    $(key+"-open").disabled=!url;
    $(key+"-open").querySelector("span").hidden=!!url;
    $(key+"-dim").textContent=url ? $("original-img").naturalWidth+" × "+$("original-img").naturalHeight : "—";
  }
  for(const key of ["original","python","cpp"]) $(key+"-open").onclick=()=>{
    $("large").src=$(key+"-img").src;
    $("large").alt=$(key+"-img").alt;
    $("lightbox").showModal();
  };
  $("close").onclick=()=>$("lightbox").close();
  function dashboard() {
    const timings = name => result?.[name]?.timings ?? {};
    const display = v => result ? fmt(v) : "—";
    $("rows").replaceChildren();
    for(const [key,title] of stages){
      const row=$("rows").insertRow(), th=document.createElement("th");
      th.scope="row"; th.textContent=title; row.append(th);
      for(const name of ["python","cpp"]) row.insertCell().textContent=display(timings(name)[key+"_ms"]);
    }
    $("metrics").replaceChildren();
    for(const [key,title,caption] of [["total_algorithm_ms","Algorithm time","Image processing stages only."],["wall_ms","Process wall time","Includes startup, BMP I/O and process exit."],["speedup","Algorithm speedup","Python algorithm time ÷ C++ algorithm time."]]){
      const panel=document.createElement("div");panel.className="metric";
      const heading=document.createElement("h3");heading.textContent=title;panel.append(heading);
      if(key==="speedup"){
        const value=document.createElement("strong");
        value.textContent=result && Number.isFinite(result.speedup) ? fmt(result.speedup)+"×" : result ? "Unavailable" : "—";
        panel.append(value);
      } else {
        const max=Math.max(timings("python")[key]||0,timings("cpp")[key]||0);
        for(const [name,label,cls] of [["python","Python","py"],["cpp","C++","cpp"]]){
          const v=timings(name)[key], line=document.createElement("div");
          line.className=cls;line.textContent=label;
          const value=document.createElement("strong");value.textContent=display(v)+(v>0?" ms":"");
          const bar=document.createElement("div");bar.className="track";
          const fill=document.createElement("b");fill.style.width=(max && v ? v/max*100 : 0)+"%";
          bar.append(fill);line.append(value,bar);panel.append(line);
        }
      }
      const note=document.createElement("small");note.textContent=caption;panel.append(note);$("metrics").append(panel);
    }
  }
  function clearResults(){
    result=difference=null;
    for(const name of ["python","cpp"]){showPanel(name,null);$(name+"-download").hidden=true;}
    $("verify").className="";$("verify").textContent="Verification awaits a completed comparison.";
    $("inspect").hidden=true;dashboard();
  }
  function remove(){
    clearResults();input=null;
    if(preview) URL.revokeObjectURL(preview);
    preview=null;showPanel("original",null);$("thumb").hidden=true;$("remove").hidden=true;
    $("filename").textContent="Drop your image here";$("details").textContent="BMP, JPG or PNG · Under 10 MiB after conversion";
    $("browse").textContent="Browse files";message("");lock(false);
  }
  function canvas(w,h){const c=document.createElement("canvas");c.width=w;c.height=h;return c;}
  function encode(img){
    const W=img.naturalWidth,H=img.naturalHeight, stride=w=>Math.ceil(3*w/4)*4;
    let scale=Math.min(1,Math.sqrt((limit-55)/(3*W*H)));
    let w,h;
    do{
      w=Math.max(1,Math.floor(W*scale));h=Math.max(1,Math.floor(H*scale));scale*=.995;
    }while(54+stride(w)*h>=limit);
    const ctx=canvas(w,h).getContext("2d");ctx.fillStyle="#fff";ctx.fillRect(0,0,w,h);ctx.drawImage(img,0,0,w,h);
    const rgba=ctx.getImageData(0,0,w,h).data, bytes=new Uint8Array(54+stride(w)*h), header=new DataView(bytes.buffer);
    bytes.set([66,77]);for(const [offset,val] of [[2,bytes.length],[10,54],[14,40],[18,w],[22,h],[34,bytes.length-54]])header.setUint32(offset,val,true);
    header.setUint16(26,1,true);header.setUint16(28,24,true);
    for(let y=0;y<h;y++){let dst=54+(h-1-y)*stride(w);for(let x=0;x<w;x++){const i=4*(y*w+x);bytes[dst++]=rgba[i+2];bytes[dst++]=rgba[i+1];bytes[dst++]=rgba[i];}}
    return new Blob([bytes],{type:"image/bmp"});
  }
  async function select(file){
    if(busy)return;remove();lock(true);message("Preparing input…","busy");
    let source;
    try{
      if(!file){const r=await fetch("/sample.bmp");if(!r.ok)throw Error("Sample unavailable.");file=new File([await r.blob()],"sample-hand.bmp",{type:"image/bmp"});}
      const sig=new Uint8Array(await file.slice(0,4).arrayBuffer());
      const bmp=sig[0]===66 && sig[1]===77;
      if(!bmp && !(sig[0]===255&&sig[1]===216) && !(sig[0]===137&&sig[1]===80&&sig[2]===78&&sig[3]===71))throw Error("Choose a BMP, JPG or PNG image.");
      if(bmp && file.size>=limit)throw Error("BMP files must be under 10 MiB. Choose a smaller BMP.");
      source=URL.createObjectURL(file);const img=new Image();img.src=source;await img.decode();
      input=bmp?file:encode(img);preview=URL.createObjectURL(input);
      showPanel("original",preview);const original=$("original-img");await original.decode();
      const dimensions=original.naturalWidth+" × "+original.naturalHeight;
      $("original-dim").textContent=dimensions;$("thumb").src=preview;$("thumb").hidden=false;
      $("filename").textContent=file.name;$("details").textContent=(file.size/1024).toFixed(1)+" KiB · "+dimensions+" px";
      $("browse").textContent="Change";$("remove").hidden=false;
      const resized=img.naturalWidth!==original.naturalWidth||img.naturalHeight!==original.naturalHeight;
      message(resized?"Downscaled to "+dimensions+" to fit the upload limit.":bmp?"Input ready.":"Converted to 24-bit BMP. Input ready.");
    }catch(e){remove();message(e.message,"error");}finally{if(source)URL.revokeObjectURL(source);lock(false);}
  }
  $("sample").onclick=()=>select(null);$("browse").onclick=()=>$("file").click();$("remove").onclick=remove;
  $("file").onchange=e=>{const file=e.target.files[0];e.target.value="";if(file)select(file);};
  const drop=$("drop");drop.ondragover=e=>{e.preventDefault();drop.classList.add("dragging");};
  drop.ondragleave=()=>drop.classList.remove("dragging");
  drop.ondrop=e=>{e.preventDefault();drop.classList.remove("dragging");if(e.dataTransfer.files.length)select(e.dataTransfer.files[0]);};
  $("run").onclick=async()=>{
    if(!input||busy)return;lock(true);clearResults();message("Benchmarking Python and C++17 · three runs each…","busy");
    try{
      const response=await fetch("/process",{method:"POST",headers:{"Content-Type":"application/octet-stream"},body:input});
      const data=await response.json();if(!response.ok)throw Error(data.error||"Benchmark failed.");
      for(const key of ["python","cpp"]){
        showPanel(key,data[key].output_url);await $(key+"-img").decode();
        $(key+"-download").href=data[key].output_url;$(key+"-download").hidden=false;
      }
      result=data;dashboard();$("verify").className=data.outputs_identical?"match":"mismatch";
      $("verify").textContent=(data.outputs_identical?"Pixel-perfect match":"Output mismatch detected")+" · Flask compared the complete BMP files byte for byte, including headers and padding.";
      $("inspect").hidden=false;$("mode").value="python";reset();message("Comparison complete.");
    }catch(e){clearResults();message(e.message,"error");}finally{lock(false);}
  };
  function diffImage(){
    if(difference)return difference;
    const py=$("python-img"),cpp=$("cpp-img"), w=py.naturalWidth,h=py.naturalHeight;
    const ctx=canvas(w,h).getContext("2d",{willReadFrequently:true});
    ctx.drawImage(py,0,0);const a=ctx.getImageData(0,0,w,h);
    ctx.drawImage(cpp,0,0);const b=ctx.getImageData(0,0,w,h).data;
    for(let i=0;i<b.length;i+=4){const d=a.data[i]!==b[i]||a.data[i+1]!==b[i+1]||a.data[i+2]!==b[i+2];a.data[i]=d?255:30;a.data[i+1]=d?64:32;a.data[i+2]=d?130:45;}
    ctx.putImageData(a,0,0);difference=ctx.canvas;return difference;
  }
  function draw(){
    if(!result || $("inspect").hidden)return;
    const w=viewer.clientWidth,h=viewer.clientHeight,dpr=window.devicePixelRatio||1;
    viewer.width=Math.round(w*dpr);viewer.height=Math.round(h*dpr);
    const ctx=viewer.getContext("2d");ctx.scale(dpr,dpr);ctx.imageSmoothingEnabled=false;
    const img=$("original-img"),scale=Math.min(w/img.naturalWidth,h/img.naturalHeight)*Number($("zoom").value);
    const iw=img.naturalWidth*scale,ih=img.naturalHeight*scale;
    panX=Math.max(-iw/2,Math.min(iw/2,panX));panY=Math.max(-ih/2,Math.min(ih/2,panY));
    const x=(w-iw)/2+panX,y=(h-ih)/2+panY,mode=$("mode").value,split=w*Number($("split").value)/100;
    $("split-label").hidden=mode==="diff";
    $("hint").textContent=mode==="diff"?"Pink pixels differ. Dark pixels match. Drag or use arrow keys to pan.":"Drag the divider to compare. Drag the image or use arrow keys to pan.";
    ctx.drawImage(mode==="diff"?diffImage():img,x,y,iw,ih);
    if(mode==="diff")return;
    ctx.save();ctx.beginPath();ctx.rect(split,0,w-split,h);ctx.clip();ctx.drawImage($(mode+"-img"),x,y,iw,ih);ctx.restore();
    ctx.fillStyle="#5144e5";ctx.fillRect(split-1,0,3,h);ctx.fillRect(split-16,h/2-12,32,24);
    ctx.fillStyle="white";ctx.textAlign="center";ctx.font="bold 14px sans-serif";ctx.fillText("↔",split,h/2+5);
  }
  function reset(){panX=panY=0;$("zoom").value=1;$("split").value=50;draw();}
  for(const id of ["zoom","split","mode"])$(id).oninput=draw;
  $("reset").onclick=reset;new ResizeObserver(draw).observe(viewer);
  viewer.onpointerdown=e=>{const rect=viewer.getBoundingClientRect();gesture={id:e.pointerId,x:e.clientX,y:e.clientY,split:$("mode").value!=="diff"&&Math.abs(e.clientX-rect.left-rect.width*$("split").value/100)<22};viewer.setPointerCapture(e.pointerId);};
  viewer.onpointermove=e=>{if(gesture?.id!==e.pointerId)return;
    if(gesture.split){const r=viewer.getBoundingClientRect();$("split").value=100*(e.clientX-r.left)/r.width;}
    else{panX+=e.clientX-gesture.x;panY+=e.clientY-gesture.y;}
    gesture.x=e.clientX;gesture.y=e.clientY;draw();};
  viewer.onlostpointercapture=()=>{gesture=null;};
  viewer.onkeydown=e=>{const dir={ArrowLeft:[-16,0],ArrowRight:[16,0],ArrowUp:[0,-16],ArrowDown:[0,16]}[e.key];if(dir){e.preventDefault();panX+=dir[0];panY+=dir[1];draw();}};
  remove();
})();
