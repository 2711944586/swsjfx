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
  const image=$('airport-photo'),stage=image.parentElement,status=$('photo-status');
  const choices=document.querySelector('.photo-choices');
  const buttons=[...choices.querySelectorAll('button[data-airport]')];
  const open=$('open-photos'),charts=document.querySelector('.workbench-jump');
  let selected=buttons[0],request=0;

  function setStatus(text=''){
    status.textContent=text;status.hidden=!text;
  }

  async function select(button){
    const turn=++request,key=button.dataset.airport;
    const [name,date,alt,source,agency='NASA / ISS',code=key.toUpperCase()]=photos[key];
    buttons.forEach(node=>node.removeAttribute('data-pending'));
    if(button===selected&&image.naturalWidth){setStatus();return;}
    button.setAttribute('data-pending','');
    setStatus(`正在载入 ${code}…`);
    const preview=new Image();preview.src=`assets/${key}-aerial.jpg`;
    try{
      await preview.decode();
      if(turn!==request)return;
      image.src=preview.src;image.alt=alt;
      stage.dataset.photo=key;
      stage.classList.toggle('satellite',key.startsWith('den'));
      $('airport-code').textContent=code;
      $('airport-name').textContent=name;
      const credit=$('airport-credit');
      credit.href=source;credit.textContent=`${agency} · ${date}`;
      selected=button;
      buttons.forEach(node=>node.setAttribute('aria-pressed',String(node===selected)));
      setStatus();
    }catch{
      if(turn===request)setStatus(`${code} 照片未载入，可重试`);
    }finally{
      if(turn===request)button.removeAttribute('data-pending');
    }
  }

  image.addEventListener('error',()=>setStatus('照片未载入，可重新选择'));
  if(image.complete&&!image.naturalWidth)setStatus('照片未载入，可重新选择');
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
