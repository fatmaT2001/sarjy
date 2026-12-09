import { Compass } from "lucide-react";
import { SubmitButton } from "../submit-button";
import { signIn, signInAsGuest, signInWithGoogle, signUp } from "./actions";

export default async function AuthPage({ searchParams }: { searchParams: Promise<{ error?: string; message?: string; mode?: string }> }) {
  const params = await searchParams;
  const isSignup = params.mode === "signup";
  return <main className="auth-page">
    <section className="auth-card">
      <a className="brand auth-brand" href="/"><span className="brand-mark"><Compass size={18} /></span> sarjy<span className="brand-period">.</span></a>
      <div className="auth-kicker">A LITTLE SPACE TO THINK</div>
      <h1>{isSignup ? "Make room for" : "Good to have"}<br /><em>{isSignup ? "what matters." : "you here."}</em></h1>
      <p className="auth-intro">A thoughtful voice in your corner, whenever you need one.</p>
      {params.error && <div className="auth-alert">{params.error}</div>}
      {params.message && <div className="auth-success">{params.message}</div>}
      <form action={isSignup ? signUp : signIn} className="auth-form">
        <label>Email address<input name="email" type="email" autoComplete="email" placeholder="you@example.com" required /></label>
        <label>Password<input name="password" type="password" autoComplete={isSignup ? "new-password" : "current-password"} placeholder="At least 8 characters" minLength={8} required /></label>
        <SubmitButton className="auth-submit">{isSignup ? "Create account" : "Sign in"}<span>→</span></SubmitButton>
      </form>
      <div className="auth-divider"><span />or continue with<span /></div>
      <form action={signInWithGoogle}><SubmitButton className="google-button"><GoogleMark /> Continue with Google</SubmitButton></form>
      <form action={signInAsGuest}><SubmitButton className="google-button guest-button">Try as a guest</SubmitButton></form>
      <p className="auth-switch">{isSignup ? "Already have an account?" : "New to Sarjy?"} <a href={isSignup ? "/auth" : "/auth?mode=signup"}>{isSignup ? "Sign in" : "Create an account"}</a></p>
      <div className="auth-footnote">Your conversations are yours. Always.</div>
    </section>
    <aside className="auth-aside"><div className="auth-orbit orbit-one"/><div className="auth-orbit orbit-two"/><div className="auth-aside-content"><div className="auth-emblem"><Compass size={42} strokeWidth={1.1}/><span>✦</span></div><div className="aside-label">A MOMENT FOR YOU</div><blockquote>“You don’t have to<br/>figure it all out<br/><em>on your own.</em>”</blockquote><div className="aside-rule"/><p>Start wherever you are.<br/>We’ll take it one thought at a time.</p></div><div className="aside-bottom">SARJY <span>·</span> HERE WITH YOU</div></aside>
  </main>;
}

function GoogleMark() {
  return <svg aria-hidden="true" viewBox="0 0 24 24" width="18" height="18"><path fill="#4285F4" d="M22.56 12.25c0-.78-.07-1.53-.2-2.25H12v4.26h5.92a5.06 5.06 0 0 1-2.2 3.32v2.77h3.57c2.08-1.92 3.27-4.74 3.27-8.1Z"/><path fill="#34A853" d="M12 23c2.97 0 5.46-.98 7.28-2.65l-3.57-2.77c-.99.66-2.25 1.06-3.71 1.06-2.86 0-5.29-1.93-6.16-4.53H2.15v2.84A11 11 0 0 0 12 23Z"/><path fill="#FBBC05" d="M5.84 14.11A6.6 6.6 0 0 1 5.5 12c0-.73.12-1.44.34-2.11V7.05H2.15A11 11 0 0 0 1 12c0 1.78.43 3.46 1.15 4.95l3.69-2.84Z"/><path fill="#EA4335" d="M12 5.36c1.62 0 3.06.56 4.21 1.64l3.15-3.15C17.45 2.05 14.97 1 12 1a11 11 0 0 0-9.85 6.05l3.69 2.84C6.71 7.29 9.14 5.36 12 5.36Z"/></svg>;
}
