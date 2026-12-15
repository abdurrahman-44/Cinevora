"use client";

import { zodResolver } from "@hookform/resolvers/zod";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { LockKeyhole, Pencil, Plus, UserRound } from "lucide-react";
import { useEffect, useState } from "react";
import { useForm } from "react-hook-form";
import { z } from "zod";
import { accountRequest, jsonRequest, type Account, type Profile, useProfileSelection } from "@/lib/account";
import { errorMessage } from "./AccountForms";
import styles from "./account.module.css";

const profileSchema = z.object({
  display_name: z.string().trim().min(1).max(60), avatar: z.enum(["orbit", "comet", "nova", "eclipse"]),
  languages: z.string().max(400), genres: z.string().max(500), age_limit: z.enum(["all", "teen", "adult"]),
  pin: z.string().regex(/^(\d{4,8})?$/, "Use 4 to 8 digits.").or(z.literal("")),
  removePin: z.boolean(), account_password: z.string().min(1).max(128),
});
type ProfileForm = z.infer<typeof profileSchema>;
const split = (value: string, limit: number) => value.split(",").map((item) => item.trim().slice(0, 40)).filter(Boolean).slice(0, limit);

function ProfileEditor({ profile, close, saved }: { profile?: Profile; close: () => void; saved: () => void }) {
  const { register, handleSubmit, setError, formState: { errors, isSubmitting } } = useForm<ProfileForm>({
    resolver: zodResolver(profileSchema), defaultValues: {
      display_name: profile?.display_name ?? "", avatar: profile?.avatar ?? "orbit",
      languages: profile?.languages.join(", ") ?? "", genres: profile?.genres.join(", ") ?? "",
      age_limit: profile?.age_limit ?? "adult", pin: "", removePin: false, account_password: "",
    },
  });
  return <form className={`${styles.panel} ${styles.form}`} onSubmit={handleSubmit(async (data) => {
    const { pin, removePin, ...rest } = data;
    const body = { ...rest, languages: split(data.languages, 12), genres: split(data.genres, 20),
      ...(removePin ? { pin: null } : pin ? { pin } : {}) };
    try {
      await accountRequest(profile ? `/profiles/${profile.id}` : "/profiles", jsonRequest(profile ? "PUT" : "POST", body));
      saved(); close();
    } catch (error) { setError("root", { message: errorMessage(error) }); }
  })}>
    <h3>{profile ? "Edit profile" : "Create profile"}</h3>
    <label>Display name<input {...register("display_name")} /><small>{errors.display_name?.message}</small></label>
    <label>Avatar<select {...register("avatar")}><option value="orbit">Orbit</option><option value="comet">Comet</option><option value="nova">Nova</option><option value="eclipse">Eclipse</option></select></label>
    <label>Preferred languages<input placeholder="English, Tamil" {...register("languages")} /></label>
    <label>Favourite genres<input placeholder="Animation, Adventure" {...register("genres")} /></label>
    <label>Age limit<select {...register("age_limit")}><option value="all">All ages</option><option value="teen">Teen</option><option value="adult">Adult</option></select></label>
    <label>Set a PIN (optional)<input type="password" inputMode="numeric" autoComplete="off" {...register("pin")} /><small>{errors.pin?.message}</small></label>
    {profile?.has_pin && <label className={styles.check}><input type="checkbox" {...register("removePin")} /> Remove current PIN</label>}
    <label>Account password<input type="password" autoComplete="current-password" {...register("account_password")} /><small>{errors.account_password?.message}</small></label>
    {errors.root && <p role="alert" className={styles.error}>{errors.root.message}</p>}
    <div className={styles.row}><button className={styles.action} disabled={isSubmitting}>Save profile</button><button type="button" className={styles.textButton} onClick={close}>Cancel</button></div>
  </form>;
}

