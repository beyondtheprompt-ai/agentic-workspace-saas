"use client";

import { useState } from "react";
import { updateWorkspace } from "@/actions/workspace";
import { useFetch } from "@/hooks/use-fetch";

export function EditableWorkspaceName({
  workspaceId,
  initialName,
}: {
  workspaceId: string;
  initialName: string;
}) {
  const [editing, setEditing] = useState(false);
  const [savedName, setSavedName] = useState(initialName);
  const [name, setName] = useState(initialName);
  const { fn: updateWorkspaceFn, loading } = useFetch(updateWorkspace);

  const commit = async () => {
    setEditing(false);
    const trimmed = name.trim();
    if (!trimmed || trimmed === savedName) return;
    const updated = await updateWorkspaceFn(workspaceId, trimmed);
    if (updated) setSavedName(updated.name);
  };

  if (editing) {
    return (
      <input
        aria-label="Workspace name"
        value={name}
        onChange={(e) => setName(e.target.value)}
        onBlur={commit}
        onKeyDown={(e) => {
          if (e.nativeEvent.isComposing) return;
          if (e.key === "Enter") {
            e.preventDefault();
            e.currentTarget.blur(); // Save through the same handler as clicking away.
          }
          if (e.key === "Escape") setEditing(false);
        }}
        autoFocus
        className="rounded-md border border-input bg-transparent px-1.5 py-0.5 text-sm font-medium outline-none focus:border-ring"
      />
    );
  }

  return (
    <button
      disabled={Boolean(loading)}
      onClick={() => {
        setName(savedName);
        setEditing(true);
      }}
      className="rounded-md px-1.5 py-0.5 text-sm font-medium transition-colors hover:bg-accent"
    >
      {savedName}
    </button>
  );
}
