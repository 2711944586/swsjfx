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

  function photoLayers(stage,current=null){
    let outgoing,fade;
    motion.addEventListener('change',()=>{if(motion.matches)fade?.finish();});
    return (image,duration,zoom=1)=>{
      fade?.cancel();outgoing?.remove();
      outgoing=current;
      if(outgoing){
        if(outgoing.id){image.id=outgoing.id;outgoing.removeAttribute('id');}
        outgoing.setAttribute('aria-hidden','true');
      }
      stage.insertBefore(image,outgoing?outgoing.nextSibling:stage.firstChild);
      current=image;
      if(motion.matches||!image.animate){outgoing?.remove();outgoing=fade=null;return;}
      // Keep the previous photograph opaque under the incoming layer.
      const animation=fade=image.animate([
        {opacity:0,transform:`scale(${zoom})`},{opacity:1,transform:'none'},
      ],{duration,easing:ease});
      animation.finished.then(()=>{
        if(fade===animation){outgoing?.remove();outgoing=fade=null;}
      },()=>{});
    };
  }

  function carousel(stage){
    const first=stage.querySelector('img');
    const keys=Object.keys(photos),show=photoLayers(stage,first);
    const track=document.querySelector('.plate-track'),count=document.querySelector('.plate-count');
    const toggle=document.querySelector('.plate-toggle'),tag=document.querySelector('.visual-tag');
    const title=document.querySelector('.plate-title'),source=document.querySelector('.plate-source');
    const frame=stage.closest('.frame');
    let cursor=1,pending,timer,paused=motion.matches,ready=first.complete;

    function markFrame(running){
      const index=keys.indexOf(stage.dataset.photo);
      count.textContent=`${String(index+1).padStart(2,'0')} / ${String(keys.length).padStart(2,'0')}`;
      track.toggleAttribute('data-running',running);
      track.replaceChildren(...keys.map((_,i)=>{
        const tick=document.createElement('span');
        tick.toggleAttribute('data-past',i<index);
        tick.toggleAttribute('data-frame',i===index);
        return tick;
      }));
    }

    function prepare(){
      const item={key:keys[cursor],image:null,failed:false};
      decodePhoto(item.key,true).then(image=>{item.image=image;},()=>{item.failed=true;});
      return item;
    }
    function advance(){
      if(!pending.image&&!pending.failed)return;
      if(pending.image&&pending.key!==stage.dataset.photo){
        const {key,image}=pending,{name,alt,source:href,credit,code}=caption(key);
        image.alt='';image.setAttribute('aria-hidden','true');
        show(image,640,1.024);
        stage.dataset.photo=key;stage.setAttribute('aria-label',alt);
        tag.textContent=code;title.firstElementChild.textContent=name;title.title=name;
        source.href=href;source.textContent=`${credit} ↗`;
        markFrame(true);
        if(!motion.matches)title.firstElementChild.animate([{opacity:.76},{opacity:1}],{duration:280,easing:ease});
      }
      cursor=(cursor+1)%keys.length;pending=prepare();
    }
    function sync(){
      clearInterval(timer);
      const running=ready&&!paused&&!document.hidden&&!frame.inert;
      markFrame(running);
      if(!running)return;
      pending??=prepare();
      timer=setInterval(advance,2000);
    }
    function setPaused(value){
      paused=value;
      const label=paused?'播放照片轮播':'暂停照片轮播';
      toggle.toggleAttribute('data-paused',paused);
      toggle.setAttribute('aria-label',label);toggle.title=label;
      sync();
    }
    toggle.hidden=false;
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
  let selected=buttons[0],request=0;

  function setStatus(text=''){
    status.textContent=text;status.hidden=!text;
  }

  async function select(button){
    const turn=++request,key=button.dataset.airport;
    const {name,alt,source,credit,code}=caption(key);
    buttons.forEach(node=>node.removeAttribute('data-pending'));
    if(button===selected&&$('airport-photo').naturalWidth){setStatus();return;}
    button.setAttribute('data-pending','');
    setStatus(`正在载入 ${code}…`);
    try{
      const preview=await decodePhoto(key);
      if(turn!==request)return;
      preview.alt=alt;showPhoto(preview,440);
      stage.dataset.photo=key;
      $('airport-code').textContent=code;
      $('airport-name').textContent=name;
      const attribution=$('airport-credit');
      attribution.href=source;attribution.textContent=credit;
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