export function ProfileManager({ account }: { account: Account }) {
  const client = useQueryClient();
  const selected = useProfileSelection((state) => state.accountId === account.id ? state.profileId : null);
  const selectProfile = useProfileSelection((state) => state.select);
  const clear = useProfileSelection((state) => state.clear);
  const profiles = useQuery({ queryKey: ["profiles", account.id], queryFn: () => accountRequest<Profile[]>("/profiles") });
  const [editing, setEditing] = useState<Profile | "new" | null>(null);
  const [unlocking, setUnlocking] = useState<Profile | null>(null);
  const [pin, setPin] = useState("");
  const [password, setPassword] = useState("");
  const [removing, setRemoving] = useState<Profile | null>(null);
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);

  useEffect(() => {
    if (!profiles.data) return;
    if (selected && !profiles.data.some((profile) => profile.id === selected)) clear();
    if (!selected) {
      const first = profiles.data.find((profile) => !profile.has_pin);
      if (first) selectProfile(account.id, first.id);
    }
  }, [profiles.data, selected, clear, selectProfile, account.id]);

  async function useProfile(profile: Profile, suppliedPin?: string) {
    setError(""); setBusy(true);
    try {
      if (profile.has_pin) await accountRequest(`/profiles/${profile.id}/unlock`, jsonRequest("POST", { pin: suppliedPin }));
      await accountRequest(`/profiles/${profile.id}`);
      selectProfile(account.id, profile.id); setUnlocking(null); setPin("");
    } catch (cause) { setError(errorMessage(cause)); }
    finally { setBusy(false); }
  }

  const refresh = () => { void client.invalidateQueries({ queryKey: ["profiles", account.id] }); };
  return <section className={styles.section} aria-labelledby="profiles-title">
    <div className={styles.sectionTitle}><div><p className={styles.kicker}>Viewing space</p><h2 id="profiles-title">Viewer profiles</h2></div>
      <button className={styles.textButton} onClick={() => setEditing("new")}><Plus size={16} /> Add profile</button></div>
    {profiles.isLoading && <p role="status">Loading profiles…</p>}
    {profiles.isError && <p role="alert" className={styles.error}>{errorMessage(profiles.error)} <button onClick={() => profiles.refetch()}>Retry</button></p>}
    <div className={styles.profileGrid}>{profiles.data?.map((profile) => <article className={styles.profileCard} key={profile.id}>
      <div className={`${styles.avatar} ${styles[profile.avatar]}`}><UserRound size={25} /></div>
      <h3>{profile.display_name}</h3><p>{profile.age_limit === "all" ? "All ages" : profile.age_limit} {profile.has_pin && <LockKeyhole size={13} />}</p>
      <div className={styles.row}>
        <button className={styles.textButton} disabled={busy} onClick={() => {
          setError(""); if (profile.has_pin) { setUnlocking(profile); setPin(""); } else void useProfile(profile);
        }}>{selected === profile.id ? "Selected" : "Use profile"}</button>
        <button className={styles.iconButton} aria-label={`Edit ${profile.display_name}`} onClick={() => setEditing(profile)}><Pencil size={15} /></button>
      </div>
    </article>)}</div>
    {unlocking && <form className={`${styles.panel} ${styles.form}`} onSubmit={(event) => { event.preventDefault(); void useProfile(unlocking, pin); }}>
      <h3>Unlock {unlocking.display_name}</h3><label>Profile PIN<input type="password" inputMode="numeric" pattern="[0-9]{4,8}" required value={pin} onChange={(event) => setPin(event.target.value)} /></label>
      {error && <p role="alert" className={styles.error}>{error}</p>}
      <div className={styles.row}><button className={styles.action} disabled={busy}>Unlock</button><button type="button" className={styles.textButton} onClick={() => setUnlocking(null)}>Cancel</button></div>
    </form>}
    {error && !unlocking && <p role="alert" className={styles.error}>{error}</p>}
    {editing && <ProfileEditor key={editing === "new" ? "new" : editing.id} profile={editing === "new" ? undefined : editing} close={() => setEditing(null)} saved={refresh} />}
    {editing && editing !== "new" && <button className={styles.textButton} onClick={() => { setRemoving(editing); setPassword(""); setError(""); }}>Remove profile</button>}
    {removing && <form className={`${styles.panel} ${styles.form}`} onSubmit={async (event) => {
      event.preventDefault(); setError("");
      try { await accountRequest(`/profiles/${removing.id}`, jsonRequest("DELETE", { password }));
        if (selected === removing.id) clear(); setRemoving(null); setEditing(null); refresh(); }
      catch (cause) { setError(errorMessage(cause)); }
    }}><h3>Remove {removing.display_name}?</h3><label>Account password<input type="password" required value={password} onChange={(event) => setPassword(event.target.value)} /></label>
      {error && <p role="alert" className={styles.error}>{error}</p>}
      <div className={styles.row}><button className={styles.action}>Confirm removal</button><button type="button" className={styles.textButton} onClick={() => setRemoving(null)}>Cancel</button></div>
    </form>}
  </section>;
}
