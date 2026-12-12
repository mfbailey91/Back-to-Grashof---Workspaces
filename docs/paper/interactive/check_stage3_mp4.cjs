"use strict";

const assert = require("node:assert/strict");
const fs = require("node:fs");

const [file, frames, fps] = process.argv.slice(2);
const bytes = fs.readFileSync(file);
const count = Number(frames);
const rate = Number(fps);

function boxes(start, end) {
  const found = {};
  while (start + 8 <= end) {
    let size = bytes.readUInt32BE(start);
    let header = 8;
    const tag = bytes.toString("ascii", start + 4, start + 8);
    if (size === 1) {
      size = Number(bytes.readBigUInt64BE(start + 8));
      header = 16;
    }
    if (size === 0) size = end - start;
    assert.ok(size >= header && start + size <= end, "Invalid " + tag + " box");
    found[tag] = [start + header, start + size];
    start += size;
  }
  return found;
}
const movie = boxes(...boxes(0, bytes.length).moov);
const media = boxes(...boxes(...movie.trak).mdia);
const sample = boxes(...boxes(...media.minf).stbl);
assert.equal(bytes.toString("ascii", media.hdlr[0] + 8, media.hdlr[0] + 12), "vide");
assert.equal(bytes.readUInt8(media.mdhd[0]), 0, "Expected short media header");
const scale = bytes.readUInt32BE(media.mdhd[0] + 12);
assert.equal(bytes.readUInt32BE(media.mdhd[0] + 16) / scale, count / rate);
assert.equal(bytes.readUInt32BE(sample.stsz[0] + 8), count);
assert.equal(bytes.readUInt32BE(sample.stts[0] + 4), 1, "Expected constant frame spacing");
assert.equal(bytes.readUInt32BE(sample.stts[0] + 8), count);
assert.equal(scale / bytes.readUInt32BE(sample.stts[0] + 12), rate);
assert.equal(sample.ctts, undefined, "Expected presentation order without offsets");
console.log(count + " MP4 samples at " + rate + " fps, " + count / rate + " seconds");
