// Read only cuts eligible for review. No social accounts or calendar mutations.
import {catalog} from '../calendar/calendar.mjs';
import {basename,dirname,resolve} from 'node:path';
const product=resolve(process.argv[2]);
const {items,warnings}=catalog(dirname(product),undefined,basename(product));
const cuts=items.filter(v=>v.brand===basename(product)).map(
  ({run,title,variant,hook,digest,audit,campaign})=>({run,title,variant,hook,digest,score:audit.score,campaign}));
console.log(JSON.stringify({cuts,warnings:warnings.filter(s=>s.startsWith(basename(product)+' '))}));

