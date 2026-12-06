(() => {
  'use strict';
  const photos={
    ord:['芝加哥奥黑尔机场','2021','国际空间站俯拍芝加哥奥黑尔机场，跑道和航站区位于画面中央','https://www.nasa.gov/image-article/ohare-international-airport-chicago-illinois/'],
    dfw:['达拉斯－沃思堡机场','2006','国际空间站拍摄的达拉斯－沃思堡机场，可见平行跑道和周边道路','https://science.nasa.gov/earth/earth-observatory/dallas-fort-worth-international-airport-tx-6710/'],
    den:['丹佛国际机场','2011','Landsat 5 记录 2011 年丹佛国际机场与周边农田','https://science.nasa.gov/earth/denver-airport-growth-colorado/','USGS / Landsat 5','DEN'],
    den84:['丹佛国际机场建设前','1984','Landsat 5 记录 1984 年机场建设前的原址农田','https://science.nasa.gov/earth/denver-airport-growth-colorado/','USGS / Landsat 5','DEN · 1984'],
    bos:['波士顿洛根国际机场','2024','国际空间站拍摄的波士顿洛根国际机场，跑道沿马萨诸塞湾伸展','https://images.nasa.gov/details/iss072e311839'],
    lax:['洛杉矶国际机场','2026','洛杉矶国际机场位于照片上部，紧邻太平洋海岸','https://images.nasa.gov/details/iss074e0622240','NASA / Chris Williams'],
    sea:['西雅图－塔科马国际机场','2026','西雅图－塔科马国际机场位于画面左侧，三条平行跑道穿过城市中部','https://images.nasa.gov/details/iss074e0723701','NASA / Chris Williams'],
    atl:['亚特兰大哈茨菲尔德－杰克逊国际机场','2025','国际空间站拍摄的亚特兰大夜景，机场位于画面中部偏左','https://images.nasa.gov/details/iss073e0982081'],
  };
  const $=id=>document.getElementById(id);
  const motion=matchMedia('(prefers-reduced-motion: reduce)');
  const ease='cubic-bezier(.2,.75,.25,1)';
  const caption=key=>{
    const [name,date,alt,source,agency='NASA / ISS',code=key.toUpperCase()]=photos[key];
    return {name,alt,source,code,credit:`${agency} · ${date}`};
  };
  async function decodePhoto(key,plate=false){
    const image=new Image();
    image.dataset.photoLayer=key;
    image.fetchPriority=plate?'low':'high';
    image.src=`assets/${key}-${plate?'plate.webp':'aerial.jpg'}`;
    await image.decode();
    return image;
  }

  // The text enters with the decoded photo; attribution never lags behind the image.
  const captionMotion=new Map();
  function settleCaption(...nodes){
    if(motion.matches)return;
    for(const node of nodes){
      captionMotion.get(node)?.cancel();
      const animation=node.animate([{opacity:.55},{opacity:1}],{duration:420,easing:ease});
      captionMotion.set(node,animation);
      animation.onfinish=()=>{if(captionMotion.get(node)===animation)captionMotion.delete(node);};
    }
  }
  motion.addEventListener('change',()=>{
    if(!motion.matches)return;
    captionMotion.forEach(animation=>animation.cancel());captionMotion.clear();
  });

  function photoLayers(stage,current=null){
    const layers=new Map(current?[[current,null]]:[]);
    function retireBefore(image){
      for(const [older,animation] of layers){
        if(older===image)break;
        animation?.cancel();older.remove();layers.delete(older);
      }
    }
    motion.addEventListener('change',()=>{
      if(!motion.matches||!current)return;
      retireBefore(current);layers.get(current)?.cancel();layers.set(current,null);
    });
    return (image,duration,zoom=1)=>{
      if(current){
        if(current.id){image.id=current.id;current.removeAttribute('id');}
        current.setAttribute('aria-hidden','true');
      }
      stage.insertBefore(image,current?current.nextSibling:stage.firstChild);
      current=image;layers.set(image,null);
      if(motion.matches||!image.animate){retireBefore(image);return;}
      // Do not cancel a half-visible layer on rapid input. A fully opaque layer retires everything below it.
      const fade=image.animate([
        {opacity:0,transform:`scale(${zoom})`},{opacity:1,transform:'none'},
      ],{duration,easing:ease});
      layers.set(image,fade);
      fade.onfinish=()=>{if(layers.has(image)){retireBefore(image);layers.set(image,null);}};
    };
  }

  function carousel(stage){
    const first=stage.querySelector('img');
    const keys=Object.keys(photos),show=photoLayers(stage,first);
    const track=document.querySelector('.plate-track'),count=document.querySelector('.plate-count');
    const toggle=document.querySelector('.plate-toggle'),tag=document.querySelector('.visual-tag');
    const title=document.querySelector('.plate-title'),source=document.querySelector('.plate-source');
    const frame=stage.closest('.frame');
    const interval=2000,ticks=keys.map(()=>document.createElement('span'));
    track.append(...ticks);
    let cursor=1,pending,timer,deadline,remaining=interval,running=false;
    let paused=motion.matches,ready=first.complete;

    function markFrame(index){
      count.textContent=`${String(index+1).padStart(2,'0')} / ${String(keys.length).padStart(2,'0')}`;
      ticks.forEach((tick,i)=>{
        tick.toggleAttribute('data-past',i<index);
        tick.toggleAttribute('data-frame',i===index);
      });
    }
    function prepare(){
      const item=pending={key:keys[cursor],image:null,settled:false};
      decodePhoto(item.key,true).then(image=>{item.image=image;},()=>{}).then(()=>{
        item.settled=true;
        if(pending===item&&running&&remaining===0&&timer===undefined)advance();
      });
    }
    function dwell(){
      deadline=performance.now()+remaining;
      timer=setTimeout(()=>{timer=undefined;remaining=0;advance();},remaining);
    }
    function advance(){
      if(!running||!pending?.settled)return;
      if(pending.image&&pending.key!==stage.dataset.photo){
        const {key,image}=pending,{name,alt,source:href,credit,code}=caption(key);
        image.alt='';image.setAttribute('aria-hidden','true');
        show(image,660,1.016);
        stage.dataset.photo=key;stage.setAttribute('aria-label',alt);
        tag.textContent=code;title.firstElementChild.textContent=name;title.title=name;
        source.href=href;source.textContent=`${credit} ↗`;
        markFrame(cursor);
        settleCaption(tag,count,title.firstElementChild,source);
      }
      cursor=(cursor+1)%keys.length;remaining=interval;prepare();dwell();
    }
    function sync(){
      const next=ready&&!paused&&!document.hidden&&!frame.inert;
      if(next===running)return;
      running=next;track.toggleAttribute('data-running',running);
      if(!running){
        if(timer!==undefined){clearTimeout(timer);timer=undefined;remaining=Math.max(0,deadline-performance.now());}
        return;
      }
      if(!pending)prepare();
      dwell();
    }
    function setPaused(value){
      paused=value;
      const label=paused?'播放照片轮播':'暂停照片轮播';
      toggle.toggleAttribute('data-paused',paused);
      toggle.setAttribute('aria-label',label);toggle.title=label;
      sync();
    }
    markFrame(0);toggle.hidden=false;
    toggle.addEventListener('click',()=>setPaused(!paused));
    for(const link of [title,source])link.addEventListener('focus',()=>setPaused(true));
    document.addEventListener('visibilitychange',sync);
    new MutationObserver(sync).observe(frame,{attributes:true,attributeFilter:['inert']});
    motion.addEventListener('change',()=>{if(motion.matches)setPaused(true);});
    for(const event of ['load','error'])first.addEventListener(event,()=>{ready=true;sync();},{once:true});
    setPaused(paused);
  }

  const home=document.querySelector('.plate-images');
  if(home){carousel(home);return;}
  const first=$('airport-photo');
  if(!first)return;
  const stage=first.parentElement,status=$('photo-status'),showPhoto=photoLayers(stage,first);
  const choices=document.querySelector('.photo-choices');
  const buttons=[...choices.querySelectorAll('button[data-airport]')];
  const open=$('open-photos'),charts=document.querySelector('.workbench-jump');
  let selected=buttons[0],request=0,statusDelay;

  function setStatus(text='',delay=0){
    clearTimeout(statusDelay);
    if(delay){
      status.hidden=true;
      statusDelay=setTimeout(()=>setStatus(text),delay);
    }else{
      status.textContent=text;status.hidden=!text;
    }
  }

  async function select(button){
    const turn=++request,key=button.dataset.airport;
    const {name,alt,source,credit,code}=caption(key);
    buttons.forEach(node=>node.removeAttribute('data-pending'));
    if(button===selected&&$('airport-photo').naturalWidth){setStatus();return;}
    button.setAttribute('data-pending','');
    setStatus(`正在载入 ${code}…`,160);
    try{
      const preview=await decodePhoto(key);
      if(turn!==request)return;
      preview.alt=alt;showPhoto(preview,520);
      stage.dataset.photo=key;
      $('airport-code').textContent=code;
      $('airport-name').textContent=name;
      const attribution=$('airport-credit');
      attribution.href=source;attribution.textContent=credit;
      settleCaption($('airport-code'),$('airport-name'),attribution);
      selected=button;
      buttons.forEach(node=>node.setAttribute('aria-pressed',String(node===selected)));
      setStatus();
    }catch{
      if(turn===request)setStatus(`${code} 照片未载入，可重试`);
    }finally{
      if(turn===request)button.removeAttribute('data-pending');
    }
  }

  first.addEventListener('error',()=>{if(request===0)setStatus('照片未载入，可重新选择');});
  if(first.complete&&!first.naturalWidth)setStatus('照片未载入，可重新选择');
  for(const button of buttons){
    const [name,date]=photos[button.dataset.airport];
    button.title=`${name} · ${date}`;
    button.addEventListener('click',()=>select(button));
  }
  choices.addEventListener('keydown',event=>{
    const index=buttons.indexOf(event.target),key=event.key;
    if(index<0||!['ArrowLeft','ArrowRight','Home','End'].includes(key))return;
    event.preventDefault();
    const next=key==='Home'?0:key==='End'?buttons.length-1:(index+(key==='ArrowLeft'?-1:1)+buttons.length)%buttons.length;
    buttons[next].focus({preventScroll:true});
    select(buttons[next]);
  });

  function route(focus=false){
    const active=location.hash==='#photos';
    if(active)open.setAttribute('aria-current','page');else open.removeAttribute('aria-current');
    charts.href=active?(charts.dataset.chartRoute||'#report=5'):'#main';
    if(active&&focus)selected.focus({preventScroll:true});
  }
  window.addEventListener('hashchange',()=>route(true));
  route();
})();
