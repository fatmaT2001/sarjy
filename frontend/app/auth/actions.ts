"use server";

import { headers } from "next/headers";
import { redirect } from "next/navigation";
import { createClient } from "@/lib/supabase/server";

async function callbackUrl() {
  return `${(await headers()).get("origin")}/auth/callback`;
}

export async function signIn(formData: FormData) {
  const supabase = await createClient();
  const email = String(formData.get("email") ?? "").trim();
  const password = String(formData.get("password") ?? "");
  const { error } = await supabase.auth.signInWithPassword({ email, password });
  if (error) redirect(`/auth?error=${encodeURIComponent(error.message)}`);
  redirect("/");
}

export async function signUp(formData: FormData) {
  const supabase = await createClient();
  const email = String(formData.get("email") ?? "").trim();
  const password = String(formData.get("password") ?? "");
  const { error } = await supabase.auth.signUp({ email, password, options: { emailRedirectTo: await callbackUrl() } });
  if (error) redirect(`/auth?error=${encodeURIComponent(error.message)}`);
  redirect("/auth?message=Check%20your%20email%20to%20confirm%20your%20account");
}

export async function signInWithGoogle() {
  const supabase = await createClient();
  const { data, error } = await supabase.auth.signInWithOAuth({
    provider: "google",
    options: { redirectTo: await callbackUrl(), queryParams: { prompt: "select_account" } },
  });
  if (error || !data.url) redirect(`/auth?error=${encodeURIComponent(error?.message ?? "Could not start Google sign in")}`);
  redirect(data.url);
}

export async function signInAsGuest() {
  const supabase = await createClient();
  const { error } = await supabase.auth.signInAnonymously();
  if (error) redirect(`/auth?error=${encodeURIComponent(error.message)}`);
  redirect("/");
}

export async function signOut() {
  const supabase = await createClient();
  await supabase.auth.signOut();
  redirect("/auth");
}
