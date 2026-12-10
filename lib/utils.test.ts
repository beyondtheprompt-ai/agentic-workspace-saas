import assert from "node:assert/strict";
import { test } from "node:test";
import { submitOnEnter } from "./utils";

function pressKey({
  key = "Enter",
  shiftKey = false,
  isComposing = false,
  keyCode = 13,
} = {}) {
  let prevented = 0;
  let submitted = 0;
  const handleKeyDown = submitOnEnter(() => { submitted++; });
  handleKeyDown({
    key,
    shiftKey,
    nativeEvent: { isComposing, keyCode },
    preventDefault: () => { prevented++; },
  } as Parameters<typeof handleKeyDown>[0]);
  return { prevented, submitted };
}

test("Enter submits and suppresses the native newline", () => {
  assert.deepEqual(pressKey(), { prevented: 1, submitted: 1 });
});

test("Shift+Enter and ordinary keys keep their native behavior", () => {
  const untouched = { prevented: 0, submitted: 0 };
  assert.deepEqual(pressKey({ shiftKey: true }), untouched);
  assert.deepEqual(pressKey({ key: "a" }), untouched);
});

test("Enter leaves active input method composition alone", () => {
  assert.deepEqual(pressKey({ isComposing: true }), { prevented: 0, submitted: 0 });
});

test("Enter with native IME key code 229 also leaves composition alone", () => {
  assert.deepEqual(pressKey({ keyCode: 229 }), { prevented: 0, submitted: 0 });
});
