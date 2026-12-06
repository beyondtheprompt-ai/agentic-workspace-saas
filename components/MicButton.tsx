"use client";

import { useEffect, useRef, useState, useSyncExternalStore } from "react";
import { Mic, Square } from "lucide-react";
import { toast } from "sonner";
import { Button } from "@/components/ui/button";

// The browser's built-in speech recognition (Chrome, Edge, Safari). TypeScript doesn't ship
// its types, so only the parts we use are declared here.
type Recognition = {
  continuous: boolean;
  interimResults: boolean;
  lang: string;
  onresult: (event: { results: ArrayLike<ArrayLike<{ transcript: string }>> }) => void;
  onend: () => void;
  onerror: (event: { error: string }) => void;
  start: () => void;
  stop: () => void;
  abort: () => void;
};
type RecognitionConstructor = new () => Recognition;

function getRecognition() {
  const w = window as unknown as Record<string, RecognitionConstructor | undefined>;
  return w.SpeechRecognition ?? w.webkitSpeechRecognition;
}

// Support is only knowable in the browser; the server renders no button (e.g. Firefox never shows it).
const noopSubscribe = () => () => {};
const isSupported = () => getRecognition() !== undefined;
const isSupportedOnServer = () => false;

// Dictates into a text box: what you say is appended to the current text, and stays editable.
export function MicButton({
  value,
  onChange,
  disabled,
  className,
}: {
  value: string;
  onChange: (text: string) => void;
  disabled?: boolean;
  className?: string;
}) {
  const supported = useSyncExternalStore(noopSubscribe, isSupported, isSupportedOnServer);
  const [listening, setListening] = useState(false);
  const recognitionRef = useRef<Recognition | null>(null);

  useEffect(() => () => {
    const active = recognitionRef.current;
    recognitionRef.current = null;
    active?.abort();
  }, []);

  if (!supported) return null;

  const toggle = () => {
    if (listening) {
      recognitionRef.current?.stop();
      return;
    }
    const Recognition = getRecognition();
    if (!Recognition) return;

    const recognition = new Recognition();
    recognition.continuous = true;
    recognition.interimResults = true;
    recognition.lang = navigator.language;

    const base = value.trim() ? `${value.trim()} ` : "";
    recognition.onresult = (event) => {
      if (recognitionRef.current !== recognition) return;
      const spoken = Array.from(event.results, (result) => result[0].transcript).join("");
      onChange(base + spoken);
    };
    const finish = () => {
      if (recognitionRef.current !== recognition) return false;
      recognitionRef.current = null;
      setListening(false);
      return true;
    };
    recognition.onend = finish;
    recognition.onerror = ({ error }) => {
      if (!finish() || error === "aborted") return;
      toast.error(error === "not-allowed" || error === "service-not-allowed"
        ? "Microphone access was denied. Allow it in your browser or type instead."
        : "Dictation stopped. Try again or type instead.");
    };

    recognitionRef.current = recognition;
    setListening(true);
    try {
      recognition.start();
    } catch {
      if (finish()) toast.error("Could not start dictation. Try again or type instead.");
    }
  };

  return (
    <Button
      type="button"
      size="icon"
      variant={listening ? "destructive" : "ghost"}
      onClick={toggle}
      disabled={disabled}
      className={className}
      aria-label={listening ? "Stop dictation" : "Dictate"}
      title={listening ? "Stop dictation" : "Dictate"}
    >
      {listening ? <Square className="size-3.5" /> : <Mic className="size-4" />}
    </Button>
  );
}
