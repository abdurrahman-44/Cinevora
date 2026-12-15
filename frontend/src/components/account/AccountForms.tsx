"use client";

import { zodResolver } from "@hookform/resolvers/zod";
import { useState } from "react";
import { useForm } from "react-hook-form";
import { z } from "zod";
import { accountRequest, jsonRequest, type Account } from "@/lib/account";
import styles from "./account.module.css";

const email = z.email("Enter a valid email address.");
const password = z.string().min(12, "Use at least 12 characters.").max(128);
const credentials = z.object({ email, password: z.string().min(1).max(128), display_name: z.string().max(60) });
type Credentials = z.infer<typeof credentials>;

export function errorMessage(error: unknown) {
  return error instanceof Error ? error.message : "Something went wrong. Please try again.";
}

export function AuthForm({ onAccount }: { onAccount: (account: Account) => void }) {
  const [mode, setMode] = useMode();
  const schema = mode === "register" ? credentials.extend({ password, display_name: z.string().trim().min(1).max(60) }) : credentials;
  const form = useForm<Credentials>({ resolver: zodResolver(schema), defaultValues: { email: "", password: "", display_name: "" } });
  const { register, handleSubmit, formState: { errors, isSubmitting }, setError, reset } = form;
  if (mode === "reset") return <ResetRequest />;
  const submit = handleSubmit(async (data) => {
    try {
      const account = await accountRequest<Account>(`/auth/${mode}`, jsonRequest("POST", data), false);
      reset(); onAccount(account);
    } catch (error) { setError("root", { message: errorMessage(error) }); }
  });
  return <div className={styles.panel}>
    <div className={styles.tabs}>
      <button type="button" aria-pressed={mode === "login"} onClick={() => { reset(); setMode("login"); }}>Sign in</button>
      <button type="button" aria-pressed={mode === "register"} onClick={() => { reset(); setMode("register"); }}>Create account</button>
    </div>
    <form className={styles.form} onSubmit={submit}>
      {mode === "register" && <label>Viewer name<input autoComplete="nickname" {...register("display_name")} /><small>{errors.display_name?.message}</small></label>}
      <label>Email<input type="email" autoComplete="email" {...register("email")} /><small>{errors.email?.message}</small></label>
      <label>Password<input type="password" autoComplete={mode === "register" ? "new-password" : "current-password"} {...register("password")} />
        <small>{errors.password?.message ?? (mode === "register" ? "Use 12 or more characters." : "")}</small></label>
      {errors.root && <p className={styles.error} role="alert">{errors.root.message}</p>}
      <button className={styles.action} disabled={isSubmitting}>{mode === "register" ? "Create account" : "Sign in"}</button>
      {mode === "login" && <button type="button" className={styles.textButton} onClick={() => setMode("reset")}>Forgot your password?</button>}
    </form>
  </div>;
}

function useMode() { return useState<"login" | "register" | "reset">("login"); }

function ResetRequest() {
  const [sent, setSent] = useState(false);
  const { register, handleSubmit, setError, formState: { errors, isSubmitting } } = useForm({
    resolver: zodResolver(z.object({ email })), defaultValues: { email: "" },
  });
  return <div className={styles.panel}><h2>Reset password</h2>
    {sent ? <p role="status">If the account exists and email delivery is configured, a reset link will be sent.</p> :
      <form className={styles.form} onSubmit={handleSubmit(async (data) => {
        try { await accountRequest("/auth/password-reset/request", jsonRequest("POST", data), false); setSent(true); }
        catch (error) { setError("root", { message: errorMessage(error) }); }
      })}>
        <label>Email<input type="email" autoComplete="email" {...register("email")} /><small>{errors.email?.message}</small></label>
        {errors.root && <p role="alert" className={styles.error}>{errors.root.message}</p>}
        <button className={styles.action} disabled={isSubmitting}>Send reset link</button>
      </form>}
    <a className={styles.textButton} href="/account">Back to sign in</a>
  </div>;
}

export function ResetForm({ token }: { token: string }) {
  const [done, setDone] = useState(false);
  const { register, handleSubmit, setError, formState: { errors, isSubmitting } } = useForm({
    resolver: zodResolver(z.object({ password })), defaultValues: { password: "" },
  });
  if (done) return <div className={styles.panel} role="status">Password updated. <a href="/account">Sign in</a></div>;
  if (!token) return <div className={styles.panel} role="alert">This reset link is missing or invalid. <a href="/account">Return to account</a></div>;
  return <form className={`${styles.panel} ${styles.form}`} onSubmit={handleSubmit(async (data) => {
    try { await accountRequest("/auth/password-reset/confirm", jsonRequest("POST", { ...data, token }), false); setDone(true); }
    catch (error) { setError("root", { message: errorMessage(error) }); }
  })}>
    <label>New password<input type="password" autoComplete="new-password" {...register("password")} /><small>{errors.password?.message}</small></label>
    {errors.root && <p className={styles.error} role="alert">{errors.root.message}</p>}
    <button className={styles.action} disabled={isSubmitting}>Update password</button>
  </form>;
}
