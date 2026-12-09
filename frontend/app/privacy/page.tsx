import { Compass } from "lucide-react";

export const metadata = { title: "Privacy policy · Sarjy" };

export default function PrivacyPage() {
  return <main className="privacy-page">
    <a className="brand" href="/"><span className="brand-mark"><Compass size={18} /></span> sarjy<span className="brand-period">.</span></a>
    <h1>Privacy policy</h1>
    <p className="privacy-updated">Last updated December 9, 2026</p>

    <p>Sarjy is a planning assistant you talk or type to. It keeps a calendar for you and remembers what you tell it. This page explains what Sarjy stores, why, and how to remove it.</p>

    <h2>What Sarjy stores</h2>
    <ul>
      <li>Your account: your email address and name if you sign in with email or Google, or nothing personal if you use guest mode.</li>
      <li>Your conversations: the text of your messages and Sarjy&apos;s replies, and short summaries of long conversations.</li>
      <li>Your calendar: the events Sarjy adds for you, and your timezone.</li>
      <li>Your memory: the facts you ask Sarjy to remember, which you can read and clear from your account menu.</li>
    </ul>
    <p>Voice calls are turned into text as you speak. Sarjy keeps the text, not the audio.</p>

    <h2>Google Calendar</h2>
    <p>Connecting Google Calendar is optional. If you connect it, Sarjy asks only for permission to manage calendar events, and uses it for one thing: copying the events Sarjy adds, changes or removes into your Google Calendar. Sarjy does not read your other Google events, does not use your Google data for anything else, and never sells or shares it.</p>
    <p>Sarjy&apos;s use of information received from Google APIs adheres to the <a href="https://developers.google.com/terms/api-services-user-data-policy">Google API Services User Data Policy</a>, including the Limited Use requirements.</p>
    <p>You can disconnect at any time from the calendar panel. Sarjy then deletes its access token and asks Google to revoke it. Events already copied stay in your Google Calendar.</p>

    <h2>Services Sarjy uses</h2>
    <p>Your data is stored in Supabase, and the app runs on Vercel and LiveKit Cloud. To understand and answer you, your messages are sent to AI model providers (Meta through OpenRouter, Groq and Google Gemini), and spoken replies are made with Cartesia. These services process your data only to provide Sarjy.</p>

    <h2>Deleting your data</h2>
    <p>You can delete any conversation from the sidebar and clear your memory at any time. To delete your whole account and everything in it, email the address below.</p>

    <h2>Contact</h2>
    <p>Questions about this policy: <a href="mailto:fatmatahaabdalaglil@gmail.com">fatmatahaabdalaglil@gmail.com</a></p>
  </main>;
}
