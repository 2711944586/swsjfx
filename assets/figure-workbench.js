/* Each chart fixes its initial axes and units; no numeric-column guessing. */
(() => {
const specs = {
 F01:['month_no','year','status','tiles','月份','年份'], F02:['阶段','记录数','','bar','筛选阶段','记录数'],
 F03:['month',['arrivals_late','cancellations'],'','rates','月份','率（%）'], F04:['month_no','rate','year','line','月序','源表晚到率'],
 F05:['month',['full_index','fixed_index'],'','line','月份','指数'], F06:['year_b',['raw_diff_pp','standardized_pp'],'','dot','比较结束年','变化（百分点）'],
 F07:['month',['edges','no_tail','clock_scope','time_failed','cancelled','diverted','other'],'tier','stack','月份','纳入或排除记录数'], F08:['月','来源','口径','tiles','月份','来源'],
 F09:['flights','minutes_per_flight','','dot','报告记录数','晚到分钟／记录'], F10:['delay','flights','tier','ecdf','到港延误（分钟）','累计份额'],
 F11:['carrier','rate','','box','承运人','源表月晚到率'], F12:['daypart','dow','','heat','本地时段','星期','rate'],
 F13:['arrivals',['rate','lower','upper'],'','funnel','有效到港数（对数轴）','晚到率（%）'], F14:['year_b',['standardized_pp','mix_pp'],'year_b','bar','比较结束年','变化（百分点）'],
 F15:['airport',['p50','p90','p95'],'','dot','机场','机场月晚到率分位数（%）'], F16:['airport',['rank_total','rank_rate'],'','dot','机场','名次'],
 F17:['outbound','inbound','','heat','后序出港延误级','前序到港延误级','conditional'], F18:['o_lon','o_lat','','route','经度','纬度'],
 F19:['iata',['gap','prior_delay','dep_delay'],'','bar','衔接机场','分钟'], F20:['inbound','outbound','','flow','前序等级','后序等级','edges'],
 F21:['k',['event_late','control_late'],'','rates','相对事件小时','晚到率（%）'], F22:['prior_delay','dep_delay','slack','density','前序到港延误（分钟）','后序出港延误（分钟）','edges'],
 F23:['band',['same_delta_pp','other_delta_pp','excess_pp'],'domain','dot','计划周转余量（分钟）','变化（百分点）'], F24:['chain_edges','chains','kind','step','链长（边）','链数'],
 F25:['可用时点','特征','是否进入主排序','tiles','可用时点','特征'], F26:['domain',['model_minus_volume_pp','aligned_minus_volume_pp'],'','dot','留出域','相对按量差（百分点）'],
 F27:['recall','precision','rule','line','召回率','精确率'], F28:['fraction','coverage','rule','line','名额占比','负担覆盖比例'],
 F29:['predicted',['actual','n'],'rule','calibration','预测概率','实际频率'], F30:['daypart','size','','heat','时段','机场规模','mae'],
 F31:['month','difference_pp','variant','dot','测试月份','覆盖变化（百分点）'], F32:['domain','mean_pct','','interval','留出域','覆盖率（%）',['ci_low_pct','ci_high_pct']],
 F33:['strategy','proxy_per_100_difference','','dot','策略','相对均匀分配的代理分钟差／百投入'], F34:['budget_per_100','proxy_per_100','strategy','line','每百机会预算（分钟）','代理吸收／百投入'],
 F35:['efficiency','delta','cap_pct','bar','假设效率','代理吸收差／百投入'], F36:['strategy',['50','100','200'],'','bar','策略','按预算比较的代理吸收'],
 F37:['strategy','regret','','bar','策略','遗憾值'], F38:['strategy','入选比例','','dot','策略','月度第一占比'],
 F39:['efficiency','proxy_per_100','strategy','line','假设效率','代理吸收／百投入'], F40:['budget_per_100','使用率','strategy','bar','每百机会预算（分钟）','预算使用比例'],
 F41:['类别','记录数','','bar','匹配类别','键或记录数'], F42:['bts_common','t100_common','','dot','BTS 同键执行班次','T-100 同键执行班次'],
 F43:['airport','difference','metric','dot','机场','产品差值（风：m/s；能见度：m）'], F44:['boardings_rank','minutes_rank','year','dot','FAA 登机量排名','晚到分钟排名'],
 F45:['lon','lat','event_type','dot','经度','纬度'], F46:['来源对照','支持量','单位','bar','来源合约','支持量（见单位）'],
 F48:['strategy',['cap_pct','efficiency','requested_rate','efficiency_proxy','max_share','regret'],'strategy','parallel','情景变量','各轴原量纲'],
 G01:['airport','cum_minutes_share','','line','按负担排序的机场','累计分钟占比'], G02:['airport','rate','','box','机场','源表月晚到率'],
 G03:['year','airport','','heat','年份','机场','rate'], G04:['month_no','year','','heat','月序','年份','rate'],
 G05:['dow','rate','','dot','星期','源表晚到率'], G06:['arrival_pct','departure_pct','','dot','到港晚到率（%）','出港晚到率（%）'],
 G07:['flights','minutes_per_record','','dot','报告记录数','晚到分钟／记录'], G08:['band','flights','','bar','延误等级','有效到港数'],
 G09:['cause','minutes','','bar','报告原因','原因分钟'], G10:['label','flights','','bar','取消原因','取消班次'],
 G11:['opsnet_occurrence_per_1000_operations','bts_departure_late_rate','airport','dot','OPSNET 每千运行事件','BTS 出港晚到率'], G12:['month','difference','','dot','月份','共同键差异'],
 G13:['month','one_to_one_report_share','','line','月份','一对一／报告记录'], G14:['band','excess_pp','domain','dot','计划周转余量（分钟）','差上加差（百分点）'],
 G15:['efficiency','proxy_per_100','strategy','box','假设效率','代理吸收／百投入'], G16:['cap_pct','per_100','strategy','box','假设容量占比','代理吸收／百投入']
};
const names={arrivals_late:'到港晚到',cancellations:'取消',full_index:'全部',fixed_index:'固定覆盖',raw_diff_pp:'原始差',standardized_pp:'组内差',mix_pp:'构成差',edges:'边数',no_tail:'缺机尾',clock_scope:'时钟范围',time_failed:'校验失败',cancelled:'取消',diverted:'备降',other:'其他',p50:'P50',p90:'P90',p95:'P95',rank_total:'总分钟',rank_rate:'晚到率',event_late:'事件',control_late:'对照',same_delta_pp:'同机',other_delta_pp:'异机',excess_pp:'差上加差',model_minus_volume_pp:'强度目标',aligned_minus_volume_pp:'总分钟目标',cap_pct:'容量比例',efficiency:'效率',requested_rate:'请求强度',efficiency_proxy:'代理吸收',max_share:'最大份额',regret:'遗憾值',month:'月份',year:'年份',airport:'机场',carrier:'承运人',strategy:'策略',rule:'规则',tier:'样本层',metric:'指标',domain:'留出域',kind:'类别',slack:'计划余量',gap:'计划间隔',prior_delay:'前序晚到',dep_delay:'后序出港延误',event_type:'事件类型',budget_per_100:'每百机会预算',fraction:'名额比例'};
const palette=['#235481','#a24624','#376b56','#76518c','#806517','#516c86','#65444e'];
const sequential=[[0,'#edf3f9'],[.28,'#cadaee'],[.58,'#739ac1'],[.82,'#395e91'],[1,'#213459']];
const domainNames={year_2025:'2025 固定',year_2026:'2026 跨年',airport:'机场留出',carrier:'承运人留出',joint_2026:'联合留出',airport_split:'机场留出',carrier_split:'承运人留出',uniform:'均匀分配',volume:'按量分配',risk:'按风险分配'};
const scripts=new Map(), datasets=new Map();
const encode=v=>String(v??'').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'})[c]);
const esc=encode;
const number=v=>typeof v==='number'&&Number.isFinite(v);
const value=v=>number(v)?new Intl.NumberFormat('zh-CN',{maximumSignificantDigits:9}).format(v):String(v??'—');
const label=k=>names[k]||k;
const load=src=>{
 if(!scripts.has(src))scripts.set(src,new Promise((resolve,reject)=>{
   const s=document.createElement('script');s.src=src;s.onload=resolve;
   s.onerror=()=>{scripts.delete(src);s.remove();reject(new Error(src));};document.head.append(s);
 }));
 return scripts.get(src);
};
window.registerFigure=(snapshot,id,columns,rows)=>datasets.set(id,{snapshot,columns,rows});

function traces(fid,selected,s,columns){
 const [x,y,g,mode,,,extra]=s, ix=k=>columns.indexOf(k);
 const allY=[y].flat(), rows=selected.map(o=>o.row);
 const series=Object.groupBy(selected,o=>g?String(o.row[ix(g)]??'缺失'):'全部');
 const hover=rs=>rs.map(o=>o.index);
 if(mode==='flow'){
   const left=[...new Set(rows.map(r=>r[ix(x)]))],right=[...new Set(rows.map(r=>r[ix(y)]))];
   const links=selected.filter(o=>o.row[ix(extra)]>0);
   const short=v=>String(v).replace(/^(前序|后序) /,'').replace(' 分钟','');
   return [{type:'sankey',node:{label:[...left.map(short),...right.map(short)],color:[...left.map(()=>palette[0]),...right.map(()=>palette[2])]},link:{source:links.map(o=>left.indexOf(o.row[ix(x)])),target:links.map(o=>left.length+right.indexOf(o.row[ix(y)])),value:links.map(o=>o.row[ix(extra)]),customdata:hover(links),hovertemplate:'前序 %{source.label} 分钟 → 后序 %{target.label} 分钟<br>%{value:,} 条边<extra></extra>'}}];
 }
 if(mode==='parallel'){
   const groups=Object.keys(series);
   const colorscale=palette.slice(0,Math.max(2,Math.min(palette.length,groups.length))).map((c,i,a)=>[i/(a.length-1),c]);
   return [{type:'parcoords',line:{color:rows.map(r=>groups.indexOf(String(r[ix(g)]))),colorscale,showscale:groups.length>1,colorbar:{tickvals:groups.map((_,i)=>i),ticktext:groups,thickness:10}},dimensions:allY.map(k=>({label:label(k),values:rows.map(r=>r[ix(k)])}))}];
 }
 if(mode==='route'){
   const lines=selected.flatMap(o=>[o,o,null]);
   return [{type:'scatter',mode:'lines+markers',name:'起讫航线',x:lines.map((o,i)=>o?.row[ix(i%3===0?x:'d_lon')]),y:lines.map((o,i)=>o?.row[ix(i%3===0?y:'d_lat')]),customdata:lines.map(o=>o?.index),text:lines.map(o=>o?`${o.row[ix('origin')]} → ${o.row[ix('destination')]} · ${value(o.row[ix('minutes')])} 晚到分钟`:''),hovertemplate:'%{text}<extra></extra>',line:{color:palette[0],width:1.2},marker:{size:6}}];
 }
 if(mode==='heat')return [{type:'heatmap',x:rows.map(r=>r[ix(x)]),y:rows.map(r=>r[ix(y)]),z:rows.map(r=>r[ix(extra)]),customdata:hover(selected),hoverongaps:false,colorscale:sequential,xgap:2,ygap:2,colorbar:{title:{text:label(extra)},thickness:12},hovertemplate:'%{x} / %{y}<br>%{z:.5g}<extra></extra>'}];
 let colorIndex=0;
 return Object.entries(series).flatMap(([group,items])=>allY.flatMap((k,j)=>{
   const i=colorIndex++,color=palette[i%palette.length], suffix=g?`${group}${allY.length>1?' · ':''}`:'', name=mode==='calibration'?(group==='raw'?'原始':'校准后')+(j?'频数':'') : suffix+(allY.length>1||!g?label(k):'');
   let ordered=mode==='funnel'?[...items].sort((a,b)=>a.row[ix(x)]-b.row[ix(x)]):items, total=0;
   if(mode==='ecdf'){
     ordered=[...items].sort((a,b)=>a.row[ix(x)]-b.row[ix(x)]);
     total=ordered.reduce((v,o)=>v+(o.row[ix(k)]||0),0);
   }
   let accumulated=0;
   const xs=ordered.map(o=>o.row[ix(x)]);
   const ys=ordered.map(o=>{
     const r=o.row, v=r[ix(k)];
     if(mode==='ecdf'){accumulated+=v;return total?accumulated/total:null;}
     if(mode==='rates'){
       const den=r[ix(fid==='F03'?(j?'records':'arrivals'):(j?'control_n':'event_n'))];return den&&number(v)?100*v/den:null;
     }
     return v;
   });
   const entry={name:name||group,x:xs,y:ys,customdata:hover(ordered),hovertemplate:'%{x}<br>%{y}<extra>%{fullData.name}</extra>',marker:{color,symbol:['circle','diamond','square','triangle-up','cross'][i%5],size:mode==='tiles'?11:6}};
   if(mode==='density'){
     const weights=ordered.map(o=>o.row[ix(extra)]);
     return [{...entry,type:'scattergl',mode:'markers',marker:{size:5,color:weights.map(w=>Math.log10(w)),colorscale:[[0,'#bddbd3'],[1,'#153e56']],showscale:true,colorbar:{title:'log₁₀ 边数',thickness:12}},text:weights.map(value),hovertemplate:'前序 %{x} · 后序 %{y}<br>%{text} 条边<extra>%{fullData.name}</extra>'}];
   }
   if(mode==='box')return [{...entry,type:'box',boxpoints:'outliers',line:{color}}];
   if(mode==='calibration'&&j===1)return [{...entry,type:'bar',xaxis:'x2',yaxis:'y2',width:.041,
     x:ordered.map(o=>(o.row[ix('bin')]+.5)/10),marker:{color:palette[i-1]},opacity:.66,
     text:ordered.map(o=>{const lo=o.row[ix('bin')];return `${lo*10}–${(lo+1)*10}%`;}),
     hovertemplate:'概率分箱 %{text}<br>%{y:,} 个场景<extra>%{fullData.name}</extra>'}];
   if(['bar','stack'].includes(mode))return [{...entry,type:'bar'}];
   const connected=['line','ecdf','step','calibration'].includes(mode)||mode==='funnel'&&j>0;
   const scatter={...entry,type:xs.length>7000&&mode==='dot'?'scattergl':'scatter',mode:connected?(xs.length>150?'lines':'lines+markers'):'markers',connectgaps:false,line:{color,width:2,dash:['solid','dash','dot','dashdot'][i%4],shape:mode==='ecdf'||mode==='step'?'hv':'linear'}};
   if(mode==='interval'||['F23','F33','G14'].includes(fid)&&['excess_pp','proxy_per_100_difference'].includes(k)){
     const bounds=mode==='interval'?ordered.map(o=>extra.map(t=>o.row[ix(t)])):ordered.map(o=>{
       try{return JSON.parse(o.row[ix(fid==='F33'?'paired_month_ci':'ci_pp')]);}catch{return null;}
     });
     scatter.error_y={type:'data',symmetric:false,array:bounds.map((b,i)=>b&&b[1]-ys[i]),arrayminus:bounds.map((b,i)=>b&&ys[i]-b[0]),color,thickness:1,width:3};
   }
   if(mode==='tiles')scatter.marker.symbol=['square','diamond','circle','triangle-up'][i%4];
   return [scatter];
 }));
}

function detailed(fid, data, spec, columns){
 const field=k=>columns.indexOf(k);
 const get=(o,k)=>o.row[field(k)];
 const [x,y,,mode,xTitle,yTitle]=spec;
 const readable=k=>domainNames[k]||k;
 if(['F06','F15','F16','F26'].includes(fid)){
   const ys=data.map(o=>readable(get(o,x))), keys=[y].flat();
   const ranges=data.map(o=>keys.map(k=>get(o,k)));
   const tracks={type:'scatter',mode:'lines',showlegend:false,hoverinfo:'skip',line:{color:'#9aaebf',width:1.55},x:ranges.flatMap(r=>[Math.min(...r),Math.max(...r),null]),y:ys.flatMap(v=>[v,v,null])};
   const points=keys.map((k,i)=>({type:'scatter',mode:'markers',name:label(k),x:ranges.map(r=>r[i]),y:ys,customdata:data.map(o=>o.index),
     marker:{size:9,color:palette[i],symbol:['circle','diamond','triangle-up'][i],line:{color:'white',width:.75}},hovertemplate:'%{y}<br>%{x:.3f}<extra>%{fullData.name}</extra>'}));
   return {traces:[tracks,...points],layout:{xaxis:{title:{text:yTitle}},yaxis:{type:'category',title:{text:''},autorange:'reversed'},height:Math.max(360,ys.length*25+145)}};
 }
 if(['F23','F32','F33','G14'].includes(fid)){
   const key=fid==='F33'?y:fid==='F32'?y:'excess_pp', idx=data.map(o=>o.index);
   const ys=data.map(o=>fid==='F23'?get(o,'domain'):readable(get(o,x)));
   const center=data.map(o=>get(o,key));
   const intervals=data.map(o=>{
     if(fid==='F32')return [get(o,'ci_low_pct'),get(o,'ci_high_pct')];
     try{return JSON.parse(get(o,fid==='F33'?'paired_month_ci':'ci_pp'));}catch{return null;}
   });
   const trace={type:'scatter',mode:'markers',x:center,y:ys,customdata:idx,marker:{size:9,color:palette[0]},
      error_x:{type:'data',symmetric:false,array:intervals.map((b,i)=>b&&b[1]-center[i]),arrayminus:intervals.map((b,i)=>b&&center[i]-b[0]),thickness:1.35,width:4,color:palette[0]},
      text:intervals.map(b=>b?b.map(v=>value(v)).join(' 至 '):'无区间'),hovertemplate:'%{y}<br>%{x:.3f} · [%{text}]<extra></extra>'};
   const shadow=fid==='F23'?['same_delta_pp','other_delta_pp'].map((k,i)=>({type:'scatter',mode:'markers',name:label(k),x:data.map(o=>get(o,k)),y:ys,customdata:idx,marker:{size:8,color:palette[i+1],symbol:i?'square-open':'diamond-open'},hovertemplate:'%{y}<br>%{x:.3f}<extra>%{fullData.name}</extra>'})):[];
   return {traces:[{...trace,name:fid==='F23'?'差上加差':'估计'},...shadow],layout:{xaxis:{title:{text:yTitle}},yaxis:{title:{text:''},type:'category',autorange:'reversed',...(fid==='F23'?{tickmode:'array',tickvals:ys,ticktext:ys}:{})},height:Math.max(360,ys.length*28+156)}};
 }
 if(fid==='F14')return {traces:data.map(o=>({type:'waterfall',name:String(get(o,x)),x:['组内','构成','合计'],measure:['relative','relative','total'],
   y:[get(o,'standardized_pp'),get(o,'mix_pp'),get(o,'raw_diff_pp')],customdata:[o.index,o.index,o.index],connector:{line:{color:'#8fa2b8',dash:'dot'}},
   increasing:{marker:{color:palette[0]}},decreasing:{marker:{color:palette[1]}},totals:{marker:{color:'#263f5e'}},hovertemplate:'%{fullData.name} · %{x}<br>%{y:+.2f} 个百分点<extra></extra>'})),layout:{xaxis:{title:{text:'变化项'}},waterfallmode:'group'}};
 if(fid==='F40'){
   const ys=data.map(o=>`${readable(get(o,'strategy'))} · ${get(o,x)}`), use=data.map(o=>100*get(o,y));
   const common={type:'bar',orientation:'h',y:ys,customdata:data.map(o=>o.index),hovertemplate:'%{y}<br>%{x:.2f}%<extra>%{fullData.name}</extra>'};
   return {traces:[{...common,name:'已投入',x:use,marker:{color:palette[0]}},{...common,name:'未投入',x:use.map(v=>Math.max(0,100-v)),marker:{color:'#DBE5EE',pattern:{shape:'/'}}}],
      layout:{barmode:'stack',xaxis:{title:{text:'名义预算使用率（%）'},range:[0,100]},yaxis:{type:'category',title:{text:''},autorange:'reversed'}}};
 }
 if(['F02','F37','F38','F41','G08','G09','G10'].includes(fid)){
   const ys=data.map(o=>readable(get(o,x))), xs=data.map(o=>get(o,y));
   return {traces:[{type:'scatter',mode:'lines',showlegend:false,hoverinfo:'skip',line:{color:'#a9bacb',width:2},x:xs.flatMap(v=>[0,v,null]),y:ys.flatMap(v=>[v,v,null])},
   {type:'scatter',mode:'markers',x:xs,y:ys,customdata:data.map(o=>o.index),marker:{size:10,color:palette[0]},hovertemplate:'%{y}<br>%{x:.5g}<extra></extra>'}],layout:{showlegend:false,xaxis:{title:{text:yTitle},rangemode:'tozero'},yaxis:{type:'category',title:{text:''},autorange:'reversed'}}};
 }
 return {traces:traces(fid,data,spec,columns),layout:{}};
}

function start(host,fid,data,spec){
 const {columns,rows}=data, mode=spec[3], canvas=host.querySelector('.wb-chart');
 const dataRows=rows.map((row,index)=>({row,index}));
 const filters=[spec[2],...(fid==='F28'?['month']:[]),...(fid==='F34'?['efficiency']:[]),...(fid==='F43'?[]:['airport','month','year','budget_per_100'])];
 const by=host.querySelector('.wb-filters'), status=host.querySelector('.wb-status'), result=host.querySelector('.wb-result');
 const filterControls=new Map();
 for(const field of new Set(filters)){
   const i=columns.indexOf(field);if(i<0)continue;
   const options=[...new Set(rows.map(r=>r[i]).filter(v=>v!==null))].sort((a,b)=>String(a).localeCompare(String(b),'zh-CN',{numeric:true}));
   if(options.length<2||options.length>600)continue;
   const wrapper=document.createElement('label'), select=document.createElement('select');
   const one=['F14','F22','F28','F34','F43','F46','G02'].includes(fid)&&(field===spec[2]||['month','efficiency','airport','metric'].includes(field));
   wrapper.append(field==='year_b'?'比较结束年':label(field),select);if(!one)select.add(new Option('全部',''));
   options.forEach((v,j)=>select.add(new Option(value(v),String(j))));
   if((fid==='F28'&&field==='month')||(fid==='F14'&&field==='year_b'))select.selectedIndex=options.length-1;
   if(fid==='F34'&&field==='efficiency'&&options.includes(.7))select.value=String(options.indexOf(.7));
   by.append(wrapper);filterControls.set(i,{select,options});
 }
 const pageSize=20, prev=host.querySelector('.wb-prev'), next=host.querySelector('.wb-next');
 let subset=[], page=0, selected=null, generation=0;
 function record(index){
   if(!Number.isInteger(index)||!rows[index])return;
   selected=index;result.innerHTML=`<dl>${columns.map((k,i)=>`<div><dt>${esc(label(k))}</dt><dd>${esc(value(rows[index][i]))}</dd></div>`).join('')}</dl>`;
 }
 function list(){
   const part=subset.slice(page*pageSize,(page+1)*pageSize);
   host.querySelector('tbody').innerHTML=part.map(({row,index})=>`<tr><th scope="row"><button type="button" data-row="${index}" aria-label="读取第 ${index+1} 条记录">${index+1}</button></th>${row.map(v=>`<td>${esc(value(v))}</td>`).join('')}</tr>`).join('');
   prev.disabled=!page;next.disabled=(page+1)*pageSize>=subset.length;
   host.querySelector('.wb-pages').textContent=subset.length?`${page*pageSize+1}–${Math.min(subset.length,(page+1)*pageSize)} / ${value(subset.length)}`:'0 条';
 }
 let queue=Promise.resolve();
 function update(){
   const turn=++generation;
   queue=queue.catch(()=>{}).then(async()=>{
   if(!canvas.isConnected||turn!==generation)return;
   subset=dataRows.filter(({row})=>[...filterControls].every(([i,f])=>f.select.value===''||row[i]===f.options[Number(f.select.value)]));
   page=0;list();selected=null;result.textContent='';
   status.textContent=`${value(subset.length)} / ${value(rows.length)} 条源表记录`;
   if(!subset.length){if(canvas.data)Plotly.purge(canvas);canvas.hidden=true;return;}
   canvas.hidden=false;
   const narrow=host.clientWidth<580, xTitle=spec[4], yTitle=spec[5];
   const exhibit=detailed(fid,subset,spec,columns),tracesNow=exhibit.traces;
   const axis={automargin:true,nticks:narrow?5:10,gridcolor:'#e4ebe8',zerolinecolor:'#cddad5',tickfont:{size:narrow?11:12}};
   const showLegend=(tracesNow.length>1||mode==='calibration')&&mode!=='parallel'&&mode!=='flow';
   const layout={height:narrow?420:500,margin:{l:fontMargin(fid,narrow),r:16,t:showLegend?(narrow?75:52):22,b:64},plot_bgcolor:'#fcfdfc',paper_bgcolor:'#fff',font:{family:'Microsoft YaHei, Noto Sans SC, sans-serif',color:'#223841',size:13},legend:{orientation:'h',x:0,y:1.04,yanchor:'bottom',font:{size:narrow?11:12}},showlegend:showLegend,barmode:mode==='stack'?'stack':'group',xaxis:{...axis,title:{text:xTitle},...(mode==='route'||fid==='F45'?{scaleanchor:'y',scaleratio:.8}:{})},yaxis:{...axis,title:{text:yTitle}},hovermode:'closest'};
   if(mode==='funnel')layout.xaxis.type='log';
   if(mode==='calibration'){
     layout.xaxis={...layout.xaxis,anchor:'y',matches:'x2',title:{text:''},tickformat:'.0%',showticklabels:false};
     layout.xaxis2={...axis,anchor:'y2',title:{text:xTitle},tickformat:'.0%',range:[0,1]};
     layout.yaxis={...layout.yaxis,domain:[.35,1],range:[0,1],tickformat:'.0%'};
     layout.yaxis2={...axis,anchor:'x2',domain:[0,.25],title:{text:'场景数'},rangemode:'tozero',tickformat:'~s'};
     layout.bargap=.12;
     tracesNow.unshift({type:'scatter',mode:'lines',x:[0,1],y:[0,1],name:'完全校准',line:{color:'#6A7B8C',dash:'dot',width:1}});
   }
   for(const [k,v] of Object.entries(exhibit.layout))layout[k]=['xaxis','yaxis'].includes(k)?{...layout[k],...v}:v;
   if(mode==='parallel'||mode==='flow'){delete layout.xaxis;delete layout.yaxis;layout.margin={l:18,r:18,t:55,b:24};}
   if(mode==='flow')layout.annotations=[{x:0,y:1.04,xanchor:'left',text:'前序到港（分钟）'},{x:1,y:1.04,xanchor:'right',text:'后序出港（分钟）'}].map(o=>({...o,xref:'paper',yref:'paper',showarrow:false}));
   if(narrow&&mode==='parallel'){canvas.style.minWidth='580px';canvas.parentNode.tabIndex=0;}
   const config={responsive:true,displaylogo:false,scrollZoom:false,modeBarButtonsToRemove:['lasso2d','select2d'],locale:'zh-CN',toImageButtonOptions:{format:'png',filename:fid+'-view',scale:2}};
   await Plotly.react(canvas,tracesNow,layout,config);
   if(canvas.isConnected){canvas.removeAllListeners('plotly_click');canvas.on('plotly_click',e=>record(e.points[0]?.customdata));}
   }).catch(()=>{status.textContent='绘图失败；仍可读取出版图和源表。';});
 }
 by.addEventListener('change',update);
 prev.onclick=()=>{page--;list();};next.onclick=()=>{page++;list();};
 host.querySelector('tbody').onclick=e=>record(Number(e.target.closest('[data-row]')?.dataset.row));
 canvas.addEventListener('keydown',e=>{
   if(e.target!==canvas||!['ArrowLeft','ArrowRight'].includes(e.key)||!subset.length)return;e.preventDefault();
   const i=subset.findIndex(o=>o.index===selected);
   record(subset[Math.max(0,Math.min(subset.length-1,i+(e.key==='ArrowRight'?1:-1)))].index);
 });
 host.querySelector('.wb-export').onclick=()=>{
   const csv='\ufeff'+[columns,...subset.map(o=>o.row)].map(row=>row.map(v=>`"${String(v??'').replaceAll('"','""')}"`).join(',')).join('\r\n');
   const link=document.createElement('a');link.download=`${fid}-${data.snapshot}.csv`;link.href=URL.createObjectURL(new Blob([csv],{type:'text/csv;charset=utf-8'}));link.click();setTimeout(()=>URL.revokeObjectURL(link.href),2000);
 };
 host.querySelector('thead').innerHTML=`<tr><th scope="col">行号</th>${columns.map(k=>`<th scope="col">${esc(label(k))}</th>`).join('')}</tr>`;
 update();
}
function fontMargin(fid,narrow){return ['F08','F17','F25','F30','G03'].includes(fid)?100:narrow?43:53;}
window.FigureWorkbench={mount:async(host,id,snapshot)=>{
 if(!host||!specs[id])return;
 try{
   await Promise.all([load('assets/plotly.min.js'),datasets.has(id)?null:load(`figure-data/${id}.js`)]);
   if(!host.isConnected)return;
   const data=datasets.get(id);
   if(!data||data.snapshot!==snapshot)throw new Error('incompatible snapshot');
   host.innerHTML=`<div class="wb-filters"></div><p class="wb-status" role="status">读取源表…</p><div class="wb-canvas"><div class="wb-chart" tabindex="0" aria-label="${id} 图表数据，使用左右箭头逐行读取"></div></div><div class="wb-result" aria-live="polite"></div><div class="file-actions"><button type="button" class="wb-export">导出筛选 CSV</button></div><details><summary>核对源表记录</summary><div class="tablewrap" tabindex="0"><table><thead></thead><tbody></tbody></table></div><div class="wb-nav"><button type="button" class="wb-prev" aria-label="上一页">←</button><span class="wb-pages"></span><button type="button" class="wb-next" aria-label="下一页">→</button></div></details>`;
   start(host,id,data,specs[id]);
 }catch{if(host.isConnected)host.textContent='交互数据未能载入；可打开出版图或下载源表。';}
}};
})();
