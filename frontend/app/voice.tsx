"use client";

import { useLocalParticipant, useTranscriptions, useVoiceAssistant } from "@livekit/components-react";
import { Compass, Mic, MicOff, PhoneOff } from "lucide-react";

export type VoiceConnection = { url: string; token: string };
export type TypedLine = { text: string; at: number };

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
    <div className="voice-card-copy"><div className="voice-card-title">{label}<span className="live-indicator" /></div><p>{isMicrophoneEnabled ? "Take your time. I’m right here." : "Your microphone is muted."}</p></div>
    <button className="voice-control" onClick={() => localParticipant.setMicrophoneEnabled(!isMicrophoneEnabled)} aria-label={isMicrophoneEnabled ? "Mute" : "Unmute"}>{isMicrophoneEnabled ? <Mic size={17} /> : <MicOff size={17} />}</button>
    <button className="mic-button mic-active" onClick={onEnd} aria-label="End voice conversation"><PhoneOff size={17} /></button>
  </div>;
}

/** What has been said and typed in the current call, until the saved messages replace it. */
export function LiveTranscript({ typed }: { typed: TypedLine[] }) {
  const lines = [
    ...useTranscriptions().map((item) => ({ role: item.participantInfo.identity.startsWith("user-") ? "user" : "assistant", text: item.text, at: item.streamInfo.timestamp })),
    ...typed.map((item) => ({ role: "user", text: item.text, at: item.at })),
  ].filter((line) => line.text.trim()).sort((a, b) => a.at - b.at);
  return <>{lines.map((line, index) => <article key={index} className={`message message-${line.role}`}>
    {line.role === "assistant" ? <><div className="message-avatar"><Compass size={17} /></div><div className="message-body"><div className="message-author">Sarjy <span>· now</span></div><p>{line.text}</p></div></> : <div className="user-bubble">{line.text}</div>}
  </article>)}</>;
}
