// SPDX-License-Identifier: MIT
import {readFileSync} from 'node:fs';
import {runInNewContext} from 'node:vm';
import {test} from 'node:test';
import assert from 'node:assert/strict';

const source = readFileSync(new URL('../docs/sampler-ui/app.js', import.meta.url), 'utf8');
const part = (from, to) => source.slice(source.indexOf(from), source.indexOf(to));
const commands = part('async function waitForCommandApplied(', 'async function showAssignmentProgress(')
  + part('async function sendCommand(', 'async function refresh(');

for (const action of ['loadKit', 'saveKit']) {
  for (const compactStatus of [true, false]) {
    test(action + (compactStatus ? ' checks revision only until complete' : ' supports older firmware'), async () => {
      let polls = 0, snapshots = 0, reused = false;
      const context = {
        PREVIEW:false, state:{kit:{revision:7, compactStatus}},
        status() {}, sleep:async () => {}, refresh:async reuse => { reused = reuse; },
        async request(path) {
          if (path === '/api/sampler/command') return;
          if (path === '/api/sampler/state?kit=1') {
            assert.ok(compactStatus);
            return {json:() => ({revision:++polls === 3 ? 8 : 7})};
          }
          assert.equal(path, '/api/sampler/state?compact=1');
          if (compactStatus) assert.equal(polls, 3);
          snapshots++;
          return {json:() => ({kit:{revision:8}})};
        },
      };
      await runInNewContext(commands + '\nsendCommand({action:"' + action + '"},true)', context);
      assert.equal(snapshots, 1);
      assert.equal(reused, true);
    });
  }
}

for (const target of ['sample','beat']) {
  test(target + ' kit: slow SD save and lost responses do not repeat the POST',async ()=>{
    let now=0, posts=0;
    const file='/sampler/kits/sub/Loop.ktkit';
    const context={
      PREVIEW:false, state:{kit:{revision:7,compactStatus:true}}, Date:{now:()=>now},
      sleep:async ms=>{now+=ms;}, status(){}, refresh:async()=>{},
      async request(path) {
        if (path==='/api/sampler/command') { posts++; throw new Error('Failed to fetch'); }
        if (now===500) throw new Error('Connection lost');
        if (path.endsWith('?kit=1')) return {json:()=>({revision:now>=45000?8:7})};
        return {json:()=>({kit:{revision:8,[target+'File']:file}})};
      },
      payload:{action:'saveKit',file,target}
    };
    await runInNewContext(commands+'\nsendCommand(payload,true)',context);
    assert.equal(posts,1);
    assert.ok(now>=45000);
    assert.equal(context.state.kit[target+'File'],file);
  });
}

test('Check status confirms a late save without overwriting or trusting a filename alone',async ()=>{
  let now=0, posts=0;
  const file='/sampler/kits/Loop.ktkit';
  const context={
    PREVIEW:false,state:{kit:{revision:1,sampleFile:file,compactStatus:true}},Date:{now:()=>now},
    sleep:async ms=>{now+=ms;},status(){},refresh:async()=>{},
    payload:{action:'saveKit',target:'sample',file,overwrite:true},
    async request(path) {
      if (path==='/api/sampler/command') { posts++; return; }
      if (path.endsWith('?kit=1')) return {json:()=>({revision:now>120000?2:1})};
      return {json:()=>({kit:{revision:2,sampleFile:file}})};
    },
  };
  await assert.rejects(runInNewContext(commands+'\nsendCommand(payload,true)',context),err=>{
    context.pending=err.pendingKit;
    return err.pendingKit.previousRevision===1;
  });
  assert.equal(now,120000);
  await runInNewContext('waitForCommandApplied(pending)',context);
  assert.equal(context.state.kit.revision,2);
  assert.equal(posts,1);
});

test('A real duplicate filename error remains visible',async ()=>{
  const context={
    state:{kit:{revision:4}},sleep:async()=>{},
    request:async()=>({json:()=>({kit:{revision:5,error:'This filename already exists.'}})})
  };
  await assert.rejects(runInNewContext(commands+'\nwaitForCommandApplied({action:"saveKit"})',context),/already exists/);
});
