// Pure board projection; persistence and rollback remain in the client component.
type BoardItem = { id: string; status: string; position: number };
type DropLocation = { droppableId: string; index: number };
type BoardDrop = {
  draggableId: string;
  source: DropLocation;
  destination?: DropLocation | null;
};

export function columnItems<Item extends BoardItem>(items: readonly Item[], status: Item["status"]) {
  return items.filter((item) => item.status === status).sort((a, b) => a.position - b.position);
}

// Keep the original fractional ordering: only the moved card needs saving.
function positionBetween(before?: BoardItem, after?: BoardItem) {
  if (before && after) return (before.position + after.position) / 2;
  if (before) return before.position + 1;
  if (after) return after.position - 1;
  return 0;
}

export function planWorkspaceMove<Item extends BoardItem>(
  items: readonly Item[],
  { draggableId, source, destination }: BoardDrop,
): { status: Item["status"]; position: number; nextItems: Item[] } | null {
  if (!destination) return null;
  if (destination.droppableId === source.droppableId && destination.index === source.index) return null;

  // The board declares each droppable ID from WORKSPACE_STATUSES.
  const status = destination.droppableId as Item["status"];
  const target = columnItems(items, status).filter((item) => item.id !== draggableId);
  const position = positionBetween(target[destination.index - 1], target[destination.index]);
  const nextItems = items.map((item) => (item.id === draggableId ? { ...item, status, position } : item));
  return { status, position, nextItems };
}
