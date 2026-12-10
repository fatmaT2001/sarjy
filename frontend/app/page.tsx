"use client";

import { FormEvent, useEffect, useRef, useState } from "react";
import { LiveKitRoom, RoomAudioRenderer } from "@livekit/components-react";
import { Room } from "livekit-client";
import { AudioLines, CalendarDays, Menu, Mic, MoreHorizontal, PanelLeftClose, PanelLeftOpen, Plus, Send, X } from "lucide-react";
import type { User } from "@supabase/supabase-js";
import { createClient } from "@/lib/supabase/client";
import { api, describeError, streamEvents, type Conversation, type Message } from "@/lib/api";
import { messageTime } from "@/lib/time";
import { signOut } from "./auth/actions";
import { CalendarPanel, CalendarUpdates } from "./calendar";
import { SarjyAvatar } from "./sarjy-avatar";
import { Skeleton } from "./skeleton";
import { SubmitButton } from "./submit-button";
import { useToast } from "./toast";
import { LiveTranscript, VoiceControls, type CallLine, type TypedLine, type VoiceConnection } from "./voice";

const DAY = 24 * 60 * 60 * 1000;

// What the status line says while each tool runs.
const toolStatus: Record<string, string> = {
  update_memory: "Remembering that…",
  list_events: "Checking your calendar…",
  add_events: "Adding it to your calendar…",
  change_events: "Updating your calendar…",
  remove_events: "Taking it off your calendar…",
};
const calendarTools = new Set(["add_events", "change_events", "remove_events"]);

function dateGroup(iso: string) {
  const startOfToday = new Date().setHours(0, 0, 0, 0);
  const time = new Date(iso).getTime();
  if (time >= startOfToday) return "Today";
  if (time >= startOfToday - DAY) return "Yesterday";
  if (time >= startOfToday - 7 * DAY) return "Previous 7 days";
  return "Older";
}

const LAYOUT_KEY = "sarjy.layout";

