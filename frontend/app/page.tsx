"use client";

import { FormEvent, useEffect, useRef, useState } from "react";
import { LiveKitRoom, RoomAudioRenderer } from "@livekit/components-react";
import { Room } from "livekit-client";
import { AudioLines, Compass, Menu, Mic, MoreHorizontal, Plus, Send, X } from "lucide-react";
import type { User } from "@supabase/supabase-js";
import { createClient } from "@/lib/supabase/client";
import { api, streamText, type Conversation, type Message } from "@/lib/api";
import { signOut } from "./auth/actions";
import { LiveTranscript, VoiceControls, type TypedLine, type VoiceConnection } from "./voice";

const DAY = 24 * 60 * 60 * 1000;

function dateGroup(iso: string) {
  const startOfToday = new Date().setHours(0, 0, 0, 0);
  const time = new Date(iso).getTime();
  if (time >= startOfToday) return "Today";
  if (time >= startOfToday - DAY) return "Yesterday";
  if (time >= startOfToday - 7 * DAY) return "Previous 7 days";
  return "Older";
}

function CompassAvatar({ active = false }: { active?: boolean }) {
  return <div className={`avatar ${active ? "avatar-active" : ""}`} aria-label="Sarjy compass avatar"><div className="avatar-ring"><Compass size={28} strokeWidth={1.5} /><span className="avatar-star">✦</span></div></div>;
}

