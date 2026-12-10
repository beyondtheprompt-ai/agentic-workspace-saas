export { cn } from "cn"

// Enter sends, Shift + Enter adds a new line.
export function submitOnEnter(submit: () => void) {
  return (e: React.KeyboardEvent) => {
    if (e.key !== "Enter" || e.shiftKey) return
    // Enter may confirm a candidate, not send the draft. Some browsers end
    // composition before the confirm keydown but still report IME code 229.
    if (e.nativeEvent.isComposing || e.nativeEvent.keyCode === 229) return
    e.preventDefault()
    submit()
  }
}

const CURSOR_COLORS = ["#f97316", "#3b82f6", "#22c55e", "#a855f7", "#ec4899", "#eab308", "#14b8a6", "#ef4444"]

// Same user always gets the same cursor color, across tabs, sessions, the doc and the canvas.
export function colorForUser(userId: string) {
  let hash = 0
  for (const char of userId) hash = (hash * 31 + char.charCodeAt(0)) | 0
  return CURSOR_COLORS[Math.abs(hash) % CURSOR_COLORS.length]
}
