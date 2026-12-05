import assert from "node:assert/strict";
import test from "node:test";
import { fromBase64, toBase64 } from "../lib/base64.ts";

const fixtures = [
  { name: "empty data", bytes: [], encoded: "" },
  { name: "high bytes", bytes: [0x80, 0xff], encoded: "gP8=" },
  {
    name: "mixed binary data with nulls",
    bytes: [0x00, 0x41, 0xfe, 0xff, 0x00],
    encoded: "AEH+/wA=",
  },
];

for (const { name, bytes, encoded } of fixtures) {
  test(`round-trips ${name} without changing byte values`, () => {
    const data = Uint8Array.from(bytes);
    assert.equal(toBase64(data), encoded);
    assert.deepEqual(fromBase64(encoded), data);
    assert.deepEqual(fromBase64(toBase64(data)), data);
  });
}