export default function Home() {
  const [conversations, setConversations] = useState<Conversation[]>([]);
  const [activeId, setActiveId] = useState<string | null>(null);
  const [messages, setMessages] = useState<Message[]>([]);
  const [draft, setDraft] = useState("");
  const [sending, setSending] = useState(false);
  const [voice, setVoice] = useState<VoiceConnection | null>(null);
  const [typedInCall, setTypedInCall] = useState<TypedLine[]>([]);
  const [room] = useState(() => new Room());
  const [error, setError] = useState("");
  const [sidebarOpen, setSidebarOpen] = useState(false);
  const [user, setUser] = useState<User | null>(null);
  const [avatarFailed, setAvatarFailed] = useState(false);
  const [accountMenuOpen, setAccountMenuOpen] = useState(false);
  const [conversationMenuId, setConversationMenuId] = useState<string | null>(null);
  const [memory, setMemory] = useState<string | null>(null);
  const accountMenuRef = useRef<HTMLDivElement>(null);

  useEffect(() => {
    const supabase = createClient();
    supabase.auth.getUser().then(({ data, error }) => {
      if (!error) setUser(data.user);
    });
    const { data: { subscription } } = supabase.auth.onAuthStateChange((_event, session) => {
      setUser(session?.user ?? null);
      setAvatarFailed(false);
    });
    api<Conversation[]>("/api/conversations").then(setConversations).catch(() => setError("Could not load your conversations."));
    return () => subscription.unsubscribe();
  }, []);

  useEffect(() => {
    function closeMenus(event: MouseEvent) {
      if (!accountMenuRef.current?.contains(event.target as Node)) setAccountMenuOpen(false);
      if (!(event.target as Element).closest?.(".conversation-menu-wrap")) setConversationMenuId(null);
    }
    document.addEventListener("mousedown", closeMenus);
    return () => document.removeEventListener("mousedown", closeMenus);
  }, []);

  const userMetadata = user?.user_metadata ?? {};
  const displayName = user?.is_anonymous ? "Guest" : userMetadata.full_name || userMetadata.name || user?.email?.split("@")[0] || "Your account";
  const avatarUrl = userMetadata.avatar_url || userMetadata.picture;
  const initials = displayName.slice(0, 1).toLocaleUpperCase();

  function upsertConversation(conversation: Conversation) {
    setConversations((items) => [conversation, ...items.filter((item) => item.id !== conversation.id)]);
  }

  async function openConversation(id: string) {
    if (voice) return;
    setActiveId(id);
    setSidebarOpen(false);
    setMessages(await api<Message[]>(`/api/conversations/${id}/messages`));
  }

  function startNewConversation() {
    if (voice) return;
    setActiveId(null);
    setMessages([]);
    setSidebarOpen(false);
  }

  async function ensureConversation() {
    if (activeId) return activeId;
    const conversation = await api<Conversation>("/api/conversations", { method: "POST", body: "{}" });
    upsertConversation(conversation);
    setActiveId(conversation.id);
    return conversation.id;
  }

  // The title follows the first few exchanges as the topic becomes clear, then stays.
  async function refreshTitle(id: string, messageCount: number) {
    const title = conversations.find((item) => item.id === id)?.title ?? "New conversation";
    if (messageCount < 2 || (messageCount > 8 && title !== "New conversation")) return;
    upsertConversation(await api<Conversation>(`/api/conversations/${id}/title`, { method: "POST" }));
  }

  async function deleteConversation(id: string) {
    setConversationMenuId(null);
    await api(`/api/conversations/${id}`, { method: "DELETE" });
    setConversations((items) => items.filter((item) => item.id !== id));
    if (activeId === id) startNewConversation();
  }

  async function sendMessage(event: FormEvent) {
    event.preventDefault();
    const text = draft.trim();
    if (!text || sending) return;
    setDraft("");
    if (voice) {
      await room.localParticipant.sendText(text, { topic: "lk.chat" });
      setTypedInCall((lines) => [...lines, { text, at: Date.now() }]);
      return;
    }
    setSending(true);
    setError("");
    const pending: Message = { id: "pending", role: "user", content: text, created_at: new Date().toISOString() };
    setMessages((items) => [...items, pending]);
    try {
      const id = await ensureConversation();
      let answer = "";
      await streamText(`/api/conversations/${id}/messages`, { method: "POST", body: JSON.stringify({ content: text }) }, (piece) => {
        answer += piece;
        const reply: Message = { id: "reply", role: "assistant", content: answer, created_at: new Date().toISOString() };
        setMessages((items) => [...items.filter((item) => item.id !== "reply"), reply]);
      });
      const saved = await api<Message[]>(`/api/conversations/${id}/messages`);
      setMessages(saved);
      await refreshTitle(id, saved.length);
    } catch {
      setMessages((items) => items.filter((item) => item !== pending && item.id !== "reply"));
      setDraft(text);
      setError("Sarjy couldn’t answer just now. Please try again.");
    } finally {
      setSending(false);
    }
  }

  async function startCall() {
    setError("");
    try {
      const id = await ensureConversation();
      setTypedInCall([]);
      setVoice(await api<VoiceConnection>(`/api/conversations/${id}/voice`, { method: "POST" }));
    } catch {
      setError("Couldn’t start the voice conversation. Please try again.");
    }
  }

  async function endCall() {
    setVoice(null);
    if (!activeId) return;
    // Give the agent a moment to save the last turn.
    await new Promise((resolve) => setTimeout(resolve, 1500));
    const saved = await api<Message[]>(`/api/conversations/${activeId}/messages`);
    setMessages(saved);
    await refreshTitle(activeId, saved.length);
  }

  async function openMemory() {
    setAccountMenuOpen(false);
    setMemory((await api<{ long_term_memory: string }>("/api/memory")).long_term_memory);
  }

  async function clearMemory() {
    setMemory((await api<{ long_term_memory: string }>("/api/memory", { method: "PUT", body: JSON.stringify({ long_term_memory: "" }) })).long_term_memory);
  }

  const hasMessages = messages.length > 0 || voice !== null;

  return <main className="app-shell">
    <aside className={`sidebar ${sidebarOpen ? "sidebar-open" : ""}`}>
      <div className="brand-row"><a className="brand" href="#"><span className="brand-mark"><Compass size={18} /></span> sarjy<span className="brand-period">.</span></a><button className="icon-button mobile-close" onClick={() => setSidebarOpen(false)} aria-label="Close menu"><X size={18} /></button></div>
      <button className="new-chat" onClick={startNewConversation} disabled={voice !== null}><Plus size={17} /> New conversation</button>
      <div className="history-label">CONVERSATIONS</div>
      <div className="conversation-list">{conversations.map((item, index) => <div key={item.id} className="conversation-group">
        {(index === 0 || dateGroup(conversations[index - 1].updated_at) !== dateGroup(item.updated_at)) && <div className="history-date">{dateGroup(item.updated_at)}</div>}
        <div className="conversation-menu-wrap">
          <button className={`conversation-item ${activeId === item.id ? "conversation-active" : ""}`} onClick={() => openConversation(item.id)}><span className="conversation-title">{item.title}</span><MoreHorizontal size={16} className="conversation-more" onClick={(event) => { event.stopPropagation(); setConversationMenuId(conversationMenuId === item.id ? null : item.id); }} /></button>
          {conversationMenuId === item.id && <div className="account-menu conversation-menu" role="menu"><button type="button" role="menuitem" onClick={() => deleteConversation(item.id)}>Delete</button></div>}
        </div>
      </div>)}</div>
      <div className="sidebar-bottom"><div className="profile-button"><span className="profile-avatar">{avatarUrl && !avatarFailed ? <img src={avatarUrl} alt="" onError={() => setAvatarFailed(true)} /> : initials}</span><span className="profile-copy"><b>{displayName}</b><small>{user?.is_anonymous ? "Guest session" : user?.email ?? "Account"}</small></span><div className="account-menu-wrap" ref={accountMenuRef}><button className="account-menu-trigger" type="button" aria-label="Account options" aria-haspopup="menu" aria-expanded={accountMenuOpen} onClick={() => setAccountMenuOpen((open) => !open)}><MoreHorizontal size={19} /></button>{accountMenuOpen && <div className="account-menu" role="menu"><button type="button" role="menuitem" onClick={openMemory}>What Sarjy remembers</button><form action={signOut}><button type="submit" role="menuitem">Sign out</button></form></div>}</div></div></div>
    </aside>

    <LiveKitRoom room={room} serverUrl={voice?.url} token={voice?.token} connect={voice !== null} audio onDisconnected={() => { if (voice) endCall(); }} style={{ display: "contents" }}>
      <section className="chat-panel">
        <header className="topbar"><button className="icon-button mobile-menu" onClick={() => setSidebarOpen(true)} aria-label="Open menu"><Menu size={19} /></button><div className="model-picker">Sarjy</div></header>

        <div className={`conversation-view ${hasMessages ? "has-messages" : ""}`}>
          {!hasMessages ? <div className="welcome">
            <div className="welcome-avatar"><CompassAvatar /></div>
            <div className="eyebrow"><span className="eyebrow-line" /> A MOMENT FOR YOU <span className="eyebrow-line" /></div>
            <h1>Where would you<br />like to <em>begin?</em></h1>
            <p>A thought, a question, or just a little space to think out loud.<br className="desktop-break" /> I’m here with you.</p>
            <div className="suggestion-row"><button onClick={() => setDraft("Help me think through something on my mind")}>Something on my mind <span>↗</span></button><button onClick={() => setDraft("Help me plan my week")}>Plan my week <span>↗</span></button><button onClick={() => setDraft("I just want to talk")}>Just talk <span>↗</span></button></div>
          </div> : <div className="messages-wrap">{messages.map((message) => <article key={message.id} className={`message message-${message.role}`}>
            {message.role === "assistant" ? <><div className="message-avatar"><Compass size={17} /></div><div className="message-body"><div className="message-author">Sarjy</div><p>{message.content}</p></div></> : <div className="user-bubble">{message.content}</div>}
          </article>)}
            {voice && <LiveTranscript typed={typedInCall} />}
            {sending && messages[messages.length - 1]?.id !== "reply" && <article className="message message-assistant"><div className="message-avatar"><Compass size={17} /></div><div className="message-body"><div className="message-author">Sarjy</div><p className="typing">Thinking…</p></div></article>}
          </div>}
        </div>

        <div className="composer-area">
          {error && <div className="chat-error">{error}</div>}
          {voice ? <VoiceControls onEnd={() => room.disconnect()} /> : <div className="voice-card"><div className="voice-card-copy"><div className="voice-card-title">Talk it out<span className="live-indicator" /></div><p>Sometimes it’s easier to say it out loud.</p></div><button className="mic-button" onClick={startCall} aria-label="Start voice conversation"><Mic size={19} /></button><div className="audio-mark" aria-hidden="true"><AudioLines size={19} /></div></div>}
          <form className="composer" onSubmit={sendMessage}><textarea value={draft} onChange={(event) => setDraft(event.target.value)} onKeyDown={(event) => { if (event.key === "Enter" && !event.shiftKey) { event.preventDefault(); sendMessage(event); } }} placeholder="Write a thought, ask a question..." rows={1} /><div className="composer-actions"><span className="composer-hint">Sarjy is here to think with you</span><button type="submit" className="send-button" disabled={!draft.trim() || sending} aria-label="Send message"><Send size={16} /></button></div></form>
          <div className="composer-footnote"><span>Made for the in-between moments <span className="footnote-sparkle">✳</span></span></div>
        </div>
      </section>
      <RoomAudioRenderer />
    </LiveKitRoom>

    {memory !== null && <div className="memory-scrim" onClick={() => setMemory(null)}><div className="memory-panel" role="dialog" aria-label="What Sarjy remembers" onClick={(event) => event.stopPropagation()}>
      <div className="memory-header"><h2>What Sarjy remembers</h2><button className="icon-button" onClick={() => setMemory(null)} aria-label="Close"><X size={18} /></button></div>
      <p className="memory-text">{memory || "Nothing yet. Tell Sarjy something about yourself and it will remember it next time."}</p>
      <button className="memory-clear" onClick={clearMemory} disabled={!memory}>Clear memory</button>
    </div></div>}
    {sidebarOpen && <button className="sidebar-scrim" onClick={() => setSidebarOpen(false)} aria-label="Close navigation" />}
  </main>;
}
