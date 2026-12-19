'use strict';
const blankProfile={name:'',description:'',audience:'',market:'',language:'',goal:'',cta:'',site:'',restrictions:'',competitors:[],hashtags:[],topics:[{keyword:'',pain:'',action:'',result:'',proof:''}]};
const $=id=>document.getElementById(id);
const esc=v=>String(v).replaceAll('&','&amp;').replaceAll('<','&lt;').replaceAll('>','&gt;').replaceAll('"','&quot;');
const tabs=[...document.querySelectorAll('nav button')],views=[...document.querySelectorAll('.view')];
let product,raw='',run,chosen=0;
function notice(msg=''){$('error').textContent=msg}
function go(i){
  tabs.forEach((t,k)=>{t.setAttribute('aria-pressed',k===i);views[k].hidden=k!==i});
  notice();
}
tabs.forEach((b,i)=>b.onclick=()=>go(i));
function download(file,value){
  const link=document.createElement('a'),url=URL.createObjectURL(new Blob([value],{type:'text/plain;charset=utf-8'}));
  link.href=url;link.download=file;link.click();setTimeout(()=>URL.revokeObjectURL(url),2000);
}
function json(file,x){download(file,JSON.stringify(x,null,2))}
function selectIdea(i){
  chosen=i;
  const x=run.ideas[i];
  [...$('cards').children].forEach((b,j)=>b.setAttribute('aria-pressed',i===j));
  $('script').innerHTML='<div class="row"><h2>'+esc(x.label)+'</h2><small>9:16 &nbsp; / &nbsp; 15 секунд</small></div>'+
    '<p class="hint">'+esc(x.direction)+'</p><div class="hero"><div class="eyebrow">Два начала · 0–3 секунды</div>'+
    x.variants.map((v,i)=>'<div class="hook"><i>'+(i?'B':'A')+'</i>'+esc(v.hook)+'</div>').join('')+'</div>'+
    x.storyboard.slice(1).map(([t,s])=>'<div class="phase"><b>'+t+'</b><span>'+esc(s)+'</span></div>').join('')+
    '<div class="proof"><b>Что показать в кадре</b>'+esc(x.topic.proof)+'</div>'+
    '<div class="row"><button class="solid" id="brief">Скачать ТЗ на пару ↓</button><small>'+(run.avatar?'С ведущим':'Без ведущего')+' · '+(run.platform==='tiktok'?'TikTok':'Reels')+'</small></div>'+
    '<details><summary>Озвучка и подписи</summary>'+x.variants.map(v=>'<p><b>'+v.id+'</b><br>'+esc(v.voice)+'</p><p>'+esc(v.caption)+'</p>').join('')+
    '<p>До съёмки проверьте длину реплик и обещания. Одинаковую основную часть используйте в обеих версиях.</p></details>';
  $('brief').onclick=()=>download('brief-'+x.variants[0].id+'.md',Studio.brief(run,x));
}
function draw(p,csv){
  const next=Studio.plan(p,csv,$('channel').value,$('avatar').checked);
  product=p;raw=csv;run=next;
  tabs[0].disabled=tabs[1].disabled=$('session').disabled=false;
  $('name').textContent=p.name;$('about').textContent=p.description;
  $('mode').textContent=p.demo===true?'Учебные данные':'Черновик';
  $('market').textContent='Рынок '+p.market+' · Язык '+p.language+'  ·  '+p.goal;
  $('count').textContent='Темы для теста · '+run.ideas.length;
  $('countNote').textContent='Варианты роликов · '+run.ideas.length*2;
  $('cards').replaceChildren();
  run.ideas.forEach((x,i)=>{
    const button=document.createElement('button');button.className='option';
    button.innerHTML='<div class="row"><span class="num">'+String(i+1).padStart(2,"0")+' / '+esc(x.label)+'</span><strong>'+(x.lift===null?'—':x.lift.toFixed(2)+'×')+'</strong></div><h3>'+esc(x.topic.pain)+'</h3><p>'+esc(x.tag)+' · '+esc(x.topic.keyword)+'</p>';
    button.onclick=()=>{selectIdea(i);if(innerWidth<801)$('script').scrollIntoView({block:'start'})};
    $('cards').append(button);
  });
  $('tags').innerHTML=p.competitors.map(c=>'<span class="pill">'+esc(c)+'</span>').join('')||'Конкуренты пока не указаны.';
  $('included').textContent='Подходящих строк для '+(run.platform==='tiktok'?'TikTok':'Reels')+' — '+run.used+' из '+run.total+'.';
  $('evidence').innerHTML=run.ideas.map(x=>'<div class="proof"><b>'+esc(x.topic.keyword)+' · '+x.label+'</b>'+x.tag+
    x.sample.map(r=>'<p class="hint">'+esc(r.creator)+' · '+esc(r.post_id)+' · '+esc(r.views)+' / '+esc(r.baseline_median)+' = '+(r.views/r.baseline_median).toFixed(2)+'×<br>'+esc(r.source)+'</p>').join('')+'</div>').join('');
  selectIdea(0);notice();
}
function apply(p,source=''){
  draw(p,source);$('json').value=JSON.stringify(p,null,2);go(0)
}
function tryRun(fn){try{fn()}catch(e){notice(e.message)}}
$('edit').onclick=()=>go(2);$('why').onclick=()=>go(1);
$('apply').onclick=()=>tryRun(()=>apply(JSON.parse($('json').value)));
$('profile').onclick=()=>tryRun(()=>json('product.json',Studio.validate(JSON.parse($('json').value))));
$('sample').onclick=()=>download('observations.csv',Studio.columns.join(',')+'\n');
$('blank').onclick=()=>json('product.json',blankProfile);
$('session').onclick=()=>json('campaign.json',run);
function reset(){
  product=run=undefined;raw='';chosen=0;
  $('channel').selectedIndex=0;$('avatar').checked=false;
  tabs[0].disabled=tabs[1].disabled=$('session').disabled=true;
  $('json').value=JSON.stringify(blankProfile,null,2);
  $('name').textContent='Выберите продукт';
  $('market').textContent='Новый проект';$('mode').textContent='Бриф';
  $('about').textContent='Загрузите профиль JSON или заполните его ниже.';
  for(const id of ['cards','script','tags','evidence','included'])$(id).replaceChildren();
  go(2);
}
$('reset').onclick=reset;
$('clear').onclick=()=>draw(product,'');
$('channel').onchange=()=>product&&draw(product,raw);
$('avatar').onchange=()=>{if(!run)return;run.avatar=$('avatar').checked;selectIdea(chosen)};
for(const [button,id] of [['import','file'],['loadcsv','signals']]){
  $(button).onclick=()=>$(id).click();
  $(id).onchange=async e=>{
    const f=e.target.files[0];if(!f)return;
    const target=product;e.target.value='';
    try{
      const text=(await f.text()).replace(/^\uFEFF/,'');
      if(id==='file')apply(JSON.parse(text));
      else if(target===product)draw(product,text)
    }catch(e){notice(e.message)}
  };
}
const pipeline=[
 ['Бриф продукта','Владелец','Задайте аудиторию, рынок, целевое событие и ограничения в Markdown или загрузите профиль JSON.'],
 ['Профиль и цель','Codex','Оформите ситуации, доказательства и разрешённые материалы в product.json.'],
 ['Спрос и конкуренты','По выбору','Используйте локальные данные. Внешний поиск включайте только для подходящего рынка.'],
 ['Видео конкурентов','Замеры проекта','Сохраните дату, источник и счётчики каждого поста отдельно для TikTok и Instagram Reels.'],
 ['Рейтинг и хуки','Рейтинг и Codex','Сравните просмотры по площадкам и разберите доступные кадры. Конверсия конкурентов неизвестна.'],
 ['План и сценарии','Codex и Python','Подготовьте два хука на сюжет, общую демонстрацию, подписи и время публикации.'],
 ['Голос и аватар','По выбору','Выберите запись или синтез речи. При желании добавьте ведущего из разрешённых материалов.'],
 ['Монтаж MP4','Production Engine','Соберите сцены, звук, субтитры и обложку по готовому рецепту.'],
 ['Оценка от 8/10','Локальная LLM и OCR','В согласование попадают только проверенные версии без технических блокировок.'],
 ['Согласование','Владелец','Посмотрите ролик в календаре и согласуйте версию либо верните её с комментарием.'],
 ['Публикация','По подключению','Подключите каналы и подтвердите каждое задание. Локальный план сам по себе не отправляется.'],
 ['Продажи и пересмотр','По расписанию','Сверьте заказы по коду публикации. Агент обновит порядок свободных сюжетов по подтверждённым продажам и динамике конкурентов.']
];
$('flow').innerHTML=pipeline.map(([name,state,body],i)=>'<article class="panel"><div class="row"><span class="num">'+String(i+1).padStart(2,"0")+'</span><span class="pill">'+state+'</span></div><h3>'+name+'</h3><p>'+body+'</p></article>').join('');
reset();

