(() => {
  'use strict';
  const {charts,reports,figureRefs,snapshot,records,months,arr15,kinds}=window.FLIGHT_EDITION;
  const labels=['数据采集','预处理','统计分析','数据挖掘','期末研究'];
  const catalog=new Map(charts.map(c=>[c.id,c]));
  const searchText=value=>value.normalize('NFKC').toLowerCase().trim();
  const chartText=new Map(charts.map(c=>[c.id,searchText([c.id,c.title,...c.kinds].join(' '))]));
  const volumeOrders=new Map(Object.entries(reports).map(([n,r])=>[Number(n),r.chapters.flatMap(ch=>ch.ids)]));
  const specs=new Map(), requests=new Map();
  const $=id=>document.getElementById(id);
  const set=(id,value)=>{$(id).textContent=value;};
  const match=()=>new URLSearchParams(location.hash.slice(1));
  // #report links for volumes 1–4 remain publication bookmarks; #atlas is the interactive counterpart.
  const chartRoute=(n,key)=>`#${n===5?'report':'atlas'}=${n}${key?`&chart=${key}`:''}`;
  const btn=(text,action)=>{const b=document.createElement('button');b.type='button';b.textContent=text;b.onclick=action;return b;};
  const diagnostic=key=>key==='P05'||key==='P36';
  const useSeries=t=>t.name&&t.showlegend!==false&&Array.isArray(t.x)&&Array.isArray(t.y);
  const numberFormat=new Intl.NumberFormat('zh-CN',{maximumFractionDigits:4});
  const format=v=>typeof v==='number'?numberFormat.format(v):String(v??'');
  const option=(value,text)=>new Option(text,value);
  const landscapeQuery='(max-height: 460px) and (orientation: landscape) and (pointer: coarse)';
  const shortLandscape=matchMedia(landscapeQuery);
  const compactDirectory=matchMedia(`(max-width: 740px), ${landscapeQuery}`);
  const chapterChoices=new Map();
  const plotHeights=new WeakMap(),returnWidths=new WeakMap();
  let comparePane='current',pinnedSpec=null,compareInitial=null;
  const onPinned=()=>compactDirectory.matches&&Boolean(pinned)&&comparePane==='pinned';
  const workbenchJump=document.querySelector('.workbench-jump');
  const cfg={displaylogo:false,responsive:false,scrollZoom:false,modeBarButtonsToRemove:['autoScale2d','toggleSpikelines']};
  const plotConfig=node=>({...cfg,displayModeBar:node.clientWidth<560?false:'hover'});
  let report=5,id='',spec=null,view='plot',shown=[],page=0,table=[],renderToken=0,scene=null,pinned=null,compareScene=null,compareTurn=0;

  const motion=matchMedia('(prefers-reduced-motion: reduce)');
  const engines=new Map(), renderedWith=new WeakMap();
  const simpleTypes=new Set(['scatter','bar','pie']);
  let engineQueue=Promise.resolve(),surfaceLoader;
  function asset(src){
    return new Promise((resolve,reject)=>{
      const script=document.createElement('script');script.src=`assets/${src}`;
      script.onload=()=>{script.remove();resolve();};
      script.onerror=()=>{script.remove();reject(new Error('绘图组件未载入'));};
      document.head.append(script);
    });
  }
  function engine(name){
    if(!engines.has(name)){
      // Both distributions export the same global. Capture each API once, in order.
      const task=engineQueue.then(async()=>{await asset(name);return window.Plotly;});
      engines.set(name,task);
      engineQueue=task.catch(()=>{engines.delete(name);});
    }
    return engines.get(name);
  }
  const simpleEngine='plotly-basic.min.js';
  function engineFor(data){
    return engine(data.every(t=>simpleTypes.has(t.type))?simpleEngine:'plotly.min.js');
  }
  async function mountSurface(node,data,layout,current,prepare){
    surfaceLoader??=asset('surface.js?v=11').catch(error=>{surfaceLoader=null;throw error;});
    await surfaceLoader;
    return window.mountFlightSurface(node,data,layout,current,prepare);
  }
  function purge(node){
    renderedWith.get(node)?.purge(node);renderedWith.delete(node);
  }
  // Plotly can finish some layout work asynchronously. Serialize writes to each live node.
  const plotPaints=new WeakMap();
  function paint(node,action){
    const task=(plotPaints.get(node)??Promise.resolve()).catch(()=>{}).then(action);
    plotPaints.set(node,task);return task;
  }
  const settledMotion=new Map();
  function enter(node,section=false){
    if(motion.matches)return;
    settledMotion.get(node)?.cancel();
    // Keep chart axes still and readable; only navigational panels move slightly.
    const frames=section?[{opacity:.83,transform:'translateY(4px)'},{opacity:1,transform:'none'}]:[{opacity:.94},{opacity:1}];
    const animation=node.animate(frames,{duration:section?245:190,easing:'cubic-bezier(.22,1,.36,1)'});
    settledMotion.set(node,animation);
    const clear=()=>{if(settledMotion.get(node)===animation)settledMotion.delete(node);};
    animation.onfinish=animation.oncancel=clear;
  }
  motion.addEventListener('change',()=>{
    if(!motion.matches)return;
    settledMotion.forEach(animation=>animation.cancel());settledMotion.clear();
  });

  window.registerChart=(key,value)=>{if(catalog.has(key))specs.set(key,value);};

  function load(key,background=false){
    if(specs.has(key))return Promise.resolve(specs.get(key));
    if(requests.has(key))return requests.get(key);
    const promise=new Promise((res,rej)=>{
      const script=document.createElement('script');script.src=`charts/${key}.js`;
      script.fetchPriority=background?'low':'high';
      script.onload=()=>{script.remove();specs.has(key)?res(specs.get(key)):rej(new Error('图表未登记'));};
      script.onerror=()=>{script.remove();rej(new Error('图表文件未载入'));};
      document.head.append(script);
    }).finally(()=>requests.delete(key));
    requests.set(key,promise);return promise;
  }

  let prefetchTimer, idlePrefetch;
  function cancelPrefetch(){
    clearTimeout(prefetchTimer);
    if(idlePrefetch!==undefined)window.cancelIdleCallback?.(idlePrefetch);
    idlePrefetch=undefined;
  }
  function prefetchNext(){
    cancelPrefetch();
    const network=navigator.connection,order=volumeOrders.get(report),active=id;
    const key=order[order.indexOf(id)+1];
    if(isFiltering()||document.hidden||view==='data'||!key||specs.has(key)||network?.saveData||['slow-2g','2g'].includes(network?.effectiveType))return;
    const warm=()=>{
      idlePrefetch=undefined;
      if(id===active&&view!=='data'&&!document.hidden&&location.hash!=='#photos'&&!isFiltering())load(key,true).catch(()=>{});
    };
    prefetchTimer=setTimeout(()=>{
      if(window.requestIdleCallback)idlePrefetch=window.requestIdleCallback(warm,{timeout:1600});else warm();
    },550);
  }

  function jumpToFigure(key){
    show(key);
    $('figure-title').focus({preventScroll:true});
    $('figure-title').scrollIntoView({block:'start'});
  }

  function readChapter(index){
    const ch=reports[report].chapters[index];
    if(!ch)return;
    document.querySelectorAll('#reader-nav button').forEach((b,i)=>{
      if(i===index)b.setAttribute('aria-current','true');else b.removeAttribute('aria-current');
    });
    set('reader-current',ch.title);
    $('chapter-reader').querySelector('summary').setAttribute('aria-label',`读本章：${ch.title}`);
    set('reader-heading',ch.heading);
    const paragraph=text=>{
      const p=document.createElement('p');p.textContent=text;return p;
    };
    $('reader-prose').replaceChildren(...ch.paragraphs.map(paragraph));
    $('reader-synthesis').hidden=!ch.synthesis;
    set('synthesis-heading',ch.synthesis?.heading||'');
    $('synthesis-prose').replaceChildren(...(ch.synthesis?.paragraphs||[]).map(paragraph));
    const anchor=$('reader-anchor'), key=ch.anchor;
    anchor.hidden=!key;
    if(key){
      anchor.href=chartRoute(report,key);
      anchor.textContent=`${key} · ${catalog.get(key).title}`;
      anchor.onclick=event=>{
        if(event.ctrlKey||event.metaKey||event.shiftKey||event.altKey)return;
        event.preventDefault();jumpToFigure(key);
      };
    }
    $('reader-other').hidden=!ch.ids.length;
    $('reader-figures').replaceChildren(option('','选择图表…'),...ch.ids.map(k=>option(k,`${k} · ${catalog.get(k).title}`)));
  }

  $('reader-figures').onchange=event=>{if(event.target.value)jumpToFigure(event.target.value);};

  function selectReport(n,preferred='',update=true){
    if(!reports[n])n=5;
    if(report!==n)chapterChoices.clear();
    report=n;
    $('query').value='';
    const available=volumeOrders.get(n);
    const key=available.includes(preferred)?preferred:available[0];
    const kinds=[...new Set(available.flatMap(k=>catalog.get(k).kinds))].sort((a,b)=>a.localeCompare(b,'zh-CN'));
    $('kind').replaceChildren(option('','全部图种'),...kinds.map(k=>option(k,k)));
    setKindFilter(false);
    const volumeNav=$('reports');
    volumeNav.style.setProperty('--volume-index',n-1);
    if(!volumeNav.hasAttribute('data-placed'))requestAnimationFrame(()=>volumeNav.setAttribute('data-placed',''));
    volumeNav.querySelectorAll('button').forEach((b,i)=>{
      if(i+1===n)b.setAttribute('aria-current','true');else b.removeAttribute('aria-current');
    });
    set('module-tag',`第 ${String(n).padStart(2,'0')} 册`);
    const pdf=window.REPORT_FILES?.[n],link=$('report-pdf');
    const word=$('report-word');word.hidden=!pdf?.word;
    if(pdf?.word)word.href=pdf.word;else word.removeAttribute('href');
    const gallery=$('report-gallery');gallery.hidden=!window.courseReportURL;gallery.textContent='报告图册';gallery.href=`course-reports.html#report-0${n}`;
    link.hidden=!pdf;
    if(pdf){link.href=pdf.path;link.textContent='报告 PDF';link.setAttribute('aria-label',`阅读报告 PDF，共 ${pdf.pages} 页`);}
    else{link.removeAttribute('href');link.textContent='';}
    set('report-title',reports[n].title);set('report-subtitle',reports[n].subtitle);set('report-abstract',reports[n].summary||'');
    $('reader-nav').replaceChildren(...reports[n].chapters.map((ch,i)=>{
      const b=btn('',()=>readChapter(i));
      const number=document.createElement('span');number.textContent=String(i+1).padStart(2,'0');
      const label=document.createElement('span');label.textContent=ch.title;b.append(number,label);return b;
    }));
    renderList(key);
    show(key,update);
  }

  function chartLabel(key){
    const code=document.createElement('span'),title=document.createElement('span');
    code.textContent=key;title.textContent=catalog.get(key).title;
    return [code,title];
  }

  function renderList(activeKey=id){
    const terms=searchText($('query').value).split(/\s+/),kind=$('kind').value;
    const filtering=isFiltering(),list=$('chart-list');
    if(filtering)cancelPrefetch();
    setChapterIndex(false);
    shown=[];const frag=document.createDocumentFragment(),indexList=document.createDocumentFragment();
    for(const [index,ch] of reports[report].chapters.entries()){
      const selected=ch.ids.filter(k=>{
        const c=catalog.get(k);
        return (!kind||c.kinds.includes(kind))&&terms.every(term=>chartText.get(k).includes(term));
      });
      if(!selected.length)continue;
      const group=document.createElement('details');group.className='chapter-group';group.dataset.index=index;
      const current=selected.includes(activeKey);
      group.toggleAttribute('data-current',current);group.open=filtering||(chapterChoices.get(index)??current);
      const heading=document.createElement('summary');heading.className='chapter-label';
      const number=document.createElement('span');number.className='chapter-number';number.setAttribute('aria-hidden','true');number.textContent=String(index+1).padStart(2,'0');
      const label=document.createElement('span');label.textContent=ch.title;
      const chevron=document.createElement('span');chevron.className='disclosure-chevron';chevron.setAttribute('aria-hidden','true');
      const total=document.createElement('span');total.className='sr-only';total.textContent=selected.length;
      total.setAttribute('aria-label',`${selected.length} 幅`);
      heading.append(number,label,total,chevron);
      heading.onclick=()=>{if(!filtering)chapterChoices.set(index,!group.open);};
      const jump=btn('',()=>jumpToChapter(group));
      jump.dataset.index=String(index);
      const arrow=document.createElementNS('http://www.w3.org/2000/svg','svg');
      arrow.setAttribute('viewBox','0 0 24 24');arrow.setAttribute('aria-hidden','true');
      const path=document.createElementNS(arrow.namespaceURI,'path');path.setAttribute('d','M4 12h15m-6-6 6 6-6 6');arrow.append(path);
      jump.append(number.cloneNode(true),label.cloneNode(true),arrow);
      if(current)jump.setAttribute('aria-current','location');
      indexList.append(jump);
      const links=document.createElement('div');links.className='chapter-charts';
      links.inert=!group.open;
      group.addEventListener('toggle',()=>{links.inert=!group.open;});
      for(const key of selected){
        const b=btn('',()=>{
          if(compactDirectory.matches){setDirectory(false);jumpToFigure(key);}
          else show(key);
        });b.className='chart-link';b.dataset.id=key;
        if(key===activeKey)b.setAttribute('aria-current','true');
        b.append(...chartLabel(key));links.append(b);shown.push(key);
      }
      group.append(heading,links);frag.append(group);
    }
    if(!shown.length){
      const empty=document.createElement('div');empty.className='directory-empty';
      const text=document.createElement('p');text.textContent='无匹配图表';
      const clear=btn('清除筛选',()=>{
        $('query').value='';$('kind').value='';setKindFilter(false);renderList();$('query').focus();
      });
      empty.append(text,clear);frag.append(empty);
    }
    $('chapter-index-toggle').hidden=indexList.childElementCount<2;
    $('chapter-index').replaceChildren(indexList);
    list.replaceChildren(frag);list.scrollTop=0;
    $('kind-toggle').toggleAttribute('data-filtered',Boolean(kind));
    $('count').classList.toggle('sr-only',!filtering);
    set('count',`${shown.length} 幅`);directoryPosition(activeKey);arrows();revealActiveChart();
  }

  function setChapterIndex(open){
    const toggle=$('chapter-index-toggle');
    if((toggle.getAttribute('aria-expanded')==='true')===open)return;
    const list=$('chart-list'),index=$('chapter-index');
    toggle.setAttribute('aria-expanded',String(open));
    list.hidden=open;index.hidden=!open;
    if(open){
      enter(index,true);
      (index.querySelector('[aria-current]')||index.firstElementChild)?.focus();
    }
  }
  $('chapter-index-toggle').onclick=()=>setChapterIndex($('chapter-index').hidden);

  function jumpToChapter(group){
    setChapterIndex(false);setChapterImmediately(group,true);
    chapterChoices.set(Number(group.dataset.index),true);
    const list=$('chart-list'),heading=group.querySelector('summary');
    list.scrollTop+=group.getBoundingClientRect().top-list.getBoundingClientRect().top;
    heading.focus({preventScroll:true});
  }

  function revealActiveChart(smooth=false){
    const list=$('chart-list'),active=list.querySelector('.chart-link[aria-current=true]');
    const group=active?.closest('details');
    if(!group?.open||!list.clientHeight)return;
    const bounds=list.getBoundingClientRect(),row=active.getBoundingClientRect();
    const heading=group.querySelector('summary').getBoundingClientRect();
    const top=Math.max(bounds.top+heading.height,heading.bottom)+4;
    const bottom=Math.min(bounds.bottom,innerHeight)-8;
    const delta=row.bottom>bottom?row.bottom-bottom:row.top<top&&heading.top<=bounds.top?row.top-top:0;
    if(delta)list.scrollBy({top:delta,behavior:smooth&&!motion.matches&&Math.abs(delta)<list.clientHeight?'smooth':'instant'});
  }

  function setChapterImmediately(group,open){
    if(group.open===open)return;
    group.dataset.locating='';group.open=open;group.querySelector('.chapter-charts').inert=!open;
    requestAnimationFrame(()=>group.removeAttribute('data-locating'));
  }

  function selectDirectoryChart(key){
    const list=$('chart-list'),previous=list.querySelector('[data-current]');
    const active=list.querySelector(`[data-id="${key}"]`),group=active?.closest('.chapter-group');
    list.querySelector('.chart-link[aria-current=true]')?.removeAttribute('aria-current');
    if(previous&&previous!==group){
      previous.removeAttribute('data-current');
      if(!$('query').value.trim()&&!$('kind').value&&!chapterChoices.get(Number(previous.dataset.index)))setChapterImmediately(previous,false);
    }
    if(group){group.setAttribute('data-current','');setChapterImmediately(group,true);active.setAttribute('aria-current','true');}
    $('chapter-index').querySelector('[aria-current]')?.removeAttribute('aria-current');
    if(group)$('chapter-index').querySelector(`[data-index="${group.dataset.index}"]`)?.setAttribute('aria-current','location');
    set('directory-current',key);directoryPosition(key);revealActiveChart();
    const chapter=reports[report].chapters.find(ch=>ch.ids.includes(key));
    set('directory-volume',labels[report-1]);set('directory-trail',chapter?.title??'');
    $('directory-toggle').setAttribute('aria-label',`图表目录：${labels[report-1]}，${chapter?.title??''}，${key}`);
  }

  $('directory-position').onclick=()=>{
    setChapterIndex(false);
    const active=$('chart-list').querySelector('.chart-link[aria-current=true]');
    if(!active)return;
    const group=active.closest('.chapter-group');
    if(!group.open){
      setChapterImmediately(group,true);chapterChoices.set(Number(group.dataset.index),true);
    }
    revealActiveChart(true);active.focus({preventScroll:true});
  };

  function directoryPosition(key){
    const pos=$('directory-position'), index=shown.indexOf(key);
    const chapter=reports[report].chapters.find(group=>group.ids.includes(key));
    pos.hidden=index<0||!chapter;
    const rail=$('directory-navigation');
    rail.style.setProperty('--reading-position',index<0?0:(index+1)/shown.length);
    rail.hidden=pos.hidden&&$('chapter-index-toggle').hidden;
    if(pos.hidden)return;
    pos.setAttribute('aria-label',`定位当前图表 ${key}：${chapter.title}，第 ${index+1} 幅，共 ${shown.length} 幅`);
    set('directory-step',`${index+1} / ${shown.length}`);
  }

  function isFiltering(){return Boolean($('query').value.trim()||$('kind').value);}

  function arrows(){
    const i=shown.indexOf(id);$('prev').disabled=i<=0;$('next').disabled=i<0||i===shown.length-1;
    set('figure-position',i<0?'–':`${i+1} / ${shown.length}`);
    const onward=$('continue-volume'),next=volumeOrders.get(report+1);
    onward.hidden=isFiltering()||!next?.length||id!==volumeOrders.get(report).at(-1);
    if(onward.hidden){onward.removeAttribute('href');return;}
    onward.href=chartRoute(report+1,next[0]);set('continue-label',labels[report]);
  }
  $('continue-volume').onclick=event=>{
    if(event.altKey||event.ctrlKey||event.metaKey||event.shiftKey)return;
    event.preventDefault();selectReport(report+1);
    const title=$('figure-title');title.focus({preventScroll:true});title.scrollIntoView({block:'start'});
  };

  function syncUrl(){
    const hash=workbenchJump.dataset.chartRoute;
    if(location.hash!==hash)history.pushState(null,'',hash);
  }

  async function show(key,update=true){
    if(!catalog.has(key))return;
    restorePlot(false);cancelPrefetch();setComparePane('current');$('figure-more').open=false;
    const token=++renderToken;
    id=key;spec=null;view='plot';page=0;table=[];$('pin').disabled=true;
    workbenchJump.dataset.chartRoute=chartRoute(report,id);
    clearPicked();$('flat-mode').hidden=true;$('series-wrap').hidden=true;$('row-filter').value='';
    selectDirectoryChart(key);
    arrows();if(update)syncUrl();
    const c=catalog.get(key);
    $('pin').setAttribute('aria-pressed',String(pinned===key));
    set('figure-code',key);set('tab-current-code',key);$('figure-code').title=c.kinds.join(' / ');
    set('figure-title',c.title);$('figure-provenance').open=false;
    showReportReference(key);
    const index=reports[report].chapters.findIndex(group=>group.ids.includes(key));
    const ch=reports[report].chapters[index];
    const chapterChanged=$('reader-current').textContent!==ch?.title;
    readChapter(index);
    if(chapterChanged&&update)enter($('reader-current'),true);
    const argument=c.argument?.[report]||'';
    $('interpretation').hidden=!argument;$('interpretation').open=false;set('argument',argument);
    const related=(ch?.ids||[]).filter(k=>k!==key);
    const relatedDetail=$('related-detail');relatedDetail.hidden=!related.length;relatedDetail.open=false;
    set('related-count',`${related.length} 幅`);
    $('related').replaceChildren(...related.map(k=>{
      const b=btn('',()=>jumpToFigure(k));b.append(...chartLabel(k));return b;
    }));
    set('reading',c.text);set('note',c.note);set('sources',`冻结源表：${c.sources.map(s=>s.replace(/^@/,'')).join('、')}`);
    $('links').replaceChildren(...c.reports.map(n=>btn(`报告 ${String(n).padStart(2,'0')} ${labels[n-1]}`,()=>selectReport(n,key))));
    busy(true);selectViewButtons();
    if(['P01','P19','P36'].includes(key))engine(simpleEngine).catch(()=>{});
    try{
      const value=await load(key);if(token!==renderToken)return;
      spec=value;
      $('pin').disabled=false;syncFigureControls();
      $('flat-mode').hidden=spec.data[0].type!=='surface';
      const series=diagnostic(key)?[]:spec.data.flatMap((t,i)=>useSeries(t)?[option(String(i),t.name)]:[]);
      $('series').replaceChildren(option('','全部系列'),...series);
      await render();
    }catch(error){if(token===renderToken)busy(true,`图表载入失败：${error.message}`,true);}
  }

  let loadingDelay;
  function busy(value,message='正在载入图表…',error=false){
    const area=$('plot-area'),notice=$('loading');
    if(value&&area.getAttribute('aria-busy')==='false'){
      area.style.setProperty('--hold-chart-height',`${area.getBoundingClientRect().height}px`);
    }else if(!value)area.style.removeProperty('--hold-chart-height');
    area.setAttribute('aria-busy',String(value));
    for(const key of ['plot','surface','data'])$(key).inert=value;
    syncFigureControls();
    notice.hidden=!value;notice.toggleAttribute('data-error',error);
    $('retry-chart').hidden=!error;set('loading-text',message);
    if(!value||error){
      clearTimeout(loadingDelay);loadingDelay=undefined;notice.removeAttribute('data-visible');
    }else if(loadingDelay===undefined&&!notice.hasAttribute('data-visible')){
      // Cache hits finish before showing a visual loader; slower requests get clear feedback.
      loadingDelay=setTimeout(()=>{loadingDelay=undefined;notice.setAttribute('data-visible','');},160);
    }
  }
  $('retry-chart').onclick=()=>spec?render():show(id,false);


  function selectViewButtons(){
    document.querySelectorAll('[data-view]').forEach(b=>b.setAttribute('aria-pressed',String(b.dataset.view===view)));
    $('series-wrap').hidden=view!=='plot'||$('series').options.length<=2;
  }

  function activeData(data=spec.data){
    if(!spec)return [];
    const selected=$('series').value;
    if(selected==='')return data;
    const group=spec.data[Number(selected)]?.legendgroup;
    return data.filter((t,i)=> i===Number(selected)||
      (t.legendgroup!==undefined&&group!==undefined?t.legendgroup===group:!useSeries(t)));
  }

  function flatSpec(t,s=spec.layout.scene){
    return [{type:'heatmap',x:t.x,y:t.meta?.yLabels??t.y,z:t.z,colorscale:t.colorscale,colorbar:t.colorbar,zmin:t.cmin,zmax:t.cmax,
      xgap:1,ygap:1,hovertemplate:`${s.xaxis.title} %{x}<br>${s.yaxis.title} %{y}<br>${s.zaxis.title} %{z:.3f}<extra></extra>`},
    {xaxis:{title:{text:s.xaxis.title}},yaxis:{title:{text:s.yaxis.title}}}];
  }

  function diagnosticLayout(layout,width,key){
    const stacked=width<560;
    if(stacked){
      layout.height=860;
      layout.margin={l:48,r:16,t:key==='P36'?92:38,b:34,pad:1};
      Object.assign(layout.legend,{x:0,y:1.10,entrywidthmode:'fraction',entrywidth:.48,font:{size:13}});
      for(let i=0;i<4;i++){
        const suffix=i===0?'':String(i+1),top=1-i*.25;
        Object.assign(layout['xaxis'+suffix],{domain:[0,1],nticks:4,tickfont:{size:12}});
        Object.assign(layout['yaxis'+suffix],{domain:[top-.173,top],tickfont:{size:12}});
        const panel=layout.annotations.find(a=>a.name==='panel-title'&&a.text.startsWith(`<b>${'abcd'[i]}</b>`));
        Object.assign(panel,{x:0,y:top,yshift:5,font:{size:14}});
      }
    }
    return layout;
  }

  function qualityLayout(layout,width){
    if(width>=600)return layout;
    layout.height=width<450?1080:690;
    layout.margin={l:42,r:14,t:33,b:31,pad:1};
    const cols=width<450?1:2,rows=6/cols;
    for(let i=0;i<6;i++){
      const suffix=i===0?'':String(i+1),top=1-Math.floor(i/cols)/rows,start=cols===1?0:(i%cols)*.55;
      layout['xaxis'+suffix].domain=[start,start+(cols===1?1:.42)];
      layout['yaxis'+suffix].domain=[top-1/rows+.055,top];
      Object.assign(layout.annotations[i],{x:start,y:top,yshift:5,font:{size:14}});
    }
    return layout;
  }

  function mobileFacets(key,layout,data){
    const panels=key==='P35'?2:3;
    layout.height=panels*215+38;
    layout.margin={l:48,r:key==='P10'?16:65,t:34,b:45};
    const y=structuredClone(layout.yaxis);
    const values=key==='P10'?data.flatMap(t=>t.y):null;
    if(values){
      const sums=data.flatMap(t=>[...t.y,t.y.slice(0,2).reduce((a,b)=>a+b,0)]);
      y.range=[Math.min(0,...sums)*1.12-.1,Math.max(0,...sums)*1.12+.1];
    }
    for(let i=0;i<panels;i++){
      const suffix=i===0?'':String(i+1),top=1-i/panels;
      const x=layout['xaxis'+suffix];
      Object.assign(x,{domain:[0,1],anchor:`y${suffix}`,nticks:4,tickfont:{size:13}});
      layout['yaxis'+suffix]={...structuredClone(y),domain:[top-1/panels+.11,top],anchor:`x${suffix}`,nticks:4,
        title:{text:key==='P10'?'差（点）':key==='P24'?'后序（分）':'预算'},tickfont:{size:13}};
      if(i===panels-1&&key==='P24')x.title={text:'前序到港延误（分钟）'};
      if(i<panels-1&&key!=='P10')x.title={text:''};
      const a=layout.annotations[i];Object.assign(a,{x:0,y:top,yshift:5,xanchor:'left',yanchor:'bottom',font:{size:15}});
      for(const t of data)if((t.xaxis||'x')===`x${suffix}`){
        t.yaxis=`y${suffix}`;
        if(t.texttemplate)t.textfont={size:12};
      }
    }
    if(layout.coloraxis?.colorbar)Object.assign(layout.coloraxis.colorbar,{len:.76,thickness:8,tickfont:{size:12},nticks:4});
  }

  const chartFamily='SC, PingFang SC, Microsoft YaHei UI, sans-serif';
  function styleWebPlot(layout,data){
    // Apply web type to the working copy only. Never change domains, encodings or legend order here.
    const type=(font,size)=>({...font,family:chartFamily,size:font?.size??size});
    const size=layout.font?.size??14;
    layout.font=type(layout.font,size);
    layout.legend??={};
    layout.legend.font=type(layout.legend.font,Math.min(size,14));
    for(const [key,axis] of Object.entries(layout))if(/^[xy]axis\d*$/.test(key)){
      axis.tickfont=type(axis.tickfont,Math.min(size,14));
      if(axis.title&&typeof axis.title==='object')axis.title.font=type(axis.title.font,size);
    }
    for(const note of layout.annotations??[])note.font=type(note.font,size);
    for(const bar of [layout.coloraxis?.colorbar,...data.flatMap(t=>[t.colorbar,t.line?.colorbar,t.marker?.colorbar])]){
      if(!bar)continue;
      bar.tickfont=type(bar.tickfont,Math.min(size,13));
      if(bar.title&&typeof bar.title==='object')bar.title.font=type(bar.title.font,size);
    }
    layout.hoverlabel={...layout.hoverlabel,bgcolor:'#262123',bordercolor:'#262123',align:'left',font:{family:chartFamily,color:'#fffdf9',size:13}};
  }

  const complexTraces=new Set(['surface','heatmap','contour','parcoords','scattergeo','choropleth','scatterpolar','scatterternary','sankey']);
  function isComplex(source){
    const data=source?.data??[];
    return Object.keys(source?.layout??{}).some(key=>/^xaxis[2-9]/.test(key))||data.length>5||
      data.some(t=>complexTraces.has(t.type)||(t.x?.length??0)>24||(t.y?.length??0)>24);
  }
  function syncFigureControls(){
    const isCompare=onPinned(),source=isCompare?pinnedSpec:spec;
    const area=$(isCompare?'compare-area':'plot-area');
    const busy=area.getAttribute('aria-busy')==='true';
    const trigger=$('enlarge-plot');
    trigger.hidden=!compactDirectory.matches||(!isCompare&&view==='data')||!source||(!shortLandscape.matches&&!isComplex(source));
    trigger.disabled=busy;
    $('reset').disabled=$('zoom-reset').disabled=busy;
    $('download-figure').disabled=!spec;
  }

  function clearPicked(){
    $('picked').hidden=true;set('picked-text','');
  }
  function showPicked(content,id='picked'){
    const node=$(id),notice=$(`${id}-text`);
    node.hidden=false;
    if(typeof content==='string'){notice.textContent=content;return;}
    notice.replaceChildren(...content.flatMap(([name,value])=>{
      const field=document.createElement('span');field.className='readout-field';
      if(name){const label=document.createElement('span');label.className='readout-label';label.textContent=name+' ';field.append(label);}
      field.append(value);return [field,' '];
    }));
  }
  $('clear-pick').onclick=()=>{
    const focus=$('plot-dialog').open?$('zoom-scroll'):$('figure-title');
    clearPicked();focus.focus({preventScroll:true});
  };
  function chartReadout(plot,p){
    const plain=value=>String(value??'').replace(/<[^>]+>/g,'').trim();
    const trace=p.fullData??p.data;
    // Keep authored tooltips; default Plotly coordinates benefit from explicit axis labels.
    const hovering=plot._hoverdata?.[0],tip=plot.querySelectorAll('.hoverlayer .hovertext');
    if((trace?.hovertemplate||p.text)&&tip.length===1&&hovering?.curveNumber===p.curveNumber&&String(hovering?.pointNumber)===String(p.pointNumber)){
      const lines=[...tip[0].querySelectorAll('text')].flatMap(t=>(t.getAttribute('data-unformatted')??t.textContent).split(/<br\s*\/?\s*>/gi)).map(plain).filter(Boolean);
      if(lines.length)return [...new Set(lines)].map(line=>['',line]);
    }
    const info=[],add=(label,value)=>{
      if(value===undefined||value===null||value==='')return;
      const text=plain(format(value));
      if(text&&!info.some(([name,value])=>name===label&&value===text))info.push([label,text]);
    };
    if(trace?.name&&!/^trace \d+$/i.test(trace.name)&&trace.name!==p.label)add('系列',trace.name);
    const axisLabel=(axis,fallback)=>plain(axis?.title?.text)||fallback;
    if(p.source?.label&&p.target?.label)add('',`${p.source.label} → ${p.target.label}`);
    add('',p.label??p.location??p.text);
    add(axisLabel(p.xaxis,'横轴'),p.x);
    add(axisLabel(p.yaxis,'纵轴'),p.y);
    for(const axis of ['x','y']){
      const error=trace?.[`error_${axis}`],value=p[axis];
      const upper=error?.array?.[p.pointNumber],lower=error?.symmetric!==false?upper:error?.arrayminus?.[p.pointNumber];
      if(error?.type==='data'&&error.visible&&[value,lower,upper].every(Number.isFinite)){
        add(axis==='x'?'横向区间':'纵向区间',`${format(value-lower)}–${format(value+upper)}`);
      }
    }
    const scale=plot._fullLayout?.coloraxis?.colorbar??trace?.colorbar;
    add(axisLabel(scale,'数值'),p.z??p.value);
    add('角度',p.theta);add('径向值',p.r);
    add('纬度',p.lat);add('经度',p.lon);
    return info.length?info:null;
  }

  const zoomDialog=$('plot-dialog'),zoomScroll=$('zoom-scroll');
  const zoomPan=$('zoom-pan'),zoomPanWrap=$('zoom-pan-wrap');
  function syncZoomPan(){
    const overflow=zoomScroll.scrollWidth-zoomScroll.clientWidth;
    zoomPanWrap.hidden=!zoomDialog.open||!zoomScroll.hasAttribute('data-wide')||overflow<=1;
    if(!zoomPanWrap.hidden){
      zoomPan.max=overflow;zoomPan.value=zoomScroll.scrollLeft;
    }
  }
  zoomPan.oninput=()=>{zoomScroll.scrollLeft=zoomPan.valueAsNumber;};
  zoomScroll.addEventListener('scroll',syncZoomPan,{passive:true});
  let zoomed,zoomFrame;
  function resizeLivePlot(node,width){
    const base=plotHeights.get(node);
    if(!base||!width||node.hidden||!node._fullLayout||node.parentNode.getAttribute('aria-busy')==='true')return;
    const available=zoomScroll.clientHeight+$('zoom-readout').offsetHeight-48;
    const height=zoomDialog.open&&zoomed?.node===node?Math.max(base,available):base;
    if(Math.round(width)===node._fullLayout.width&&height===node._fullLayout.height)return;
    renderedWith.get(node)?.relayout(node,{width:Math.round(width),height}).catch(()=>{});
  }
  function resizeExpandedPlot(){
    if(!zoomDialog.open||zoomFrame!==undefined)return;
    zoomFrame=requestAnimationFrame(()=>{
      zoomFrame=undefined;
      if(zoomDialog.open&&zoomed){syncZoomPan();resizeLivePlot(zoomed.node,zoomed.node.clientWidth);}
    });
  }
  new ResizeObserver(resizeExpandedPlot).observe(zoomScroll);
  function expandPlot(){
    const target=$('enlarge-plot');
    if(target.disabled||target.hidden||zoomDialog.open)return;
    const compare=onPinned();
    const slot=$(compare?'compare-stage':'current-stage');
    const area=$(compare?'compare-area':'plot-area'),picked=$(compare?'compare-picked':'picked');
    zoomed={node:$(compare?'compare-plot':'plot'),area,picked,slot};
    slot.style.minHeight=`${slot.getBoundingClientRect().height}px`;
    set('zoom-title',catalog.get(compare?pinned:id).title);
    zoomScroll.toggleAttribute('data-wide',$(compare?'compare-surface':'surface').hidden);
    zoomDialog.showModal();document.documentElement.dataset.plotExpanded='';
    zoomScroll.append(area);$('zoom-readout').append(picked);
    zoomScroll.scrollTo(0,0);$('zoom-close').focus({preventScroll:true});resizeExpandedPlot();
  }
  function restorePlot(focus=true){
    if(!zoomed)return;
    const {node,area,picked,slot}=zoomed;
    zoomed=null;
    slot.prepend(picked,area);slot.style.removeProperty('min-height');
    document.documentElement.removeAttribute('data-plot-expanded');
    if(zoomDialog.open)zoomDialog.close();
    const width=node.getBoundingClientRect().width;
    returnWidths.set(node,width);resizeLivePlot(node,width);
    if(focus&&!$('enlarge-plot').hidden)$('enlarge-plot').focus({preventScroll:true});
  }
  $('enlarge-plot').onclick=expandPlot;
  $('zoom-close').onclick=()=>restorePlot();
  $('zoom-reset').onclick=()=>$('reset').click();
  zoomDialog.addEventListener('cancel',event=>{event.preventDefault();restorePlot();});
  zoomDialog.addEventListener('close',()=>{if(!zoomDialog.open)restorePlot();});

  function showReportReference(key){
    const dest=report===5?figureRefs?.[key]:null;
    const pdf=window.REPORT_FILES?.[report],pdfLink=$('figure-pdf-ref');
    const index=window.COURSE_PDF_INDEX?.[report];
    const page=index&&index.sha256===pdf?.sha256?index.charts[key]:null;
    const supplements=report===5?window.FLIGHT_EDITION.finalSupplements:null;
    const supplement=supplements?.sha256===pdf?.sha256?supplements?.charts[key]:null;
    pdfLink.hidden=!pdf||(!dest&&!page&&!supplement);
    if(pdf&&dest){pdfLink.href=`${pdf.path}#nameddest=${dest}`;pdfLink.textContent=`期末报告原图 · 图 ${dest.slice(7)} ↗`;}
    else if(pdf&&page){
      pdfLink.href=`${pdf.path}#page=${page.page}`;
      pdfLink.textContent=page.figure?`报告原图 · ${page.figure} ↗`:`报告相关论述 · § ${page.section} ↗`;
    }else if(pdf&&supplement){
      pdfLink.href=`${pdf.path}#page=${supplement.page}`;
      pdfLink.textContent=`期末报告补充图 ${supplement.id} ↗`;
    }else pdfLink.removeAttribute('href');
    const phase=report===5?window.finalPlateIndex?.[key]:null;
    const route=phase?`course-reports.html#final-${phase}`:report===5?null:window.courseReportURL?.(report,key);
    const stage=$('figure-stage-ref');
    stage.hidden=!route||!/(?:#final-|#)\d\d-\d\d$/.test(route);
    if(!stage.hidden){stage.href=route;stage.textContent=report===5?(window.finalPlateMain?.includes(key)?'报告同源图证 ↗':'相关阶段图证 ↗'):'本册报告相关图证 ↗';}
    else stage.removeAttribute('href');
    $('figure-reference').hidden=pdfLink.hidden&&stage.hidden;
  }

  function layoutMode(width){
    return [shortLandscape.matches,innerWidth<740,width<450,width<540,width<560,width<600].join(':');
  }
  let renderedLayoutMode='';
  function plotHeight(height,source){
    return shortLandscape.matches&&!isComplex(source)?Math.max(172,Math.min(height,innerHeight-146)):height;
  }

  function prepareWebChart(key,source,width,height,{flat=false,selectData=data=>data}={}){
    const narrow=innerWidth<740;
    const column=narrow&&!shortLandscape.matches?source.column:null;
    // Compact presets may omit secondary axes used by mobile facet reflow;
    // retain the source facets, then override only the compacted layout keys.
    const layout=column?.layout
      ? {...structuredClone(source.layout),...structuredClone(column.layout)}
      : structuredClone(source.layout);
    let data=structuredClone(selectData(column?.data??source.data));
    layout.autosize=true;layout.height=Math.max(height,column?.height??0);
    layout.margin={...layout.margin,pad:1};
    if(narrow){
      if(!column){layout.margin.l=Math.min(layout.margin.l,55);layout.margin.r=Math.min(layout.margin.r,22);}
      layout.font.size=14;layout.legend.font.size=13;
      if(!column)layout.legend.y=1.02;
      for(const [k,a] of Object.entries(layout))if(/^[xy]axis\d*$/.test(k)){
        a.tickfont={...a.tickfont,size:12};if(k.startsWith('x')&&!a.tickvals&&!a.dtick)a.nticks=Math.min(a.nticks||7,5);
      }
    }
    if(diagnostic(key))diagnosticLayout(layout,width,key);
    if(key==='B01')qualityLayout(layout,width);
    if(width<540&&['P10','P24','P35'].includes(key))mobileFacets(key,layout,data);
    if(width<540&&key==='S08'){
      layout.margin={l:38,r:33,t:53,b:88};layout.height+=22;
      const t=data[0];t.labelfont={family:chartFamily,size:12};t.tickfont={family:chartFamily,size:10};
      const short=['报告量','ARR15','排名值','中介性'];t.dimensions.forEach((v,i)=>{v.label=short[i];});
      Object.assign(t.line.colorbar??={}, {orientation:'h',y:-.25,x:.5,xanchor:'center',len:.77,thickness:7,tickfont:{size:11},nticks:3});
    }
    if(width<540&&key==='M03'){
      layout.margin.l=55;layout.margin.r=55;
      const a=layout.polar.angularaxis;
      Object.assign(a,{tickmode:'array',tickvals:[...new Set(data[0].theta)],ticktext:['时间','机场','航司','联合'],tickfont:{family:chartFamily,size:13}});
    }
    if(flat){
      const [trace,axes]=flatSpec(source.data[0],source.layout.scene);data=[trace];Object.assign(layout,axes);
      layout.margin={l:65,r:30,t:28,b:59};delete layout.scene;
    }
    styleWebPlot(layout,data);
    return {layout,data};
  }

  async function render(){
    if(!spec)return;
    const token=++renderToken;
    const key=id,c=catalog.get(key),source=spec;
    const plot=$('plot'),surface=$('surface'),area=$('plot-area'),tableNode=$('data');
    const current=()=>token===renderToken;
    const width=area.clientWidth;
    const mode=layoutMode(width);
    function reveal(node){
      if(node!==surface){scene?.dispose();scene=null;}
      for(const chart of [plot,surface,tableNode])chart.hidden=chart!==node;
    }
    function ready(node){
      busy(false);
      if(node.dataset.rendered!==`${key}:${view}`){node.dataset.rendered=`${key}:${view}`;enter(node);}
      if(node!==tableNode)prefetchNext();
    }
    selectViewButtons();busy(true);
    if(view==='data'){
      cancelPrefetch();reveal(tableNode);table=rowsFor(source.data);page=0;renderTable();ready(tableNode);return;
    }
    const narrow=innerWidth<740;
    const height=plotHeight(Math.max(narrow?330:365,Math.min(510,Math.round(c.height*(narrow?1.08:1.14)))),source);
    if(source.data[0].type==='surface'&&view==='plot'){
      try{
        const next=await mountSurface(surface,source.data[0],source.layout.scene,current,()=>{
          scene?.dispose();scene=null;
          surface.style.setProperty('--surface-height',`${height}px`);reveal(surface);
        });
        if(!next)return;
        if(!current()){next.dispose();return;}
        scene=next;ready(surface);return;
      }catch{
        if(!current())return;
        view='flat';selectViewButtons();
        if(zoomDialog.open)zoomScroll.setAttribute('data-wide','');
        toast('此环境未启用 WebGL，已切换至平面视图');
      }
    }
    const {layout,data}=prepareWebChart(key,source,width,height,{flat:view==='flat',selectData:activeData});
    layout.uirevision=`${key}:${view}:${mode}`;
    try{
      const api=await engineFor(data);
      if(!current())return;
      await paint(plot,async()=>{
        if(!current())return;
        reveal(plot);area.style.setProperty('--chart-height',`${layout.height}px`);
        const previous=renderedWith.get(plot);
        if(previous&&previous!==api)purge(plot);
        renderedWith.set(plot,api);
        await api[previous===api?'react':'newPlot'](plot,data,layout,plotConfig(plot));
        if(!current())return;
        renderedLayoutMode=mode;plotHeights.set(plot,layout.height);
        plot.removeAllListeners?.('plotly_click');
        plot.removeAllListeners?.('plotly_selected');
        plot.on('plotly_click',e=>{
          const p=e.points?.[0],text=p&&chartReadout(plot,p);
          if(current()&&text){showPicked(text);if(shortLandscape.matches)api.Fx?.unhover(plot);}
        });
        plot.on('plotly_selected',e=>{if(current()&&e?.points?.length)showPicked(`已选中 ${e.points.length} 个绘图点`);});
        ready(plot);resizeExpandedPlot();
      });
    }catch(error){if(current())busy(true,`图表无法绘制：${error.message}`,true);}
  }

  function rowsFor(traces){
    const rows=[];
    for(const t of traces){
      if(t.meta?.displayOnly)continue;
      if(Array.isArray(t.meta?.rows)){rows.push(...t.meta.rows);continue;}
      const name=t.name||'';
      if(Array.isArray(t.z?.[0])){
        t.z.forEach((r,j)=>r.forEach((v,i)=>{if(v!==null)rows.push([name,t.x[i],t.meta?.yLabels?.[j]??t.y[j],v]);}));
      }else if(t.type==='sankey'){
        t.link.value.forEach((v,i)=>rows.push([name,t.node.label[t.link.source[i]],t.node.label[t.link.target[i]],v]));
      }else if(t.labels&&t.values){
        t.values.forEach((v,i)=>rows.push([name,t.labels[i],t.parents?.[i]||'',v]));
      }else if(t.dimensions){
        t.dimensions.forEach(d=>d.values.forEach((v,i)=>rows.push([d.label,i+1,'',v])));
      }else{
        const x=t.x||t.theta||t.a||[], y=t.y||t.r||t.b||[];
        for(let i=0;i<Math.max(x.length,y.length);i++){
          const text=Array.isArray(t.text)?t.text[i]:t.text;
          if(x[i]!==null&&y[i]!==null)rows.push([text||name,x[i],y[i],t.customdata?.[i]??'']);
        }
      }
    }
    return rows;
  }

  const headers=['系列 / 标签','横向值 / 来源','纵向值 / 去向','格值 / 补充量'];
  const slice=()=>{
    const filter=$('row-filter').value.trim().toLowerCase();
    return filter?table.filter(r=>r.some(v=>String(v??'').toLowerCase().includes(filter))):table;
  };
  function renderTable(){
    const rows=slice(),size=18,max=Math.max(0,Math.ceil(rows.length/size)-1);
    page=Math.max(0,Math.min(max,page));
    const tr=document.createElement('tr');
    for(const h of headers){const th=document.createElement('th');th.scope='col';th.textContent=h;tr.append(th);}
    $('thead').replaceChildren(tr);
    const f=document.createDocumentFragment();
    for(const row of rows.slice(page*size,(page+1)*size)){
      const r=document.createElement('tr');for(const v of row){const td=document.createElement('td');td.textContent=format(v);r.append(td);}f.append(r);
    }
    $('tbody').replaceChildren(f);
    set('row-count',rows.length?`${page+1} / ${max+1} 页 · ${rows.length.toLocaleString('zh-CN')} 条`:'无匹配数据');
    $('row-prev').disabled=page===0;$('row-next').disabled=page>=max;
  }

  let messageTimer;
  function toast(message){
    set('message',message);$('message').hidden=false;
    clearTimeout(messageTimer);messageTimer=setTimeout(()=>{$('message').hidden=true;},3300);
  }
  workbenchJump.onclick=event=>{
    if(location.hash==='#photos')return;
    event.preventDefault();$('figure-title').focus({preventScroll:true});$('main').scrollIntoView({block:'start'});
  };
  function alignLandscapeChart(){
    if(shortLandscape.matches&&!zoomDialog.open)$('figure-title').scrollIntoView({block:'start'});
  }
  function fromHash(){
    restorePlot(false);cancelPrefetch();
    const p=match();const n=Number(p.get('atlas')||p.get('report'))||5;
    $('opening').hidden=$('gallery').hidden=Boolean(p.has('report')||p.has('atlas')||p.has('chart'));
    if(location.hash==='#photos')return;
    selectReport(n,p.get('chart')||'',false);
    if(p.has('chart')||p.has('atlas')||p.has('report'))alignLandscapeChart();
  }
  $('featured').replaceChildren(...labels.map((label,i)=>{
    const n=i+1,chapters=reports[n].chapters;
    const a=document.createElement('a');a.href=chartRoute(n);a.dataset.report=n;
    const order=document.createElement('span');order.className='featured-number';order.textContent=`0${n}`;
    const title=document.createElement('strong');title.textContent=label;
    const count=document.createElement('span');count.className='featured-count';count.textContent=`${chapters.flatMap(ch=>ch.ids).length} 幅交互图`;
    a.append(order,title,count);return a;
  }));
  for(const anchor of document.querySelectorAll('[data-story]'))anchor.onclick=event=>{
    if(event.ctrlKey||event.metaKey||event.altKey||event.shiftKey)return;
    event.preventDefault();selectReport(Number(anchor.dataset.report)||5,anchor.dataset.story);
    $('figure-title').focus({preventScroll:true});$('figure-title').scrollIntoView({block:'start'});
  };

  $('reports').replaceChildren(...labels.map((l,i)=>{
    const b=btn('',()=>{
      if(report!==i+1)selectReport(i+1);
      if(compactDirectory.matches){fitDirectory();revealActiveChart();}
      else $('main').scrollIntoView({block:'start'});
    });
    const number=document.createElement('span');number.textContent=`0${i+1}`;number.setAttribute('aria-hidden','true');
    b.append(number,l);return b;
  }));
  for(const [k,v] of Object.entries({'opening-records':records,'opening-months':months,'opening-charts':charts.length,'total-records':records,'total-months':months,'total-arr15':`${arr15}%`,'total-charts':`${charts.length} / ${kinds}`,snapshot}))set(k,v);
  const resized=new WeakMap();
  const chartObserver=new ResizeObserver(items=>{
    for(const entry of items){
      const node=entry.target, width=entry.contentRect.width;
      if(width>0&&node._fullLayout&&resized.get(node)!==width){
        resized.set(node,width);
        const primary=node.id==='plot';
        if(node.parentNode.getAttribute('aria-busy')==='true')continue;
        const returning=Math.abs(width-returnWidths.get(node))<1;
        returnWidths.delete(node);
        if(primary&&spec&&view!=='data'&&!zoomDialog.open&&!returning&&layoutMode(width)!==renderedLayoutMode){
          render();
        }else if(zoomDialog.open&&zoomed?.node===node)resizeExpandedPlot();
        else resizeLivePlot(node,width);
      }
    }
  });
  for(const key of ['plot','compare-plot'])chartObserver.observe($(key));
  function setComparePane(pane){
    const mobile=compactDirectory.matches&&Boolean(pinned);
    comparePane=mobile&&pane==='pinned'?'pinned':'current';
    const selected=comparePane==='pinned',figure=$('figure');
    if(mobile)figure.dataset.pane=comparePane;else delete figure.dataset.pane;
    figure.setAttribute('aria-labelledby',selected?'mobile-compare-name':'figure-title');
    $('current-stage').inert=selected;
    $('comparison').inert=mobile&&!selected;
    $('comparison').querySelector('header').inert=mobile;
    $('compare-switch').hidden=!mobile;
    $('mobile-compare-name').hidden=!mobile;
    $('mobile-compare-code').hidden=!selected;
    $('pane-current').setAttribute('aria-pressed',String(!selected));
    $('pane-pinned').setAttribute('aria-pressed',String(selected));
    syncFigureControls();
  }
  function placeComparison(){
    const panel=$('comparison');
    const target=compactDirectory.matches&&pinned?$('plot-slot'):$('main');
    if(panel.parentNode!==target)target.append(panel);
    setComparePane(comparePane);
  }
  function switchPane(pane){
    if(pane===comparePane)return;
    $('figure-more').open=false;
    setComparePane(pane);enter($(onPinned()?'compare-stage':'current-stage'));
  }
  $('pane-current').onclick=()=>switchPane('current');
  $('pane-pinned').onclick=()=>switchPane('pinned');
  $('mobile-unpin').onclick=()=>{$('unpin').click();$('pin').focus({preventScroll:true});};
  function clearComparePick(){
    $('compare-picked').hidden=true;set('compare-picked-text','');
  }
  $('compare-clear-pick').onclick=()=>{
    clearComparePick();
    (zoomDialog.open?zoomScroll:$(compactDirectory.matches?'pane-pinned':'unpin')).focus({preventScroll:true});
  };
  function connectComparePicked(node,turn){
    node.removeAllListeners?.('plotly_click');node.removeAllListeners?.('plotly_selected');
    const read=content=>{if(turn===compareTurn&&content)showPicked(content,'compare-picked');};
    node.on('plotly_click',event=>{
      const p=event.points?.[0];if(!p)return;
      read(chartReadout(node,p));if(shortLandscape.matches)renderedWith.get(node)?.Fx?.unhover(node);
    });
    node.on('plotly_selected',event=>{if(event?.points?.length)read(`已选中 ${event.points.length} 个绘图点`);});
  }
  function compareBusy(value){
    $('compare-area').setAttribute('aria-busy',String(value));
    $('pane-pinned').disabled=value;
    syncFigureControls();
  }
  function clearComparison(){
    clearTimeout(messageTimer);$('message').hidden=true;
    ++compareTurn;compareInitial=null;clearComparePick();
    compareScene?.dispose();compareScene=null;
    $('compare-surface').hidden=true;
    const plot=$('compare-plot');
    paint(plot,()=>purge(plot));
  }
  $('pin').onclick=async()=>{
    const key=id;const source=spec;if(!key||!source)return;
    if(pinned===key){$('unpin').click();return;}
    clearComparison();const turn=compareTurn;
    pinned=key;pinnedSpec=source;$('pin').setAttribute('aria-pressed','true');
    const c=catalog.get(key);set('compare-title',`${key}　${c.title}`);set('compare-reading',c.text);
    set('mobile-compare-name',c.title);set('mobile-compare-code',key);set('tab-pinned-code',key);
    $('comparison').hidden=false;$('main').classList.add('has-compare');
    compareBusy(true);placeComparison();
    const ready=()=>{
      compareBusy(false);
      if(!compactDirectory.matches)toast(`已固定 ${key}，可继续选择其他图`);
    };
    const cmp=$('compare-plot'), cmpSurface=$('compare-surface');
    let flat=false;
    if(source.data[0].type==='surface'){
      try{
        const rendered=await mountSurface(cmpSurface,source.data[0],source.layout.scene,()=>turn===compareTurn,()=>{
          cmp.hidden=true;cmpSurface.hidden=false;
        });
        if(!rendered)return;
        if(turn!==compareTurn){rendered.dispose();return;}
        compareScene=rendered;ready();return;
      }catch{
        if(turn!==compareTurn)return;
        cmpSurface.hidden=true;flat=true;
      }
    }
    cmp.hidden=false;
    const height=plotHeight(compactDirectory.matches?Math.max(330,Math.min(510,Math.round(c.height*1.08))):Math.min(470,Math.max(345,c.height)),source);
    const {data,layout}=prepareWebChart(key,source,cmp.clientWidth,height,{flat});
    try{
      const api=await engineFor(data);if(turn!==compareTurn)return;
      await paint(cmp,async()=>{
        if(turn!==compareTurn)return;
        renderedWith.set(cmp,api);compareInitial=structuredClone({data,layout});
        await api.newPlot(cmp,data,layout,plotConfig(cmp));
        if(turn===compareTurn){
          plotHeights.set(cmp,layout.height);connectComparePicked(cmp,turn);
          ready();resizeLivePlot(cmp,cmp.clientWidth);enter(cmp);
        }
      });
    }
    catch{if(turn===compareTurn)$('unpin').click();}
  };
  function resetCompare(){
    clearComparePick();
    if(compareScene){compareScene.reset();return;}
    if(!compareInitial)return;
    const plot=$('compare-plot'),api=renderedWith.get(plot),turn=compareTurn;
    if(!api)return;
    const {data,layout}=structuredClone(compareInitial);
    compareBusy(true);
    paint(plot,async()=>{
      if(turn!==compareTurn)return;
      await api.newPlot(plot,data,layout,plotConfig(plot));
      if(turn===compareTurn)connectComparePicked(plot,turn);
    }).catch(()=>{}).finally(()=>{
      if(turn!==compareTurn)return;
      compareBusy(false);resizeLivePlot(plot,plot.clientWidth);
    });
  }
  $('unpin').onclick=()=>{
    restorePlot(false);clearComparison();pinned=null;pinnedSpec=null;comparePane='current';
    $('comparison').hidden=true;$('main').classList.remove('has-compare');
    placeComparison();compareBusy(false);
    $('pin').setAttribute('aria-pressed','false');
  };
  function placeDirectory(){
    const target=$(compactDirectory.matches?'directory-volumes':'report-strip');
    if($('reports').parentNode!==target)target.append($('reports'));
    const controls=$(compactDirectory.matches?'mobile-series-slot':'viewbar');
    if($('series-wrap').parentNode!==controls)controls.append($('series-wrap'));
  }
  function fitDirectory(){
    const toggle=$('directory-toggle');
    if(!compactDirectory.matches||toggle.getAttribute('aria-expanded')!=='true')return;
    $('directory-panel').style.setProperty('--directory-menu-top',`${Math.ceil(toggle.getBoundingClientRect().bottom)}px`);
  }
  function setDirectory(open){
    const toggle=$('directory-toggle');
    $('directory-panel').inert=compactDirectory.matches&&!open;
    if(!open)setChapterIndex(false);
    if((toggle.getAttribute('aria-expanded')==='true')===open)return;
    toggle.setAttribute('aria-expanded',String(open));
    if(open){
      if(innerHeight-toggle.getBoundingClientRect().bottom<230)toggle.scrollIntoView({block:'start'});
      fitDirectory();revealActiveChart();
    }
  }
  function setKindFilter(open){
    $('kind-toggle').setAttribute('aria-expanded',String(open));
    $('kind-filter').hidden=!open;
  }
  $('kind-toggle').onclick=()=>setKindFilter($('kind-filter').hidden);
  $('directory-toggle').onclick=()=>setDirectory($('directory-toggle').getAttribute('aria-expanded')==='false');
  document.querySelector('.sidebar').addEventListener('keydown',event=>{
    if(event.key!=='Escape')return;
    if(!$('chapter-index').hidden){
      event.preventDefault();setChapterIndex(false);$('chapter-index-toggle').focus();return;
    }
    if(compactDirectory.matches&&$('directory-toggle').getAttribute('aria-expanded')==='true'){
      event.preventDefault();setDirectory(false);$('directory-toggle').focus();
    }
  });
  document.addEventListener('pointerdown',event=>{
    if(compactDirectory.matches&&!event.target.closest('.sidebar'))setDirectory(false);
  });
  window.addEventListener('scroll',fitDirectory,{passive:true});
  window.addEventListener('resize',fitDirectory);
  compactDirectory.addEventListener('change',()=>{
    restorePlot(false);placeDirectory();setDirectory(false);revealActiveChart();placeComparison();
  });
  shortLandscape.addEventListener('change',()=>{
    syncFigureControls();
    if(!scrollY&&document.documentElement.dataset.editionRoute==='chart')alignLandscapeChart();
  });
  placeDirectory();setDirectory(false);
  $('query').oninput=()=>renderList();$('kind').onchange=()=>renderList();
  function stepChart(offset){
    show(shown[shown.indexOf(id)+offset]);alignLandscapeChart();
  }
  $('prev').onclick=()=>stepChart(-1);$('next').onclick=()=>stepChart(1);
  const more=$('figure-more'),moreTrigger=more.querySelector('summary');
  function dismissMore(focus=false){
    if(!more.open)return;
    more.open=false;if(focus)moreTrigger.focus({preventScroll:true});
  }
  document.addEventListener('pointerdown',event=>{if(!more.contains(event.target))dismissMore();});
  more.addEventListener('keydown',event=>{
    if(event.key==='Escape'){event.preventDefault();dismissMore(true);}
  });
  $('open-figure-source').onclick=()=>{
    dismissMore();const target=$('figure-provenance');target.open=true;
    target.querySelector('summary').focus({preventScroll:true});target.scrollIntoView({block:'start'});
  };
  $('share').onclick=async()=>{
    dismissMore(true);
    try{syncUrl();await navigator.clipboard.writeText(location.href);toast('已复制当前图的地址');}
    catch{toast(location.hash);}
  };
  for(const b of document.querySelectorAll('[data-view]'))b.onclick=()=>{
    if(view===b.dataset.view)return;
    view=b.dataset.view;clearPicked();render();
  };
  $('series').onchange=()=>{clearPicked();render();};
  $('reset').onclick=()=>{
    if(onPinned()){resetCompare();return;}
    $('series').value='';$('row-filter').value='';page=0;clearPicked();
    if(view==='data')renderTable();else if(scene)scene.reset();else{
      const plot=$('plot');paint(plot,()=>purge(plot));render();
    }
  };
  $('row-filter').oninput=()=>{page=0;renderTable();};
  $('row-prev').onclick=()=>{--page;renderTable();};$('row-next').onclick=()=>{++page;renderTable();};
  function downloadCsv(rows){
    const cell=v=>{const s=String(v??'');return `"${(typeof v==='string'&&/^[=+\-@\t\r]/.test(s)?`'${s}`:s).replaceAll('"','""')}"`;};
    const url=URL.createObjectURL(new Blob(['\ufeff',[headers,...rows].map(r=>r.map(cell).join(',')).join('\r\n')],{type:'text/csv;charset=utf-8'}));
    const link=document.createElement('a');link.href=url;link.download=`flight-${id}.csv`;link.click();setTimeout(()=>URL.revokeObjectURL(url),1000);
  };
  $('csv').onclick=()=>downloadCsv(slice());
  $('download-figure').onclick=()=>{
    if(!spec)return;
    dismissMore(true);downloadCsv(view==='data'?slice():rowsFor(spec.data));
  };
  window.addEventListener('popstate',fromHash);
  fromHash();
  // The local typefaces can change which chapter labels wrap after initial layout.
  document.fonts.ready.then(()=>requestAnimationFrame(revealActiveChart));
})();
