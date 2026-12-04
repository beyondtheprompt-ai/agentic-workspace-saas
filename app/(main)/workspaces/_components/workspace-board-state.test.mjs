import assert from "node:assert/strict";
import { test } from "node:test";
import { columnItems, planWorkspaceMove } from "./workspace-board-state.ts";

const a = Object.freeze({ id: "a", status: "TODO", position: 10, name: "First" });
const b = Object.freeze({ id: "b", status: "TODO", position: 4, name: "Second" });
const c = Object.freeze({ id: "c", status: "DOING", position: 1, name: "Third" });
const items = Object.freeze([a, b, c]);
const location = (droppableId, index) => ({ droppableId, index });

test("columns include only the requested status and sort without mutating input", () => {
  assert.deepEqual(columnItems(items, "TODO"), [b, a]);
  assert.deepEqual(columnItems(items, "DONE"), []);
  assert.deepEqual(items, [a, b, c]);
});

test("absent destination and exact same-slot moves are no-ops", () => {
  const source = location("TODO", 1);
  assert.equal(planWorkspaceMove(items, { draggableId: "a", source, destination: null }), null);
  assert.equal(planWorkspaceMove(items, { draggableId: "a", source, destination: source }), null);
});

test("in-column reordering excludes the moved card before choosing neighbors", () => {
  const result = planWorkspaceMove(items, {
    draggableId: "a",
    source: location("TODO", 1),
    destination: location("TODO", 0),
  });
  assert.equal(result.position, 3);
  assert.equal(result.status, "TODO");
  assert.deepEqual(result.nextItems, [{ ...a, position: 3 }, b, c]);
  assert.equal(result.nextItems[1], b);
  assert.equal(result.nextItems[2], c);
  assert.deepEqual(columnItems(result.nextItems, "TODO").map(({ id }) => id), ["a", "b"]);
});

test("moving between columns uses a midpoint and preserves card data", () => {
  const result = planWorkspaceMove(items, {
    draggableId: "c",
    source: location("DOING", 0),
    destination: location("TODO", 1),
  });
  assert.deepEqual(result, {
    status: "TODO",
    position: 7,
    nextItems: [a, b, { ...c, status: "TODO", position: 7 }],
  });
});

test("moving to the end or into an empty column retains the original positions", () => {
  const source = location("DOING", 0);
  const end = planWorkspaceMove(items, { draggableId: "c", source, destination: location("TODO", 2) });
  const empty = planWorkspaceMove(items, { draggableId: "c", source, destination: location("DONE", 0) });
  assert.equal(end.position, 11);
  assert.equal(empty.position, 0);
  assert.equal(empty.nextItems[2].status, "DONE");
});
