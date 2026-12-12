// A ref-like closure locks synchronously, before React can render disabled controls.
export function createWorkspaceFormSubmit() {
  let pending = false;

  return async (name: string, save: (name: string) => Promise<void>) => {
    const trimmed = name.trim();
    if (pending || !trimmed) return;

    pending = true;
    try {
      await save(trimmed);
    } finally {
      pending = false;
    }
  };
}
