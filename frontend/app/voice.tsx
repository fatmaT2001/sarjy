"use client";

import { useEffect, useState, type RefObject } from "react";
import { useDataChannel, useLocalParticipant, useTranscriptions, useVoiceAssistant } from "@livekit/components-react";
import { Mic, MicOff, PhoneOff } from "lucide-react";
import { messageTime } from "@/lib/time";
import { toolStatus } from "@/lib/tool-status";
import { SarjyAvatar } from "./sarjy-avatar";

export type VoiceConnection = { url: string; token: string };
export type TypedLine = { text: string; at: number };
export type CallLine = { role: "user" | "assistant"; text: string; at: number };

const stateLabel: Record<string, string> = {
  listening: "I’m listening",
  thinking: "Thinking",
  speaking: "Speaking",
};

export function VoiceControls({ onEnd }: { onEnd: () => void }) {
  const { state } = useVoiceAssistant();
  const { localParticipant, isMicrophoneEnabled } = useLocalParticipant();
  const label = stateLabel[state] ?? "Connecting…";
  return <div className="voice-card voice-card-live">
    <SarjyAvatar size={44} />
    <div className="voice-card-copy"><div className="voice-card-title">{label}<span className="live-indicator" /></div><p>{isMicrophoneEnabled ? "Take your time. I’m right here." : "Your microphone is muted."}</p></div>
    <button className="voice-control" onClick={() => localParticipant.setMicrophoneEnabled(!isMicrophoneEnabled)} aria-label={isMicrophoneEnabled ? "Mute" : "Unmute"}>{isMicrophoneEnabled ? <Mic size={17} /> : <MicOff size={17} />}</button>
    <button className="mic-button mic-active" onClick={onEnd} aria-label="End voice conversation"><PhoneOff size={17} /></button>
  </div>;
}

/**
 * What has been said and typed in the current call, until the saved messages replace it, and
 * what Sarjy is doing while it thinks. `keep` holds the latest lines, so they can stay on screen
 * after the call ends.
 */
export function LiveTranscript({ typed, keep }: { typed: TypedLine[]; keep: RefObject<CallLine[]> }) {
  const lines: CallLine[] = [
    ...useTranscriptions().map((item) => ({ role: item.participantInfo.identity.startsWith("user-") ? "user" as const : "assistant" as const, text: item.text, at: item.streamInfo.timestamp })),
    ...typed.map((item) => ({ role: "user" as const, text: item.text, at: item.at })),
  ].filter((line) => line.text.trim()).sort((a, b) => a.at - b.at);
  useEffect(() => {
    keep.current = lines;
  });
  const { state } = useVoiceAssistant();
  // The worker names each tool as it starts, and sends an empty name when it ends.
  const [tool, setTool] = useState("");
  useDataChannel("tool", (message) => setTool(new TextDecoder().decode(message.payload)));
  const status = state === "thinking" ? toolStatus[tool] ?? "Thinking…" : null;
  return <>{lines.map((line, index) => <article key={index} className={`message message-${line.role}`}>
    {line.role === "assistant" ? <><div className="message-avatar"><SarjyAvatar size={30} /></div><div className="message-body"><div className="message-author">Sarjy <time>· {messageTime(line.at)}</time></div><p className="message-text">{line.text}</p></div></> : <div className="user-message"><div className="user-bubble">{line.text}</div><time className="message-time">{messageTime(line.at)}</time></div>}
  </article>)}
    {status && <article className="message message-assistant status-message"><div className="message-avatar"><SarjyAvatar size={30} /></div><div className="message-body"><div className="message-author">Sarjy</div><p className="status-line" role="status">{status}</p></div></article>}
  </>;
}
