// SPDX-License-Identifier: MIT
import {readFileSync} from 'node:fs';
import {runInNewContext} from 'node:vm';
import {test} from 'node:test';
import assert from 'node:assert/strict';

const app = readFileSync(new URL('../docs/sampler-ui/app.js',import.meta.url),'utf8');
const part = (a,b)=>app.slice(app.indexOf(a),app.indexOf(b,app.indexOf(a)));
const source = part('function command(payload','async function sendCommand(')
  + part('function togglePreview(','function previewFileLabel(')
  + part('function padCard(','function openPadRenameDialog(')
  + part('function assignSampleToPad(','function filesHeading(');

function setup() {
  const sent=[];
  let release;
  const held = new Promise(resolve=>{release=resolve;});
  const context={
    state:{tapPreview:true},PREVIEW:false,activePreview:null,previewQueue:Promise.resolve(),
    selectedPad:0,selectedBeatPad:0,renderBeat(){},renderSamples(){},$(){},
    el:(tag,attrs,...children)=>({attrs,children,addEventListener(){}}),
    showAssignmentProgress:(_,fn)=>fn(),updatePreviewControls(){},
    status:msg=>assert.fail(msg),
    async previewRequest(payload){
      sent.push(payload);
      if (sent.length===1) await held;
      return {started:true,playing:false};
    },
    async sendCommand(payload){sent.push(payload);}
  };
  runInNewContext(source,context);
  return {context,sent,release};
}

for (const target of ['sample','beat']) {
  test(target+' · display order never changes preview or assignment index',async()=>{
    const {context,sent,release}=setup();
    release();
    for(let pad=0;pad<12;pad++){
      const label=(2-Math.floor(pad/4))*4+pad%4+1;
      const card=context.padCard({pad,label,name:'Pad '+label,frames:32000},target);
      assert.equal(card.children[0].children[0],'P'+label);
      card.attrs.onclick();
      await context.previewQueue;
      assert.equal(sent.at(-1).action,'previewPad');
      assert.equal(sent.at(-1).pad,pad);
      assert.equal(sent.at(-1).target,target);
      await context.assignSampleToPad('/sampler/samples/'+label+'.wav',target,pad);
      assert.equal(sent.at(-1).pad,pad);
      assert.equal(sent.at(-1).action,'assignSample');
    }
  });
}
test('wait for pending preview and stop before assigning another WAV',async()=>{
  const {context,sent,release}=setup();
  context.togglePreview('sample:pad:8',{action:'previewPad',pad:8});
  await Promise.resolve();
  const assign=context.assignSampleToPad('/sampler/samples/new.wav','sample',9);
  assert.equal(sent.length,1);
  release();
  await assign;
  assert.deepEqual(sent.map(p=>p.action),['previewPad','stopFilePreview','assignSample']);
  assert.equal(context.activePreview,null);
  assert.equal(sent[2].pad,9);
});

test('same name in another directory does not confirm assignment',async()=>{
  let polls=0;
  const file='/sampler/samples/b/kick.wav';
  const context={state:{},sleep:async()=>{},previewFileName:()=> 'kick',
    request:async()=>({json:()=>({pads:[{pad:8,frames:100,name:'kick',
      file:++polls===1?'/sampler/samples/a/kick.wav':file}]})})};
  runInNewContext(part('async function waitForCommandApplied(','async function showAssignmentProgress('),context);
  assert.equal(await context.waitForCommandApplied({action:'assignSample',pad:8,file}),true);
  assert.equal(polls,2);
});

const commandSource = part('async function waitForCommandApplied(', 'async function showAssignmentProgress(')
  +part('async function sendCommand(', 'async function refresh(');
function padTransport({legacy=false,beat=false,drop=false,error='',timeout=false}={}) {
  let time=0,posted,polls=0,reads=0,posts=0,rendered;
  const state={commandRevision:1,beat:{padRevision:0},...(legacy?{}:{padRequest:1})};
  const env={state,PREVIEW:false,previewId:1,loopEventsDraft:null,Date:{now:()=>time},sleep:async ms=>{time+=ms;},
    status(){},renderSamples:()=>{rendered=env.state.pads[0].file;},renderBeat:()=>{rendered=env.state.beat.pads[0].file;},
    async request(url,opts){
      if (url==='/api/sampler/command') {
        posts++;
        posted=JSON.parse(opts.body);
        if (drop) throw new TypeError('Failed to fetch');
        return;
      }
      if (url.endsWith('?padRequest=1')) {
        polls++;
        if (polls===1) throw new TypeError('Failed to fetch');
        return {json:()=>({id:timeout || time<4800 ? 1 : posted.padRequest})};
      }
      assert.equal(url,'/api/sampler/state?compact=1');
      reads++;
      if (reads===1) throw Object.assign(new Error('state unavailable'),{httpStatus:503});
      const applied=time>=4800;
      const pads=[{pad:3,frames:100,file:applied?posted.file:'old.wav'}];
      return {json:()=>({commandRevision:applied?2:1,padRequest:posted.padRequest,padError:error,
        pads,beat:{pads,padRevision:applied?1:0}})};
    }};
  runInNewContext(commandSource,env);
  const run=()=>env.sendCommand({action:'assignSample',pad:3,file:'/sampler/samples/snare.wav',target:beat?'beat':'sample'},true);
  return {run,stats:()=>({time,posted,reads,polls,posts,rendered})};
}

for (const opts of [{drop:true},{legacy:true},{beat:true}]) {
  test('Pad status recovers after transient errors without repeating assignment '+JSON.stringify(opts),async()=>{
    const {run,stats}=padTransport(opts);
    await run();
    const {time,posted,reads,polls,posts,rendered}=stats();
    assert.equal(posts,1);
    assert.equal(rendered,posted.file);
    assert.ok(time>=4800);
    if (opts.legacy) assert.equal(polls,0);
    else { assert.ok(polls>1); assert.equal(reads,2); assert.notEqual(posted.padRequest,1); }
  });
}
test('Pad errors carry the actual device reason and stale IDs time out',async()=>{
  const failed=padTransport({error:'No memory'});
  await assert.rejects(failed.run(),/No memory/);
  const stalled=padTransport({timeout:true});
  await assert.rejects(stalled.run(),/not confirmed/);
  assert.equal(stalled.stats().posts,1);
  assert.equal(stalled.stats().reads,0);
});
