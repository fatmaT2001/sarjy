"use client";

import { FormEvent, useEffect, useRef, useState } from "react";
import { AudioLines, Compass, Menu, Mic, MoreHorizontal, Plus, Send, Square, X } from "lucide-react";
import type { User } from "@supabase/supabase-js";
import { createClient } from "@/lib/supabase/client";
import { signOut } from "./auth/actions";

type Message = { role: "user" | "assistant"; text: string };
type Conversation = { id: string; title: string; time: string; messages: Message[] };

const initialConversations: Conversation[] = [
  { id: "c1", title: "Getting started with Sarjy", time: "Today", messages: [
    { role: "user", text: "I want to get more intentional with my mornings." },
    { role: "assistant", text: "I’d love to help with that. What does a good morning feel like for you?" },
  ] },
  { id: "c2", title: "Ideas for the weekend", time: "Yesterday", messages: [] },
  { id: "c3", title: "A thought to remember", time: "Yesterday", messages: [] },
  { id: "c4", title: "Learning to slow down", time: "Previous 7 days", messages: [] },
];

function CompassAvatar({ active = false }: { active?: boolean }) {
  return <div className={`avatar ${active ? "avatar-active" : ""}`} aria-label="Sarjy compass avatar"><div className="avatar-ring"><Compass size={28} strokeWidth={1.5} /><span className="avatar-star">✦</span></div></div>;
}

