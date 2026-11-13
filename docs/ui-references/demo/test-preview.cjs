/* Dependency-free DOM-shell verification of browser-only reference behavior.
 * Runs in Node without a live Nextcloud server and without browser automation. */
const fs=require('node:fs');
const path=require('node:path');
const assert=require('node:assert/strict');
const vm=require('node:vm');
const script=fs.readFileSync(path.join(__dirname,'preview.js'),'utf8');
const app={innerHTML:'',listeners:{},addEventListener(type,fn){this.listeners[type]=fn;}};
const modalRoot={innerHTML:'',querySelector(){return {focus(){}}},contains(){return true}};
const fakeFields={'item-name':{value:'',focus(){},setSelectionRange(){}},'item-qty':{value:''},'item-unit':{value:'Stk'},'matches':{classList:{toggle(){}},innerHTML:''},'inline-qty':{value:''},'inline-unit':{value:'Stk'},'store-filter':{value:'all'},'login-result':{innerHTML:''},'server-url':{value:'https://cloud.beispiel.de'}};
const events={};let locationHash='';let timerId=0;const timers=new Map();
const location={search:'',get hash(){return locationHash},set hash(value){locationHash=value;events.hashchange?.()}};
const store=new Map();const document={body:{dataset:{page:'start'},append(){}},documentElement:{dataset:{}},getElementById(id){if(id==='app')return app;if(id==='modal-root')return modalRoot;return fakeFields[id]||null},createElement(){return {className:'',listeners:{},children:[],setAttribute(){},append(...x){this.children.push(...x)},addEventListener(e,fn){this.listeners[e]=fn},remove(){},set textContent(v){this.text=v}}},addEventListener(type,fn){events['doc:'+type]=fn}};
const window={location,addEventListener(type,fn){events[type]=fn},prompt(){return null},confirm(){return true}};
const mock={console,location,document,window,URL,URLSearchParams,Math,Date,Number,String,Map,Set,RegExp,JSON,Array,Object,Boolean,encodeURIComponent,decodeURIComponent,localStorage:{getItem(k){return store.get(k)||null},setItem(k,v){store.set(k,v)}},setTimeout(fn,ms){let id=++timerId;timers.set(id,{fn,ms});return id},clearTimeout(id){timers.delete(id)},matchMedia(){return {matches:false,addEventListener(){}}},structuredClone};
vm.createContext(mock);vm.runInContext(script,mock,{timeout:5000});
function nav(page,id=''){location.hash='#'+page+(id?'/'+id:'')}
function click(action,id='',value='',name=''){let obj={dataset:{action,id,value,name}};app.listeners.click({target:{closest(query){if(query==='[data-action]')return obj;return null;}},preventDefault(){}})}
function clickNav(page,id=''){let obj={dataset:{go:page,id}};app.listeners.click({target:{closest(query){if(query==='[data-go]')return obj;return null;}},preventDefault(){}})}
function tick(ms){for(const [id,t] of [...timers])if(t.ms===ms){timers.delete(id);t.fn();}}
function test(){
 assert.match(app.innerHTML,/Korbiva/);assert.match(app.innerHTML,/Aktueller Einkauf/);assert.match(app.innerHTML,/Allgemeine Liste/);assert.match(app.innerHTML,/Deine Geschäfte/);
 assert.equal((app.innerHTML.match(/class="store-card /g)||[]).length,3);
 assert.match(app.innerHTML,/Lidl/);assert.match(app.innerHTML,/Rewe/);assert.match(app.innerHTML,/dm/);
 clickNav('prepare','lidl');assert.match(app.innerHTML,/VORBEREITEN/);assert.match(app.innerHTML,/INTELLIGENTE VORSCHLÄGE/);
 const chips=(app.innerHTML.match(/class="chip"/g)||[]).length;assert.equal(chips,6);
 click('suggest','','','Honig');assert.match(app.innerHTML,/Artikel hinzufügen/);
 fakeFields['item-name'].value='Honig';fakeFields['item-qty'].value='';fakeFields['item-unit'].value='Stk';app.listeners.submit({target:{id:'add-form'},preventDefault(){}});
 assert.match(app.innerHTML,/Honig/);assert.match(app.innerHTML,/Menge offen/);
 clickNav('shop','lidl');assert.match(app.innerHTML,/EINKAUFEN/);assert.match(app.innerHTML,/Milch/);assert.match(app.innerHTML,/3 l/);
 const qtyBefore=(app.innerHTML.match(/Milch/g)||[]).length;assert(qtyBefore>=1);
 click('toggle-purchase','milch');assert.match(app.innerHTML,/Vorgemerkt/);
 click('toggle-purchase','milch');assert.doesNotMatch(app.innerHTML,/Vorgemerkt/);
 click('toggle-purchase','milch');tick(2000);assert.match(app.innerHTML,/Einkaufswagen · 1 Artikel/);
 click('toggle-cart');assert.match(app.innerHTML,/Tippen: Kauf rückgängig/);
 click('open-finish');assert.match(modalRoot.innerHTML,/Einkauf abschließen/);assert.match(modalRoot.innerHTML,/Offene Artikel bleiben auf ihren Listen/);
 click('confirm-finish');assert.match(app.innerHTML,/Abgeschlossene Einkäufe/);
 nav('history');assert.match(app.innerHTML,/Geschäft/);assert.match(app.innerHTML,/Lidl/);
 const saved=JSON.parse(store.get('korbiva-ui-demo-v2'));
 assert.equal(saved.activeTrip,null);const recent=saved.archives.find(x=>x.purchases.some(p=>p.name==='Milch'));
 assert(recent);
 clickNav('details',recent.id);assert.match(app.innerHTML,/wiederherstellen/);
 click('open-restore',recent.id);assert.match(modalRoot.innerHTML,/gleiche gemeinsame Einkaufssitzung/);
 click('confirm-restore',recent.id);assert.match(app.innerHTML,/Einkaufswagen · 1 Artikel/);
 clickNav('shop','rewe');nav('start');assert.equal((app.innerHTML.match(/class="active-banner/g)||[]).length,2);
 nav('settings');assert.match(app.innerHTML,/System/);assert.match(app.innerHTML,/Dunkel/);
 click('theme','','dark');assert.equal(document.documentElement.dataset.theme,'dark');
 nav('login');assert.match(app.innerHTML,/Login Flow v2/);assert.match(app.innerHTML,/Mit Nextcloud anmelden/);
 for(const n of ['index','vorbereiten','einkaufen','verlauf','einkaufsdetails','einstellungen','anmelden']){
  const html=fs.readFileSync(path.join(__dirname,n+'.html'),'utf8');assert.match(html,/<html lang="de">/);assert.match(html,/src="preview\.js"/);assert.match(html,/href="design\.css"/);
 }
 console.log('PASS: 7 HTML files, navigation, 6 chips, add, group buying, 2s Undo, cart, finish, history, restore, theme, login mock');
}
try{test();}catch(e){console.error(e.stack);process.exit(1)}