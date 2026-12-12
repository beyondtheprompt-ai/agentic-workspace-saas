import assert from "node:assert/strict";
import { test } from "node:test";
import { createWorkspaceFormSubmit } from "./workspace-form-submit.ts";

test("blank names never call the save action", async () => {
  const submit = createWorkspaceFormSubmit();
  await submit(" \t ", async () => assert.fail("unexpected save"));
});

test("rapid submissions call the action once and pass a trimmed name", async () => {
  const submit = createWorkspaceFormSubmit();
  const calls = [];
  let finish;
  const waiting = new Promise((resolve) => { finish = resolve; });
  const save = async (name) => {
    calls.push(name);
    await waiting;
  };

  const first = submit("  Research ", save);
  await submit("Research", save);
  await submit("Research", save);
  assert.deepEqual(calls, ["Research"]);

  finish();
  await first;
});

test("a completed or rejected save does not leave the form locked", async () => {
  const submit = createWorkspaceFormSubmit();
  let calls = 0;
  await submit("First", async () => { calls++; });
  await assert.rejects(submit("Second", async () => {
    calls++;
    throw new Error("offline");
  }), /offline/);
  await submit("Retry", async () => { calls++; });
  assert.equal(calls, 3);
});