export default function Home() {
  const [conversations, setConversations] = useState(initialConversations);
  const [activeId, setActiveId] = useState("c1");
  const [draft, setDraft] = useState("");
  const [listening, setListening] = useState(false);
  const [sidebarOpen, setSidebarOpen] = useState(false);
  const [user, setUser] = useState<User | null>(null);
  const [avatarFailed, setAvatarFailed] = useState(false);
  const [accountMenuOpen, setAccountMenuOpen] = useState(false);
  const accountMenuRef = useRef<HTMLDivElement>(null);
  const active = conversations.find((item) => item.id === activeId) ?? conversations[0];

  useEffect(() => {
    const supabase = createClient();
    supabase.auth.getUser().then(({ data, error }) => {
      if (!error) setUser(data.user);
    });
    const { data: { subscription } } = supabase.auth.onAuthStateChange((_event, session) => {
      setUser(session?.user ?? null);
      setAvatarFailed(false);
    });
    return () => subscription.unsubscribe();
  }, []);

  useEffect(() => {
    function closeMenu(event: MouseEvent) {
      if (!accountMenuRef.current?.contains(event.target as Node)) setAccountMenuOpen(false);
    }
    document.addEventListener("mousedown", closeMenu);
    return () => document.removeEventListener("mousedown", closeMenu);
  }, []);

  const userMetadata = user?.user_metadata ?? {};
  const displayName = userMetadata.full_name || userMetadata.name || user?.email?.split("@")[0] || "Your account";
  const avatarUrl = userMetadata.avatar_url || userMetadata.picture;
  const initials = displayName.slice(0, 1).toLocaleUpperCase();

  function createConversation() {
    const item = { id: crypto.randomUUID(), title: "New conversation", time: "Today", messages: [] };
    setConversations((items) => [item, ...items]);
    setActiveId(item.id);
    setSidebarOpen(false);
  }

  function sendMessage(event: FormEvent) {
    event.preventDefault();
    const text = draft.trim();
    if (!text) return;
    setConversations((items) => items.map((item) => item.id === activeId
      ? { ...item, title: item.messages.length === 0 ? text.slice(0, 34) : item.title, messages: [...item.messages, { role: "user", text }] }
      : item));
    setDraft("");
  }

  return <main className="app-shell">
    <aside className={`sidebar ${sidebarOpen ? "sidebar-open" : ""}`}>
      <div className="brand-row"><a className="brand" href="#"><span className="brand-mark"><Compass size={18} /></span> sarjy<span className="brand-period">.</span></a><button className="icon-button mobile-close" onClick={() => setSidebarOpen(false)} aria-label="Close menu"><X size={18} /></button></div>
      <button className="new-chat" onClick={createConversation}><Plus size={17} /> New conversation <span>⌘ K</span></button>
      <div className="history-label">CONVERSATIONS</div>
      <div className="conversation-list">{conversations.map((item, index) => <div key={item.id} className="conversation-group">
        {(index === 0 || conversations[index - 1].time !== item.time) && <div className="history-date">{item.time}</div>}
        <button className={`conversation-item ${activeId === item.id ? "conversation-active" : ""}`} onClick={() => { setActiveId(item.id); setSidebarOpen(false); }}><span className="conversation-title">{item.title}</span><MoreHorizontal size={16} className="conversation-more" /></button>
      </div>)}</div>
      <div className="sidebar-bottom"><div className="profile-button"><span className="profile-avatar">{avatarUrl && !avatarFailed ? <img src={avatarUrl} alt="" onError={() => setAvatarFailed(true)} /> : initials}</span><span className="profile-copy"><b>{displayName}</b><small>{user?.email ?? "Account"}</small></span><div className="account-menu-wrap" ref={accountMenuRef}><button className="account-menu-trigger" type="button" aria-label="Account options" aria-haspopup="menu" aria-expanded={accountMenuOpen} onClick={() => setAccountMenuOpen((open) => !open)}><MoreHorizontal size={19} /></button>{accountMenuOpen && <div className="account-menu" role="menu"><form action={signOut}><button type="submit" role="menuitem">Sign out</button></form></div>}</div></div></div>
    </aside>

    <section className="chat-panel">
      <header className="topbar"><button className="icon-button mobile-menu" onClick={() => setSidebarOpen(true)} aria-label="Open menu"><Menu size={19} /></button><div className="model-picker">Sarjy</div></header>

      <div className={`conversation-view ${active.messages.length ? "has-messages" : ""}`}>
        {active.messages.length === 0 ? <div className="welcome">
          <div className="welcome-avatar"><CompassAvatar /></div>
          <div className="eyebrow"><span className="eyebrow-line" /> A MOMENT FOR YOU <span className="eyebrow-line" /></div>
          <h1>Where would you<br />like to <em>begin?</em></h1>
          <p>A thought, a question, or just a little space to think out loud.<br className="desktop-break" /> I’m here with you.</p>
          <div className="suggestion-row"><button onClick={() => setDraft("Help me think through something on my mind")}>Something on my mind <span>↗</span></button><button onClick={() => setDraft("Help me plan my week")}>Plan my week <span>↗</span></button><button onClick={() => setDraft("I just want to talk")}>Just talk <span>↗</span></button></div>
        </div> : <div className="messages-wrap"><div className="date-divider"><span /> Today <span /></div>{active.messages.map((message, index) => <article key={`${active.id}-${index}`} className={`message message-${message.role}`}>
          {message.role === "assistant" ? <><div className="message-avatar"><Compass size={17} /></div><div className="message-body"><div className="message-author">Sarjy <span>· just now</span></div><p>{message.text}</p></div></> : <div className="user-bubble">{message.text}</div>}
        </article>)}</div>}
      </div>

      <div className="composer-area"><div className={`voice-card ${listening ? "voice-card-live" : ""}`}><div className="voice-card-copy"><div className="voice-card-title">{listening ? "I’m listening" : "Talk it out"}<span className="live-indicator" /></div><p>{listening ? "Take your time. I’m right here." : "Sometimes it’s easier to say it out loud."}</p></div><button className={`mic-button ${listening ? "mic-active" : ""}`} onClick={() => setListening((value) => !value)} aria-label={listening ? "Stop listening" : "Start voice conversation"}>{listening ? <Square size={17} fill="currentColor" /> : <Mic size={19} />}</button><div className="audio-mark" aria-hidden="true"><AudioLines size={19} /></div></div>
        <form className="composer" onSubmit={sendMessage}><textarea value={draft} onChange={(event) => setDraft(event.target.value)} onKeyDown={(event) => { if (event.key === "Enter" && !event.shiftKey) { event.preventDefault(); sendMessage(event); } }} placeholder="Write a thought, ask a question..." rows={1} /><div className="composer-actions"><span className="composer-hint">Sarjy is here to think with you</span><button type="submit" className="send-button" disabled={!draft.trim()} aria-label="Send message"><Send size={16} /></button></div></form>
        <div className="composer-footnote"><span>Made for the in-between moments <span className="footnote-sparkle">✳</span></span></div>
      </div>
    </section>
    {sidebarOpen && <button className="sidebar-scrim" onClick={() => setSidebarOpen(false)} aria-label="Close navigation" />}
  </main>;
}
