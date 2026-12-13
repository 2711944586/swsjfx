(() => {
  'use strict';
  let library;
  function three(){
    if(window.THREE)return Promise.resolve(window.THREE);
    library??=new Promise((resolve,reject)=>{
      const s=document.createElement('script');s.src='assets/three.min.js';
      s.onload=()=>{s.remove();resolve(window.THREE);};
      s.onerror=()=>{s.remove();reject(new Error('Three.js unavailable'));};document.head.append(s);
    }).catch(error=>{library=null;throw error;});
    return library;
  }

  window.mountFlightSurface=async (host,chart,axes,current,prepare)=>{
    const T=await three();
    if(!current())return null;
    const renderer=new T.WebGLRenderer({antialias:true,alpha:false,preserveDrawingBuffer:true});
    renderer.setPixelRatio(Math.min(devicePixelRatio,2));
    const scene=new T.Scene();scene.background=new T.Color('#f8f6ef');
    const camera=new T.PerspectiveCamera(35,1,.1,100);
    const root=new T.Group();scene.add(root);
    const x=chart.x,y=chart.y,z=chart.z;
    const valid=z.flat().filter(v=>Number.isFinite(v));
    const min=chart.cmin??Math.min(...valid),max=chart.cmax??Math.max(...valid);
    const w=5,d=3.25,h=2.35;
    const delta=(v,lo,hi)=>hi===lo?0:(v-lo)/(hi-lo);
    const xn=v=>(delta(v,x[0],x.at(-1))-.5)*w;
    const yn=v=>(delta(v,y[0],y.at(-1))-.5)*d;
    const zn=v=>delta(v,min,max)*h;
    const color=v=>{
      const t=Math.min(1,Math.max(0,delta(v,min,max)));
      const scale=chart.colorscale;
      const i=Math.max(0,scale.findIndex(([a])=>a>=t)-1);
      return new T.Color(scale[i][1]).lerp(new T.Color(scale[i+1][1]),delta(t,scale[i][0],scale[i+1][0]));
    };
    const positions=[],colors=[],faces=[],lines=[];
    z.forEach((row,j)=>row.forEach((v,i)=>{
      const p=[xn(x[i]),zn(v),yn(y[j])];positions.push(...p);
      const c=color(v);colors.push(c.r,c.g,c.b);
      if(i+1<x.length&&Number.isFinite(v)&&Number.isFinite(row[i+1]))lines.push(...p,xn(x[i+1]),zn(row[i+1]),yn(y[j]));
      if(j+1<y.length&&Number.isFinite(v)&&Number.isFinite(z[j+1][i]))lines.push(...p,xn(x[i]),zn(z[j+1][i]),yn(y[j+1]));
      if(i+1<x.length&&j+1<y.length&&[v,row[i+1],z[j+1][i],z[j+1][i+1]].every(Number.isFinite)){
        const k=j*x.length+i;faces.push(k,k+x.length,k+1,k+1,k+x.length,k+x.length+1);
      }
    }));
    const geometry=new T.BufferGeometry();
    geometry.setAttribute('position',new T.Float32BufferAttribute(positions,3));
    geometry.setAttribute('color',new T.Float32BufferAttribute(colors,3));
    geometry.setIndex(faces);geometry.computeVertexNormals();
    const mesh=new T.Mesh(geometry,new T.MeshBasicMaterial({vertexColors:true,side:T.DoubleSide}));root.add(mesh);
    function segments(points,color,opacity){
      const g=new T.BufferGeometry();g.setAttribute('position',new T.Float32BufferAttribute(points,3));
      const m=new T.LineBasicMaterial({color,transparent:opacity<1,opacity});root.add(new T.LineSegments(g,m));
    }
    segments(lines,'#58524c',.24);
    const rules=[];
    for(let i=0;i<=6;i++){const a=w*(i/6-.5);rules.push(a,0,-d/2,a,0,d/2);}
    for(let i=0;i<=6;i++){const a=d*(i/6-.5);rules.push(-w/2,0,a,w/2,0,a);}
    segments(rules,'#bdbdb0',.75);
    segments([-w/2,0,-d/2,w/2,0,-d/2,-w/2,0,-d/2,-w/2,0,d/2,-w/2,0,-d/2,-w/2,h,-d/2],'#5b6969',1);
    const marker=new T.Mesh(new T.SphereGeometry(.065,12,9),new T.MeshBasicMaterial({color:'#30342e'}));
    marker.visible=false;root.add(marker);
    const canvas=renderer.domElement;
    canvas.tabIndex=0;canvas.setAttribute('role','img');canvas.setAttribute('aria-label',`${axes.zaxis.title} 三维曲面`);
    const label=document.createElement('div');label.className='surface-label';label.textContent=axes.zaxis.title;
    const readout=document.createElement('div');readout.className='surface-readout';
    const status=document.createElement('span');status.className='sr-only';status.setAttribute('role','status');
    prepare();host.replaceChildren(canvas,label,readout,status);
    const key=document.createElement('div');key.className='surface-key';
    const ramp=document.createElement('span');ramp.style.background=`linear-gradient(to right,${chart.colorscale.map(([t,c])=>`${c} ${100*t}%`).join(',')})`;
    key.append(`${min.toFixed(1)} `,ramp,` ${max.toFixed(1)}`);host.append(key);
    const theta0=.67,phi0=.58;let theta=theta0,phi=phi0,distance=10,pointer=null,locked=false,disposed=false;
    const cast=new T.Raycaster();
    const xTitle=axes.xaxis.title,yTitle=axes.yaxis.title;
    const help=()=>{readout.textContent=`横轴 ${xTitle}　·　纵深 ${yTitle}`;};
    function draw(){
      if(disposed)return;
      const radius=distance/Math.min(1,camera.aspect*.88);
      camera.position.set(radius*Math.sin(theta)*Math.cos(phi),radius*Math.sin(phi)+.65,radius*Math.cos(theta)*Math.cos(phi));
      camera.lookAt(0,.65,0);renderer.render(scene,camera);
    }
    function resize(){
      const width=Math.max(1,host.clientWidth),height=Math.max(1,host.clientHeight);
      camera.aspect=width/height;camera.updateProjectionMatrix();renderer.setSize(width,height,false);draw();
    }
    function inspect(event){
      const r=canvas.getBoundingClientRect();
      cast.setFromCamera({x:2*(event.clientX-r.left)/r.width-1,y:1-2*(event.clientY-r.top)/r.height},camera);
      const hit=cast.intersectObject(mesh)[0];
      if(!hit){marker.visible=false;help();draw();return false;}
      const closest=(a,v,f)=>a.reduce((best,n,i)=>Math.abs(f(n)-v)<Math.abs(f(a[best])-v)?i:best,0);
      const i=closest(x,hit.point.x,xn),j=closest(y,hit.point.z,yn);
      marker.position.set(xn(x[i]),zn(z[j][i])+.06,yn(y[j]));marker.visible=true;
      const yLabel=chart.meta?.yLabels?.[j]??y[j];
      readout.textContent=`${xTitle} ${x[i]} · ${yTitle} ${yLabel} · ${axes.zaxis.title} ${z[j][i].toFixed(2)}`;draw();return true;
    }
    canvas.onpointerdown=e=>{
      if(!e.isPrimary||e.button!==0)return;
      canvas.setPointerCapture(e.pointerId);pointer={id:e.pointerId,x:e.clientX,y:e.clientY,dragged:false};
    };
    canvas.onpointerup=e=>{
      if(e.pointerId!==pointer?.id)return;
      if(!pointer.dragged&&Math.hypot(e.clientX-pointer.x,e.clientY-pointer.y)<6){
        locked=inspect(e);readout.toggleAttribute('data-locked',locked);status.textContent=locked?readout.textContent:'';
      }
      pointer=null;
    };
    canvas.onpointercancel=canvas.onlostpointercapture=e=>{if(e.pointerId===pointer?.id)pointer=null;};
    canvas.onpointermove=e=>{
      if(!pointer){if(!locked&&e.pointerType!=='touch')inspect(e);return;}
      if(e.pointerId!==pointer.id)return;
      const dx=e.clientX-pointer.x,dy=e.clientY-pointer.y;
      if(!pointer.dragged&&Math.hypot(dx,dy)<6)return;
      theta-=dx*.009;phi=Math.max(.10,Math.min(1.35,phi+dy*.008));
      pointer={id:e.pointerId,x:e.clientX,y:e.clientY,dragged:true};
      if(!locked){marker.visible=false;help();}draw();
    };
    canvas.onpointerleave=()=>{if(!pointer&&!locked){marker.visible=false;help();draw();}};
    const reset=()=>{
      theta=theta0;phi=phi0;distance=10;locked=false;marker.visible=false;
      readout.removeAttribute('data-locked');status.textContent='';help();draw();
    };
    canvas.addEventListener('wheel',e=>{
      if(!e.ctrlKey)return;e.preventDefault();distance=Math.max(5,Math.min(19,distance+e.deltaY*.009));draw();
    },{passive:false});
    canvas.onkeydown=e=>{
      if(e.key==='ArrowLeft')theta+=.13;else if(e.key==='ArrowRight')theta-=.13;
      else if(e.key==='ArrowUp')phi=Math.min(1.35,phi+.10);else if(e.key==='ArrowDown')phi=Math.max(.1,phi-.10);
      else if(e.key==='+'||e.key==='=')distance=Math.max(5,distance-.65);
      else if(e.key==='-')distance=Math.min(19,distance+.65);else return;
      e.preventDefault();draw();
    };
    const observer=new ResizeObserver(resize);observer.observe(host);help();resize();
    return {reset,dispose(){
      disposed=true;observer.disconnect();root.traverse(o=>{o.geometry?.dispose();o.material?.dispose();});
      renderer.dispose();renderer.forceContextLoss();
      for(const node of [canvas,label,readout,key,status])node.remove();
    }};
  };
})();
