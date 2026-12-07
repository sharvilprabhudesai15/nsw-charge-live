'use strict';
// Display conversion only. Original UTC payloads remain unchanged.
window.EV_TIME=(()=>{
 const zone='Australia/Sydney';
 const partsFormat=new Intl.DateTimeFormat('en-AU',{timeZone:zone,year:'numeric',month:'2-digit',day:'2-digit',hour:'2-digit',minute:'2-digit',second:'2-digit',hourCycle:'h23',timeZoneName:'short'});
 function parts(value){
  if(!value)return null;
  let text=String(value).trim().replace(' ','T');
  if(!/(Z|[+-]\d{2}:?\d{2})$/i.test(text))text+='Z';
  const date=new Date(text);
  if(Number.isNaN(date.getTime()))return null;
  return Object.fromEntries(partsFormat.formatToParts(date).map(p=>[p.type,p.value]));
 }
 function plot(value){const p=parts(value);return p?`${p.year}-${p.month}-${p.day}T${p.hour}:${p.minute}:${p.second}`:null;}
 function label(value){const p=parts(value);return p?`${p.day}/${p.month}/${p.year} ${p.hour}:${p.minute}:${p.second} ${p.timeZoneName}`:'No event received';}
 return {plot,label,zone};
})();