export default function Home() {
  const [conversations, setConversations] = useState<Conversation[]>([]);
  const [conversationsLoaded, setConversationsLoaded] = useState(false);
  const [activeId, setActiveId] = useState<string | null>(null);
  const [messages, setMessages] = useState<Message[]>([]);
  const [draft, setDraft] = useState("");
  const [sending, setSending] = useState(false);
  const [voice, setVoice] = useState<VoiceConnection | null>(null);
  const [typedInCall, setTypedInCall] = useState<TypedLine[]>([]);
  const [room] = useState(() => new Room());
  const notify = useToast();
  const [conversationsFailed, setConversationsFailed] = useState(false);
  // The conversation that failed to open, shown with a way to try again.
  const [openFailed, setOpenFailed] = useState<string | null>(null);
  const [sidebarOpen, setSidebarOpen] = useState(false);
  // undefined while the session loads, null when there is none.
  const [user, setUser] = useState<User | null | undefined>(undefined);
  const [avatarFailed, setAvatarFailed] = useState(false);
  const [accountMenuOpen, setAccountMenuOpen] = useState(false);
  const [conversationMenuId, setConversationMenuId] = useState<string | null>(null);
  const [memoryOpen, setMemoryOpen] = useState(false);
  // null while it loads.
  const [memory, setMemory] = useState<string | null>(null);
  const [busy, setBusy] = useState<string | null>(null);
  const [loading, setLoading] = useState(false);
  const [status, setStatus] = useState<string | null>(null);
  const [welcomeKey, setWelcomeKey] = useState(0);
  // Goes up each time Sarjy changes the calendar, so the calendar reloads.
  const [calendarVersion, setCalendarVersion] = useState(0);
  // Hides the calendar on a wide screen; on a phone, shows it in place of the chat.
  const [calendarToggled, setCalendarToggled] = useState(false);
  // Desktop layout choices, kept in the browser between visits.
  const [sidebarCollapsed, setSidebarCollapsed] = useState(false);
  const [calendarWidth, setCalendarWidth] = useState<number | null>(null);
  const [layoutRead, setLayoutRead] = useState(false);
  const openingRef = useRef<string | null>(null);
  const composerRef = useRef<HTMLTextAreaElement>(null);
  const accountMenuRef = useRef<HTMLDivElement>(null);
  const messagesRef = useRef<HTMLDivElement>(null);
  const callLines = useRef<CallLine[]>([]);

  useEffect(() => {
    const layout = JSON.parse(localStorage.getItem(LAYOUT_KEY) ?? "{}");
    setSidebarCollapsed(layout.sidebarCollapsed === true);
    setCalendarToggled(layout.calendarHidden === true && window.matchMedia("(min-width: 761px)").matches);
    setCalendarWidth(typeof layout.calendarWidth === "number" ? layout.calendarWidth : null);
    setLayoutRead(true);
  }, []);

  useEffect(() => {
    // On a phone the calendar toggle means "show the calendar", so only a desktop choice is kept.
    if (!layoutRead || !window.matchMedia("(min-width: 761px)").matches) return;
    localStorage.setItem(LAYOUT_KEY, JSON.stringify({ sidebarCollapsed, calendarHidden: calendarToggled, calendarWidth }));
  }, [layoutRead, sidebarCollapsed, calendarToggled, calendarWidth]);

  useEffect(() => {
    const supabase = createClient();
    supabase.auth.getUser().then(({ data, error }) => {
      setUser(error ? null : data.user);
    });
    const { data: { subscription } } = supabase.auth.onAuthStateChange((_event, session) => {
      setUser(session?.user ?? null);
      setAvatarFailed(false);
    });
    loadConversations();
    // Sarjy reads and writes times in this timezone; the last one saved still works if this fails.
    api("/api/profile/timezone", { method: "PUT", body: JSON.stringify({ timezone: Intl.DateTimeFormat().resolvedOptions().timeZone }) }).catch((error) => console.error("saving the timezone failed", error));
    // Google sends the user back here after connecting the calendar.
    const google = new URLSearchParams(window.location.search).get("google");
    if (google) {
      if (google === "failed") notify("Couldn’t connect Google Calendar. Please try again.");
      window.history.replaceState(null, "", window.location.pathname);
    }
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

  function loadConversations() {
    setConversationsFailed(false);
    setConversationsLoaded(false);
    api<Conversation[]>("/api/conversations").then(setConversations).catch(() => setConversationsFailed(true)).finally(() => setConversationsLoaded(true));
  }

  function upsertConversation(conversation: Conversation) {
    setConversations((items) => [conversation, ...items.filter((item) => item.id !== conversation.id)]);
  }

  // Marks whose request is running, so its button dims until the answer is back.
  async function whileBusy(name: string, action: () => Promise<void>) {
    setBusy(name);
    try {
      await action();
    } finally {
      setBusy(null);
    }
  }

  async function openConversation(id: string) {
    if (voice) return;
    openingRef.current = id;
    setActiveId(id);
    setMessages([]);
    setLoading(true);
    setOpenFailed(null);
    setSidebarOpen(false);
    try {
      const loaded = await api<Message[]>(`/api/conversations/${id}/messages`);
      // A later click wins: drop the answer if another conversation was opened meanwhile.
      if (openingRef.current === id) setMessages(loaded);
    } catch {
      if (openingRef.current === id) setOpenFailed(id);
    } finally {
      if (openingRef.current === id) setLoading(false);
    }
  }

  function startNewConversation() {
    if (voice) return;
    openingRef.current = null;
    setActiveId(null);
    setMessages([]);
    setLoading(false);
    setOpenFailed(null);
    setSidebarOpen(false);
    setWelcomeKey((key) => key + 1);
    composerRef.current?.focus();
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
    await whileBusy(`delete:${id}`, async () => {
      try {
        await api(`/api/conversations/${id}`, { method: "DELETE" });
        setConversations((items) => items.filter((item) => item.id !== id));
        if (activeId === id) startNewConversation();
      } catch (error) {
        notify(describeError(error, "Couldn’t delete the conversation."));
      }
    });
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
    setStatus("Thinking…");
    const pending: Message = { id: "pending", role: "user", content: text, created_at: new Date().toISOString(), key: crypto.randomUUID() };
    const replyKey = crypto.randomUUID();
    let typing: ReturnType<typeof setInterval> | undefined;
    setMessages((items) => [...items, pending]);
    let failure = "Couldn’t start a new conversation.";
    try {
      const id = await ensureConversation();
      failure = "Sarjy couldn’t answer just now.";
      let answer = "";
      let shown = 0;
      let streaming = true;
      let typed = () => {};
      const allTyped = new Promise<void>((resolve) => (typed = resolve));
      // What Sarjy is waiting on, or null while it writes. It shows only once the typing has caught up.
      let waitingOn: string | null = "Thinking…";
      let shownStatus: string | null = "Thinking…";
      const showStatus = (next: string | null) => {
        if (next !== shownStatus) setStatus((shownStatus = next));
      };
      // Text arrives in bursts, so it is typed out at a steady pace, faster when far behind.
      typing = setInterval(() => {
        if (shown < answer.length) {
          shown = Math.min(answer.length, shown + Math.max(2, Math.ceil((answer.length - shown) / 25)));
          const reply: Message = { id: "reply", role: "assistant", content: answer.slice(0, shown), created_at: new Date().toISOString(), key: replyKey };
          setMessages((items) => [...items.filter((item) => item.id !== "reply"), reply]);
          showStatus(null);
        } else {
          showStatus(waitingOn);
          if (!streaming) typed();
        }
      }, 30);
      await streamEvents(`/api/conversations/${id}/messages`, { method: "POST", body: JSON.stringify({ content: text }) }, (event) => {
        if (event.type === "text") {
          answer += event.text;
          waitingOn = null;
        } else if (event.type === "tool_start") waitingOn = toolStatus[event.name] ?? "Working on it…";
        // After a tool the model reads its result and goes on.
        else if (event.type === "tool_end") {
          waitingOn = "Thinking…";
          if (event.ok && calendarTools.has(event.name)) setCalendarVersion((version) => version + 1);
        }
        // Only a visible wait is slow; once the answer is written, the rest is saving it.
        else if (event.type === "slow" && waitingOn) waitingOn = "This is taking longer than usual…";
      });
      streaming = false;
      await allTyped;
      // The reply is saved; reloading it and the title are extras, so their failures stay quiet.
      syncSaved(id);
    } catch (error) {
      setMessages((items) => items.filter((item) => item !== pending && item.id !== "reply"));
      setDraft(text);
      notify(describeError(error, failure));
    } finally {
      clearInterval(typing);
      setSending(false);
      setStatus(null);
    }
  }

  /** Swaps the shown messages for their saved copies in place, then updates the title. */
  async function syncSaved(id: string) {
    try {
      const saved = await api<Message[]>(`/api/conversations/${id}/messages`);
      setMessages((items) => saved.map((message, index) => ({ ...message, key: items[index]?.key ?? message.id })));
      await refreshTitle(id, saved.length);
    } catch (error) {
      console.error("refreshing the conversation failed", error);
    }
  }

  async function startCall() {
    await whileBusy("call", async () => {
      try {
        const id = await ensureConversation();
        setTypedInCall([]);
        setVoice(await api<VoiceConnection>(`/api/conversations/${id}/voice`, { method: "POST" }));
      } catch (error) {
        notify(describeError(error, "Couldn’t start the voice conversation."));
      }
    });
  }

  async function endCall() {
    // The call's lines stay as messages until their saved copies replace them in place.
    const spoken = callLines.current;
    callLines.current = [];
    setMessages((items) => [...items, ...spoken.map((line, index) => ({ id: `call-${index}`, role: line.role, content: line.text, created_at: new Date(line.at).toISOString(), key: `call-${line.at}-${index}` }))]);
    setVoice(null);
    setCalendarVersion((version) => version + 1);
    if (!activeId) return;
    await whileBusy("call", async () => {
      // Give the agent a moment to save the last turn.
      await new Promise((resolve) => setTimeout(resolve, 1500));
      await syncSaved(activeId);
    });
  }

  async function openMemory() {
    setMemory(null);
    setMemoryOpen(true);
    setAccountMenuOpen(false);
    try {
      setMemory((await api<{ long_term_memory: string }>("/api/memory")).long_term_memory);
    } catch (error) {
      setMemoryOpen(false);
      notify(describeError(error, "Couldn’t load what Sarjy remembers."));
    }
  }

  async function clearMemory() {
    await whileBusy("clear-memory", async () => {
      try {
        setMemory((await api<{ long_term_memory: string }>("/api/memory", { method: "PUT", body: JSON.stringify({ long_term_memory: "" }) })).long_term_memory);
      } catch (error) {
        notify(describeError(error, "Couldn’t clear the memory."));
      }
    });
  }

  const hasMessages = messages.length > 0 || voice !== null;
  const activeTitle = conversations.find((item) => item.id === activeId)?.title ?? "New conversation";

  // Keeps the newest line in view as messages, streamed replies and the live transcript grow.
  useEffect(() => {
    const list = messagesRef.current;
    if (!list) return;
    const view = list.parentElement!;
    const observer = new ResizeObserver(() => view.scrollTo({ top: view.scrollHeight }));
    observer.observe(list);
    return () => observer.disconnect();
  }, [hasMessages]);

  return <main className={`app-shell ${calendarToggled ? "calendar-toggled" : ""} ${sidebarCollapsed ? "sidebar-collapsed" : ""}`}>
    <aside className={`sidebar ${sidebarOpen ? "sidebar-open" : ""}`}>
      <div className="brand-row"><a className="brand" href="#"><SarjyAvatar size={30} /> sarjy<span className="brand-period">.</span></a><button className="icon-button mobile-close" onClick={() => setSidebarOpen(false)} aria-label="Close menu"><X size={18} /></button><button className="icon-button sidebar-collapse" onClick={() => setSidebarCollapsed(true)} aria-label="Hide conversations" title="Hide conversations"><PanelLeftClose size={18} /></button></div>
      <button className="new-chat" onClick={startNewConversation} disabled={voice !== null}><Plus size={17} /> New conversation</button>
      <div className="history-label">CONVERSATIONS</div>
      <div className="conversation-list">{conversationsFailed && <p className="load-error" role="alert">Couldn’t load your conversations.<button onClick={loadConversations}>Try again</button></p>}{!conversationsLoaded && <div role="status" aria-label="Loading conversations">{[0, 1, 2, 3].map((row) => <Skeleton key={row} className="skeleton-conversation" />)}</div>}{conversations.map((item, index) => <div key={item.id} className="conversation-group">
        {(index === 0 || dateGroup(conversations[index - 1].updated_at) !== dateGroup(item.updated_at)) && <div className="history-date">{dateGroup(item.updated_at)}</div>}
        <div className="conversation-menu-wrap">
          <button className={`conversation-item ${activeId === item.id ? "conversation-active" : ""}`} aria-busy={busy === `delete:${item.id}`} onClick={() => openConversation(item.id)}><span className="conversation-title">{item.title}</span><MoreHorizontal size={16} className="conversation-more" onClick={(event) => { event.stopPropagation(); setConversationMenuId(conversationMenuId === item.id ? null : item.id); }} /></button>
          {conversationMenuId === item.id && <div className="account-menu conversation-menu" role="menu"><button type="button" role="menuitem" onClick={() => deleteConversation(item.id)}>Delete</button></div>}
        </div>
      </div>)}</div>
      <div className="sidebar-bottom"><div className="profile-button"><span className="profile-avatar">{user === undefined ? null : avatarUrl && !avatarFailed ? <img src={avatarUrl} alt="" onError={() => setAvatarFailed(true)} /> : initials}</span><span className="profile-copy">{user === undefined ? <><Skeleton className="skeleton-name" /><Skeleton className="skeleton-email" /></> : <><b>{displayName}</b><small>{user?.is_anonymous ? "Guest session" : user?.email ?? "Account"}</small></>}</span><div className="account-menu-wrap" ref={accountMenuRef}><button className="account-menu-trigger" type="button" aria-label="Account options" aria-haspopup="menu" aria-expanded={accountMenuOpen} onClick={() => setAccountMenuOpen((open) => !open)}><MoreHorizontal size={19} /></button>{accountMenuOpen && <div className="account-menu" role="menu"><button type="button" role="menuitem" onClick={openMemory}>What Sarjy remembers</button><form action={signOut}><SubmitButton role="menuitem">Sign out</SubmitButton></form></div>}</div></div></div>
    </aside>

    <LiveKitRoom room={room} serverUrl={voice?.url} token={voice?.token} connect={voice !== null} audio onDisconnected={() => { if (voice) endCall(); }} style={{ display: "contents" }}>
      <section className="chat-panel">
        <header className="topbar"><div className="topbar-start"><button className="icon-button mobile-menu" onClick={() => setSidebarOpen(true)} aria-label="Open menu"><Menu size={19} /></button>{sidebarCollapsed && <button className="icon-button sidebar-expand" onClick={() => setSidebarCollapsed(false)} aria-label="Show conversations" title="Show conversations"><PanelLeftOpen size={18} /></button>}<div className="topbar-title">{activeTitle}</div></div><button className="icon-button" onClick={() => setCalendarToggled((toggled) => !toggled)} aria-label="Show or hide the calendar" title="Show or hide the calendar"><CalendarDays size={18} /></button></header>

        <div className={`conversation-view ${hasMessages || loading || openFailed ? "has-messages" : ""}`}>
          {openFailed ? <div className="messages-wrap"><p className="load-error" role="alert">Couldn’t open this conversation.<button onClick={() => openConversation(openFailed)}>Try again</button></p></div> : loading ? <div className="messages-wrap" role="status" aria-label="Loading conversation"><Skeleton className="skeleton-user" /><Skeleton className="skeleton-assistant" /><Skeleton className="skeleton-user" /><Skeleton className="skeleton-assistant" /></div> : !hasMessages ? <div className="welcome" key={welcomeKey}>
            <div className="welcome-avatar"><SarjyAvatar size={88} /></div>
            <div className="eyebrow"><span className="eyebrow-line" /> PLAN WITH SARJY <span className="eyebrow-line" /></div>
            <h1>Where would you<br />like to <em>begin?</em></h1>
            <p>Tell me what’s coming up, in Arabic or English,<br className="desktop-break" /> and I’ll put it on your calendar.</p>
            <div className="suggestion-row"><button onClick={() => setDraft("Help me plan my week")}>Plan my week <span>↗</span></button><button onClick={() => setDraft("What’s on my calendar today?")}>What’s on today? <span>↗</span></button><button onClick={() => setDraft("Add ")}>Add an event <span>↗</span></button></div>
          </div> : <div className="messages-wrap" ref={messagesRef}>{messages.map((message) => <article key={message.key ?? message.id} className={`message message-${message.role}`}>
            {message.role === "assistant" ? <><div className="message-avatar"><SarjyAvatar size={30} /></div><div className="message-body"><div className="message-author">Sarjy <time>· {messageTime(message.created_at)}</time></div><p className="message-text">{message.content}</p>{message.id === "reply" && status && <p className="status-line" role="status">{status}</p>}</div></> : <div className="user-message"><div className="user-bubble">{message.content}</div><time className="message-time">{messageTime(message.created_at)}</time></div>}
          </article>)}
            {voice && <LiveTranscript typed={typedInCall} keep={callLines} />}
            {status && !messages.some((message) => message.id === "reply") && <article className="message message-assistant status-message"><div className="message-avatar"><SarjyAvatar size={30} /></div><div className="message-body"><div className="message-author">Sarjy</div><p className="status-line" role="status">{status}</p></div></article>}
          </div>}
        </div>

        <div className="composer-area">
          {voice ? <VoiceControls onEnd={() => room.disconnect()} /> : <div className="voice-card"><SarjyAvatar size={44} /><div className="voice-card-copy"><div className="voice-card-title">Talk it out<span className="live-indicator" /></div><p>Sometimes it’s easier to say it out loud.</p></div><button className="mic-button" aria-busy={busy === "call"} onClick={startCall} aria-label="Start voice conversation"><Mic size={19} /></button><div className="audio-mark" aria-hidden="true"><AudioLines size={19} /></div></div>}
          <form className="composer" onSubmit={sendMessage}><textarea ref={composerRef} dir="auto" value={draft} onChange={(event) => setDraft(event.target.value)} onKeyDown={(event) => { if (event.key === "Enter" && !event.shiftKey) { event.preventDefault(); sendMessage(event); } }} placeholder="Add an event, plan your week, ask what’s coming up..." rows={1} /><div className="composer-actions"><span className="composer-hint">Sarjy keeps your calendar</span><button type="submit" className="send-button" disabled={!draft.trim() || sending} aria-label="Send message"><Send size={16} /></button></div></form>
          <div className="composer-footnote"><span>Made for the in-between moments <span className="footnote-sparkle">✳</span></span></div>
        </div>
      </section>
      <RoomAudioRenderer />
      {voice && <CalendarUpdates onChange={() => setCalendarVersion((version) => version + 1)} />}
    </LiveKitRoom>
    <CalendarPanel version={calendarVersion} onClose={() => setCalendarToggled(false)} width={calendarWidth} onResize={setCalendarWidth} />

    {memoryOpen && <div className="memory-scrim" onClick={() => setMemoryOpen(false)}><div className="memory-panel" role="dialog" aria-label="What Sarjy remembers" onClick={(event) => event.stopPropagation()}>
      <div className="memory-header"><h2>What Sarjy remembers</h2><button className="icon-button" onClick={() => setMemoryOpen(false)} aria-label="Close"><X size={18} /></button></div>
      {memory === null ? <div className="memory-text" role="status" aria-label="Loading"><Skeleton className="skeleton-line" /><Skeleton className="skeleton-line" /><Skeleton className="skeleton-line skeleton-line-short" /></div> : <p className="memory-text">{memory || "Nothing yet. Tell Sarjy something about yourself and it will remember it next time."}</p>}
      <button className="memory-clear" aria-busy={busy === "clear-memory"} onClick={clearMemory} disabled={!memory}>Clear memory</button>
    </div></div>}
    {sidebarOpen && <button className="sidebar-scrim" onClick={() => setSidebarOpen(false)} aria-label="Close navigation" />}
  </main>;
}
