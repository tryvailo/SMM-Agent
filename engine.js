'use strict';
// Shared deterministic planning logic for the local page and the command line.
const Studio = (() => {
  const fields = ['name','description','audience','market','language','goal','cta'];
  const topicFields = ['keyword','pain','action','result','proof'];
  const columns = 'platform,market,creator,post_id,topic,format,placement,age_hours,views,baseline_median,baseline_n,source'.split(',');
  const formats = {
    pov:['Ситуация из жизни','Начните с момента, когда герой замечает проблему.'],
    demo:['Демонстрация','Покажите крупно одно действие и его результат.'],
    before_after:['До и после','Один ракурс, два состояния. На склейке меняется только результат.']
  };
  const key = s=>String(s).trim().toLowerCase();
  const filled = s=>typeof s==='string' && s.trim().length>0;
  function validate(p) {
    for (const f of fields) if(!filled(p?.[f])) throw Error('Заполните поле '+f);
    if (!['ru','en'].includes(p.language)) throw Error('Язык ролика — ru или en');
    if(!Array.isArray(p.competitors)||p.competitors.some(x=>!filled(x))) throw Error('Поле competitors должно быть списком названий.');
    if(!Array.isArray(p.topics)||!p.topics.length) throw Error('Добавьте хотя бы одну ситуацию в topics.');
    const seen=new Set();
    for (const [i,t] of p.topics.entries()) {
      for (const f of topicFields) if(!filled(t?.[f])) throw Error('Ситуация '+(i+1)+' — заполните '+f);
      if(seen.has(key(t.keyword))) throw Error('Повтор темы '+t.keyword);
      seen.add(key(t.keyword));
    }
    if(p.site!=null&&typeof p.site!=='string')throw Error('Укажите сайт строкой или оставьте пустым.');
    for(const f of ['hashtags','ocrAliases','excludedDomains']){
      if(p[f]!=null&&(!Array.isArray(p[f])||!p[f].every(filled)))throw Error('Поле '+f+' должно быть списком строк.');
    }
    return p;
  }
  function csv(text) {
    if(!text.trim())return [];
    const rows=[]; let row=[],s='',quoted=false;
    for(let i=0;i<text.length;i++){
      const c=text[i];
      if(c==='"'){
        if(quoted&&text[i+1]==='"'){s+='"';i++}
        else quoted=!quoted;
      } else if(!quoted&&(c===','||c==='\n')){
        row.push(s.trim());s='';
        if(c==='\n'){if(row.some(Boolean))rows.push(row);row=[]}
      }else s+=c;
    }
    if(quoted)throw Error('Незакрытые кавычки в CSV.');
    row.push(s.trim());if(row.some(Boolean))rows.push(row);
    const header=rows.shift()||[];
    if(columns.some(c=>!header.includes(c))||new Set(header).size!==header.length)throw Error('Проверьте заголовок CSV по шаблону.');
    return rows.map((cells,i)=>{
      if(cells.length!==header.length) throw Error('В строке '+(i+2)+' неверное число столбцов.');
      return Object.fromEntries(header.map((k,j)=>[k,cells[j]]));
    });
  }
  const median=nums=>{const a=nums.slice().sort((x,y)=>x-y);return (a[Math.floor(a.length/2)]+a[Math.floor((a.length-1)/2)])/2};
  function plan(product,raw='',platform='tiktok',avatar=true) {
    const p=validate(product), rows=csv(raw);
    if(!['tiktok','reels'].includes(platform))throw Error('Выберите tiktok или reels.');
    const unique=new Map();
    for(const r of rows){
      if(key(r.platform)!==platform || key(r.market)!==key(p.market) || !r.post_id) continue;
      unique.set(r.post_id,r);
    }
    const eligible=[...unique.values()].filter(r=>r.placement==='organic'&&Number(r.age_hours)===72&&
      p.competitors.some(c=>key(c)===key(r.creator))&&p.topics.some(t=>key(t.keyword)===key(r.topic))&&
      Object.hasOwn(formats,r.format)&&r.source&&(p.demo===true||/^https?:\/\/\S+$/i.test(r.source))&&
      ['views','baseline_median','baseline_n'].every(k=>r[k]!==''&&Number.isFinite(Number(r[k]))&&Number(r[k])>=0)&&
      Number(r.baseline_n)>=10&&Number(r.baseline_median)>0&&Number.isFinite(r.views/r.baseline_median));
    const ideas=p.topics.map((t,i)=>{
      const candidates=Object.keys(formats).map(format=>{
        const sample=eligible.filter(r=>key(r.topic)===key(t.keyword)&&r.format===format);
        const authors=[...new Set(sample.map(r=>key(r.creator)))];
        const ratios=authors.map(c=>median(sample.filter(r=>key(r.creator)===c).map(r=>r.views/r.baseline_median)));
        return {format,sample,authors:authors.length,support:ratios.filter(n=>n>=1.5).length,lift:ratios.length?median(ratios):null};
      });
      const rank=(a,b)=>b.support-a.support||(b.lift??-1)-(a.lift??-1);
      const top=candidates.filter(c=>c.authors).sort(rank)[0]||candidates[i%3];
      const f=top.lift===null?Object.keys(formats)[i%3]:top.format;
      const a=t.pain.trim().replace(/[.!]+$/,'');
      const b=t.result.trim().replace(/[.!]+$/,'');
      const hooks=[a,b];
      const storyboard=[
        ['0–3 с','A / '+hooks[0]+'  ·  B / '+hooks[1]],
        ['3–9 с',t.action],['9–12 с','Титр — '+t.result],['12–15 с',p.cta]
      ];
      const tag=top.support>=2?'Повтор у нескольких авторов':top.support===1?'Сигнал одного автора':top.lift===null?'Своя гипотеза':'Слабый сигнал';
      return {...top,format:f,label:formats[f][0],direction:formats[f][1],tag,topic:t,storyboard,
        variants:hooks.map((hook,j)=>({id:platform+'-'+(i+1)+(j?'b':'a'),hook,voice:[hook,t.action,p.cta].map(s=>/[.!?…]$/.test(s)?s:s+'.').join(' '),caption:hook+' · '+p.name+' · '+p.cta}))};
    });
    ideas.sort((a,b)=>b.support-a.support||(b.lift??1)-(a.lift??1));
    return {product:p,platform,avatar,stage:'draft',total:rows.length,used:eligible.length,ideas};
  }
  function brief(run,x){
    const p=run.product;
    return ['# '+p.name+' / '+x.topic.keyword, p.demo===true?'УЧЕБНЫЕ ДАННЫЕ':'Черновик для проверки',
      p.description, p.audience+' · '+p.market+' · '+p.language+' · '+run.platform,
      'Цель — '+p.goal, 'Ограничения — '+(p.restrictions||'уточнить перед выпуском'),
      '## Почему этот формат',x.label+' · '+x.tag,x.direction,
      ...x.sample.map(s=>'• '+s.creator+' / '+s.post_id+' / '+(s.views/s.baseline_median).toFixed(2)+'× / '+s.source),
      '## План съёмки','9:16 · 1080 × 1920 · 15 с · '+(run.avatar?'Ведущий в углу на обеих версиях':'Только видеоряд и голос'),
      ...x.storyboard.map(pair=>pair.join(' — ')),'Доказательство в кадре — '+x.topic.proof,
      ...x.variants.flatMap(v=>['## '+v.id,'Голос — '+v.voice,'Подпись — '+v.caption]),
      '## Проверка','Сравнить первые три секунды. Остальные кадры, голос после вступления, длительность и CTA оставить одинаковыми. Проверить длину реплик на слух, факты, права на материалы, титры и маркировки.',
      'До согласования не публиковать. Добавить уникальный код кампании к ID варианта. Замерить удержание через 24 ч, переходы через 72 ч, просмотры через 7 дней и целевые действия за 30 дней на 1 000 просмотров. Неизвестные источники учитывать отдельно.'].join('\n\n');
  }
  return {plan,brief,csv,validate,columns};
})();
if(typeof module!=='undefined')module.exports=Studio;
