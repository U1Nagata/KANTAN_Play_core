import {test} from 'node:test';
import assert from 'node:assert/strict';
import {readFile} from 'node:fs/promises';
import {catalog, prepare, install, sourceUrl} from './files.mjs';
import {crc32IsoHdlc} from '../converter/ktsynth.js';

const entries = await Promise.all(['catalog.json','projects.json'].map(async name=>
  JSON.parse(await readFile(new URL(name,import.meta.url)))));
const items = catalog(entries.flat());
// Keep legacy pack tests independent of which files are currently listed.
const starter = catalog(JSON.parse(await readFile(
  new URL('../../../tools/fixtures/sampler-library-starter.json',import.meta.url))));
const project = starter.find(item=>item.kind==='projects');
const read = async sound=>new Uint8Array(await readFile(sourceUrl(sound)));
const parts = await prepare(project,read);

test('Library assets match the catalog and Beat Kit CRC',async()=>{
  for (const item of [...items,...starter].filter(item=>!item.sounds)) {
    const bytes = await read(item);
    assert.equal(bytes.length,item.size);
    assert.equal(crc32IsoHdlc(bytes),item.crc);
  }
  const [{bytes}] = await prepare(starter.find(item=>item.kind==='kits'),read);
  assert.equal(new DataView(bytes.buffer).getUint32(32,true),crc32IsoHdlc(bytes.subarray(36)));
});

test('Project paths point to actual payloads and visible Pad order',()=>{
  const document = JSON.parse(new TextDecoder().decode(parts.at(-1).bytes));
  assert.deepEqual(document.samples.map(s=>s.internalPad),[8,9,10,11,4]);
  assert.deepEqual(document.samples.map(s=>s.file),parts.slice(0,-1).map(p=>'/sampler/projects/'+p.path));
});

test('Project retry continues after the last identical file and commits JSON last',async()=>{
  const written = new Map();
  let interrupted = false;
  const storage = {
    list:async()=>({files:[],freeBytes:1000000}),
    read:async(kind,path)=>written.get(path),
    mkdir:async name=>assert.equal(name,'FX Playground_assets'),
    put:async(kind,file)=>{
      assert(!written.has(file.path));
      if (!interrupted && written.size===2) {
        interrupted=true;
        throw new Error('Interrupted');
      }
      written.set(file.path,file.bytes);
    }
  };
  await assert.rejects(install(project,parts,storage,()=>{}),/Interrupted/);
  assert(!written.has(project.file));
  await install(project,parts,storage,()=>{});
  assert.deepEqual([...written.keys()],parts.map(f=>f.path));
});

test('No writes on collisions, mismatched audio or insufficient space',async()=>{
  const storage={list:async()=>({files:[{name:project.file.toUpperCase()}]})};
  await assert.rejects(install(project,parts,storage),/already exists/);
  storage.list=async()=>({files:[],freeBytes:10});
  storage.read=async()=>new Uint8Array([1]);
  await assert.rejects(install(project,parts,storage),/Different audio/);
  storage.read=async()=>null;
  await assert.rejects(install(project,parts,storage),/Not enough space/);
});

test('Exported Projects relocate only declared assets and reject missing dependencies',async()=>{
  const [entry] = catalog([{kind:'projects',file:'Starter.json',title:'Starter',tag:'FX',size:120,crc:0,
    assets:[{file:'pad01.wav',size:12,crc:0}]}]);
  const doc = {kind:'project',version:11,assets:'/sampler/projects/Original_assets',
    samples:[{internalPad:8,file:'/sampler/projects/Original_assets/pad01.wav'}]};
  const source = async s=>s.file===entry.file ? new TextEncoder().encode(JSON.stringify(doc)) : new Uint8Array(12);
  const files = await prepare(entry,source);
  assert.equal(JSON.parse(new TextDecoder().decode(files[1].bytes)).samples[0].file,
    '/sampler/projects/Starter_assets/pad01.wav');
  doc.samples[0].file = '/sampler/projects/Original_assets/unknown.wav';
  await assert.rejects(prepare(entry,source),/Invalid Project reference/);
});

test('FX Pads has distinct Sample and Beat files with matching headers and manifests',async()=>{
  for (const [type,code,key] of [['sample',1,'samples'],['beat',2,'pads']]) {
    const item = starter.find(entry=>entry.title==='FX Pads' && entry.kitType===type);
    assert.equal(item.category,type+'Kit');
    assert.equal(item.file,type==='beat' ? 'FX Pads.ktkit' : 'FX Pads Sample.ktkit');
    const [{bytes,kitType}] = await prepare(item,read);
    assert.equal(kitType,type);
    assert.equal(bytes[12],code);
    const view = new DataView(bytes.buffer);
    const manifest = JSON.parse(new TextDecoder().decode(bytes.subarray(36,36+view.getUint32(16,true))));
    assert.equal(manifest.kind,type+'-kit');
    assert.deepEqual(manifest[key].map(p=>p.internalPad),[8,9,10,11,4]);
    assert.equal(view.getUint32(32,true),crc32IsoHdlc(bytes.subarray(36)));
  }
});

test('KANTAN demos install unchanged as one Project each',async()=>{
  assert.deepEqual(items.map(({title,file})=>[title,file]),[
    ['KANTAN_02','KANTAN_02.ktproj'],
    ['KANTAN_03','KANTAN_03.ktproj'],
    ['なまむぎなまごめ','Namamugi_Namagome.ktproj']
  ]);
  for (const item of items) {
    assert.equal(item.category,'projects');
    assert.equal(item.portable,true);
    const files = await prepare(item,read);
    const original = await read(item);
    const saved = [];
    await install(item,files,{
      list:async()=>({files:[],freeBytes:original.length}),
      put:async(kind,{path,bytes})=>{
        assert.deepEqual(bytes,original);
        saved.push([kind,path]);
      }
    },()=>{});
    assert.deepEqual(saved,[['projects',item.file]]);
    assert.throws(()=>catalog([{...item,assets:[]}]),/Invalid KTPROJ/);
    assert.throws(()=>catalog([{...item,size:8*1024*1024}]),/Invalid KTPROJ/);
  }
});
