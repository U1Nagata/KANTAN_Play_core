// Read the note-bearing track/channel pairs used by the firmware SMF importer.
export function midiTrackChoices(buffer) {
  const view = new DataView(buffer);
  const size = view.byteLength;
  const fail = () => { throw new Error('Could not read MIDI tracks. Choose a valid MIDI file.'); };
  if (size < 14 || view.getUint32(0) !== 0x4d546864) fail();
  const header = view.getUint32(4);
  if (header < 6 || header > size - 8) fail();
  const choices = [];
  const decoder = new TextDecoder();
  let track = 0;
  for (let cursor = 8 + header; cursor + 8 <= size;) {
    const type = view.getUint32(cursor);
    let pos = cursor + 8;
    const end = pos + view.getUint32(cursor + 4);
    if (end > size) fail();
    cursor = end;
    if (type !== 0x4d54726b) continue;
    let name = '';
    let running = 0;
    const channels = new Set();
    const read = () => {
      if (pos >= end) fail();
      return view.getUint8(pos++);
    };
    const vlq = () => {
      let value = 0;
      for (let i = 0; i < 4; i++) {
        const byte = read();
        value = value * 128 + (byte & 127);
        if (byte < 128) return value;
      }
      fail();
    };
    while (pos < end) {
      vlq(); // Delta ticks
      let status = read();
      if (status < 128) {
        if (!running) fail();
        status = running;
        pos--;
      }
      if (status === 255 || status === 240 || status === 247) {
        const meta = status === 255 ? read() : -1;
        const length = vlq();
        if (length > end - pos) fail();
        if (meta === 3) name = decoder.decode(new Uint8Array(buffer,pos,Math.min(length,96))).trim();
        pos += length;
        running = 0;
        continue;
      }
      if (status >= 240) fail();
      running = status;
      const command = status >> 4;
      const first = read();
      const second = command === 12 || command === 13 ? 0 : read();
      if (first >= 128 || second >= 128) fail();
      if (command === 9 && second) channels.add(status & 15);
    }
    for (const channel of [...channels].sort((a,b)=>a-b)) {
      choices.push({track,channel,label:'Track ' + (track + 1) + (name ? ' · ' + name : '') + ' · Ch ' + (channel + 1)});
    }
    track++;
  }
  return choices;
}
